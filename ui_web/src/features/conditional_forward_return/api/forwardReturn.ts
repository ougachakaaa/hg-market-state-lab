import { protectedRequest } from '../../../shared/http/protectedRequest'
import type { components, operations } from './forwardReturn.generated'

type Execute = operations['execute_conditional_forward_return']
export type ForwardRequest = Execute['requestBody']['content']['application/json']
export type ForwardResult = Execute['responses'][200]['content']['application/json']
export type ForwardMetadata = components['schemas']['ForwardReturnMetadata']
export type ForwardError = components['schemas']['ForwardReturnErrorBody']
export type Group = components['schemas']['Group']
export type Trace = ForwardResult['trace'][number]
export type Coverage = ForwardResult['coverage']
export type Product = components['schemas']['Product']

const base = '/api/research/v2/futures-basis/conditional-forward-return'

export async function fetchMetadata(signal: AbortSignal): Promise<ForwardMetadata> {
  const response = await protectedRequest(base + '/metadata', signal)
  if (!response.ok) throw new Error('无法读取研究参数')
  return await response.json() as ForwardMetadata
}

export async function runForward(request: ForwardRequest, signal: AbortSignal) {
  const response = await protectedRequest(base, signal, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(request),
  })
  if (response.ok) return { result: await response.json() as ForwardResult }
  const payload = await response.json().catch(() => null) as { error?: Partial<ForwardError> } | null
  const error = payload?.error
  if (error?.kind && typeof error.detail === 'string' && 'coverage' in error) {
    return { error: error as ForwardError }
  }
  throw new Error(error?.detail ?? '研究请求失败，请重试。')
}
