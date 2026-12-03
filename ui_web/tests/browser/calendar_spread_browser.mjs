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
const dailyEndpoint = endpoint + '/daily'
const report = { mode, requests: [], checks: [], pageErrors: [], screenshots: [] }
let browser, page
await mkdir(output, { recursive: true })

const waitResponse = (path, date, basis) => page.waitForResponse(response => {
  const url = new URL(response.url())
  return url.pathname === path && (!date || url.searchParams.get('trade_date') === date) && (!basis || url.searchParams.get('price_basis') === basis)
})
const graph = () => page.locator('.js-plotly-plot')
const selectedDate = () => page.locator('main time').textContent()
const view = () => graph().evaluate(gd => gd._fullLayout.xaxis.range.map(value => Math.round(gd._fullLayout.xaxis.d2c(value))))
const selectedStyle = () => graph().evaluate(gd => [...new Set(gd.data.filter(trace => trace.line?.width > 2).map(trace => trace.meta))])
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
        ? yaxis.d2p(gd.data.find(trace => trace.meta === series && trace.mode === 'markers').y[gd.data.find(trace => trace.meta === series && trace.mode === 'markers').x.indexOf(date)])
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

const labels = { open: '开盘价', close: '收盘价', high: '最高价', low: '最低价', settle: '结算价' }
const clickText = text => page.getByRole('radiogroup').getByText(text, { exact: true }).click()
const yRange = () => graph().evaluate(gd => gd._fullLayout.yaxis.range)
const traceCount = () => graph().evaluate(gd => gd.data.length)
const markerCount = () => graph().evaluate(gd => gd.data.reduce((n, trace) => n + (trace.mode === 'markers' ? trace.x.length : 0), 0))
const rows = () => page.locator('.ant-table-tbody tr.ant-table-row')
async function setY(min, max) {
  await page.getByRole('spinbutton', { name: '纵轴最小值' }).fill(String(min))
  await page.getByRole('spinbutton', { name: '纵轴最大值' }).fill(String(max))
  await page.getByRole('button', { name: '应用纵轴' }).click()
}
async function waitY(min, max) {
  await page.waitForFunction(([min, max]) => {
    const y = document.querySelector('.js-plotly-plot')._fullLayout.yaxis.range
    return y[0] === min && y[1] === max
  }, [min, max])
}
async function historyStats(response, history) {
  const points = history.series.flatMap(curve => curve.observations)
  const timing = response.request().timing()
  return {
    bytes: (await response.body()).length,
    httpTtfbMs: Math.round(timing.responseStart - timing.requestStart),
    coverage: history.coverage_status, contracts: history.contract_codes.length,
    series: history.series.length, observations: points.length,
    nullSlot: points.filter(point => point.slot === null).length,
    first: history.selectable_trade_dates[0], last: history.selectable_trade_dates.at(-1),
  }
}

