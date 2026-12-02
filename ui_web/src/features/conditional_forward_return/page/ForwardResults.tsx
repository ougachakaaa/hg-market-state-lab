import { Button, Card, Collapse, Descriptions, Flex, Table, Tag, Typography } from 'antd'
import { useState, type ReactNode } from 'react'
import type { ColumnsType } from 'antd/es/table'
import { formatDecimal, formatInteger, formatPercent } from '../../../shared/format/number'
import type { Coverage, ForwardResult, Group, Trace } from '../api/forwardReturn'
import { intervalLabels } from '../../../shared/visualization/distributionAxes'
import { ReturnDistribution, type BinSelection } from '../charts/ReturnDistribution'
import { groupNames, percent, percentagePoints, returnDimensions } from '../model/research'
import { DescriptiveStatistics, ResearchSummary } from './DescriptiveStatistics'

const dateSpan = (window: ForwardResult['entry_window'] | null | undefined) =>
  window ? `${window.start_date} 至 ${window.end_date}` : '不适用'

const reasons: Record<string, string> = {
  outside_lifecycle: '介入日超出合约生命周期',
  nonpositive_dte: '初始 DTE 非正数',
  invalid_futures_price: '介入期货收盘价无效',
  index_unavailable: '介入日缺少同日指数日线',
  invalid_index_price: '介入指数收盘价无效',
  horizon_not_observable: '持有终点尚不可观测',
  terminal_beyond_lifecycle: '持有终点超过合约生命周期',
  invalid_terminal_price: '终点价格无效',
  terminal_index_unavailable: '终点日缺少同日指数日线',
  retained: '有效',
  conditional_empty: '条件介入无有效样本',
  benchmark_empty: '无条件介入基准 无有效样本',
  conditional_statistics_failed: '条件介入统计失败',
  benchmark_statistics_failed: '无条件介入基准 统计失败',
}

function counts(exclusions: Record<string, number>) {
  return Object.entries(exclusions).map(([reason, count]) => (
    <Tag key={reason}>{reasons[reason] ?? reason} {count}</Tag>
  ))
}

export function CoverageDetails({ coverage }: { coverage: Coverage }) {
  const windows = [
    ...coverage.calendar.map((window, i) => ({ label: `CFFEX 日历 ${i + 1}`, ...window })),
    { label: '期货日线', ...coverage.futures },
    { label: coverage.index.index_code ? `指数日线 ${coverage.index.index_code}` : '指数日线', ...coverage.index },
  ]
  return <Table size="small" rowKey="label" pagination={false} scroll={{ x: 'max-content' }} dataSource={windows} columns={[
    { title: '数据', dataIndex: 'label' },
    { title: '请求范围', render: (_, row) => dateSpan(row.window) },
    { title: '状态', render: (_, row) => ({ complete: '完整', incomplete: '覆盖不足', not_requested: '未请求', unavailable: '无法读取' })[row.status] },
    ...(['requested_units', 'successful_units', 'missing_units', 'pending_units', 'failed_units'] as const)
      .map((field, i) => ({ title: ['目标', '成功', '缺失', '待处理', '失败'][i], dataIndex: field, render: (value?: number | null) => formatInteger(value) })),
  ]} />
}

function GroupQuality({ name, group }: { name: string; group: Group }) {
  const compositions = [
    { label: '介入合格', ...group.entry_composition },
    { label: '最终有效', ...group.retained_composition },
  ]
  return <Flex vertical gap="small">
    <Typography.Title level={4}>{name}</Typography.Title>
    <Descriptions size="small" items={[
      { key: 'qualified', label: '介入合格', children: group.entry_qualified_count },
      { key: 'valid', label: '有效样本', children: group.sample_count },
      { key: 'dates', label: '有效介入日期', children: group.distinct_entry_date_count },
      { key: 'opportunity', label: '介入机会覆盖率', children: formatPercent(group.entry_date_coverage) },
      { key: 'forward', label: '远期样本覆盖率', children: formatPercent(group.forward_sample_coverage) },
      ...(group.basis_rejected_count === null ? [] : [
        { key: 'basis', label: '未满足 Basis 条件', children: group.basis_rejected_count },
      ]),
    ]} />
    <Flex wrap gap="small">{counts(group.forward_exclusions)}</Flex>
    <Table size="small" rowKey="label" pagination={false} scroll={{ x: 'max-content' }} dataSource={compositions} columns={[
      { title: '样本构成', dataIndex: 'label' },
      { title: '初始 DTE（最小 / 中位 / 最大）', render: (_, row) => row.min_dte == null ? '不适用'
        : `${row.min_dte} / ${row.median_dte} / ${row.max_dte}` },
      { title: '介入日期', render: (_, row) => dateSpan(row.entry_date_span) },
      { title: '介入自然年计数', render: (_, row) => Object.entries(row.entry_count_by_year).map(([year, n]) => `${year}（${n}）`).join('、') || '不适用' },
    ]} />
  </Flex>
}

