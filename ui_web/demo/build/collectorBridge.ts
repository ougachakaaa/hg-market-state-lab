import { matchesResponse as dailyResponse, validateResult as validateDaily } from '../../src/features/futures_calendar_spread/api/validateResult'
import dailyContract from '../../src/features/futures_calendar_spread/api/calendarSpread.openapi.json'
import { createInterface } from 'node:readline'
import { readFile, writeFile } from 'node:fs/promises'
import { createHash } from 'node:crypto'
import { join } from 'node:path'
import { registry } from './registry'
import presets from './presets.json'
import { canonicalBytes, parseStrict } from './json'
import { matchesResponse as backtestResponse, validateResultResponse, validateRunState, type Run } from '../../src/features/backtesting/api/validateResult'
import { validateOptionChain } from '../../src/features/mo_option_chain/api/validateOptionChain'
import { validatePremiumPlane } from '../../src/features/mo_option_premium/api/validatePremiumPlane'
import Ajv2020 from 'ajv/dist/2020.js'
import authContract from '../../src/app/auth/api/auth.openapi.json'
import backtestContract from '../../src/features/backtesting/api/backtesting.openapi.json'

// Payloads stay in this process. Only navigation values cross back to Python.
type RecordValue = Record<string, any>
export class CollectorBridge {
  private responses: RecordValue[] = []
  private authIdentity = new Ajv2020({ strictSchema: false }).compile({
    ...authContract.components.schemas.ActiveIdentity, components: authContract.components,
  })

  private configuration() {
    const ajv = new Ajv2020({ strictSchema: false, formats: {
      date: (value: string) => /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value,
    } })
    for (const entry of registry) {
      const request: RecordValue = presets[entry.preset_id].request
      if (entry.validator === 'validateEmbeddedBacktestResult') {
        const schema = backtestContract.components.schemas.FuturesRollRunRequest
        if (!ajv.validate({ ...schema, components: backtestContract.components }, request) || request.start_date > request.end_date) throw new Error('invalid_preset')
      }
      if (entry.validator === 'validateCalendarSpreadDaily') {
        if (!ajv.validate({ type: 'object', additionalProperties: false, required: dailyContract.paths['/data/futures-calendar-spread'].get.parameters.filter(p => p.required).map(p => p.name), properties: Object.fromEntries(dailyContract.paths['/data/futures-calendar-spread'].get.parameters.map(p => [p.name, p.schema])) }, request)) throw new Error('invalid_preset')
      }
      if (['validateOptionChain', 'validatePremiumPlane'].includes(entry.validator)) {
        const date = request.target_trade_date ?? request.as_of
        if (typeof date !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isFinite(Date.parse(date)) || new Date(date).toISOString().slice(0, 10) !== date ||
          request.option_product !== 'MO' || !['open', 'high', 'low', 'close'].includes(request.price_type)) throw new Error('invalid_preset')
      }
    }
    return { registry, presets }
  }

  async execute(command: RecordValue): Promise<unknown> {
    if (command.op === 'config') return this.configuration()
    if (command.op === 'response') {
      const bytes = Buffer.from(command.bytes, 'base64')
      if (bytes.subarray(0, 3).equals(Buffer.from([239, 187, 191]))) throw new Error('invalid_utf8')
      const body = parseStrict(new TextDecoder('utf-8', { fatal: true }).decode(bytes)) as RecordValue
      const { route, method, status } = command
      let valid = false
      if (route === '/data/futures-calendar-spread') {
        valid = method === 'get' && status === 200 && dailyResponse(status, body)
        if (valid) validateDaily(body, command.expectedRequest)
      } else if (route.startsWith('/backtesting/')) valid = backtestResponse(method, route, status, body)
      else if (route === '/mo-option-chain') { validateOptionChain(body); valid = true }
      else if (route === '/mo-option-premium-plane') { validatePremiumPlane(body); valid = true }
      else if (route === '/auth/login' || route === '/auth/me') {
        valid = this.authIdentity(body) === true
      }
      if (!valid) throw new Error('invalid_response')
      if (command.expectedRun && body.run_id !== command.expectedRun) throw new Error('run_mismatch')
      if (command.expectedRequest && route !== '/data/futures-calendar-spread' && !canonicalBytes(body.request).equals(canonicalBytes(command.expectedRequest))) throw new Error('request_mismatch')
      if (route.startsWith('/backtesting/') && route.endsWith('/{run_id}')) validateRunState(body as Run)
      if (route.endsWith('/result')) validateResultResponse(body)
      const ref = this.responses.push(body) - 1
      // These fields contain routing identities only. Financial data is never returned.
      return { ref, id: body.id, username: body.username, status: body.status,
        run_id: body.run_id, request: body.request }
    }
    if (command.op === 'bundle') {
      const entry = registry.find(item => item.bundle_id === command.id)
      if (!entry) throw new Error('invalid_identity')
      const resolveReference = (value: RecordValue): unknown => {
        if (!Object.hasOwn(value, '$ref')) return value
        const body = this.responses[value.$ref]
        if (body === undefined) throw new Error('invalid_reference')
        return value.field ? body[value.field] : body
      }
      const envelope = { bundle_format: 'demo_bundle_v1', ...entry,
        source: { kind: 'formal_http', description: entry.bundle_id === 'calendar_spread_daily'
          ? 'Complete authenticated FastAPI HTTP 200 Result; real-contract Close from retained Tushare/CFFEX facts. Historical accuracy and point-in-time metadata are not guaranteed. Static snapshot; no live market requests.'
          : 'Explicit authenticated HTTP capture. Static snapshot; no live market requests.' },
        request: resolveReference(command.request), result: resolveReference(command.result) }
      const { validator: _validator, path: _path, ...bundle } = envelope
      await writeFile(join(command.directory, entry.path), canonicalBytes(bundle))
      return null
    }
    if (command.op === 'manifest') {
      const bundles = []
      for (const entry of registry) bundles.push({ bundle_id: entry.bundle_id, path: entry.path,
        sha256: createHash('sha256').update(await readFile(join(command.directory, entry.path))).digest('hex') })
      await writeFile(join(command.directory, 'manifest.json'), canonicalBytes({ manifest_format: 'demo_manifest_v1', bundles }))
      return null
    }
    throw new Error('invalid_operation')
  }
}

export async function serve(): Promise<void> {
  const bridge = new CollectorBridge()
  for await (const line of createInterface({ input: process.stdin, crlfDelay: Infinity })) {
    try { process.stdout.write(JSON.stringify({ ok: true, data: await bridge.execute(JSON.parse(line)) }) + '\n') }
    catch (error) {
      const safe = new Set(['unsafe_number', 'duplicate_key', 'invalid_json', 'invalid_utf8', 'run_mismatch', 'request_mismatch'])
      process.stdout.write(JSON.stringify({ ok: false, reason: error instanceof Error && safe.has(error.message) ? error.message : 'validation_failed',
        fieldPath: (error as { fieldPath?: unknown })?.fieldPath }) + '\n')
    }
  }
}
