import { DeleteOutlined, PlusOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Checkbox, Flex, Input, Select, Spin, Table, Typography } from 'antd'
import { useRef, useState, type ReactNode } from 'react'
import type { BasisError, BasisMetadata } from '../api/annualizedBasis'
import { combinationColor } from '../charts/distribution'
import { useBasisResearch } from '../hooks/useBasisResearch'
import { fieldKey, listingDate, newCombination, type DraftCombination } from '../model/draft'
import { BasisResults, CoverageDetails } from './BasisResults'

const bounds = [
  { field: 'start_date', title: '开始日期', type: 'date' },
  { field: 'end_date', title: '结束日期', type: 'date' },
  { field: 'min_dte', title: '最小 DTE', type: 'number' },
  { field: 'max_dte', title: '最大 DTE', type: 'number' },
] as const

const priceLabels: Record<BasisMetadata['price_types'][number], string> = {
  open: 'Open', high: 'High', low: 'Low', close: 'Close', settle: 'Settle',
}
const modeLabels = { histogram: 'Histogram', kde: 'KDE' }
const errorTitles: Record<BasisError['kind'], string> = {
  invalid_request: '筛选参数无效', invalid_bin_width: '分箱宽度无效',
  coverage_insufficient: '历史行情覆盖不足', upstream_unavailable: '行情数据服务不可用',
  resource_limit_exceeded: '样本数量超出限制', calculation_failed: '分布计算失败',
  execution_busy: '已有研究正在执行', internal_error: '研究执行失败',
}
const stageLabels = { calendar: 'CFFEX 交易日历', futures: '期货日线', index: '指数日线' }

function FieldFeedback({ id, error, hint }: { id: string; error?: string; hint?: string }) {
  if (!error && !hint) return null
  return <Typography.Text id={id} type={error ? 'danger' : 'secondary'}>{error ?? hint}</Typography.Text>
}

