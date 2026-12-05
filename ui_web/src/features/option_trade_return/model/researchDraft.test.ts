import { act, cleanup, fireEvent, render, renderHook, screen, waitFor, within } from '@testing-library/react'
import { createElement } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createRequestBoundary, installRequestBoundary } from '../../../shared/http/protectedRequest'
import type { OptionSchema, ResearchMetadata, ResearchRequest, ResearchResult } from '../api/optionTradeReturn'
import contract from '../api/optionTradeReturn.openapi.json'
import OptionTradeReturnPage from '../page/OptionTradeReturnPage'
import { ResearchResults } from '../page/ResearchResults'
import { useOptionTradeResearch } from '../page/useOptionTradeResearch'
import {
  addGroup, changeDirection, changeTarget, fullHistory, initialDraft, newCondition, newGroup,
  quickConfiguration, removeGroup, researchRequest, shanghaiDate,
} from './researchDraft'

const chart = vi.hoisted(() => ({ render: vi.fn() }))
vi.mock('react-plotly.js', () => ({ default: (props: unknown) => {
  chart.render(props)
  return 'Fixture chart'
} }))
const metadata: ResearchMetadata = {
  assumptions: [], case_id: 'equity_index_options.trade_return',
  products: [{ product_code: 'MO', underlying_index_code: '000852.SH', listing_date: '2022-07-22', settlement_readiness: 'verified' }],
  position: 'long', weight: 'per_completed_trade', frequency: 'daily', window_rule: '',
  call_put: ['CALL', 'PUT'], default_entry_price: 'CLOSE', default_active_exit_price: 'CLOSE', default_exit_condition: 'AT_EXPIRY',
  price_functions: [{
    id: 'CLOSE', name: 'Fixture close', description: 'close price', fact_field: 'close',
    known_at: 'market_close', parameters: [], positions: ['entry', 'active_exit'],
  }, {
    id: 'OPEN', name: 'Fixture entry open', description: 'open price', fact_field: 'open',
    known_at: 'market_open', parameters: [], positions: ['entry'],
  }],
  conditions: [{
    id: 'UNDERLYING_RETURN_RANGE', position: 'entry', name: 'Fixture entry signal', description: 'Fixture signal description',
    dependencies: [], parameters: [
      { name: 'lookback_trading_days', kind: 'integer', unit: 'trading_days', required: true, minimum: 1, inclusive_ordered_bounds: false },
      { name: 'bounds', kind: 'number_range', unit: 'ratio', required: true, minimum: -1, inclusive_ordered_bounds: true },
    ],
  }, {
    id: 'DTE_CROSS_BELOW', position: 'entry', name: 'DTE 首次向下穿越阈值', description: 'Fixture crossing',
    dependencies: [], parameters: [{ name: 'target_dte', kind: 'integer', unit: 'calendar_days',
      required: true, minimum: 1, inclusive_ordered_bounds: false }],
  }, {
    id: 'AT_EXPIRY', position: 'exit', name: 'Fixture expiry', description: 'Fixture settlement', dependencies: [], parameters: [],
  }, {
    id: 'DTE_AT_MOST', position: 'exit', name: 'Fixture DTE', description: 'Fixture active exit', dependencies: [],
    parameters: [{ name: 'max_dte', kind: 'integer', unit: 'calendar_days', required: true, minimum: 0, inclusive_ordered_bounds: false }],
  }],
  limits: { ...contract.components.schemas.ResearchMetadata.properties.limits.default, max_groups: 2 },
}

const today = '2026-12-05'
const singleGroupDraft = () => ({ ...initialDraft(metadata, today), groups: [newGroup(metadata)] })

