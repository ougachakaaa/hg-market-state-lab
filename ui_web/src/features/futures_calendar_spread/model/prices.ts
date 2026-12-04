import type { components } from '../api/calendarSpread.generated'

export type PriceBasis = components['schemas']['DailyPriceEcho']['price_basis']
export const priceOptions = [
  { value: 'open', short: 'O', label: '开盘价' },
  { value: 'close', short: 'C', label: '收盘价' },
  { value: 'high', short: 'H', label: '最高价' },
  { value: 'low', short: 'L', label: '最低价' },
  { value: 'settle', short: 'S', label: '结算价' },
] as const
export const priceLabels = { open: '开盘价', close: '收盘价', high: '最高价', low: '最低价', settle: '结算价' }
export const extremeNote = '两侧日线极值可能出现在不同时间，不能用于确定日内基差极值。'

export function matchesPriceFields(basis: PriceBasis, futures: PriceBasis, index: PriceBasis) {
  return futures === basis && index === (basis === 'settle' ? 'close' : basis)
}

export function readPrice(value: { close: number | null } | { price: number | null } | null | undefined) {
  return value == null ? null : 'price' in value ? value.price : value.close
}
