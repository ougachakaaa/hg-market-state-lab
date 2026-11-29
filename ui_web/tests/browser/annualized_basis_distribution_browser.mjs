// Real Online Workspace, composed HTTP and public DataLake services.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { chromium } from 'playwright'
import { onlineHarness, unusedPort } from './online_harness.mjs'

const root = fileURLToPath(new URL('../../../', import.meta.url))
const web = resolve(root, 'ui_web')
const output = resolve(web, '.build/acceptance/annualized-basis-distribution')
const temporary = await mkdtemp(resolve(tmpdir(), 'annualized-basis-browser-'))
const backendPort = await unusedPort()
let frontendPort = await unusedPort()
while (frontendPort === backendPort) frontendPort = await unusedPort()
const backendOrigin = `http://127.0.0.1:${backendPort}`
const origin = `http://127.0.0.1:${frontendPort}`
const route = '/research/v2/futures-basis/annualized-basis-distribution'
const executePath = '/api' + route
const env = {
  ...process.env, LAB_AUTH_MODE: 'loopback-http', LAB_AUTH_ORIGIN: origin,
  LAB_AUTH_JWT_SECRET: randomBytes(32).toString('base64url'), LAB_AUTH_DB_PATH: resolve(temporary, 'auth.sqlite3'),
  LAB_BROWSER_API_ORIGIN: backendOrigin,
  LAB_FUTURES_BASIS_RUN_ROOT: resolve(temporary, 'previous-research-runs'),
  LAB_BACKTESTING_RUN_ROOT: resolve(temporary, 'backtesting-runs'),
}
const harness = onlineHarness(env, root, output)
const requests = []
const browserErrors = []
const timings = []
const evidence = { executions: [], interactions: {}, checks: {}, verificationGaps: [] }
let browser, page, cdp
let timingBuffer = ''

function cli(...args) {
  const result = spawnSync('poetry', ['run', 'lab', 'auth', ...args], { cwd: root, env, encoding: 'utf8' })
  assert.equal(result.status, 0, result.stderr)
  return result.stdout
}

function near(actual, expected) {
  assert.ok(Math.abs(actual - expected) <= 2e-13 * Math.max(1, Math.abs(expected)), `${actual} vs ${expected}`)
}

function verifyTraceability(body) {
  const keys = body.observations.map(o => [o.contract_code, o.trade_date].join('/'))
  assert.deepEqual(keys, [...new Set(keys)].sort())
  const referenced = new Set()
  const groups = body.combinations.map(group => {
    const counts = { retained: 0, lower_excluded: 0, upper_excluded: 0 }
    const bins = group.histogram?.map(() => 0)
    let previous = -1
    for (const ref of group.sample_references) {
      assert.ok(ref.observation_index > previous && ref.observation_index < keys.length)
      previous = ref.observation_index
      referenced.add(previous)
      counts[ref.selection]++
      if (ref.selection === 'retained' && bins) {
        const i = ref.bin_index
        assert.ok(Number.isInteger(i) && i >= 0 && i < bins.length)
        const x = body.observations[previous].annualized_basis_rate
        assert.ok(x >= body.histogram_edges[i])
        assert.ok(i === bins.length - 1 ? x <= body.histogram_edges[i + 1] : x < body.histogram_edges[i + 1])
        bins[i]++
      } else assert.equal(ref.bin_index, null)
    }
    assert.equal(group.original_sample_count, group.sample_references.length)
    assert.equal(group.original_sample_count, group.sample_count + group.lower_excluded_count + group.upper_excluded_count)
    assert.deepEqual(counts, { retained: group.sample_count, lower_excluded: group.lower_excluded_count, upper_excluded: group.upper_excluded_count })
    if (bins) {
      assert.deepEqual(bins, group.histogram.map(bin => bin.count))
      assert.equal(bins.reduce((sum, count) => sum + count, 0), group.sample_count)
    }
    if (group.kde_density) assert.equal(body.kde_grid.length, group.kde_density.length)
    return { original: group.original_sample_count, effective: group.sample_count,
      lower: group.lower_excluded_count, upper: group.upper_excluded_count, binsChecked: bins?.length }
  })
  assert.equal(referenced.size, keys.length)
  return groups
}

