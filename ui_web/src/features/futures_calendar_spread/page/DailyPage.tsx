import { Alert, Button, Card, Empty, Flex, Segmented, Select, Spin, Typography } from 'antd'
import { memo } from 'react'
import { products } from '../api/validateResult'
import { HistoryChart } from '../charts/HistoryChart'
import { DailyPresentation } from '../components/DailyPresentation'
import { useHistory } from '../hooks/useHistory'
import { errorMessage } from '../model/format'

const OnlineDailyPresentation = memo(DailyPresentation)
const productNames = { IF: '沪深300', IH: '上证50', IC: '中证500', IM: '中证1000' }
const options = products.map(value => ({ value, label: value + ' · ' + productNames[value] }))
const metrics = [
  { value: 'annualized_spread_ratio', label: '年化基差比例（%）' },
  { value: 'signed_spread', label: '绝对基差（点）' },
] as const

export default function DailyPage() {
  const { state, daily, product, metric, selectProduct, selectDate, changeRange, setMetric, retryHistory } = useHistory()
  const selection = state.status === 'success' ? state.selection : undefined
  return <Flex vertical gap="large" style={{ minWidth: 0 }}>
    <Typography.Title level={1} style={{ margin: 0, fontSize: 24 }}>股指期货跨期价差</Typography.Title>
    <Flex gap="middle" align="center" wrap>
      <Typography.Text>品种</Typography.Text>
      <Select aria-label="品种" placeholder="选择品种" value={product} onChange={selectProduct} options={options} style={{ width: 180 }} />
      <Segmented aria-label="历史基差指标" options={[...metrics]} value={metric} onChange={setMetric} disabled={!selection} />
    </Flex>
    {state.status === 'loading' && <Spin description="正在读取历史基差"><div style={{ minHeight: 120 }} /></Spin>}
    {state.status === 'error' && <Alert type="error" title="历史基差读取失败" description={errorMessage(state.error)}
      action={<Button onClick={retryHistory}>重试历史读取</Button>} />}
    {state.status === 'success' && <>
      {state.history.coverage_status === 'partial' && <Alert type="info" title="历史缓存部分覆盖"
        description="图表展示已有的有效观测，缓存缺口无法说明数据源是否有行情。" />}
      {selection ? <>
        <Card styles={{ body: { padding: 8 } }}>
          <HistoryChart key={product} history={state.history} metric={metric} range={selection.visibleTimeRange}
            selectedDate={selection.selectedTradeDate} selectedContract={selection.selectedContract}
            onSelect={selectDate} onRange={changeRange} />
        </Card>
        <Flex gap="middle" wrap>
          <Typography.Text strong>当前选中交易日 <time>{selection.selectedTradeDate}</time></Typography.Text>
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
