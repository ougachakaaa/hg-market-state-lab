import type { History } from '../api/validateHistory'

export type TimeRange = readonly [number, number]
export type HistoryMetric = 'annualized_spread_ratio' | 'signed_spread'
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

export function projectHistory(history: History) {
  const openDates = new Map<string, { index: number; range: number }>()
  let range = 0
  history.cffex_open_dates.forEach((date, index) => {
    while (date > history.calendar_covered_ranges[range].end_date) range++
    openDates.set(date, { index, range })
  })
  return history.series.map(({ contract_code, observations }) => {
    const points: (typeof observations[number] | null)[] = []
    let previous: { index: number; range: number } | undefined
    for (const observation of observations) {
      const current = openDates.get(observation.trade_date)!
      if (previous && (current.range !== previous.range || current.index !== previous.index + 1)) points.push(null)
      points.push(observation)
      previous = current
    }
    return { contractCode: contract_code, points }
  })
}
