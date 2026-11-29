// Formal Online Workspace and DataLake services, with no intercepted market responses.
import assert from 'node:assert/strict'
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'
import { onlineHarness } from './online_harness.mjs'

const root = fileURLToPath(new URL('../../../', import.meta.url))
const output = resolve(root, 'ui_web/.build/acceptance/annualized-basis-distribution')
const temporary = await mkdtemp(resolve(tmpdir(), 'annualized-basis-browser-'))
const env = {
  ...process.env, LAB_AUTH_MODE: 'local',
  LAB_FUTURES_BASIS_RUN_ROOT: resolve(temporary, 'previous-research-runs'),
  LAB_BACKTESTING_RUN_ROOT: resolve(temporary, 'backtesting-runs'),
}
const origin = 'http://127.0.0.1:5173'
const route = '/research/v2/futures-basis/annualized-basis-distribution'
const harness = onlineHarness(env, root, output)
const requests = []
const browserErrors = []
const dataLakeTiming = []
const evidence = { executions: [], navigation: false, realMarketData: 'unverified' }
let browser
let page
let timingBuffer = ''

try {
  await mkdir(output, { recursive: true })
  // Enable only the Case's diagnostic timing logger, then run the official launcher.
  const backend = harness.start('poetry', ['run', 'python', '-c', [
    'import logging, runpy',
    'logger = logging.getLogger("market_research_v2.studies.futures_basis.annualized_basis_distribution.data")',
    'logger.setLevel(logging.INFO)',
    'logger.addHandler(logging.StreamHandler())',
    'logger.propagate = False',
    'runpy.run_path("ui_http/scripts/api.py", run_name="__main__")',
  ].join('\n')])
  backend.stderr.on('data', chunk => {
    timingBuffer += String(chunk)
    const lines = timingBuffer.split('\n')
    timingBuffer = lines.pop() ?? ''
    for (const line of lines) {
      if (/^(Futures|Index) Daily (ensure|export) (took \d+\.\d+ s|coverage: \d+ reused, \d+ attempted, \d+ succeeded)$/.test(line)) {
        dataLakeTiming.push(line)
      }
    }
  })
  const frontend = harness.start('poetry', ['run', 'lab', 'serve', 'frontend'])
  await harness.ready('http://127.0.0.1:8011/auth/mode', backend, 200)
  await harness.ready(origin, frontend, 200)
  const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
  browser = await chromium.launch({ headless: true, ...(executablePath ? { executablePath } : {}) })
  page = await browser.newPage({ viewport: { width: 1440, height: 1050 } })
  page.on('pageerror', error => browserErrors.push(String(error)))
  page.on('request', request => {
    if (new URL(request.url()).pathname === '/api' + route) requests.push(request)
  })
  await page.goto(origin + '/research')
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
  await page.goForward()
  await page.getByRole('heading', { name: 'Futures Basis', exact: true }).waitFor()
  await page.goto(origin + route)
  await heading.waitFor()
  await page.reload()
  await heading.waitFor()
  assert.equal(requests.length, 0)
  assert.equal(await page.getByLabel('最小 DTE 1', { exact: true }).inputValue(), '4')
  assert.equal(await page.getByLabel('开始日期 1', { exact: true }).inputValue(), '')
  evidence.navigation = true

  const runButton = page.getByRole('button', { name: '执行研究', exact: true })
  async function edit(label, value) {
    await page.getByLabel(label, { exact: true }).fill(value)
  }
  async function run(name, button = runButton) {
    const before = performance.now()
    const timingStart = dataLakeTiming.length
    const [response] = await Promise.all([
      page.waitForResponse(response => new URL(response.url()).pathname === '/api' + route, { timeout: 180_000 }),
      button.click(),
    ])
    const body = await response.json()
    evidence.executions.push({
      name, durationMs: Math.round(performance.now() - before), status: response.status(),
      cacheControl: response.headers()['cache-control'],
      dataLake: dataLakeTiming.slice(timingStart),
      ...(response.ok() ? {
        sampleCounts: body.combinations.map(combination => combination.sample_count),
        combinationStatuses: body.combinations.map(combination => combination.status),
        bins: Math.max(0, body.histogram_edges.length - 1),
      } : { error: body.error.kind, detail: body.error.detail }),
    })
    return { status: response.status(), body }
  }
  async function requireSuccess(name) {
    const { status, body } = await run(name)
    assert.equal(status, 200, JSON.stringify(body.error ?? {}))
    await page.getByText('已提交结果', { exact: true }).waitFor()
    return body
  }
  async function price(label) {
    const selector = page.getByRole('combobox', { name: '价格口径', exact: true })
    await selector.click()
    await page.locator('.ant-select-item-option').filter({ hasText: new RegExp(`^${label}$`) }).click()
  }

  await edit('开始日期 1', '2024-06-03')
  await edit('结束日期 1', '2024-06-14')
  const real = await run('IM Close initial window')
  if (real.status === 200) {
    assert.ok(real.body.combinations[0].sample_count > 0)
    const warm = await requireSuccess('IM Close identical window')
    assert.deepEqual(warm, real.body)
    await edit('结束日期 1', '2024-06-07')
    const short = await requireSuccess('Shortened date window')
    assert.ok(short.combinations[0].sample_count < warm.combinations[0].sample_count)
    await edit('最小 DTE 1', '30')
    const filtered = await requireSuccess('Narrower DTE window')
    assert.ok(filtered.combinations[0].sample_count < short.combinations[0].sample_count)

    await page.getByRole('button', { name: '添加组合' }).click()
    await edit('组合名称 1', 'DTE ≥ 30')
    await edit('组合名称 2', 'DTE ≥ 4')
    await edit('开始日期 2', '2024-06-03')
    await edit('结束日期 2', '2024-06-07')
    const combined = await requireSuccess('Two overlapping groups')
    assert.ok(combined.combinations.every(combination => combination.status === 'ok'))
    const plot = page.locator('.js-plotly-plot')
    const traceCount = count => page.waitForFunction(expected =>
      document.querySelector('.js-plotly-plot')?.data?.length === expected, count)
    await traceCount(2)
    const categoryDomain = await plot.evaluate(element => element._fullLayout.xaxis.categoryarray)
    const before = requests.length
    await page.getByLabel('显示组合 2', { exact: true }).uncheck()
    await traceCount(1)
    assert.deepEqual(await plot.evaluate(element => element._fullLayout.xaxis.categoryarray), categoryDomain)
    assert.equal(await page.getByRole('cell', { name: '● DTE ≥ 4' }).count(), 0)
    await page.getByLabel('显示组合 2', { exact: true }).check()
    await traceCount(2)
    assert.equal(requests.length, before)

    await edit('分箱宽度（百分点）', '2')
    await page.getByText('参数已修改。下方结果属于上次成功提交。').waitFor()
    const wider = await requireSuccess('Wider bins')
    assert.notDeepEqual(wider.histogram_edges, combined.histogram_edges)
    assert.deepEqual(wider.combinations.map(group => group.descriptive), combined.combinations.map(group => group.descriptive))
    await page.locator('[aria-label="年化基差分布直方图"]').screenshot({ path: resolve(output, 'real-histogram.png') })
    await page.getByText('描述性统计', { exact: true }).scrollIntoViewIfNeeded()
    await page.screenshot({ path: resolve(output, 'real-statistics.png') })

    for (const label of ['Open', 'High', 'Low', 'Settle']) {
      await price(label)
      const priced = await requireSuccess(`IM ${label}`)
      assert.equal(priced.price_type, label.toLowerCase())
      assert.ok(priced.combinations.every(combination => combination.status === 'ok'))
    }
    evidence.realMarketData = 'verified'
  } else {
    assert.ok(['upstream_unavailable', 'coverage_insufficient'].includes(real.body.error?.kind))
    evidence.realMarketData = real.body.error.kind
    await page.getByRole('button', { name: '重试此请求' }).waitFor()
    await page.screenshot({ path: resolve(output, 'upstream-feedback.png') })
    await page.getByRole('button', { name: '添加组合' }).click()
  }

  await page.getByLabel('删除组合 2', { exact: true }).click()
  assert.equal(await page.getByLabel('组合名称 2', { exact: true }).count(), 0)
  await edit('开始日期 1', '2020-01-02')
  await edit('结束日期 1', '2020-01-01')
  assert.equal((await run('Reversed date bounds')).status, 400)
  assert.equal((await run('Manual retry of invalid request', page.getByRole('button', { name: '重试此请求' }))).status, 400)
  await edit('开始日期 1', '')
  const empty = await requireSuccess('Legal pre-listing empty window')
  assert.equal(empty.combinations[0].status, 'empty')
  await page.getByText('无样本', { exact: true }).waitFor()
  await page.screenshot({ path: resolve(output, 'legal-empty.png') })
  assert.deepEqual(browserErrors, [])
  if (evidence.realMarketData !== 'verified') process.exitCode = 2
} catch (error) {
  evidence.error = String(error)
  await page?.screenshot({ path: resolve(output, 'acceptance-error.png') }).catch(() => {})
  throw error
} finally {
  await writeFile(resolve(output, 'diagnostics.json'), JSON.stringify({
    ...evidence, browserErrors, requests: requests.length, dataLakeTiming,
  }, null, 2) + '\n')
  await browser?.close()
  await harness.stop()
  await rm(temporary, { recursive: true, force: true })
}
