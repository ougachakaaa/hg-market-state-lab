import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fetchMetadata, runForward, type ForwardMetadata, type ForwardResult, type Group } from '../api/forwardReturn'
import ForwardReturnPage from './ForwardReturnPage'

vi.mock('../api/forwardReturn', () => ({ fetchMetadata: vi.fn(), runForward: vi.fn() }))
vi.mock('react-plotly.js', () => ({
  default: ({ data }: { data: { x: number[] }[] }) => <output data-testid="quantiles">{data[0]?.x[3]}</output>,
}))

const metadata: ForwardMetadata = {
  listing_dates: { IM: '2022-07-22', IC: '2015-04-16' }, default_product: 'IM',
  beijing_current_date: '2024-06-13', observation_upper_bound: '2024-06-12', calendar_status: 'available',
  min_forward_horizon: 1, max_forward_horizon: 250, min_dte: 0, max_samples: 50000,
  traversable_dimensions: ['basis_range', 'forward_horizon'], default_start_date: 'listing_date',
  default_end_date: 'observation_upper_bound', basis_bounds_inclusive: true, dte_bounds_inclusive: true,
}
const entry = { start_date: '2024-06-07', end_date: '2024-06-07' }
const prices = { start_date: entry.start_date, end_date: '2024-06-11' }
const composition = { min_dte: 21, median_dte: 21, max_dte: 21, entry_date_span: entry, entry_count_by_year: { 2024: 1 } }
const stats = (value: number) => ({
  mean: value, median: value, variance: 0, standard_deviation: 0, min: value, max: value,
  p5: value, p25: value, p75: value, p95: value, positive_ratio: 1,
})
const returns = { futures_return: .1, basis_contribution: .06, index_contribution: .04, index_return: .036 }
const group: Group = {
  entry_qualified_count: 1, basis_rejected_count: 0, forward_exclusions: { horizon_not_observable: 0 },
  forward_excluded_count: 0, sample_count: 1, distinct_entry_date_count: 1, distinct_qualified_entry_date_count: 1,
  entry_date_coverage: 1, forward_sample_coverage: 1, entry_composition: composition,
  retained_composition: composition, status: 'ok', statistics_failure: null,
  statistics: {
    futures_return: stats(returns.futures_return), basis_contribution: stats(returns.basis_contribution),
    index_contribution: stats(returns.index_contribution), index_return: stats(returns.index_return),
  },
}
const window = {
  window: prices, status: 'complete' as const, requested_units: 2, successful_units: 2,
  missing_units: 0, pending_units: 0, failed_units: 0, complete: true,
}
const result: ForwardResult = {
  product: 'IM', entry_window: entry, execution_date: '2024-06-13', observation_upper_bound: null,
  required_observation_window: prices, forward_horizon: 1, annualization_days: 365,
  horizon_unit: 'cffex_trading_day', rate_unit: 'decimal_ratio', series_units: {}, variance_units: {},
  basis_condition: { lower_pp: -20, upper_pp: -15, lower_ratio: -.2, upper_ratio: -.15 },
  dte_bounds: { min_dte: 5, max_dte: null }, coverage: {
    calendar: [window], futures: window, index: { ...window, index_code: '000852.SH' },
  },
  candidate_count: 1, entry_exclusions: {}, admissible_count: 1, dte_excluded_count: 0,
  dte_included_count: 1, cffex_open_date_count: 1, conditional: group,
  benchmark: { ...group, basis_rejected_count: null },
  excess: { futures_return: 0, basis_contribution: 0, index_contribution: 0, index_return: 0 },
  unavailable_reason: null,
  trace: [{
    contract_code: 'IM2406.CFX', underlying_index_code: '000852.SH', entry_trade_date: '2024-06-07',
    terminal_trade_date: '2024-06-11', delist_date: '2024-06-28', entry_dte: 21,
    basis: -1, basis_rate: -.01, annualized_basis_rate: -.17, futures_close: 99, index_close: 100,
    terminal_futures_close: 109, terminal_index_close: 104, terminal_basis: 5,
    conditional_member: true, forward_status: 'retained', returns,
  }],
}

beforeEach(() => {
  vi.mocked(fetchMetadata).mockReset().mockResolvedValue(metadata)
  vi.mocked(runForward).mockReset()
})
afterEach(cleanup)

async function submit() {
  const button = await screen.findByRole('button', { name: '执行研究' })
  expect(screen.getByPlaceholderText('2024-06-12')).toBeTruthy()
  fireEvent.change(screen.getByLabelText('年化 Basis 下限（%）'), { target: { value: '-20' } })
  fireEvent.change(screen.getByLabelText('年化 Basis 上限（%）'), { target: { value: '-15' } })
  fireEvent.change(screen.getByLabelText('初始 DTE 下限'), { target: { value: '5' } })
  fireEvent.change(screen.getByLabelText('固定持有周期（CFFEX 开市日）'), { target: { value: '1' } })
  fireEvent.click(button)
}

it('executes once and displays the returned distribution, attribution and local trace', async () => {
  vi.mocked(runForward).mockResolvedValue({ result })
  render(<ForwardReturnPage />)
  await submit()
  await waitFor(() => expect(runForward).toHaveBeenCalledWith(expect.objectContaining({
    product: 'IM', basis_lower_pp: -20, basis_upper_pp: -15, forward_horizon: 1,
    min_dte: 5, start_date: null, end_date: null,
  }), expect.any(AbortSignal)))
  expect(await screen.findByText('远期收益概览')).toBeTruthy()
  expect(screen.getByTestId('quantiles').textContent).toBe('0.1')
  const segmentedBasis = screen.getByRole('radio', { name: 'Basis 贡献' })
  fireEvent.click(segmentedBasis)
  expect(screen.getByTestId('quantiles').textContent).toBe('0.06')
  const attribution = screen.getByRole('columnheader', { name: '均值增量' }).closest('table')!
  expect(within(attribution).getAllByText('0.0 个百分点')).toHaveLength(3)
  fireEvent.click(screen.getByText('合约日样本追溯（1）'))
  expect(await screen.findByText('IM2406.CFX')).toBeTruthy()
  expect(screen.getByText('条件组及 Benchmark')).toBeTruthy()
  expect(runForward).toHaveBeenCalledTimes(1)
})

it('distinguishes the coverage failure from an empty execution result', async () => {
  vi.mocked(runForward).mockResolvedValue({ error: {
    kind: 'coverage_insufficient', detail: 'Market data is incomplete.',
    param: null, stage: 'futures', coverage: null,
  } })
  render(<ForwardReturnPage />)
  await submit()
  expect(await screen.findByText('行情覆盖不足')).toBeTruthy()
  expect(screen.queryByText('远期收益概览')).toBeNull()
})