describe('Option Trade Return draft adaptation', () => {
  it('adds, duplicates with unique identity and deep copies, and enforces group limits', () => {
    const draft = singleGroupDraft()
    const first = draft.groups[0]
    expect(removeGroup(draft, first.group_id)).toBe(draft)
    const added = addGroup(draft, metadata)
    expect(added.groups[1].group_id).not.toBe(first.group_id)
    const copied = addGroup(draft, metadata, first)
    expect(copied.groups[1]).toMatchObject({ name: first.name, dte: first.dte, exit: first.exit })
    expect(copied.groups[1].group_id).not.toBe(first.group_id)
    expect(copied.groups[1].dte).not.toBe(first.dte)
    expect(addGroup(copied, metadata)).toBe(copied)
    const paired = { ...copied, left: first.group_id, right: copied.groups[1].group_id }
    expect(removeGroup(paired, first.group_id)).toMatchObject({ left: '', groups: [copied.groups[1]] })
  })

  it('submits ordered groups, conditions, exact percentage conversion and optional pairing', () => {
    const first = singleGroupDraft()
    const draft = addGroup(first, metadata, first.groups[0])
    const [a, b] = draft.groups
    draft.left = a.group_id
    draft.right = b.group_id
    b.premium = [0, 1.25]
    b.unlimited = false
    b.entry = [{ ...newCondition(metadata.conditions[0]), key: 'signal', parameters: { lookback_trading_days: 400, bounds: [-5, 0] } }]
    b.exit = { id: 'DTE_AT_MOST', parameters: { max_dte: 5 } }
    b.entry_price = 'OPEN'
    const result = researchRequest(draft, metadata, today)
    expect(result.comparison).toEqual({ left_group_id: a.group_id, right_group_id: b.group_id })
    expect(result.groups).toMatchObject([
      { group_id: a.group_id, dte_range: [15, 30], moneyness_range: [0, .03], premium_cost_range: 'UNLIMITED' },
      { group_id: b.group_id, premium_cost_range: [0, .0125], entry_price: 'OPEN',
        entry_conditions: [{ id: 'UNDERLYING_RETURN_RANGE', parameters: { lookback_trading_days: 400, bounds: [-.05, 0] } }],
        exit_condition: { id: 'DTE_AT_MOST', parameters: { max_dte: 5 } } },
    ])
  })

  it('rejects invalid ranges, unsupported price positions, and dates outside the Shanghai window', () => {
    const draft = singleGroupDraft()
    const group = draft.groups[0]
    expect(() => researchRequest({ ...draft, observation_end_date: '2028-01-01' }, metadata, today)).toThrow('上海当前日')
    expect(researchRequest({ ...draft, entry_start_date: '2022-07-22' }, metadata, today).entry_start_date).toBe('2022-07-22')
    expect(() => researchRequest({ ...draft, entry_end_date: '2025-11-31' }, metadata, today)).toThrow('有效日期')
    group.dte = [null, 30]
    expect(() => researchRequest(draft, metadata, today)).toThrow('DTE下限')
    group.dte = [15.5, 30]
    expect(() => researchRequest(draft, metadata, today)).toThrow('整数')
    group.dte = [15, 30]
    group.moneyness = [3, 0]
    expect(() => researchRequest(draft, metadata, today)).toThrow('Moneyness下限')
    group.moneyness = [0, 3]
    group.active_exit_price = 'OPEN'
    expect(() => researchRequest(draft, metadata, today)).toThrow('价格函数不可用')
    expect(shanghaiDate(new Date('2026-12-04T16:00:00Z'))).toBe(today)
  })

  it('adapts target, direction and history while keeping preset identities stable', () => {
    const draft = initialDraft(metadata, today)
    const resized = changeTarget(draft, 60)
    const putOnly = changeDirection(resized, 'PUT', 60)
    expect(putOnly.groups).toEqual([resized.groups[1]])
    const both = changeDirection(putOnly, 'both', 60)
    expect(both.groups.map(group => group.group_id)).toEqual(draft.groups.map(group => group.group_id))
    expect(quickConfiguration(both, today)).toEqual({ direction: 'both', target: 60 })
    expect(researchRequest({ ...both, binWidthPercent: .5 }, metadata, today)).toMatchObject({
      grouping: { dimension: 'entry_moneyness', bin_width: .005 },
      groups: ['CALL', 'PUT'].map(side => ({
        name: `${side} · DTE 60 Crossing`, dte_range: [1, 60],
        entry_conditions: [{ id: 'DTE_CROSS_BELOW', parameters: { target_dte: 60 } }],
      })),
    })
    expect(fullHistory({ ...both, entry_start_date: '2025-11-01' }, '2022-07-22', today)).toMatchObject({
      entry_start_date: '2022-07-22', entry_end_date: today, observation_end_date: today, groups: both.groups,
    })
    expect(quickConfiguration({ ...both, observation_end_date: '2026-12-01' }, today)).toBeUndefined()
    expect(() => initialDraft({ ...metadata, conditions: [] }, today)).toThrow('Metadata')
  })
})

