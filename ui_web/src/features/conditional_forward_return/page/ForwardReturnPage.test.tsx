import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fetchMetadata, runForward, type ForwardMetadata, type ForwardResult, type Group } from '../api/forwardReturn'
import ForwardReturnPage from './ForwardReturnPage'

vi.mock('../api/forwardReturn', () => ({ fetchMetadata: vi.fn(), runForward: vi.fn() }))
vi.mock('react-plotly.js', () => ({
  default: ({ data, layout, onClick }: {
    data: { type: string; x: number[]; customdata?: unknown[]; visible: boolean }[]
    layout: { shapes?: { x0: number; y0: number; y1: number }[]; xaxis: { range: number[] } }
    onClick: (event: { points: { customdata: unknown }[] }) => void
  }) => <button type="button" data-testid="distribution-plot"
    data-xrange={JSON.stringify(layout.xaxis.range)}
    data-zero={JSON.stringify(layout.shapes?.[0])}
    data-visible={data.map(item => item.visible).join(',')}
    onClick={() => onClick({ points: [{ customdata: data[0]?.customdata?.[0] }] })}
  >{data[0]?.type}</button>,
}))

const metadata: ForwardMetadata = {
  listing_dates: { IM: '2022-07-22', IC: '2015-04-16' }, default_product: 'IM',
  beijing_current_date: '2024-06-13', observation_upper_bound: '2024-06-12', calendar_status: 'available',
  min_forward_horizon: 1, max_forward_horizon: 250, min_dte: 0, max_samples: 50000,
  traversable_dimensions: ['basis_range', 'forward_horizon'], default_start_date: 'listing_date',
  default_end_date: 'observation_upper_bound', basis_bounds_inclusive: true, dte_bounds_inclusive: true,
  chart_modes: ['histogram', 'kde'], default_chart_mode: 'histogram',
  default_bin_width_pp: 1, default_bandwidth_pp: 1, max_histogram_bins_per_dimension: 1000,
  max_total_histogram_bins: 3000, max_kde_grid_points: 513, max_kde_contributions: 51_300_000,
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
const histogramGroup = { status: 'ok' as const, histogram: [{ count: 1, frequency: 1 }] }
const histogramDimension = (value: number) => ({
  conditional: histogramGroup,
  benchmark: histogramGroup,
  histogram_edges: [value, value + .01],
  bin_index_by_trace: [0],
  kde_resolution_limited: false,
})
const kdeDimension = (value: number) => ({
  conditional: { status: 'ok' as const, kde_density: [2, 3] },
  benchmark: { status: 'ok' as const, kde_density: [2, 3] },
  kde_grid: [value - .01, value + .01],
  kde_resolution_limited: false,
})
const kde: ForwardResult['distribution'] = {
  chart_mode: 'kde', bandwidth_pp: 1,
  dimensions: {
    futures_return: kdeDimension(.1), basis_contribution: kdeDimension(.06), index_contribution: kdeDimension(.04),
  },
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
  distribution: {
    chart_mode: 'histogram', bin_width_pp: 1,
    dimensions: {
      futures_return: histogramDimension(.1), basis_contribution: histogramDimension(.06), index_contribution: histogramDimension(.04),
    },
  },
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

async function submit(horizon = '1') {
  const button = await screen.findByRole('button', { name: '执行研究' })
  expect(screen.getByPlaceholderText('2024-06-12')).toBeTruthy()
  fireEvent.change(screen.getByLabelText('年化 Basis 下限（%）'), { target: { value: '-20' } })
  fireEvent.change(screen.getByLabelText('年化 Basis 上限（%）'), { target: { value: '-15' } })
  fireEvent.change(screen.getByLabelText('初始 DTE 下限'), { target: { value: '5' } })
  fireEvent.change(screen.getByLabelText('固定持有周期（CFFEX 开市日）'), { target: { value: horizon } })
  fireEvent.click(button)
}

it('shows three numeric charts, descriptive statistics, attribution and bin trace', async () => {
  const futuresChart = result.distribution.dimensions.futures_return
  const withTwoGroups: ForwardResult = {
    ...result,
    trace: [...result.trace, { ...result.trace[0], contract_code: 'IM2407.CFX', conditional_member: false }],
    distribution: { ...result.distribution, dimensions: {
      ...result.distribution.dimensions,
      futures_return: { ...futuresChart, bin_index_by_trace: [0, 0] },
    } },
    conditional: { ...result.conditional, statistics: {
      ...result.conditional.statistics!,
      basis_contribution: { ...stats(.06), p25: .0254, p75: .0516 },
    } },
  }
  vi.mocked(runForward).mockResolvedValue({ result: withTwoGroups })
  render(<ForwardReturnPage />)
  await submit()
  await waitFor(() => expect(runForward).toHaveBeenCalledWith(expect.objectContaining({
    product: 'IM', basis_lower_pp: -20, basis_upper_pp: -15, forward_horizon: 1,
    min_dte: 5, start_date: null, end_date: null, chart_mode: 'histogram', bin_width_pp: 1,
  }), expect.any(AbortSignal)))
  expect(await screen.findByText('收益概览与研究摘要')).toBeTruthy()
  expect(screen.getAllByTestId('distribution-plot')).toHaveLength(3)
  const chart = screen.getByLabelText('期货综合收益分布')
  const plot = within(chart).getByTestId('distribution-plot')
  expect(JSON.parse(plot.dataset.zero!)).toMatchObject({ x0: 0, y0: 0, y1: 1 })
  expect(JSON.parse(plot.dataset.xrange!)[0]).toBeLessThan(0)
  const toggle = within(chart).getByRole('button', { name: /^条件介入$/ })
  fireEvent.click(toggle)
  expect(plot.dataset.visible).toBe('false,true')
  fireEvent.click(toggle)
  expect(plot.dataset.visible).toBe('true,true')

  fireEvent.click(screen.getByRole('radio', { name: '基差贡献' }))
  const statsTable = screen.getByRole('columnheader', { name: '统计指标' }).closest('table')!
  expect(within(statsTable).getByRole('row', { name: /IQR 2.6% 0.0% 2.6 个百分点/ })).toBeTruthy()
  expect(screen.getAllByTestId('distribution-plot')).toHaveLength(3)
  const attribution = screen.getByRole('columnheader', { name: '均值增量' }).closest('table')!
  expect(within(attribution).getAllByText('0.0 个百分点')).toHaveLength(3)
  expect(within(screen.getByRole('list', { name: '研究摘要' })).getAllByRole('listitem')).toHaveLength(4)
  expect(screen.getByText(/平均增量 显示精度下持平/)).toBeTruthy()

  expect(screen.queryByText('IM2406.CFX')).toBeNull()
  fireEvent.click(plot)
  expect(await screen.findByText('IM2406.CFX')).toBeTruthy()
  expect(screen.queryByText('IM2407.CFX')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: '清除分箱筛选' }))
  expect(await screen.findByText('IM2407.CFX')).toBeTruthy()
  expect(runForward).toHaveBeenCalledTimes(1)
})

