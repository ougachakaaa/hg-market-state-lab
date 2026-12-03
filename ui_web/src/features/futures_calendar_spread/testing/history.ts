import { indexCodes } from '../api/validateResult'
import type { History, ProductCode } from '../api/validateHistory'

import type { PriceBasis } from '../model/prices'

export function historyFixture(product: ProductCode = 'IM', basis: PriceBasis = 'close'): History {
  const days = ['2023-10-18', '2024-10-11', '2024-10-14', '2024-10-15', '2024-10-16', '2024-10-18']
  const point = (date: string, signed_spread = -3) => ({
    trade_date: date, futures_price: 97, underlying_price: 100, slot: "M0" as const, dte_days: 10,
    signed_spread, annualized_spread_ratio: -0.17,
  })
  return {
    product_code: product, underlying_index_code: indexCodes[product], coverage_status: 'partial',
    price_basis: basis, futures_price_field: basis, index_price_field: basis === 'settle' ? 'close' : basis,
    contract_codes: [product + '2312.CFX', product + '2412.CFX'],
    read_window: { start_date: '2023-10-18', end_date: '2024-10-20' },
    calendar_covered_ranges: [
      { start_date: '2023-10-18', end_date: '2024-10-16' },
      { start_date: '2024-10-18', end_date: '2024-10-19' },
    ],
    cffex_open_dates: days,
    selectable_trade_dates: days.filter(day => day !== '2024-10-15'),
    series: [
      { contract_code: product + '2312.CFX', observations: [point(days[0])] },
      { contract_code: product + '2412.CFX', observations: [point(days[1]), point(days[2]), point(days[4], 0), point(days[5], 12)] },
    ],
  }
}