const endpoint = '/api/research/v2/equity-index-options/trade-return'
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
const basePage = { delivered: 0, items: [], limit: 10, offset: 0, total: 0, truncated: false }

function resultFixture(request: ResearchRequest, execution_id = 'execution-1'): ResearchResult {
  const analysis: OptionSchema['GroupAnalysis'] = {
    contract_count: 3, entry_date_count: 4, entry_dates: [null, null], exit_dates: [null, null],
    full_loss_rate: null, incomplete_coverage: true, sample_count: 27,
    unavailable_reason: null, win_rate: 0, zero_return_rate: 0,
    metrics: [{
      metric: 'notional_return', unit: 'decimal_ratio', unavailable: ['summary'], summary: null,
      distribution: { method: 'interval_count', unit: 'decimal_ratio', sample_count: 27,
        edges: [-.1, 0, .03], underflow_count: 0, underflow_frequency: 0, overflow_count: 0, overflow_frequency: 0,
        bins: [
          { left: -.1, right: 0, left_inclusive: true, right_inclusive: false, count: 27, frequency: 1 },
          { left: 0, right: .03, left_inclusive: true, right_inclusive: true, count: 0, frequency: 0 },
        ] },
    }],
  }
  return {
    case_id: metadata.case_id, execution_id, execution_started_at: '2026-12-05T10:00:00Z',
    shanghai_execution_date: '2026-12-05', assumptions: [], exports: [],
    timings: { preparation_seconds: 1, screening_seconds: 0, exit_matching_seconds: 0, returns_seconds: 0, analysis_seconds: 0 },
    request: { ...request, comparison: request.comparison ?? null, trace: request.trace ?? null,
      grouping: request.grouping ? { ...request.grouping, bin_width: request.grouping.bin_width ?? .01 } : null },
    comparison: request.comparison ? { left_completed: 27, right_completed: 0, common_completed: 0,
      comparison: request.comparison, incomplete_coverage: true, interpretation: 'research_definition', differences: [] } : null,
    groups: request.groups.map((group, index) => ({
      group_id: group.group_id, name: group.name, effective_group: null, coverage: [],
      proven_entry_dates: [], empty_entry_dates: [], unknown_entry_dates: [], diagnostic_counts: [],
      diagnostics: basePage, trades: index ? basePage : { ...basePage, delivered: 10, total: 28, truncated: true },
      status: index === 1 ? 'failed' : index === 2 ? 'empty' : 'partial',
      failure: index === 1 ? { kind: 'invalid_request', detail: 'Fixture group failure' } : null,
      accounting: index ? null : { candidate_count: null, known_candidates: 28, entry_excluded: 0, entry_failed: 0,
        qualified: 28, completed: 27, unfinished: 1, exit_or_compute_failed: 0, exclusion_reasons: [] },
      analysis: index ? null : analysis, moneyness_bins: [],
    })),
  }
}

function mockTransport(run: (request: ResearchRequest, options: RequestInit) => Promise<Response>) {
  const onUnauthorized = vi.fn()
  const close = installRequestBoundary(createRequestBoundary(onUnauthorized))
  const fetch = vi.fn(async (url: string, options: RequestInit) => {
    expect(options.credentials).toBe('same-origin')
    return url === endpoint + '/metadata' ? json(metadata) : run(JSON.parse(String(options.body)), options)
  })
  vi.stubGlobal('fetch', fetch)
  return { close, fetch, onUnauthorized }
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  chart.render.mockClear()
})

it('explicitly submits the initial full-history Crossing draft with unlimited Moneyness and grouping', async () => {
  const run = vi.fn(async (request: ResearchRequest) => json(resultFixture(request)))
  const transport = mockTransport(run)
  try {
    render(createElement(OptionTradeReturnPage))
    const button = await screen.findByRole('button', { name: '运行研究' })
    expect(run).not.toHaveBeenCalled()
    expect(screen.queryByRole('group', { name: '研究组 1' })).toBeNull()
    fireEvent.click(button)
    await screen.findByText('execution-1')
    const request = run.mock.calls[0][0]
    expect(request).toMatchObject({ product_code: 'MO', entry_start_date: '2022-07-22',
      entry_end_date: shanghaiDate(), observation_end_date: shanghaiDate() })
    expect(request).not.toHaveProperty('comparison')
    expect(request.grouping).toEqual({ dimension: 'entry_moneyness', bin_width: .01 })
    expect(request.groups).toMatchObject(['CALL', 'PUT'].map(call_put => ({
      call_put, moneyness_range: 'UNLIMITED', premium_cost_range: 'UNLIMITED',
      dte_range: [1, 30], entry_price: 'CLOSE', active_exit_price: 'CLOSE', exit_condition: { id: 'AT_EXPIRY' },
      entry_conditions: [{ id: 'DTE_CROSS_BELOW', parameters: { target_dte: 30 } }],
    })))
    expect(request.groups[0].group_id).not.toBe(request.groups[1].group_id)
    expect(screen.getByText('暂无可分组的完成交易')).toBeTruthy()
  } finally { transport.close() }
})

