import { useEffect, useRef, useState } from 'react'
import { loadHistory, QueryError } from '../api/query'
import type { History, ProductCode } from '../api/validateHistory'
import { historyRanges, type HistoryMetric, type TimeRange } from '../model/history'
import { useQuery } from './useQuery'

type Selection = { visibleTimeRange: TimeRange; selectedTradeDate: string; selectedContract?: string }
type HistoryState =
  | { status: 'idle' | 'loading' }
  | { status: 'error'; error: QueryError }
  | { status: 'success'; history: History; selection?: Selection }

export function useHistory() {
  const daily = useQuery()
  const cache = useRef(new Map<ProductCode, History>())
  const request = useRef<AbortController | undefined>(undefined)
  const currentProduct = useRef<ProductCode | undefined>(undefined)
  const [product, setProduct] = useState<ProductCode>()
  const [state, setState] = useState<HistoryState>({ status: 'idle' })
  const [metric, setMetric] = useState<HistoryMetric>('annualized_spread_ratio')

  useEffect(() => {
    const responses = cache.current
    return () => {
      request.current?.abort()
      responses.clear()
    }
  }, [])

  function activate(history: History) {
    const date = history.selectable_trade_dates.at(-1)
    const selection = date ? { visibleTimeRange: historyRanges(history.selectable_trade_dates).initial, selectedTradeDate: date } : undefined
    setState({ status: 'success', history, selection })
    if (date) daily.select({ product_code: history.product_code, trade_date: date })
  }

  function open(productCode: ProductCode) {
    request.current?.abort()
    daily.reset()
    setMetric('annualized_spread_ratio')
    const hit = cache.current.get(productCode)
    if (hit) {
      activate(hit)
      return
    }
    const controller = new AbortController()
    request.current = controller
    setState({ status: 'loading' })
    void loadHistory(productCode, controller.signal).then(history => {
      if (controller.signal.aborted || request.current !== controller) return
      cache.current.set(productCode, history)
      activate(history)
    }).catch(error => {
      if (controller.signal.aborted || request.current !== controller || error?.name === 'AbortError') return
      setState({ status: 'error', error: error instanceof QueryError ? error : new QueryError('network') })
    })
  }

  function selectProduct(productCode: ProductCode) {
    if (currentProduct.current === productCode) return
    currentProduct.current = productCode
    setProduct(productCode)
    open(productCode)
  }

  function selectDate(date: string, contract?: string) {
    if (state.status !== 'success' || currentProduct.current !== state.history.product_code) return
    setState(previous => previous.status === 'success' && previous.selection && previous.history === state.history
      ? { ...previous, selection: { ...previous.selection, selectedTradeDate: date, selectedContract: contract ?? previous.selection.selectedContract } }
      : previous)
    daily.select({ product_code: state.history.product_code, trade_date: date })
  }

  function changeRange(range: TimeRange) {
    setState(previous => {
      if (previous.status !== 'success' || !previous.selection || state.status !== 'success' || previous.history !== state.history) return previous
      const [start, end] = previous.selection.visibleTimeRange
      return start === range[0] && end === range[1]
        ? previous
        : { ...previous, selection: { ...previous.selection, visibleTimeRange: range } }
    })
  }

  return {
    product, state, metric, daily, selectProduct, selectDate, changeRange, setMetric,
    retryHistory: () => { if (state.status === 'error' && product) open(product) },
  }
}