it('applies KDE with effective 20-day conditions and guards overlapping submissions', async () => {
  const displayed = { ...result, forward_horizon: 20 }
  vi.mocked(runForward).mockResolvedValueOnce({ result: displayed })
  let finish!: (value: { result: ForwardResult }) => void
  vi.mocked(runForward).mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  render(<ForwardReturnPage />)
  await submit('20')
  await screen.findByText(/已应用 Histogram/)
  const horizon = screen.getByLabelText('固定持有周期（CFFEX 开市日）') as HTMLInputElement
  fireEvent.change(horizon, { target: { value: '30' } })
  fireEvent.click(screen.getByRole('radio', { name: 'KDE' }))
  const apply = screen.getByRole('button', { name: '应用图表设置' })
  fireEvent.click(apply)
  fireEvent.click(apply)
  fireEvent.click(screen.getByRole('button', { name: '执行研究' }))
  expect(runForward).toHaveBeenCalledTimes(2)
  expect(runForward).toHaveBeenLastCalledWith({
    product: 'IM', start_date: entry.start_date, end_date: entry.end_date,
    basis_lower_pp: -20, basis_upper_pp: -15, min_dte: 5, max_dte: null, forward_horizon: 20,
    chart_mode: 'kde', bandwidth_pp: 1,
  }, expect.any(AbortSignal))
  finish({ result: { ...displayed, distribution: kde } })
  expect(await screen.findByText(/已应用 KDE/)).toBeTruthy()
  expect(horizon.value).toBe('30')
  expect(screen.getAllByTestId('distribution-plot').map(plot => plot.textContent)).toEqual(['scatter', 'scatter', 'scatter'])
})