it('preserves advanced edits through collapse, submits them and resets only the draft', async () => {
  const run = vi.fn(async (request: ResearchRequest) => json(resultFixture(request)))
  const transport = mockTransport(run)
  try {
    render(createElement(OptionTradeReturnPage))
    const button = await screen.findByRole('button', { name: '运行研究' })
    fireEvent.change(screen.getByRole('spinbutton', { name: '目标 DTE（自然日）' }), { target: { value: '60' } })
    const advanced = screen.getByRole('button', { name: '高级设置' })
    fireEvent.click(advanced)
    const first = await screen.findByRole('group', { name: '研究组 1' })
    fireEvent.change(within(first).getByRole('textbox', { name: '研究组名称' }), { target: { value: '自定义 CALL' } })
    fireEvent.click(advanced)
    expect(screen.getByText('自定义配置')).toBeTruthy()
    await waitFor(() => expect(screen.queryAllByRole('spinbutton', { name: '目标 DTE（自然日）' })).toHaveLength(0))
    fireEvent.change(screen.getByRole('spinbutton', { name: '分组间距（百分点）' }), { target: { value: '0.5' } })
    fireEvent.click(button)
    await screen.findByText('execution-1')
    expect(run.mock.calls[0][0]).toMatchObject({
      grouping: { bin_width: .005 },
      groups: [{ name: '自定义 CALL', dte_range: [1, 60] }, { name: 'PUT · DTE 60 Crossing', dte_range: [1, 60] }],
    })
    fireEvent.click(screen.getByRole('button', { name: '恢复默认' }))
    expect(run).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('spinbutton', { name: '目标 DTE（自然日）' })).toHaveProperty('value', '30')
    expect(screen.getByText('execution-1')).toBeTruthy()
    expect(screen.getByText(/当前结果仍对应上一次执行/)).toBeTruthy()
  } finally { transport.close() }
})

