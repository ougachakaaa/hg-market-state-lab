import { useCallback, useEffect, useRef, useState } from 'react'
import { loadHistory, loadHistoryMetadata, QueryError } from '../api/query'
import type { History, HistoryMetadata, HistoryRequest, ProductCode } from '../api/validateHistory'
import { assignContractColors, clampViewport, historyRanges, yearsBefore, type TimeRange } from '../model/history'
import type { PriceBasis } from '../model/prices'
import { useQuery } from './useQuery'

type Selection = { visibleTimeRange: TimeRange; selectedTradeDate?: string; selectedContract?: string }
type Accepted = {
  history: History
  selection?: Selection
  fullRange?: TimeRange
  dates: ReadonlySet<string>
  colors: ReadonlyMap<string, string>
}
type Submission = { status: 'loading'; request: HistoryRequest } | { status: 'error'; request: HistoryRequest; error: QueryError }

function failure(error: unknown) {
  return error instanceof QueryError ? error : new QueryError('network')
}

function sameWindow(history: History, request: HistoryRequest) {
  return history.product_code === request.product_code &&
    history.read_window.start_date === request.start_date && history.read_window.end_date === request.end_date
}

function dayRequest(history: History, trade_date: string) {
  return { product_code: history.product_code, price_basis: history.price_basis, trade_date }
}

function draftWindow(metadata: HistoryMetadata, product: ProductCode, years?: number) {
  const listing = metadata.listing_dates[product]
  const start = years === undefined ? listing : yearsBefore(metadata.today, years)
  return { start_date: start < listing ? listing : start, end_date: metadata.today }
}

