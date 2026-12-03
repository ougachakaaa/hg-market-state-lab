import { Button, Empty, Flex, theme } from 'antd'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Layout, PlotMouseEvent, PlotRelayoutEvent } from 'plotly.js'
import Plot from 'react-plotly.js'
import type { BasisCombination, BasisResult } from '../api/annualizedBasis'
import { defaultRange, majorTicks, type NumericRange } from '../../../shared/visualization/distributionAxes'
import { distributionTraces } from './distribution'

const margins = { l: 74, r: 44, t: 20, b: 76 }
const plotConfig = { displaylogo: false, modeBarButtonsToRemove: ['autoScale2d', 'resetScale2d'] as ['autoScale2d', 'resetScale2d'], doubleClick: false as const }

export function DistributionChart({ result, visible, onBin }: {
  result: BasisResult
  visible: BasisCombination[]
  onBin: (id: string, bin: number) => void
}) {
  const { token } = theme.useToken()
  const histogram = result.chart_mode === 'histogram'
  const domain = histogram ? result.histogram_edges : result.kde_grid
  const initialRange = useMemo(() => defaultRange(domain), [domain])
  const [view, setView] = useState<{ x?: NumericRange; y?: NumericRange }>({})
  const [width, setWidth] = useState(500)
  const container = useRef<HTMLDivElement>(null)
  const initialized = useRef(false)
  const started = useRef(performance.now())
  const traces = useMemo(() => distributionTraces(result, visible), [result, visible])
  const range = view.x ?? initialRange
  useEffect(() => {
    const element = container.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  function relayout(event: PlotRelayoutEvent) {
    const x = eventRange(event, 'xaxis')
    const y = eventRange(event, 'yaxis')
    if (x || y) setView(previous => ({ x: x ?? previous.x, y: y ?? previous.y }))
  }

  function click(event: PlotMouseEvent) {
    const data = event.points[0]?.customdata
    if (histogram && Array.isArray(data) && typeof data[0] === 'string' && typeof data[1] === 'number') {
      onBin(data[0], data[1])
    }
  }

  const layout: Partial<Layout> = {
    autosize: true, height: 400, margin: margins, barmode: 'overlay', bargap: 0,
    paper_bgcolor: token.colorBgContainer, plot_bgcolor: token.colorBgContainer,
    font: { color: token.colorText }, legend: { orientation: 'h', y: -0.22, itemclick: false, itemdoubleclick: false },
    xaxis: {
      type: 'linear', title: { text: '年化基差率' }, range: [...range], autorange: false,
      zeroline: false, tickmode: 'array', ...majorTicks(range, Math.max(1, width - margins.l - margins.r)),
    },
    yaxis: {
      type: 'linear', title: { text: histogram ? '相对频率' : '概率密度' },
      ...(histogram ? { tickformat: '.1%' } : {}),
      ...(view.y ? { range: [...view.y], autorange: false } : { rangemode: 'tozero', autorange: true }),
    },
    shapes: [{
      type: 'line', xref: 'x', yref: 'paper', x0: 0, x1: 0, y0: 0, y1: 1,
      line: { color: token.colorWarning, width: 3, dash: 'dash' },
    }],
  }

  return <div ref={container} aria-label={histogram ? '年化基差分布直方图' : '年化基差分布 KDE'}>
    {traces.length ? <>
      <Flex justify="end"><Button size="small" onClick={() => setView({})}>重置缩放</Button></Flex>
      <Plot data={traces} layout={layout} config={plotConfig}
        onRelayout={relayout} onClick={click}
        onInitialized={() => {
          if (initialized.current) return
          initialized.current = true
          performance.clearMeasures('annualized-basis: chart first render')
          performance.measure('annualized-basis: chart first render', { start: started.current, end: performance.now() })
        }}
        style={{ width: '100%' }} useResizeHandler />
    </> : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE}
      description={visible.length ? '可见组合没有可绘制的样本' : '没有可见组合'} />}
  </div>
}

function eventRange(event: PlotRelayoutEvent, axis: 'xaxis' | 'yaxis'): NumericRange | undefined {
  const range = event[`${axis}.range`] ?? [event[`${axis}.range[0]`], event[`${axis}.range[1]`]]
  return typeof range[0] === 'number' && typeof range[1] === 'number' && range[0] < range[1]
    ? [range[0], range[1]] : undefined
}
