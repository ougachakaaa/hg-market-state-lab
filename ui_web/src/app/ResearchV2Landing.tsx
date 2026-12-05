import { Button, Card, Flex, Typography } from 'antd'
import { annualizedBasisPath, forwardReturnPath, futuresBasisStudyPath, optionTradeReturnPath, type WorkspacePath } from './routeInventory'

export default function ResearchV2Landing({ study, navigate }: {
  study: boolean
  navigate: (path: WorkspacePath) => void
}) {
  const title = study ? 'Futures Basis' : 'Market Research V2'
  const destination = study ? 'Annualized Basis Distribution' : 'Futures Basis'
  const path = study ? annualizedBasisPath : futuresBasisStudyPath
  return <Flex vertical gap="large">
    <Typography.Title level={1} style={{ margin: 0, fontSize: 24 }}>{title}</Typography.Title>
    <Card title={destination}>
      <Typography.Paragraph type="secondary">
        {study ? '比较同一股指期货品种在多个日期和 DTE 窗口下的年化基差分布。' : '研究股指期货基差的分布和演化规律。'}
      </Typography.Paragraph>
      <Button href={path} onClick={event => { event.preventDefault(); navigate(path) }}>
        打开 {destination}
      </Button>
    </Card>
    {study && <Card title="Basis Conditional Forward Return &amp; Attribution">
      <Button href={forwardReturnPath} onClick={event => { event.preventDefault(); navigate(forwardReturnPath) }}>
        打开 Basis Conditional Forward Return &amp; Attribution
      </Button>
    </Card>}
    {!study && <Card title="Equity Index Options">
      <Typography.Paragraph type="secondary">比较不同准入与退出定义下的股指期权交易收益。</Typography.Paragraph>
      <Button href={optionTradeReturnPath} onClick={event => { event.preventDefault(); navigate(optionTradeReturnPath) }}>
        打开 Option Trade Return
      </Button>
    </Card>}
  </Flex>
}
