import { Alert, Button, Card, Empty, Flex, Input, InputNumber, Segmented, Select, Spin, Tooltip, Typography } from 'antd'
import { memo, useState } from 'react'
import { products } from '../api/validateResult'
import { HistoryChart } from '../charts/HistoryChart'
import { DailyPresentation } from '../components/DailyPresentation'
import { useHistory } from '../hooks/useHistory'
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
  const { state, daily, product, basis, selectProduct, selectBasis, selectDate, changeRange, retryHistory } = useHistory()
  const [metric, setMetric] = useState<HistoryMetric>('annualized_spread_ratio')
  const [minDte, setMinDte] = useState(7)
  const [colorMode, setColorMode] = useState<ColorMode>('contract')
  const [axes, setAxes] = useState<Partial<Record<HistoryMetric, Axis>>>({})
  const axis = axes[metric] ?? auto
  const selection = state.status === 'success' ? state.selection : undefined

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
        <Select aria-label="品种" placeholder="选择品种" value={product} onChange={code => {
          if (code === product) return
          setMetric('annualized_spread_ratio')
          setMinDte(7)
          setColorMode('contract')
          setAxes({})
          selectProduct(code)
        }} options={options} style={{ width: 180 }} />
        <Typography.Text>页面价格口径</Typography.Text>
        <Segmented aria-label="页面价格口径" options={bases} value={basis} onChange={selectBasis} disabled={!product} />
        <Segmented aria-label="历史基差指标" options={[...metrics]} value={metric} onChange={setMetric} disabled={!product} />
      </Flex>
      <Flex gap="small" align="center" wrap>
        <Typography.Text>最小 DTE（自然日）</Typography.Text>
        <InputNumber aria-label="最小 DTE" min={1} step={1} value={minDte} onChange={value => {
          if (value !== null && Number.isInteger(value) && value >= 1) setMinDte(value)
        }} disabled={!product} style={{ width: 90 }} />
        <Flex gap={4} aria-label="最小 DTE 快捷选项">
          {dteOptions.map(days => <Button key={days} size="small" aria-label={`最小 DTE ${days} 天`}
            type={days === minDte ? 'primary' : 'default'} disabled={!product} onClick={() => setMinDte(days)}>{days}</Button>)}
        </Flex>
        <Segmented aria-label="着色模式" options={[...colorOptions]} value={colorMode} onChange={setColorMode} disabled={!product} />
        <Typography.Text>纵轴</Typography.Text>
        <Segmented aria-label="纵轴范围" options={[...axisOptions]} value={axis.mode}
          onChange={mode => updateAxis({ mode, invalid: false })} disabled={!product} />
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
      {basis === 'settle' && product && <Typography.Text type="secondary">期货结算价 · 指数收盘价</Typography.Text>}
    </Flex>
    {state.status === 'loading' && <Spin description="正在读取历史基差"><div style={{ minHeight: 120 }} /></Spin>}
    {state.status === 'error' && <Alert type="error" title="历史基差读取失败" description={errorMessage(state.error)}
      action={<Button onClick={retryHistory}>重试历史读取</Button>} />}
    {state.status === 'success' && <>
      {state.history.coverage_status === 'partial' && <Alert type="info" title="历史缓存部分覆盖"
        description="图表展示已有的有效观测，缓存缺口无法说明数据源是否有行情。" />}
      {selection ? <>
        <Card styles={{ body: { padding: 8 } }}>
          {colorMode === 'slot' && <Flex gap="middle" wrap aria-label="Slot 图例" style={{ padding: '4px 12px' }}>
            {Object.entries(slotColors).map(([slot, color]) => <span key={slot}>
              <span aria-hidden style={{ display: 'inline-block', background: color, width: 10, height: 10, marginRight: 6 }} />
              {slot === 'unassigned' ? '未分槽' : slot}
            </span>)}
          </Flex>}
          <HistoryChart key={product} history={state.history} metric={metric} range={selection.visibleTimeRange}
            minDte={minDte} colorMode={colorMode} colors={state.colors} manualRange={axis.mode === 'manual' ? axis.range : undefined}
            selectedDate={selection.selectedTradeDate} selectedContract={selection.selectedContract}
            onSelect={selectDate} onRange={changeRange} />
        </Card>
        <Flex gap="middle" wrap>
          {selection.selectedTradeDate
            ? <Typography.Text strong>当前选中交易日 <time>{selection.selectedTradeDate}</time></Typography.Text>
            : <Typography.Text role="status">当前价格口径下原交易日不可用，请从图表重新选择交易日。</Typography.Text>}
          {selection.selectedContract && <Typography.Text>选中合约 {selection.selectedContract}</Typography.Text>}
        </Flex>
      </> : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="没有可选的历史交易日" />}
    </>}
    {daily.state.status === 'loading' && <Spin description="正在读取单日数据"><div style={{ minHeight: 80 }} /></Spin>}
    {daily.state.status === 'error' && <Alert type="error" title="单日数据暂不可用" description={errorMessage(daily.state.error)}
      action={<Button onClick={daily.retry}>重试单日读取</Button>} />}
    {daily.state.status === 'success' && <OnlineDailyPresentation key={daily.state.revision} result={daily.state.result} actionsBelow />}
  </Flex>
}
