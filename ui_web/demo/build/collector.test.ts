import dailyCapture from '../bundles/calendar_spread_daily.json'
import { it, expect } from 'vitest'
import { mkdtemp, writeFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { spawn } from 'node:child_process'
import { chain } from '../../src/features/mo_option_chain/testing/chainFixture'
import { plane } from '../../src/features/mo_option_premium/testing/planeFixture'
import backtest from '../../src/features/backtesting/api/result.fixture.json'
import presets from './presets.json'
import { canonicalBytes, parseStrict } from './json'
import { CollectorBridge } from './collectorBridge'

it('reads the existing configuration and rejects mismatched full HTTP Run envelopes', async () => {
  const bridge = new CollectorBridge()
  const configuration = await bridge.execute({ op: 'config' }) as { presets: unknown }
  expect(configuration.presets).toEqual(presets)
  const body = { run_id: '00000000000000000000000000000001', status: 'PENDING',
    request: { ...presets.expiry_to_M1_v1.request, case: 'futures_roll_long_v1' },
    created_at: '2026-11-15T00:00:00Z' }
  const command = { op: 'response', route: '/backtesting/futures-roll/runs', method: 'post', status: 202,
    bytes: Buffer.from(JSON.stringify(body)).toString('base64') }
  await expect(bridge.execute({ ...command, expectedRun: 'foreign-run' })).rejects.toThrow('run_mismatch')
  await expect(bridge.execute({ ...command, expectedRequest: { ...body.request, product_code: 'IF' } })).rejects.toThrow('request_mismatch')
  await expect(bridge.execute({ ...command, bytes: Buffer.from('{"run_id":false}').toString('base64') })).rejects.toThrow('invalid_response')
})

it('preserves Unicode key ordering, decimal identities and stable exact bytes', () => {
  const raw = '{"\\ue000":0.1,"😀":1e-7,"2":[null,0,1.25],"10":"中文"}'
  const bytes = canonicalBytes(parseStrict(raw))
  expect(bytes.toString('utf8')).toBe('{\n  "10": "中文",\n  "2": [\n    null,\n    0,\n    1.25\n  ],\n  "😀": 1e-7,\n  "\ue000": 0.1\n}\n')
  expect(canonicalBytes(parseStrict(bytes.toString('utf8')))).toEqual(bytes)
})

it('collects controlled HTTP fixtures through independent Preflight and exercises failure/recovery', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'ddb03-controlled-'))
  try {
    const payload = { chain: { ...chain, ...presets.chain.request },
      premium: { ...plane, observation: { kind: 'trade_date', value: presets.premium.request.as_of } },
      calendar_spread_daily: dailyCapture.result, backtest }
    const path = join(directory, 'controlled-fixtures.json')
    await writeFile(path, JSON.stringify(payload))
    const python = process.platform === 'win32' ? '../.venv/Scripts/python.exe' : '../.venv/bin/python'
    const result = await new Promise<{ code: number | null; output: string }>((done, reject) => {
      const child = spawn(resolve(python), ['demo/build/test_collect.py', path], { cwd: process.cwd(), windowsHide: true })
      let output = ''
      child.stdout.on('data', data => { output += data })
      child.stderr.on('data', data => { output += data })
      child.on('error', reject)
      child.on('close', code => done({ code, output }))
    })
    expect(result.output).toContain('OK')
    expect(result.code, result.output).toBe(0)
  } finally { await rm(directory, { recursive: true, force: true }) }
}, 180_000)

// Replay captured wire Results only in a temporary directory; never touch active data.
it('admits the exact Daily GET and rejects wire or identity corruption', async () => {
  const method = 'get', route = '/data/futures-calendar-spread', capture = dailyCapture
  const bridge = new CollectorBridge()
  const response = (body: unknown, overrides = {}) => bridge.execute({ op: 'response', method, route, status: 200,
    expectedRequest: capture.request, bytes: Buffer.from(JSON.stringify(body)).toString('base64'), ...overrides })
  const result = await response(capture.result) as { ref: number }
  expect(result.ref).toBe(0)
  await expect(response(capture.result, { method: 'post' })).rejects.toThrow('invalid_response')
  await expect(response(capture.result, { status: 202 })).rejects.toThrow('invalid_response')
  await expect(response(capture.result, { expectedRequest: { ...capture.request, product_code: 'IF' } })).rejects.toThrow()
  const malformed = structuredClone(capture.result) as any
  malformed.day.observations.reverse()
  await expect(response(malformed)).rejects.toThrow()
  await expect(response({}, { bytes: Buffer.from('{"nested":1e400}').toString('base64') })).rejects.toThrow('unsafe_number')
  const root = await mkdtemp(join(tmpdir(), 'wp7-replay-'))
  try {
    await bridge.execute({ op: 'bundle', id: capture.bundle_id, directory: root, request: capture.request, result: { $ref: result.ref } })
    const { readFile } = await import('node:fs/promises')
    const body = parseStrict(await readFile(join(root, capture.bundle_id + '.json'), 'utf8')) as any
    expect(body.result).toEqual(capture.result)
  } finally { await rm(root, { recursive: true, force: true }) }
})
