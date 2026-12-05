import type { OptionSchema, ResearchResult } from '../api/optionTradeReturn'
import { formatInteger, formatPercent, formatDecimal } from '../../../shared/format/number'
import { formatUnit } from '../../../shared/format/unit'

type Metric = OptionSchema['Metric']
export type ResultGroup = ResearchResult['groups'][number]
export type GroupIdentity = { label: string; color: string }
export type GroupIdentities = ReadonlyMap<string, GroupIdentity>

export const colors = ['#60a5fa', '#fbbf24', '#34d399', '#f472b6', '#a78bfa', '#fb923c', '#22d3ee', '#f87171']

export const metricLabels: Record<Metric, string> = {
  notional_return: '名义收益率', premium_return: '权利金收益率', premium_cost_rate: '权利金成本率',
  exit_value_rate: '退出价值率', entry_dte: '入场 DTE', entry_moneyness: '入场 Moneyness',
  holding_calendar_days: '持有自然日', holding_trading_days: '持有交易日',
  pnl_points: '盈亏点数', pnl_amount: '盈亏金额', entry_premium_points: '入场权利金点数', exit_value_points: '退出价值点数',
}

export const statuses: Record<OptionSchema['GroupStatus'], { label: string; color: string }> = {
  success: { label: '成功', color: 'success' }, empty: { label: '空样本', color: 'default' },
  partial: { label: '部分覆盖', color: 'warning' }, failed: { label: '失败', color: 'error' },
}

export function metricValue(value: number | null | undefined, unit: string) {
  return unit === 'ratio' ? formatPercent(value) : formatUnit(value, unit)
}

export function metric(group: ResultGroup, id: Metric) {
  return group.analysis?.metrics.find(item => item.metric === id)
}

const integerRow = (label: string, read: (group: ResultGroup) => number | null | undefined) =>
  ({ label, render: (group: ResultGroup) => formatInteger(read(group)) })

const percentRow = (label: string, read: (group: ResultGroup) => number | null | undefined) =>
  ({ label, render: (group: ResultGroup) => formatPercent(read(group)) })

function summaryRow(label: string, id: Metric, key: 'mean' | 'median') {
  return { label, render: (group: ResultGroup) => {
    const value = metric(group, id)
    return metricValue(value?.summary?.[key], value?.unit ?? '')
  } }
}

export const comparisonRows = [
  integerRow('已知候选', group => group.accounting?.known_candidates),
  integerRow('候选总数', group => group.accounting?.candidate_count),
  integerRow('合格样本', group => group.accounting?.qualified),
  integerRow('完成交易', group => group.accounting?.completed),
  integerRow('未完成交易', group => group.accounting?.unfinished),
  integerRow('准入失败', group => group.accounting?.entry_failed),
  integerRow('退出或计算失败', group => group.accounting?.exit_or_compute_failed),
  integerRow('独立入场日期', group => group.analysis?.entry_date_count),
  integerRow('独立合约', group => group.analysis?.contract_count),
  integerRow('统计分母', group => group.analysis?.sample_count),
  summaryRow('平均权利金成本率', 'premium_cost_rate', 'mean'),
  summaryRow('平均退出价值率', 'exit_value_rate', 'mean'),
  summaryRow('名义收益率均值', 'notional_return', 'mean'),
  summaryRow('名义收益率中位数', 'notional_return', 'median'),
  summaryRow('权利金收益率均值', 'premium_return', 'mean'),
  summaryRow('权利金收益率中位数', 'premium_return', 'median'),
  percentRow('胜率', group => group.analysis?.win_rate),
  percentRow('零收益比例', group => group.analysis?.zero_return_rate),
  percentRow('买方全损率', group => group.analysis?.full_loss_rate),
  summaryRow('平均入场 DTE', 'entry_dte', 'mean'),
  summaryRow('平均入场 Moneyness', 'entry_moneyness', 'mean'),
  summaryRow('平均持有自然日', 'holding_calendar_days', 'mean'),
  summaryRow('平均持有交易日', 'holding_trading_days', 'mean'),
]

export const summaryFields = [
  ['样本数', 'sample_count'], ['均值', 'mean'], ['中位数', 'median'],
  ['总体标准差', 'population_standard_deviation'], ['P5', 'p5'], ['P25', 'p25'],
  ['P50', 'p50'], ['P75', 'p75'], ['P95', 'p95'], ['P99', 'p99'],
] as const

export function summaryCell(value: OptionSchema['MetricAnalysis'], field: typeof summaryFields[number][1]) {
  return field === 'sample_count' ? formatInteger(value.summary?.[field] ?? value.distribution?.sample_count)
    : metricValue(value.summary?.[field], value.unit)
}

export const seconds = (value: number) => `${formatDecimal(value)} 秒`
