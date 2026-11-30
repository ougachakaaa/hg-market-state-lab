import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import BacktestingPage from './BacktestingPage'
import { useBacktesting } from '../hooks/useBacktesting'
import { usePreflight } from '../hooks/usePreflight'
import { BacktestingError, type BacktestResult } from '../api/backtesting'
import { Result } from '../components/Result'
import fixture from '../api/result.fixture.json'
vi.mock('../hooks/useBacktesting', () => ({ useBacktesting: vi.fn() }))
vi.mock('../hooks/usePreflight', () => ({ usePreflight: vi.fn() }))
// Mount actual shared ChartView; replace only the Plotly DOM engine in jsdom.
vi.mock('react-plotly.js', () => ({ default: () => <div data-testid="plotly" /> }))
afterEach(cleanup)
function state(overrides: Record<string, unknown> = {}) {
  vi.mocked(usePreflight).mockReturnValue({ checking: false, result: undefined, error: undefined, refresh: vi.fn() })
  const value = { phase: 'IDLE', id: '', submitting: false, submit: vi.fn(), retry: vi.fn(), ...overrides }
  vi.mocked(useBacktesting).mockReturnValue(value as unknown as ReturnType<typeof useBacktesting>)
  return value
}
it('renders four empty controls without defaults or implicit submit', () => {
  const s = state(); render(<BacktestingPage />)
  expect(screen.getAllByRole('combobox')).toHaveLength(2)
  expect(screen.getByLabelText('开始日期')).toHaveProperty('value', '')
  expect(screen.getByLabelText('结束日期')).toHaveProperty('value', '')
  expect(screen.getByRole('button', { name: '开始回测' }).hasAttribute('disabled')).toBe(true)
  fireEvent.submit(screen.getByLabelText('开始日期').closest('form')!)
  fireEvent.keyDown(screen.getByLabelText('结束日期'), { key: 'Enter' })
  expect(s.submit).not.toHaveBeenCalled()
})
it.each(['FAILED', 'INTERRUPTED'])('shows real %s failure without a result', phase => {
  state({ phase, run: { run_id: 'a'.repeat(32), request: fixture.request, created_at: '2026-11-12T00:00:00Z', failure: { stage: 'execution', category: 'internal_failure', dependency: null, reason: 'internal_failure' } } })
  render(<BacktestingPage />)
  expect(screen.getByText(phase === 'INTERRUPTED' ? '回测执行已中断' : '回测执行失败')).toBeTruthy()
  expect(screen.queryByTestId('backtest-result')).toBeNull()
})
it.each([['STATUS_ERROR', 'status', false], ['RESULT_ERROR', 'result', true]])('retries %s only as GET', (phase, errorRead, result) => {
  const s = state({ phase, errorRead, error: new BacktestingError('read_busy') })
  render(<BacktestingPage />)
  fireEvent.click(screen.getByRole('button', { name: result ? '重新读取结果' : '重新读取状态' }))
  expect(s.retry).toHaveBeenCalledWith(result); expect(s.submit).not.toHaveBeenCalled()
})
it('formats producer summary and mounts the compact report with both existing V2 charts', () => {
  render(<Result data={fixture as BacktestResult} />)
  expect(screen.getAllByTestId('plotly')).toHaveLength(2)
  expect(screen.getByText('¥22,000.00')).toBeTruthy()
  expect(screen.getByText('1.8%')).toBeTruthy()
  expect(screen.queryByRole('table')).toBeNull()
  fireEvent.click(screen.getByText('策略规则与收益口径'))
  expect(screen.getByText(/^使用固定初始指数等效名义本金，理想收盘价成交，未考虑手续费、滑点、保证金与融资成本。/)).toBeTruthy()
})