it('shows Metadata controls, isolates group failures, and displays statistics independent of detail length', async () => {
  const transport = mockTransport(async request => json(resultFixture(request)))
  try {
    render(createElement(OptionTradeReturnPage))
    const run = await screen.findByRole('button', { name: '运行研究' })
    fireEvent.click(screen.getByRole('button', { name: '高级设置' }))
    const first = screen.getByRole('group', { name: '研究组 1' })
    expect(within(first).getByText('Fixture expiry')).toBeTruthy()
    expect(within(first).getByText('Fixture close')).toBeTruthy()
    expect(within(first).queryByRole('combobox', { name: '主动退出价格函数' })).toBeNull()
    fireEvent.click(within(first).getByRole('button', { name: '添加入场条件' }))
    expect(within(first).getByText('Fixture signal description')).toBeTruthy()
    fireEvent.click(within(first).getByRole('button', { name: '删除条件 2' }))
    expect((screen.getByRole('button', { name: '添加研究组' }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(run)
    expect(await screen.findByText('execution-1')).toBeTruthy()
    expect(screen.getByText(/Fixture group failure/)).toBeTruthy()
    expect(screen.getByText('本次研究包含未完成交易')).toBeTruthy()
    expect(screen.getByText(/实际分母 27/)).toBeTruthy()
    expect(screen.getByText(/总量 28 · 已交付 10 · Offset 0 · Limit 10 · 已截取/)).toBeTruthy()
    const winRate = screen.getByRole('row', { name: /胜率/ })
    expect(within(winRate).getByText('0.0%')).toBeTruthy()
    expect(within(winRate).getByText('不适用')).toBeTruthy()
    expect(chart.render.mock.calls.at(-1)?.[0].data[0]).toMatchObject({ width: [.1, .03], y: [1, 0] })
  } finally { transport.close() }
})

it('explains empty results and renders paired direction and authoritative denominators', () => {
  const expanded = { ...metadata, limits: { ...metadata.limits, max_groups: 3 } }
  const draft = addGroup(addGroup(initialDraft(expanded), expanded), expanded)
  draft.left = draft.groups[0].group_id
  draft.right = draft.groups[1].group_id
  const result = resultFixture(researchRequest(draft, expanded, today))
  render(createElement(ResearchResults, {
    result, metadata: expanded, busy: false, runTrace: vi.fn(),
    identities: new Map(result.groups.map((group, index) => [group.group_id, { label: `Fixture ${index}`, color: '#555' }])),
  }))
  expect(screen.getByText(/Fixture 2 · 无合格样本/)).toBeTruthy()
  expect(screen.getByText(/Right − Left/)).toBeTruthy()
  expect(screen.getByText('共同有效样本 0')).toBeTruthy()
  expect(screen.getByText('整体研究定义比较')).toBeTruthy()
})

it('guards duplicate submissions, preserves the submitted snapshot on edit, and only replaces it after successful trace', async () => {
  let respond!: (value: Response) => void
  const run = vi.fn<(request: ResearchRequest) => Promise<Response>>()
    .mockImplementationOnce(() => new Promise(resolve => { respond = resolve }))
    .mockImplementationOnce(async () => json({ error: { kind: 'execution_busy', detail: 'Fixture busy', coverage: null } }, 409))
    .mockImplementationOnce(async request => json(resultFixture(request, 'execution-2')))
  const transport = mockTransport(run)
  try {
    const { result } = renderHook(useOptionTradeResearch)
    await waitFor(() => expect(result.current.draft).toBeDefined())
    act(() => result.current.setDraft(addGroup(result.current.draft!, metadata)))
    act(() => { result.current.run(); result.current.run() })
    expect(result.current.pending?.request.groups).toHaveLength(2)
    expect(run).toHaveBeenCalledTimes(1)
    const request = run.mock.calls[0][0]
    const originalDraft = result.current.draft!
    act(() => result.current.setDraft({ ...originalDraft, groups: [
      { ...originalDraft.groups[0], name: 'unsubmitted' }, originalDraft.groups[1],
    ] }))
    await act(async () => respond(json(resultFixture(request))))
    expect(result.current.execution?.snapshot.request.groups[0].name).toBe('CALL · DTE 30 Crossing')
    expect(result.current.draft?.groups[0].name).toBe('unsubmitted')
    const trace = { group_id: request.groups[0].group_id, kind: 'trades', offset: 10, limit: 10 } as const
    await act(async () => result.current.runTrace(trace))
    expect(result.current.failure?.message).toBe('Fixture busy')
    expect(result.current.execution?.result.execution_id).toBe('execution-1')
    await act(async () => result.current.runTrace(trace))
    expect(run.mock.calls[2][0]).toEqual({ ...request, trace })
    expect(result.current.execution?.result.execution_id).toBe('execution-2')
  } finally { transport.close() }
})

it('aborts a departed page, ignores its late result, and delegates 401 to the shared boundary', async () => {
  let respond!: (value: Response) => void
  let signal: AbortSignal | null | undefined
  const transport = mockTransport((request, options) => {
    if (request.groups[0].name === 'unauthorized') return Promise.resolve(json({}, 401))
    signal = options.signal
    return new Promise(resolve => { respond = resolve })
  })
  try {
    const old = renderHook(useOptionTradeResearch)
    await waitFor(() => expect(old.result.current.draft).toBeDefined())
    act(() => old.result.current.run())
    const snapshot = old.result.current.pending!.request
    old.unmount()
    expect(signal?.aborted).toBe(true)
    const current = renderHook(useOptionTradeResearch)
    await waitFor(() => expect(current.result.current.draft).toBeDefined())
    await act(async () => respond(json(resultFixture(snapshot))))
    expect(current.result.current.execution).toBeUndefined()
    const draft = current.result.current.draft!
    act(() => current.result.current.setDraft({ ...draft, groups: [{ ...draft.groups[0], name: 'unauthorized' }] }))
    await act(async () => current.result.current.run())
    expect(transport.onUnauthorized).toHaveBeenCalledOnce()
    expect(current.result.current.execution).toBeUndefined()
  } finally { transport.close() }
})
