import { useCallback, useEffect, useRef, useState } from 'react'
import {
  executeBasis, getBasisMetadata, type BasisError, type BasisRequest, type BasisResult,
} from '../api/annualizedBasis'
import { initialDraft, validateDraft, type Draft } from '../model/draft'

const networkError: BasisError = {
  kind: 'internal_error', detail: '与本地研究服务的连接中断，请重试。',
  param: null, coverage: null, combination_id: null, stage: null,
}
const beijingClock = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Asia/Shanghai', hourCycle: 'h23', hour: 'numeric', minute: 'numeric', second: 'numeric',
})

function untilBeijingMidnight() {
  const [hours, minutes, seconds] = beijingClock.format(new Date()).split(':').map(Number)
  return (86_400 - hours * 3600 - minutes * 60 - seconds) * 1000
}

export function useBasisResearch() {
  const [metadata, setMetadata] = useState<Awaited<ReturnType<typeof getBasisMetadata>>>()
  const [metadataError, setMetadataError] = useState(false)
  const [draft, setDraft] = useState<Draft>()
  const [submitted, setSubmitted] = useState<{
    request: BasisRequest; result: BasisResult; defaultDateChanged: boolean; revision: number
  }>()
  const [failed, setFailed] = useState<{ request: BasisRequest; error: BasisError }>()
  const [pending, setPending] = useState(false)
  const metadataFlight = useRef<AbortController | null>(null)
  const inFlight = useRef<AbortController | null>(null)

  const refreshMetadata = useCallback(async (replacePending = false) => {
    if (metadataFlight.current) {
      if (!replacePending) return
      metadataFlight.current.abort()
    }
    const controller = new AbortController()
    metadataFlight.current = controller
    setMetadataError(false)
    try {
      const next = await getBasisMetadata(controller.signal)
      if (controller.signal.aborted) return
      setMetadata(next)
      setDraft(previous => previous ?? initialDraft(next))
    } catch {
      if (!controller.signal.aborted) setMetadataError(true)
    } finally {
      if (metadataFlight.current === controller) metadataFlight.current = null
    }
  }, [])

  useEffect(() => {
    void refreshMetadata()
    let timer: number
    function schedule() {
      timer = window.setTimeout(() => {
        if (document.visibilityState === 'visible') void refreshMetadata()
        schedule()
      }, untilBeijingMidnight() + 100)
    }
    function resume() {
      if (document.visibilityState === 'visible') void refreshMetadata()
    }
    schedule()
    document.addEventListener('visibilitychange', resume)
    window.addEventListener('focus', resume)
    return () => {
      document.removeEventListener('visibilitychange', resume)
      window.removeEventListener('focus', resume)
      window.clearTimeout(timer)
      metadataFlight.current?.abort()
      metadataFlight.current = null
      inFlight.current?.abort()
      inFlight.current = null
    }
  }, [refreshMetadata])

  const validation = draft && metadata ? validateDraft(draft, metadata) : { errors: {} }
  const request = validation.request
  const edited = Boolean(submitted && JSON.stringify(submitted.request) !== JSON.stringify(request))

  async function run(payload: BasisRequest) {
    if (inFlight.current) return
    const controller = new AbortController()
    inFlight.current = controller
    setPending(true)
    setFailed(undefined)
    try {
      const response = await executeBasis(payload, controller.signal)
      if (controller.signal.aborted) return
      if (response.result) {
        const result = response.result
        const defaultDateChanged = result.combinations.some(group =>
          group.end_date === null && group.effective_window.end_date !== metadata?.previous_cffex_trading_day)
        setSubmitted(previous => ({ request: payload, result, defaultDateChanged, revision: (previous?.revision ?? 0) + 1 }))
        if (defaultDateChanged || result.execution_date !== metadata?.beijing_current_date) void refreshMetadata(true)
      } else {
        setFailed({ request: payload, error: response.error })
      }
    } catch {
      if (!controller.signal.aborted) setFailed({ request: payload, error: networkError })
    } finally {
      if (inFlight.current === controller) inFlight.current = null
      if (!controller.signal.aborted) setPending(false)
    }
  }

  return { metadata, metadataError, refreshMetadata, draft, setDraft, request, errors: validation.errors, submitted, edited, failed, pending, run }
}
