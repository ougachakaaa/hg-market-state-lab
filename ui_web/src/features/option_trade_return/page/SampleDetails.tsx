import { Button, Card, Flex, InputNumber, Segmented, Select, Table, Tag, Typography, type TableColumnsType } from 'antd'
import { useState } from 'react'
import { formatDecimal, formatInteger, formatPercent } from '../../../shared/format/number'
import type { OptionSchema, ResearchResult } from '../api/optionTradeReturn'
import type { GroupIdentities } from '../model/resultPresentation'
import { GroupLabel } from './GroupLabel'

type Trade = OptionSchema['GroupTrade']
type Diagnostic = OptionSchema['GroupDiagnostic']
type Fact = OptionSchema['FactReference']
type Trace = OptionSchema['TraceBody']
const missing = '—'

function FactList({ facts }: { facts: [string, Fact | null | undefined][] }) {
  return <Flex vertical gap={4}>
    {facts.map(([label, fact], index) => <Typography.Text key={index}>
      {label} · {fact
        ? `${fact.dataset} / ${fact.view} v${fact.export_schema_version} / ${fact.instrument} / ${fact.date} / ${fact.field}`
        : '无已交付来源'}
    </Typography.Text>)}
  </Flex>
}

function TradeFacts({ trade }: { trade: Trade }) {
  const entry = trade.entry
  const exit = trade.exit_price
  return <Flex vertical gap="small">
    <Typography.Text>入场估值 · {entry.price.basis} · {entry.price.known_at}</Typography.Text>
    {exit && <Typography.Text>退出估值 · {exit.basis} · {exit.known_at}{exit.problem && ` · ${exit.problem}`}</Typography.Text>}
    <FactList facts={[
      ['入场价格', entry.price.fact], ['入场成交量', entry.volume_fact], ['标的参考价', entry.underlying_fact],
      ...entry.condition_facts.map((fact, index): [string, Fact] => [`条件事实 ${index + 1}`, fact]),
      ...(exit ? [['退出价格', exit.fact] as [string, Fact | null]] : []),
      ...(trade.exit_volume_fact ? [['退出成交量', trade.exit_volume_fact] as [string, Fact]] : []),
    ]} />
  </Flex>
}

const columns: TableColumnsType<Trade> = [
  { title: '入场日期', render: (_, trade) => trade.entry.coordinate.entry_date },
  { title: '合约代码', render: (_, trade) => trade.entry.coordinate.contract_code },
  { title: '方向', render: (_, trade) => trade.entry.call_put },
  { title: 'Strike', render: (_, trade) => formatDecimal(trade.entry.strike) },
  { title: 'Expiry', render: (_, trade) => trade.entry.expiry },
  { title: 'DTE', render: (_, trade) => formatInteger(trade.entry.dte) },
  { title: 'Moneyness', render: (_, trade) => formatPercent(trade.entry.moneyness) },
  { title: '入场价格', render: (_, trade) => formatDecimal(trade.entry.price.value) },
  { title: '入场口径', render: (_, trade) => trade.entry.price.basis },
  { title: '退出日期', render: (_, trade) => trade.exit_date ?? missing },
  { title: '退出价格 / 结算', render: (_, trade) => formatDecimal(trade.exit_price?.value) },
  { title: '退出口径', render: (_, trade) => trade.exit_price?.basis ?? missing },
  { title: '退出原因', render: (_, trade) => trade.exit_reason ?? missing },
  { title: '盈亏点数', render: (_, trade) => formatDecimal(trade.returns?.pnl_points) },
  { title: '名义收益率', render: (_, trade) => formatPercent(trade.returns?.notional_return) },
  { title: '权利金收益率', render: (_, trade) => formatPercent(trade.returns?.premium_return) },
  { title: '状态', render: (_, trade) => <Tag>{trade.status === 'completed' ? '完成' : trade.status === 'unfinished' ? '未完成' : '失败'}</Tag> },
]

