import { Button, Collapse, Flex, Select, Table, Typography } from 'antd'
import { useMemo, useState } from 'react'
import type { BasisObservation, BasisReference, BasisResult } from '../api/annualizedBasis'

type Filter = 'all' | BasisReference['selection']
export type BinSelection = { id: string; bin: number }

const selectionLabels: Record<Filter, string> = {
  all: '全部样本', retained: '有效样本', lower_excluded: '左尾排除', upper_excluded: '右尾排除',
}
const pageSize = 25
const observationColumns = [
  { title: '合约', dataIndex: 'contract_code' }, { title: '标的指数', dataIndex: 'underlying_index_code' },
  { title: '交易日期', dataIndex: 'trade_date' }, { title: '最后交易日', dataIndex: 'delist_date' },
  { title: 'DTE（自然日）', dataIndex: 'dte' }, { title: '期货价格（点）', dataIndex: 'futures_price' },
  { title: '指数参考价格（点）', dataIndex: 'index_reference_price' }, { title: '基差（点）', dataIndex: 'basis' },
  { title: '基差率（比率）', dataIndex: 'basis_rate' },
  { title: '年化基差率（比率）', dataIndex: 'annualized_basis_rate' },
]

export function SampleExplorer({ result, bin, clearBin, open, setOpen }: {
  result: BasisResult; bin?: BinSelection; clearBin: () => void; open: boolean; setOpen: (open: boolean) => void
}) {
  const [groupId, setGroupId] = useState(result.combinations[0].id)
  const [filter, setFilter] = useState<Filter>('all')
  const [descending, setDescending] = useState(false)
  const [page, setPage] = useState(1)

  const group = result.combinations.find(item => item.id === (bin?.id ?? groupId)) ?? result.combinations[0]
  const activeFilter = bin ? 'retained' : filter
  const rows = useMemo(() => !open ? [] : group.sample_references
    .filter(ref => (activeFilter === 'all' || ref.selection === activeFilter) && (!bin || ref.bin_index === bin.bin))
    .map(ref => ({ ...ref, rate: result.observations[ref.observation_index].annualized_basis_rate }))
    .sort((a, b) => (a.rate === b.rate ? a.observation_index - b.observation_index
      : (a.rate < b.rate ? -1 : 1) * (descending ? -1 : 1))),
  [open, group, result.observations, activeFilter, bin, descending])

  const [previousBin, setPreviousBin] = useState(bin)
  if (previousBin !== bin) {
    setPreviousBin(bin)
    setPage(1)
    if (bin) {
      setGroupId(bin.id)
      setFilter('retained')
    }
  }

  function locate(maximum: boolean) {
    clearBin()
    setFilter('retained')
    setDescending(maximum)
    setPage(1)
  }

  return <section aria-label="已提交样本明细"><Collapse size="small" activeKey={open ? ['samples'] : []} onChange={keys => setOpen(keys.includes('samples'))}
    items={[{ key: 'samples', label: '样本明细', children: <Flex vertical gap="small">
      <Flex gap="small" wrap align="center">
        <Select aria-label="明细组合" value={group.id} style={{ minWidth: 140 }}
          options={result.combinations.map(item => ({ value: item.id, label: item.name }))}
          onChange={id => { clearBin(); setGroupId(id); setPage(1) }} />
        <Select aria-label="样本筛选" value={activeFilter} style={{ minWidth: 125 }}
          options={Object.entries(selectionLabels).map(([value, label]) => ({ value: value as Filter, label }))}
          onChange={value => { clearBin(); setFilter(value); setPage(1) }} />
        <Select aria-label="年化基差排序" value={descending ? 'desc' : 'asc'} style={{ minWidth: 150 }}
          options={[{ value: 'asc', label: '年化基差升序' }, { value: 'desc', label: '年化基差降序' }]}
          onChange={value => { setDescending(value === 'desc'); setPage(1) }} />
        <Button disabled={!group.sample_count} onClick={() => locate(false)}>定位最小值</Button>
        <Button disabled={!group.sample_count} onClick={() => locate(true)}>定位最大值</Button>
      </Flex>
      {bin && <Flex align="center" gap="small">
        <Typography.Text>分箱 {bin.bin + 1}</Typography.Text>
        <Button size="small" onClick={clearBin}>清除分箱筛选</Button>
      </Flex>}
      <Typography.Text aria-live="polite">匹配 {rows.length} 条样本</Typography.Text>
      <Table<BasisObservation & BasisReference> size="small" rowKey="observation_index" scroll={{ x: 1260 }}
        pagination={false} locale={{ emptyText: '没有匹配样本' }}
        dataSource={rows.slice((page - 1) * pageSize, page * pageSize)
          .map(ref => ({ ...result.observations[ref.observation_index], ...ref }))}
        columns={[
          ...observationColumns,
          { title: '样本状态', render: (_, row) => selectionLabels[row.selection] },
        ]} />
      {rows.length > pageSize && <Flex gap="small" align="center" justify="end">
        <Button size="small" disabled={page <= 1} onClick={() => setPage(page - 1)}>上一页</Button>
        <Typography.Text>第 {page} / {Math.ceil(rows.length / pageSize)} 页</Typography.Text>
        <Button size="small" disabled={page * pageSize >= rows.length} onClick={() => setPage(page + 1)}>下一页</Button>
      </Flex>}
    </Flex> }]} /></section>
}
