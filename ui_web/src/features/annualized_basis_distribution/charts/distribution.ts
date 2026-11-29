import type { Data } from 'plotly.js'
import type { BasisCombination, BasisResult } from '../api/annualizedBasis'

const colors = ['#60a5fa', '#fbbf24', '#34d399', '#f472b6', '#a78bfa', '#fb923c', '#2dd4bf']

export function combinationColor(id: string): string {
  const match = /^combination-(\d+)$/.exec(id)
  const index = match ? Number(match[1]) - 1 : Array.from(id).reduce((hash, character) => (hash * 31 + character.charCodeAt(0)) >>> 0, 0)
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

export type NumericRange = [number, number]

export function defaultRange(domain: readonly number[]): NumericRange {
  if (!domain.length) return [-1, 1]
  const first = domain[0], last = domain[domain.length - 1]
  const pad = (last / 50 - first / 50) || Math.max(Math.abs(first), Math.abs(last)) / 50 || Number.MIN_VALUE
  return [first >= 0 ? -pad : first, last <= 0 ? pad : last]
}

export function majorTicks(range: NumericRange, width: number) {
  const [left, right] = range
  const spanStep = right / 10 - left / 10
  const precision = Math.max(1, Math.ceil(-Math.log10(spanStep * 100)) + 1)
  function label(value: number) {
    if (value === 0) return '0%'
    const percent = value * 100
    if (Number.isFinite(percent) && Math.abs(percent) < 1e10 && precision <= 8) {
      return percent.toFixed(precision).replace(/(\.\d*?[1-9])0+$|\.0+$/, '$1') + '%'
    }
    const significant = Math.max(3, Math.min(17, Math.ceil(Math.log10(Math.abs(value)) - Math.log10(spanStep)) + 2))
    const [mantissa, exponent] = value.toExponential(significant - 1).split('e')
    return `${mantissa}e${Number(exponent) + 2}%`
  }
  const candidates = Array.from({ length: 11 }, (_, i) => i === 0 ? left : i === 10 ? right
    : left * ((10 - i) / 10) + right * (i / 10))
  if (left <= 0 && right >= 0 && !candidates.includes(0)) candidates.push(0)

  const extent = right / 2 - left / 2
  const center = left / 2 + right / 2
  const placed: { value: number; text: string; from: number; to: number }[] = []
  for (const value of [...new Set(candidates)].sort((a, b) => a === 0 ? -1 : b === 0 ? 1 : a - b)) {
    const text = label(value)
    const x = ((value / 2 - center / 2) / extent + 0.5) * width
    const half = text.length * 3.5 + 4
    const from = x - half, to = x + half
    if (placed.every(tick => from >= tick.to || to <= tick.from)) placed.push({ value, text, from, to })
  }
  placed.sort((a, b) => a.value - b.value)
  return { tickvals: placed.map(tick => tick.value), ticktext: placed.map(tick => tick.text) }
}

export function distributionTraces(result: BasisResult, visible: BasisCombination[]): Data[] {
  if (result.chart_mode === 'histogram') {
    const labels = intervalLabels(result.histogram_edges)
    const low = result.histogram_edges.slice(0, -1)
    const high = result.histogram_edges.slice(1)
    const x = low.map((left, index) => left + (high[index] - left) / 2)
    const width = low.map((left, index) => high[index] - left)
    return visible.flatMap(group => group.histogram ? [{
      type: 'bar', uid: group.id, name: group.name, x, width,
      y: group.histogram.map(bin => bin.frequency),
      customdata: group.histogram.map((bin, index) => [group.id, index, labels[index], bin.count]),
      hovertemplate: '%{customdata[2]}<br>相对频率 %{y:.2%}<br>样本 %{customdata[3]}',
      marker: { color: combinationColor(group.id) }, opacity: 0.58,
    }] : [])
  }
  return visible.flatMap(group => group.kde_density ? [{
    type: 'scatter', mode: 'lines', uid: group.id, name: group.name,
    x: [...result.kde_grid], y: [...group.kde_density],
    hovertemplate: '年化基差率 %{x:.2%}<br>概率密度 %{y:.5g}',
    line: { color: combinationColor(group.id) },
  }] : [])
}
