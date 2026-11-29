import { Alert, Card, Collapse, Flex, Table, Typography } from 'antd'
import { formatInteger, formatPercent } from '../../../shared/format/number'
import { useLayoutEffect, useMemo, useState } from 'react'
import { DistributionChart } from '../charts/DistributionChart'
import type { BasisCombination, BasisCoverage, BasisResult } from '../api/annualizedBasis'
import { combinationColor } from '../charts/distribution'
import { SampleExplorer, type BinSelection } from './SampleExplorer'

type Metric = keyof NonNullable<BasisCombination['descriptive']>
const metricNames: [Metric, string][] = [
  ['mean', '均值'], ['variance', '方差（比率²）'], ['standard_deviation', '标准差'],
  ['min', '最小值'], ['max', '最大值'], ['p5', 'P5'], ['p10', 'P10'], ['p25', 'P25'],
  ['p50', 'P50'], ['p75', 'P75'], ['p90', 'P90'], ['p95', 'P95'],
]

const exclusionNames: Record<keyof BasisCoverage['exclusions'], string> = {
  outside_lifecycle: '合约生命周期之外',
  nonpositive_dte: 'DTE 非正',
  invalid_futures_price: '期货价格无效',
  invalid_index_price: '指数价格无效',
  nonfinite_rate: '年化率非有限',
}

const windowText = (window: BasisCombination['effective_window']) =>
  window ? `${window.start_date} 至 ${window.end_date}` : '无日期交集'

export function CoverageDetails({ coverage }: { coverage: BasisCoverage }) {
  const rows = [
    ...(coverage.calendar ? [{ ...coverage.calendar, source: 'CFFEX 交易日历' }] : []),
    ...coverage.futures.map(item => ({ ...item, source: '期货日线' })),
    ...coverage.index.map(item => ({ ...item, source: `指数日线 ${item.index_code}` })),
  ]
  return <Collapse size="small" items={[{
    key: 'coverage', label: '数据覆盖与质量排除',
    children: <Flex vertical gap="small">
      <Typography.Text type="secondary">数据来源 Tushare，经 DataLake 获取</Typography.Text>
      <Typography.Text>有效观测日期 {coverage.observation_window ? windowText(coverage.observation_window) : '无'}</Typography.Text>
      <Table size="small" pagination={false} dataSource={rows} scroll={{ x: 740 }}
        rowKey={row => `${row.source}-${row.start_date}-${row.end_date}`}
        locale={{ emptyText: '无需要请求的日线窗口' }}
        columns={[
          { title: '数据集', dataIndex: 'source' },
          { title: '窗口', render: (_, row) => windowText(row) },
          { title: '目标', dataIndex: 'requested_units' },
          { title: '成功', dataIndex: 'successful_units' },
          { title: '缺失', dataIndex: 'missing_units' },
          { title: '待处理', dataIndex: 'pending_units' },
          { title: '失败', dataIndex: 'failed_units' },
          { title: '覆盖', render: (_, row) => row.complete ? '完整' : '不足' },
        ]} />
      <Flex gap="middle" wrap>
        {(Object.keys(exclusionNames) as (keyof typeof exclusionNames)[]).map(key =>
          <Typography.Text type="secondary" key={key}>{exclusionNames[key]} {formatInteger(coverage.exclusions[key])}</Typography.Text>)}
      </Flex>
    </Flex>,
  }]} />
}

function formatMetric(item: BasisCombination, metric: Metric): string {
  const value = item.descriptive?.[metric]
  if (value == null) return '—'
  if (metric === 'variance') return value === 0 ? '0' : value.toPrecision(6)
  return formatRate(value)
}

function formatRate(value: number) {
  if (!Number.isFinite(value * 100)) {
    const [mantissa, exponent] = value.toExponential(1).split('e')
    return `${mantissa}e${Number(exponent) + 2}%`
  }
  return formatPercent(value)
}

function tailText(count: number, percent: number | null) {
  return percent === null ? formatInteger(count) : `${formatInteger(count)}（${formatPercent(percent / 100)}）`
}

const statuses: Record<BasisCombination['status'], string> = {
  ok: '完成', empty: '无样本', statistics_failed: '统计失败',
}

