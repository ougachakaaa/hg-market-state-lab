import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { chartViewToPlotly } from '../../../shared/visualization/figure'
import { executeBasis, type BasisResult } from '../api/annualizedBasis'
import AnnualizedBasisPage from './AnnualizedBasisPage'
import { histogramView, intervalLabels } from './histogram'

vi.mock('../api/annualizedBasis', () => ({ executeBasis: vi.fn() }))
vi.mock('../../../shared/visualization', () => ({
  ChartView: ({ view }: { view: { layers: { id: string }[] } }) => <div data-testid="chart">{view.layers.map(layer => layer.id).join(',')}</div>,
}))

afterEach(cleanup)

const result: BasisResult = {
  product: 'IM', price_type: 'close', bin_width_pp: 1, bin_width_ratio: .01,
  annualization_days: 365, rate_unit: 'decimal_ratio', variance_unit: 'decimal_ratio_squared',
  histogram_edges: [-.01, 0, .01],
  coverage: {
    futures: [], index: [], observation_window: null,
    exclusions: { outside_lifecycle: 0, nonpositive_dte: 0, invalid_futures_price: 0, invalid_index_price: 0, nonfinite_rate: 0 },
  },
  combinations: [{
    id: 'combination-1', name: '组合 1', start_date: null, end_date: null, min_dte: 4, max_dte: null,
    effective_window: null, sample_count: 2, status: 'ok', failure: null,
    descriptive: { mean: 0, variance: .00000000123, standard_deviation: .000035,
      min: -.01, max: 0, p5: -.01, p10: -.01, p25: -.009, p50: -.005, p75: -.003, p90: -.001, p95: 0 },
    histogram: [{ count: 2, frequency: 1 }, { count: 0, frequency: 0 }],
  }],
}

describe('Annualized Basis Distribution', () => {
  it('submits explicitly, shows pending state, preserves parameters and changes visibility locally', async () => {
    const execute = vi.mocked(executeBasis)
    execute.mockReset()
    let complete!: (value: { result: BasisResult }) => void
    execute.mockImplementationOnce(() => new Promise(resolve => { complete = resolve }))

    render(<AnnualizedBasisPage />)
    const run = screen.getByRole('button', { name: '执行研究' })
    expect((screen.getByLabelText('最小 DTE 1') as HTMLInputElement).value).toBe('4')
    expect((screen.getByLabelText('开始日期 1') as HTMLInputElement).value).toBe('')
    expect(execute).not.toHaveBeenCalled()
    fireEvent.click(run)
    expect(execute).toHaveBeenCalledWith({
      product: 'IM', price_type: 'close', bin_width_pp: 1,
      combinations: [{ id: 'combination-1', name: '组合 1', start_date: null, end_date: null, min_dte: 4, max_dte: null }],
    }, expect.any(AbortSignal))
    expect(screen.getByText(/首次查询可能需要补齐/)).toBeTruthy()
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
    expect(execute).toHaveBeenCalledTimes(1)
  })

  it('keeps distinct IDs through duplicate names and deletion and retries the failed submission', async () => {
    const execute = vi.mocked(executeBasis)
    execute.mockReset()
    execute.mockResolvedValue({ error: { kind: 'execution_busy', detail: 'Busy', param: null, coverage: null } })
    render(<AnnualizedBasisPage />)
    const add = screen.getByRole('button', { name: '添加组合' })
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

  it('keeps zero bins and shared category identity while applying display options', () => {
    const first = result.combinations[0]
    const second = { ...first, id: 'combination-2' }
    const two = { ...result, combinations: [first, second] }
    const { view, options } = histogramView(two, two.combinations)
    const overlay = chartViewToPlotly(view, options)
    const remaining = histogramView(two, [second])
    const filtered = chartViewToPlotly(remaining.view, remaining.options)
    expect(overlay.data.map(trace => trace.name)).toEqual(['组合 1', '组合 1'])
    expect(overlay.data.map(trace => trace.type)).toEqual(['bar', 'bar'])
    expect(overlay.data[0]).toMatchObject({ x: ['bin-0', 'bin-1'], y: [1, 0], opacity: .57 })
    expect(overlay.layout).toMatchObject({ barmode: 'overlay', xaxis: { categoryarray: ['bin-0', 'bin-1'], title: { text: '年化基差率' } } })
    expect(filtered.layout.xaxis?.categoryarray).toEqual(overlay.layout.xaxis?.categoryarray)
    expect(two.combinations[0].histogram?.[1]).toEqual({ count: 0, frequency: 0 })
    expect(intervalLabels([-.00001, 0, .00001])).toEqual(['[-0.001%, 0.000%)', '[0.000%, 0.001%]'])
  })
})
