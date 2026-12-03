import { Alert, Button, Flex, InputNumber, Segmented, Typography } from 'antd'
import type { ForwardMetadata, ForwardResult } from '../api/forwardReturn'
import { appliedParameter, modeNames, type ChartDraft } from '../model/research'

export function ChartSettings({ metadata, draft, onChange, result, busy, applying, failure, onApply }: {
  metadata: ForwardMetadata
  draft: ChartDraft
  onChange: (draft: ChartDraft) => void
  result?: ForwardResult
  busy: boolean
  applying: boolean
  failure?: string
  onApply: () => void
}) {
  const label = draft.mode === 'histogram' ? '箱宽（百分点）' : '带宽（百分点）'
  const distribution = result?.distribution
  const pending = distribution && (draft.mode !== distribution.chart_mode || draft[draft.mode] !== appliedParameter(distribution))
  return <Flex vertical gap="small">
    <Flex wrap align="center" gap="middle">
      <Segmented aria-label="收益分布图表模式" options={metadata.chart_modes.map(mode => ({
        value: mode, label: modeNames[mode],
      }))} value={draft.mode} disabled={busy} onChange={mode => onChange({ ...draft, mode })} />
      <label>
        {label}{' '}
        <InputNumber aria-label={label} value={draft[draft.mode]} disabled={busy}
          onChange={value => onChange({ ...draft, [draft.mode]: value })} />
      </label>
      {distribution && <Button disabled={busy || !pending} loading={applying} onClick={onApply}>应用图表设置</Button>}
    </Flex>
    {distribution && <Typography.Text type="secondary">
      已应用 {modeNames[distribution.chart_mode]} · {appliedParameter(distribution)} 个百分点
      {pending && ' · 有待应用设置'}
    </Typography.Text>}
    {failure && <Alert type="warning" showIcon title="图表设置未应用" description={failure} />}
  </Flex>
}