async function run(name, { button, timeout = 180_000 } = {}) {
  const start = performance.now()
  const timingStart = timings.length
  await page.evaluate(() => {
    performance.clearResourceTimings()
    performance.clearMeasures('annualized-basis: JSON parse')
    performance.clearMeasures('annualized-basis: chart first render')
    performance.clearMeasures('annualized-basis: result prepared')
  })
  const [response] = await Promise.all([
    page.waitForResponse(r => new URL(r.url()).pathname === executePath && r.request().method() === 'POST', { timeout }),
    (button ?? page.getByRole('button', { name: '执行研究', exact: true })).click(),
  ])
  const responseBytes = await response.body()
  const body = JSON.parse(responseBytes)
  const httpMs = Math.round(performance.now() - start)
  let accounting
  if (response.ok()) {
    accounting = verifyTraceability(body)
    await page.getByText('已提交结果', { exact: true }).waitFor()
    if (body.combinations.some(group => group.status === 'ok')) {
      await page.waitForFunction(() => performance.getEntriesByName('annualized-basis: chart first render').length)
    }
  }
  const frontend = await page.evaluate(path => {
    const timing = performance.getEntriesByType('resource').find(entry => new URL(entry.name).pathname === path)
    const measure = name => performance.getEntriesByName(`annualized-basis: ${name}`).at(-1)?.duration ?? null
    return {
      transferBytes: timing?.transferSize ?? null, encodedBodyBytes: timing?.encodedBodySize ?? null,
      jsonParseMs: measure('JSON parse'), resultPreparedMs: measure('result prepared'),
      chartFirstRenderMs: measure('chart first render'),
    }
  }, executePath)
  const { metrics } = await cdp.send('Performance.getMetrics')
  const backend = timings.slice(timingStart)
  const record = {
    name, status: response.status(), httpMs, cacheControl: response.headers()['cache-control'],
    rawBodyBytes: responseBytes.length, ...frontend,
    jsHeapUsedBytes: metrics.find(metric => metric.name === 'JSHeapUsedSize')?.value ?? null,
    backend, ...(response.ok() ? {
      product: body.product, chartMode: body.chart_mode,
      windows: body.combinations.map(group => group.effective_window),
      observations: body.observations.length,
      references: body.combinations.reduce((sum, group) => sum + group.sample_references.length, 0),
      accounting,
    } : { error: body.error }),
  }
  const prepTotal = backend.find(entry => entry.label === 'Data preparation total')
  if (prepTotal) {
    const marketIo = backend.filter(entry => Number.isFinite(entry.ms)
      && /^(Futures|Index) Daily (ensure|export)$/.test(entry.label))
      .reduce((sum, entry) => sum + entry.ms, 0)
    record.observationPreparationMs = Math.max(0, prepTotal.ms - marketIo)
  }
  evidence.executions.push(record)
  console.log(`${name} ${record.status}, ${record.httpMs} ms, ${record.observations ?? body.error?.kind}`)
  return { status: response.status(), body }
}

async function requireSuccess(name) {
  const { status, body } = await run(name)
  assert.equal(status, 200, JSON.stringify(body.error ?? {}))
  return body
}

const edit = (label, value) => page.getByLabel(label, { exact: true }).fill(value)
async function select(label, value) {
  await page.getByRole('combobox', { name: label, exact: true }).click()
  await page.locator('.ant-select-item-option').filter({ hasText: new RegExp(`^${value}$`) }).click()
}
async function setWindow(row, start, end, min = '4', max = '') {
  await edit(`开始日期 ${row}`, start)
  await edit(`结束日期 ${row}`, end)
  await edit(`最小 DTE ${row}`, min)
  await edit(`最大 DTE ${row}`, max)
}

const plot = () => page.locator('.js-plotly-plot')
async function plotSnapshot() {
  return plot().evaluate(el => ({
    xType: el._fullLayout.xaxis.type, range: Array.from(el._fullLayout.xaxis.range),
    tickTexts: el.layout.xaxis.ticktext, tickValues: el.layout.xaxis.tickvals,
    shapes: el.layout.shapes.map(({ xref, x0, x1, yref, y0, y1, line }) => ({ xref, x0, x1, yref, y0, y1, line })),
    traces: el.data.map(({ x, y, width, customdata, type, uid }) => ({ x, y, width, customdata, type, uid })),
  }))
}

