import { Alert, Button, Card, Col, Flex, Row, theme } from 'antd'
import { useEffect, useMemo, useRef, useState } from 'react'
import Plot from 'react-plotly.js'
import type { Data, Layout, PlotMouseEvent, PlotRelayoutEvent } from 'plotly.js'
import { defaultRange, intervalLabels, majorTicks, type NumericRange } from '../../../shared/visualization/distributionAxes'
import type { ForwardResult } from '../api/forwardReturn'
import { chartGroups, groupNames, returnDimensions, type ChartGroup, type ReturnDimension } from '../model/research'

type Projection = ForwardResult['distribution']
type Dimension = typeof returnDimensions[number]
type DistributionTrace = Data & { uid: ChartGroup; y: number[] }
export type BinSelection = { dimension: ReturnDimension; group: ChartGroup; index: number }

const colors = { conditional: '#60a5fa', benchmark: '#fbbf24' }
const margins = { l: 74, r: 36, t: 16, b: 64 }
const plotConfig = {
  displaylogo: false, showTips: false, doubleClick: false as const,
  modeBarButtonsToRemove: ['autoScale2d', 'resetScale2d'] as ['autoScale2d', 'resetScale2d'],
}

function axisRange(event: PlotRelayoutEvent, axis: 'xaxis' | 'yaxis'): NumericRange | undefined {
  const range = event[`${axis}.range`] ?? [event[`${axis}.range[0]`], event[`${axis}.range[1]`]]
  return typeof range[0] === 'number' && typeof range[1] === 'number' && range[0] < range[1]
    ? [range[0], range[1]] : undefined
}

function tracesFor(distribution: Projection, dimension: ReturnDimension): DistributionTrace[] {
  const chart = distribution.dimensions[dimension]
  const edges = chart.histogram_edges
  if (distribution.chart_mode === 'histogram' && edges) {
    const labels = intervalLabels(edges)
    const leftEdges = edges.slice(0, -1)
    const widths = leftEdges.map((left, index) => edges[index + 1] - left)
    const x = leftEdges.map((left, index) => left + widths[index] / 2)
    return chartGroups.flatMap(group => {
      const bins = chart[group].histogram
      if (!bins) return []
      const color = colors[group]
      return [{
        type: 'bar', uid: group, name: groupNames[group], x, width: widths,
        y: bins.map(bin => bin.frequency),
        customdata: bins.map((bin, index) => [group, index, labels[index], bin.count]),
        hovertemplate: '%{customdata[2]}<br>相对频率 %{y:.1%}<br>样本 %{customdata[3]}<extra>%{fullData.name}</extra>',
        marker: { color, line: { color, width: group === 'benchmark' ? 1.5 : 0.75 } }, opacity: .64,
      }]
    })
  }
  const grid = chart.kde_grid
  if (!grid) return []
  return chartGroups.flatMap(group => {
    const density = chart[group].kde_density
    return density ? [{
      type: 'scatter', mode: 'lines', uid: group, name: groupNames[group],
      x: [...grid], y: [...density],
      line: { color: colors[group], width: 2, dash: group === 'benchmark' ? 'dash' : 'solid' },
      hovertemplate: '收益 %{x}<br>概率密度 %{y:.2f}<extra>%{fullData.name}</extra>',
    }] : []
  })
}

