import { Card, Empty, Flex, Segmented, Select, Table, theme } from 'antd'
import { useState } from 'react'
import Plot from 'react-plotly.js'
import type { Data } from 'plotly.js'
import { formatDecimal, formatInteger, formatPercent } from '../../../shared/format/number'
import type { OptionSchema } from '../api/optionTradeReturn'
import { metricLabels, summaryCell, summaryFields, type GroupIdentities, type ResultGroup } from '../model/resultPresentation'
import { DistributionChart } from './Distribution'

type Bin = OptionSchema['MoneynessBin']
type Metric = OptionSchema['Metric']
const summary = (bin: Bin, id: Metric) => bin.metrics.find(item => item.metric === id)?.summary
const measures = {
  notionalMean: { label: '平均名义收益率', read: (bin: Bin) => summary(bin, 'notional_return')?.mean },
  notionalMedian: { label: '名义收益率中位数', read: (bin: Bin) => summary(bin, 'notional_return')?.median },
  premiumMean: { label: '平均权利金收益率', read: (bin: Bin) => summary(bin, 'premium_return')?.mean },
  win: { label: '胜率', read: (bin: Bin) => bin.win_rate },
  loss: { label: '全损率', read: (bin: Bin) => bin.full_loss_rate },
  count: { label: '样本数量', read: (bin: Bin) => bin.sample_count },
}
type Measure = keyof typeof measures
type Interval = Pick<Bin, 'lower' | 'upper'>

function intervalLabel({ lower, upper }: Interval) {
  const left = lower * 100
  const right = upper * 100
  for (let digits = 1; digits <= 20; digits++) {
    const a = left.toFixed(digits)
    const b = right.toFixed(digits)
    if (Number(a) !== Number(b)) {
      const zero = (0).toFixed(digits)
      return `[${Number(a) === 0 ? zero : a}%, ${Number(b) === 0 ? zero : b}%)`
    }
  }
  return `[${left}%, ${right}%)`
}

function trace(group: ResultGroup, identities: GroupIdentities, measure: Measure): Data {
  const x: (number | null)[] = []
  const y: (number | null)[] = []
  const hover: string[][] = []
  let previousUpper: number | undefined
  const display = measure === 'count' ? formatInteger : formatPercent
  for (const bin of group.moneyness_bins) {
    if (previousUpper !== undefined && bin.lower !== previousUpper) {
      x.push(null)
      y.push(null)
      hover.push([])
    }
    previousUpper = bin.upper
    const value = measures[measure].read(bin)
    x.push(bin.lower / 2 + bin.upper / 2)
    y.push(value ?? null)
    hover.push([intervalLabel(bin), display(value), formatInteger(bin.sample_count),
      formatInteger(bin.entry_date_count), formatDecimal(summary(bin, 'entry_dte')?.mean)])
  }
  const identity = identities.get(group.group_id)
  return {
    type: 'scatter', mode: 'lines+markers', uid: group.group_id, name: identity?.label,
    line: { color: identity?.color }, marker: { color: identity?.color },
    x, y, customdata: hover, connectgaps: false,
    hovertemplate: '%{customdata[0]}<br>%{customdata[1]}<br>样本 %{customdata[2]}<br>独立入场日 %{customdata[3]}<br>平均 DTE %{customdata[4]}<extra>%{fullData.name}</extra>',
  }
}

export function MoneynessReturns({ groups, identities }: { groups: ResultGroup[]; identities: GroupIdentities }) {
  const [measure, setMeasure] = useState<Measure>('notionalMean')
  const [selection, setSelection] = useState<number>()
  const { token } = theme.useToken()
  const intervals = [...new Map(groups.flatMap(group => group.moneyness_bins.map(bin => [bin.lower, bin] as const))).values()]
    .sort((a, b) => a.lower - b.lower)
  const nearestZero = intervals.reduce<Interval | undefined>((closest, bin) =>
    !closest || Math.abs(bin.lower) < Math.abs(closest.lower) ? bin : closest, undefined)
  const selected = intervals.find(bin => bin.lower === selection) ?? nearestZero
  const peers = groups.map(group => ({
    group_id: group.group_id,
    bin: group.moneyness_bins.find(bin => bin.lower === selected?.lower),
  }))
  const rows = peers.flatMap(({ group_id, bin }) => (bin?.metrics ?? []).map(metric => ({ group_id, metric })))
  return <Card size="small" title="Moneyness 条件收益">
    {!selected ? <Empty description="暂无可分组的完成交易" /> : <Flex vertical gap="middle">
      <Segmented<Measure> aria-label="条件收益指标" value={measure} onChange={setMeasure}
        options={(Object.keys(measures) as Measure[]).map(value => ({ value, label: measures[value].label }))} />
      <Plot data={groups.filter(group => group.moneyness_bins.length).map(group => trace(group, identities, measure))}
        layout={{ autosize: true, height: 330, margin: { t: 16, b: 72, l: 82, r: 23 },
          paper_bgcolor: token.colorBgContainer, plot_bgcolor: token.colorBgContainer, font: { color: token.colorText },
          legend: { orientation: 'h', y: -0.2 }, showlegend: true, uirevision: 'moneyness',
          xaxis: { title: { text: '入场 Moneyness（%）' }, tickformat: '.1%', gridcolor: token.colorBorderSecondary },
          yaxis: { title: { text: measures[measure].label }, tickformat: measure === 'count' ? ',d' : '.1%',
            gridcolor: token.colorBorderSecondary },
        }} config={{ displaylogo: false, showTips: false }} style={{ width: '100%' }} useResizeHandler />
      <Flex gap="small" wrap align="center">
        <label htmlFor="option-return-moneyness-interval">Moneyness 区间</label>
        <Select id="option-return-moneyness-interval" aria-label="Moneyness 区间" value={selected.lower}
          onChange={setSelection} options={intervals.map(bin => ({ value: bin.lower, label: intervalLabel(bin) }))} />
      </Flex>
      <Flex gap="middle" wrap>
        {peers.map(({ group_id, bin }) => <span key={group_id}>{identities.get(group_id)?.label} · {bin
          ? `完成 ${bin.sample_count} · 独立入场日 ${bin.entry_date_count} · 独立合约 ${bin.contract_count} · 胜率 ${formatPercent(bin.win_rate)} · 全损率 ${formatPercent(bin.full_loss_rate)}`
          : '该区间无可用样本'}</span>)}
      </Flex>
      <DistributionChart groups={peers.map(({ group_id, bin }) => ({ group_id, metrics: bin?.metrics }))}
        identities={identities} kind="return" title="区间收益分布" revision={selected.lower} />
      <Table size="small" pagination={false} scroll={{ x: 'max-content' }}
        rowKey={row => `${row.group_id}:${row.metric.metric}`} dataSource={rows}
        columns={[
          { title: '研究组', render: (_, row) => identities.get(row.group_id)?.label },
          { title: '指标', render: (_, row) => metricLabels[row.metric.metric] },
          ...summaryFields.map(([title, field]) => ({
            title, render: (_: unknown, row: typeof rows[number]) => summaryCell(row.metric, field),
          })),
        ]} />
    </Flex>}
  </Card>
}
