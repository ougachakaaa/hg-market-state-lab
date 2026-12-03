import { Alert, Card, Flex, Segmented, Table, Typography } from 'antd'
import { useState } from 'react'
import type { ForwardResult, Group } from '../api/forwardReturn'
import {
  chartGroups, displayDirection, groupNames, percent, percentagePoints, returnDimensions, type ReturnDimension,
} from '../model/research'

type Summary = NonNullable<Group['statistics']>[ReturnDimension]
const statistics = [
  { key: 'mean', label: 'Mean' },
  { key: 'median', label: 'Median' },
  { key: 'standard_deviation', label: '总体标准差' },
  { key: 'iqr', label: 'IQR' },
  { key: 'p5', label: 'P5' },
  { key: 'p25', label: 'P25' },
  { key: 'p75', label: 'P75' },
  { key: 'p95', label: 'P95' },
  { key: 'min', label: 'Min' },
  { key: 'max', label: 'Max' },
  { key: 'positive_ratio', label: '正收益比例' },
] as const

function value(summary: Summary | undefined, key: typeof statistics[number]['key']) {
  if (!summary) return undefined
  return key === 'iqr' ? summary.p75 - summary.p25 : summary[key]
}

export function StatisticsStatus({ result }: { result: ForwardResult }) {
  return chartGroups.map(group => {
    const summary = result[group]
    return summary.status === 'ok' ? null : <Alert key={group} showIcon
      type={summary.status === 'empty' ? 'info' : 'warning'}
      title={`${groupNames[group]}${summary.status === 'empty' ? '无有效远期样本' : '统计失败'}`}
      description={summary.statistics_failure?.detail} />
  })
}

export function DescriptiveStatistics({ result }: { result: ForwardResult }) {
  const [dimension, setDimension] = useState<ReturnDimension>('futures_return')
  const rows = statistics.map(({ key, label }) => {
    const conditional = value(result.conditional.statistics?.[dimension], key)
    const benchmark = value(result.benchmark.statistics?.[dimension], key)
    const difference = key === 'mean' ? result.excess?.[dimension]
      : conditional == null || benchmark == null ? undefined : conditional - benchmark
    return { key, label, conditional: percent(conditional), benchmark: percent(benchmark), difference: percentagePoints(difference) }
  })
  const sampleInformation = chartGroups.map(group => ({
    key: group,
    name: groupNames[group],
    count: result[group].sample_count,
    dates: result[group].distinct_entry_date_count,
    opportunity: percent(result[group].entry_date_coverage),
    forward: percent(result[group].forward_sample_coverage),
  }))
  return <Card title="描述性统计">
    <Flex vertical gap="middle">
      <Segmented aria-label="描述统计收益维度" value={dimension} onChange={setDimension}
        options={returnDimensions.map(({ value, label }) => ({ value, label }))} />
      <StatisticsStatus result={result} />
      <Table size="small" pagination={false} dataSource={rows} scroll={{ x: 'max-content' }} columns={[
        { title: '统计指标', dataIndex: 'label' },
        { title: groupNames.conditional, dataIndex: 'conditional' },
        { title: groupNames.benchmark, dataIndex: 'benchmark' },
        { title: '差值', dataIndex: 'difference' },
      ]} />
      <Typography.Text type="secondary">差值为条件介入减无条件介入基准，仅作历史描述性比较。</Typography.Text>
      <Table size="small" pagination={false} dataSource={sampleInformation} scroll={{ x: 'max-content' }} columns={[
        { title: '组别', dataIndex: 'name' },
        { title: '有效合约日样本数', dataIndex: 'count' },
        { title: '不同有效介入交易日数', dataIndex: 'dates' },
        { title: '介入机会覆盖率', dataIndex: 'opportunity' },
        { title: '远期样本覆盖率', dataIndex: 'forward' },
      ]} />
      <Typography.Text type="secondary">
        介入机会覆盖率以介入区间的 CFFEX 开市日数为分母。远期样本覆盖率以合格介入交易日数为分母。
      </Typography.Text>
    </Flex>
  </Card>
}

function relative(value: number | null | undefined) {
  const direction = displayDirection(value)
  if (direction == null) return '不可用'
  if (direction === 0) return '显示精度下持平'
  return percentagePoints(value)
}

export function ResearchSummary({ result }: { result: ForwardResult }) {
  const conditional = result.conditional
  const c = conditional.statistics?.futures_return
  const b = result.benchmark.statistics?.futures_return
  const excess = result.excess
  const basis = displayDirection(excess?.basis_contribution)
  const index = displayDirection(excess?.index_contribution)
  const opposing = basis && index && basis !== index
    ? basis > 0 ? '基差贡献提高、指数贡献拖累综合收益增量。' : '指数贡献提高、基差贡献拖累综合收益增量。'
    : ''
  return <ul aria-label="研究摘要">
    <li>
      <strong>收益水平。</strong>条件介入平均 {percent(c?.mean)}、中位数 {percent(c?.median)}，
      无条件介入基准平均 {percent(b?.mean)}、中位数 {percent(b?.median)}。平均增量 {relative(excess?.futures_return)}。
    </li>
    <li>
      <strong>收益分布风险。</strong>固定持有期终点收益的总体标准差为 {percent(c?.standard_deviation)} 对 {percent(b?.standard_deviation)}，
      下尾 P5 为 {percent(c?.p5)} 对 {percent(b?.p5)}，正收益比例为 {percent(c?.positive_ratio)} 对 {percent(b?.positive_ratio)}（条件介入对无条件介入基准）。
      这些指标描述终点收益，策略净值波动率和最大回撤需要持有路径。
    </li>
    <li>
      <strong>收益来源。</strong>基差贡献增量 {relative(excess?.basis_contribution)}，指数贡献增量 {relative(excess?.index_contribution)}，
      综合收益增量 {relative(excess?.futures_return)}。{opposing}
    </li>
    <li>
      <strong>样本信息。</strong>条件介入有 {conditional.sample_count} 条有效合约日样本，涉及 {conditional.distinct_entry_date_count} 个有效介入交易日。
      以区间 CFFEX 开市日数为分母，介入机会覆盖率为 {percent(conditional.entry_date_coverage)}。
      以合格介入交易日数为分母，远期样本覆盖率为 {percent(conditional.forward_sample_coverage)}。
    </li>
  </ul>
}
