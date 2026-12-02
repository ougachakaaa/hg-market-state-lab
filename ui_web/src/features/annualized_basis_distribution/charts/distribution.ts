import { intervalLabels } from '../../../shared/visualization/distributionAxes'
import type { Data } from 'plotly.js'
import type { BasisCombination, BasisResult } from '../api/annualizedBasis'

const colors = ['#60a5fa', '#fbbf24', '#34d399', '#f472b6', '#a78bfa', '#fb923c', '#2dd4bf']

export function combinationColor(id: string): string {
  const match = /^combination-(\d+)$/.exec(id)
  const index = match ? Number(match[1]) - 1 : Array.from(id).reduce((hash, character) => (hash * 31 + character.charCodeAt(0)) >>> 0, 0)
  return colors[index] ?? `hsl(${(index * 137.508) % 360} 75% 65%)`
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
