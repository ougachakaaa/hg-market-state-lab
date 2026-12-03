import type { History } from '../api/validateHistory'

export type TimeRange = readonly [number, number]
export type HistoryMetric = 'annualized_spread_ratio' | 'signed_spread'
export type ColorMode = 'contract' | 'slot'
type Point = History['series'][number]['observations'][number]
const dayMs = 86_400_000

export function historyRanges(dates: readonly string[]) {
  const first = Date.parse(dates[0])
  const last = Date.parse(dates[dates.length - 1])
  const start = new Date(last)
  const month = start.getUTCMonth()
  start.setUTCFullYear(start.getUTCFullYear() - 1)
  if (start.getUTCMonth() !== month) start.setUTCDate(0)
  if (first === last) {
    const padded: TimeRange = [first - dayMs / 2, last + dayMs / 2]
    return { full: padded, initial: padded }
  }
  return {
    full: [first, last] as TimeRange,
    initial: [Math.max(first, start.getTime()), last] as TimeRange,
  }
}

export function nearestTradeDate(dates: readonly string[], range: TimeRange, position: number) {
  let nearest: string | undefined
  let distance = Infinity
  for (const date of dates) {
    const time = Date.parse(date)
    if (time > range[1]) break
    if (time < range[0]) continue
    const delta = Math.abs(time - position)
    if (delta < distance) {
      nearest = date
      distance = delta
    }
  }
  return nearest
}

export function projectHistory(history: History, minDte: number) {
  const openDates = new Map<string, { index: number; range: number }>()
  let range = 0
  history.cffex_open_dates.forEach((date, index) => {
    while (date > history.calendar_covered_ranges[range].end_date) range++
    openDates.set(date, { index, range })
  })
  return history.series.map(({ contract_code, observations }) => {
    const points: (Point | null)[] = []
    let previous: { index: number; range: number } | undefined
    for (const observation of observations) {
      if (observation.dte_days < minDte) {
        if (previous) points.push(null)
        previous = undefined
        continue
      }
      const current = openDates.get(observation.trade_date)!
      if (previous && (current.range !== previous.range || current.index !== previous.index + 1)) points.push(null)
      points.push(observation)
      previous = current
    }
    if (points.at(-1) === null) points.pop()
    return { contractCode: contract_code, points }
  })
}

const contractPalette = ['#70c6ef', '#f7ac59', '#a393f7', '#57d19b', '#f785ac', '#d8d75d', '#69a4f6', '#f48168']
export const slotColors = { M0: '#70c6ef', M1: '#f7ac59', Q1: '#a393f7', Q2: '#57d19b', unassigned: '#a7abb8' }
export const slotColor = (slot: Point['slot']) => slotColors[slot ?? 'unassigned']

export function assignContractColors(codes: readonly string[], previous?: ReadonlyMap<string, string>) {
  const colors = new Map(previous)
  const known = [...new Set([...colors.keys(), ...codes])].sort()
  known.forEach((code, index) => {
    if (colors.has(code)) return
    const preferred = contractPalette[index % contractPalette.length]
    const neighbors = known.slice(Math.max(0, index - 3), index + 4).map(neighbor => colors.get(neighbor))
    const color = neighbors.includes(preferred)
      ? contractPalette.find(candidate => !neighbors.includes(candidate)) ?? preferred
      : preferred
    colors.set(code, color)
  })
  return colors
}

type LineRun = { color: string; points: Point[] }
export function slotRuns(points: readonly (Point | null)[]): LineRun[] {
  const runs: LineRun[] = []
  let active: LineRun | undefined
  let previous: Point | null = null
  for (const point of points) {
    if (previous && point) {
      const color = slotColor(previous.slot)
      if (active?.color === color) active.points.push(point)
      else {
        active = { color, points: [previous, point] }
        runs.push(active)
      }
    } else active = undefined
    previous = point
  }
  return runs
}

export function automaticYRange(projected: ReturnType<typeof projectHistory>, metric: HistoryMetric, range: TimeRange): TimeRange {
  let min = Infinity
  let max = -Infinity
  for (const { points } of projected) {
    for (const point of points) {
      if (!point) continue
      const time = Date.parse(point.trade_date)
      if (time < range[0] || time > range[1]) continue
      min = Math.min(min, point[metric])
      max = Math.max(max, point[metric])
    }
  }
  const unit = metric === 'annualized_spread_ratio' ? 0.01 : 1
  if (min === Infinity) return [-unit, unit]
  const padding = min === max ? Math.max(Math.abs(min) * 0.05, unit)
    : Math.max(max * 0.05 - min * 0.05, Number.EPSILON * Math.max(Math.abs(min), Math.abs(max)))
  return [Math.max(-Number.MAX_VALUE, min - padding), Math.min(Number.MAX_VALUE, max + padding)]
}

export function manualYRange(lower: string, upper: string, metric: HistoryMetric): TimeRange | undefined {
  if (!lower.trim() || !upper.trim()) return
  const scale = metric === 'annualized_spread_ratio' ? 100 : 1
  const min = Number(lower) / scale
  const max = Number(upper) / scale
  if (Number.isFinite(min) && Number.isFinite(max) && min < max) return [min, max]
}
