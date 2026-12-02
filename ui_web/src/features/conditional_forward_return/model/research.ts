import type { ForwardRequest, ForwardResult } from '../api/forwardReturn'
import { formatPercent } from '../../../shared/format/number'

export const returnDimensions = [
  { value: 'futures_return', label: '综合收益', chartTitle: '期货综合收益分布' },
  { value: 'basis_contribution', label: '基差贡献', chartTitle: '基差贡献分布' },
  { value: 'index_contribution', label: '指数贡献', chartTitle: '指数贡献分布' },
] as const

export type ReturnDimension = typeof returnDimensions[number]['value']
export const groupNames = { conditional: '条件介入', benchmark: '无条件介入基准' } as const
export const chartGroups = ['conditional', 'benchmark'] as const
export type ChartGroup = typeof chartGroups[number]
export type ChartMode = ForwardResult['distribution']['chart_mode']
export const modeNames = { histogram: 'Histogram', kde: 'KDE' } as const
export type ResearchRequest = Omit<ForwardRequest, 'chart_mode' | 'bin_width_pp' | 'bandwidth_pp'>
export type ChartDraft = { mode: ChartMode; histogram: number | null; kde: number | null }

export const percent = (value: number | null | undefined) => formatPercent(value, '不可用')
export const percentagePoints = (value: number | null | undefined) => percent(value).replace('%', ' 个百分点')

export function displayDirection(value: number | null | undefined) {
  const formatted = percent(value)
  if (formatted === '不可用') return undefined
  if (formatted === '0.0%') return 0
  return formatted.startsWith('-') ? -1 : 1
}

export function appliedParameter(distribution: ForwardResult['distribution']) {
  return distribution.chart_mode === 'histogram' ? distribution.bin_width_pp : distribution.bandwidth_pp
}

export function chartParameters(draft: ChartDraft): Pick<ForwardRequest, 'chart_mode' | 'bin_width_pp' | 'bandwidth_pp'> {
  const value = draft[draft.mode]
  if (value == null || !Number.isFinite(value) || value / 100 <= 0) {
    throw new Error('请输入可表示为收益率的有限正数。')
  }
  return draft.mode === 'histogram'
    ? { chart_mode: draft.mode, bin_width_pp: value }
    : { chart_mode: draft.mode, bandwidth_pp: value }
}

export function effectiveRequest(result: ForwardResult): ResearchRequest {
  return {
    product: result.product,
    start_date: result.entry_window.start_date,
    end_date: result.entry_window.end_date,
    basis_lower_pp: result.basis_condition.lower_pp,
    basis_upper_pp: result.basis_condition.upper_pp,
    min_dte: result.dte_bounds.min_dte,
    max_dte: result.dte_bounds.max_dte,
    forward_horizon: result.forward_horizon,
  }
}

function sameValue(a: unknown, b: unknown): boolean {
  if (a === b) return true
  if (Array.isArray(a) || Array.isArray(b)) {
    return Array.isArray(a) && Array.isArray(b) && a.length === b.length
      && a.every((value: unknown, i) => sameValue(value, b[i]))
  }
  if (a == null || b == null || typeof a !== 'object' || typeof b !== 'object') return false
  const right = b as Record<string, unknown>
  const entries = Object.entries(a)
  return entries.length === Object.keys(right).length
    && entries.every(([key, value]) => Object.prototype.hasOwnProperty.call(right, key) && sameValue(value, right[key]))
}

export function sameStudy(a: ForwardResult, b: ForwardResult): boolean {
  return sameValue(effectiveRequest(a), effectiveRequest(b))
    && sameValue(a.basis_condition, b.basis_condition)
    && sameValue(a.conditional, b.conditional)
    && sameValue(a.benchmark, b.benchmark)
    && sameValue(a.excess, b.excess)
    && a.unavailable_reason === b.unavailable_reason
    && sameValue(a.trace, b.trace)
}
