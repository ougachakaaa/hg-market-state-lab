import { Alert, Button, Card, Empty, Flex, Input, InputNumber, Segmented, Select, Spin, Switch, Tooltip, Typography } from 'antd'
import { memo, useState } from 'react'
import { products } from '../api/validateResult'
import { HistoryChart } from '../charts/HistoryChart'
import { DailyPresentation } from '../components/DailyPresentation'
import { sameRequest, useHistory } from '../hooks/useHistory'
import { errorMessage } from '../model/format'
import { manualYRange, slotColors, type ColorMode, type HistoryMetric, type TimeRange } from '../model/history'
import { extremeNote, priceOptions } from '../model/prices'

const OnlineDailyPresentation = memo(DailyPresentation)
const productNames = { IF: '沪深300', IH: '上证50', IC: '中证500', IM: '中证1000' }
const options = products.map(value => ({ value, label: value + ' · ' + productNames[value] }))
const metrics = [
  { value: 'annualized_spread_ratio', label: '年化基差比例（%）' },
  { value: 'signed_spread', label: '绝对基差（点）' },
] as const
const bases = priceOptions.map(({ value, short, label }) => ({
  value, label: <Tooltip title={label}><span aria-label={label}>{short}</span></Tooltip>,
}))
const dteOptions = [1, 3, 7, 14, 30]
const colorOptions = [{ value: 'contract', label: '按合约' }, { value: 'slot', label: '按 Slot' }] as const
const axisOptions = [{ value: 'auto', label: '自动' }, { value: 'manual', label: '手动' }] as const
type Axis = { mode: 'auto' | 'manual'; lower: string; upper: string; range?: TimeRange; invalid?: boolean }
const auto: Axis = { mode: 'auto', lower: '', upper: '' }

