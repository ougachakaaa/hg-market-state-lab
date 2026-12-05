import { Alert, Button, Card, Checkbox, Collapse, Flex, Input, InputNumber, Select, Typography } from 'antd'
import type { ReactNode } from 'react'
import type { OptionSchema, ResearchMetadata } from '../api/optionTradeReturn'
import {
  addGroup, moCrossingPreset, newCondition, parameterScale, removeGroup, shanghaiDate,
  type Bounds, type ConditionDraft, type GroupDraft, type ResearchDraft,
} from '../model/researchDraft'

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <Flex vertical gap={4} style={{ minWidth: 140 }}>
    <Typography.Text type="secondary">{label}</Typography.Text>{children}
  </Flex>
}

function RangeInput({ label, value, update, min, max, integer = false }: {
  label: string; value: Bounds; update: (value: Bounds) => void; min?: number; max?: number; integer?: boolean
}) {
  return <Field label={label}><Flex gap="small">
    <InputNumber<number> style={{ width: 94 }} aria-label={label + '下限'} value={value[0]} min={min} max={max}
      step={integer ? 1 : 0.1} onChange={lower => update([lower, value[1]])} />
    <InputNumber<number> style={{ width: 94 }} aria-label={label + '上限'} value={value[1]} min={min} max={max}
      step={integer ? 1 : 0.1} onChange={upper => update([value[0], upper])} />
  </Flex></Field>
}

const parameterLabels: Record<string, string> = {
  lookback_trading_days: '回看交易日', bounds: '历史收益范围', max_dte: '最大 DTE',
  target_dte: '目标 DTE（自然日）',
}

function ConditionEditor({ choices, value, update, label }: {
  choices: OptionSchema['ConditionDescription'][]; value: ConditionDraft; update: (condition: ConditionDraft) => void; label: string
}) {
  const condition = choices.find(item => item.id === value.id)
  return <Flex vertical gap="small">
    <Field label={label}><Select aria-label={label} value={value.id}
      options={choices.map(item => ({ value: item.id, label: item.name, title: item.description }))}
      onChange={id => {
        const selected = choices.find(item => item.id === id)
        if (selected) update(newCondition(selected))
      }} /></Field>
    {condition && <Typography.Text type="secondary">{condition.description}</Typography.Text>}
    <Flex wrap gap="middle">
      {condition?.parameters.map(parameter => {
        const current = value.parameters[parameter.name]
        const scale = parameterScale(parameter)
        const title = (parameterLabels[parameter.name] ?? parameter.name) + (scale === 100 ? '（%）' : '')
        const min = parameter.minimum == null ? undefined : parameter.minimum * scale
        const max = parameter.maximum == null ? undefined : parameter.maximum * scale
        const setValue = (next: number | Bounds | null) =>
          update({ ...value, parameters: { ...value.parameters, [parameter.name]: next } })
        return parameter.kind === 'number_range'
          ? <RangeInput key={parameter.name} label={title} value={Array.isArray(current) ? current : [null, null]}
            update={setValue} min={min} max={max} />
          : <Field key={parameter.name} label={title}><InputNumber<number> aria-label={title} aria-required={parameter.required}
            value={typeof current === 'number' ? current : null} min={min} max={max}
            step={parameter.kind === 'integer' ? 1 : 0.1} onChange={setValue} /></Field>
      })}
    </Flex>
  </Flex>
}

