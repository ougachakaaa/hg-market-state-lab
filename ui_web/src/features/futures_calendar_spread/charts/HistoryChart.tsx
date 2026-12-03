import { theme } from 'antd'
import { useEffect, useMemo, useRef, useState } from 'react'
import Plot from 'react-plotly.js'
import type { Config, Layout, PlotMouseEvent, PlotRelayoutEvent } from 'plotly.js'
import type { History } from '../api/validateHistory'
import { number } from '../model/format'
import { historyRanges, nearestTradeDate, projectHistory, type HistoryMetric, type TimeRange } from '../model/history'

type ClickAxis = { d2p: (value: string | number) => number; p2c: (pixel: number) => number }
type HistoryClick = PlotMouseEvent & { event?: MouseEvent; xaxes?: ClickAxis[]; yaxes?: ClickAxis[] }
const plotHeight = 550
const plotStyle = { width: '100%', height: plotHeight }
const contractHighlight = '#70c6ef'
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

export function HistoryChart({ history, metric, range, selectedDate, selectedContract, onSelect, onRange }: {
  history: History
  metric: HistoryMetric
  range: TimeRange
  selectedDate: string
  selectedContract?: string
  onSelect: (date: string, contract?: string) => void
  onRange: (range: TimeRange) => void
}) {
  const { token } = theme.useToken()
  const [started] = useState(() => performance.now())
  const container = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState<number>()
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
  const { full, initial } = useMemo(() => historyRanges(history.selectable_trade_dates), [history])
  const projected = useMemo(() => projectHistory(history).map(({ contractCode, points }) => ({
    contractCode,
    name: contractCode.replace(/\.CFX$/, ''),
    x: points.map(point => point?.trade_date ?? null),
    annualized_spread_ratio: points.map(point => point?.annualized_spread_ratio ?? null),
    signed_spread: points.map(point => point?.signed_spread ?? null),
    text: points.map(point => point ? [
      contractCode,
      point.trade_date,
      '期货收盘价 ' + number(point.futures_price),
      '标的指数收盘价 ' + number(point.underlying_price),
      '剩余到期天数 ' + point.dte_days,
      '基差 ' + number(point.signed_spread) + ' 点',
      '年化基差比例 ' + number(point.annualized_spread_ratio, true),
    ].join('<br>') : ''),
  })), [history])
  const data = useMemo(() => {
    const traces = projected.map(curve => {
      const selected = curve.contractCode === selectedContract
      const color = selected ? contractHighlight : token.colorTextTertiary
      return {
        uid: curve.contractCode,
        name: curve.name,
        type: 'scatter' as const,
        mode: 'lines+markers' as const,
        x: curve.x,
        y: curve[metric],
        text: curve.text,
        hovertemplate: '%{text}<extra></extra>',
        connectgaps: false,
        line: { color, width: selected ? 2.8 : 1.15 },
        marker: { color, size: selected ? 4 : 2.5 },
      }
    })
    // Keep one Plotly cartesian layer so native panning works with a highlight.
    const selectedIndex = traces.findIndex(trace => trace.uid === selectedContract)
    if (selectedIndex >= 0) traces.push(...traces.splice(selectedIndex, 1))
    return traces
  }, [projected, metric, selectedContract, token.colorTextTertiary])
  const selectedTime = Date.parse(selectedDate)
  const dateVisible = range[0] <= selectedTime && selectedTime <= range[1]
  const annualized = metric === 'annualized_spread_ratio'
  const layout = useMemo(() => ({
    autosize: true, width, height: plotHeight, margin: { l: 88, r: 30, t: 30, b: 48 },
    paper_bgcolor: token.colorBgContainer, plot_bgcolor: token.colorBgContainer,
    font: { color: token.colorText }, showlegend: false, hovermode: 'closest', hoverdistance: 9,
    clickmode: 'event', clickanywhere: true, dragmode: 'pan', uirevision: history.product_code,
    xaxis: {
      type: 'date', range: [iso(initial[0]), iso(initial[1])], autorange: false, uirevision: history.product_code,
      gridcolor: token.colorBorderSecondary, tickformat: '%Y-%m-%d',
      nticks: Math.max(2, Math.min(8, Math.floor(((width ?? 700) - 118) / 100))),
      rangeslider: { visible: true, range: [iso(full[0]), iso(full[1])], thickness: 0.14, bgcolor: token.colorBgElevated },
    },
    yaxis: {
      title: { text: annualized ? '年化基差比例（%）' : '绝对基差（点）' },
      tickformat: annualized ? '.1%' : '.2f',
      zeroline: true, zerolinecolor: token.colorTextSecondary, zerolinewidth: 1,
      gridcolor: token.colorBorderSecondary,
      fixedrange: true,
    },
    shapes: dateVisible ? [{
      type: 'line', xref: 'x', yref: 'paper', x0: selectedDate, x1: selectedDate, y0: 0, y1: 1,
      line: { color: token.colorTextSecondary, width: 1, dash: 'dot' },
    }] : [],
  } satisfies Partial<Layout> & { clickanywhere: boolean }), [annualized, dateVisible, full, initial, history.product_code, selectedDate, token, width])

  function click(event: HistoryClick) {
    const mouse = event.event
    const xAxis = event.xaxes?.[0]
    const yAxis = event.yaxes?.[0]
    if (!(mouse?.target instanceof Element) || !xAxis || !yAxis) return
    const bounds = mouse.target.getBoundingClientRect()
    const x = mouse.clientX - bounds.left
    const y = mouse.clientY - bounds.top

    // Plotly can reuse a throttled hover's points and xvals for a fast click.
    // Resolve the hit against the axes and the mouse position of this click.
    let closest: { date: string; contract: string } | undefined
    let distance = 9
    for (const curve of projected) {
      curve.x.forEach((date, i) => {
        const value = curve[metric][i]
        if (date === null || value === null) return
        const pointX = xAxis.d2p(date)
        if (pointX < 0 || pointX > bounds.width) return
        const dx = pointX - x
        if (Math.abs(dx) >= distance) return
        const delta = Math.hypot(dx, yAxis.d2p(value) - y)
        if (delta >= distance) return
        closest = { date, contract: curve.contractCode }
        distance = delta
      })
    }
    if (closest) {
      onSelect(closest.date, closest.contract)
      return
    }
    const visible: TimeRange = [xAxis.p2c(0), xAxis.p2c(bounds.width)]
    const date = nearestTradeDate(history.selectable_trade_dates, visible, xAxis.p2c(x))
    if (date) onSelect(date)
  }

  function relayout(event: PlotRelayoutEvent) {
    const values = event['xaxis.range'] ?? [event['xaxis.range[0]'], event['xaxis.range[1]']]
    const [start, end] = values.map(plotTime)
    if (Number.isFinite(start) && Number.isFinite(end) && start < end) onRange([start, end])
    else if (event['xaxis.autorange']) onRange(full)
  }

  return <div ref={container} aria-label="真实合约历史基差走势图" style={{ minWidth: 0 }}>
    <Plot data={data} layout={layout} config={config} style={plotStyle}
      onClick={click} onRelayout={relayout}
      onInitialized={() => {
        performance.measure('calendar-spread: chart first render', { start: started, end: performance.now() })
      }} />
  </div>
}
