import { useEffect, useRef, useState } from 'react'
import { loadHistory, QueryError } from '../api/query'
import type { History, ProductCode } from '../api/validateHistory'
import { assignContractColors, historyRanges, type TimeRange } from '../model/history'
import type { PriceBasis } from '../model/prices'
import { useQuery } from './useQuery'

type HistoryKey = { product: ProductCode; basis: PriceBasis }
type Selection = { visibleTimeRange: TimeRange; selectedTradeDate?: string; selectedContract?: string }
type HistoryState =
  | { status: 'idle' | 'loading' }
  | { status: 'error'; error: QueryError }
  | { status: 'success'; history: History; selection?: Selection; colors: ReadonlyMap<string, string> }

export function useHistory() {
  const daily = useQuery()
  const cache = useRef(new Map<string, History>())
  const palettes = useRef(new Map<ProductCode, ReadonlyMap<string, string>>())
  const request = useRef<AbortController | undefined>(undefined)
  const activeKey = useRef<HistoryKey | undefined>(undefined)
  const view = useRef<Selection | undefined>(undefined)
  const [key, setKey] = useState<HistoryKey>()
  const [state, setState] = useState<HistoryState>({ status: 'idle' })

  useEffect(() => {
    const responses = cache.current
    const colors = palettes.current
    return () => {
      request.current?.abort()
      responses.clear()
      colors.clear()
      view.current = undefined
    }
  }, [])

  function activate(history: History) {
    const colors = assignContractColors(history.contract_codes, palettes.current.get(history.product_code))
    palettes.current.set(history.product_code, colors)
    const dates = history.selectable_trade_dates
    const previous = view.current
    if (!dates.length) {
      if (previous) view.current = { visibleTimeRange: previous.visibleTimeRange }
      setState({ status: 'success', history, colors })
      return
    }
    const { full, initial } = historyRanges(dates)
    const overlap: TimeRange = previous
      ? [Math.max(previous.visibleTimeRange[0], full[0]), Math.min(previous.visibleTimeRange[1], full[1])]
      : initial
    const selectedTradeDate = previous
      ? dates.find(date => date === previous.selectedTradeDate)
      : dates.at(-1)
    const selectedContract = previous?.selectedContract
    const selection = {
      visibleTimeRange: overlap[0] < overlap[1] ? overlap : initial,
      selectedTradeDate,
      selectedContract: selectedContract && history.contract_codes.includes(selectedContract) ? selectedContract : undefined,
    }
    view.current = selection
    setState({ status: 'success', history, selection, colors })
    if (selectedTradeDate) daily.select({
      product_code: history.product_code, price_basis: history.price_basis, trade_date: selectedTradeDate,
    })
  }

  function open(next: HistoryKey) {
    request.current?.abort()
    activeKey.current = next
    setKey(next)
    daily.reset()
    const id = next.product + '/' + next.basis
    const hit = cache.current.get(id)
    if (hit) {
      activate(hit)
      return
    }
    const controller = new AbortController()
    request.current = controller
    setState({ status: 'loading' })
    void loadHistory(next.product, next.basis, controller.signal).then(history => {
      if (controller.signal.aborted || activeKey.current !== next) return
      cache.current.set(id, history)
      activate(history)
    }).catch(error => {
      if (controller.signal.aborted || activeKey.current !== next || error?.name === 'AbortError') return
      setState({ status: 'error', error: error instanceof QueryError ? error : new QueryError('network') })
    })
  }

  function selectProduct(product: ProductCode) {
    if (activeKey.current?.product === product) return
    view.current = undefined
    open({ product, basis: 'settle' })
  }

  function selectBasis(basis: PriceBasis) {
    const current = activeKey.current
    if (current && current.basis !== basis) open({ product: current.product, basis })
  }

  function selectDate(date: string, contract?: string) {
    if (state.status !== 'success' || !view.current || !isActive(state.history) ||
        !state.history.selectable_trade_dates.includes(date)) return
    view.current = { ...view.current, selectedTradeDate: date, selectedContract: contract ?? view.current.selectedContract }
    setState({ ...state, selection: view.current })
    daily.select({ product_code: state.history.product_code, price_basis: state.history.price_basis, trade_date: date })
  }

  function isActive(history: History) {
    return activeKey.current?.product === history.product_code && activeKey.current.basis === history.price_basis
  }

  function changeRange(range: TimeRange) {
    if (state.status !== 'success' || !state.selection || !view.current || !isActive(state.history)) return
    const [start, end] = view.current.visibleTimeRange
    if (start === range[0] && end === range[1]) return
    view.current = { ...view.current, visibleTimeRange: range }
    setState({ ...state, selection: view.current })
  }

  return {
    product: key?.product, basis: key?.basis ?? 'settle', state, daily, selectProduct, selectBasis, selectDate, changeRange,
    retryHistory: () => { if (state.status === 'error' && key) open({ ...key }) },
  }
}
