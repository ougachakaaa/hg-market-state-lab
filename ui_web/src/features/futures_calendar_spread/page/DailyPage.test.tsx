import { StrictMode } from 'react'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import DailyPage from './DailyPage'
import { DailyPresentation } from '../components/DailyPresentation'
import { validateResult } from '../api/validateResult'
import type { HistoryMetric, TimeRange } from '../model/history'
import { createRequestBoundary, installRequestBoundary } from '../../../shared/http/protectedRequest'
import { priceDaily } from '../testing/priceDaily'
import type { PriceBasis } from '../model/prices'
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
const historyUrl = (code: string, basis = 'settle') => base + '/history?product_code=' + code + '&price_basis=' + basis
const dailyUrl = (date: string, basis = 'settle') => base + '/daily?product_code=IM&price_basis=' + basis + '&trade_date=' + date
const fixture = priceDaily()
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
    ? response(historyFixture('IM', 'settle')) : url === dailyUrl('2024-10-18') ? response(fixture)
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
  const emptyHistory = { ...historyFixture('IF', 'settle'), series: [], selectable_trade_dates: [] }
  await finish(historyUrl('IF'), response(emptyHistory))
  await finish(historyUrl('IM'), response(historyFixture('IM', 'settle')))
  expect(screen.getByText('没有可选的历史交易日')).toBeTruthy()
  expect(fetch).toHaveBeenCalledTimes(2)
  product('IM')
  await finish(historyUrl('IM'), response(historyFixture('IM', 'settle')))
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
    .mockResolvedValueOnce(response(historyFixture('IM', 'settle'))).mockResolvedValueOnce(response({}, 401))
    .mockResolvedValueOnce(response(historyFixture('IM', 'settle'))).mockResolvedValueOnce(response(fixture))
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

it('loads each basis on demand, keeps the viewport, and clears the export on a missing-date switch', async () => {
  const fetch = vi.fn(async (url: string) => {
    const target = new URL(url, 'http://test')
    const basis = target.searchParams.get('price_basis') as PriceBasis
    if (target.pathname.endsWith('/history')) {
      const history = historyFixture('IM', basis)
      if (basis === 'low') {
        history.selectable_trade_dates.pop()
        history.series[1].observations.pop()
      }
      return response(history)
    }
    return response(priceDaily(basis))
  })
  vi.stubGlobal('fetch', fetch)
  start()
  product('IM')
  await screen.findByText('已查询数据')
  expect(fetch.mock.calls.map(([url]) => url)).toEqual([historyUrl('IM'), dailyUrl('2024-10-18')])
  click('点当前日期')
  click('平移')
  click('最小 DTE 14 天')
  fireEvent.click(screen.getByText('按 Slot'))
  fireEvent.click(screen.getByText('手动'))
  fireEvent.change(screen.getByLabelText('纵轴最小值'), { target: { value: '-25' } })
  fireEvent.change(screen.getByLabelText('纵轴最大值'), { target: { value: '5' } })
  click('应用纵轴')
  expect(fetch).toHaveBeenCalledTimes(2)
  for (const [short, basis, label] of [
    ['C', 'close', '近端收盘价'], ['O', 'open', '近端开盘价'], ['H', 'high', '近端最高价'], ['S', 'settle', '近端结算价'],
  ]) {
    fireEvent.click(screen.getByText(short, { exact: true }))
    expect(screen.queryByRole('button', { name: '导出 CSV' })).toBeNull()
    await screen.findByRole('columnheader', { name: label })
    expect(fetch.mock.calls.at(-1)?.[0]).toBe(dailyUrl('2024-10-18', basis))
    expect(screen.getByText('annualized_spread_ratio 2024-10-11 2024-10-16')).toBeTruthy()
    expect(screen.getByText('选中合约 IM2412.CFX')).toBeTruthy()
  }
  fireEvent.click(screen.getByText('L', { exact: true }))
  await screen.findByText(/请从图表重新选择交易日/)
  expect(screen.queryByRole('button', { name: '复制原始 JSON' })).toBeNull()
  expect(screen.getByLabelText('图表')).toBeTruthy()
  const calls = fetch.mock.calls.map(([url]) => url)
  expect(calls.at(-1)).toBe(historyUrl('IM', 'low'))
  expect(calls.filter(url => url.startsWith(base + '/history'))).toEqual([
    historyUrl('IM'), historyUrl('IM', 'close'), historyUrl('IM', 'open'), historyUrl('IM', 'high'), historyUrl('IM', 'low'),
  ])
})

it('discards a late price response and only activates the newest history and daily identity', async () => {
  let finish!: (res: Response) => void
  const fetch = vi.fn((url: string, _init: RequestInit) => {
    if (url === historyUrl('IM', 'open')) return new Promise<Response>(resolve => { finish = resolve })
    if (url === historyUrl('IM')) return Promise.resolve(response(historyFixture('IM', 'settle')))
    if (url === historyUrl('IM', 'high')) return Promise.resolve(response(historyFixture('IM', 'high')))
    return Promise.resolve(response(priceDaily(url === dailyUrl('2024-10-18', 'high') ? 'high' : 'settle')))
  })
  vi.stubGlobal('fetch', fetch)
  start()
  product('IM')
  await screen.findByRole('columnheader', { name: '近端结算价' })
  fireEvent.click(screen.getByText('O', { exact: true }))
  fireEvent.click(screen.getByText('H', { exact: true }))
  await screen.findByRole('columnheader', { name: '近端最高价' })
  await act(async () => finish(response(historyFixture('IM', 'open'))))
  expect(fetch.mock.calls[2][1].signal?.aborted).toBe(true)
  expect(screen.queryByRole('columnheader', { name: '近端开盘价' })).toBeNull()
  expect(fetch.mock.calls.map(([url]) => url)).toEqual([
    historyUrl('IM'), dailyUrl('2024-10-18'), historyUrl('IM', 'open'),
    historyUrl('IM', 'high'), dailyUrl('2024-10-18', 'high'),
  ])
})