const traceColumns: ColumnsType<Trace> = [
  { title: '合约', dataIndex: 'contract_code', fixed: 'start' },
  { title: '指数', dataIndex: 'underlying_index_code' },
  { title: '介入日', dataIndex: 'entry_trade_date' },
  { title: '终点日', render: (_, row) => row.terminal_trade_date ?? '不适用' },
  { title: '最后交易日', dataIndex: 'delist_date' },
  { title: '初始 DTE', dataIndex: 'entry_dte' },
  { title: '初始年化 Basis', render: (_, row) => formatPercent(row.annualized_basis_rate) },
  { title: '期货收盘（起 / 止）', render: (_, row) => `${formatDecimal(row.futures_close)} / ${formatDecimal(row.terminal_futures_close)}` },
  { title: '指数收盘（起 / 止）', render: (_, row) => `${formatDecimal(row.index_close)} / ${formatDecimal(row.terminal_index_close)}` },
  { title: 'Basis 点数（起 / 止）', render: (_, row) => `${formatDecimal(row.basis)} / ${formatDecimal(row.terminal_basis)}` },
  ...returnDimensions.map(({ value, label }) => ({ title: label, render: (_: unknown, row: Trace) => percent(row.returns?.[value]) })),
  { title: '指数涨跌幅（以初始指数收盘价为分母）', render: (_, row) => percent(row.returns?.index_return) },
  { title: '组别', filters: [{ text: '同时属于条件介入', value: true }, { text: '仅 无条件介入基准', value: false }],
    onFilter: (value, row) => row.conditional_member === value,
    render: (_, row) => row.conditional_member ? '条件介入及 无条件介入基准' : '仅 无条件介入基准' },
  { title: '远期状态', render: (_, row) => reasons[row.forward_status] },
]

