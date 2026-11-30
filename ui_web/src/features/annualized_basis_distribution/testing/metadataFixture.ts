import type { BasisMetadata } from '../api/annualizedBasis'

export const metadata: BasisMetadata = {
  products: [{ product: 'IF', listing_date: '2010-04-16' }, { product: 'IM', listing_date: '2022-07-22' }],
  price_types: ['open', 'high', 'low', 'close', 'settle'],
  defaults: {
    product: 'IM', price_type: 'close', chart_mode: 'histogram', bin_width_pp: 1, bandwidth_pp: 1,
    min_dte: 4, max_dte: null, lower_tail_exclusion_pct: 0, upper_tail_exclusion_pct: 0,
  },
  constraints: {
    chart_modes: ['histogram', 'kde'], min_bin_width_pp_exclusive: 0, min_bandwidth_pp_exclusive: 0,
    min_tail_exclusion_pct: 0, max_tail_sum_pct_exclusive: 100, min_dte: 0,
    min_combinations: 1, max_combinations: 32, max_histogram_bins: 1000,
    max_observations: 50000, max_sample_references: 100000,
  },
  beijing_current_date: '2026-11-29', previous_cffex_trading_day: '2026-11-27', calendar_status: 'available',
}
