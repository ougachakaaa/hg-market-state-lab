// Real Chromium and Plotly. Default mode uses authenticated synthetic Snapshot services.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'
import { onlineHarness, unusedPort } from './online_harness.mjs'
import { preview } from 'vite'
import { compileDemo, preflight } from '../../demo/build/build.mjs'

const root = fileURLToPath(new URL('../../../', import.meta.url))
const output = resolve(root, 'ui_web/.build/calendar-spread-acceptance')
const mode = process.argv[2] ?? 'fixture'
assert.ok(['fixture', 'real', 'demo'].includes(mode))
const route = '/data/futures-calendar-spread'
const endpoint = '/api' + route
const report = { mode, requests: [], checks: [], pageErrors: [], screenshots: [] }
let browser, page
await mkdir(output, { recursive: true })

const waitResponse = (path, date) => page.waitForResponse(response => {
  const url = new URL(response.url())
  return url.pathname === path && (!date || url.searchParams.get('trade_date') === date)
})
const graph = () => page.locator('.js-plotly-plot')
const selectedDate = () => page.locator('main time').textContent()
const view = () => graph().evaluate(gd => gd._fullLayout.xaxis.range.map(value => Math.round(gd._fullLayout.xaxis.d2c(value))))
const selectedStyle = () => graph().evaluate(gd => gd.data.filter(trace => trace.line.width > 2).map(trace => trace.uid))
const screenshot = async name => {
  const path = resolve(output, mode + '-' + name + '.png')
  await page.screenshot({ path, fullPage: true })
  report.screenshots.push(path)
}
function chartPosition(date, series) {
  return graph().evaluate((gd, { date, series }) => {
    const { xaxis, yaxis } = gd._fullLayout
    const bounds = gd.getBoundingClientRect()
    return {
      x: bounds.left + xaxis._offset + xaxis.d2p(date),
      y: bounds.top + yaxis._offset + (series
        ? yaxis.d2p(gd.data.find(trace => trace.uid === series).y[gd.data.find(trace => trace.uid === series).x.indexOf(date)])
        : 8),
    }
  }, { date, series })
}
const plotBox = () => graph().locator('.nsewdrag').boundingBox()
async function drag(box, from, to) {
  assert.ok(box)
  await page.mouse.move(box.x + box.width * from, box.y + box.height / 2)
  await page.mouse.down()
  await page.mouse.move(box.x + box.width * to, box.y + box.height / 2, { steps: 10 })
  await page.mouse.up()
}
async function changeViewport(action, name) {
  const old = await view()
  const count = report.requests.length
  const selected = await selectedDate()
  const highlighted = await selectedStyle()
  const started = performance.now()
  await action()
  await page.waitForFunction(previous =>
    {
      const axis = document.querySelector('.js-plotly-plot')._fullLayout.xaxis
      return axis.range.some((value, i) => Math.abs(axis.d2c(value) - previous[i]) >= 1)
    }, old, { timeout: 6500 })
  assert.equal(await selectedDate(), selected)
  assert.deepEqual(await selectedStyle(), highlighted)
  assert.equal(report.requests.length, count)
  report[name + 'Ms'] = Math.round(performance.now() - started)
}
async function product(code) {
  await page.getByRole('combobox', { name: '品种', exact: true }).click()
  await page.locator('.ant-select-item-option[title^="' + code + '"]').click()
}

