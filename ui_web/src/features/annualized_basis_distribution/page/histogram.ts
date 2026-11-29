import type { ChartViewContract, RenderOptions } from '../../../shared/visualization'
import type { BasisCombination, BasisResult } from '../api/annualizedBasis'

const colors = ['#60a5fa', '#fbbf24', '#34d399', '#f472b6', '#a78bfa', '#fb923c', '#2dd4bf']

export function combinationColor(id: string): string {
  const index = Number(id.slice('combination-'.length)) - 1
  return colors[index] ?? `hsl(${(index * 137.508) % 360} 75% 65%)`
}

function distinct(labels: string[]): boolean {
  return labels.every((label, index) => index === 0 || labels[index - 1] !== label)
}

export function intervalLabels(edges: number[]): string[] {
  const percent = edges.map(edge => edge * 100)
  let labels: string[] = []
  if (percent.every(value => Number.isFinite(value) && Math.abs(value) < 1e21)) {
    for (let precision = 1; precision <= 20; precision++) {
      labels = percent.map(value => {
        const fixed = value.toFixed(precision)
        return Number(fixed) === 0 ? (0).toFixed(precision) : fixed
      })
      if (distinct(labels)) break
    }
  }
  if (!labels.length || !distinct(labels)) {
    for (let precision = 1; precision <= 16; precision++) {
      labels = edges.map(value => {
        if (value === 0) return '0.0'
        const [mantissa, exponent] = value.toExponential(precision).split('e')
        return `${mantissa}e${Number(exponent) + 2}`
      })
      if (distinct(labels)) break
    }
  }
  return labels.slice(0, -1).map((left, index) =>
    `[${left}%, ${labels[index + 1]}%${index === labels.length - 2 ? ']' : ')'}`)
}

export function histogramView(result: BasisResult, visible: BasisCombination[]) {
  const x = { kind: 'category', unit: 'category' } as const
  const y = { kind: 'number', unit: result.rate_unit } as const
  const ids = result.histogram_edges.slice(0, -1).map((_, index) => `bin-${index}`)
  const labels = intervalLabels(result.histogram_edges)
  const view: ChartViewContract = {
    version: 1,
    axes: [{ id: 'rate', orientation: 'x', coordinate: x }, { id: 'frequency', orientation: 'y', coordinate: y }],
    layers: visible.flatMap(combination => combination.histogram ? [{
      id: combination.id, x_axis: 'rate', y_axis: 'frequency',
      layer: {
        version: 1, type: 'bar', x, y,
        data: combination.histogram.map((bin, index) => ({ x: ids[index], y: bin.frequency })),
      },
    }] : []),
    presentation: { show_legend: true },
    layout: { title: '' },
  }
  const options: RenderOptions = {
    axisTitles: new Map([['rate', '年化基差率'], ['frequency', '相对频率']]),
    categoryLabels: { rate: new Map(ids.map((id, index) => [id, labels[index]])) },
    barSeries: new Map(visible.map(({ id, name }) => [id, { name, color: combinationColor(id), opacity: 0.57 }])),
    fixedLegend: true,
    categoryTickLimit: 7,
    barGap: 0,
  }
  return { view, options }
}