function GroupEditor({ group, metadata, update }: {
  group: GroupDraft; metadata: ResearchMetadata; update: (change: Partial<GroupDraft>) => void
}) {
  const entry = metadata.conditions.filter(item => item.position === 'entry')
  const exit = metadata.conditions.filter(item => item.position === 'exit')
  const priceOptions = (position: 'entry' | 'active_exit') => metadata.price_functions
    .filter(item => item.positions.includes(position))
    .map(item => ({ value: item.id, label: item.name, title: item.description }))
  return <Flex vertical gap="middle">
    <Flex wrap gap="middle">
      <Field label="研究组名称"><Input aria-label="研究组名称" value={group.name}
        onChange={event => update({ name: event.target.value })} /></Field>
      <Field label="Call / Put"><Select aria-label="Call / Put" value={group.call_put}
        options={metadata.call_put.map(value => ({ value }))} onChange={call_put => update({ call_put })} /></Field>
      <RangeInput label="DTE（自然日）" value={group.dte} min={0} integer update={dte => update({ dte })} />
      {!group.moneynessUnlimited && <RangeInput label="Moneyness（%）" value={group.moneyness}
        update={moneyness => update({ moneyness })} />}
    </Flex>
    <Typography.Text type="secondary">Moneyness 为正表示虚值，为负表示实值。</Typography.Text>
    <Checkbox checked={group.moneynessUnlimited}
      onChange={event => update({ moneynessUnlimited: event.target.checked })}>Moneyness 不限</Checkbox>
    <Checkbox checked={group.unlimited} onChange={event => update({ unlimited: event.target.checked })}>权利金成本不限</Checkbox>
    {!group.unlimited && <RangeInput label="权利金成本率（%）" value={group.premium} min={0} update={premium => update({ premium })} />}
    <Flex vertical gap="small">
      {group.entry.map((condition, index) => <Flex key={condition.key} gap="middle" align="start" wrap>
        <ConditionEditor choices={entry} value={condition} label={`附加入场条件 ${index + 1}`}
          update={value => update({ entry: group.entry.map(item => item.key === condition.key ? { ...value, key: condition.key } : item) })} />
        <Button onClick={() => update({ entry: group.entry.filter(item => item.key !== condition.key) })}>删除条件 {index + 1}</Button>
      </Flex>)}
      <Flex gap="small" align="center" wrap>
        <Button disabled={!entry.length || group.entry.length >= metadata.limits.max_entry_conditions}
          onClick={() => update({ entry: [...group.entry, { ...newCondition(entry[0]), key: crypto.randomUUID() }] })}>添加入场条件</Button>
        {group.entry.length > 0 && <Typography.Text type="secondary">附加条件须全部满足（AND）。</Typography.Text>}
      </Flex>
    </Flex>
    <ConditionEditor choices={exit} value={group.exit} label="退出条件" update={value => update({ exit: value })} />
    <Flex wrap gap="middle">
      <Field label="入场价格函数"><Select aria-label="入场价格函数" value={group.entry_price}
        options={priceOptions('entry')} onChange={entry_price => update({ entry_price })} /></Field>
      <Field label="主动退出价格函数"><Select aria-label="主动退出价格函数" value={group.active_exit_price}
        options={priceOptions('active_exit')} onChange={active_exit_price => update({ active_exit_price })} /></Field>
    </Flex>
    <Typography.Text type="secondary">
      {group.exit.id === 'AT_EXPIRY'
        ? '持有到期采用正式结算。主动退出价格配置仅在切换到主动退出规则后使用。'
        : '从入场日之后寻找首次有效退出信号。未触发时采用正式到期结算，观察截止日只限制可观察范围。'}
    </Typography.Text>
  </Flex>
}

const dates = [
  ['entry_start_date', '入场开始日'], ['entry_end_date', '入场结束日'], ['observation_end_date', '观察截止日'],
] as const

const limitLabels: Record<keyof ResearchMetadata['limits'], string> = {
  max_groups: '研究组', max_entry_conditions: '每组附加条件', max_option_records: '期权记录',
  max_candidate_checks: '候选检查', max_qualified_coordinates: '合格样本', default_detail_limit: '默认明细',
  max_detail_limit: '最大明细', max_http_body_bytes: '请求体字节', max_bins: '分箱数',
  max_moneyness_group_bins: '有样本的组与 Moneyness 区间组合',
}

