import { Alert, Button, Collapse, Flex, Spin, Typography } from 'antd'
import { ResearchError, type OptionSchema } from '../api/optionTradeReturn'
import { ResearchEditor } from './ResearchEditor'
import { ResearchResults, SourceCoverage } from './ResearchResults'
import { useOptionTradeResearch } from './useOptionTradeResearch'

const errorTitles: Record<OptionSchema['OptionTradeReturnErrorBody']['kind'], string> = {
  invalid_request: '研究参数无效',
  execution_busy: '服务正在处理另一项研究，请稍后重试',
  coverage_insufficient: '共同数据覆盖不足',
  upstream_unavailable: '上游数据暂不可用',
  resource_limit_exceeded: '研究超过资源上限',
  calculation_failed: '研究计算失败',
  internal_error: '研究执行失败',
}

export default function OptionTradeReturnPage() {
  const state = useOptionTradeResearch()
  const { metadata, metadataFailure, draft, execution, pending, failure } = state
  const requestError = failure instanceof ResearchError ? failure.body : undefined
  return <Flex vertical gap="middle">
    <Typography.Title level={1} style={{ margin: 0, fontSize: 24 }}>Option Trade Return</Typography.Title>
    <Typography.Text type="secondary">比较股指期权在不同准入和退出条件下的交易收益。结果用于个人研究，不构成投资建议。</Typography.Text>
    {metadataFailure ? <Alert type="error" showIcon title={metadataFailure.message}
      action={<Button onClick={state.retryMetadata}>重试</Button>} />
      : !metadata || !draft ? <Spin aria-label="读取研究配置" /> : <>
        <ResearchEditor draft={draft} metadata={metadata} update={state.setDraft} />
        <Flex align="center" gap="middle" wrap>
          <Button type="primary" aria-label="运行研究" loading={pending?.mode === 'research'}
            disabled={!!pending} onClick={state.run}>运行研究</Button>
          {execution && draft !== execution.snapshot.draft && <Typography.Text type="secondary">
            编辑配置已变更，当前结果仍对应上一次执行。
          </Typography.Text>}
        </Flex>
        {pending && <Alert type="info" showIcon icon={<Spin size="small" />} title={pending.mode === 'trace' ? '正在重新计算明细' : '正在计算研究'}
          description={<>
            <div>{pending.request.product_code} · {pending.request.entry_start_date} → {pending.request.entry_end_date} · 观察至 {pending.request.observation_end_date} · {pending.request.groups.map(group => group.name).join('、')}</div>
            <Collapse ghost items={[{ key: 'pending', label: '查看本次提交配置',
              children: <pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{JSON.stringify(pending.request, null, 2)}</pre> }]} />
          </>} />}
        {failure && <Alert type="error" showIcon title={requestError ? errorTitles[requestError.kind] ?? '研究执行失败' : failure.message}
          description={requestError ? <>
            <div>{[requestError.detail, requestError.param, requestError.stage].filter(Boolean).join(' · ')}</div>
            {requestError.coverage && <SourceCoverage exports={requestError.coverage} />}
          </> : undefined} />}
        {execution && <ResearchResults result={execution.result} identities={execution.identities}
          metadata={metadata} busy={!!pending} runTrace={state.runTrace} />}
      </>}
  </Flex>
}
