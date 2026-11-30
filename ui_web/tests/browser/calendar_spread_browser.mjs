// WP6: real Chromium/Vite/composed Auth + HTTP; synthetic public Snapshot services.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { mkdtemp, mkdir, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'
import { onlineHarness, unusedPort } from './online_harness.mjs'
const root = fileURLToPath(new URL('../../../', import.meta.url))
const temporary = await mkdtemp(resolve(tmpdir(), 'calendar-spread-wp6-'))
const output = resolve(root, 'ui_web/.build/calendar-spread-acceptance')
const backendPort = await unusedPort(), frontendPort = await unusedPort()
const origin = `http://127.0.0.1:${frontendPort}`
const env = { ...process.env, LAB_AUTH_MODE: 'loopback-http', LAB_AUTH_ORIGIN: origin,
  LAB_AUTH_JWT_SECRET: randomBytes(32).toString('base64url'), LAB_AUTH_DB_PATH: resolve(temporary, 'auth.sqlite3'),
  LAB_BACKTESTING_RUN_ROOT: resolve(temporary, 'runs'), LAB_BROWSER_VITE_CACHE: resolve(temporary, 'vite-cache'),
  LAB_BROWSER_API_ORIGIN: `http://127.0.0.1:${backendPort}` }
const harness = onlineHarness(env, root, output)
const requests = [], errors = [], evidence = []
let browser
function cli(...args) {
  const r = spawnSync('poetry', ['run', 'lab', 'auth', ...args], { cwd: root, env, encoding: 'utf8' })
  assert.equal(r.status, 0, r.stderr); return r.stdout
}
try {
  browser = await chromium.launch({ headless: true, ...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH } : {}) })
  const backend = harness.start('poetry', ['run', 'python', '-m', 'uvicorn', '--app-dir', 'ui_web/tests/fixtures', 'calendar_spread_browser_app:create_app', '--factory', '--host', '127.0.0.1', '--port', String(backendPort), '--no-proxy-headers'])
  const frontend = harness.start(process.execPath, ['node_modules/vite/bin/vite.js', '--config', 'tests/config/vite.browser.config.ts', '--strictPort', '--port', String(frontendPort)], resolve(root, 'ui_web'))
  await harness.ready(`${env.LAB_BROWSER_API_ORIGIN}/auth/me`, backend, 401)
  await harness.ready(origin, frontend, 200)
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
  const page = await context.newPage(); page.setDefaultTimeout(20000)
  page.on('pageerror', e => errors.push(String(e)))
  page.on('request', r => { if (new URL(r.url()).pathname.startsWith('/api/')) requests.push(`${r.method()} ${new URL(r.url()).pathname}`) })
  for (const path of ['/data/futures-calendar-spread']) {
    const html = await context.request.get(origin + path)
    assert.equal(html.status(), 200); assert.match(html.headers()['content-type'], /text\/html/)
  }
  assert.equal((await context.request.get(`${origin}/api/data/futures-calendar-spread?product_code=IM&trade_date=2024-10-18`)).status(), 401)
  await page.goto(`${origin}/data/futures-calendar-spread`)
  await page.getByRole('button', { name: '登录', exact: true }).waitFor()
  const password = randomBytes(24).toString('base64url')
  assert.equal((await context.request.post(`${origin}/auth/register`, { headers: { Origin: origin }, data: { username: 'wp6_browser', password } })).status(), 202)
  const id = cli('pending').match(/[0-9a-f]{8}-[0-9a-f-]{27,}/i)?.[0]; assert.ok(id); cli('approve', id)
  await page.getByLabel('用户名', { exact: true }).fill('wp6_browser')
  await page.getByLabel('密码', { exact: true }).fill(password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.getByRole('heading', { name: '股指期货跨期价差', exact: true }).waitFor()
  assert.equal(new URL(page.url()).pathname, '/data/futures-calendar-spread')
  async function product() { await page.getByRole('combobox', { name: '品种', exact: true }).click(); await page.locator('.ant-select-item-option[title^="IM"]').click() }
  async function date(label, value) { const input = page.getByRole('textbox', { name: label, exact: true }); await input.fill(value); await input.press('Enter'); await input.press('Tab') }
  await product(); await date('查询日期', '2024-10-18'); assert.equal(requests.length, 0)
  const dailyResponse = page.waitForResponse(r => r.url().includes('/api/data/futures-calendar-spread'))
  await page.getByRole('button', { name: '查询', exact: true }).click()
  const dr = await dailyResponse; assert.equal(dr.status(), 200); assert.equal((await dr.json()).day.observations.length, 6)
  await page.getByText('已查询数据', { exact: true }).waitFor()
  await page.reload(); await page.getByRole('heading', { name: '股指期货跨期价差', exact: true }).waitFor()
  assert.equal(requests.length, 1, 'reload mounts idle query controls')
  await page.getByRole('link', { name: '数据总览', exact: true }).first().click()
  await page.getByRole('heading', { name: '数据总览', exact: true }).waitFor()
  await page.goBack()
  await page.getByRole('heading', { name: '股指期货跨期价差', exact: true }).waitFor()
  await page.goForward()
  await page.getByRole('heading', { name: '数据总览', exact: true }).waitFor()
  assert.equal(requests.length, 1)
  await page.getByRole('button', { name: '退出登录', exact: true }).click(); await page.getByRole('button', { name: '登录', exact: true }).waitFor()
  assert.deepEqual(errors, [])
  evidence.push('PASS: composed Auth, Daily API proxy, reload and browser history, explicit submit, six observations and logout')
  console.log(evidence[0])
} finally {
  await harness.save(evidence, errors)
  await browser?.close(); await harness.stop()
  await rm(temporary, { recursive: true, force: true })
}
