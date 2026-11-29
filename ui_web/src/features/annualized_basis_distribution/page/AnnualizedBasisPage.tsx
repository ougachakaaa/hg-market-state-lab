import { DeleteOutlined, PlusOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Checkbox, Flex, Input, Select, Table, Typography } from 'antd'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  executeBasis,
  type BasisError,
  type BasisRequest,
  type BasisResult,
} from '../api/annualizedBasis'
import { BasisResults, CoverageDetails } from './BasisResults'
import { combinationColor } from './histogram'

type DraftCombination = {
  id: string
  name: string
  start_date: string
  end_date: string
  min_dte: string
  max_dte: string
}
type Draft = Omit<BasisRequest, 'bin_width_pp' | 'combinations'> & {
  width: string
  combinations: DraftCombination[]
}

const bounds = [
  { field: 'start_date', title: '开始日期', type: 'date' },
  { field: 'end_date', title: '结束日期', type: 'date' },
  { field: 'min_dte', title: '最小 DTE', type: 'number' },
  { field: 'max_dte', title: '最大 DTE', type: 'number' },
] as const

const priceLabels: Record<BasisRequest['price_type'], string> = {
  open: 'Open', high: 'High', low: 'Low', close: 'Close', settle: 'Settle',
}

function newCombination(sequence: number): DraftCombination {
  return {
    id: `combination-${sequence}`, name: `组合 ${sequence}`,
    start_date: '', end_date: '', min_dte: '4', max_dte: '',
  }
}

function toRequest(draft: Draft): BasisRequest | null {
  const width = Number(draft.width)
  if (!Number.isFinite(width) || width <= 0 || !draft.combinations.length) return null
  const parseBound = (value: string) => value === '' ? null : Number(value)
  const combinations = draft.combinations.map(item => ({
    id: item.id, name: item.name,
    start_date: item.start_date || null, end_date: item.end_date || null,
    min_dte: parseBound(item.min_dte), max_dte: parseBound(item.max_dte),
  }))
  if (combinations.some(item => !item.name || [item.min_dte, item.max_dte].some(
    value => value !== null && (!Number.isSafeInteger(value) || value < 0),
  ))) return null
  return { product: draft.product, price_type: draft.price_type, bin_width_pp: width, combinations }
}

const errorTitles: Record<BasisError['kind'], string> = {
  invalid_request: '筛选参数无效',
  invalid_bin_width: '分箱宽度无效',
  coverage_insufficient: '历史行情覆盖不足',
  upstream_unavailable: '行情数据服务不可用',
  execution_busy: '已有研究正在执行',
  internal_error: '研究执行失败',
}
const networkError: BasisError = {
  kind: 'internal_error', detail: '与本地研究服务的连接中断，请重试。', param: null, coverage: null,
}

