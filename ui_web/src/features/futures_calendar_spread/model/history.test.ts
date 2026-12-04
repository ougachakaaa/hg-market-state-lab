import { expect, it } from 'vitest'
import { validateHistory } from '../api/validateHistory'
import { historyFixture } from '../testing/history'
import { assignContractColors, automaticYRange, clampViewport, dateIndex, historyRanges, manualYRange, nearestTradeDate, projectHistory, slotColors, slotRuns } from './history'

it('preserves one full contract identity across dates and breaks only at confirmed or unknown gaps', () => {
  const history = validateHistory(historyFixture(), 'IM', 'close')
  const [old, active] = projectHistory(history, 1)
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
  const index = dates.map(date => ({ date, time: Date.parse(date), observations: [] }))
  expect(nearestTradeDate(index, [day(14), day(18)], day(15))).toBe(dates[0])
  expect(nearestTradeDate(index, [day(15), day(18)], day(15))).toBe(dates[1])
  expect(nearestTradeDate(index, [day(15), day(15) + 100], day(15))).toBeUndefined()
})

it('rejects broken associations and permits a full calendar with partial market coverage', () => {
  const original = historyFixture()
  const { series, cffex_open_dates: open, calendar_covered_ranges: ranges } = original
  const invalid = [
    { ...original, product_code: 'IF' },
    { ...original, price_basis: 'settle' },
    { ...original, futures_price_field: 'high' },
    { ...original, index_price_field: 'low' },
    { ...original, contract_codes: [] },
    { ...original, contract_codes: [...original.contract_codes].reverse() },
    { ...original, contract_codes: [...original.contract_codes, original.contract_codes.at(-1)] },
    { ...original, series: [{ ...series[0], observations: [{ ...series[0].observations[0], slot: 'M2' }] }, series[1]] },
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
  for (const body of invalid) expect(() => validateHistory(body, 'IM', 'close')).toThrow()
  const fullCalendar = { ...original, calendar_covered_ranges: [original.read_window] }
  expect(validateHistory(fullCalendar, 'IM', 'close')).toBe(fullCalendar)
  const knownEmpty = { ...fullCalendar, coverage_status: 'complete', series: [], selectable_trade_dates: [] }
  expect(validateHistory(knownEmpty, 'IM', 'close')).toBe(knownEmpty)
})

it('filters both metrics at the inclusive DTE boundary and restores the original observations', () => {
  const history = historyFixture()
  const original = history.series[1].observations
  original[1].dte_days = 6
  original[2].dte_days = 7
  expect(projectHistory(history, 7)[1].points).toEqual([original[0], null, original[2], null, original[3]])
  expect(projectHistory(history, 11).every(curve => !curve.points.length)).toBe(true)
  expect(projectHistory(history, 1)[1].points).toEqual([original[0], original[1], null, original[2], null, original[3]])
})

it('derives finite auto padding from the visible filtered values, including singletons and extreme signs', () => {
  const history = historyFixture()
  const [, curve] = history.series
  curve.observations[0].signed_spread = -Number.MAX_VALUE
  curve.observations[1].signed_spread = Number.MAX_VALUE
  const day = Date.parse('2024-10-16')
  const projection = dateIndex(projectHistory(history, 1))
  expect(automaticYRange(projection, 'signed_spread', [day, day])).toEqual([-1, 1])
  expect(automaticYRange(projection, 'annualized_spread_ratio', [0, 1])).toEqual([-0.01, 0.01])
  const extreme = automaticYRange(projection, 'signed_spread', [0, day])
  expect(extreme).toEqual([-Number.MAX_VALUE, Number.MAX_VALUE])
  const nearZero = manualYRange('-25', '5', 'annualized_spread_ratio')
  expect(nearZero).toEqual([-0.25, 0.05])
  expect(manualYRange('-25', '5', 'signed_spread')).toEqual([-25, 5])
  for (const [lower, upper] of [['', '1'], ['1', '1'], ['10', '1'], ['NaN', '1'], ['-1', 'Infinity']]) {
    expect(manualYRange(lower, upper, 'annualized_spread_ratio')).toBeUndefined()
  }
})

it('colors adjacent contracts differently and retains existing allocations as snapshots change', () => {
  const codes = Array.from({ length: 10 }, (_, i) => `IM24${String(i + 1).padStart(2, '0')}.CFX`)
  const first = assignContractColors(codes)
  expect(assignContractColors(codes)).toEqual(first)
  expect(new Set(codes.slice(0, 8).map(code => first.get(code))).size).toBe(8)
  const expanded = assignContractColors(['IM2312.CFX', ...codes.slice(1)], first)
  expect(codes.every(code => expanded.get(code) === first.get(code))).toBe(true)
  expect(expanded.get('IM2312.CFX')).not.toBe(first.get(codes[0]))
})

it('joins Slot runs at shared endpoints with start-point colors and leaves isolated observations for markers', () => {
  const original = historyFixture().series[1].observations[0]
  const point = (day: number, slot: typeof original.slot) => ({ ...original, trade_date: `2024-10-${day}`, slot })
  const [a, b, c, d, e, f, isolated] = [
    point(11, 'M1'), point(12, 'M1'), point(13, 'M0'), point(14, null), point(15, 'Q1'), point(16, 'Q2'), point(18, 'Q1'),
  ]
  expect(slotRuns([a, b, c, d, e, f, null, isolated])).toEqual([
    { color: slotColors.M1, points: [a, b, c] },
    { color: slotColors.M0, points: [c, d] },
    { color: slotColors.unassigned, points: [d, e] },
    { color: slotColors.Q1, points: [e, f] },
  ])
})

it('keeps a panned or zoomed viewport within the result bounds', () => {
  expect(clampViewport([4, 9], [0, 10])).toEqual([4, 9])
  expect(clampViewport([-2, 4], [0, 10])).toEqual([0, 6])
  expect(clampViewport([9, 20], [0, 10])).toEqual([0, 10])
  expect(clampViewport([8, 12], [0, 10])).toEqual([6, 10])
})

it('packs disconnected same-color segments without bridging gaps', () => {
  const a = historyFixture().series[1].observations[0]
  const b = { ...a, trade_date: '2024-10-12', slot: 'M1' as const }
  const c = { ...a, trade_date: '2024-10-13' }
  const d = { ...a, trade_date: '2024-10-16' }
  const e = { ...a, trade_date: '2024-10-17' }
  expect(slotRuns([a, b, c, null, d, e])).toEqual([
    { color: slotColors.M0, points: [a, b, null, d, e] },
    { color: slotColors.M1, points: [b, c] },
  ])
})
