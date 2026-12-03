import { useEffect, useRef, useState } from 'react'
import { Alert, Button, Card, DatePicker, Flex, Form, InputNumber, Select, Spin, Typography } from 'antd'
import dayjs, { type Dayjs } from 'dayjs'
import { fetchMetadata, runForward, type ForwardError, type ForwardMetadata, type ForwardRequest, type ForwardResult, type Product } from '../api/forwardReturn'
import { chartParameters, effectiveRequest, sameStudy, type ChartDraft, type ResearchRequest } from '../model/research'
import { ChartSettings } from './ChartSettings'
import { CoverageDetails, ForwardResults } from './ForwardResults'

type Draft = Omit<ResearchRequest, 'start_date' | 'end_date'> & {
  start_date?: Dayjs | null
  end_date?: Dayjs | null
}

const errorTitles: Record<ForwardError['kind'], string> = {
  invalid_request: '研究参数无效',
  coverage_insufficient: '行情覆盖不足',
  upstream_unavailable: '数据服务不可用',
  resource_limit_exceeded: '样本量超过上限',
  calculation_failed: '收益计算失败',
  execution_busy: '研究执行中',
  internal_error: '研究未完成',
}

export default function ForwardReturnPage() {
  const [metadata, setMetadata] = useState<ForwardMetadata>()
  const [metadataFailure, setMetadataFailure] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<ForwardResult>()
  const [error, setError] = useState<ForwardError>()
  const [requestFailure, setRequestFailure] = useState<string>()
  const [busy, setBusy] = useState<'research' | 'chart'>()
  const [chartDraft, setChartDraft] = useState<ChartDraft>()
  const [chartFailure, setChartFailure] = useState<string>()
  const [chartRevision, setChartRevision] = useState(0)
  const active = useRef<AbortController | null>(null)
  const [form] = Form.useForm<Draft>()
  const product = Form.useWatch('product', form) as Product | undefined

  useEffect(() => {
    const controller = new AbortController()
    fetchMetadata(controller.signal).then(value => {
      if (!controller.signal.aborted) {
        setMetadata(value)
        setChartDraft({ mode: value.default_chart_mode, histogram: value.default_bin_width_pp, kde: value.default_bandwidth_pp })
      }
    }).catch(() => {
      if (!controller.signal.aborted) setMetadataFailure(true)
    })
    return () => {
      controller.abort()
      active.current?.abort()
    }
  }, [attempt])

  async function submit(request: ResearchRequest, displayed?: ForwardResult) {
    if (active.current || !chartDraft) return
    setChartFailure(undefined)
    let body: ForwardRequest
    try {
      body = { ...request, ...chartParameters(chartDraft) }
    } catch (failure) {
      setChartFailure(failure instanceof Error ? failure.message : '图表参数无效。')
      return
    }
    const controller = new AbortController()
    active.current = controller
    setBusy(displayed ? 'chart' : 'research')
    if (!displayed) {
      setError(undefined)
      setRequestFailure(undefined)
      setResult(undefined)
    }
    try {
      const outcome = await runForward(body, controller.signal)
      if (controller.signal.aborted) return
      if (!displayed) {
        setResult(outcome.result)
        setError(outcome.error)
      } else if (!outcome.result) {
        const error = outcome.error
        setChartFailure(error ? `${errorTitles[error.kind]} · ${error.detail}` : '图表请求失败。')
      } else if (!sameStudy(displayed, outcome.result)) {
        setChartFailure('行情或研究结果已变化。请重新执行研究以查看最新结果。')
      } else {
        setResult({ ...displayed, distribution: outcome.result.distribution })
        setChartRevision(previous => previous + 1)
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        const message = failure instanceof Error ? failure.message : '研究请求失败。'
        if (displayed) setChartFailure(message)
        else setRequestFailure(message)
      }
    } finally {
      if (active.current === controller) {
        active.current = null
        if (!controller.signal.aborted) setBusy(undefined)
      }
    }
  }

  const settings = metadata && chartDraft && <ChartSettings
    metadata={metadata} draft={chartDraft}
    onChange={value => { setChartDraft(value); setChartFailure(undefined) }}
    result={result} busy={!!busy} applying={busy === 'chart'} failure={chartFailure}
    onApply={() => { if (result) void submit(effectiveRequest(result), result) }}
  />

  const listing = metadata?.listing_dates[product ?? metadata.default_product]
  const disabledDate = (value: Dayjs) => !!metadata && (
    value.isAfter(dayjs(metadata.beijing_current_date), 'day') ||
    (!!listing && value.isBefore(dayjs(listing), 'day'))
  )

  return <Flex vertical gap="large">
    <Typography.Title level={1} style={{ margin: 0, fontSize: 24 }}>
      Basis Conditional Forward Return &amp; Attribution
    </Typography.Title>
    <Card title="研究参数">
      {metadataFailure ? <Alert type="error" title="无法读取研究参数" action={
        <Button onClick={() => { setMetadataFailure(false); setAttempt(value => value + 1) }}>重试</Button>
      } /> : !metadata ? <Spin aria-label="读取研究参数" /> : <Form
        form={form} layout="vertical" initialValues={{ product: metadata.default_product }}
        onFinish={values => { void submit({
          ...values,
          start_date: values.start_date?.format('YYYY-MM-DD') ?? null,
          end_date: values.end_date?.format('YYYY-MM-DD') ?? null,
        }) }}
      >
        {metadata.calendar_status !== 'available' && <Alert type="warning" showIcon
          title={metadata.calendar_status === 'coverage_insufficient' ? '当前日历覆盖不足' : '当前日历服务不可用'}
          description="执行时会重新校验目标日期。您也可以指定历史结束日。" />}
        <Flex wrap gap="middle" align="start">
          <Form.Item name="product" label="股指期货品种">
            <Select style={{ minWidth: 120 }} options={Object.keys(metadata.listing_dates).map(value => ({ value }))} />
          </Form.Item>
          <Form.Item name="start_date" label="介入开始日">
            <DatePicker placeholder={listing ?? '品种上市日'} disabledDate={disabledDate} />
          </Form.Item>
          <Form.Item name="end_date" label="介入结束日">
            <DatePicker placeholder={metadata.observation_upper_bound ?? '最近已完成开市日'} disabledDate={disabledDate} />
          </Form.Item>
        </Flex>
        <Flex wrap gap="middle">
          <Form.Item name="basis_lower_pp" label="年化 Basis 下限（%）" rules={[{ required: true }]}>
            <InputNumber placeholder="例如 -20" />
          </Form.Item>
          <Form.Item name="basis_upper_pp" label="年化 Basis 上限（%）" rules={[{ required: true }]}>
            <InputNumber placeholder="例如 -15" />
          </Form.Item>
          <Form.Item name="min_dte" label="初始 DTE 下限" rules={[{ type: 'integer', min: metadata.min_dte }]}>
            <InputNumber min={metadata.min_dte} precision={0} placeholder="不限" />
          </Form.Item>
          <Form.Item name="max_dte" label="初始 DTE 上限" rules={[{ type: 'integer', min: metadata.min_dte }]}>
            <InputNumber min={metadata.min_dte} precision={0} placeholder="不限" />
          </Form.Item>
          <Form.Item name="forward_horizon" label="固定持有周期（CFFEX 开市日）" rules={[
            { required: true, type: 'integer', min: metadata.min_forward_horizon, max: metadata.max_forward_horizon },
          ]}>
            <InputNumber min={metadata.min_forward_horizon} max={metadata.max_forward_horizon} precision={0} />
          </Form.Item>
        </Flex>
        <Typography.Paragraph type="secondary">
          年化 Basis 为有符号数值，负值表示贴水。持有周期从介入日之后开始计数。
        </Typography.Paragraph>
        <Button type="primary" htmlType="submit" disabled={!!busy} loading={busy === 'research'}>执行研究</Button>
      </Form>}
    </Card>
    {requestFailure && <Alert showIcon type="error" title="研究未完成" description={requestFailure} />}
    {error && <Alert showIcon type="error" title={errorTitles[error.kind]} description={<>
      <div>{error.detail}{error.param ? ` (${error.param})` : ''}{error.stage ? ` (${error.stage})` : ''}</div>
      {error.coverage && <CoverageDetails coverage={error.coverage} />}
    </>} />}
    {result ? <ForwardResults result={result} chartSettings={settings} chartRevision={chartRevision} />
      : settings && <Card title="收益分布设置">{settings}</Card>}
  </Flex>
}
