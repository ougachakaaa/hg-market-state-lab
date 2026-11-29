import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { executeBasis, getBasisMetadata, type BasisMetadata, type BasisResult } from '../api/annualizedBasis'
import AnnualizedBasisPage from './AnnualizedBasisPage'
import { defaultRange, distributionTraces, intervalLabels, majorTicks } from '../charts/distribution'

vi.mock('../api/annualizedBasis', () => ({ executeBasis: vi.fn(), getBasisMetadata: vi.fn() }))
vi.mock('../charts/DistributionChart', () => ({
  DistributionChart: ({ visible, onBin }: { visible: { id: string }[]; onBin: (id: string, bin: number) => void }) =>
    visible.length ? <button data-testid="chart" onClick={() => onBin(visible[0].id, 0)}>{visible.map(group => group.id).join(',')}</button> : null,
}))

const metadata: BasisMetadata = {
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

beforeEach(() => {
  vi.mocked(getBasisMetadata).mockReset().mockResolvedValue(metadata)
  vi.mocked(executeBasis).mockReset()
})
afterEach(cleanup)

const result: BasisResult = {
  product: 'IM', price_type: 'close', chart_mode: 'histogram', bin_width_pp: 1, bin_width_ratio: .01,
  execution_date: '2026-11-29', lower_tail_exclusion_pct: 0, upper_tail_exclusion_pct: 0,
  annualization_days: 365, rate_unit: 'decimal_ratio', variance_unit: 'decimal_ratio_squared',
  histogram_edges: [-.01, 0, .01],
  coverage: {
    futures: [], index: [], observation_window: null,
    exclusions: { outside_lifecycle: 0, nonpositive_dte: 0, invalid_futures_price: 0, invalid_index_price: 0, nonfinite_rate: 0 },
  },
  observations: [{
    contract_code: 'IM2601.CFX', underlying_index_code: '000852.SH', trade_date: '2026-01-02',
    delist_date: '2026-01-09', dte: 7, futures_price: 99, index_reference_price: 100,
    basis: -1, basis_rate: -.01, annualized_basis_rate: -.005,
  }, {
    contract_code: 'IM2602.CFX', underlying_index_code: '000852.SH', trade_date: '2026-01-02',
    delist_date: '2026-02-13', dte: 42, futures_price: 100, index_reference_price: 100,
    basis: 0, basis_rate: 0, annualized_basis_rate: 0,
  }],
  combinations: [{
    id: 'combination-1', name: '组合 1', start_date: null, end_date: null, min_dte: 4, max_dte: null,
    effective_window: { start_date: '2022-07-22', end_date: '2026-11-27' },
    sample_count: 2, original_sample_count: 2, status: 'ok', failure: null, kde_density: null,
    lower_excluded_count: 0, upper_excluded_count: 0, lower_excluded_pct: 0, upper_excluded_pct: 0,
    effective_rate_range: { min: -.005, max: 0 }, observed_dte_range: { min: 7, max: 42 },
    sample_references: [{ observation_index: 0, selection: 'retained', bin_index: 0 },
      { observation_index: 1, selection: 'retained', bin_index: 1 }],
    descriptive: { mean: 0, variance: .00000000123, standard_deviation: .000035,
      min: -.01, max: 0, p5: -.01, p10: -.01, p25: -.009, p50: -.005, p75: -.003, p90: -.001, p95: 0 },
    histogram: [{ count: 1, frequency: .5 }, { count: 1, frequency: .5 }],
  }],
}

describe('Annualized Basis Distribution', () => {
  it('submits explicitly, shows pending state, preserves parameters and changes visibility locally', async () => {
    const execute = vi.mocked(executeBasis)
    execute.mockReset()
    let complete!: (value: { result: BasisResult }) => void
    execute.mockImplementationOnce(() => new Promise(resolve => { complete = resolve }))

    render(<AnnualizedBasisPage />)
    const run = await screen.findByRole('button', { name: '执行研究' })
    expect((screen.getByLabelText('最小 DTE 1') as HTMLInputElement).value).toBe('4')
    expect((screen.getByLabelText('开始日期 1') as HTMLInputElement).value).toBe('2022-07-22')
    expect((screen.getByLabelText('结束日期 1') as HTMLInputElement).value).toBe('2026-11-27')
    expect(execute).not.toHaveBeenCalled()
    fireEvent.click(run)
    expect(execute).toHaveBeenCalledWith({
      product: 'IM', price_type: 'close', chart_mode: 'histogram', bin_width_pp: 1,
      lower_tail_exclusion_pct: 0, upper_tail_exclusion_pct: 0,
      combinations: [{ id: 'combination-1', name: '组合 1', start_date: null, end_date: null, min_dte: 4, max_dte: null }],
    }, expect.any(AbortSignal))
    expect(screen.getByText(/可能需要补齐交易日历/)).toBeTruthy()
    expect((run as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(run)
    fireEvent.change(screen.getByLabelText('组合名称 1'), { target: { value: 'Draft name' } })
    await act(async () => complete({ result }))

    expect(screen.getByText('参数已修改。下方结果属于上次成功提交。')).toBeTruthy()
    expect(screen.getByText('组合 1')).toBeTruthy()
    expect(screen.getByText('1.23000e-9')).toBeTruthy()
    expect(screen.getByTestId('chart').textContent).toBe('combination-1')
    fireEvent.click(screen.getByLabelText('显示组合 1'))
    expect(screen.queryByTestId('chart')).toBeNull()
    expect(screen.queryByText('1.23000e-9')).toBeNull()
    fireEvent.click(screen.getByLabelText('显示组合 1'))
    expect(screen.getByTestId('chart').textContent).toBe('combination-1')
    fireEvent.click(screen.getByTestId('chart'))
    expect(await screen.findByText('匹配 1 条样本')).toBeTruthy()
    expect(screen.getByText('IM2601.CFX')).toBeTruthy()
    expect(screen.queryByText('IM2602.CFX')).toBeNull()
    expect(execute).toHaveBeenCalledTimes(1)
    expect(getBasisMetadata).toHaveBeenCalledTimes(1)
  })

  it('keeps distinct IDs through duplicate names and deletion and retries the failed submission', async () => {
    const execute = vi.mocked(executeBasis)
    execute.mockReset()
    execute.mockResolvedValue({ error: { kind: 'execution_busy', detail: 'Busy', param: null, coverage: null, combination_id: null, stage: null } })
    render(<AnnualizedBasisPage />)
    const add = await screen.findByRole('button', { name: '添加组合' })
    fireEvent.click(add)
    fireEvent.click(add)
    fireEvent.click(screen.getByLabelText('删除组合 2'))
    fireEvent.change(screen.getByLabelText('组合名称 2'), { target: { value: '组合 1' } })
    fireEvent.click(screen.getByRole('button', { name: '执行研究' }))
    await screen.findByText('已有研究正在执行')
    const original = execute.mock.calls[0][0]
    expect(original.combinations.map(item => [item.id, item.name])).toEqual([
      ['combination-1', '组合 1'], ['combination-3', '组合 1'],
    ])
    fireEvent.change(screen.getByLabelText('分箱宽度（百分点）'), { target: { value: '2' } })
    fireEvent.click(within(screen.getByRole('alert')).getByRole('button', { name: '重试此请求' }))
    await waitFor(() => expect(execute).toHaveBeenCalledTimes(2))
    expect(execute.mock.calls[1][0]).toEqual(original)
    await screen.findByText('已有研究正在执行')
  })

  it('reports date, DTE and tail errors immediately and restores a cleared default', async () => {
    render(<AnnualizedBasisPage />)
    const run = await screen.findByRole('button', { name: '执行研究' }) as HTMLButtonElement
    const start = screen.getByLabelText('开始日期 1') as HTMLInputElement
    fireEvent.change(start, { target: { value: '2022-07-21' } })
    expect(screen.getByText('日期早于品种上市日 2022-07-22。')).toBeTruthy()
    expect(run.disabled).toBe(true)
    fireEvent.change(start, { target: { value: '' } })
    expect(start.value).toBe('2022-07-22')
    fireEvent.change(screen.getByLabelText('最大 DTE 1'), { target: { value: '3' } })
    expect(screen.getByText('最大 DTE 必须大于或等于最小 DTE。')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('最大 DTE 1'), { target: { value: '999' } })
    fireEvent.change(screen.getByLabelText('左尾排除（%）'), { target: { value: '50' } })
    fireEvent.change(screen.getByLabelText('右尾排除（%）'), { target: { value: '50' } })
    expect(run.disabled).toBe(true)
    fireEvent.change(screen.getByLabelText('右尾排除（%）'), { target: { value: '49.99999999999999' } })
    expect(run.disabled).toBe(false)
    expect(executeBasis).not.toHaveBeenCalled()
  })

  it('accepts an unavailable default preview and a user-provided end date', async () => {
    vi.mocked(getBasisMetadata).mockResolvedValue({
      ...metadata, previous_cffex_trading_day: null, calendar_status: 'coverage_insufficient',
    })
    render(<AnnualizedBasisPage />)
    expect(await screen.findByText('默认日历覆盖不足')).toBeTruthy()
    expect((screen.getByLabelText('结束日期 1') as HTMLInputElement).value).toBe('')
    expect((screen.getByRole('button', { name: '执行研究' }) as HTMLButtonElement).disabled).toBe(false)
  })

  it('refreshes default dates at Shanghai midnight and preserves manual dates', async () => {
    vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
    try {
      vi.setSystemTime(new Date('2024-06-14T15:59:59Z'))
      vi.mocked(getBasisMetadata)
        .mockResolvedValueOnce({ ...metadata, beijing_current_date: '2024-06-14', previous_cffex_trading_day: '2024-06-13' })
        .mockResolvedValueOnce({ ...metadata, beijing_current_date: '2024-06-15', previous_cffex_trading_day: '2024-06-14' })
      await act(async () => { render(<AnnualizedBasisPage />) })
      const start = screen.getByLabelText<HTMLInputElement>('开始日期 1')
      const end = screen.getByLabelText<HTMLInputElement>('结束日期 1')
      fireEvent.change(start, { target: { value: '2024-06-05' } })
      expect(end.value).toBe('2024-06-13')
      await act(async () => { await vi.advanceTimersByTimeAsync(1200) })
      expect(getBasisMetadata).toHaveBeenCalledTimes(2)
      expect(start.value).toBe('2024-06-05')
      expect(end.value).toBe('2024-06-14')
      expect(executeBasis).not.toHaveBeenCalled()
    } finally {
      vi.useRealTimers()
    }
  })

  it('uses numeric widths, stable bin identities and zero-first viewport ticks', () => {
    const first = result.combinations[0]
    const second = { ...first, id: 'combination-2' }
    const traces = distributionTraces(result, [first, second])
    expect(traces.map(trace => trace.name)).toEqual(['组合 1', '组合 1'])
    expect(traces[0]).toMatchObject({ type: 'bar', x: [-.005, .005], width: [.01, .01], y: [.5, .5],
      customdata: [['combination-1', 0, '[-1.0%, 0.0%)', 1], ['combination-1', 1, '[0.0%, 1.0%]', 1]] })
    expect(defaultRange([]).every(Number.isFinite)).toBe(true)
    const [low, high] = defaultRange([.004, .01])
    expect(low).toBeLessThan(0)
    expect(high).toBe(.01)
    expect(defaultRange([-.01, -.004])[1]).toBeGreaterThan(0)
    expect(majorTicks([-0.05, 0.05], 2000).ticktext).toHaveLength(11)
    expect(majorTicks([-.01, .04], 110).ticktext).toContain('0%')
    expect(majorTicks([-.0125, .0375], 2000).ticktext).toHaveLength(12)
    expect(majorTicks([.01, .04], 2000).ticktext).not.toContain('0%')
    expect(intervalLabels([-.00001, 0, .00001])).toEqual(['[-0.001%, 0.000%)', '[0.000%, 0.001%]'])
  })
})
