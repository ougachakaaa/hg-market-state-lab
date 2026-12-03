import { useCallback, useEffect, useRef, useState } from 'react'
import { loadQuery, QueryError } from '../api/query'
import type { PriceQuery, PriceResult } from '../api/validateResult'
export type QueryState = { status: 'idle' } | { status: 'loading'; query: PriceQuery } | { status: 'success'; query: PriceQuery; result: PriceResult; revision: number } | { status: 'error'; query: PriceQuery; error: QueryError }
export function useQuery() {
  const [state, setState] = useState<QueryState>({ status: 'idle' })
  const active = useRef<AbortController | null>(null)
  const sequence = useRef(0)
  const currentQuery = useRef<PriceQuery | null>(null)
  useEffect(() => () => { ++sequence.current; active.current?.abort() }, [])

  const reset = useCallback(() => {
    ++sequence.current
    active.current?.abort()
    currentQuery.current = null
    setState({ status: 'idle' })
  }, [])
  const submit = useCallback((input: PriceQuery) => {
    active.current?.abort()
    const query = { ...input }
    currentQuery.current = query
    const id = ++sequence.current
    const controller = new AbortController(); active.current = controller
    setState({ status: 'loading', query })
    void loadQuery(query, controller.signal).then(result => {
      if (!controller.signal.aborted && id === sequence.current) setState({ status: 'success', query, result, revision: id })
    }).catch(error => {
      if (!controller.signal.aborted && id === sequence.current && error?.name !== 'AbortError') setState({ status: 'error', query, error: error instanceof QueryError ? error : new QueryError('network') })
    })
  }, [])
  const select = useCallback((input: PriceQuery) => {
    if (currentQuery.current?.product_code === input.product_code && currentQuery.current.trade_date === input.trade_date && currentQuery.current.price_basis === input.price_basis) return
    submit(input)
  }, [submit])
  return { state, select, reset, retry: () => { if (state.status === 'error') submit(state.query) } }
}