const diagnosticColumns: TableColumnsType<Diagnostic> = [
  { title: '阶段', dataIndex: 'stage' }, { title: '原因', dataIndex: 'reason' },
  { title: '日期', dataIndex: 'date' },
  { title: '合约代码', render: (_, item) => item.contract_code ?? missing },
  { title: '条件 ID', render: (_, item) => item.condition_id ?? missing },
  { title: '数据来源', render: (_, item) => item.fact ? <FactList facts={[[item.fact.field, item.fact]]} /> : missing },
]

export function SampleDetails({ result, identities, limits, busy, runTrace }: {
  result: ResearchResult; identities: GroupIdentities; limits: OptionSchema['ResourceLimits']
  busy: boolean; runTrace: (trace: Trace) => void
}) {
  const [selection, setSelection] = useState(result.request.trace?.group_id)
  const [kind, setKind] = useState<Trace['kind']>(result.request.trace?.kind ?? 'trades')
  const [limit, setLimit] = useState<number | null>(limits.default_detail_limit)
  const group = result.groups.find(item => item.group_id === selection) ?? result.groups[0]
  if (!group) return null
  const page = group[kind]
  const limitValid = limit !== null && Number.isSafeInteger(limit) && limit >= 1 && limit <= limits.max_detail_limit
  function request(offset: number) {
    if (limitValid && group) runTrace({ group_id: group.group_id, kind, offset, limit })
  }
  return <Card size="small" title="原始交易样本与诊断">
    <Flex vertical gap="small">
      <Flex wrap gap="middle">
        <Select aria-label="样本研究组" value={group.group_id} style={{ minWidth: 190 }} onChange={setSelection}
          options={result.groups.map(item => ({ value: item.group_id, label: <GroupLabel identity={identities.get(item.group_id)} /> }))} />
        <Segmented<Trace['kind']> aria-label="明细类型" value={kind} onChange={setKind}
          options={[{ value: 'trades', label: '交易样本' }, { value: 'diagnostics', label: '诊断明细' }]} />
      </Flex>
      <Typography.Text>总量 {page.total} · 已交付 {page.delivered} · Offset {page.offset} · Limit {page.limit} · {page.truncated ? '已截取' : '未截取'}</Typography.Text>
      <Typography.Text type="secondary">明细限制仅用于核查。获取更多明细会按已执行配置重新计算，并显示新的执行结果。</Typography.Text>
      {kind === 'trades'
        ? <Table key={result.execution_id + '/' + group.group_id} size="small" pagination={false} columns={columns} dataSource={group.trades.items}
          rowKey={trade => trade.entry.coordinate.entry_date + '/' + trade.entry.coordinate.contract_code}
          scroll={{ x: 'max-content' }} locale={{ emptyText: '当前页无交易样本' }}
          expandable={{ expandedRowRender: trade => <TradeFacts trade={trade} />,
            expandIcon: ({ expanded, onExpand, record }) => <Button size="small"
              onClick={event => onExpand(record, event)}>{expanded ? '收起来源' : '查看来源'}</Button> }} />
        : <Table size="small" pagination={false} columns={diagnosticColumns}
          dataSource={group.diagnostics.items.map((item, index) => ({ ...item, key: page.offset + index }))}
          scroll={{ x: 'max-content' }} locale={{ emptyText: '当前页无诊断明细' }} />}
      <Flex wrap gap="small" align="center">
        <Typography.Text>重新计算页大小</Typography.Text>
        <InputNumber<number> aria-label="重新计算页大小" min={1} max={limits.max_detail_limit} value={limit} onChange={setLimit} />
        <Button disabled={busy || !limitValid || page.offset === 0}
          onClick={() => request(Math.max(0, page.offset - (limit ?? 1)))}>重新计算上一页</Button>
        <Button disabled={busy || !limitValid || page.total === 0} onClick={() => request(0)}>重新计算首页</Button>
        <Button disabled={busy || !limitValid || page.offset + page.delivered >= page.total || !page.delivered}
          onClick={() => request(page.offset + page.delivered)}>重新计算并获取更多明细</Button>
      </Flex>
    </Flex>
  </Card>
}
