import { Alert, Card, Collapse, Flex, Table, Tag, Typography } from 'antd'
import type { OptionSchema, ResearchMetadata, ResearchResult } from '../api/optionTradeReturn'
import { formatBeijingTime } from '../../../shared/format/time'
import { Distribution } from '../charts/Distribution'
import { MoneynessReturns } from '../charts/MoneynessReturns'
import { SampleDetails } from './SampleDetails'
import { GroupLabel } from './GroupLabel'
import {
  comparisonRows, metricLabels, seconds, statuses, summaryCell, summaryFields, type GroupIdentities,
} from '../model/resultPresentation'

type Coverage = OptionSchema['SourceCoverage'][]

export function SourceCoverage({ exports }: { exports: Coverage }) {
  return <Table size="small" pagination={false} scroll={{ x: 'max-content' }}
    dataSource={exports.map((row, key) => ({ ...row, key }))} locale={{ emptyText: '无来源覆盖记录' }}
    columns={[
      { title: 'Dataset / view', render: (_, row) => `${row.dataset} / ${row.view} v${row.export_schema_version}` },
      { title: '范围', render: (_, row) => row.scope.join(', ') },
      { title: '窗口', render: (_, row) => `${row.start_date} → ${row.end_date}` },
      { title: '覆盖', render: (_, row) => row.complete == null ? '未知' : row.complete ? '完整' : '不完整' },
      { title: '成功 / 请求', render: (_, row) => `${row.successful_units ?? '—'} / ${row.requested_units ?? '—'}` },
      { title: '缺失 / 待处理 / 失败', render: (_, row) =>
        `${row.missing_units ?? '—'} / ${row.pending_units ?? '—'} / ${row.failed_units ?? '—'}` },
    ]} />
}

function SummaryTable({ metrics }: { metrics: OptionSchema['MetricAnalysis'][] }) {
  return <Table size="small" pagination={false} rowKey="metric" scroll={{ x: 'max-content' }} dataSource={metrics}
    locale={{ emptyText: '暂无有效统计' }}
    columns={[
      { title: '指标', render: (_, row) => metricLabels[row.metric] },
      ...summaryFields.map(([title, field]) => ({ title,
        render: (_: unknown, row: OptionSchema['MetricAnalysis']) => summaryCell(row, field) })),
    ]} />
}

const timingLabels: Record<keyof ResearchResult['timings'], string> = {
  preparation_seconds: '数据准备', screening_seconds: '准入筛选', exit_matching_seconds: '退出匹配',
  returns_seconds: '收益计算', analysis_seconds: '统计分析',
}

