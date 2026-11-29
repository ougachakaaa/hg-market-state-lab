import { protectedRequest } from '../../../shared/http/protectedRequest'
import type { components, operations } from './annualizedBasis.generated'

type Operation = operations['execute_annualized_basis_distribution']
export type BasisRequest = Operation['requestBody']['content']['application/json']
export type BasisResult = Operation['responses'][200]['content']['application/json']
export type BasisMetadata = operations['get_annualized_basis_distribution_metadata']['responses'][200]['content']['application/json']
export type BasisObservation = BasisResult['observations'][number]
export type BasisReference = BasisResult['combinations'][number]['sample_references'][number]
type ProductFailure = components['schemas']['AnnualizedBasisDistributionErrorResponse']
type AccessFailure = components['schemas']['AuthErrorResponse']
export type BasisError = ProductFailure['error']
export type BasisCoverage = BasisResult['coverage']
export type BasisCombination = BasisResult['combinations'][number]

const endpoint = '/api/research/v2/futures-basis/annualized-basis-distribution'

export async function getBasisMetadata(signal: AbortSignal) {
  const response = await protectedRequest(endpoint + '/metadata', signal)
  if (!response.ok) throw new Error('无法读取研究参数。')
  return await response.json() as BasisMetadata
}

export async function executeBasis(request: BasisRequest, signal: AbortSignal) {
  const response = await protectedRequest(endpoint, signal, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(request),
  })
  if (response.ok) {
    const json = await response.text()
    const started = performance.now()
    const result = JSON.parse(json) as BasisResult
    performance.clearMeasures('annualized-basis: JSON parse')
    performance.measure('annualized-basis: JSON parse', { start: started, end: performance.now() })
    return { result }
  }
  const body = await response.json().catch(() => null) as ProductFailure | AccessFailure | null
  const error = body?.error
  if (error && typeof error === 'object' && 'coverage' in error) return { error }
  const fallback: BasisError = {
    kind: 'internal_error', detail: error?.detail ?? '研究请求未完成，请重试。', param: null, coverage: null, combination_id: null, stage: null,
  }
  return { error: fallback }
}