async function checkPlot(body) {
  const state = await plotSnapshot()
  assert.equal(state.xType, 'linear')
  assert.equal(state.shapes.length, 1)
  assert.deepEqual({ ...state.shapes[0], line: undefined }, {
    xref: 'x', x0: 0, x1: 0, yref: 'paper', y0: 0, y1: 1, line: undefined,
  })
  assert.ok(state.shapes[0].line.width >= 2)
  assert.equal(state.tickTexts[state.tickValues.indexOf(0)], '0%')
  const domain = body.chart_mode === 'histogram' ? body.histogram_edges : body.kde_grid
  assert.ok(state.range[0] <= Math.min(0, domain[0]) && state.range[1] >= Math.max(0, domain.at(-1)))
  for (const trace of state.traces) {
    const group = body.combinations.find(item => item.id === trace.uid)
    assert.ok(group)
    if (body.chart_mode === 'histogram') {
      assert.equal(trace.type, 'bar')
      assert.deepEqual(trace.y, group.histogram.map(bin => bin.frequency))
      for (let i = 0; i < trace.x.length; i++) {
        near(trace.x[i] - trace.width[i] / 2, domain[i])
        near(trace.x[i] + trace.width[i] / 2, domain[i + 1])
        assert.deepEqual(trace.customdata[i].slice(0, 2), [group.id, i])
      }
    } else {
      assert.equal(trace.type, 'scatter')
      assert.deepEqual(trace.x, body.kde_grid)
      assert.deepEqual(trace.y, group.kde_density)
    }
  }
  return state
}

async function verifyZoom(body) {
  const initial = await checkPlot(body)
  const area = plot().locator('.nsewdrag').first()
  await area.scrollIntoViewIfNeeded()
  const box = await area.boundingBox()
  assert.ok(box)
  await page.mouse.move(box.x + box.width * .22, box.y + box.height * .18)
  await page.mouse.down()
  await page.mouse.move(box.x + box.width * .78, box.y + box.height * .82, { steps: 8 })
  await page.mouse.up()
  await page.waitForFunction(previous => JSON.stringify(document.querySelector('.js-plotly-plot')._fullLayout.xaxis.range)
    !== JSON.stringify(previous), initial.range)
  const zoomed = await plotSnapshot()
  assert.ok(zoomed.range[0] > initial.range[0] && zoomed.range[1] < initial.range[1])
  assert.notDeepEqual(zoomed.tickValues, initial.tickValues)
  assert.deepEqual(zoomed.traces, initial.traces)
  await page.getByRole('button', { name: '重置缩放' }).click()
  await page.waitForFunction(expected => JSON.stringify(document.querySelector('.js-plotly-plot')._fullLayout.xaxis.range)
    === JSON.stringify(expected), initial.range)
  await checkPlot(body)
}

function assertMarketPrices(product, priceType, sample) {
  const market = spawnSync('poetry', ['run', 'python', '-c', [
    'import sys',
    'from datetime import date',
    'from data_lake.datasets.tushare_equity_index_futures import create_service as futures, FuturesDailyRange',
    'from data_lake.datasets.tushare_index_daily import create_service as index, IndexDailyRange',
    'day = date.fromisoformat(sys.argv[1])',
    'product, contract, code, field = sys.argv[2:]',
    'f = next(row for row in futures().export(FuturesDailyRange((product,), day, day)).records if row.contract_code == contract)',
    'i, = index().export(IndexDailyRange((code,), day, day)).records',
    'print(getattr(f, field), getattr(i, "close" if field == "settle" else field), f.delist_date)',
  ].join('\n'), sample.trade_date, product, sample.contract_code, sample.underlying_index_code, priceType],
  { cwd: root, env, encoding: 'utf8' })
  assert.equal(market.status, 0, 'The read-only DataLake comparison failed.')
  const [futures, index, last] = market.stdout.trim().split(/\s+/)
  assert.deepEqual([sample.futures_price, sample.index_reference_price, sample.delist_date], [Number(futures), Number(index), last])
}