export function ResearchResults({ result, identities, metadata, busy, runTrace }: {
  result: ResearchResult; identities: GroupIdentities; metadata: ResearchMetadata; busy: boolean
  runTrace: (trace: OptionSchema['TraceBody']) => void
}) {
  const scope = result.request
  const comparison = result.comparison
  return <Flex vertical gap="middle">
    <Card size="small" title="最新研究结果">
      <Flex vertical gap="small">
        <Typography.Text strong>{scope.product_code} · 入场 {scope.entry_start_date} → {scope.entry_end_date} · 观察截止 {scope.observation_end_date} · {result.groups.length} 组</Typography.Text>
        <Typography.Text>执行时间 {formatBeijingTime(result.execution_started_at)} · Execution ID <code>{result.execution_id}</code></Typography.Text>
        <Flex wrap gap="middle">
          {Object.entries(timingLabels).map(([key, label]) => <span key={key}>
            {label} {seconds(result.timings[key as keyof ResearchResult['timings']])}
          </span>)}
        </Flex>
        <Flex wrap gap="middle">
          {result.groups.map(group => <Flex gap="small" align="center" key={group.group_id}>
            <GroupLabel identity={identities.get(group.group_id)} />
            <Tag color={statuses[group.status].color}>{statuses[group.status].label}</Tag>
            <span>完成 {group.accounting?.completed ?? '—'} / 合格 {group.accounting?.qualified ?? '—'}</span>
          </Flex>)}
        </Flex>
        {result.groups.map(group => {
          const name = identities.get(group.group_id)?.label
          if (group.status === 'failed') return <Alert key={group.group_id} showIcon type="error"
            title={`${name} · 研究组失败`} description={[group.failure?.kind, group.failure?.detail, group.failure?.param, group.failure?.stage].filter(Boolean).join(' · ')} />
          if (group.status === 'partial') return <Alert key={group.group_id} showIcon type="warning"
            title={`${name} · 覆盖不完整`} description={`统计仅覆盖已验证的完成交易，实际分母 ${group.analysis?.sample_count ?? '不适用'}。`} />
          if (group.status === 'empty') return <Alert key={group.group_id} type="info"
            title={`${name} · 无合格样本`} description={`已知候选 ${group.accounting?.known_candidates ?? '—'}，排除 ${group.accounting?.entry_excluded ?? '—'}。具体原因见覆盖与诊断。`} />
          return null
        })}
        {result.groups.some(group => !!group.accounting?.unfinished) && <Alert type="info" showIcon
          title="本次研究包含未完成交易" description="截至观察日尚未到期且没有触发有效退出。此类样本单独计数，收益统计使用已完成的有效交易。" />}
        <Collapse ghost items={[
          { key: 'definitions', label: '已执行配置', children: result.groups.map(group => <div key={group.group_id}>
            <GroupLabel identity={identities.get(group.group_id)} />
            <pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{group.effective_group
              ? JSON.stringify(group.effective_group, null, 2) : '无有效组定义'}</pre>
          </div>) },
          { key: 'assumptions', label: '研究假设与数据来源', children: <>
            <ul>{result.assumptions.map(text => <li key={text}>{text}</li>)}</ul>
            <SourceCoverage exports={result.exports} />
          </> },
          { key: 'coverage', label: '组覆盖与诊断计数', children: <Collapse items={result.groups.map(group => ({
            key: group.group_id, label: <GroupLabel identity={identities.get(group.group_id)} />, children: <Flex vertical gap="small">
              <Typography.Text>已验证入场日 {group.proven_entry_dates.length} · 已证明空挂牌日 {group.empty_entry_dates.length} · 未知入场日 {group.unknown_entry_dates.length}</Typography.Text>
              {group.unknown_entry_dates.length > 0 && <Typography.Text>未知日期 · {group.unknown_entry_dates.join(', ')}</Typography.Text>}
              {group.empty_entry_dates.length > 0 && <Typography.Text>已证明空挂牌日 · {group.empty_entry_dates.join(', ')}</Typography.Text>}
              <Typography.Text>排除原因 · {group.accounting?.exclusion_reasons.map(([reason, count]) => `${reason} ${count}`).join(' · ') || '无记录'}</Typography.Text>
              <Typography.Text>诊断计数 · {group.diagnostic_counts.map(item => `${item.stage} / ${item.reason} ${item.count}`).join(' · ') || '无记录'}</Typography.Text>
              <Table size="small" pagination={{ pageSize: 10, hideOnSinglePage: true }}
                dataSource={group.coverage.map((row, key) => ({ ...row, key }))} scroll={{ x: 'max-content' }}
                columns={[
                  { title: 'Dataset', dataIndex: 'dataset' }, { title: '范围', dataIndex: 'scope' },
                  { title: '日期', dataIndex: 'date' }, { title: '状态', dataIndex: 'status' },
                ]} />
            </Flex>,
          }))} /> },
        ]} />
      </Flex>
    </Card>
    {scope.grouping && <MoneynessReturns key={result.execution_id} groups={result.groups} identities={identities} />}
    <Distribution groups={result.groups} identities={identities} kind="return" />
    <Card size="small" title="描述性统计比较">
      <Table size="small" pagination={false} scroll={{ x: 'max-content' }} rowKey="label" dataSource={comparisonRows}
        columns={[
          { title: '指标', dataIndex: 'label' },
          ...result.groups.map(group => ({
            key: group.group_id, title: <GroupLabel identity={identities.get(group.group_id)} />,
            render: (_: unknown, row: typeof comparisonRows[number]) => row.render(group),
          })),
        ]} />
      <Collapse ghost items={[{ key: 'summary', label: '总体标准差与分位数', children: <Collapse
        items={result.groups.map(group => ({
          key: group.group_id, label: <GroupLabel identity={identities.get(group.group_id)} />,
          children: <SummaryTable metrics={group.analysis?.metrics ?? []} />,
        }))} /> }]} />
    </Card>
    <Distribution groups={result.groups} identities={identities} kind="attribute" />
    {comparison && <Card size="small" title="配对比较 · 右组减左组（Right − Left）">
      <Flex vertical gap="small">
        <Flex wrap gap="middle">
          <span>左组 <GroupLabel identity={identities.get(comparison.comparison.left_group_id)} /> · 完成 {comparison.left_completed}</span>
          <span>右组 <GroupLabel identity={identities.get(comparison.comparison.right_group_id)} /> · 完成 {comparison.right_completed}</span>
          <span>共同有效样本 {comparison.common_completed}</span>
          <span>{comparison.interpretation === 'exit_condition' ? '退出条件对照' : '整体研究定义比较'}</span>
          <Tag color={comparison.incomplete_coverage ? 'warning' : 'success'}>{comparison.incomplete_coverage ? '覆盖不完整' : '覆盖完整'}</Tag>
        </Flex>
        <SummaryTable metrics={comparison.differences} />
      </Flex>
    </Card>}
    <SampleDetails result={result} identities={identities} limits={metadata.limits} busy={busy} runTrace={runTrace} />
  </Flex>
}
