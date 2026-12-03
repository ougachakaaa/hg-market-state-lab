import { StrictMode } from 'react'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import DailyPage from './DailyPage'
import { DailyPresentation } from '../components/DailyPresentation'
import { validateResult } from '../api/validateResult'
import type { HistoryMetric, TimeRange } from '../model/history'
import { createRequestBoundary, installRequestBoundary } from '../../../shared/http/protectedRequest'
import fixture from '../testing/daily_spot.json'
import closed from '../testing/closed.json'
import empty from '../testing/empty.json'
import excluded from '../testing/excluded.json'
import { historyFixture } from '../testing/history'

vi.mock('../charts/HistoryChart', () => ({
  HistoryChart: ({ metric, range, onSelect, onRange }: {
    metric: HistoryMetric; range: TimeRange
    onSelect: (date: string, contract?: string) => void
    onRange: (range: TimeRange) => void
  }) => <div aria-label="图表">
    <output>{metric + ' ' + range.map(n => new Date(n).toISOString().slice(0, 10)).join(' ')}</output>
    <button onClick={() => onSelect('2024-10-18', 'IM2412.CFX')}>点当前日期</button>
    <button onClick={() => onSelect('2024-10-16')}>点其他日期</button>
    <button onClick={() => onSelect('2024-10-14')}>点更早日期</button>
    <button onClick={() => onRange([Date.parse('2024-10-11'), Date.parse('2024-10-16')])}>平移</button>
  </div>,
}))

let dispose: (() => void) | undefined
afterEach(() => { cleanup(); dispose?.(); vi.unstubAllGlobals() })
const base = '/api/data/futures-calendar-spread'
const historyUrl = (code: string) => base + '/history?product_code=' + code
const dailyUrl = (date: string) => base + '?product_code=IM&trade_date=' + date
const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
function start(unauthorized = vi.fn()) {
  dispose = installRequestBoundary(createRequestBoundary(unauthorized))
  return render(<StrictMode><DailyPage /></StrictMode>)
}
function product(code: string) {
  fireEvent.mouseDown(screen.getByRole('combobox', { name: '品种' }))
  fireEvent.click(screen.getByText(new RegExp('^' + code + ' ·'), { selector: '.ant-select-item-option-content' }))
}
function click(name: string) {
  fireEvent.click(screen.getByRole('button', { name }))
}

