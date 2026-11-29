import type { BasisMetadata, BasisRequest } from '../api/annualizedBasis'

export type DraftCombination = {
  id: string
  name: string
  start_date: string | null
  end_date: string | null
  min_dte: string
  max_dte: string
}
export type Draft = Pick<BasisMetadata['defaults'], 'product' | 'price_type' | 'chart_mode'> & {
  bin_width_pp: string
  bandwidth_pp: string
  lower_tail_exclusion_pct: string
  upper_tail_exclusion_pct: string
  combinations: DraftCombination[]
}
export type FieldErrors = Record<string, string>

export const fieldKey = (field: string, id?: string | null) => id ? `${id}:${field}` : field

export function listingDate(metadata: BasisMetadata, product: Draft['product']): string {
  return metadata.products.find(item => item.product === product)?.listing_date ?? ''
}

export function newCombination(sequence: number, defaults: BasisMetadata['defaults']): DraftCombination {
  return {
    id: `combination-${sequence}`, name: `组合 ${sequence}`, start_date: null, end_date: null,
    min_dte: String(defaults.min_dte), max_dte: defaults.max_dte == null ? '' : String(defaults.max_dte),
  }
}

export function initialDraft({ defaults }: BasisMetadata): Draft {
  return {
    product: defaults.product, price_type: defaults.price_type, chart_mode: defaults.chart_mode,
    bin_width_pp: String(defaults.bin_width_pp), bandwidth_pp: String(defaults.bandwidth_pp),
    lower_tail_exclusion_pct: String(defaults.lower_tail_exclusion_pct),
    upper_tail_exclusion_pct: String(defaults.upper_tail_exclusion_pct),
    combinations: [newCombination(1, defaults)],
  }
}

function validDate(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const date = new Date(value + 'T00:00:00Z')
  return Number.isFinite(+date) && date.toISOString().slice(0, 10) === value
}

function decimalParts(value: number) {
  const [coefficient, exponent = '0'] = String(value).split('e')
  const [whole, fractional = ''] = coefficient.split('.')
  return { digits: BigInt(whole + fractional), exponent: Number(exponent) - fractional.length }
}

function reachesLimit(lower: number, upper: number, limit: number) {
  const values = [lower, upper, limit].map(decimalParts)
  const exponent = Math.min(...values.map(value => value.exponent))
  const [left, right, max] = values.map(value => value.digits * 10n ** BigInt(value.exponent - exponent))
  return left + right >= max
}

export function validateDraft(draft: Draft, metadata: BasisMetadata): { errors: FieldErrors; request?: BasisRequest } {
  const { constraints, beijing_current_date: today } = metadata
  const listed = listingDate(metadata, draft.product)
  const errors: FieldErrors = {}
  if (!listed) errors.product = '请选择已发布的品种。'
  if (!metadata.price_types.includes(draft.price_type)) errors.price_type = '请选择已发布的价格口径。'
  if (!constraints.chart_modes.includes(draft.chart_mode)) errors.chart_mode = '请选择已发布的图表模式。'

  const histogram = draft.chart_mode === 'histogram'
  const chartField = histogram ? 'bin_width_pp' : 'bandwidth_pp'
  const chartValue = Number(draft[chartField])
  const chartMinimum = histogram ? constraints.min_bin_width_pp_exclusive : constraints.min_bandwidth_pp_exclusive
  if (!Number.isFinite(chartValue) || chartValue <= chartMinimum || chartValue / 100 <= 0) {
    errors[chartField] = '请输入可表示为正比率的百分点数。'
  }

  const tailFields = ['lower_tail_exclusion_pct', 'upper_tail_exclusion_pct'] as const
  const [lower, upper] = tailFields.map(field => {
    const value = Number(draft[field])
    if (draft[field] === '' || !Number.isFinite(value)
      || value < constraints.min_tail_exclusion_pct || value >= constraints.max_tail_sum_pct_exclusive) {
      errors[field] = '请输入 0 至 100 之间的百分数，允许 0。'
    }
    return value
  })
  if (tailFields.every(field => !errors[field]) && reachesLimit(lower, upper, constraints.max_tail_sum_pct_exclusive)) {
    errors.upper_tail_exclusion_pct = '左右尾排除比例合计必须小于 100%。'
  }

  if (draft.combinations.length < constraints.min_combinations || draft.combinations.length > constraints.max_combinations) {
    errors.combinations = `请输入 ${constraints.min_combinations} 至 ${constraints.max_combinations} 个组合。`
  }
  const ids = new Set<string>()
  const combinations = draft.combinations.map(group => {
    const { id, name, start_date, end_date } = group
    if (!id || ids.has(id)) errors[fieldKey('id', id)] = '组合 ID 必须唯一。'
    ids.add(id)
    if (!name) errors[fieldKey('name', id)] = '请输入组合名称。'
    for (const field of ['start_date', 'end_date'] as const) {
      const value = group[field]
      if (value !== null) {
        if (!validDate(value)) errors[fieldKey(field, id)] = '请输入有效日期 YYYY-MM-DD。'
        else if (value < listed) errors[fieldKey(field, id)] = `日期早于品种上市日 ${listed}。`
        else if (value > today) errors[fieldKey(field, id)] = `日期晚于北京时间今日 ${today}。`
      }
    }
    const start = start_date ?? listed
    const end = end_date ?? metadata.previous_cffex_trading_day
    if (!errors[fieldKey('start_date', id)] && !errors[fieldKey('end_date', id)]
      && (end ? start > end : start >= today)) {
      errors[fieldKey('end_date', id)] = '结束日期必须等于或晚于开始日期。'
    }
    const [min, max] = (['min_dte', 'max_dte'] as const).map(field => {
      if (group[field] === '') return null
      const value = Number(group[field])
      if (!Number.isSafeInteger(value) || value < constraints.min_dte) {
        errors[fieldKey(field, id)] = '请输入非负整数，或留空表示不限。'
      }
      return value
    })
    if (min !== null && max !== null && min > max && !errors[fieldKey('max_dte', id)]) {
      errors[fieldKey('max_dte', id)] = '最大 DTE 必须大于或等于最小 DTE。'
    }
    return { id, name, start_date, end_date, min_dte: min, max_dte: max }
  })
  if (Object.keys(errors).length) return { errors }
  const common = {
    product: draft.product, price_type: draft.price_type, combinations,
    lower_tail_exclusion_pct: lower, upper_tail_exclusion_pct: upper,
  }
  return {
    errors,
    request: histogram ? { ...common, chart_mode: 'histogram', bin_width_pp: chartValue }
      : { ...common, chart_mode: 'kde', bandwidth_pp: chartValue },
  }
}