export default function DailyPage() {
  const {
    metadata, metadataError, refreshMetadata, draft, draftValid, accepted, submission, daily,
    selectProduct, setBasis, setDate, preset, submit, selectDate, clearContract, changeRange,
  } = useHistory()
  const [metric, setMetric] = useState<HistoryMetric>('annualized_spread_ratio')
  const [minDte, setMinDte] = useState(7)
  const [colorMode, setColorMode] = useState<ColorMode>('contract')
  const [highlight, setHighlight] = useState(false)
  const [axes, setAxes] = useState<Partial<Record<HistoryMetric, Axis>>>({})
  const axis = axes[metric] ?? auto
  const history = accepted?.history
  const selection = accepted?.selection
  const basis = history?.price_basis
  const preparingDraft = !!(draft && submission?.status === 'loading' && sameRequest(draft, submission.request))
  const listing = draft && metadata?.listing_dates[draft.product_code]

  function updateAxis(changes: Partial<Axis>) {
    setAxes(previous => ({ ...previous, [metric]: { ...axis, ...changes } }))
  }

  function applyRange() {
    const range = manualYRange(axis.lower, axis.upper, metric)
    updateAxis(range ? { range, invalid: false } : { invalid: true })
  }

  return <Flex vertical gap="large" style={{ minWidth: 0 }}>
    <Typography.Title level={1} style={{ margin: 0, fontSize: 24 }}>股指期货跨期价差</Typography.Title>
    <Flex vertical gap="small">
      <Flex gap="middle" align="center" wrap>
        <Typography.Text>品种</Typography.Text>
        <Select aria-label="品种" placeholder="选择品种" value={draft?.product_code}
          onChange={selectProduct} options={options} disabled={!metadata} style={{ width: 180 }} />
        <Typography.Text>价格口径</Typography.Text>
        <Segmented aria-label="页面价格口径" options={bases} value={draft?.price_basis ?? 'settle'}
          onChange={setBasis} disabled={!draft} />
      </Flex>
      {metadataError && <Alert type="error" title="日期范围暂不可用" description={errorMessage(metadataError)}
        action={<Button onClick={refreshMetadata}>重试</Button>} />}
      {!metadata && !metadataError && <Typography.Text role="status">正在读取可请求日期范围</Typography.Text>}
      <Flex gap="small" align="center" wrap aria-label="历史请求范围">
        <label>开始日期 <Input aria-label="历史开始日期" type="date" min={listing} max={metadata?.today}
          style={{ width: 'auto' }} value={draft?.start_date ?? ''} disabled={!draft}
          onChange={event => setDate('start_date', event.target.value)} /></label>
        <label>结束日期 <Input aria-label="历史结束日期" type="date" min={listing} max={metadata?.today}
          style={{ width: 'auto' }} value={draft?.end_date ?? ''} disabled={!draft}
          onChange={event => setDate('end_date', event.target.value)} /></label>
        {[[1, '最近一年'], [3, '最近三年'], [5, '最近五年']].map(([years, label]) =>
          <Button key={label} disabled={!draft} onClick={() => preset(Number(years))}>{label}</Button>)}
        <Button disabled={!draft} onClick={() => preset()}>全部历史</Button>
        <Button type="primary" disabled={!draftValid || preparingDraft} onClick={submit}>获取历史数据</Button>
      </Flex>
      {draft && !draftValid && <Typography.Text type="danger">
        请选择上市日至北京时间今天之间的有效日期，且开始日期不晚于结束日期。
      </Typography.Text>}
      {submission?.status === 'loading' && <Spin description={
        '正在准备 ' + submission.request.product_code + ' 历史数据（' +
        submission.request.start_date + ' 至 ' + submission.request.end_date + '）'
      }><div style={{ minHeight: 60 }} /></Spin>}
      {submission?.status === 'error' && <Alert type="error" title="历史数据准备失败"
        description={submission.request.product_code + ' · ' + submission.request.start_date + ' 至 ' +
          submission.request.end_date + '。' + errorMessage(submission.error)} />}
    </Flex>
    {accepted && history && <Flex vertical gap="small">
      <Flex gap="middle" align="center" wrap aria-label="历史结果范围">
        <Typography.Text strong>{history.product_code} · {priceOptions.find(option => option.value === basis)?.label}</Typography.Text>
        <Typography.Text>已请求 {history.read_window.start_date} 至 {history.read_window.end_date}</Typography.Text>
        <Typography.Text>实际有效观测 {history.selectable_trade_dates.length
          ? history.selectable_trade_dates[0] + ' 至 ' + history.selectable_trade_dates.at(-1)
          : '无'}</Typography.Text>
        <Typography.Text>数据覆盖 {history.coverage_status === 'complete' ? '完整' : '部分'}</Typography.Text>
      </Flex>
      {history.coverage_status === 'partial' && <Alert type="info" title="历史数据部分覆盖"
        description={'补数尚未完整。下方展示已验证的有效观测，可重新获取此范围。' +
          (history.read_window.end_date === metadata?.today ? '若缺少今天的行情，数据源的发布状态仍待确认。' : '')} />}
      <Flex gap="small" align="center" wrap>
        <Segmented aria-label="历史基差指标" options={[...metrics]} value={metric} onChange={setMetric} />
        <Typography.Text>最小 DTE（自然日）</Typography.Text>
        <InputNumber aria-label="最小 DTE" min={1} step={1} value={minDte} onChange={value => {
          if (value !== null && Number.isInteger(value) && value >= 1) setMinDte(value)
        }} disabled={!selection} style={{ width: 90 }} />
        <Flex gap={4} aria-label="最小 DTE 快捷选项">
          {dteOptions.map(days => <Button key={days} size="small" aria-label={`最小 DTE ${days} 天`}
            type={days === minDte ? 'primary' : 'default'} disabled={!selection} onClick={() => setMinDte(days)}>{days}</Button>)}
        </Flex>
        <Segmented aria-label="着色模式" options={[...colorOptions]} value={colorMode} onChange={setColorMode} disabled={!selection} />
        <label>合约高亮 <Switch aria-label="合约高亮" checked={highlight} onChange={value => {
          setHighlight(value)
          if (!value) clearContract()
        }} /></label>
        <Typography.Text>纵轴</Typography.Text>
        <Segmented aria-label="纵轴范围" options={[...axisOptions]} value={axis.mode}
          onChange={mode => updateAxis({ mode, invalid: false })} disabled={!selection} />
        {axis.mode === 'manual' && <Flex gap="small" align="center" wrap>
          <Input aria-label="纵轴最小值" type="number" step="any" placeholder="最小值" value={axis.lower}
            onChange={event => updateAxis({ lower: event.target.value, invalid: false })} onPressEnter={applyRange} style={{ width: 100 }} />
          <Input aria-label="纵轴最大值" type="number" step="any" placeholder="最大值" value={axis.upper}
            onChange={event => updateAxis({ upper: event.target.value, invalid: false })} onPressEnter={applyRange} style={{ width: 100 }} />
          <Typography.Text>{metric === 'annualized_spread_ratio' ? '%' : '点'}</Typography.Text>
          <Button onClick={applyRange}>应用纵轴</Button>
        </Flex>}
      </Flex>
      {axis.mode === 'manual' && axis.invalid && <Typography.Text role="alert" type="danger">请输入有限数字，且最小值必须小于最大值。</Typography.Text>}
      {(basis === 'high' || basis === 'low') && <Typography.Text type="secondary">{extremeNote}</Typography.Text>}
      {basis === 'settle' && <Typography.Text type="secondary">期货结算价 · 指数收盘价</Typography.Text>}
      {selection ? <>
        <Card styles={{ body: { padding: 8 } }}>
          {colorMode === 'slot' && <Flex gap="middle" wrap aria-label="Slot 图例" style={{ padding: '4px 12px' }}>
            {Object.entries(slotColors).map(([slot, color]) => <span key={slot}>
              <span aria-hidden style={{ display: 'inline-block', background: color, width: 10, height: 10, marginRight: 6 }} />
              {slot === 'unassigned' ? '未分槽' : slot}
            </span>)}
          </Flex>}
          <HistoryChart key={history.product_code + history.read_window.start_date + history.read_window.end_date} history={history} metric={metric} range={selection.visibleTimeRange}
            minDte={minDte} colorMode={colorMode} colors={accepted.colors} manualRange={axis.mode === 'manual' ? axis.range : undefined}
            selectedDate={selection.selectedTradeDate} selectedContract={selection.selectedContract}
            highlight={highlight} onSelect={selectDate} onRange={changeRange} />
        </Card>
        <Flex gap="middle" wrap>
          {selection.selectedTradeDate
            ? <Typography.Text strong>当前选中交易日 <time>{selection.selectedTradeDate}</time></Typography.Text>
            : <Typography.Text role="status">当前价格口径下原交易日不可用，请从图表重新选择交易日。</Typography.Text>}
          {selection.selectedContract && <>
            <Typography.Text>选中合约 {selection.selectedContract}</Typography.Text>
            <Button size="small" onClick={clearContract}>取消选中</Button>
          </>}
        </Flex>
      </> : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="没有可选的历史交易日" />}
    </Flex>}
    {daily.state.status === 'loading' && <Spin description="正在读取单日数据"><div style={{ minHeight: 80 }} /></Spin>}
    {daily.state.status === 'error' && <Alert type="error" title="单日数据暂不可用" description={errorMessage(daily.state.error)}
      action={<Button onClick={daily.retry}>重试单日读取</Button>} />}
    {daily.state.status === 'success' && <OnlineDailyPresentation key={daily.state.revision} result={daily.state.result} actionsBelow />}
  </Flex>
}