it('uses GET for history and the current date, keeps all daily rows, and scopes exports to the current response', async () => {
  const fetch = vi.fn((url: string) => Promise.resolve(url === historyUrl('IM')
    ? response(historyFixture()) : url === dailyUrl('2024-10-18') ? response(fixture)
      : response({ error: { kind: 'incomplete_inputs', reason_code: 'cache_incomplete', param: null, detail: 'safe' } }, 409)))
  vi.stubGlobal('fetch', fetch)
  const writeText = vi.fn().mockResolvedValue(undefined)
  vi.stubGlobal('navigator', { clipboard: { writeText } })
  start()
  expect(fetch).not.toHaveBeenCalled()
  product('IM')
  await screen.findByText('已查询数据')
  expect(screen.getByText('历史缓存部分覆盖')).toBeTruthy()
  expect(screen.getByText('annualized_spread_ratio 2023-10-18 2024-10-18')).toBeTruthy()
  expect(Array.from(document.querySelectorAll('.ant-table-tbody tr.ant-table-row')).map(row => row.querySelector('td')?.textContent)).toEqual(['M0/M1','M0/Q1','M0/Q2','M1/Q1','M1/Q2','Q1/Q2','M0/现货','M1/现货','Q1/现货','Q2/现货'])
  const notes = screen.getByText('关于本数据')
  const copy = screen.getByRole('button', { name: '复制原始 JSON' })
  expect(notes.compareDocumentPosition(copy) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  click('复制原始 JSON')
  await screen.findByText('复制成功')
  expect(JSON.parse(writeText.mock.calls[0][0])).toEqual(fixture)
  click('点当前日期')
  expect(screen.getByText('选中合约 IM2412.CFX')).toBeTruthy()
  click('平移')
  fireEvent.click(screen.getByText('绝对基差（点）'))
  expect(screen.getByText('signed_spread 2024-10-11 2024-10-16')).toBeTruthy()
  expect(screen.getByText('选中合约 IM2412.CFX')).toBeTruthy()
  expect(fetch).toHaveBeenCalledTimes(2)
  click('点其他日期')
  expect(screen.queryByRole('button', { name: '导出 CSV' })).toBeNull()
  await screen.findByText('单日数据暂不可用')
  expect(screen.getByLabelText('图表')).toBeTruthy()
  expect(screen.getByText('选中合约 IM2412.CFX')).toBeTruthy()
  click('点其他日期')
  expect(fetch).toHaveBeenCalledTimes(3)
  click('重试单日读取')
  await screen.findByText('单日数据暂不可用')
  expect(fetch.mock.calls.map(([url]) => url)).toEqual([historyUrl('IM'), dailyUrl('2024-10-18'), dailyUrl('2024-10-16'), dailyUrl('2024-10-16')])
  for (const [, init] of vi.mocked(fetch).mock.calls as unknown as [string, RequestInit][]) expect(init).toMatchObject({ method: 'GET' })
})

it('isolates replaced dates and products, caches verified empty results, and aborts pending work on unmount', async () => {
  const pending = new Map<string, ((res: Response) => void)[]>()
  const fetch = vi.fn((url: string, _init: RequestInit) => new Promise<Response>(resolve => {
    const requests = pending.get(url) ?? []
    requests.push(resolve)
    pending.set(url, requests)
  }))
  const finish = async (url: string, result: Response) => { await act(async () => pending.get(url)!.shift()!(result)) }
  vi.stubGlobal('fetch', fetch)
  const { unmount } = start()
  product('IM')
  product('IF')
  expect(fetch.mock.calls[0][1].signal?.aborted).toBe(true)
  const emptyHistory = { ...historyFixture('IF'), series: [], selectable_trade_dates: [] }
  await finish(historyUrl('IF'), response(emptyHistory))
  await finish(historyUrl('IM'), response(historyFixture()))
  expect(screen.getByText('没有可选的历史交易日')).toBeTruthy()
  expect(fetch).toHaveBeenCalledTimes(2)
  product('IM')
  await finish(historyUrl('IM'), response(historyFixture()))
  click('点其他日期')
  click('点更早日期')
  expect(fetch.mock.calls[3][1].signal?.aborted).toBe(true)
  expect(fetch.mock.calls[4][1].signal?.aborted).toBe(true)
  await finish(dailyUrl('2024-10-14'), response({}))
  await screen.findByText('单日数据暂不可用')
  await finish(dailyUrl('2024-10-18'), response(fixture))
  expect(screen.queryByText('已查询数据')).toBeNull()
  product('IF')
  expect(screen.getByText('没有可选的历史交易日')).toBeTruthy()
  product('IM')
  expect(fetch.mock.calls.map(([url]) => url)).toEqual([
    historyUrl('IM'), historyUrl('IF'), historyUrl('IM'), dailyUrl('2024-10-18'),
    dailyUrl('2024-10-16'), dailyUrl('2024-10-14'), dailyUrl('2024-10-18'),
  ])
  unmount()
  expect(fetch.mock.calls.at(-1)![1].signal?.aborted).toBe(true)
})

it('retries history only on demand and a new authenticated workspace fetches history again', async () => {
  const unauthorized = vi.fn()
  const fetch = vi.fn().mockRejectedValueOnce(new TypeError('offline'))
    .mockResolvedValueOnce(response(historyFixture())).mockResolvedValueOnce(response({}, 401))
    .mockResolvedValueOnce(response(historyFixture())).mockResolvedValueOnce(response(fixture))
  vi.stubGlobal('fetch', fetch)
  const workspace = start(unauthorized)
  product('IM')
  await screen.findByText('历史基差读取失败')
  expect(fetch).toHaveBeenCalledOnce()
  click('重试历史读取')
  await screen.findByLabelText('图表')
  expect(unauthorized).toHaveBeenCalledOnce()
  workspace.unmount()
  start()
  product('IM')
  await screen.findByText('已查询数据')
  expect(fetch.mock.calls.map(([url]) => url)).toEqual([
    historyUrl('IM'), historyUrl('IM'), dailyUrl('2024-10-18'), historyUrl('IM'), dailyUrl('2024-10-18'),
  ])
})

it.each([[closed, '休市日'], [empty, '部分比较指标不适用或不可用'], [excluded, '部分比较指标不适用或不可用']] as const)('presents unavailable outcomes independently', (r, label) => {
  render(<DailyPresentation result={validateResult(r)} />)
  expect(screen.getByText(new RegExp(label))).toBeTruthy()
})