async function checkSamples(body) {
  const state = await checkPlot(body)
  const group = body.combinations.find(item => item.id === state.traces.at(-1).uid)
  const hidden = state.traces.slice(0, -1).map(trace =>
    page.getByLabel(`显示组合 ${body.combinations.findIndex(item => item.id === trace.uid) + 1}`, { exact: true }))
  const requestCount = requests.length
  for (const control of hidden) await control.uncheck()
  await page.waitForFunction(() => document.querySelector('.js-plotly-plot').data.length === 1)
  const bin = group.histogram.findIndex(item => item.count > 0)
  const count = group.histogram[bin].count
  const started = performance.now()
  const positiveBefore = group.histogram.slice(0, bin).filter(item => item.count > 0).length
  const paths = plot().locator('.barlayer .trace.bars').last().locator('.point path')
  const boxes = await paths.evaluateAll(nodes => nodes.map(node => ({ width: node.getBBox().width, height: node.getBBox().height })))
  const nonempty = boxes.flatMap(({ width, height }, index) => width > 0 && height > 0 ? [index] : [])
  assert.ok(nonempty.length > positiveBefore)
  const mark = paths.nth(nonempty[positiveBefore])
  await mark.scrollIntoViewIfNeeded()
  const box = await mark.boundingBox()
  assert.ok(box)
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2)
  await page.getByText(`匹配 ${count} 条样本`, { exact: true }).waitFor()
  evidence.interactions.binClickMs = Math.round(performance.now() - started)
  const matches = group.sample_references.filter(ref => ref.bin_index === bin).map(ref => body.observations[ref.observation_index])
    .sort((a, b) => a.annualized_basis_rate - b.annualized_basis_rate
      || a.contract_code.localeCompare(b.contract_code) || a.trade_date.localeCompare(b.trade_date))
  const detail = page.getByRole('region', { name: '已提交样本明细' })
  const rows = detail.locator('tbody tr[data-row-key]')
  const row = rows.first()
  await row.waitFor()
  const first = matches[0]
  const fields = await row.getByRole('cell').allTextContents()
  assert.deepEqual(fields.slice(0, 5), [first.contract_code, first.underlying_index_code, first.trade_date, first.delist_date, String(first.dte)])
  assert.deepEqual(fields.slice(5, 10).map(Number), [
    first.futures_price, first.index_reference_price, first.basis, first.basis_rate, first.annualized_basis_rate,
  ])
  assert.equal(first.dte, (Date.parse(first.delist_date) - Date.parse(first.trade_date)) / 86_400_000)
  near(first.basis, first.futures_price - first.index_reference_price)
  near(first.basis_rate, first.basis / first.index_reference_price)
  near(first.annualized_basis_rate, first.basis_rate * 365 / first.dte)
  assertMarketPrices(body.product, body.price_type, first)
  evidence.checks.rawPriceComparison = true
  await page.getByRole('button', { name: '清除分箱筛选' }).click()
  await page.getByRole('button', { name: '定位最小值' }).click()
  near(Number(await row.getByRole('cell').nth(9).innerText()), group.descriptive.min)
  const sortStart = performance.now()
  await page.getByRole('button', { name: '定位最大值' }).click()
  near(Number(await row.getByRole('cell').nth(9).innerText()), group.descriptive.max)
  evidence.interactions.sortToMaximumMs = Math.round(performance.now() - sortStart)
  if (group.sample_count > 25) {
    const started = performance.now()
    await page.getByRole('button', { name: '下一页' }).click()
    await page.getByText(/^第 2 \/ /).waitFor()
    assert.ok(await rows.count() <= 25)
    evidence.interactions.samplePageMs = Math.round(performance.now() - started)
  }
  for (const [label, expected] of [['左尾排除', group.lower_excluded_count], ['右尾排除', group.upper_excluded_count]]) {
    await select('样本筛选', label)
    await page.getByText(`匹配 ${expected} 条样本`, { exact: true }).waitFor()
  }
  if (!evidence.checks.sampleDrilldown) {
    await detail.screenshot({ path: resolve(output, 'real-samples.png') })
    evidence.checks.sampleDrilldown = { combination: group.id, bin, count }
  }
  for (const control of hidden) await control.check()
  assert.equal(requests.length, requestCount)
}

