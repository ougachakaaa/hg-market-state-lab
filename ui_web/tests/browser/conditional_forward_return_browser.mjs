// Browser interaction and request timing against the composed application with controlled quotes.
import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import { mkdir, mkdtemp, realpath, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { basename, dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'
import { onlineHarness, unusedPort } from './online_harness.mjs'

const root = fileURLToPath(new URL('../../../', import.meta.url))
const web = resolve(root, 'ui_web')
const output = resolve(web, '.build/acceptance/conditional-forward-return')
const temporary = await mkdtemp(resolve(tmpdir(), 'conditional-forward-return-'))
const backendPort = await unusedPort()
let frontendPort = await unusedPort()
while (frontendPort === backendPort) frontendPort = await unusedPort()
const backendOrigin = 'http://127.0.0.1:' + backendPort
const origin = 'http://127.0.0.1:' + frontendPort
const route = '/research/v2/futures-basis/conditional-forward-return'
const execute = '/api' + route
const env = {
  ...process.env, LAB_AUTH_MODE: 'local', LAB_AUTH_ORIGIN: origin,
  LAB_AUTH_JWT_SECRET: randomBytes(32).toString('base64url'), LAB_AUTH_DB_PATH: resolve(temporary, 'auth.sqlite3'),
  LAB_BROWSER_API_ORIGIN: backendOrigin, LAB_BROWSER_VITE_CACHE: resolve(temporary, 'vite-cache'),
  LAB_BACKTESTING_RUN_ROOT: resolve(temporary, 'backtesting-runs'),
}
const harness = onlineHarness(env, root, output)
const evidence = { source: 'controlled quotes', interactions: {}, performance: [] }
const browserErrors = []
const chartTiming = []
let browser
let pending = ''

const fixture = String.raw`
from datetime import date, timedelta
from runpy import run_path
from time import perf_counter
from types import SimpleNamespace

from market_research_v2.studies.futures_basis.conditional_forward_return import case, data

small = date(2024, 6, 3)
large = date(2024, 7, 1)
data.today = lambda: date(2024, 10, 1)
data.MarketData.upper_bound = lambda self, day, **kwargs: small

def dates(self, start, end, execution, horizon):
    entry = end or small
    terminal = entry + timedelta(days=horizon + 8)
    return data.Dates(
        data.Window(entry, entry), (entry,), data.Window(entry, terminal),
        terminal, {entry: terminal}, (entry, terminal),
    )

def futures(self, product, schedule, window):
    entry, terminal = window.start_date, window.end_date
    quantity = 50_000 if entry == large else 1_000
    quotes = {}
    for i in range(quantity):
        code = f"IM{i:05}.CFX"
        close = 64 if i % 4 != 0 else 128
        move = ((i % 61) - 30) / 8 + (0.5 if close == 64 else 0)
        for day, px in ((entry, close), (terminal, close + move)):
            quotes[code, day] = SimpleNamespace(
                contract_code=code, trade_date=day, close=px,
                delist_date=entry + timedelta(days=100), list_date=small,
                underlying_index_code="000852.SH",
            )
    return quotes, "000852.SH"

data.MarketData.dates = dates
data.MarketData.futures = futures
data.MarketData.index = lambda self, code, window: {
    window.start_date: SimpleNamespace(close=64),
    window.end_date: SimpleNamespace(close=65),
}
original = case.project_distribution

def timed(trace, chart):
    start = perf_counter()
    result = original(trace, chart)
    print(f"WP2_CHART {chart.mode} {len(trace)} {(perf_counter()-start)*1000:.3f}", flush=True)
    return result

case.project_distribution = timed
run_path("ui_http/scripts/api.py", run_name="__main__")
`

async function runPage(page, buttonName) {
  const response = page.waitForResponse(reply => new URL(reply.url()).pathname === execute && reply.request().method() === 'POST')
  await page.getByRole('button', { name: buttonName, exact: true }).click()
  const reply = await response
  assert.equal(reply.status(), 200)
  return { body: await reply.json(), request: reply.request().postDataJSON() }
}

try {
  await mkdir(output, { recursive: true })
  const python = resolve(root, process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
  const backend = harness.start(python, ['-c', fixture, '--port', String(backendPort)])
  backend.stdout.on('data', chunk => {
    const lines = (pending + String(chunk)).split('\n')
    pending = lines.pop() ?? ''
    for (const line of lines) {
      const match = /^WP2_CHART (histogram|kde) (\d+) (\d+\.\d+)\s*$/.exec(line)
      if (match) chartTiming.push({ mode: match[1], samples: Number(match[2]), chartMs: Number(match[3]) })
    }
  })
  const frontend = harness.start(process.execPath, [
    'node_modules/vite/bin/vite.js', '--config', 'tests/config/vite.browser.config.ts',
    '--strictPort', '--port', String(frontendPort),
  ], web)
  await harness.ready(backendOrigin + '/auth/mode', backend, 200)
  await harness.ready(origin, frontend, 200)
  const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
  browser = await chromium.launch({ headless: true, ...(executablePath ? { executablePath } : {}) })
  const context = await browser.newContext({ viewport: { width: 1440, height: 1050 }, colorScheme: 'dark' })
  const headers = { Origin: backendOrigin, 'Content-Type': 'application/json' }
  const page = await context.newPage()

  // The isolated Vite port is outside Local Access's fixed browser origin.
  // Relay only these test requests to the composed backend's own loopback origin.
  await page.route(url => url.origin === origin
    && (url.pathname === '/auth/mode' || url.pathname.startsWith(execute)), async intercepted => {
    const request = intercepted.request()
    const url = new URL(request.url())
    const response = await fetch(backendOrigin + url.pathname.replace(/^\/api/, '') + url.search, {
      method: request.method(), headers, body: request.postData() ?? undefined,
      signal: AbortSignal.timeout(25_000),
    })
    await intercepted.fulfill({
      status: response.status, contentType: 'application/json', body: Buffer.from(await response.arrayBuffer()),
    })
  })
  page.setDefaultTimeout(30_000)
  page.on('pageerror', error => browserErrors.push(String(error)))
  await page.goto(origin + route)
  const lower = page.getByLabel('年化 Basis 下限（%）')
  const upper = page.getByLabel('年化 Basis 上限（%）')
  const horizon = page.getByLabel('固定持有周期（CFFEX 开市日）')
  await lower.fill('-200')
  await upper.fill('0')
  await horizon.fill('20')

  const histogram = await runPage(page, '执行研究')
  assert.equal(histogram.body.benchmark.sample_count, 1000)
  assert.equal(histogram.body.conditional.sample_count, 750)
  assert.equal(histogram.body.conditional.status, 'ok')
  assert.equal(histogram.body.benchmark.status, 'ok')
  const plots = page.locator('.js-plotly-plot')
  await plots.nth(2).waitFor()
  assert.equal(await plots.count(), 3)
  const initial = await plots.evaluateAll(elements => elements.map(plot => ({
    type: plot.data[0].type, colors: plot.data.map(series => series.marker.color),
    range: plot.layout.xaxis.range, zero: plot.layout.shapes[0], paper: plot.layout.paper_bgcolor,
  })))
  assert.ok(initial.every(plot => plot.paper === '#151515'))
  for (const plot of initial) {
    assert.equal(plot.type, 'bar')
    assert.equal(new Set(plot.colors).size, 2)
    assert.ok(plot.range[0] <= 0 && plot.range[1] >= 0)
    assert.deepEqual([plot.zero.x0, plot.zero.x1, plot.zero.y0, plot.zero.y1], [0, 0, 0, 1])
  }
  const plotSlots = page.getByLabel(/^(期货综合收益分布|基差贡献分布|指数贡献分布)$/)
  const positions = await plotSlots.evaluateAll(items => items.map(item => item.getBoundingClientRect().left))
  assert.equal(new Set(positions).size, 3)
  evidence.interactions.threeNumericCharts = true

  const futures = page.getByLabel('期货综合收益分布', { exact: true })
  await futures.scrollIntoViewIfNeeded()
  await page.screenshot({ path: resolve(output, 'histogram.png') })
  const drag = futures.locator('.nsewdrag').first()
  const box = await drag.boundingBox()
  assert.ok(box)
  await page.mouse.move(box.x + box.width * .2, box.y + box.height * .2)
  await page.mouse.down()
  await page.mouse.move(box.x + box.width * .7, box.y + box.height * .8, { steps: 8 })
  await page.mouse.up()
  await page.waitForFunction(range => {
    const plot = document.querySelector('.js-plotly-plot')
    return plot && JSON.stringify(plot.layout.xaxis.range) !== JSON.stringify(range)
  }, initial[0].range)
  const zoomed = await plots.first().evaluate(plot => plot.layout.xaxis.range)
  const benchmark = futures.getByRole('button', { name: '无条件介入基准', exact: true })
  await benchmark.click()
  assert.equal(await benchmark.getAttribute('aria-pressed'), 'false')
  assert.deepEqual(await plots.first().evaluate(plot => plot.layout.xaxis.range), zoomed)
  await futures.getByRole('button', { name: '重置缩放', exact: true }).click()
  await page.waitForFunction(range => {
    const plot = document.querySelector('.js-plotly-plot')
    return plot && JSON.stringify(plot.layout.xaxis.range) === JSON.stringify(range)
  }, initial[0].range)
  evidence.interactions.zoomResetAndVisibility = true
  const bars = futures.locator('.barlayer .point path')
  const barIndex = await bars.evaluateAll(paths => paths.reduce((best, path, i) =>
    best < 0 || path.getBoundingClientRect().height > paths[best].getBoundingClientRect().height ? i : best, -1))
  const bar = bars.nth(barIndex)
  await bar.scrollIntoViewIfNeeded()
  const barBox = await bar.boundingBox()
  assert.ok(barBox && barBox.height > 0)
  const x = barBox.x + barBox.width / 2
  const y = barBox.y + barBox.height / 2
  await page.mouse.move(x, y)
  await futures.locator('.hoverlayer .hovertext').first().waitFor()
  assert.match(await futures.locator('.hoverlayer .hovertext').first().textContent(), /相对频率/)
  await page.mouse.click(x, y)
  const clear = page.getByRole('button', { name: '清除分箱筛选' })
  await clear.waitFor()
  assert.ok(await page.getByRole('heading', { name: /合约日样本追溯/ }).textContent() !== '合约日样本追溯（1000）')
  await clear.click()
  await page.getByRole('heading', { name: '合约日样本追溯（1000）' }).waitFor()
  await benchmark.click()
  evidence.interactions.hoverAndTrace = true

  await horizon.fill('30')
  await page.getByText('KDE', { exact: true }).click()
  const kde = await runPage(page, '应用图表设置')
  assert.equal(kde.request.forward_horizon, 20)
  assert.equal(kde.request.start_date, histogram.body.entry_window.start_date)
  assert.equal(kde.request.end_date, histogram.body.entry_window.end_date)
  assert.equal(await horizon.inputValue(), '30')
  await page.getByText(/已应用 KDE/).waitFor()
  await plots.nth(2).waitFor()
  assert.deepEqual(await plots.evaluateAll(elements => elements.map(plot => plot.data[0].type)), ['scatter', 'scatter', 'scatter'])
  await page.getByLabel('描述统计收益维度').getByText('基差贡献', { exact: true }).click()
  await page.getByRole('cell', { name: 'IQR', exact: true }).waitFor()
  assert.equal(await page.getByRole('list', { name: '研究摘要' }).getByRole('listitem').count(), 4)
  await futures.scrollIntoViewIfNeeded()
  await page.screenshot({ path: resolve(output, 'kde.png') })
  await page.getByRole('cell', { name: 'IQR', exact: true }).scrollIntoViewIfNeeded()
  await page.screenshot({ path: resolve(output, 'statistics.png') })
  evidence.interactions.effectiveRequestAndStatistics = true

  await page.getByLabel('带宽（百分点）').fill('0.01')
  const limited = await runPage(page, '应用图表设置')
  assert.equal(limited.body.distribution.dimensions.futures_return.kde_resolution_limited, true)
  assert.equal(limited.body.distribution.dimensions.futures_return.conditional.status, 'ok')
  await futures.getByText('KDE 网格分辨率受限', { exact: true }).waitFor()
  assert.equal(await plots.count(), 3)
  evidence.interactions.kdeResolutionNotice = true

  await page.getByText('Histogram', { exact: true }).click()
  await page.getByLabel('箱宽（百分点）').fill('0.001')
  const narrow = await runPage(page, '应用图表设置')
  assert.equal(narrow.body.distribution.dimensions.futures_return.conditional.status, 'chart_failed')
  assert.equal(narrow.body.distribution.dimensions.index_contribution.conditional.status, 'ok')
  await futures.getByText('条件介入图表计算失败', { exact: true }).waitFor()
  await lower.fill('1000')
  await upper.fill('2000')
  await page.getByLabel('箱宽（百分点）').fill('1')
  const empty = await runPage(page, '执行研究')
  assert.equal(empty.body.conditional.status, 'empty')
  await page.getByText('条件介入无有效远期样本', { exact: true }).waitFor()
  evidence.interactions.emptyAndPartialFailure = true

  for (const [date, count] of [['2024-06-03', 1000], ['2024-07-01', 50000]]) {
    for (const mode of ['histogram', 'kde']) {
      const started = performance.now()
      const response = await fetch(backendOrigin + route, {
        method: 'POST', headers, signal: AbortSignal.timeout(60_000),
        body: JSON.stringify({ product: 'IM', start_date: date, end_date: date,
          basis_lower_pp: -200, basis_upper_pp: 0, forward_horizon: 20, chart_mode: mode }),
      })
      assert.equal(response.status, 200)
      const bytes = Buffer.from(await response.arrayBuffer())
      const requestMs = performance.now() - started
      const body = JSON.parse(bytes.toString('utf8'))
      assert.equal(body.benchmark.sample_count, count)
      const distribution = body.distribution.dimensions
      for (const chart of Object.values(distribution)) {
        assert.equal(chart.conditional.status, 'ok')
        assert.equal(chart.benchmark.status, 'ok')
        if (mode === 'kde') {
          const gridPoints = Math.min(513, Math.floor(51300000 / (3 * (count + body.conditional.sample_count))))
          assert.equal(chart.kde_grid.length, gridPoints)
        }
      }
      const timing = chartTiming.findLast(item => item.samples === count && item.mode === mode)
      assert.ok(timing)
      evidence.performance.push({ ...timing, conditionalSamples: body.conditional.sample_count,
        requestMs: Number(requestMs.toFixed(1)), responseBytes: bytes.byteLength })
    }
  }
  assert.deepEqual(browserErrors, [])
  console.log(JSON.stringify(evidence, null, 2))
} finally {
  await browser?.close()
  await harness.stop()
  await harness.save(evidence, browserErrors)
  const tempRoot = await realpath(tmpdir())
  const owned = await realpath(temporary)
  assert.equal(dirname(owned), tempRoot)
  assert.ok(basename(owned).startsWith('conditional-forward-return-'))
  await rm(owned, { recursive: true, force: true, maxRetries: 3 })
}
