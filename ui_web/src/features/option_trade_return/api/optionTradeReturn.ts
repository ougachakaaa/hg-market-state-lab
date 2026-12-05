import { protectedRequest } from '../../../shared/http/protectedRequest'
import type { components, operations } from './optionTradeReturn.generated'

export type OptionSchema = components['schemas']
type Execute = operations['execute_option_trade_return']
export type ResearchRequest = Execute['requestBody']['content']['application/json']
export type ResearchResult = Execute['responses'][200]['content']['application/json']
export type ResearchMetadata = OptionSchema['ResearchMetadata']

const endpoint = '/api/research/v2/equity-index-options/trade-return'

export class ResearchError extends Error {
  readonly body: OptionSchema['OptionTradeReturnErrorBody']

  constructor(body: OptionSchema['OptionTradeReturnErrorBody']) {
    super(body.detail)
    this.body = body
  }
}

export async function getMetadata(signal: AbortSignal): Promise<ResearchMetadata> {
  const response = await protectedRequest(endpoint + '/metadata', signal)
  if (!response.ok) throw new Error(`无法读取研究配置（HTTP ${response.status}）`)
  return await response.json() as ResearchMetadata
}

export async function executeResearch(body: ResearchRequest, signal: AbortSignal): Promise<ResearchResult> {
  const response = await protectedRequest(endpoint, signal, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (response.ok) return await response.json() as ResearchResult
  const payload = await response.json().catch(() => null) as
    { error?: OptionSchema['OptionTradeReturnErrorBody'] } | null
  const error = payload?.error
  if (error?.kind && typeof error.detail === 'string') throw new ResearchError(error)
  throw new Error(`研究请求失败（HTTP ${response.status}）`)
}