export function BasisResults({ result, hidden, edited, defaultDateChanged }: {
  result: BasisResult
  hidden: ReadonlySet<string>
  edited: boolean
  defaultDateChanged: boolean
}) {
  const visible = useMemo(() => result.combinations.filter(group => !hidden.has(group.id)), [result, hidden])
  const [bin, setBin] = useState<BinSelection>()
  const [open, setOpen] = useState(false)
  useLayoutEffect(() => {
    const parsed = performance.getEntriesByName('annualized-basis: JSON parse').at(-1)
    if (!parsed) return
    performance.clearMeasures('annualized-basis: result prepared')
    performance.measure('annualized-basis: result prepared', {
      start: parsed.startTime + parsed.duration, end: performance.now(),
    })
  }, [result])
  const parameter = result.chart_mode === 'histogram' ? `Histogram · 分箱 ${result.bin_width_pp}`
    : `KDE · 带宽 ${result.bandwidth_pp}`
  return <Flex vertical gap="middle">
    <Card title="已提交结果" size="small"
      extra={<Typography.Text>{result.product} · {result.price_type[0].toUpperCase() + result.price_type.slice(1)} · {parameter} 个百分点</Typography.Text>}>
      <Flex vertical gap="small">
        {edited && <Alert showIcon type="info" title="参数已修改。下方结果属于上次成功提交。" />}
        <Typography.Text>北京时间执行日 {result.execution_date} · 左尾 {result.lower_tail_exclusion_pct}% · 右尾 {result.upper_tail_exclusion_pct}%</Typography.Text>
        {defaultDateChanged && <Alert type="info" title="执行时解析的默认结束日期已更新，实际日期见组合结果。" />}
        <CoverageDetails coverage={result.coverage} />
      </Flex>
    </Card>
    <Card title="年化基差分布" size="small">
      {result.chart_mode === 'kde' && result.kde_resolution_limited && <Alert type="info" showIcon
        title="KDE 网格步长大于半个带宽，可能无法显示曲线的细节。" />}
      <DistributionChart result={result} visible={visible} onBin={(id, index) => {
        setBin({ id, bin: index })
        setOpen(true)
      }} />
    </Card>
    <Card title="描述性统计" size="small">
      <Table<BasisCombination> size="small" rowKey="id" pagination={false} dataSource={visible}
        scroll={{ x: 2050 }} locale={{ emptyText: '没有可见组合' }}
        columns={[
          {
            title: '组合', width: 155, render: (_, item) =>
              <Flex align="center" gap="small">
                <span aria-hidden style={{ color: combinationColor(item.id) }}>●</span>
                <Typography.Text style={{ overflowWrap: 'anywhere' }}>{item.name}</Typography.Text>
              </Flex>,
          },
          {
            title: '提交筛选 / 实际日期', width: 258,
            render: (_, item) => <Flex vertical gap={2}>
              <span>{item.start_date ?? '上市日'} 至 {item.end_date ?? '上一 CFFEX 交易日'} · DTE {item.min_dte ?? '不限'} 至 {item.max_dte ?? '不限'}</span>
              <Typography.Text type="secondary">{windowText(item.effective_window)}</Typography.Text>
            </Flex>,
          },
          {
            title: '状态', width: 115, render: (_, item) => item.failure
              ? <Typography.Text type="danger" title={item.failure.detail}>{statuses[item.status]}（{item.failure.method}）</Typography.Text>
              : statuses[item.status],
          },
          { title: '原始 / 有效', width: 95, render: (_, item) => `${formatInteger(item.original_sample_count)} / ${formatInteger(item.sample_count)}` },
          { title: '左尾排除', width: 110, render: (_, item) => tailText(item.lower_excluded_count, item.lower_excluded_pct) },
          { title: '右尾排除', width: 110, render: (_, item) => tailText(item.upper_excluded_count, item.upper_excluded_pct) },
          { title: '有效年化率', width: 135, render: (_, { effective_rate_range: range }) => range
            ? `${formatRate(range.min)} 至 ${formatRate(range.max)}` : '—' },
          { title: '观测 DTE', width: 94, render: (_, { observed_dte_range: range }) => range
            ? `${range.min}–${range.max}` : '—' },
          ...metricNames.map(([key, title]) => ({
            title, key, width: key === 'variance' ? 125 : 82, align: 'right' as const,
            render: (_: unknown, item: BasisCombination) => formatMetric(item, key),
          })),
        ]} />
    </Card>
    <SampleExplorer result={result} bin={bin} clearBin={() => setBin(undefined)} open={open} setOpen={setOpen} />
  </Flex>
}
