import { matchesPriceFields, type PriceBasis } from '../model/prices'
import openapi from './calendarSpread.openapi.json'
import type { components } from './calendarSpread.generated'
import { compileSchema, indexCodes, products, responseMatcher, type Query } from './validateResult'

export type History = components['schemas']['BasisHistoryResponse']
export type ProductCode = Query['product_code']
const validSchema = compileSchema(openapi.components.schemas.BasisHistoryResponse)
export type HistoryRequest = components['schemas']['BasisHistoryExecutionRequest']
export type HistoryMetadata = components['schemas']['BasisHistoryMetadataResponse']
export const matchesHistoryResponse = responseMatcher(openapi.paths['/data/futures-calendar-spread/history/query'].post.responses)
export const matchesHistoryMetadata = responseMatcher(openapi.paths['/data/futures-calendar-spread/history/metadata'].get.responses)

export function validateHistoryMetadata(body: unknown): HistoryMetadata {
  const metadata = body as HistoryMetadata
  check(Object.keys(metadata.listing_dates).length === products.length)
  check(products.every(code => metadata.listing_dates[code] && metadata.listing_dates[code] <= metadata.today))
  return metadata
}

function check(valid: unknown): asserts valid {
  if (!valid) throw new Error('Invalid Calendar Spread history association')
}
function strictlyIncreasing(values: readonly string[]) {
  return values.every((value, i) => i === 0 || values[i - 1] < value)
}

export function validateHistory(
  body: unknown, product: ProductCode, basis: PriceBasis,
  requested?: Pick<HistoryRequest, 'start_date' | 'end_date'>,
): History {
  check(validSchema(body))
  const history = body as History
  check(history.product_code === product && history.underlying_index_code === indexCodes[product])
  check(history.price_basis === basis && matchesPriceFields(basis, history.futures_price_field, history.index_price_field))
  const canonicalCode = new RegExp('^' + product + '\\d{2}(0[1-9]|1[0-2])\\.CFX$')
  check(strictlyIncreasing(history.contract_codes) && history.contract_codes.every(code => canonicalCode.test(code)))
  const codes = new Set(history.contract_codes)
  const { read_window: window, calendar_covered_ranges: ranges, cffex_open_dates: open, selectable_trade_dates: dates, series } = history
  check(window.start_date <= window.end_date)
  if (requested) check(window.start_date === requested.start_date && window.end_date === requested.end_date)
  ranges.forEach(({ start_date: start, end_date: end }, i) => {
    check(window.start_date <= start && start <= end && end <= window.end_date)
    check(i === 0 || Date.parse(start) - Date.parse(ranges[i - 1].end_date) > 86_400_000)
  })
  if (history.coverage_status === 'complete') {
    check(ranges.length === 1 && ranges[0].start_date === window.start_date && ranges[0].end_date === window.end_date)
  }
  check(strictlyIncreasing(open))
  let range = 0
  for (const day of open) {
    while (range < ranges.length && day > ranges[range].end_date) range++
    check(ranges[range] && day >= ranges[range].start_date)
  }
  const openDates = new Set(open)
  const observed = new Set<string>()
  check(strictlyIncreasing(series.map(curve => curve.contract_code)))
  for (const { contract_code: code, observations } of series) {
    check(codes.has(code) && strictlyIncreasing(observations.map(point => point.trade_date)))
    for (const point of observations) {
      check(openDates.has(point.trade_date) && Number.isSafeInteger(point.dte_days) && point.dte_days > 0)
      observed.add(point.trade_date)
    }
  }
  check(strictlyIncreasing(dates) && dates.length === observed.size && dates.every(day => observed.has(day)))
  return history
}