export default function AnnualizedBasisPage() {
  const [draft, setDraft] = useState<Draft>({
    product: 'IM', price_type: 'close', width: '1', combinations: [newCombination(1)],
  })
  const [hidden, setHidden] = useState<Set<string>>(() => new Set())
  const [submitted, setSubmitted] = useState<{ request: BasisRequest; result: BasisResult }>()
  const [failed, setFailed] = useState<{ request: BasisRequest; error: BasisError }>()
  const [pending, setPending] = useState(false)
  const sequence = useRef(1)
  const inFlight = useRef<AbortController | null>(null)
  useEffect(() => () => inFlight.current?.abort(), [])

  const request = toRequest(draft)
  const edited = submitted && JSON.stringify(submitted.request) !== JSON.stringify(request)
  function edit(id: string, field: keyof Omit<DraftCombination, 'id'>, value: string) {
    setDraft(previous => ({
      ...previous, combinations: previous.combinations.map(item => item.id === id ? { ...item, [field]: value } : item),
    }))
  }

  async function run(payload: BasisRequest) {
    if (inFlight.current) return
    const controller = new AbortController()
    inFlight.current = controller
    setPending(true)
    setFailed(undefined)
    try {
      const response = await executeBasis(payload, controller.signal)
      if (controller.signal.aborted) return
      if (response.result) setSubmitted({ request: payload, result: response.result })
      else setFailed({ request: payload, error: response.error })
    } catch {
      if (!controller.signal.aborted) setFailed({ request: payload, error: networkError })
    } finally {
      if (inFlight.current === controller) inFlight.current = null
      if (!controller.signal.aborted) setPending(false)
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (request) void run(request)
  }

  return <Flex vertical gap="large">
    <header>
      <Typography.Title level={1} style={{ margin: 0, fontSize: 24 }}>Annualized Basis Distribution</Typography.Title>
      <Typography.Text type="secondary">比较真实股指期货合约日的年化基差分布。基差率不代表已实现投资收益率。</Typography.Text>
    </header>

    <Card title="研究参数" size="small">
      <form onSubmit={submit}>
        <Flex vertical gap="middle">
          <Flex gap="middle" wrap align="end">
            <Flex vertical gap="small">
              <label htmlFor="basis-product">品种</label>
              <Select id="basis-product" aria-label="品种" value={draft.product} style={{ width: 110 }}
                options={(['IF', 'IH', 'IC', 'IM'] as const).map(value => ({ value, label: value }))}
                onChange={product => setDraft(previous => ({ ...previous, product }))} />
            </Flex>
            <Flex vertical gap="small">
              <label htmlFor="basis-price">价格口径</label>
              <Select id="basis-price" aria-label="价格口径" value={draft.price_type} style={{ width: 120 }}
                options={(Object.keys(priceLabels) as BasisRequest['price_type'][]).map(value => ({ value, label: priceLabels[value] }))}
                onChange={price_type => setDraft(previous => ({ ...previous, price_type }))} />
            </Flex>
            <Flex vertical gap="small">
              <label htmlFor="basis-width">分箱宽度（百分点）</label>
              <Input id="basis-width" aria-label="分箱宽度（百分点）" type="number" step="any" value={draft.width} style={{ width: 150 }}
                onChange={event => setDraft(previous => ({ ...previous, width: event.target.value }))} />
            </Flex>
          </Flex>
          <Table<DraftCombination> size="small" rowKey="id" pagination={false}
            dataSource={draft.combinations} scroll={{ x: 780 }}
            locale={{ emptyText: '请添加至少一个筛选组合。' }}
            columns={[
              {
                title: '组合名称', width: 190,
                render: (_, item, index) => <Flex gap="small" align="center">
                  <span aria-hidden style={{ color: combinationColor(item.id) }}>●</span>
                  <Input size="small" aria-label={`组合名称 ${index + 1}`} value={item.name}
                    onChange={event => edit(item.id, 'name', event.target.value)} />
                </Flex>,
              },
              ...bounds.map(({ field, title, type }) => ({
                title, width: type === 'date' ? 145 : 92,
                render: (_: unknown, item: DraftCombination, index: number) =>
                  <Input size="small" aria-label={`${title} ${index + 1}`}
                    type={type === 'date' ? 'text' : type} placeholder={type === 'date' ? 'YYYY-MM-DD' : undefined}
                    min={type === 'number' ? 0 : undefined} step={type === 'number' ? 1 : undefined}
                    value={item[field]} onChange={event => edit(item.id, field, event.target.value)} />,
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
                  aria-label={`删除组合 ${index + 1}`} onClick={() => setDraft(previous => ({
                    ...previous, combinations: previous.combinations.filter(combination => combination.id !== item.id),
                  }))} />,
              },
            ]} />
          <Typography.Text type="secondary">日期留空时使用品种上市日至北京时间昨日。DTE 留空表示该端不限。</Typography.Text>
          {!request && draft.combinations.length > 0 && <Typography.Text type="danger">
            请填写组合名称和正数箱宽。DTE 必须为非负整数或留空。
          </Typography.Text>}
          <Flex justify="space-between" align="center" gap="small" wrap>
            <Button icon={<PlusOutlined aria-hidden="true" />} onClick={() => {
              const item = newCombination(++sequence.current)
              setDraft(previous => ({ ...previous, combinations: [...previous.combinations, item] }))
            }}>添加组合</Button>
            <Button type="primary" htmlType="submit" aria-label="执行研究" loading={pending} disabled={!request || pending}>执行研究</Button>
          </Flex>
        </Flex>
      </form>
    </Card>
    {pending && <Alert type="info" showIcon role="status" title="研究正在执行，首次查询可能需要补齐历史行情。" />}
    {failed && <Alert type="error" showIcon
      title={errorTitles[failed.error.kind] ?? '研究请求失败'}
      description={<Flex vertical gap="small">
        <span>{failed.error.detail}</span>
        {failed.error.coverage && <CoverageDetails coverage={failed.error.coverage} />}
      </Flex>}
      action={<Button size="small" disabled={pending} onClick={() => void run(failed.request)}>重试此请求</Button>} />}
    {submitted && <BasisResults result={submitted.result} hidden={hidden} edited={Boolean(edited)} />}
  </Flex>
}