export function useHistory() {
  const daily = useQuery()
  const { select: selectDay, reset: resetDay } = daily
  const latest = useRef<Accepted | undefined>(undefined)
  const palettes = useRef(new Map<ProductCode, ReadonlyMap<string, string>>())
  const request = useRef<AbortController | undefined>(undefined)
  const metadataRequest = useRef<AbortController | undefined>(undefined)
  const [metadata, setMetadata] = useState<HistoryMetadata>()
  const [metadataError, setMetadataError] = useState<QueryError>()
  const [draft, setDraft] = useState<HistoryRequest>()
  const [accepted, setAccepted] = useState<Accepted>()
  const [submission, setSubmission] = useState<Submission>()

  const refreshMetadata = useCallback(() => {
    metadataRequest.current?.abort()
    const controller = new AbortController()
    metadataRequest.current = controller
    void loadHistoryMetadata(controller.signal).then(value => {
      if (!controller.signal.aborted) {
        setMetadata(value)
        setMetadataError(undefined)
      }
    }).catch(error => {
      if (!controller.signal.aborted && error?.name !== 'AbortError') setMetadataError(failure(error))
    })
  }, [])

  useEffect(() => {
    const colors = palettes.current
    refreshMetadata()
    return () => {
      colors.clear()
      metadataRequest.current?.abort()
      request.current?.abort()
      latest.current = undefined
    }
  }, [refreshMetadata])

  // Refresh the date bound when a long-lived page crosses midnight in Shanghai.
  useEffect(() => {
    if (!metadata) return
    const nextMidnight = Date.parse(metadata.today + 'T16:00:00Z')
    if (nextMidnight <= Date.now()) return
    const timer = window.setTimeout(refreshMetadata, nextMidnight - Date.now() + 100)
    return () => window.clearTimeout(timer)
  }, [metadata, refreshMetadata])

  function selectProduct(product: ProductCode) {
    if (!metadata || draft?.product_code === product) return
    setDraft({ product_code: product, price_basis: 'settle', ...draftWindow(metadata, product, 1) })
  }

  function setBasis(price_basis: PriceBasis) {
    setDraft(previous => previous && { ...previous, price_basis })
  }

  function setDate(field: 'start_date' | 'end_date', value: string) {
    setDraft(previous => previous && { ...previous, [field]: value })
  }

  function preset(years?: number) {
    if (!metadata) return
    setDraft(previous => previous && { ...previous, ...draftWindow(metadata, previous.product_code, years) })
  }

  const draftValid = !!(draft && metadata && draft.start_date >= metadata.listing_dates[draft.product_code] &&
    draft.start_date <= draft.end_date && draft.end_date <= metadata.today)

  function submit() {
    if (!draft || !draftValid) return
    const submitted = { ...draft }
    if (submission?.status === 'loading' && sameRequest(submitted, submission.request)) return
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setSubmission({ status: 'loading', request: submitted })
    void loadHistory(submitted, controller.signal).then(history => {
      if (controller.signal.aborted || request.current !== controller) return
      const previous = latest.current
      const priorView = previous && sameWindow(previous.history, submitted) ? previous.selection : undefined
      const colors = assignContractColors(history.contract_codes, palettes.current.get(submitted.product_code))
      palettes.current.set(submitted.product_code, colors)
      const dates = history.selectable_trade_dates
      const ranges = dates.length ? historyRanges(dates) : undefined
      let selection: Selection | undefined
      if (ranges) {
        const { full, initial } = ranges
        const oldRange = priorView?.visibleTimeRange
        const overlap: TimeRange = oldRange
          ? [Math.max(oldRange[0], full[0]), Math.min(oldRange[1], full[1])]
          : initial
        const oldDate = priorView?.selectedTradeDate
        const oldContract = priorView?.selectedContract
        selection = {
          visibleTimeRange: overlap[0] < overlap[1] ? overlap : initial,
          selectedTradeDate: priorView ? dates.find(date => date === oldDate) : dates.at(-1),
          selectedContract: oldContract && history.series.some(curve => curve.contract_code === oldContract)
            ? oldContract : undefined,
        }
      }
      const next = { history, colors, selection, dates: new Set(dates), fullRange: ranges?.full }
      latest.current = next
      setAccepted(next)
      setSubmission(undefined)
      if (selection?.selectedTradeDate) selectDay(dayRequest(history, selection.selectedTradeDate))
      else resetDay()
    }).catch(error => {
      if (controller.signal.aborted || request.current !== controller || error?.name === 'AbortError') return
      setSubmission({ status: 'error', request: submitted, error: failure(error) })
    })
  }

  const selectDate = useCallback((date: string, contract?: string) => {
    const current = latest.current
    if (!current?.selection || !current.dates.has(date)) return
    const selectedContract = contract === undefined ? current.selection.selectedContract
      : contract === current.selection.selectedContract ? undefined : contract
    if (date === current.selection.selectedTradeDate && selectedContract === current.selection.selectedContract) return
    const next = { ...current, selection: { ...current.selection, selectedTradeDate: date, selectedContract } }
    latest.current = next
    setAccepted(next)
    selectDay(dayRequest(current.history, date))
  }, [selectDay])

  const clearContract = useCallback(() => {
    const current = latest.current
    if (!current?.selection?.selectedContract) return
    const next = { ...current, selection: { ...current.selection, selectedContract: undefined } }
    latest.current = next
    setAccepted(next)
  }, [])

  const changeRange = useCallback((range: TimeRange) => {
    const current = latest.current
    if (!current?.selection || !current.fullRange) return
    const nextRange = clampViewport(range, current.fullRange)
    const [start, end] = current.selection.visibleTimeRange
    if (start === nextRange[0] && end === nextRange[1]) return
    const next = { ...current, selection: { ...current.selection, visibleTimeRange: nextRange } }
    latest.current = next
    setAccepted(next)
  }, [])

  return {
    metadata, metadataError, refreshMetadata, draft, draftValid, accepted, submission, daily,
    selectProduct, setBasis, setDate, preset, submit, selectDate, clearContract, changeRange,
  }
}

export function sameRequest(a: HistoryRequest, b: HistoryRequest) {
  return a.product_code === b.product_code && a.price_basis === b.price_basis &&
    a.start_date === b.start_date && a.end_date === b.end_date
}