export default function AnnualizedBasisPage() {
  const { metadata, metadataError, refreshMetadata, draft, setDraft, request, errors,
    submitted, edited, failed, pending, run } = useBasisResearch()
  const [hidden, setHidden] = useState<Set<string>>(() => new Set())
  const sequence = useRef(1)
  const matchesFailure = failed && JSON.stringify(failed.request) === JSON.stringify(request)
  const fieldError = (field: string, id?: string) => errors[fieldKey(field, id)] ?? (
    matchesFailure && failed.error.param === field && failed.error.combination_id === (id ?? null)
      ? failed.error.detail : undefined
  )

  function edit(id: string, field: keyof Omit<DraftCombination, 'id'>, value: string | null) {
    setDraft(previous => previous && ({
      ...previous, combinations: previous.combinations.map(item => item.id === id ? { ...item, [field]: value } : item),
    }))
  }

  let form: ReactNode = null
  if (metadata && draft) {
    const chartParam = draft.chart_mode === 'histogram'
      ? { field: 'bin_width_pp', label: '分箱宽度（百分点）' } as const
      : { field: 'bandwidth_pp', label: '带宽（百分点）' } as const
    const listed = listingDate(metadata, draft.product)
    const datePreview = { start_date: listed, end_date: metadata.previous_cffex_trading_day ?? '' }
    const matchingCoverage = submitted?.result.product === draft.product && submitted.result.price_type === draft.price_type
      ? submitted.result.combinations : []
    form = <form noValidate onSubmit={event => { event.preventDefault(); if (request) void run(request) }}>
      <Flex vertical gap="middle">
        <Flex gap="middle" wrap align="start">
          <Flex vertical gap="small">
            <label htmlFor="basis-product">品种</label>
            <Select id="basis-product" aria-label="品种" value={draft.product} style={{ width: 100 }}
              options={metadata.products.map(({ product }) => ({ value: product, label: product }))}
              onChange={product => setDraft(previous => previous && ({ ...previous, product }))} />
            <FieldFeedback id="basis-product-error" error={fieldError('product')} />
          </Flex>
          <Flex vertical gap="small">
            <label htmlFor="basis-price">价格口径</label>
            <Select id="basis-price" aria-label="价格口径" value={draft.price_type} style={{ width: 106 }}
              options={metadata.price_types.map(value => ({ value, label: priceLabels[value] }))}
              onChange={price_type => setDraft(previous => previous && ({ ...previous, price_type }))} />
            <FieldFeedback id="basis-price-error" error={fieldError('price_type')} />
          </Flex>
          <Flex vertical gap="small">
            <label htmlFor="basis-mode">图表模式</label>
            <Select id="basis-mode" aria-label="图表模式" value={draft.chart_mode} style={{ width: 120 }}
              options={metadata.constraints.chart_modes.map(value => ({ value, label: modeLabels[value] }))}
              onChange={chart_mode => setDraft(previous => previous && ({ ...previous, chart_mode }))} />
            <FieldFeedback id="basis-mode-error" error={fieldError('chart_mode')} />
          </Flex>
          {[chartParam, { field: 'lower_tail_exclusion_pct', label: '左尾排除（%）' },
            { field: 'upper_tail_exclusion_pct', label: '右尾排除（%）' }] .map(({ field, label }) => {
            const key = field as typeof chartParam.field | 'lower_tail_exclusion_pct' | 'upper_tail_exclusion_pct'
            const error = fieldError(key)
            return <Flex vertical gap="small" key={key} style={{ width: 158 }}>
              <label htmlFor={key}>{label}</label>
              <Input id={key} aria-label={label} aria-invalid={Boolean(error)} aria-describedby={error ? key + '-error' : undefined}
                type="number" step="any" status={error ? 'error' : undefined} value={draft[key]}
                onChange={event => setDraft(previous => previous && ({ ...previous, [key]: event.target.value }))} />
              <FieldFeedback id={key + '-error'} error={error} />
            </Flex>
          })}
        </Flex>
        <Table<DraftCombination> size="small" rowKey="id" pagination={false}
          dataSource={draft.combinations} scroll={{ x: 840 }} locale={{ emptyText: '请添加至少一个筛选组合。' }}
          columns={[
            {
              title: '组合名称', width: 180, render: (_, item, index) => {
                const error = fieldError('name', item.id) ?? fieldError('id', item.id)
                return <Flex vertical gap={2}>
                  <Flex gap="small" align="center">
                    <span aria-hidden style={{ color: combinationColor(item.id) }}>●</span>
                    <Input size="small" aria-label={`组合名称 ${index + 1}`} value={item.name}
                      status={error ? 'error' : undefined} aria-invalid={Boolean(error)}
                      aria-describedby={error ? item.id + '-name' : undefined}
                      onChange={event => edit(item.id, 'name', event.target.value)} />
                  </Flex>
                  <FieldFeedback id={item.id + '-name'} error={error} />
                </Flex>
              },
            },
            ...bounds.map(({ field, title, type }) => ({
              title, width: type === 'date' ? 160 : 118,
              render: (_: unknown, item: DraftCombination, index: number) => {
                const error = fieldError(field, item.id)
                const preview = type === 'date' ? item[field] ?? datePreview[field] : item[field]
                const matches = matchingCoverage.find(group => group.id === item.id
                  && group.effective_window.start_date === (item.start_date ?? datePreview.start_date)
                  && group.effective_window.end_date === (item.end_date ?? datePreview.end_date))
                const observed = matches?.observed_dte_range
                const exceeds = type === 'number' && observed && Number(item[field]) > observed.max
                const unavailable = field === 'end_date' && item.end_date === null && !datePreview.end_date
                const hint = type === 'date' && item[field] === null
                  ? unavailable ? (metadata.calendar_status === 'upstream_unavailable' ? '默认日历不可用' : '默认日历覆盖不足') : '默认日期'
                  : exceeds ? `超出上次观测范围（${observed.min}–${observed.max}），可执行。`
                  : field === 'max_dte' && observed ? `上次观测 ${observed.min}–${observed.max}` : undefined
                const feedbackId = item.id + '-' + field
                return <Flex vertical gap={2}>
                  <Input size="small" aria-label={`${title} ${index + 1}`}
                    type={type === 'date' ? 'text' : type} placeholder={type === 'date' ? 'YYYY-MM-DD' : '不限'}
                    status={error ? 'error' : undefined} aria-invalid={Boolean(error)}
                    aria-describedby={error || hint ? feedbackId : undefined}
                    value={preview} onChange={event => {
                      const value = event.target.value
                      edit(item.id, field, type === 'date' && value === '' ? null : value)
                    }} />
                  <FieldFeedback id={feedbackId} error={error} hint={hint} />
                </Flex>
              },
            })),
            {
              title: '显示', width: 62,
              render: (_, item, index) => <Checkbox aria-label={`显示组合 ${index + 1}`} checked={!hidden.has(item.id)}
                onChange={({ target: { checked } }) => setHidden(previous => {
                  const next = new Set(previous)
                  if (checked) next.delete(item.id)
                  else next.add(item.id)
                  return next
                })} />,
            },
            {
              title: '删除', width: 62,
              render: (_, item, index) => <Button type="text" size="small" icon={<DeleteOutlined aria-hidden="true" />}
                aria-label={`删除组合 ${index + 1}`} onClick={() => setDraft(previous => previous && ({
                  ...previous, combinations: previous.combinations.filter(combination => combination.id !== item.id),
                }))} />,
            },
          ]} />
        {!datePreview.end_date && <Typography.Text type="secondary">可手动填写结束日期，或执行研究尝试补齐 CFFEX 日历。</Typography.Text>}
        <FieldFeedback id="basis-combinations-error" error={fieldError('combinations')} />
        <Flex justify="space-between" align="center" gap="small" wrap>
          <Button icon={<PlusOutlined aria-hidden="true" />} disabled={draft.combinations.length >= metadata.constraints.max_combinations}
            onClick={() => {
              const item = newCombination(++sequence.current, metadata.defaults)
              setDraft(previous => previous && ({ ...previous, combinations: [...previous.combinations, item] }))
            }}>添加组合</Button>
          <Button type="primary" htmlType="submit" aria-label="执行研究" loading={pending} disabled={!request || pending}>执行研究</Button>
        </Flex>
      </Flex>
    </form>
  }

  return <Flex vertical gap="large">
    <header>
      <Typography.Title level={1} style={{ margin: 0, fontSize: 24 }}>Annualized Basis Distribution</Typography.Title>
      <Typography.Text type="secondary">比较真实股指期货合约日的年化基差分布。基差率不代表已实现投资收益率。</Typography.Text>
    </header>
    <Card title="研究参数" size="small">
      {metadataError && <Alert type="warning" showIcon title="无法刷新研究参数"
        action={<Button size="small" onClick={() => void refreshMetadata()}>重试读取参数</Button>} />}
      {form ?? (!metadataError && <Spin aria-label="读取研究参数" />)}
    </Card>
    {pending && <Alert type="info" showIcon role="status" title="研究正在执行，可能需要补齐交易日历或历史行情。" />}
    {failed && <Alert type="error" showIcon role="alert"
      title={failed.error.stage === 'calendar' && failed.error.kind === 'coverage_insufficient'
        ? '交易日历覆盖不足' : errorTitles[failed.error.kind] ?? '研究请求失败'}
      description={<Flex vertical gap="small">
        <span>{failed.error.stage ? `${stageLabels[failed.error.stage]} · ` : ''}{failed.error.detail}</span>
        {failed.error.coverage && <CoverageDetails coverage={failed.error.coverage} />}
      </Flex>}
      action={<Button size="small" disabled={pending} onClick={() => void run(failed.request)}>重试此请求</Button>} />}
    {submitted && <BasisResults key={submitted.revision} result={submitted.result} hidden={hidden}
      edited={edited} defaultDateChanged={submitted.defaultDateChanged} />}
  </Flex>
}
