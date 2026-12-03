// Replay identical market facts against two saved Online builds with real Chromium and Plotly.
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium } from 'playwright'
import { preview } from 'vite'
import { unusedPort } from './online_harness.mjs'

const [beforeDir, afterDir, payloadFile] = process.argv.slice(2)
assert.ok(beforeDir && afterDir && payloadFile,
  'Usage: node tests/browser/calendar_spread_performance.mjs BEFORE_BUILD AFTER_BUILD HISTORY_JSON')
const payload = await readFile(payloadFile, 'utf8')
const history = JSON.parse(payload)
const path = '/data/futures-calendar-spread'
const viewport = { width: 1440, height: 1000 }
const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date())
const metadata = { today, listing_dates: {
  IF: '2010-04-16', IH: '2015-04-16', IC: '2015-04-16', IM: '2022-07-22',
} }
const observations = history.series.flatMap(curve => curve.observations)
const rendered = threshold => observations.filter(point => point.dte_days >= threshold).length
const body = { status: 200, contentType: 'application/json', body: payload }

const browser = await chromium.launch({
  headless: true,
  ...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
    ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH } : {}),
})
const servers = []

async function serve(directory) {
  const server = await preview({
    configFile: false, publicDir: false, build: { outDir: resolve(directory) },
    preview: { host: '127.0.0.1', port: await unusedPort(), strictPort: true },
  })
  servers.push(server)
  return server.resolvedUrls.local[0]
}

async function measure(url, explicit) {
  const page = await browser.newPage({ viewport })
  try {
    await page.route('**/auth/mode', route => route.fulfill({ json: 'local' }))
    await page.route('**/api/data/futures-calendar-spread/**', route => {
      const target = new URL(route.request().url()).pathname
      if (target.endsWith('/metadata')) return route.fulfill({ json: metadata })
      if (target.endsWith('/daily')) return route.fulfill({
        status: 503, json: { error: { kind: 'transport_busy', param: null, detail: 'Benchmark response' } },
      })
      return route.fulfill(body)
    })
    await page.goto(url + path.slice(1))
    const plot = page.locator('.js-plotly-plot')
    const rect = plot.locator('.nsewdrag')
    const counts = () => plot.evaluate(gd => ({
      traces: gd.data.length,
      plotted: gd.data.reduce((n, trace) => n + (trace.mode === 'markers' ? trace.x.length : 0), 0),
      markerNodes: gd.querySelectorAll('.point').length,
    }))
    const axisRange = () => plot.evaluate(gd => gd._fullLayout.xaxis.range.map(n => gd._fullLayout.xaxis.d2c(n)))
    const round = value => Math.round(value)
    const timed = async operation => {
      const start = performance.now()
      await operation()
      return round(performance.now() - start)
    }
    const responseExpected = page.waitForResponse(response =>
      /\/history(?:\/query)?$/.test(new URL(response.url()).pathname))
    await page.getByRole('combobox', { name: '品种' }).click()
    await page.locator('.ant-select-item-option[title^="' + history.product_code + '"]').click()
    if (explicit) {
      await page.getByLabel('历史开始日期', { exact: true }).fill(history.read_window.start_date)
      await page.getByLabel('历史结束日期', { exact: true }).fill(history.read_window.end_date)
      await page.getByRole('button', { name: '获取历史数据', exact: true }).click()
    }
    const response = await responseExpected
    await page.waitForFunction(() => performance.getEntriesByName('calendar-spread: chart first render').length > 0)
    const firstRenderMs = await page.evaluate(() =>
      Math.round(performance.getEntriesByName('calendar-spread: chart first render')[0].duration))
    const timing = response.request().timing()
    const contract = await counts()
    const initialRange = await axisRange()
    assert.equal(contract.plotted, rendered(7))
    const parseMs = await page.evaluate(text => {
      const start = performance.now()
      JSON.parse(text)
      return performance.now() - start
    }, payload)

    const dteMs = await timed(async () => {
      await page.getByRole('button', { name: '最小 DTE 14 天' }).click()
      await page.waitForFunction(n => document.querySelector('.js-plotly-plot').data
        .reduce((count, trace) => count + (trace.mode === 'markers' ? trace.x.length : 0), 0) === n, rendered(14))
    })
    await page.getByRole('button', { name: '最小 DTE 7 天' }).click()
    await page.waitForFunction(n => document.querySelector('.js-plotly-plot').data
      .reduce((count, trace) => count + (trace.mode === 'markers' ? trace.x.length : 0), 0) === n, rendered(7))
    const colorMs = await timed(async () => {
      await page.getByRole('radiogroup').getByText('按 Slot', { exact: true }).click()
      await page.waitForFunction(() => document.querySelector('.js-plotly-plot').data
        .some(trace => Array.isArray(trace.marker?.color)))
    })
    const slot = await counts()
    assert.equal(slot.plotted, contract.plotted)
    await rect.scrollIntoViewIfNeeded()
    const selected = await timed(async () => {
      const date = history.selectable_trade_dates.find(day => Date.parse(day) >= (initialRange[0] + initialRange[1]) / 2)
      const position = await plot.evaluate((gd, day) => {
        const box = gd.querySelector('.nsewdrag').getBoundingClientRect()
        return { x: box.left + gd._fullLayout.xaxis.d2p(day), y: box.top + 10 }
      }, date)
      await page.mouse.click(position.x, position.y)
      await page.waitForFunction(day => document.querySelector('.js-plotly-plot')
        .layout.shapes?.[0]?.x0 === day, date)
    })
    async function navigate(mode, from, to) {
      await plot.locator('[data-title="' + mode + '"]').click()
      const prior = await axisRange()
      const box = await rect.boundingBox()
      assert.ok(box)
      return timed(async () => {
        await page.mouse.move(box.x + box.width * from, box.y + box.height * 0.55)
        await page.mouse.down()
        await page.mouse.move(box.x + box.width * to, box.y + box.height * 0.45, { steps: 8 })
        await page.mouse.up()
        await page.waitForFunction(previous => {
          const x = document.querySelector('.js-plotly-plot')._fullLayout.xaxis
          return x.range.some((bound, i) => Math.abs(x.d2c(bound) - previous[i]) >= 1)
        }, prior)
      })
    }
    return {
      contract, slot, initialRange,
      httpReplayMs: round(timing.responseEnd - timing.requestStart), parseMs,
      firstRenderMs, dteMs, colorMs, selectedDateMs: selected,
      zoomMs: await navigate('Zoom', 0.18, 0.87),
      panMs: await navigate('Pan', 0.42, 0.52),
    }
  } finally {
    await page.close()
  }
}

try {
  const before = await serve(beforeDir)
  const after = await serve(afterDir)
  const trials = { before: [], after: [] }
  for (let sample = 0; sample < 3; sample++) {
    trials.before.push(await measure(before, false))
    trials.after.push(await measure(after, true))
  }
  assert.deepEqual(trials.after[0].initialRange, trials.before[0].initialRange)
  console.log(JSON.stringify({
    product: history.product_code, basis: history.price_basis,
    window: history.read_window, rawObservations: observations.length, viewport, trials,
  }, null, 2))
} finally {
  await browser.close()
  for (const server of servers) await new Promise(done => server.httpServer.close(done))
}
