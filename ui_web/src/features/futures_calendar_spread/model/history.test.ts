import { expect, it } from 'vitest'
import { validateHistory } from '../api/validateHistory'
import { historyFixture } from '../testing/history'
import { historyRanges, nearestTradeDate, projectHistory } from './history'

it('preserves one full contract identity across dates and breaks only at confirmed or unknown gaps', () => {
  const history = validateHistory(historyFixture(), 'IM')
  const [old, active] = projectHistory(history)
  expect(old.points).toEqual(history.series[0].observations)
  const [fri, mon, wed, nextFri] = history.series[1].observations
  expect(active).toEqual({ contractCode: 'IM2412.CFX', points: [fri, mon, null, wed, null, nextFri] })
  expect(active.points[3]).toBe(wed)
})

it('defaults to a calendar year, handles Feb 29, and pads only the display of a single day', () => {
  const date = Date.parse
  expect(historyRanges(['2023-01-01', '2024-02-29']).initial).toEqual([date('2023-02-28'), date('2024-02-29')])
  expect(historyRanges(['2024-01-01', '2024-02-29']).initial).toEqual([date('2024-01-01'), date('2024-02-29')])
  const only = date('2024-02-29')
  expect(historyRanges(['2024-02-29']).initial).toEqual([only - 43_200_000, only + 43_200_000])
})

it('chooses the nearest visible date, preferring the earlier one when tied', () => {
  const dates = ['2024-10-14', '2024-10-16', '2024-10-18']
  const day = (n: number) => Date.UTC(2024, 9, n)
  expect(nearestTradeDate(dates, [day(14), day(18)], day(15))).toBe(dates[0])
  expect(nearestTradeDate(dates, [day(15), day(18)], day(15))).toBe(dates[1])
  expect(nearestTradeDate(dates, [day(15), day(15) + 100], day(15))).toBeUndefined()
})

it('rejects broken associations and permits a full calendar with partial market coverage', () => {
  const original = historyFixture()
  const { series, cffex_open_dates: open, calendar_covered_ranges: ranges } = original
  const invalid = [
    { ...original, product_code: 'IF' },
    { ...original, underlying_index_code: '000300.SH' },
    { ...original, read_window: { start_date: '2024-12-01', end_date: '2024-10-11' } },
    { ...original, calendar_covered_ranges: [ranges[0], { ...ranges[1], start_date: '2024-10-17' }] },
    { ...original, cffex_open_dates: [...open.slice(0, 5), '2024-10-17', ...open.slice(5)] },
    { ...original, cffex_open_dates: [...open, open.at(-1)] },
    { ...original, coverage_status: 'complete' },
    { ...original, selectable_trade_dates: open },
    { ...original, series: [series[1], series[1]] },
    { ...original, series: [{ ...series[0], contract_code: 'IH2312.CFX' }, series[1]] },
    ...[0, 1.2].map(dte_days => ({ ...original, series: [{ ...series[0], observations: [{ ...series[0].observations[0], dte_days }] }, series[1]] })),
    { ...original, series: [series[0], { ...series[1], observations: [...series[1].observations].reverse() }] },
    { ...original, series: [{ ...series[0], observations: [{ ...series[0].observations[0], signed_spread: Infinity }] }, series[1]] },
  ]
  for (const body of invalid) expect(() => validateHistory(body, 'IM')).toThrow()
  const fullCalendar = { ...original, calendar_covered_ranges: [original.read_window] }
  expect(validateHistory(fullCalendar, 'IM')).toBe(fullCalendar)
  const knownEmpty = { ...fullCalendar, coverage_status: 'complete', series: [], selectable_trade_dates: [] }
  expect(validateHistory(knownEmpty, 'IM')).toBe(knownEmpty)
})
