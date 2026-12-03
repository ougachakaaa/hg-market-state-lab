import { StrictMode } from 'react'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import DailyPage from './DailyPage'
import { DailyPresentation } from '../components/DailyPresentation'
import { validateResult } from '../api/validateResult'
import type { HistoryMetric, TimeRange } from '../model/history'
import { createRequestBoundary, installRequestBoundary } from '../../../shared/http/protectedRequest'
import { priceDaily } from '../testing/priceDaily'
import closed from '../testing/closed.json'
import empty from '../testing/empty.json'
import excluded from '../testing/excluded.json'
import { historyFixture } from '../testing/history'

vi.mock('../charts/HistoryChart', () => ({
  HistoryChart: ({ metric, range, highlight, onSelect, onRange }: {
    metric: HistoryMetric; range: TimeRange; highlight: boolean
    onSelect: (date: string, contract?: string) => void
    onRange: (range: TimeRange) => void
  }) => <div aria-label="图表">
    <output>{metric + ' ' + range.map(n => new Date(n).toISOString().slice(0, 10)).join(' ')}</output>
    <button onClick={() => onSelect('2024-10-18', highlight ? 'IM2412.CFX' : undefined)}>点当前日期</button>
    <button onClick={() => onSelect('2024-10-16')}>点其他日期</button>
    <button onClick={() => onSelect('2024-10-14')}>点更早日期</button>
    <button onClick={() => onRange([Date.parse('2024-10-11'), Date.parse('2024-10-16')])}>平移</button>
  </div>,
}))

let dispose: (() => void) | undefined
afterEach(() => { cleanup(); dispose?.(); vi.unstubAllGlobals() })
const base = '/api/data/futures-calendar-spread'
const historyUrl = base + '/history/query'
const metadataUrl = base + '/history/metadata'
const dailyUrl = (date: string, basis = 'settle') => base + '/daily?product_code=IM&price_basis=' + basis + '&trade_date=' + date
const fixture = priceDaily()
const metadata = { today: '2024-10-20', listing_dates: {
  IM: '2022-07-22', IC: '2015-04-16', IH: '2015-04-16', IF: '2010-04-16',
} }
const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
type Submitted = import('../api/validateHistory').HistoryRequest
function payload(request: Submitted) {
  return request.product_code === 'IM' ? { ...historyFixture('IM', request.price_basis), read_window: {
    start_date: request.start_date, end_date: request.end_date,
  } } : {
    ...historyFixture(request.product_code, request.price_basis), read_window: {
      start_date: request.start_date, end_date: request.end_date,
    }, calendar_covered_ranges: [], cffex_open_dates: [], series: [], selectable_trade_dates: [],
  }
}
function start(unauthorized = vi.fn()) {
  dispose = installRequestBoundary(createRequestBoundary(unauthorized))
  return render(<StrictMode><DailyPage /></StrictMode>)
}
async function product(code: string) {
  const select = await screen.findByRole('combobox', { name: '品种', expanded: false })
  await waitFor(() => expect(select.closest('.ant-select-disabled')).toBeNull())
  fireEvent.mouseDown(select)
  fireEvent.click(await screen.findByText(new RegExp('^' + code + ' ·'), { selector: '.ant-select-item-option-content' }))
}
function click(name: string) {
  fireEvent.click(screen.getByRole('button', { name }))
}
function setDates(start = '2023-10-18', end = '2024-10-20') {
  fireEvent.change(screen.getByLabelText('历史开始日期'), { target: { value: start } })
  fireEvent.change(screen.getByLabelText('历史结束日期'), { target: { value: end } })
}
const readRequest = (init: RequestInit) => JSON.parse(String(init.body)) as Submitted

it('edits legal pre-cache dates and presets without submitting, then uses the exact POST window and supports refresh', async () => {
  const fetch = vi.fn(async (url: string, init: RequestInit) => url === metadataUrl
    ? response(metadata) : response(payload(readRequest(init))))
  vi.stubGlobal('fetch', fetch)
  start()
  await product('IC')
  expect(screen.getByLabelText('历史开始日期')).toHaveProperty('value', '2023-10-20')
  expect(screen.getByLabelText('历史开始日期').getAttribute('min')).toBe('2015-04-16')
  click('最近三年')
  expect(screen.getByLabelText('历史开始日期')).toHaveProperty('value', '2021-10-20')
  click('最近五年')
  expect(screen.getByLabelText('历史开始日期')).toHaveProperty('value', '2019-10-20')
  click('全部历史')
  expect(screen.getByLabelText('历史开始日期')).toHaveProperty('value', '2015-04-16')
  setDates('2018-01-01', '2020-12-31')
  expect(fetch.mock.calls.filter(([url]) => url === historyUrl)).toHaveLength(0)
  click('获取历史数据')
  await screen.findByText('已请求 2018-01-01 至 2020-12-31')
  expect(screen.getByText('历史数据部分覆盖')).toBeTruthy()
  expect(screen.getByText('没有可选的历史交易日')).toBeTruthy()
  click('获取历史数据')
  const posts = fetch.mock.calls.filter(([url]) => url === historyUrl)
  expect(posts).toHaveLength(2)
  expect(posts.map(([, init]) => readRequest(init))).toEqual(Array(2).fill({
    product_code: 'IC', price_basis: 'settle', start_date: '2018-01-01', end_date: '2020-12-31',
  }))
  expect(posts.every(([, init]) => init.method === 'POST')).toBe(true)
})