export function ForwardResults({ result, chartSettings, chartRevision }: {
  result: ForwardResult
  chartSettings: ReactNode
  chartRevision: number
}) {
  const [expanded, setExpanded] = useState<string[]>([])
  const [binSelection, setBinSelection] = useState<{ revision: number; bin: BinSelection }>()
  const selection = binSelection?.revision === chartRevision ? binSelection.bin : undefined
  const selectedChart = selection ? result.distribution.dimensions[selection.dimension] : undefined
  const binIndex = selectedChart?.bin_index_by_trace
  const trace = selection && binIndex ? result.trace.filter((row, index) =>
    binIndex[index] === selection.index && (selection.group === 'benchmark' || row.conditional_member)
  ) : result.trace
  const selectionLabel = selection && selectedChart?.histogram_edges
    ? returnDimensions.find(item => item.value === selection.dimension)?.label + ' · '
      + groupNames[selection.group] + ' · ' + intervalLabels(selectedChart.histogram_edges)[selection.index]
    : undefined

  function selectBin(bin: BinSelection) {
    setBinSelection({ revision: chartRevision, bin })
    setExpanded(current => current.includes('quality') ? current : [...current, 'quality'])
  }
  const { conditional, benchmark, excess } = result
  const futures = conditional.statistics?.futures_return
  const comparison = returnDimensions.map(({ value, label }) => ({
    key: value, label, conditional: percent(conditional.statistics?.[value].mean),
    benchmark: percent(benchmark.statistics?.[value].mean), excess: percentagePoints(excess?.[value]),
  }))
  return <Flex vertical gap="large">
    <Card title="收益概览与研究摘要">
      <Typography.Paragraph type="secondary">
        {result.product} · 介入 {dateSpan(result.entry_window)} · 年化 Basis {formatPercent(result.basis_condition.lower_ratio)} 至 {formatPercent(result.basis_condition.upper_ratio)} · 初始 DTE {result.dte_bounds.min_dte ?? '不限'} 至 {result.dte_bounds.max_dte ?? '不限'} · 持有 {result.forward_horizon} 个 CFFEX 开市日
      </Typography.Paragraph>
      <Typography.Paragraph type="secondary">
        无条件介入基准与条件介入使用相同品种、历史范围、初始 DTE、持有周期和样本准入规则。
        基准省略年化 Basis 区间筛选。
      </Typography.Paragraph>
      <Descriptions items={[
        { key: 'mean', label: '平均综合收益', children: percent(futures?.mean) },
        { key: 'median', label: '中位数收益', children: percent(futures?.median) },
        { key: 'excess', label: '相对无条件介入基准的平均增量', children: percentagePoints(excess?.futures_return) },
        { key: 'positive', label: '盈利样本比例', children: percent(futures?.positive_ratio) },
        { key: 'count', label: '有效样本', children: conditional.sample_count },
        { key: 'dates', label: '不同介入日期', children: conditional.distinct_entry_date_count },
      ]} />
      <ResearchSummary result={result} />
    </Card>
    <Card title="收益分布">
      <Flex vertical gap="middle">
        {chartSettings}
        <ReturnDistribution key={chartRevision} distribution={result.distribution} onBin={selectBin} />
      </Flex>
    </Card>
    <DescriptiveStatistics result={result} />
    <Card title="收益归因">
      <Table size="small" pagination={false} scroll={{ x: 'max-content' }} dataSource={comparison} columns={[
        { title: '收益来源', dataIndex: 'label' },
        { title: '条件介入均值', dataIndex: 'conditional' },
        { title: '无条件介入基准均值', dataIndex: 'benchmark' },
        { title: '均值增量', dataIndex: 'excess' },
      ]} />
      {result.unavailable_reason && <Typography.Text type="secondary">
        增量不可用 · {reasons[result.unavailable_reason]}
      </Typography.Text>}
    </Card>
    <Collapse activeKey={expanded} onChange={setExpanded} items={[
      { key: 'quality', label: '样本质量与追溯', children: <Flex vertical gap="middle">
        <Descriptions items={[
          { key: 'candidate', label: '介入候选', children: result.candidate_count },
          { key: 'dte', label: 'DTE 筛除', children: result.dte_excluded_count },
          { key: 'open', label: '介入区间开市日', children: result.cffex_open_date_count },
          { key: 'window', label: '行情窗口', children: dateSpan(result.required_observation_window) },
          { key: 'bound', label: '已证明观测上界', children: result.observation_upper_bound ?? '不适用' },
        ]} />
        <Flex wrap gap="small">{counts(result.entry_exclusions)}</Flex>
        <CoverageDetails coverage={result.coverage} />
        <GroupQuality name="条件介入" group={conditional} />
        <GroupQuality name="无条件介入基准" group={benchmark} />
        <Typography.Title level={4}>合约日样本追溯（{trace.length}）</Typography.Title>
        {selectionLabel && <Flex wrap gap="small" align="center">
          <Tag>{selectionLabel}</Tag>
          <Button size="small" onClick={() => setBinSelection(undefined)}>清除分箱筛选</Button>
        </Flex>}
        <Table
          key={selectionLabel ?? 'full-trace'}
          size="small" rowKey={row => `${row.contract_code}/${row.entry_trade_date}`}
          columns={traceColumns} dataSource={trace} pagination={{ defaultPageSize: 20, showSizeChanger: true }}
          scroll={{ x: 'max-content' }}
          locale={{ emptyText: selection ? '此分箱内没有有效样本' : '本次执行没有构造介入样本' }}
        />
      </Flex> },
    ]} />
    <Typography.Paragraph type="secondary">
      数据来源 Tushare（经 DataLake）。同日多合约与重叠持有窗口可能相关。生命周期信息来自导出快照，历史时点可用性未经保证。收盘至收盘收益与无条件介入基准用于历史研究，实际成交价格可能不同。仅供个人研究，不构成投资建议。
    </Typography.Paragraph>
  </Flex>
}
