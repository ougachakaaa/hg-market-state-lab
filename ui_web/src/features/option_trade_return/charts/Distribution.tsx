import { Card, Empty, Flex, Segmented, theme } from 'antd'
import { useState } from 'react'
import Plot from 'react-plotly.js'
import type { Data, Layout } from 'plotly.js'
import type { OptionSchema } from '../api/optionTradeReturn'
import { formatDecimal, formatInteger, formatPercent } from '../../../shared/format/number'
import { metricLabels, type GroupIdentities, type ResultGroup } from '../model/resultPresentation'

const returnMetrics = ['notional_return', 'premium_return'] as const
const attributeMetrics = ['entry_dte', 'entry_moneyness', 'premium_cost_rate'] as const
type ChartMetric = typeof returnMetrics[number] | typeof attributeMetrics[number]

type DistributionGroup = { group_id: string; metrics?: OptionSchema['MetricAnalysis'][] }

function distributionTraces(groups: DistributionGroup[], identities: GroupIdentities, id: ChartMetric): Data[] {
  const format = id === 'entry_dte' ? formatDecimal : formatPercent
  return groups.flatMap(group => {
    const distribution = group.metrics?.find(item => item.metric === id)?.distribution
    if (!distribution?.bins.length) return []
    const identity = identities.get(group.group_id)
    return [{
      type: 'bar', uid: group.group_id, name: identity?.label,
      x: distribution.bins.map(bin => bin.left + (bin.right - bin.left) / 2),
      width: distribution.bins.map(bin => bin.right - bin.left),
      y: distribution.bins.map(bin => bin.frequency),
      customdata: distribution.bins.map(bin => [
        `${bin.left_inclusive ? '[' : '('}${format(bin.left)}, ${format(bin.right)}${bin.right_inclusive ? ']' : ')'}`,
        formatInteger(bin.count), formatPercent(bin.frequency),
      ]),
      marker: { color: identity?.color, line: { color: identity?.color, width: 1 } }, opacity: 0.55,
      hovertemplate: '%{customdata[0]}<br>样本 %{customdata[1]}<br>组内比例 %{customdata[2]}<extra>%{fullData.name}</extra>',
    }]
  })
}

export function Distribution({ groups, identities, kind }: {
  groups: ResultGroup[]; identities: GroupIdentities; kind: 'return' | 'attribute'
}) {
  return <DistributionChart groups={groups.map(group => ({ group_id: group.group_id, metrics: group.analysis?.metrics }))}
    identities={identities} kind={kind} />
}

export function DistributionChart({ groups, identities, kind, title: titleOverride, revision }: {
  groups: DistributionGroup[]; identities: GroupIdentities; kind: 'return' | 'attribute'; title?: string; revision?: number
}) {
  const choices = kind === 'return' ? returnMetrics : attributeMetrics
  const [id, setId] = useState<ChartMetric>(choices[0])
  const { token } = theme.useToken()
  const data = distributionTraces(groups, identities, id)
  const title = titleOverride ?? (kind === 'return' ? '收益分布' : '金融属性分布')
  const layout: Partial<Layout> = {
    autosize: true, height: 330, barmode: 'overlay', bargap: 0, margin: { t: 16, b: 72, l: 70, r: 23 },
    paper_bgcolor: token.colorBgContainer, plot_bgcolor: token.colorBgContainer, font: { color: token.colorText },
    legend: { orientation: 'h', y: -0.2 },
    showlegend: true, uirevision: revision === undefined ? id : `${id}:${revision}`,
    xaxis: { title: { text: metricLabels[id] + (id === 'entry_dte' ? '（自然日）' : '（%）') },
      tickformat: id === 'entry_dte' ? '.2f' : '.1%', gridcolor: token.colorBorderSecondary,
      zeroline: kind === 'return', zerolinecolor: token.colorWarning, zerolinewidth: 2,
      ...(kind === 'return' ? { rangemode: 'tozero' } : {}) },
    yaxis: { title: { text: '组内样本比例' }, tickformat: '.1%', gridcolor: token.colorBorderSecondary, rangemode: 'tozero' },
  }
  return <Card size="small" title={title}>
    <Flex vertical gap="small" aria-label={title} role="group">
      <Segmented<ChartMetric> aria-label={title + '指标'} value={id} onChange={setId}
        options={choices.map(value => ({ value, label: metricLabels[value] }))} />
      {data.length ? <Plot data={data} layout={layout} config={{ displaylogo: false, showTips: false }}
        style={{ width: '100%' }} useResizeHandler /> : <Empty description="该指标暂无可用分布" />}
    </Flex>
  </Card>
}
