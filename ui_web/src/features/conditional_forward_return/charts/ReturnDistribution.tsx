import { Empty, Flex, Segmented, theme } from 'antd'
import { useState } from 'react'
import Plot from 'react-plotly.js'
import type { Data } from 'plotly.js'
import type { ForwardResult } from '../api/forwardReturn'

export const attributionSeries = [
  { value: 'futures_return', label: '综合收益' },
  { value: 'basis_contribution', label: 'Basis 贡献' },
  { value: 'index_contribution', label: 'Index 贡献' },
] as const

const levels = [0, .05, .25, .5, .75, .95, 1]

export function ReturnDistribution({ result }: { result: ForwardResult }) {
  const [series, setSeries] = useState<(typeof attributionSeries)[number]['value']>('futures_return')
  const { token } = theme.useToken()
  const groups = [
    { name: '条件组', stats: result.conditional.statistics, color: token.colorPrimary },
    { name: 'Benchmark', stats: result.benchmark.statistics, color: token.colorSuccess },
  ]
  const data: Data[] = groups.flatMap(({ name, stats, color }) => {
    if (!stats) return []
    const { min, p5, p25, median, p75, p95, max } = stats[series]
    return [{
      type: 'scatter', mode: 'markers', name, x: [min, p5, p25, median, p75, p95, max],
      y: levels, marker: { color, size: 9 },
      hovertemplate: '收益 %{x:.1%}<br>分位 %{y:.0%}<extra>%{fullData.name}</extra>',
    }]
  })
  return <Flex vertical gap="middle">
    <Segmented options={[...attributionSeries]} value={series} onChange={setSeries} />
    {data.length === 0 ? <Empty description="当前没有可显示的分布统计" /> : <Plot
      data={data}
      layout={{
        autosize: true, height: 350, margin: { l: 68, r: 42, t: 18, b: 58 },
        paper_bgcolor: token.colorBgContainer, plot_bgcolor: token.colorBgContainer,
        font: { color: token.colorText },
        xaxis: { title: { text: '收益（%）' }, tickformat: '.1%', rangemode: 'tozero', zeroline: false },
        yaxis: { title: { text: '分位' }, tickformat: '.0%', tickvals: levels, range: [-.05, 1.05] },
        shapes: [{
          type: 'line', xref: 'x', yref: 'paper', x0: 0, x1: 0, y0: 0, y1: 1,
          line: { color: token.colorWarning, width: 2, dash: 'dash' },
        }],
        legend: { orientation: 'h' },
      }}
      config={{ displaylogo: false, responsive: true }}
      style={{ width: '100%' }} useResizeHandler
    />}
  </Flex>
}
