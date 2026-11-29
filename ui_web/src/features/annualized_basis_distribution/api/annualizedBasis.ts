import { protectedRequest } from '../../../shared/http/protectedRequest'
import type { components, operations } from './annualizedBasis.generated'

type Operation = operations['execute_annualized_basis_distribution']
export type BasisRequest = Operation['requestBody']['content']['application/json']
export type BasisResult = Operation['responses'][200]['content']['application/json']
type ProductFailure = components['schemas']['AnnualizedBasisDistributionErrorResponse']
type AccessFailure = components['schemas']['AuthErrorResponse']
export type BasisError = ProductFailure['error']
export type BasisCoverage = BasisResult['coverage']
export type BasisCombination = BasisResult['combinations'][number]

const endpoint = '/api/research/v2/futures-basis/annualized-basis-distribution'

export async function executeBasis(request: BasisRequest, signal: AbortSignal) {
  const response = await protectedRequest(endpoint, signal, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(request),
  })
  if (response.ok) return { result: await response.json() as BasisResult }
  const body = await response.json().catch(() => null) as ProductFailure | AccessFailure | null
  const error = body?.error
  if (error && typeof error === 'object' && 'coverage' in error) return { error }
  const fallback: BasisError = {
    kind: 'internal_error', detail: error?.detail ?? '研究请求未完成，请重试。', param: null, coverage: null,
  }
  return { error: fallback }
}