function DistributionChart({ distribution, dimension, onBin }: {
  distribution: Projection
  dimension: Dimension
  onBin: (selection: BinSelection) => void
}) {
  const { token } = theme.useToken()
  const chart = distribution.dimensions[dimension.value]
  const histogram = distribution.chart_mode === 'histogram'
  const domain = histogram ? chart.histogram_edges : chart.kde_grid
  const container = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(500)
  const [hidden, setHidden] = useState<ChartGroup[]>([])
  const [view, setView] = useState<{ x?: NumericRange; y?: NumericRange }>({})
  const traces = useMemo(() => tracesFor(distribution, dimension.value), [distribution, dimension.value])
  const peak = useMemo(() => traces.reduce((max, trace) =>
    Math.max(max, ...trace.y), 0), [traces])
  const range = view.x ?? defaultRange(domain ?? [])
  const ticks = majorTicks(range, Math.max(1, width - margins.l - margins.r))
  useEffect(() => {
    const element = container.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  function relayout(event: PlotRelayoutEvent) {
    const x = axisRange(event, 'xaxis')
    const y = axisRange(event, 'yaxis')
    if (x || y) setView(previous => ({ x: x ?? previous.x, y: y ?? previous.y }))
  }

  function click(event: PlotMouseEvent) {
    const data = event.points[0]?.customdata
    if (histogram && Array.isArray(data) && (data[0] === 'benchmark' || data[0] === 'conditional')
      && typeof data[1] === 'number') {
      onBin({ dimension: dimension.value, group: data[0], index: data[1] })
    }
  }

  const hoverPrecision = ticks.ticktext.reduce((precision, label) =>
    Math.max(precision, /^-?\d+\.(\d+)%$/.exec(label)?.[1].length ?? 1), 1)
  const layout: Partial<Layout> = {
    autosize: true, height: 325, margin: margins, barmode: 'overlay', bargap: 0, showlegend: false,
    paper_bgcolor: token.colorBgContainer, plot_bgcolor: token.colorBgContainer,
    font: { color: token.colorText },
    xaxis: {
      type: 'linear', title: { text: dimension.value === 'futures_return' ? '期货综合收益率' : dimension.label },
      range: [...range], autorange: false, zeroline: false, tickmode: 'array', ...ticks,
      hoverformat: `.${hoverPrecision}%`,
    },
    yaxis: {
      type: 'linear', title: { text: histogram ? '相对频率' : '概率密度（每单位小数收益率）' },
      tickformat: histogram ? '.1%' : '.2f',
      range: view.y ?? [0, Math.min(Number.MAX_VALUE, (peak || 1) * 1.08)], autorange: false,
    },
    shapes: [{
      type: 'line', xref: 'x', yref: 'paper', x0: 0, x1: 0, y0: 0, y1: 1,
      line: { color: token.colorWarning, width: 2, dash: 'dash' },
    }],
  }

  return <Card size="small" title={dimension.chartTitle}>
    <Flex vertical gap="small" ref={container} aria-label={dimension.chartTitle}>
      {chartGroups.map(group => {
        const projection = chart[group]
        if (projection.status === 'ok') return null
        return <Alert key={group} type={projection.status === 'empty' ? 'info' : 'warning'}
          title={`${groupNames[group]}${projection.status === 'empty' ? '无有效样本' : '图表计算失败'}`}
          description={projection.failure?.detail} showIcon />
      })}
      {chart.kde_resolution_limited && <Alert type="info" showIcon title="KDE 网格分辨率受限"
        description="网格间距超过半个带宽，曲线仍使用全部有效样本计算。" />}
      {traces.length > 0 && <>
        <Flex wrap gap="small">
          {chartGroups.filter(group => chart[group].status === 'ok').map(group =>
            <Button key={group} size="small" aria-pressed={!hidden.includes(group)}
              onClick={() => setHidden(previous => previous.includes(group)
                ? previous.filter(item => item !== group) : [...previous, group])}>
              <span aria-hidden="true" style={{ color: colors[group] }}>●</span> {groupNames[group]}
            </Button>
          )}
          <Button size="small" onClick={() => setView({})}>重置缩放</Button>
        </Flex>
        <Plot
          data={traces.map(trace => ({ ...trace, visible: !hidden.includes(trace.uid) }))}
          layout={layout} config={plotConfig} onRelayout={relayout} onClick={click}
          style={{ width: '100%' }} useResizeHandler
        />
      </>}
    </Flex>
  </Card>
}

export function ReturnDistribution({ distribution, onBin }: {
  distribution: Projection
  onBin: (selection: BinSelection) => void
}) {
  return <Row gutter={[16, 16]}>
    {returnDimensions.map(dimension => <Col key={dimension.value} xs={24} xl={8}>
      <DistributionChart distribution={distribution} dimension={dimension} onBin={onBin} />
    </Col>)}
  </Row>
}