async function benchmark(product, start, end, label) {
  await select('品种', product)
  await select('价格口径', 'Close')
  while (await page.getByLabel('删除组合 2', { exact: true }).count()) await page.getByLabel('删除组合 2', { exact: true }).click()
  await edit('左尾排除（%）', '2')
  await edit('右尾排除（%）', '1')
  await setWindow(1, start, end)
  for (const mode of ['Histogram', 'KDE']) {
    await select('图表模式', mode)
    await edit(mode === 'Histogram' ? '分箱宽度（百分点）' : '带宽（百分点）', '2')
    const result = await run(`${product} ${label} one ${mode}`)
    if (result.status !== 200) return result
  }
  const startYear = Number(start.slice(0, 4))
  const endYear = Number(end.slice(0, 4))
  const middleYear = Math.ceil((startYear + endYear) / 2)
  const middle = `${middleYear}-01-01` > start && `${middleYear}-01-01` < end ? `${middleYear}-01-01` : start
  for (let row = 2; row <= 4; row++) {
    await page.getByRole('button', { name: '添加组合' }).click()
    await setWindow(row, row === 4 ? middle : start, end, String(row * 10), row === 3 ? '120' : '')
  }
  for (const mode of ['Histogram', 'KDE']) {
    await select('图表模式', mode)
    const first = await requireSuccess(`${product} ${label} four ${mode}`)
    if (mode === 'Histogram' && !evidence.interactions.longBinClickMs) {
      const prior = { ...evidence.interactions }
      await checkSamples(first)
      const large = evidence.interactions
      evidence.interactions = { ...prior, longBinClickMs: large.binClickMs,
        longSortToMaximumMs: large.sortToMaximumMs, longSamplePageMs: large.samplePageMs }
    }
    const warm = await requireSuccess(`${product} ${label} four ${mode} warm`)
    assert.deepEqual(warm, first)
  }
  return { status: 200 }
}