async function verifyOnline(origin) {
  const historyResponse = waitResponse(endpoint + '/history')
  const initialDaily = waitResponse(endpoint)
  const start = performance.now()
  await product('IM')
  const historyHttp = await historyResponse
  const history = await historyHttp.json()
  const dates = history.selectable_trade_dates
  assert.ok(dates.length > 3)
  assert.ok(history.series.length > 1)
  report.history = {
    httpMs: Math.round(performance.now() - start), bytes: (await historyHttp.body()).length,
    window: history.read_window, ranges: history.calendar_covered_ranges, coverage: history.coverage_status,
    first: dates[0], last: dates.at(-1), contracts: history.series.length,
    observations: history.series.reduce((sum, curve) => sum + curve.observations.length, 0),
  }
  const firstDaily = await initialDaily
  assert.match(firstDaily.url(), new RegExp('trade_date=' + dates.at(-1) + '$'))
  await graph().locator('.nsewdrag').waitFor()
  await page.waitForFunction(() => performance.getEntriesByName('calendar-spread: chart first render').length > 0)
  report.firstRenderMs = await page.evaluate(() => Math.round(performance.getEntriesByName('calendar-spread: chart first render').at(-1).duration))
  assert.equal(await selectedDate(), dates.at(-1))
  assert.deepEqual(await selectedStyle(), [])
  assert.deepEqual(await graph().evaluate(gd => gd.data.map(trace => trace.uid)), history.series.map(curve => curve.contract_code))
  if (firstDaily.ok()) {
    await page.getByText('已查询数据', { exact: true }).waitFor()
    assert.equal(await page.locator('.ant-table-tbody tr.ant-table-row').count(), 10)
  } else {
    assert.equal(mode, 'real')
    await page.getByText('单日数据暂不可用', { exact: true }).waitFor()
  }

  const initialRange = await view()
  const date = dates[Math.floor(dates.length / 2)]
  const visibleCurve = history.series.find(curve => curve.observations.some(point => point.trade_date === date))
  const point = await chartPosition(date, visibleCurve.contract_code)
  const dailyAtPoint = waitResponse(endpoint, date)
  const selectStart = performance.now()
  await page.mouse.move(point.x, point.y)
  const hover = graph().locator('.hovertext')
  await hover.waitFor()
  for (const label of ['期货收盘价', '标的指数收盘价', '剩余到期天数', '年化基差比例']) {
    assert.ok((await hover.textContent()).includes(label))
  }
  assert.equal(report.requests.length, 2, 'hover does not request')
  await page.mouse.click(point.x, point.y)
  await dailyAtPoint
  report.selectionHttpMs = Math.round(performance.now() - selectStart)
  assert.equal(await selectedDate(), date)
  assert.deepEqual(await selectedStyle(), [visibleCurve.contract_code])
  assert.deepEqual(await view(), initialRange)

  const repeat = await chartPosition(date, visibleCurve.contract_code)
  await page.mouse.click(repeat.x, repeat.y)
  assert.equal(report.requests.length, 3, 'same date does not request again')
  const blankDate = dates[Math.floor(dates.length / 3)]
  assert.notEqual(blankDate, date)
  const blank = await chartPosition(blankDate)
  const blankDaily = waitResponse(endpoint, blankDate)
  await page.mouse.click(blank.x, blank.y)
  await blankDaily
  assert.equal(await selectedDate(), blankDate)
  assert.deepEqual(await selectedStyle(), [visibleCurve.contract_code])
  assert.deepEqual(await view(), initialRange)
  await screenshot('desktop')

  await graph().locator('[data-title="Zoom"]').click()
  await changeViewport(async () => drag(await plotBox(), 0.18, 0.83), 'zoom')
  await graph().locator('[data-title="Pan"]').click()
  await changeViewport(async () => drag(await plotBox(), 0.45, 0.55), 'pan')
  await changeViewport(async () => drag(await graph().locator('.rangeslider-slidebox').boundingBox(), 0.5, 0.58), 'rangeSlider')
  const zoomed = await view()
  await page.getByText('绝对基差（点）', { exact: true }).click()
  await graph().getByText('绝对基差（点）', { exact: true }).waitFor()
  assert.deepEqual(await view(), zoomed)
  assert.equal(await selectedDate(), blankDate)
  assert.deepEqual(await selectedStyle(), [visibleCurve.contract_code])
  assert.equal(report.requests.length, 4)
  assert.ok(report.requests.every(request => request.startsWith('GET ')))

  await page.setViewportSize({ width: 760, height: 850 })
  await page.waitForFunction(() => {
    const plot = document.querySelector('.js-plotly-plot')
    return Math.abs(plot._fullLayout.width - plot.parentElement.clientWidth) <= 1
      && plot.getBoundingClientRect().height >= plot._fullLayout.height
  })
  assert.ok(await page.locator('main').evaluate(main => main.scrollWidth <= main.clientWidth + 1), 'workspace fits narrow viewport')
  const chartBottom = (await graph().boundingBox()).y + (await graph().boundingBox()).height
  assert.ok((await page.locator('main time').boundingBox()).y >= chartBottom)
  await screenshot('narrow')
  if (await page.getByText('已查询数据', { exact: true }).count()) {
    await page.getByText('已查询数据', { exact: true }).scrollIntoViewIfNeeded()
    await screenshot('daily')
  }
  report.checks.push('Real Plotly curves, hover, curve and blank-area clicks, linked GETs, pan, zoom, range slider, metric retention and narrow layout')

  if (mode === 'fixture') {
    const ihHistory = waitResponse(endpoint + '/history')
    const ihDaily = waitResponse(endpoint)
    await product('IH')
    assert.equal((await ihHistory).status(), 200)
    assert.equal((await ihDaily).status(), 200)
    const imDaily = waitResponse(endpoint)
    await product('IM')
    assert.equal((await imDaily).status(), 200)
    assert.equal(report.requests.filter(request => request === 'GET ' + endpoint + '/history?product_code=IM').length, 1)
    assert.equal(await selectedDate(), dates.at(-1))
    assert.deepEqual(await selectedStyle(), [])
    for (const [path, title] of [['/data/mo-option-chain', 'MO Option Chain'], ['/data/mo-premium-plane', 'MO Premium Plane']]) {
      await page.goto(origin + '/data')
      await page.getByRole('button', { name: '打开 ' + title, exact: true }).click()
      await page.waitForURL(url => url.pathname === path)
      await page.getByText('请选择观察日期，选择后自动加载。').waitFor()
    }
    await page.goto(origin + '/research/v2')
    await page.getByRole('heading', { name: 'Market Research V2', exact: true }).waitFor()
    await page.goto(origin + route)
    await page.getByRole('heading', { name: '股指期货跨期价差', exact: true }).waitFor()
    await page.getByRole('button', { name: '退出登录', exact: true }).click()
    await page.getByRole('button', { name: '登录', exact: true }).waitFor()
    report.checks.push('Authenticated workspace, product cache, fresh navigation, other entry points and logout')
  } else {
    const historyByDate = new Map()
    for (const curve of history.series) {
      for (const observation of curve.observations) {
        if (!historyByDate.has(observation.trade_date)) historyByDate.set(observation.trade_date, new Map())
        historyByDate.get(observation.trade_date).set(curve.contract_code, observation)
      }
    }
    report.realComparisons = []
    for (const sample of [...new Set([dates.at(-1), date, blankDate, dates[Math.floor(dates.length * 0.75)], dates[1]])]) {
      const response = await page.request.get(origin + endpoint + '?product_code=IM&trade_date=' + sample)
      const day = await response.json()
      const matched = []
      for (const row of day.futures_spot_comparisons ?? []) {
        const observation = historyByDate.get(sample).get(row.futures?.contract_code)
        if (!observation || row.outcome !== 'valid') continue
        assert.deepEqual(
          [row.futures.close, row.underlying_index.close, row.remaining_days, row.signed_spread, row.annualized_spread_ratio],
          [observation.futures_price, observation.underlying_price, observation.dte_days, observation.signed_spread, observation.annualized_spread_ratio],
        )
        matched.push(row.futures.contract_code)
      }
      report.realComparisons.push({ date: sample, status: response.status(), matched })
    }
    assert.ok(report.realComparisons.filter(sample => sample.matched.length).length >= 2, 'real cache supports comparisons on multiple dates')
  }
}

