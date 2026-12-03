import { theme } from 'antd'
import { memo, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import Plot from 'react-plotly.js'
import type { Config, Layout, PlotMouseEvent, PlotRelayoutEvent } from 'plotly.js'
import type { History } from '../api/validateHistory'
import { number } from '../model/format'
import { priceLabels } from '../model/prices'
import { automaticYRange, dateIndex, daysInRange, historyRanges, nearestTradeDate, projectHistory, slotColor, slotRuns,
  type ColorMode, type HistoryMetric, type TimeRange } from '../model/history'

type ClickAxis = { d2p: (value: string | number) => number; p2c: (pixel: number) => number }
type HistoryClick = PlotMouseEvent & { event?: MouseEvent; xaxes?: ClickAxis[]; yaxes?: ClickAxis[] }
const plotHeight = 550
const plotStyle = { width: '100%', height: plotHeight }
const config: Partial<Config> = {
  displaylogo: false, showTips: false, doubleClick: false,
  modeBarButtonsToRemove: ['select2d', 'lasso2d', 'downloadJson'],
}
const iso = (time: number) => new Date(time).toISOString()

function plotTime(value: unknown) {
  if (typeof value === 'number') return value
  if (typeof value !== 'string') return NaN
  // Plotly date axes emit timezone-free calendar coordinates.
  const date = value.replace(' ', 'T')
  return Date.parse(date.includes('T') && !date.endsWith('Z') ? date + 'Z' : date)
}

function supportsWebGL() {
  const canvas = document.createElement('canvas')
  const context = canvas.getContext('webgl')
  context?.getExtension('WEBGL_lose_context')?.loseContext()
  return !!context
}

type Point = History['series'][number]['observations'][number]

export const HistoryChart = memo(function HistoryChart({
  history, metric, range, minDte, manualRange, colorMode, colors, selectedDate, selectedContract,
  highlight, onSelect, onRange,
}: {
  history: History
  metric: HistoryMetric
  range: TimeRange
  minDte: number
  manualRange?: TimeRange
  colorMode: ColorMode
  colors: ReadonlyMap<string, string>
  selectedDate?: string
  selectedContract?: string
  highlight: boolean
  onSelect: (date: string, contract?: string) => void
  onRange: (range: TimeRange) => void
}) {
  const { token } = theme.useToken()
  const [started] = useState(() => performance.now())
  const container = useRef<HTMLDivElement>(null)
  // The Plotly wrapper rebinds event props after figure updates. The switch
  // changes click behavior without updating the figure.
  const highlightEnabled = useRef(highlight)
  useLayoutEffect(() => { highlightEnabled.current = highlight }, [highlight])
  const [width, setWidth] = useState<number>()
  const [webGL, setWebGL] = useState(supportsWebGL)
  useEffect(() => {
    const element = container.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => {
      const measured = Math.floor(entry.contentRect.width)
      if (measured > 0) setWidth(measured)
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  const { full } = useMemo(() => historyRanges(history.selectable_trade_dates), [history])
  const projected = useMemo(() => projectHistory(history, minDte), [history, minDte])
  const candidates = useMemo(() => dateIndex(projected), [projected])
  const [yMin, yMax] = useMemo(() => manualRange ?? automaticYRange(candidates, metric, range),
    [manualRange, candidates, metric, range])
  const tooltips = useMemo(() => {
    const texts = new WeakMap<Point, string>()
    for (const curve of history.series) {
      for (const point of curve.observations) {
        texts.set(point, [
          curve.contract_code,
          point.trade_date + ' · ' + (point.slot ?? '未分槽'),
          '期货' + priceLabels[history.futures_price_field] + ' ' + number(point.futures_price),
          '标的指数' + priceLabels[history.index_price_field] + ' ' + number(point.underlying_price),
          '剩余到期天数 ' + point.dte_days,
          '基差 ' + number(point.signed_spread) + ' 点',
          '年化基差比例 ' + number(point.annualized_spread_ratio, true),
        ].join('<br>'))
      }
    }
    return texts
  }, [history])
  const traces = useMemo(() => projected.flatMap(({ contractCode, points }) => {
    const observations = points.filter(point => point !== null)
    if (!observations.length) return []
    const traceId = contractCode.replace(/\.CFX$/, '')
    const color = colors.get(contractCode) ?? slotColor(null)
    const common = {
      name: contractCode, meta: contractCode, type: 'scatter' as const, connectgaps: false,
      opacity: 1,
    }
    const runs = colorMode === 'contract' ? [{ points, color }] : slotRuns(points)
    const lines = runs.filter(run => run.points.length > 1).map(run => ({
      ...common,
      uid: traceId + '-line-' + (colorMode === 'contract' ? 'contract' : run.color.slice(1)),
      mode: 'lines' as const,
      x: run.points.map(point => point?.trade_date ?? null),
      y: run.points.map(point => point?.[metric] ?? null),
      hoverinfo: 'skip' as const,
      line: { color: run.color, width: 1.15 },
    }))
    return [...lines, {
      ...common,
      uid: traceId + '-markers',
      type: webGL ? 'scattergl' as const : 'scatter' as const,
      mode: 'markers' as const,
      x: observations.map(point => point.trade_date),
      y: observations.map(point => point[metric]),
      text: observations.map(point => tooltips.get(point) ?? contractCode),
      hovertemplate: '%{text}<extra></extra>',
      marker: { color: colorMode === 'contract' ? color : observations.map(point => slotColor(point.slot)), size: 3 },
    }]
  }), [projected, metric, colorMode, colors, tooltips, webGL])
  const data = useMemo(() => {
    if (!traces.length) return [{
      uid: 'empty-history', type: 'scatter' as const, mode: 'markers' as const, x: [], y: [],
      hoverinfo: 'skip' as const,
    }]
    if (!selectedContract) return traces
    return traces.map(trace => {
      if (trace.meta !== selectedContract) return { ...trace, opacity: 0.38 }
      return trace.mode === 'lines'
        ? { ...trace, line: { ...trace.line, width: 2.8 } }
        : { ...trace, marker: { ...trace.marker, size: 5 } }
    })
  }, [traces, selectedContract])
  const selectedTime = selectedDate ? Date.parse(selectedDate) : NaN
  const dateVisible = range[0] <= selectedTime && selectedTime <= range[1]
  const annualized = metric === 'annualized_spread_ratio'
  const layout = useMemo(() => ({
    autosize: true, width, height: plotHeight, margin: { l: 88, r: 30, t: 30, b: 48 },
    paper_bgcolor: token.colorBgContainer, plot_bgcolor: token.colorBgContainer,
    font: { color: token.colorText }, showlegend: false, hovermode: 'closest', hoverdistance: 9,
    clickmode: 'event', clickanywhere: true, dragmode: 'pan', uirevision: history.product_code,
    xaxis: {
      type: 'date', range: [iso(range[0]), iso(range[1])], autorange: false, uirevision: history.product_code,
      minallowed: iso(full[0]), maxallowed: iso(full[1]),
      gridcolor: token.colorBorderSecondary, tickformat: '%Y-%m-%d',
      nticks: Math.max(2, Math.min(8, Math.floor(((width ?? 700) - 118) / 100))),
      rangeslider: { visible: true, range: [iso(full[0]), iso(full[1])], thickness: 0.14, bgcolor: token.colorBgElevated },
    },
    yaxis: {
      title: { text: annualized ? '年化基差比例（%）' : '绝对基差（点）' },
      tickformat: annualized ? '.1%' : '.2f',
      zeroline: true, zerolinecolor: token.colorTextSecondary, zerolinewidth: 1,
      gridcolor: token.colorBorderSecondary,
      range: [yMin, yMax], autorange: false, fixedrange: true,
      uirevision: metric + ':' + yMin + ':' + yMax,
    },
    shapes: dateVisible && selectedDate ? [{
      type: 'line', xref: 'x', yref: 'paper', x0: selectedDate, x1: selectedDate, y0: 0, y1: 1,
      line: { color: token.colorTextSecondary, width: 1, dash: 'dot' },
    }] : [],
  } satisfies Partial<Layout> & { clickanywhere: boolean }), [annualized, dateVisible, full, range, yMin, yMax, metric, history.product_code, selectedDate, token, width])

  const pointer = useRef<{ x: number; y: number; moved: boolean } | undefined>(undefined)
  const movingSlider = useRef(false)
  const sliderRange = useRef<TimeRange | undefined>(undefined)
  useEffect(() => {
    function finishSlider() {
      movingSlider.current = false
      const next = sliderRange.current
      sliderRange.current = undefined
      if (next) onRange(next)
    }
    window.addEventListener('pointerup', finishSlider)
    window.addEventListener('pointercancel', finishSlider)
    return () => {
      window.removeEventListener('pointerup', finishSlider)
      window.removeEventListener('pointercancel', finishSlider)
    }
  }, [onRange])
  function click(event: HistoryClick) {
    const mouse = event.event
    const xAxis = event.xaxes?.[0]
    const yAxis = event.yaxes?.[0]
    if (!(mouse?.target instanceof Element) || !xAxis || pointer.current?.moved) return
    const plot = container.current?.querySelector('.nsewdrag')
    if (!plot || !plot.contains(mouse.target)) return
    const bounds = plot.getBoundingClientRect()
    const x = mouse.clientX - bounds.left
    const y = mouse.clientY - bounds.top
    if (x < 0 || x > bounds.width || y < 0 || y > bounds.height) return

    const visible: TimeRange = [xAxis.p2c(0), xAxis.p2c(bounds.width)]
    if (highlightEnabled.current && yAxis) {
      // The click coordinates are current even if Plotly's throttled hover is stale.
      const hitRange: TimeRange = [
        Math.max(visible[0], xAxis.p2c(x - 9)),
        Math.min(visible[1], xAxis.p2c(x + 9)),
      ]
      let closest: { date: string; contract: string } | undefined
      let distance = 9
      for (const day of daysInRange(candidates, hitRange)) {
        const pointX = xAxis.d2p(day.date)
        for (const { contract, point } of day.observations) {
          const pointY = yAxis.d2p(point[metric])
          if (!(pointY >= 0 && pointY <= bounds.height)) continue
          const delta = Math.hypot(pointX - x, pointY - y)
          if (delta >= distance) continue
          closest = { date: day.date, contract }
          distance = delta
        }
      }
      if (closest) {
        onSelect(closest.date, closest.contract)
        return
      }
    }
    const date = nearestTradeDate(candidates, visible, xAxis.p2c(x))
    if (date) onSelect(date)
  }

  function relayout(event: PlotRelayoutEvent) {
    const values = event['xaxis.range'] ?? [event['xaxis.range[0]'], event['xaxis.range[1]']]
    const [start, end] = values.map(plotTime)
    const next: TimeRange | undefined = Number.isFinite(start) && Number.isFinite(end) && start < end
      ? [start, end] : event['xaxis.autorange'] ? full : undefined
    if (!next) return
    // Plotly already moves the viewport during a slider drag. Update the controlled
    // range and its derived Y-axis once the gesture ends.
    if (movingSlider.current) sliderRange.current = next
    else onRange(next)
  }

  return <div ref={container} aria-label="真实合约历史基差走势图" style={{ minWidth: 0 }}
    onPointerDownCapture={event => {
      pointer.current = { x: event.clientX, y: event.clientY, moved: false }
      movingSlider.current = event.target instanceof Element && !!event.target.closest('.rangeslider-container')
    }}
    onPointerMoveCapture={event => {
      const start = pointer.current
      if (start && event.buttons && Math.hypot(event.clientX - start.x, event.clientY - start.y) > 4) start.moved = true
    }}>
    <Plot data={data} layout={layout} config={config} style={plotStyle}
      onClick={click} onRelayout={relayout} onWebGlContextLost={() => setWebGL(false)}
      onInitialized={() => {
        performance.measure('calendar-spread: chart first render', { start: started, end: performance.now() })
      }} />
    {!candidates.length && <div role="status" style={{ textAlign: 'center', padding: '8px 0' }}>
      当前最小 DTE 筛选后没有有效观测。
    </div>}
  </div>
})
