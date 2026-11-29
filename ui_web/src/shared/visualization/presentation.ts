import type { DateMark, Detail, VisualizationView } from './contractV2'
import { unitKind } from '../format/unit'

/** Frontend date-axis presentation modes; see ui_web/DATE_AXIS_PRESENTATION.md. */
export type DateAxisMode = 'trading' | 'calendar'
/** Research-surface default. The generic renderer still defaults to natural date spacing. */
export const DEFAULT_DATE_AXIS_MODE: DateAxisMode = 'trading'

/** Frontend options, never serialized into a producer View. */
export interface RenderOptions {
  missingValuesDisclosure?: { title: string; description: string }
  dateEventsDisclosure?: { description: string }
  ordinalDates?: readonly string[]
  axisGrid?: Record<string, { tick0: number; dtick: number; gridcolor: string; griddash: 'dash' | 'dot' }>
  axisTitles?: ReadonlyMap<string, string>
  barSeries?: ReadonlyMap<string, { name: string; color: string; opacity: number }>
  fixedLegend?: boolean
  categoryTickLimit?: number
  barGap?: number
  categoryLabels?: Record<string, ReadonlyMap<string, string>>
  pointDetails?: (mark: DateMark, unit: string) => Detail[]
}

export function ordinalTicks(dates: readonly string[], range: readonly number[] = [0, dates.length - 1]) {
  const first = Math.max(0, Math.ceil(range[0]))
  const last = Math.min(dates.length - 1, Math.floor(range[1]))
  const step = Math.max(1, Math.ceil((last - first + 1) / 8))
  const tickvals: number[] = []
  for (let i = first; i <= last; i += step) tickvals.push(i)
  return { tickmode: 'array' as const, tickvals, ticktext: tickvals.map(i => dates[i]) }
}

/** Plotly-only projection of the shared unit/display policy; never changes coordinates. */
export function plotlyAxisFormat(unit: string): { tickformat?: string; hoverformat?: string } {
  switch (unitKind(unit)) {
    case 'ratio': return { tickformat: '.1%', hoverformat: '.1%' }
    case 'count': return { tickformat: 'd', hoverformat: 'd' }
    case 'decimal': return { tickformat: '.2f', hoverformat: '.2f' }
    default: return {}
  }
}

/** Bind ordered display labels to exact category identities, without parsing them. */
export function categoryLabelOptions(view: VisualizationView, labels: readonly string[]): RenderOptions {
  if (view.version !== 1) return {}
  const categoryLabels: NonNullable<RenderOptions['categoryLabels']> = {}
  for (const axis of view.axes.filter(a => a.coordinate.kind === 'category')) {
    const categories = [...new Set(view.layers.filter(b => b[`${axis.orientation}_axis`] === axis.id)
      .flatMap(b => b.layer.data.map(m => String(m[axis.orientation as keyof typeof m]))))]
    if (categories.length !== labels.length) throw new Error('Category/display-label count mismatch')
    categoryLabels[axis.id] = new Map(categories.map((category, i) => [category, labels[i]]))
  }
  return { categoryLabels }
}
