import { protectedRequest } from '../../../shared/http/protectedRequest'
import { matchesPriceResponse, validatePriceResult, type PriceQuery, type PriceResult, type ErrorResult } from './validateResult'
import {
  matchesHistoryMetadata, matchesHistoryResponse, validateHistory, validateHistoryMetadata,
  type History, type HistoryMetadata, type HistoryRequest,
} from './validateHistory'

const gateway = '/api/data/futures-calendar-spread'

export class QueryError extends Error {
  readonly kind: string
  readonly param: string | null
  readonly reason_code: string | null
  constructor(kind: string, param: string | null = null, reason_code: string | null = null) { super(kind); this.kind = kind; this.param = param; this.reason_code = reason_code }
}
const errors: Record<number, string[]> = {
  400: ['invalid_request'], 403: ['origin_forbidden'], 409: ['incomplete_inputs'],
  413: ['request_too_large', 'response_too_large'],
  422: ['slot_resolution_error', 'calculation_failure', 'statistical_failure'],
  502: ['input_contract_error'], 503: ['upstream_unavailable', 'transport_busy'], 500: ['internal_error'],
}
async function read(
  url: string, signal: AbortSignal, matches: typeof matchesPriceResponse,
  init: RequestInit = { method: 'GET' },
): Promise<unknown> {
  let response: Response
  try { response = await protectedRequest(url, signal, init) }
  catch (e) { if (signal.aborted || (e instanceof DOMException && e.name === 'AbortError')) throw e; throw new QueryError('network') }
  if (response.status === 401) throw new DOMException('Authentication required', 'AbortError')
  if (response.status === 504) throw new QueryError('gateway_timeout')
  let body: unknown
  try { body = await response.json() } catch { throw new QueryError('invalid_response') }
  if (signal.aborted) throw new DOMException('Cancelled', 'AbortError')
  if (!matches(response.status, body)) throw new QueryError('invalid_response')
  if (response.status !== 200) {
    const error = (body as ErrorResult).error
    if (!errors[response.status]?.includes(error.kind)) throw new QueryError('invalid_response')
    const reason = 'reason_code' in error ? error.reason_code : undefined
    const allowed: Record<string, string[]> = {
      incomplete_inputs: ['cache_incomplete', 'final_export_incomplete'],
      upstream_unavailable: ['credential_missing', 'cache_incompatible', 'operation_unavailable'],
      input_contract_error: ['malformed_export', 'malformed_ensure_result', 'upstream_request_rejected'],
    }
    if (reason != null && !allowed[error.kind]?.includes(reason)) throw new QueryError('invalid_response')
    throw new QueryError(error.kind, error.param ?? null, reason ?? null)
  }
  return body
}

export async function loadHistory(request: HistoryRequest, signal: AbortSignal): Promise<History> {
  const body = await read(gateway + '/history/query', signal, matchesHistoryResponse, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(request),
  })
  try { return validateHistory(body, request.product_code, request.price_basis, request) }
  catch { throw new QueryError('invalid_response') }
}

export async function loadHistoryMetadata(signal: AbortSignal): Promise<HistoryMetadata> {
  const body = await read(gateway + '/history/metadata', signal, matchesHistoryMetadata)
  try { return validateHistoryMetadata(body) }
  catch { throw new QueryError('invalid_response') }
}

export async function loadQuery(query: PriceQuery, signal: AbortSignal): Promise<PriceResult> {
  const body = await read(gateway + '/daily?' + new URLSearchParams(query), signal, matchesPriceResponse)
  try { return validatePriceResult(body, query) }
  catch { throw new QueryError('invalid_response') }
}