it('keeps accepted history and exports during draft edits, toggles highlighting, and links only changed dates', async () => {
  const fetch = vi.fn(async (url: string, init: RequestInit) => {
    if (url === metadataUrl) return response(metadata)
    if (url === historyUrl) return response(payload(readRequest(init)))
    if (url === dailyUrl('2024-10-18')) return response(fixture)
    return response({ error: { kind: 'incomplete_inputs', reason_code: 'cache_incomplete', param: null, detail: 'safe' } }, 409)
  })
  vi.stubGlobal('fetch', fetch)
  const writeText = vi.fn().mockResolvedValue(undefined)
  vi.stubGlobal('navigator', { clipboard: { writeText } })
  start()
  await product('IM')
  setDates()
  click('获取历史数据')
  await screen.findByText('已查询数据')
  expect(document.querySelectorAll('.ant-table-tbody tr.ant-table-row')).toHaveLength(10)
  click('复制原始 JSON')
  await screen.findByText('复制成功')
  expect(JSON.parse(writeText.mock.calls[0][0])).toEqual(fixture)
  click('点当前日期')
  expect(screen.queryByText('选中合约 IM2412.CFX')).toBeNull()
  const toggle = screen.getByRole('switch', { name: '合约高亮' })
  fireEvent.click(toggle)
  click('点当前日期')
  expect(screen.getByText('选中合约 IM2412.CFX')).toBeTruthy()
  click('点当前日期')
  expect(screen.queryByText('选中合约 IM2412.CFX')).toBeNull()
  click('点当前日期')
  click('取消选中')
  expect(screen.queryByText('选中合约 IM2412.CFX')).toBeNull()
  click('点当前日期')
  fireEvent.click(toggle)
  expect(screen.queryByText('选中合约 IM2412.CFX')).toBeNull()
  setDates('2024-01-01', '2024-09-01')
  expect(screen.getByText('已请求 2023-10-18 至 2024-10-20')).toBeTruthy()
  expect(screen.getByRole('button', { name: '导出 CSV' })).toBeTruthy()
  click('平移')
  fireEvent.click(screen.getByText('绝对基差（点）'))
  expect(screen.getByText('signed_spread 2024-10-11 2024-10-16')).toBeTruthy()
  expect(fetch.mock.calls.filter(([url]) => url !== metadataUrl).map(([url]) => url))
    .toEqual([historyUrl, dailyUrl('2024-10-18')])
  click('点其他日期')
  await screen.findByText('单日数据暂不可用')
  expect(screen.queryByRole('button', { name: '导出 CSV' })).toBeNull()
  expect(screen.getByLabelText('图表')).toBeTruthy()
  click('点其他日期')
  click('重试单日读取')
  await screen.findByText('单日数据暂不可用')
  expect(fetch.mock.calls.filter(([url]) => url === dailyUrl('2024-10-16'))).toHaveLength(2)
}, 15000)

it.each([[closed, '休市日'], [empty, '部分比较指标不适用或不可用'], [excluded, '部分比较指标不适用或不可用']] as const)('presents unavailable outcomes independently', (r, label) => {
  render(<DailyPresentation result={validateResult(r)} />)
  expect(screen.getByText(new RegExp(label))).toBeTruthy()
})

it('keeps the committed dates and daily data until the accepted price changes, and rejects a late response', async () => {
  let finish!: (res: Response) => void
  const fetch = vi.fn(async (url: string, init: RequestInit) => {
    if (url === metadataUrl) return response(metadata)
    if (url === historyUrl) {
      const request = readRequest(init)
      if (request.price_basis === 'open') return new Promise<Response>(resolve => { finish = resolve })
      if (request.price_basis === 'low') return response({
        ...payload(request), read_window: { start_date: request.start_date, end_date: '2024-10-19' },
      })
      return response(payload(request))
    }
    return response(priceDaily(url === dailyUrl('2024-10-18', 'high') ? 'high' : 'settle'))
  })
  vi.stubGlobal('fetch', fetch)
  const { unmount } = start()
  await product('IM')
  setDates()
  click('获取历史数据')
  await screen.findByRole('columnheader', { name: '近端结算价' })
  click('平移')
  fireEvent.click(screen.getByText('O', { exact: true }))
  expect(fetch.mock.calls.filter(([url]) => url === historyUrl)).toHaveLength(1)
  click('获取历史数据')
  expect(screen.getByRole('columnheader', { name: '近端结算价' })).toBeTruthy()
  fireEvent.click(screen.getByText('H', { exact: true }))
  click('获取历史数据')
  await screen.findByRole('columnheader', { name: '近端最高价' })
  await act(async () => finish(response(historyFixture('IM', 'open'))))
  expect(screen.queryByRole('columnheader', { name: '近端开盘价' })).toBeNull()
  expect(screen.getByText('annualized_spread_ratio 2024-10-11 2024-10-16')).toBeTruthy()
  const requests = fetch.mock.calls.filter(([url]) => url === historyUrl)
  expect(requests[1][1].signal?.aborted).toBe(true)
  expect(requests.map(([, init]) => readRequest(init))).toEqual(['settle', 'open', 'high'].map(price_basis => ({
    product_code: 'IM', price_basis, start_date: '2023-10-18', end_date: '2024-10-20',
  })))
  fireEvent.click(screen.getByText('L', { exact: true }))
  click('获取历史数据')
  await screen.findByText('历史数据准备失败')
  expect(screen.getByRole('columnheader', { name: '近端最高价' })).toBeTruthy()
  fireEvent.click(screen.getByText('O', { exact: true }))
  click('获取历史数据')
  unmount()
  expect(fetch.mock.calls.at(-1)![1].signal?.aborted).toBe(true)
})