async function runFixture() {
  const temporary = await mkdtemp(resolve(tmpdir(), 'calendar-spread-wp3-'))
  const backendPort = await unusedPort()
  const frontendPort = await unusedPort()
  const origin = 'http://127.0.0.1:' + frontendPort
  const env = { ...process.env, LAB_AUTH_MODE: 'loopback-http', LAB_AUTH_ORIGIN: origin,
    LAB_AUTH_JWT_SECRET: randomBytes(32).toString('base64url'), LAB_AUTH_DB_PATH: resolve(temporary, 'auth.sqlite3'),
    LAB_BACKTESTING_RUN_ROOT: resolve(temporary, 'runs'), LAB_BROWSER_VITE_CACHE: resolve(temporary, 'vite-cache'),
    LAB_BROWSER_API_ORIGIN: 'http://127.0.0.1:' + backendPort }
  const harness = onlineHarness(env, root, output)
  function cli(...args) {
    const result = spawnSync('poetry', ['run', 'lab', 'auth', ...args], { cwd: root, env, encoding: 'utf8' })
    assert.equal(result.status, 0, result.stderr)
    return result.stdout
  }
  try {
    const backend = harness.start('poetry', ['run', 'python', '-m', 'uvicorn', '--app-dir', 'ui_web/tests/fixtures', 'calendar_spread_browser_app:create_app', '--factory', '--host', '127.0.0.1', '--port', String(backendPort), '--no-proxy-headers'])
    const frontend = harness.start(process.execPath, ['node_modules/vite/bin/vite.js', '--config', 'tests/config/vite.browser.config.ts', '--strictPort', '--port', String(frontendPort)], resolve(root, 'ui_web'))
    await harness.ready(env.LAB_BROWSER_API_ORIGIN + '/auth/me', backend, 401)
    await harness.ready(origin, frontend, 200)
    assert.equal((await page.request.get(origin + endpoint + '/history?product_code=IM')).status(), 401)
    await page.goto(origin + route)
    await page.getByRole('button', { name: '登录', exact: true }).waitFor()
    const password = randomBytes(24).toString('base64url')
    const username = 'wp3_browser'
    assert.equal((await page.request.post(origin + '/auth/register', { headers: { Origin: origin }, data: { username, password } })).status(), 202)
    const id = cli('pending').match(/[0-9a-f]{8}-[0-9a-f-]{27,}/i)?.[0]
    assert.ok(id)
    cli('approve', id)
    await page.getByLabel('用户名', { exact: true }).fill(username)
    await page.getByLabel('密码', { exact: true }).fill(password)
    await page.getByRole('button', { name: '登录', exact: true }).click()
    await verifyOnline(origin)
  } catch (error) {
    await screenshot('failure').catch(() => {})
    throw error
  } finally {
    await harness.save(report.checks, report.pageErrors)
    await harness.stop()
    await rm(temporary, { recursive: true, force: true })
  }
}

