import { validateResult, type PriceResult, type Result } from '../api/validateResult'
import type { PriceBasis } from '../model/prices'
import daily from './daily_spot.json'

export function priceDaily(basis: PriceBasis = 'settle', legacy: Result = validateResult(daily)): PriceResult {
  const withPrice = <T extends { close: number | null }>({ close, ...fields }: T) => ({
    ...fields, price: close,
  })
  const { request, day, underlying_index, futures_spot_comparisons, source_context, ...fields } = legacy
  return {
    ...fields,
    request: { ...request, operation: 'query_daily_spreads_by_price', price_basis: basis },
    source_context: { ...source_context, price_field: basis },
    futures_price_field: basis,
    index_price_field: basis === 'settle' ? 'close' : basis,
    day: {
      ...day, observations: day.observations.map(({ near, far, reason, ...row }) => ({
        ...row, near: near && withPrice(near), far: far && withPrice(far),
        reason: reason === 'nonpositive_close' ? 'nonpositive_price' : reason,
      })),
    },
    underlying_index: withPrice(underlying_index!),
    futures_spot_comparisons: futures_spot_comparisons!.map(({ futures, underlying_index, reason, ...row }) => ({
      ...row, futures: futures && withPrice(futures), underlying_index: withPrice(underlying_index),
      reason: reason === 'nonpositive_close' ? 'nonpositive_price' : reason,
    })),
  }
}
