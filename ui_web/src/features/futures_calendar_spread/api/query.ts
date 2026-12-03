import { protectedRequest } from '../../../shared/http/protectedRequest'
import { matchesResponse, validateResult, type Query, type Result, type ErrorResult } from './validateResult'
import { matchesHistoryResponse, validateHistory, type History, type ProductCode } from './validateHistory'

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
async function read(url: string, signal: AbortSignal, matches: typeof matchesResponse): Promise<unknown> {
  let response: Response
  try { response = await protectedRequest(url, signal, { method: 'GET' }) }
  catch (e) { if (signal.aborted || (e instanceof DOMException && e.name === 'AbortError')) throw e; throw new QueryError('network') }
  if (response.status === 401) throw new DOMException('Authentication required', 'AbortError')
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

export async function loadHistory(product: ProductCode, signal: AbortSignal): Promise<History> {
  const body = await read(gateway + '/history?' + new URLSearchParams({ product_code: product }), signal, matchesHistoryResponse)
  try { return validateHistory(body, product) }
  catch { throw new QueryError('invalid_response') }
}

export async function loadQuery(query: Query, signal: AbortSignal): Promise<Result> {
  const body = await read(gateway + '?' + new URLSearchParams(query), signal, matchesResponse)
  try {
    const result = validateResult(body, query)
    if (!Object.hasOwn(result, 'underlying_index') || !Object.hasOwn(result, 'futures_spot_comparisons')) throw new Error('Missing online Daily fields')
    return result
  } catch { throw new QueryError('invalid_response') }
}
