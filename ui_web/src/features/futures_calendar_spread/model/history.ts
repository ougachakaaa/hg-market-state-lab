import type { History } from '../api/validateHistory'

export type TimeRange = readonly [number, number]
export type HistoryMetric = 'annualized_spread_ratio' | 'signed_spread'
export type ColorMode = 'contract' | 'slot'
type Point = History['series'][number]['observations'][number]
const dayMs = 86_400_000

export function yearsBefore(date: string, years: number) {
  const start = new Date(date)
  const month = start.getUTCMonth()
  start.setUTCFullYear(start.getUTCFullYear() - years)
  if (start.getUTCMonth() !== month) start.setUTCDate(0)
  return start.toISOString().slice(0, 10)
}

export function historyRanges(dates: readonly string[]) {
  const first = Date.parse(dates[0])
  const last = Date.parse(dates[dates.length - 1])
  if (first === last) {
    const padded: TimeRange = [first - dayMs / 2, last + dayMs / 2]
    return { full: padded, initial: padded }
  }
  return {
    full: [first, last] as TimeRange,
    initial: [Math.max(first, Date.parse(yearsBefore(dates[dates.length - 1], 1))), last] as TimeRange,
  }
}

export function clampViewport(range: TimeRange, full: TimeRange): TimeRange {
  const width = range[1] - range[0]
  if (!(width > 0) || width >= full[1] - full[0]) return full
  const start = Math.max(full[0], Math.min(range[0], full[1] - width))
  return start === range[0] ? range : [start, start + width]
}

type Dated = { time: number }
type ObservedDay = Dated & { date: string; observations: { contract: string; point: Point }[] }

export function dateIndex(curves: ReturnType<typeof projectHistory>): ObservedDay[] {
  const byDate = new Map<string, ObservedDay>()
  for (const { contractCode, points } of curves) {
    for (const point of points) {
      if (!point) continue
      let day = byDate.get(point.trade_date)
      if (!day) {
        day = { date: point.trade_date, time: Date.parse(point.trade_date), observations: [] }
        byDate.set(point.trade_date, day)
      }
      day.observations.push({ contract: contractCode, point })
    }
  }
  return [...byDate.values()].sort((a, b) => a.time - b.time)
}

function lowerBound(dates: readonly Dated[], position: number) {
  let start = 0, end = dates.length
  while (start < end) {
    const middle = (start + end) >>> 1
    if (dates[middle].time < position) start = middle + 1
    else end = middle
  }
  return start
}

export function* daysInRange<T extends Dated>(dates: readonly T[], range: TimeRange) {
  for (let i = lowerBound(dates, range[0]); i < dates.length && dates[i].time <= range[1]; i++) {
    yield dates[i]
  }
}

export function nearestTradeDate(dates: readonly ObservedDay[], range: TimeRange, position: number) {
  const next = lowerBound(dates, Math.max(range[0], Math.min(range[1], position)))
  const before = dates[next - 1], after = dates[next]
  const validBefore = before && before.time >= range[0] && before.time <= range[1]
  const validAfter = after && after.time >= range[0] && after.time <= range[1]
  if (validBefore && (!validAfter || position - before.time <= after.time - position)) return before.date
  return validAfter ? after.date : undefined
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

type LineRun = { color: string; points: (Point | null)[] }
export function slotRuns(points: readonly (Point | null)[]): LineRun[] {
  const grouped = new Map<string, LineRun>()
  let active: LineRun | undefined
  let previous: Point | null = null
  for (const point of points) {
    if (previous && point) {
      const color = slotColor(previous.slot)
      if (active?.color === color) active.points.push(point)
      else {
        active = grouped.get(color)
        if (active) active.points.push(null, previous, point)
        else {
          active = { color, points: [previous, point] }
          grouped.set(color, active)
        }
      }
    } else active = undefined
    previous = point
  }
  return [...grouped.values()]
}

export function automaticYRange(dates: readonly ObservedDay[], metric: HistoryMetric, range: TimeRange): TimeRange {
  let min = Infinity
  let max = -Infinity
  for (const day of daysInRange(dates, range)) {
    for (const { point } of day.observations) {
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
