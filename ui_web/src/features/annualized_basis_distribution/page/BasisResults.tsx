import { Alert, Card, Collapse, Empty, Flex, Table, Typography } from 'antd'
import { formatInteger, formatPercent } from '../../../shared/format/number'
import { ChartView } from '../../../shared/visualization'
import type { BasisCombination, BasisCoverage, BasisResult } from '../api/annualizedBasis'
import { combinationColor, histogramView } from './histogram'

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
    ...coverage.futures.map(item => ({ ...item, source: '期货日线' })),
    ...coverage.index.map(item => ({ ...item, source: `指数日线 ${item.index_code}` })),
  ]
  return <Collapse size="small" items={[{
    key: 'coverage', label: '行情覆盖与排除',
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
  if (!Number.isFinite(value * 100)) {
    const [mantissa, exponent] = value.toExponential(1).split('e')
    return `${mantissa}e${Number(exponent) + 2}%`
  }
  return formatPercent(value)
}

const statuses: Record<BasisCombination['status'], string> = {
  ok: '完成', empty: '无样本', statistics_failed: '统计失败',
}

export function BasisResults({ result, hidden, edited }: {
  result: BasisResult
  hidden: ReadonlySet<string>
  edited: boolean
}) {
  const visible = result.combinations.filter(combination => !hidden.has(combination.id))
  const { view, options } = histogramView(result, visible)
  return <Flex vertical gap="middle">
    <Card title="已提交结果" size="small"
      extra={<Typography.Text>{result.product} · {result.price_type[0].toUpperCase() + result.price_type.slice(1)} · 分箱 {result.bin_width_pp} 个百分点</Typography.Text>}>
      <Flex vertical gap="small">
        {edited && <Alert showIcon type="info" title="参数已修改。下方结果属于上次成功提交。" />}
        <CoverageDetails coverage={result.coverage} />
      </Flex>
    </Card>
    <Card title="年化基差分布" size="small">
      {view.layers.length ? <div aria-label="年化基差分布直方图" style={{ height: 400 }}><ChartView view={view} options={options} /></div>
        : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={visible.length ? '可见组合没有可绘制的样本' : '没有可见组合'} />}
    </Card>
    <Card title="描述性统计" size="small">
      <Table<BasisCombination> size="small" rowKey="id" pagination={false} dataSource={visible}
        scroll={{ x: 1550 }} locale={{ emptyText: '没有可见组合' }}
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
              <span>{item.start_date ?? '上市日'} 至 {item.end_date ?? '提交时的昨日'} · DTE {item.min_dte ?? '不限'} 至 {item.max_dte ?? '不限'}</span>
              <Typography.Text type="secondary">{windowText(item.effective_window)}</Typography.Text>
            </Flex>,
          },
          {
            title: '状态', width: 115, render: (_, item) => item.failure
              ? <Typography.Text type="danger" title={item.failure.detail}>{statuses[item.status]}（{item.failure.method}）</Typography.Text>
              : statuses[item.status],
          },
          { title: '样本数', width: 75, align: 'right', render: (_, item) => formatInteger(item.sample_count) },
          ...metricNames.map(([key, title]) => ({
            title, key, width: key === 'variance' ? 125 : 82, align: 'right' as const,
            render: (_: unknown, item: BasisCombination) => formatMetric(item, key),
          })),
        ]} />
    </Card>
  </Flex>
}
