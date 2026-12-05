import { BEIJING_TIME_ZONE } from '../../../shared/format/time'
import type { OptionSchema, ResearchMetadata, ResearchRequest } from '../api/optionTradeReturn'

export type Bounds = [number | null, number | null]
type ParameterValue = number | Bounds | null
export type ConditionDraft = { id: string; parameters: Record<string, ParameterValue> }
type GroupDefinition = OptionSchema['ResearchGroupBody']
export type GroupDraft = Pick<GroupDefinition, 'group_id' | 'name' | 'call_put' | 'entry_price' | 'active_exit_price'> & {
  dte: Bounds
  moneyness: Bounds
  moneynessUnlimited: boolean
  premium: Bounds
  unlimited: boolean
  entry: (ConditionDraft & { key: string })[]
  exit: ConditionDraft
}
export type ResearchDraft = Pick<ResearchRequest, 'product_code' | 'entry_start_date' | 'entry_end_date' | 'observation_end_date'> & {
  groups: GroupDraft[]
  left: string
  right: string
  groupByMoneyness: boolean
  binWidthPercent: number | null
}

export function shanghaiDate(now = new Date()) {
  const parts = new Intl.DateTimeFormat('en', { timeZone: BEIJING_TIME_ZONE,
    year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(now)
  return ['year', 'month', 'day'].map(type => parts.find(part => part.type === type)?.value).join('-')
}

export function newGroup(metadata: ResearchMetadata): GroupDraft {
  return {
    group_id: crypto.randomUUID(), name: '研究组', call_put: metadata.call_put[0],
    dte: [15, 30], moneyness: [0, 3], moneynessUnlimited: false, premium: [0, null], unlimited: true, entry: [],
    exit: { id: metadata.default_exit_condition, parameters: {} },
    entry_price: metadata.default_entry_price, active_exit_price: metadata.default_active_exit_price,
  }
}

type Direction = GroupDraft['call_put']
export type QuickDirection = Direction | 'both'

const crossing = 'DTE_CROSS_BELOW'
const expiry = 'AT_EXPIRY'
const directions = ['CALL', 'PUT'] as const
const presetId = (side: Direction) => `crossing-${side.toLowerCase()}`
const presetName = (side: Direction, target: number | null) => `${side} · DTE ${target ?? '—'} Crossing`

export function crossingTarget(metadata: ResearchMetadata) {
  return metadata.conditions.find(item => item.id === crossing && item.position === 'entry')
    ?.parameters.find(parameter => parameter.name === 'target_dte' && parameter.kind === 'integer')
}

function crossingGroup(call_put: Direction, target: number | null): GroupDraft {
  return {
    group_id: presetId(call_put), call_put, name: presetName(call_put, target),
    dte: [1, target], moneyness: [0, 3], moneynessUnlimited: true, premium: [0, null], unlimited: true,
    entry: [{ id: crossing, parameters: { target_dte: target }, key: crossing }],
    exit: { id: expiry, parameters: {} }, entry_price: 'CLOSE', active_exit_price: 'CLOSE',
  }
}

export function initialDraft(metadata: ResearchMetadata, today = shanghaiDate()): ResearchDraft {
  const product = metadata.products.find(item => item.product_code === 'MO')
  if (!product || !crossingTarget(metadata) || metadata.limits.max_entry_conditions < 1) {
    throw new Error('当前研究 Metadata 缺少 MO DTE Crossing 默认配置所需的能力。')
  }
  const draft: ResearchDraft = {
    product_code: product.product_code, entry_start_date: product.listing_date, entry_end_date: today,
    observation_end_date: today, groups: directions.map(side => crossingGroup(side, 30)),
    groupByMoneyness: true, binWidthPercent: 1, left: '', right: '',
  }
  researchRequest(draft, metadata, today)
  return draft
}

export function quickConfiguration(draft: ResearchDraft, today = shanghaiDate()) {
  const firstTarget = draft.groups[0]?.entry[0]?.parameters.target_dte
  const target = typeof firstTarget === 'number' ? firstTarget : null
  if (!draft.groupByMoneyness || draft.left || draft.right || draft.observation_end_date !== today
    || !draft.groups.length || draft.groups.length > 2
    || new Set(draft.groups.map(group => group.call_put)).size !== draft.groups.length
    || draft.groups.some(group => {
      const condition = group.entry[0]
      return group.group_id !== presetId(group.call_put) || group.name !== presetName(group.call_put, target)
        || group.dte[0] !== 1 || group.dte[1] !== target
        || group.entry.length !== 1 || condition?.id !== crossing || condition.parameters.target_dte !== target
        || !group.moneynessUnlimited || !group.unlimited || group.exit.id !== expiry
        || group.entry_price !== 'CLOSE' || group.active_exit_price !== 'CLOSE'
    })) return undefined
  const direction: QuickDirection = draft.groups.length === 2 ? 'both' : draft.groups[0].call_put
  return { target, direction }
}

export function changeTarget(draft: ResearchDraft, target: number | null): ResearchDraft {
  return {
    ...draft,
    groups: draft.groups.map(group => ({
      ...group, name: presetName(group.call_put, target), dte: [1, target],
      entry: group.entry.map(condition => ({ ...condition, parameters: { ...condition.parameters, target_dte: target } })),
    })),
  }
}

export function changeDirection(draft: ResearchDraft, direction: QuickDirection, target: number | null): ResearchDraft {
  return {
    ...draft,
    groups: (direction === 'both' ? directions : [direction]).map(side =>
      draft.groups.find(group => group.call_put === side) ?? crossingGroup(side, target)),
  }
}

export function fullHistory(draft: ResearchDraft, listingDate: string, today = shanghaiDate()): ResearchDraft {
  return { ...draft, entry_start_date: listingDate, entry_end_date: today, observation_end_date: today }
}

export function addGroup(draft: ResearchDraft, metadata: ResearchMetadata, source?: GroupDraft): ResearchDraft {
  if (draft.groups.length >= metadata.limits.max_groups) return draft
  const group = source ? { ...structuredClone(source), group_id: crypto.randomUUID() } : newGroup(metadata)
  return { ...draft, groups: [...draft.groups, group] }
}

export function removeGroup(draft: ResearchDraft, id: string): ResearchDraft {
  if (draft.groups.length <= 1) return draft
  return {
    ...draft, groups: draft.groups.filter(group => group.group_id !== id),
    left: draft.left === id ? '' : draft.left, right: draft.right === id ? '' : draft.right,
  }
}

export function newCondition(description: OptionSchema['ConditionDescription']): ConditionDraft {
  return {
    id: description.id,
    parameters: Object.fromEntries(description.parameters.map(parameter =>
      [parameter.name, parameter.kind === 'number_range' ? [null, null] : null])),
  }
}

export function parameterScale(parameter: OptionSchema['ParameterDescription']) {
  return parameter.unit === 'ratio' || parameter.unit === 'decimal_ratio' ? 100 : 1
}

function numberValue(value: unknown, label: string, minimum = -Infinity, maximum = Infinity, integer = false): number {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < minimum || value > maximum
    || (integer && !Number.isSafeInteger(value))) {
    throw new Error(`${label}须填写${integer ? '整数' : '数值'}${Number.isFinite(minimum) ? `，最小 ${minimum}` : ''}${Number.isFinite(maximum) ? `，最大 ${maximum}` : ''}。`)
  }
  return value
}

function rangeValue(value: Bounds, label: string, minimum?: number, maximum?: number, integer = false): [number, number] {
  const lower = numberValue(value[0], `${label}下限`, minimum, maximum, integer)
  const upper = numberValue(value[1], `${label}上限`, minimum, maximum, integer)
  if (lower > upper) throw new Error(`${label}下限须小于或等于上限。`)
  return [lower, upper]
}

function ratio([lower, upper]: [number, number]): [number, number] {
  return [lower / 100, upper / 100]
}

function conditionParameters(condition: ConditionDraft, position: 'entry' | 'exit', metadata: ResearchMetadata) {
  const descriptor = metadata.conditions.find(item => item.id === condition.id && item.position === position)
  if (!descriptor) throw new Error(`条件不可用（${condition.id}）。`)
  const values: Record<string, number | [number, number]> = {}
  for (const parameter of descriptor.parameters) {
    const value = condition.parameters[parameter.name]
    if (value == null && !parameter.required) continue
    const scale = parameterScale(parameter)
    const minimum = (parameter.minimum ?? -Infinity) * scale
    const maximum = (parameter.maximum ?? Infinity) * scale
    const label = `${descriptor.name} / ${parameter.name}`
    if (parameter.kind === 'number_range') {
      const bounds = rangeValue(Array.isArray(value) ? value : [null, null], label, minimum, maximum)
      values[parameter.name] = scale === 100 ? ratio(bounds) : bounds
    } else {
      values[parameter.name] = numberValue(value, label, minimum, maximum, parameter.kind === 'integer') / scale
    }
  }
  return values
}

function entryCondition(condition: ConditionDraft, metadata: ResearchMetadata): OptionSchema['EntryBody'] {
  const parameters = conditionParameters(condition, 'entry', metadata)
  if (condition.id === 'DTE_CROSS_BELOW' && typeof parameters.target_dte === 'number') {
    return { id: condition.id, parameters: { target_dte: parameters.target_dte } }
  }
  const { lookback_trading_days, bounds } = parameters
  if (condition.id !== 'UNDERLYING_RETURN_RANGE' || typeof lookback_trading_days !== 'number' || !Array.isArray(bounds)) {
    throw new Error(`当前工作台无法提交附加条件 ${condition.id}。`)
  }
  return { id: condition.id, parameters: { lookback_trading_days, bounds } }
}

function exitCondition(condition: ConditionDraft, metadata: ResearchMetadata): OptionSchema['ExitBody'] {
  const parameters = conditionParameters(condition, 'exit', metadata)
  if (condition.id === 'AT_EXPIRY') return { id: condition.id }
  if (condition.id === 'DTE_AT_MOST' && typeof parameters.max_dte === 'number') {
    return { id: condition.id, parameters: { max_dte: parameters.max_dte } }
  }
  throw new Error(`当前工作台无法提交退出条件 ${condition.id}。`)
}

function groupRequest(group: GroupDraft, metadata: ResearchMetadata): GroupDefinition {
  if (!group.name.trim()) throw new Error('请填写研究组名称。')
  if (group.entry.length > metadata.limits.max_entry_conditions) throw new Error('超过附加条件数量上限。')
  if (!metadata.call_put.includes(group.call_put)
    || !metadata.price_functions.some(item => item.id === group.entry_price && item.positions.includes('entry'))
    || !metadata.price_functions.some(item => item.id === group.active_exit_price && item.positions.includes('active_exit'))) {
    throw new Error('方向或价格函数不可用。')
  }
  return {
    group_id: group.group_id, name: group.name.trim(), call_put: group.call_put,
    dte_range: rangeValue(group.dte, 'DTE', 0, undefined, true),
    moneyness_range: group.moneynessUnlimited ? 'UNLIMITED' : ratio(rangeValue(group.moneyness, 'Moneyness')),
    premium_cost_range: group.unlimited ? 'UNLIMITED' : ratio(rangeValue(group.premium, '权利金成本率', 0)),
    entry_conditions: group.entry.map(condition => entryCondition(condition, metadata)),
    exit_condition: exitCondition(group.exit, metadata),
    entry_price: group.entry_price, active_exit_price: group.active_exit_price,
  }
}

export function researchRequest(draft: ResearchDraft, metadata: ResearchMetadata, today = shanghaiDate()): ResearchRequest {
  const { groups, left, right, groupByMoneyness, binWidthPercent, ...scope } = draft
  const product = metadata.products.find(item => item.product_code === scope.product_code)
  const dates = [scope.entry_start_date, scope.entry_end_date, scope.observation_end_date]
  if (dates.some(date => !/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isFinite(Date.parse(date))
    || new Date(date).toISOString().slice(0, 10) !== date)) throw new Error('请填写三个有效日期。')
  const [start, end, observation] = dates
  if (!product || start < product.listing_date || start > end || end > observation || observation > today) {
    throw new Error('日期须满足品种上市日 ≤ 入场开始 ≤ 入场结束 ≤ 观察截止 ≤ 上海当前日。')
  }
  if (groups.length < 1 || groups.length > metadata.limits.max_groups) throw new Error('研究组数量超出允许范围。')
  if ((left || right) && (!groups.some(group => group.group_id === left)
    || !groups.some(group => group.group_id === right) || left === right)) throw new Error('请选择两个不同的配对研究组。')
  const binWidth = groupByMoneyness ? numberValue(binWidthPercent, 'Moneyness 分组间距') / 100 : null
  if (binWidth !== null && binWidth <= 0) throw new Error('Moneyness 分组间距须为正数。')
  return {
    ...scope,
    groups: groups.map((group, index) => {
      try { return groupRequest(group, metadata) }
      catch (failure) { throw new Error(`组 ${index + 1} ${group.name}：${(failure as Error).message}`) }
    }),
    ...(left && right ? { comparison: { left_group_id: left, right_group_id: right } } : {}),
    ...(binWidth === null ? {} : { grouping: { dimension: 'entry_moneyness', bin_width: binWidth } }),
  }
}