it('shows Run timestamps in Beijing time', () => {
  state({ phase: 'COMPLETED', run: {
    run_id: 'a'.repeat(32), request: fixture.request,
    created_at: '2026-11-09T00:00:00Z', started_at: '2026-11-09T01:00:00Z', finished_at: '2026-11-09T02:00:00Z',
  } })
  render(<BacktestingPage />)
  expect(screen.queryByText('2026-11-09 08:00:00（北京时间）')).toBeNull()
  fireEvent.click(screen.getByText('运行详情'))
  expect(screen.getByText('2026-11-09 08:00:00（北京时间）')).toBeTruthy()
  expect(screen.getByText(/Started: 2026-11-09 09:00:00/)).toBeTruthy()
  expect(screen.getByText(/Finished: 2026-11-09 10:00:00/)).toBeTruthy()
})

it('switches the Result date axis without submitting, reading or resetting the wrong Run', () => {
  const fetch = vi.fn(); vi.stubGlobal('fetch', fetch)
  const first = { run_id: 'a'.repeat(32), request: fixture.request, data: fixture as BacktestResult }
  const s = state({ phase: 'RESULT_READY', id: first.run_id, result: first })
  const selected = (label: string) => screen.getByText(label).closest('.ant-segmented-item')?.className ?? ''
  const { rerender } = render(<BacktestingPage />)
  const preflightRefresh = vi.mocked(usePreflight).mock.results.at(-1)?.value.refresh
  expect(preflightRefresh).toBeTruthy()
  expect(selected('Trading Days')).toContain('ant-segmented-item-selected')
  fireEvent.click(screen.getByText('Calendar Days'))
  expect(selected('Calendar Days')).toContain('ant-segmented-item-selected')
  expect(s.submit).not.toHaveBeenCalled()
  expect(s.retry).not.toHaveBeenCalled()
  expect(preflightRefresh).not.toHaveBeenCalled()
  expect(fetch).not.toHaveBeenCalled()
  // A different Run identity is a new Result lifecycle: the date axis returns to default.
  state({ phase: 'RESULT_READY', id: 'b'.repeat(32), result: { ...first, run_id: 'b'.repeat(32), data: structuredClone(fixture) as BacktestResult } })
  rerender(<BacktestingPage />)
  expect(selected('Trading Days')).toContain('ant-segmented-item-selected')
  vi.unstubAllGlobals()
})

it('shows exact credential guidance with collapsed diagnostics and no implicit submit', () => {
 const s = state({ phase: 'FAILED', id: 'a'.repeat(32), run: { request: fixture.request, created_at: '2026-11-12T00:00:00Z', status: 'FAILED', failure: { stage: 'ensure', category: 'upstream_operation', dependency: 'calendar_cffex', reason: 'credential_missing' } } })
 render(<BacktestingPage />)
 expect(screen.getByText('无法获取 CFFEX 交易日历，因为后端未配置 Tushare Token。')).toBeTruthy()
 expect(screen.getByText(/如果进程环境变量中存在同名空值/)).toBeTruthy()
 expect(screen.queryByText('credential_missing')).toBeNull()
 fireEvent.click(screen.getByText('技术详情'))
 expect(screen.getByText('credential_missing')).toBeTruthy()
 expect(s.submit).not.toHaveBeenCalled(); expect(s.retry).not.toHaveBeenCalled()
 expect(screen.queryByTestId('backtest-result')).toBeNull()
})

it('keeps confirmed completed status on result read failure and hides diagnostics', () => {
 state({ phase: 'RESULT_ERROR', id: 'a'.repeat(100), run: { status: 'COMPLETED', request: fixture.request, created_at: '2026-11-09T00:00:00Z' }, errorRead: 'result', error: new BacktestingError('read_busy') })
 render(<BacktestingPage />)
 expect(screen.getByText('已完成')).toBeTruthy()
 expect(screen.getByText('结果读取失败')).toBeTruthy()
 expect(screen.getByText('Started: —')).toBeTruthy()
 expect(screen.getByText('Finished: —')).toBeTruthy()
 expect(screen.queryByText('COMPLETED')).toBeNull()
 expect(screen.queryByText('Created')).toBeNull()
 expect(screen.getByRole('button', { name: '重新读取结果' })).toBeTruthy()
})