async function runDemo() {
  const web = resolve(root, 'ui_web')
  const bundles = resolve(web, 'demo/bundles')
  const artifact = resolve(output, 'static-preview')
  await preflight(bundles)
  await compileDemo(bundles, artifact)
  const server = await preview({ configFile: false, root: web, base: '/hg-market-state-lab/',
    publicDir: false, envDir: false, build: { outDir: artifact },
    preview: { host: '127.0.0.1', port: await unusedPort(), strictPort: true } })
  try {
    const actual = JSON.parse(await readFile(new URL('../../demo/bundles/calendar_spread_daily.json', import.meta.url), 'utf8')).result
    await page.goto(server.resolvedUrls.local[0] + '#' + route)
    await page.getByText('已查询数据', { exact: true }).waitFor()
    await page.getByText(/静态快照不会获取实时行情/).waitFor()
    assert.ok((await page.locator('main').textContent()).includes(actual.request.trade_date))
    const expectedRows = actual.day.observations.length + (actual.futures_spot_comparisons?.length ?? 0)
    assert.equal(await page.locator('.ant-table-tbody tr.ant-table-row').count(), expectedRows)
    if (!actual.futures_spot_comparisons) await page.getByText('历史数据包未提供期现比较结果', { exact: true }).waitFor()
    assert.equal(await graph().count(), 0)
    for (const label of ['复制原始 JSON', '复制上下文 JSON', '导出 CSV', '导出上下文 JSON']) {
      await page.getByRole('button', { name: label, exact: true }).waitFor()
    }
    const downloading = page.waitForEvent('download')
    await page.getByRole('button', { name: '导出上下文 JSON', exact: true }).click()
    const downloaded = JSON.parse(await readFile(await (await downloading).path(), 'utf8'))
    assert.deepEqual(downloaded.data, actual)
    assert.deepEqual(report.requests, [])
    await screenshot('snapshot')
    report.checks.push('Committed Bundle, provenance, shared daily rows, exact JSON export and zero API/Auth requests')
  } finally {
    await new Promise((done, reject) => server.httpServer.close(error => error ? reject(error) : done()))
  }
}

try {
  browser = await chromium.launch({ headless: true, ...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH } : {}) })
  page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
  page.setDefaultTimeout(20_000)
  page.on('pageerror', error => report.pageErrors.push(String(error)))
  page.on('request', request => {
    const url = new URL(request.url())
    if (url.pathname.startsWith(endpoint) || (mode === 'demo' && /^\/(?:api|auth)(?:\/|$)/.test(url.pathname))) {
      report.requests.push(request.method() + ' ' + url.pathname + url.search)
    }
  })
  if (mode === 'demo') await runDemo()
  else if (mode === 'fixture') await runFixture()
  else {
    await page.goto('http://127.0.0.1:5173' + route)
    await verifyOnline('http://127.0.0.1:5173')
  }
  assert.deepEqual(report.pageErrors, [])
  report.result = 'PASS'
  console.log(JSON.stringify(report, null, 2))
} catch (error) {
  report.result = 'FAIL'
  report.error = String(error)
  if (page && mode !== 'fixture') await screenshot('failure').catch(() => {})
  throw error
} finally {
  await writeFile(resolve(output, mode + '.json'), JSON.stringify(report, null, 2) + '\n')
  await browser?.close()
}
