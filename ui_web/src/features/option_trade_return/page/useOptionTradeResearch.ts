import { useEffect, useRef, useState } from 'react'
import {
  executeResearch, getMetadata, type OptionSchema, type ResearchMetadata, type ResearchRequest, type ResearchResult,
} from '../api/optionTradeReturn'
import { initialDraft, researchRequest, type ResearchDraft } from '../model/researchDraft'
import { colors, type GroupIdentities } from '../model/resultPresentation'

type Snapshot = { request: ResearchRequest; draft: ResearchDraft; mode: 'research' | 'trace' }
type Execution = { snapshot: Snapshot; result: ResearchResult; identities: GroupIdentities }

function isAbort(failure: unknown) {
  return failure instanceof Error && failure.name === 'AbortError'
}

function identify(result: ResearchResult, snapshot: Snapshot, previous?: GroupIdentities): GroupIdentities {
  const used = new Set(result.groups.flatMap(group => previous?.get(group.group_id)?.color ?? []))
  return new Map(result.groups.map((group, index) => {
    const color = previous?.get(group.group_id)?.color ?? colors.find(value => !used.has(value)) ?? colors[index % colors.length]
    used.add(color)
    return [group.group_id, {
      color,
      label: `组 ${index + 1} · ${group.name ?? snapshot.request.groups.find(item => item.group_id === group.group_id)?.name ?? group.group_id}`,
    }]
  }))
}

export function useOptionTradeResearch() {
  const [attempt, setAttempt] = useState(0)
  const [metadata, setMetadata] = useState<ResearchMetadata>()
  const [metadataFailure, setMetadataFailure] = useState<Error>()
  const [draft, setDraft] = useState<ResearchDraft>()
  const [execution, setExecution] = useState<Execution>()
  const [pending, setPending] = useState<Snapshot>()
  const [failure, setFailure] = useState<Error>()
  const active = useRef<AbortController | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    void getMetadata(controller.signal).then(value => {
      if (controller.signal.aborted) return
      const initial = initialDraft(value)
      setMetadata(value)
      setDraft(initial)
    }).catch(error => {
      if (!controller.signal.aborted && !isAbort(error)) setMetadataFailure(error)
    })
    return () => {
      controller.abort()
      active.current?.abort()
      active.current = null
    }
  }, [attempt])

  function retryMetadata() {
    setMetadataFailure(undefined)
    setAttempt(value => value + 1)
  }

  async function submit(snapshot: Snapshot) {
    if (active.current) return
    const controller = new AbortController()
    active.current = controller
    setFailure(undefined)
    setPending(snapshot)
    try {
      const result = await executeResearch(snapshot.request, controller.signal)
      if (active.current !== controller || controller.signal.aborted) return
      setExecution(previous => ({ snapshot, result, identities: identify(result, snapshot, previous?.identities) }))
    } catch (error) {
      if (active.current === controller && !controller.signal.aborted && !isAbort(error)) {
        setFailure(error instanceof Error ? error : new Error('研究请求失败。'))
      }
    } finally {
      if (active.current === controller) {
        active.current = null
        setPending(undefined)
      }
    }
  }

  function run() {
    if (!metadata || !draft || active.current) return
    try {
      void submit({ draft, request: researchRequest(draft, metadata), mode: 'research' })
    } catch (error) {
      setFailure(error instanceof Error ? error : new Error('研究配置无效。'))
    }
  }

  function runTrace(trace: OptionSchema['TraceBody']) {
    if (!execution) return
    const { request, draft } = execution.snapshot
    void submit({ draft, request: { ...request, trace }, mode: 'trace' })
  }

  return { metadata, metadataFailure, retryMetadata, draft, setDraft, execution, pending, failure, run, runTrace }
}