it.each(['trace', 'trace order', 'groups', 'request'] as const)('preserves the displayed study after a %s change or failure', async (scenario) => {
  const displayed = { ...result, trace: [
    ...result.trace, { ...result.trace[0], contract_code: 'IM2407.CFX' },
  ] }
  vi.mocked(runForward).mockResolvedValueOnce({ result: displayed })
  if (scenario === 'request') vi.mocked(runForward).mockRejectedValueOnce(new Error('网络请求失败'))
  else vi.mocked(runForward).mockResolvedValueOnce({ result: {
    ...displayed, distribution: kde,
    ...(scenario === 'trace' && { trace: [{ ...displayed.trace[0], terminal_futures_close: 110 }, displayed.trace[1]] }),
    ...(scenario === 'trace order' && { trace: [...displayed.trace].reverse() }),
    ...(scenario === 'groups' && { benchmark: { ...displayed.benchmark, forward_sample_coverage: .5 } }),
  } })
  render(<ForwardReturnPage />)
  await submit()
  await screen.findByText(/已应用 Histogram/)
  fireEvent.click(screen.getByRole('radio', { name: 'KDE' }))
  fireEvent.click(screen.getByRole('button', { name: '应用图表设置' }))
  expect(await screen.findByText('图表设置未应用')).toBeTruthy()
  expect(screen.getByText(scenario === 'request' ? '网络请求失败' : /请重新执行研究/)).toBeTruthy()
  expect(screen.getByText(/已应用 Histogram/)).toBeTruthy()
  expect(screen.getAllByTestId('distribution-plot').every(plot => plot.textContent === 'bar')).toBe(true)
})

it('shows group-specific empty and failure states alongside usable distributions', async () => {
  const failed = { status: 'chart_failed' as const, failure: { kind: 'calculation_failed' as const, detail: 'Chart failed.' } }
  vi.mocked(runForward).mockResolvedValue({ result: {
    ...result, trace: [], excess: null,
    conditional: { ...result.conditional, status: 'empty', sample_count: 0, statistics: null },
    benchmark: { ...result.benchmark, status: 'statistics_failed', statistics: null,
      statistics_failure: { method: 'mean', detail: 'Statistics failed.' } },
    distribution: { ...result.distribution, dimensions: {
      ...result.distribution.dimensions,
      futures_return: { ...result.distribution.dimensions.futures_return,
        conditional: { status: 'empty' }, benchmark: failed },
    } },
  } })
  render(<ForwardReturnPage />)
  await submit()
  expect(await screen.findByText('条件介入无有效远期样本')).toBeTruthy()
  expect(screen.getByText('无条件介入基准统计失败')).toBeTruthy()
  expect(screen.getByText('无条件介入基准图表计算失败')).toBeTruthy()
  expect(screen.getAllByTestId('distribution-plot')).toHaveLength(2)
  expect(screen.getAllByText('不可用').length).toBeGreaterThan(0)
})

it('presents a coverage failure without replacing it with an empty execution result', async () => {
  vi.mocked(runForward).mockResolvedValue({ error: {
    kind: 'coverage_insufficient', detail: 'Market data is incomplete.',
    param: null, stage: 'futures', coverage: null,
  } })
  render(<ForwardReturnPage />)
  await submit()
  expect(await screen.findByText('行情覆盖不足')).toBeTruthy()
  expect(screen.queryByText('收益概览与研究摘要')).toBeNull()
})