export function ResearchEditor({ draft, metadata, update }: {
  draft: ResearchDraft; metadata: ResearchMetadata; update: (draft: ResearchDraft) => void
}) {
  const product = metadata.products.find(item => item.product_code === draft.product_code)
  const full = draft.groups.length >= metadata.limits.max_groups
  const canLoadPreset = metadata.limits.max_groups >= 2 && metadata.products.some(item => item.product_code === 'MO')
    && metadata.conditions.some(item => item.id === 'DTE_CROSS_BELOW' && item.position === 'entry')
  const groups = draft.groups.map((group, index) => ({ value: group.group_id, label: `组 ${index + 1} · ${group.name}` }))
  return <>
    <Card size="small" title="公共研究范围" extra={canLoadPreset &&
      <Button size="small" onClick={() => update(moCrossingPreset(draft, metadata))}>MO · DTE 30 Crossing</Button>}>
      <Flex vertical gap="small">
        <Flex wrap gap="middle">
          <Field label="产品"><Select aria-label="产品" value={draft.product_code}
            options={metadata.products.map(item => ({ value: item.product_code,
              label: item.settlement_readiness === 'verified' ? item.product_code : `${item.product_code} · 结算待验证` }))}
            onChange={product_code => update({ ...draft, product_code })} /></Field>
          {dates.map(([key, label]) => <Field key={key} label={label}>
            <Input type="date" aria-label={label} min={product?.listing_date} max={shanghaiDate()}
              value={draft[key]} onChange={event => update({ ...draft, [key]: event.target.value })} />
          </Field>)}
        </Flex>
        {product?.settlement_readiness === 'DATA_READINESS_NOT_VERIFIED' && <Alert type="warning" showIcon
          title={`${draft.product_code} 的正式到期结算仍待实证，相关样本可能出现覆盖缺口。`} />}
        <Typography.Text type="secondary">日频 · 买方 · 有效完成交易逐笔等权 · 费用前研究</Typography.Text>
        <Typography.Text type="secondary">同日收盘信号与收盘估值属于理想化假设。Open、High、Low 为假设性估值，日内极值无法保证成交。</Typography.Text>
        <Flex wrap gap="middle">
          <Field label="统计分组"><Select aria-label="统计分组" value={draft.groupByMoneyness ? 'moneyness' : 'none'}
            options={[{ value: 'none', label: '不分组' }, { value: 'moneyness', label: '按 Moneyness 分组' }]}
            onChange={value => update({ ...draft, groupByMoneyness: value === 'moneyness' })} /></Field>
          {draft.groupByMoneyness && <Field label="分组间距（百分点）"><InputNumber<number>
            aria-label="分组间距（百分点）" value={draft.binWidthPercent} step={0.1}
            onChange={binWidthPercent => update({ ...draft, binWidthPercent })} /></Field>}
        </Flex>
        <Collapse ghost items={[{ key: 'limits', label: '研究资源限制', children: <Flex wrap gap="middle">
          {Object.entries(limitLabels).map(([key, label]) =>
            <span key={key}>{label} {metadata.limits[key as keyof ResearchMetadata['limits']]}</span>)}
        </Flex> }]} />
      </Flex>
    </Card>
    <Flex justify="space-between" align="center" wrap gap="small">
      <Typography.Title level={2} style={{ margin: 0, fontSize: 18 }}>研究组</Typography.Title>
      <Flex gap="small" align="center"><Typography.Text type="secondary">{draft.groups.length} / {metadata.limits.max_groups} 组</Typography.Text>
        <Button onClick={() => update(addGroup(draft, metadata))} disabled={full}>添加研究组</Button></Flex>
    </Flex>
    <Flex wrap gap="middle" align="start">
      {draft.groups.map((group, index) => <Card key={group.group_id} size="small" style={{ flex: '1 1 425px', minWidth: 0 }}
        role="group" aria-label={`研究组 ${index + 1}`} title={`组 ${index + 1} · ${group.name || '未命名'}`}
        extra={<Flex wrap gap="small">
          <Button size="small" disabled={full} onClick={() => update(addGroup(draft, metadata, group))}>复制</Button>
          <Button size="small" disabled={draft.groups.length <= 1} onClick={() => update(removeGroup(draft, group.group_id))}>删除</Button>
        </Flex>}>
        <GroupEditor group={group} metadata={metadata}
          update={change => update({ ...draft, groups: draft.groups.map(item => item.group_id === group.group_id ? { ...item, ...change } : item) })} />
      </Card>)}
    </Flex>
    <Card size="small" title="配对比较（可选）">
      <Flex wrap gap="middle" align="end">
        <Field label="左组"><Select aria-label="左组" placeholder="选择左组" value={draft.left || undefined}
          options={groups.map(option => ({ ...option, disabled: option.value === draft.right }))}
          onChange={left => update({ ...draft, left })} /></Field>
        <Field label="右组"><Select aria-label="右组" placeholder="选择右组" value={draft.right || undefined}
          options={groups.map(option => ({ ...option, disabled: option.value === draft.left }))}
          onChange={right => update({ ...draft, right })} /></Field>
        <Button disabled={!draft.left && !draft.right} onClick={() => update({ ...draft, left: '', right: '' })}>清除配对</Button>
      </Flex>
      <Typography.Text type="secondary">配对收益差为右组减左组（Right − Left）。</Typography.Text>
    </Card>
  </>
}
