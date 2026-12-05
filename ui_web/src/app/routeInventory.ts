// Pure application identities and discovery metadata. No runtime/router imports.
export type NavigationIcon = 'overview' | 'data' | 'research' | 'backtesting' | 'instance' | 'roadmap'
export const workspaceAreas = {
  '/research/v2': { title: '研究 V2', icon: 'research' },
  '/data': { title: '日常数据', icon: 'data' },
  '/backtesting': { title: '回测', icon: 'backtesting' },
} as const
export type RouteMetadata = {
  path: string; title: string; area: keyof typeof workspaceAreas;
  icon: NavigationIcon; productionOnly?: boolean;
}
export const roadmapAlias = '/roadmap'
export type StrategyPath = `/roadmap/${string}`

export function strategyIdFromPath(path: string): string | undefined {
  return /^\/roadmap\/(strategy-[a-z][a-z0-9]*(?:-[a-z0-9]+)*)$/.exec(path)?.[1]
}

export const researchV2Path = '/research/v2'
export const futuresBasisStudyPath = '/research/v2/futures-basis'
export const annualizedBasisPath = '/research/v2/futures-basis/annualized-basis-distribution'
export const forwardReturnPath = '/research/v2/futures-basis/conditional-forward-return'
export const optionTradeReturnPath = '/research/v2/equity-index-options/trade-return'

export const workspaceRoutes = [
  { path: researchV2Path, title: '研究总览', area: researchV2Path, icon: 'overview', productionOnly: true },
  { path: futuresBasisStudyPath, title: 'Futures Basis', area: researchV2Path, icon: 'overview', productionOnly: true },
  { path: annualizedBasisPath, title: 'Annualized Basis Distribution', area: researchV2Path, icon: 'instance', productionOnly: true },
  { path: forwardReturnPath, title: 'Basis Conditional Forward Return & Attribution', area: researchV2Path, icon: 'instance', productionOnly: true },
  { path: optionTradeReturnPath, title: 'Option Trade Return', area: researchV2Path, icon: 'instance', productionOnly: true },
  { path: '/data', title: '数据总览', area: '/data', icon: 'overview' },
  { path: '/data/mo-option-chain', title: 'MO Option Chain', area: '/data', icon: 'instance' },
  { path: '/data/mo-premium-plane', title: 'MO Premium Plane', area: '/data', icon: 'instance' },
  { path: '/data/futures-calendar-spread', title: 'Futures Calendar Spread', area: '/data', icon: 'instance' },
  { path: '/backtesting', title: '回测总览', area: '/backtesting', icon: 'overview' },
  { path: '/backtesting/futures-roll-long', title: '期货展期做多回测', area: '/backtesting', icon: 'instance' },
] as const satisfies readonly RouteMetadata[]
type WorkspaceRoute = typeof workspaceRoutes[number]
export type FixedWorkspacePath = WorkspaceRoute['path']
export type StaticWorkspacePath = Exclude<WorkspaceRoute, { productionOnly: true }>['path']
export type WorkspacePath = FixedWorkspacePath | StrategyPath
export type WorkspaceDestination = WorkspacePath | typeof roadmapAlias
export type WorkspaceReferencePath = FixedWorkspacePath | typeof roadmapAlias
const paths = new Set<string>(workspaceRoutes.map(route => route.path))
export function isFixedWorkspacePath(path: string): path is FixedWorkspacePath { return paths.has(path) }

export function isStaticWorkspacePath(path: string): path is StaticWorkspacePath {
  return workspaceRoutes.some(route => route.path === path && !('productionOnly' in route && route.productionOnly))
}

export function isWorkspaceReferencePath(path: string): path is WorkspaceReferencePath {
  return path === roadmapAlias || isStaticWorkspacePath(path)
}