try {
  await mkdir(output, { recursive: true })
  const config = resolve(temporary, 'vite.config.mjs')
  const browserConfig = pathToFileURL(resolve(web, 'tests/config/vite.browser.config.ts'))
  // Keep the Online Vite graph and proxy. Only this isolated runner chooses other loopback ports.
  await writeFile(config, `import base from ${JSON.stringify(browserConfig.href)}; export default { ...base,
    cacheDir: ${JSON.stringify(resolve(temporary, 'vite-cache'))},
    plugins: base.plugins.filter(plugin => plugin.name !== 'online-loopback'),
  }\n`)
  const backend = harness.start('poetry', ['run', 'python', '-c', [
    'import logging, runpy',
    'for name in ("market_research_v2.studies.futures_basis.annualized_basis_distribution", "ui_http.products.annualized_basis_distribution"):',
    '    logger = logging.getLogger(name)',
    '    logger.setLevel(logging.INFO)',
    '    logger.addHandler(logging.StreamHandler())',
    '    logger.propagate = False',
    'runpy.run_path("ui_http/scripts/api.py", run_name="__main__")',
  ].join('\n'), '--port', String(backendPort)])
  backend.stderr.on('data', chunk => {
    timingBuffer += String(chunk)
    const lines = timingBuffer.split('\n')
    timingBuffer = lines.pop() ?? ''
    for (const line of lines) {
      const match = /^([A-Za-z ]+) took (\d+\.\d+) s$/.exec(line)
      const coverage = /^(.*) coverage: (\d+) reused, (\d+) attempted, (\d+) succeeded$/.exec(line)
      if (match) timings.push({ label: match[1], ms: Number(match[2]) * 1000 })
      if (coverage) timings.push({ label: coverage[1], reused: +coverage[2], attempted: +coverage[3], succeeded: +coverage[4] })
    }
  })
  const frontend = harness.start(process.execPath, ['node_modules/vite/bin/vite.js',
    '--config', config, '--strictPort', '--port', String(frontendPort)], web)
  await harness.ready(backendOrigin + '/auth/me', backend, 401)
  await harness.ready(origin, frontend, 200)
  const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
  browser = await chromium.launch({ headless: true, ...(executablePath ? { executablePath } : {}) })
  const context = await browser.newContext({ viewport: { width: 1440, height: 1050 } })
  page = await context.newPage()
  page.setDefaultTimeout(20_000)
  cdp = await context.newCDPSession(page)
  await cdp.send('Performance.enable')
  page.on('pageerror', error => browserErrors.push(String(error)))
  page.on('request', request => {
    const path = new URL(request.url()).pathname
    if (path.startsWith('/api/')) requests.push(`${request.method()} ${path}`)
  })

  const password = randomBytes(24).toString('base64url')
  const username = 'wp2_basis_browser'
  assert.equal((await context.request.post(origin + '/auth/register', {
    headers: { Origin: origin }, data: { username, password },
  })).status(), 202)
  const userId = cli('pending').match(/[0-9a-f]{8}-[0-9a-f-]{27,}/i)?.[0]
  assert.ok(userId)
  cli('approve', userId)
  await page.goto(origin + '/research')
  await edit('用户名', username)
  await edit('密码', password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.getByRole('menuitem', { name: 'Market Research V2', exact: true }).click()
  await page.getByRole('link', { name: 'V2 导览' }).click()
  await page.getByRole('link', { name: '打开 Futures Basis' }).click()
  await page.getByRole('link', { name: '打开 Annualized Basis Distribution' }).click()
  const heading = page.getByRole('heading', { name: 'Annualized Basis Distribution', exact: true })
  await heading.waitFor()
  assert.equal(new URL(page.url()).pathname, route)
  assert.equal(await page.locator('.ant-menu-item-selected').innerText(), 'Annualized Basis Distribution')
  await page.getByRole('link', { name: 'Futures Basis', exact: true }).click()
  await page.getByRole('heading', { name: 'Futures Basis', exact: true }).waitFor()
  await page.goBack()
  await heading.waitFor()
  await page.goto(origin + route)
  const metadataResponse = page.waitForResponse(r => new URL(r.url()).pathname === executePath + '/metadata')
  await page.reload()
  const response = await metadataResponse
  assert.equal(response.headers()['cache-control'], 'no-store')
  const meta = await response.json()
  await heading.waitFor()
  assert.ok(!requests.some(request => request.startsWith('POST ')))
  const field = label => page.getByLabel(label, { exact: true })
  assert.equal(await field('最小 DTE 1').inputValue(), String(meta.defaults.min_dte))
  assert.equal(await field('最大 DTE 1').inputValue(), '')
  assert.equal(await field('开始日期 1').inputValue(), meta.products.find(item => item.product === 'IM').listing_date)
  assert.equal(await field('结束日期 1').inputValue(), meta.previous_cffex_trading_day ?? '')
  if (meta.previous_cffex_trading_day) assert.ok(meta.previous_cffex_trading_day < meta.beijing_current_date)
  else await page.getByText(/默认日历覆盖不足|默认日历不可用/).first().waitFor()
  evidence.checks.initialMetadata = { status: meta.calendar_status, current: meta.beijing_current_date,
    previous: meta.previous_cffex_trading_day }
  await select('品种', 'IF')
  assert.equal(await field('开始日期 1').inputValue(), '2010-04-16')
  await edit('开始日期 1', '2020-01-02')
  await select('品种', 'IM')
  assert.equal(await field('开始日期 1').inputValue(), '2020-01-02')
  await page.getByText(/日期早于品种上市日/).waitFor()
  assert.equal(await page.getByRole('button', { name: '执行研究' }).isDisabled(), true)
  await edit('开始日期 1', '')
  assert.equal(await field('开始日期 1').inputValue(), '2022-07-22')
  await setWindow(1, '2024-06-14', '2024-06-03', '4', '3')
  await page.getByText('结束日期必须等于或晚于开始日期。').waitFor()
  await page.getByText('最大 DTE 必须大于或等于最小 DTE。').waitFor()
  assert.equal(await page.getByRole('button', { name: '执行研究' }).isDisabled(), true)
  evidence.checks.draftValidation = true

  await setWindow(1, '2024-06-03', '2024-06-14', '30')
  await page.getByRole('button', { name: '添加组合' }).click()
  assert.equal(await field('开始日期 2').inputValue(), '2022-07-22')
  assert.equal(await field('结束日期 2').inputValue(), meta.previous_cffex_trading_day ?? '')
  await setWindow(2, '2024-06-03', '2024-06-14')
  const histogram = await requireSuccess('IM Close two real groups')
  assert.equal(histogram.chart_mode, 'histogram')
  assert.ok(histogram.combinations.every(group => group.status === 'ok'))
  const plotted = await checkPlot(histogram)
  assert.equal(plotted.traces.length, 2)
  const beforeVisibility = requests.length
  await field('显示组合 2').uncheck()
  await page.waitForFunction(() => document.querySelector('.js-plotly-plot').data.length === 1)
  assert.deepEqual((await checkPlot(histogram)).range, plotted.range)
  await field('显示组合 2').check()
  await page.waitForFunction(() => document.querySelector('.js-plotly-plot').data.length === 2)
  assert.equal(requests.length, beforeVisibility)
  await verifyZoom(histogram)
  await page.setViewportSize({ width: 560, height: 950 })
  await page.waitForFunction(length => document.querySelector('.js-plotly-plot').layout.xaxis.ticktext.length < length, plotted.tickTexts.length)
  assert.ok((await checkPlot(histogram)).tickTexts.includes('0%'))
  await page.setViewportSize({ width: 1440, height: 1050 })

  await edit('分箱宽度（百分点）', '2')
  const wider = await requireSuccess('IM wider bins')
  assert.notDeepEqual(wider.histogram_edges, histogram.histogram_edges)
  const descriptive = result => result.combinations.map(group => group.descriptive)
  assert.deepEqual(descriptive(wider), descriptive(histogram))
  for (const price of ['Open', 'High', 'Low', 'Settle']) {
    await select('价格口径', price)
    const priced = await requireSuccess(`IM ${price}`)
    assert.equal(priced.price_type, price.toLowerCase())
    assert.ok(priced.combinations.every(group => group.status === 'ok'))
  }
  evidence.checks.allPriceTypes = true
  await select('价格口径', 'Close')
  await edit('左尾排除（%）', '12')
  await edit('右尾排除（%）', '6')
  const trimmed = await requireSuccess('IM independently trimmed Histogram')
  assert.deepEqual(trimmed.observations, histogram.observations)
  assert.notDeepEqual(descriptive(trimmed), descriptive(histogram))
  assert.ok(trimmed.combinations.every(group => group.lower_excluded_count > group.upper_excluded_count && group.upper_excluded_count > 0))
  await checkPlot(trimmed)
  await page.getByLabel('年化基差分布直方图', { exact: true }).screenshot({ path: resolve(output, 'real-histogram.png') })
  await checkSamples(trimmed)

  const beforeDraft = requests.length
  const previousChart = await plotSnapshot()
  await edit('分箱宽度（百分点）', '0.000001')
  await page.getByText('参数已修改。下方结果属于上次成功提交。').waitFor()
  assert.equal(requests.length, beforeDraft)
  const failed = await run('IM unrepresentable histogram width')
  assert.equal(failed.status, 400)
  assert.equal(failed.body.error.kind, 'invalid_bin_width')
  assert.deepEqual(await plotSnapshot(), previousChart)
  await page.getByText(`匹配 ${trimmed.combinations[1].upper_excluded_count} 条样本`, { exact: true }).waitFor()
  evidence.checks.previousResultOnFailure = true

  await select('图表模式', 'KDE')
  const kde = await requireSuccess('IM trimmed KDE')
  assert.equal(kde.chart_mode, 'kde')
  assert.equal(kde.kde_grid.length, 513)
  assert.deepEqual(descriptive(kde), descriptive(trimmed))
  assert.deepEqual(kde.observations, trimmed.observations)
  await verifyZoom(kde)
  await edit('带宽（百分点）', '2')
  const smoother = await requireSuccess('IM changed bandwidth')
  assert.notDeepEqual(smoother.kde_grid, kde.kde_grid)
  assert.notDeepEqual(smoother.combinations[0].kde_density, kde.combinations[0].kde_density)
  assert.deepEqual(descriptive(smoother), descriptive(kde))
  await checkPlot(smoother)
  await page.getByLabel('年化基差分布 KDE', { exact: true }).screenshot({ path: resolve(output, 'real-kde.png') })
  await page.getByLabel('删除组合 2', { exact: true }).click()
  await edit('最小 DTE 1', '9999')
  await page.getByText(/超出上次观测范围/).waitFor()
  const empty = await requireSuccess('IM legal empty sample')
  assert.equal(empty.combinations[0].status, 'empty')
  await page.getByText('无样本', { exact: true }).waitFor()
  assert.ok(trimmed.combinations.every(group => group.effective_rate_range.max < 0))
  await select('品种', 'IF')
  await select('图表模式', 'Histogram')
  await setWindow(1, '2024-01-02', '2024-01-05')
  await edit('分箱宽度（百分点）', '2')
  const positive = await requireSuccess('IF all-positive numeric interval')
  assert.ok(positive.combinations[0].effective_rate_range.min > 0)
  await checkPlot(positive)
  await setWindow(1, '2024-01-02', '2024-02-05')
  const mixed = await requireSuccess('IF zero on an interior bin boundary')
  assert.ok(mixed.histogram_edges.indexOf(0) > 0 && mixed.histogram_edges.indexOf(0) < mixed.histogram_edges.length - 1)
  const mixedPlot = await checkPlot(mixed)
  const [left, right] = mixedPlot.range
  const ticks = Array.from({ length: 11 }, (_, index) => left + index * (right - left) / 10)
  assert.ok(mixedPlot.tickValues.filter(value => value !== 0).every(value =>
    ticks.some(tick => Math.abs(value - tick) < 1e-12)))
  evidence.checks.realMarketData = true
  evidence.checks.axis = { negativeOnly: true, positiveOnly: true, interiorZeroBoundary: true, ticks: mixedPlot.tickValues.length }

  // The complete cached overlap is also a performance fallback if provider coverage is incomplete.
  const cachedStart = '2024-01-01', cachedEnd = meta.previous_cffex_trading_day ?? '2026-09-25'
  for (const product of ['IF', 'IM']) {
    const measured = await benchmark(product, cachedStart, cachedEnd, 'representative')
    if (measured.status !== 200) evidence.verificationGaps.push(`${product} representative history incomplete: ${measured.body.error.kind}`)
  }

  let end = meta.previous_cffex_trading_day
  if (!end) {
    await select('品种', 'IM')
    while (await field('删除组合 2').count()) await field('删除组合 2').click()
    const recent = new Date(Date.parse(meta.beijing_current_date) - 10 * 86_400_000).toISOString().slice(0, 10)
    await setWindow(1, recent, '')
    const resolved = await run('Bounded calendar preparation with a default end')
    if (resolved.status === 200) end = resolved.body.combinations[0].effective_window.end_date
    else evidence.verificationGaps.push(`Current calendar proof: ${resolved.body.error.kind} (${resolved.body.error.stage})`)
    const latest = await context.request.get(origin + executePath + '/metadata')
    if (latest.ok()) {
      const refreshed = await latest.json()
      end ??= refreshed.previous_cffex_trading_day
      evidence.checks.afterCalendarPreparation = refreshed.calendar_status
      if (refreshed.previous_cffex_trading_day) {
        await page.reload()
        assert.equal(await field('结束日期 1').inputValue(), refreshed.previous_cffex_trading_day)
      }
    }
  }
  for (const product of ['IF', 'IM']) {
    const start = meta.products.find(item => item.product === product).listing_date
    const result = await benchmark(product, start, end ?? cachedEnd, 'from listing')
    if (result.status !== 200) evidence.verificationGaps.push(`${product} from listing: ${result.body.error.kind} (${result.body.error.stage})`)
  }
  assert.deepEqual(browserErrors, [])
  if (evidence.verificationGaps.length) process.exitCode = 2
} catch (error) {
  evidence.error = String(error)
  await page?.screenshot({ path: resolve(output, 'acceptance-error.png') }).catch(() => {})
  throw error
} finally {
  await harness.save({ ...evidence, requests }, browserErrors)
  await browser?.close()
  await harness.stop()
  await rm(temporary, { recursive: true, force: true })
}