async function verifyOnline(origin) {
  const initialHistory = waitResponse(endpoint + '/history', undefined, 'settle')
  const initialDaily = waitResponse(dailyEndpoint, undefined, 'settle')
  await product('IM')
  const historyHttp = await initialHistory
  assert.equal(historyHttp.status(), 200)
  const history = await historyHttp.json()
  const dates = history.selectable_trade_dates
  assert.ok(dates.length > 3)
  assert.ok(history.series.length > 1)
  report.history = { settle: await historyStats(historyHttp, history) }
  const firstDaily = await initialDaily
  assert.equal(new URL(firstDaily.url()).searchParams.get('trade_date'), dates.at(-1))
  assert.equal(firstDaily.status(), 200)
  await page.getByRole('columnheader', { name: '近端结算价', exact: true }).waitFor()
  await page.getByText('指数收盘价', { exact: true }).waitFor()
  assert.equal(await rows().count(), 10)
  await graph().locator('.nsewdrag').waitFor()
  report.firstRenderMs = await page.evaluate(() => Math.round(performance.getEntriesByName('calendar-spread: chart first render')[0].duration))
  assert.equal(await selectedDate(), dates.at(-1))
  const points = history.series.flatMap(curve => curve.observations)
  assert.equal(await markerCount(), points.filter(point => point.dte_days >= 7).length)
  report.contractTraces = await traceCount()
  assert.deepEqual(await selectedStyle(), [])
  const displayRequestCount = report.requests.length

  await graph().locator('[data-title="Zoom"]').click()
  await changeViewport(async () => drag(await plotBox(), 0.12, 0.91), 'zoom')
  const zoomed = await view()
  report.dteChangeMs = {}
  for (const threshold of [1, 7, 14, 30]) {
    const started = performance.now()
    await page.getByRole('button', { name: `最小 DTE ${threshold} 天` }).click()
    const count = points.filter(point => point.dte_days >= threshold).length
    await page.waitForFunction(count => document.querySelector('.js-plotly-plot').data
      .filter(trace => trace.mode === 'markers').reduce((n, trace) => n + trace.x.length, 0) === count, count)
    report.dteChangeMs[threshold] = Math.round(performance.now() - started)
    assert.deepEqual(await view(), zoomed)
    assert.equal(await selectedDate(), dates.at(-1))
    assert.equal(await rows().count(), 10)
  }
  await page.getByRole('spinbutton', { name: '最小 DTE' }).fill(String(Math.max(...points.map(point => point.dte_days)) + 1))
  await page.getByText('当前最小 DTE 筛选后没有有效观测。').waitFor()
  assert.equal(await markerCount(), 0)
  assert.equal(await rows().count(), 10)
  await page.getByRole('button', { name: '最小 DTE 1 天' }).click()

  await clickText('手动')
  await setY(-25, 5)
  await waitY(-0.25, 0.05)
  await setY(10, 5)
  await page.getByText('请输入有限数字，且最小值必须小于最大值。').waitFor()
  assert.deepEqual(await yRange(), [-0.25, 0.05])
  assert.deepEqual(await view(), zoomed)
  await screenshot('manual')
  await graph().locator('[data-title="Pan"]').click()
  await changeViewport(async () => drag(await plotBox(), 0.45, 0.55), 'pan')
  assert.deepEqual(await yRange(), [-0.25, 0.05])
  await changeViewport(async () => drag(await graph().locator('.rangeslider-slidebox').boundingBox(), 0.5, 0.58), 'rangeSlider')
  assert.deepEqual(await yRange(), [-0.25, 0.05])
  const viewport = await view()
  await clickText('自动')
  await page.waitForFunction(() => document.querySelector('.js-plotly-plot')._fullLayout.yaxis.range[0] !== -0.25)
  const local = points.filter(point => Date.parse(point.trade_date) >= viewport[0] && Date.parse(point.trade_date) <= viewport[1])
  const auto = await yRange()
  assert.ok(auto[0] <= Math.min(...local.map(point => point.annualized_spread_ratio)))
  assert.ok(auto[1] >= Math.max(...local.map(point => point.annualized_spread_ratio)))
  await clickText('绝对基差（点）')
  await clickText('手动')
  await setY(-40, 100)
  await waitY(-40, 100)
  await clickText('年化基差比例（%）')
  await clickText('手动')
  await waitY(-0.25, 0.05)
  await clickText('自动')
  await clickText('绝对基差（点）')
  await waitY(-40, 100)
  await clickText('年化基差比例（%）')
  assert.deepEqual(await view(), viewport)

  const beforeColors = await graph().evaluate(gd => gd.data.filter(trace => trace.mode === 'markers').map(trace => [trace.meta, trace.marker.color]))
  const modeStart = performance.now()
  await clickText('按 Slot')
  await page.waitForFunction(() => document.querySelector('.js-plotly-plot').data.some(trace => Array.isArray(trace.marker?.color)))
  report.slotSwitchMs = Math.round(performance.now() - modeStart)
  report.slotTraces = await traceCount()
  assert.ok(report.slotTraces < points.length)
  assert.equal(await markerCount(), points.length)
  const traces = await graph().evaluate(gd => gd.data.map(trace => ({
    uid: trace.uid, code: trace.meta, x: trace.x, mode: trace.mode,
    colors: trace.marker?.color, line: trace.line?.color,
  })))
  assert.equal(new Set(traces.map(trace => trace.uid)).size, traces.length)
  const slotChanges = []
  for (const curve of history.series) {
    const own = traces.filter(trace => trace.code === curve.contract_code)
    const marks = own.find(trace => trace.mode === 'markers')
    const lines = own.filter(trace => trace.mode === 'lines')
    assert.deepEqual(marks.x, curve.observations.map(point => point.trade_date))
    const colorByDay = new Map(marks.x.map((day, index) => [day, marks.colors[index]]))
    for (const line of lines) {
      assert.ok(line.x.slice(0, -1).every(day => colorByDay.get(day) === line.line))
    }
    for (let i = 1; i < lines.length; i++) {
      if (lines[i - 1].x.at(-1) === lines[i].x[0]) {
        assert.notEqual(lines[i - 1].line, lines[i].line)
        slotChanges.push({ code: curve.contract_code, date: lines[i].x[0] })
      }
    }
  }
  assert.ok(slotChanges.length > 0)
  report.slotTransitions = slotChanges.length
  assert.equal(report.requests.length, displayRequestCount)

  const visible = ({ date }) => Date.parse(date) > viewport[0] && Date.parse(date) < viewport[1] && date !== dates.at(-1)
  const selection = slotChanges.find(visible) ?? history.series.flatMap(curve => curve.observations.map(point => ({
    code: curve.contract_code, date: point.trade_date,
  }))).find(visible)
  assert.ok(selection)
  const point = await chartPosition(selection.date, selection.code)
  const hover = graph().locator('.hovertext')
  await page.mouse.move(point.x, point.y)
  await hover.waitFor()
  for (const label of ['期货结算价', '标的指数收盘价', '剩余到期天数', '年化基差比例']) {
    assert.ok((await hover.textContent()).includes(label))
  }
  assert.equal(report.requests.length, displayRequestCount)
  const selectedDaily = waitResponse(dailyEndpoint, selection.date, 'settle')
  await page.mouse.click(point.x, point.y)
  // On a pixel tie Plotly can select either visible marker; both carry real identity.
  assert.equal((await selectedDaily).status(), 200)
  assert.equal(await selectedDate(), selection.date)
  const [highlight] = await selectedStyle()
  assert.ok(highlight)
  const styled = await graph().evaluate(gd => gd.data.map(trace => ({
    code: trace.meta, width: trace.line?.width, size: trace.marker?.size, opacity: trace.opacity,
  })))
  assert.ok(styled.filter(trace => trace.code === highlight).every(trace => trace.width === 2.8 || trace.size === 5))
  assert.ok(styled.filter(trace => trace.code !== highlight).every(trace => trace.opacity < 1))
  assert.deepEqual(await view(), viewport)
  await screenshot('slot')
  const linked = new Map([['settle', await (await selectedDaily).json()]])
  await page.mouse.click(point.x, point.y)
  assert.equal(report.requests.length, displayRequestCount + 1)
  const filtered = await chartPosition(local.find(point => point.trade_date !== selection.date).trade_date)
  const blankDaily = waitResponse(dailyEndpoint, undefined, 'settle')
  await page.mouse.click(filtered.x, filtered.y)
  assert.equal((await blankDaily).status(), 200)
  assert.deepEqual(await selectedStyle(), [highlight])

  await clickText('按合约')
  await page.waitForFunction(() => document.querySelector('.js-plotly-plot').data.every(trace => !Array.isArray(trace.marker?.color)))
  const afterColors = await graph().evaluate(gd => gd.data.filter(trace => trace.mode === 'markers').map(trace => [trace.meta, trace.marker.color]))
  assert.deepEqual(new Map(afterColors), new Map(beforeColors))
  const histories = new Map([['settle', history]])
  const date = await selectedDate()
  for (const [short, basis] of [['C', 'close'], ['O', 'open'], ['H', 'high'], ['L', 'low'], ['S', 'settle']]) {
    const nextHistory = basis === 'settle' ? undefined : waitResponse(endpoint + '/history', undefined, basis)
    const nextDaily = waitResponse(dailyEndpoint, date, basis)
    await clickText(short)
    if (nextHistory) {
      const response = await nextHistory
      assert.equal(response.status(), 200)
      const body = await response.json()
      assert.equal(body.price_basis, basis)
      histories.set(basis, body)
      report.history[basis] = await historyStats(response, body)
    }
    const response = await nextDaily
    assert.equal(response.status(), 200)
    linked.set(basis, await response.json())
    await page.getByRole('columnheader', { name: '近端' + labels[basis], exact: true }).waitFor()
    await page.getByText('指数' + labels[basis === 'settle' ? 'close' : basis], { exact: true }).waitFor()
    if (basis === 'high' || basis === 'low') await page.getByText(/不能用于确定日内基差极值/).first().waitFor()
    await graph().locator('.nsewdrag').waitFor()
    assert.deepEqual(await view(), viewport)
    assert.equal(await selectedDate(), date)
    assert.deepEqual(await selectedStyle(), [highlight])
    assert.equal(await rows().count(), 10)
  }
  assert.equal(report.requests.filter(request => request.includes('/history?')).length, 5)
  assert.ok(report.requests.every(request => request.startsWith('GET ')))
  report.agreement = []
  for (const [basis, day] of linked) {
    assert.equal(day.request.price_basis, basis)
    const series = new Map(histories.get(basis).series.map(curve => [curve.contract_code, curve.observations]))
    let matches = 0
    for (const row of day.futures_spot_comparisons) {
      const observation = series.get(row.futures?.contract_code)?.find(point => point.trade_date === date)
      if (!observation || row.outcome !== 'valid') continue
      assert.deepEqual([row.futures.price, row.underlying_index.price, row.remaining_days, row.signed_spread, row.annualized_spread_ratio],
        [observation.futures_price, observation.underlying_price, observation.dte_days, observation.signed_spread, observation.annualized_spread_ratio])
      matches++
    }
    assert.ok(matches > 0)
    report.agreement.push({ basis, date, matches })
  }
  const closeByContract = new Map(histories.get('close').series.map(curve => [curve.contract_code,
    new Map(curve.observations.map(point => [point.trade_date, point.futures_price]))]))
  report.closeSettleDifferences = history.series.reduce((count, curve) => count + curve.observations.filter(point => {
    const close = closeByContract.get(curve.contract_code)?.get(point.trade_date)
    return close !== undefined && close !== point.futures_price
  }).length, 0)
  assert.ok(report.closeSettleDifferences > 0)

  await page.getByText('关于本数据', { exact: true }).click()
  await page.getByText(/价格字段：期货结算价、指数收盘价/).waitFor()
  const expected = linked.get('settle')
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write'], { origin })
  await page.getByRole('button', { name: '复制原始 JSON', exact: true }).click()
  await page.getByText('复制成功', { exact: true }).waitFor()
  assert.deepEqual(JSON.parse(await page.evaluate(() => navigator.clipboard.readText())), expected)
  const contextPending = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出上下文 JSON', exact: true }).click()
  const contextFile = await contextPending
  assert.equal(contextFile.suggestedFilename(), `futures-calendar-spread_IM_${date}_settle_context.json`)
  const context = JSON.parse(await readFile(await contextFile.path(), 'utf8'))
  assert.deepEqual(context.data, expected)
  assert.equal(context.metadata.response_identity.index_price_field, 'close')
  const csvPending = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出 CSV', exact: true }).click()
  const csvFile = await csvPending
  assert.equal(csvFile.suggestedFilename(), `futures-calendar-spread_IM_${date}_settle.csv`)
  assert.match(await readFile(await csvFile.path(), 'utf8'), /trade_date,price_basis,futures_price_field,index_price_field.*instrument_a_price/)
  await screenshot('daily')

  await page.setViewportSize({ width: 760, height: 850 })
  await page.waitForFunction(() => {
    const plot = document.querySelector('.js-plotly-plot')
    return Math.abs(plot._fullLayout.width - plot.parentElement.clientWidth) <= 1
  })
  assert.ok(await page.locator('main').evaluate(main => main.scrollWidth <= main.clientWidth + 1))
  await screenshot('narrow')
  report.checks.push('Real Plotly filters, independent manual axes, local Auto range, zoom, pan, range slider, slot transition, highlight, current exports and basis cache')
  if (mode === 'fixture') {
    const ihHistory = waitResponse(endpoint + '/history', undefined, 'settle')
    const ihDaily = waitResponse(dailyEndpoint, undefined, 'settle')
    await product('IH')
    assert.equal((await ihHistory).status(), 200)
    assert.equal((await ihDaily).status(), 200)
    const cachedIM = waitResponse(dailyEndpoint, undefined, 'settle')
    await product('IM')
    assert.equal((await cachedIM).status(), 200)
    assert.equal(report.requests.filter(request => request.includes('/history?product_code=IM')).length, 5)
    await graph().locator('.nsewdrag').waitFor()
    const nearExpiry = history.series.flatMap(curve =>
      curve.observations.map(point => ({ ...point, contract: curve.contract_code }))).find(point => point.dte_days < 7)
    assert.ok(nearExpiry)
    await page.getByRole('button', { name: '最小 DTE 1 天' }).click()
    await clickText('手动')
    const center = nearExpiry.annualized_spread_ratio
    await setY((center - 1.008) * 100, (center - 0.008) * 100)
    await page.waitForFunction(center => {
      const range = document.querySelector('.js-plotly-plot')._fullLayout.yaxis.range
      return Math.abs(range[1] - center + 0.008) < 1e-9
    }, center)
    const sliced = await chartPosition(nearExpiry.trade_date, nearExpiry.contract)
    const plotRect = await plotBox()
    assert.ok(sliced.y < plotRect.y && sliced.y > plotRect.y - 7)
    const dateRead = waitResponse(dailyEndpoint, nearExpiry.trade_date, 'settle')
    await page.mouse.click(Math.max(sliced.x, plotRect.x + 1), plotRect.y + 1)
    assert.equal((await dateRead).status(), 200)
    assert.deepEqual(await selectedStyle(), [], 'blank click near the clipped point must not select its contract')

    await setY((center - 0.5) * 100, (center + 0.5) * 100)
    await page.waitForFunction(center => {
      const range = document.querySelector('.js-plotly-plot')._fullLayout.yaxis.range
      return Math.abs(range[1] - center - 0.5) < 1e-9
    }, center)
    const restoredPoint = await chartPosition(nearExpiry.trade_date, nearExpiry.contract)
    await page.getByRole('button', { name: '最小 DTE 7 天' }).click()
    await page.waitForFunction(({ code, date }) => {
      const markers = document.querySelector('.js-plotly-plot').data.find(trace => trace.mode === 'markers' && trace.meta === code)
      return !markers?.x.includes(date)
    }, { code: nearExpiry.contract, date: nearExpiry.trade_date })
    const count = report.requests.length
    await page.mouse.click(Math.max(restoredPoint.x, plotRect.x + 1), restoredPoint.y)
    assert.deepEqual(await selectedStyle(), [], 'a filtered point cannot select its contract')
    await page.getByRole('button', { name: '最小 DTE 1 天' }).click()
    await page.waitForFunction(({ code, date }) => document.querySelector('.js-plotly-plot').data
      .some(trace => trace.mode === 'markers' && trace.meta === code && trace.x.includes(date)),
    { code: nearExpiry.contract, date: nearExpiry.trade_date })
    await page.mouse.click(Math.max(restoredPoint.x, plotRect.x + 1), restoredPoint.y)
    await page.getByText('选中合约 ' + nearExpiry.contract, { exact: true }).waitFor()
    assert.equal(report.requests.length, count)
    report.checks.push('Clipped and DTE-filtered markers cannot select a contract, restored marker can')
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
    report.checks.push('Authenticated workspace, product cache, other entry points and logout')
  }
}

async function runFixture() {
  const temporary = await mkdtemp(resolve(tmpdir(), 'calendar-spread-wp2-'))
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
    const username = 'wp2_browser'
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
  page.on('pageerror', error => report.pageErrors.push(error.stack ?? String(error)))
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
