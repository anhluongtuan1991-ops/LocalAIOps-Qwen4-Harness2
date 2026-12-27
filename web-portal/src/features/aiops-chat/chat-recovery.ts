import { useCallback, useEffect, useRef, useState } from 'react'

export interface ReconcileCheckInput {
  activeSessionId: string | undefined
  isMock: boolean
  isStreaming: boolean
  isLocalIncomplete: boolean
  turnPendingReconcile?: boolean
  prevServerStatus: string | undefined
  currServerStatus: string | undefined
  sessionStatusMapLoaded: boolean
  nowMs: number
  lastActivityMs: number
  lastRefreshMs: number
  idleGraceMs?: number
  stallIntervalMs?: number
}

export type ReconcileReason =
  | 'status_transition_to_idle'
  | 'local_incomplete_while_server_idle'
  | 'stream_stalled'

export function shouldReconcileSession(
  input: ReconcileCheckInput
): ReconcileReason | null {
  const {
    activeSessionId,
    isMock,
    isStreaming,
    isLocalIncomplete,
    turnPendingReconcile = false,
    prevServerStatus,
    currServerStatus,
    sessionStatusMapLoaded,
    nowMs,
    lastActivityMs,
    lastRefreshMs,
    idleGraceMs = 3000,
    stallIntervalMs = 10000,
  } = input

  if (isMock || !activeSessionId) return null

  const wasBusy =
    prevServerStatus === 'busy' || prevServerStatus === 'retry'
  const isNowBusy =
    currServerStatus === 'busy' || currServerStatus === 'retry'

  if (sessionStatusMapLoaded && !isNowBusy && (turnPendingReconcile || wasBusy)) {
    return 'status_transition_to_idle'
  }

  if (
    sessionStatusMapLoaded &&
    !isNowBusy &&
    (isStreaming || isLocalIncomplete) &&
    nowMs - lastActivityMs >= idleGraceMs &&
    nowMs - lastRefreshMs >= idleGraceMs
  ) {
    return 'local_incomplete_while_server_idle'
  }

  if (
    (isStreaming || isNowBusy) &&
    nowMs - lastActivityMs >= stallIntervalMs &&
    nowMs - lastRefreshMs >= stallIntervalMs
  ) {
    return 'stream_stalled'
  }

  return null
}

export interface UseChatRecoveryOptions {
  activeSessionId: string | undefined
  isMock: boolean
  isStreaming: boolean
  isSubmitting: boolean
  isLocalIncomplete: boolean
  currServerStatus: string | undefined
  sessionStatusMapLoaded: boolean
  activitySignature: string
  runtimeRefresh: (() => Promise<void>) | undefined
  onAfterRefresh?: (sessionId: string) => void
  cooldownMs?: number
}

export function useChatRecovery(options: UseChatRecoveryOptions) {
  const {
    activeSessionId,
    isMock,
    isStreaming,
    isSubmitting,
    isLocalIncomplete,
    currServerStatus,
    sessionStatusMapLoaded,
    activitySignature,
    runtimeRefresh,
    onAfterRefresh,
    cooldownMs = 1200,
  } = options

  const [isOnline, setIsOnline] = useState(() =>
    typeof navigator !== 'undefined' ? navigator.onLine : true
  )
  const [isSyncing, setIsSyncing] = useState(false)

  const activeSessionIdRef = useRef(activeSessionId)
  activeSessionIdRef.current = activeSessionId
  const currServerStatusRef = useRef(currServerStatus)
  currServerStatusRef.current = currServerStatus
  const isStreamingRef = useRef(isStreaming)
  isStreamingRef.current = isStreaming
  const onAfterRefreshRef = useRef(onAfterRefresh)
  onAfterRefreshRef.current = onAfterRefresh
  const runtimeRefreshRef = useRef(runtimeRefresh)
  runtimeRefreshRef.current = runtimeRefresh

  const lastActivityMsRef = useRef(Date.now())
  const lastRefreshMsRef = useRef(0)
  const refreshInFlightRef = useRef(false)
  const refreshBackoffMsRef = useRef(0)
  const prevServerStatusRef = useRef<string | undefined>(undefined)
  const turnPendingReconcileRef = useRef(false)
  const deferredTimerRef = useRef<number | null>(null)

  useEffect(() => {
    lastActivityMsRef.current = Date.now()
  }, [activeSessionId, activitySignature])

  useEffect(() => {
    if (
      !isMock &&
      activeSessionId &&
      (currServerStatus === 'busy' ||
        currServerStatus === 'retry' ||
        isStreaming ||
        isSubmitting)
    ) {
      turnPendingReconcileRef.current = true
    }
  }, [activeSessionId, currServerStatus, isMock, isStreaming, isSubmitting])

  const triggerSafeRefresh = useCallback(
    async (_reason: string): Promise<boolean> => {
      const sessionAtCall = activeSessionIdRef.current
      const refreshFn = runtimeRefreshRef.current
      if (isMock || !sessionAtCall || !refreshFn) {
        return false
      }
      if (refreshInFlightRef.current) {
        return false
      }
      const now = Date.now()
      const minWait = Math.max(cooldownMs, refreshBackoffMsRef.current)
      const elapsed = now - lastRefreshMsRef.current
      if (lastRefreshMsRef.current > 0 && elapsed < minWait) {
        if (
          deferredTimerRef.current === null &&
          typeof window !== 'undefined'
        ) {
          const delay = minWait - elapsed + 20
          deferredTimerRef.current = window.setTimeout(() => {
            deferredTimerRef.current = null
            if (turnPendingReconcileRef.current && activeSessionIdRef.current) {
              void triggerSafeRefresh('deferred_cooldown')
            }
          }, delay)
        }
        return false
      }

      refreshInFlightRef.current = true
      lastRefreshMsRef.current = now
      setIsSyncing(true)
      try {
        await refreshFn()
        if (activeSessionIdRef.current !== sessionAtCall) return false
        refreshBackoffMsRef.current = 0
        if (
          currServerStatusRef.current !== 'busy' &&
          currServerStatusRef.current !== 'retry' &&
          !isStreamingRef.current
        ) {
          turnPendingReconcileRef.current = false
        }
        onAfterRefreshRef.current?.(sessionAtCall)
        return true
      } catch {
        refreshBackoffMsRef.current =
          refreshBackoffMsRef.current === 0
            ? 2000
            : Math.min(refreshBackoffMsRef.current * 2, 15_000)
        return false
      } finally {
        refreshInFlightRef.current = false
        setIsSyncing(false)
      }
    },
    [cooldownMs, isMock]
  )

  useEffect(() => {
    if (typeof window === 'undefined') return
    const onOnline = () => {
      setIsOnline(true)
      void triggerSafeRefresh('network_online')
    }
    const onOffline = () => setIsOnline(false)
    const onVisibility = () => {
      if (document.visibilityState === 'visible') {
        void triggerSafeRefresh('visibility_resume')
      }
    }
    window.addEventListener('online', onOnline)
    window.addEventListener('offline', onOffline)
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      window.removeEventListener('online', onOnline)
      window.removeEventListener('offline', onOffline)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [triggerSafeRefresh])

  useEffect(() => {
    prevServerStatusRef.current = undefined
    turnPendingReconcileRef.current = false
    refreshBackoffMsRef.current = 0
    if (deferredTimerRef.current !== null && typeof window !== 'undefined') {
      window.clearTimeout(deferredTimerRef.current)
      deferredTimerRef.current = null
    }
    if (isMock || !activeSessionId) return
    const timer = window.setTimeout(() => {
      void triggerSafeRefresh('session_switch')
    }, 80)
    return () => window.clearTimeout(timer)
  }, [activeSessionId, isMock, triggerSafeRefresh])

  useEffect(() => {
    if (isMock || !activeSessionId) return
    const reason = shouldReconcileSession({
      activeSessionId,
      isMock,
      isStreaming,
      isLocalIncomplete,
      turnPendingReconcile: turnPendingReconcileRef.current,
      prevServerStatus: prevServerStatusRef.current,
      currServerStatus,
      sessionStatusMapLoaded,
      nowMs: Date.now(),
      lastActivityMs: lastActivityMsRef.current,
      lastRefreshMs: lastRefreshMsRef.current,
    })
    prevServerStatusRef.current = currServerStatus
    if (reason) {
      void triggerSafeRefresh(reason)
    }
  }, [
    activeSessionId,
    currServerStatus,
    isLocalIncomplete,
    isMock,
    isStreaming,
    sessionStatusMapLoaded,
    triggerSafeRefresh,
  ])

  useEffect(() => {
    const isServerBusy =
      currServerStatus === 'busy' || currServerStatus === 'retry'
    if (
      isMock ||
      !activeSessionId ||
      (!isStreaming && !isServerBusy && !isLocalIncomplete && !turnPendingReconcileRef.current)
    ) {
      return
    }
    const timer = window.setInterval(() => {
      if (
        typeof document !== 'undefined' &&
        document.visibilityState !== 'visible'
      ) {
        return
      }
      const reason = shouldReconcileSession({
        activeSessionId,
        isMock,
        isStreaming,
        isLocalIncomplete,
        turnPendingReconcile: turnPendingReconcileRef.current,
        prevServerStatus: prevServerStatusRef.current,
        currServerStatus,
        sessionStatusMapLoaded,
        nowMs: Date.now(),
        lastActivityMs: lastActivityMsRef.current,
        lastRefreshMs: lastRefreshMsRef.current,
      })
      if (reason) {
        void triggerSafeRefresh(reason)
      }
    }, 3000)
    return () => window.clearInterval(timer)
  }, [
    activeSessionId,
    currServerStatus,
    isLocalIncomplete,
    isMock,
    isStreaming,
    sessionStatusMapLoaded,
    triggerSafeRefresh,
  ])

  return {
    isOnline,
    isSyncing,
    triggerSafeRefresh,
  }
}

export interface ThreeLayerStatusInput {
  activeSessionId: string | undefined
  isMock: boolean
  isOnline: boolean
  isSyncing: boolean
  statusReachable: boolean | null
  sessionStatusReachable: boolean | null
  telemetryReachable: boolean | null
  metricsStale: boolean | null
  metricsStatus: string | null
  sourceTimeIso: string | null
  checkedAtIso: string | null
  // Infra layer
  modelName: string | null
  activeRequests: number | null
  parallelSlots: number | null
  queuedRequests: number | null
  livePhase: string | null
  promptRead: number | null
  promptTotal: number | null
  liveCorrelationSessionId: string | null
  // Session layer
  activePermissionsCount: number
  activeQuestionsCount: number
  serverSessionStatus: string | undefined
  isSubmitting: boolean
  isStreaming: boolean
  runStateType: string
  messageOrderLength: number
  lastMsg?: {
    info?: {
      role?: string
      finish?: string
      error?: unknown
      time?: { completed?: number }
    }
    parts?: Array<{
      type?: string
      text?: string
      tool?: string
      state?: {
        status?: string
        input?: Record<string, unknown>
      }
    }>
  }
}

export interface ThreeLayerStatus {
  connection: {
    state: 'connected' | 'syncing' | 'disconnected' | 'stale' | 'unknown'
    label: string
    updatedAtText: string | null
  }
  infra: {
    model: string
    slotText: string
    queuedText: string | null
    phaseText: string | null
  }
  session: {
    label: string | null
    detail: string | null
    tone: 'neutral' | 'info' | 'warning' | 'success' | 'error'
    isActive: boolean
  }
}

function formatIsoTimeShort(iso: string | null): string | null {
  if (!iso) return null
  const ms = Date.parse(iso)
  if (!Number.isFinite(ms)) return null
  try {
    return new Date(ms).toLocaleTimeString('vi-VN', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    })
  } catch {
    return null
  }
}

export function resolveThreeLayerStatus(
  input: ThreeLayerStatusInput
): ThreeLayerStatus {
  const updatedAtText =
    formatIsoTimeShort(input.sourceTimeIso) ??
    formatIsoTimeShort(input.checkedAtIso)

  // 1. Connection & Freshness layer (strictly separates reachability from telemetry freshness)
  let connState: ThreeLayerStatus['connection']['state'] = 'unknown'
  let connLabel = 'Chưa xác minh'
  if (input.isMock) {
    connState = 'connected'
    connLabel = 'Mock Vòng A'
  } else if (
    !input.isOnline ||
    (input.statusReachable === false && input.sessionStatusReachable === false)
  ) {
    connState = 'disconnected'
    connLabel = 'Mất kết nối'
  } else if (
    input.statusReachable === null &&
    input.sessionStatusReachable === null
  ) {
    connState = 'unknown'
    connLabel = 'Chưa xác minh'
  } else if (input.isSyncing) {
    connState = 'syncing'
    connLabel = 'Đang đồng bộ lại'
  } else if (input.statusReachable === false || input.sessionStatusReachable === false) {
    connState = 'stale'
    connLabel = 'Mất một phần trạng thái'
  } else if (
    input.telemetryReachable === false ||
    input.metricsStale === true ||
    input.metricsStatus === 'stale'
  ) {
    connState = 'stale'
    connLabel = 'Dữ liệu cũ'
  } else if (input.telemetryReachable === true && input.metricsStale === null) {
    connState = 'stale'
    connLabel = 'Đã kết nối (chưa rõ độ tươi)'
  } else {
    connState = 'connected'
    connLabel = 'Đã kết nối'
  }

  // 2. Infra layer (system-wide, never attributed to a specific session unless correlated)
  const model = input.modelName?.trim() || 'Chưa rõ'
  const slotText =
    input.activeRequests !== null && input.parallelSlots !== null
      ? `Slot: ${input.activeRequests}/${input.parallelSlots}`
      : input.parallelSlots !== null
        ? `Slot: ?/${input.parallelSlots}`
        : input.activeRequests !== null
          ? `Slot: ${input.activeRequests}/?`
          : 'Slot: Chưa rõ'

  const queuedText =
    typeof input.queuedRequests === 'number' && input.queuedRequests > 0
      ? `Hàng đợi: ${input.queuedRequests}`
      : null

  let phaseText: string | null = null
  if (input.livePhase === 'prefill') {
    phaseText =
      input.promptRead !== null && input.promptTotal !== null && input.promptTotal > 0
        ? `Hạ tầng: prefill (${input.promptRead}/${input.promptTotal})`
        : 'Hạ tầng: prefill'
  } else if (input.livePhase === 'decode' || input.livePhase === 'generating') {
    phaseText = 'Hạ tầng: đang sinh token'
  } else if (input.livePhase && input.livePhase !== 'idle') {
    phaseText = `Hạ tầng: ${input.livePhase}`
  }

  // 3. Session layer
  const isServerBusy = input.serverSessionStatus === 'busy'
  const isServerRetry = input.serverSessionStatus === 'retry'
  const parts = input.lastMsg?.parts ?? []

  if (input.activePermissionsCount > 0) {
    return {
      connection: { state: connState, label: connLabel, updatedAtText },
      infra: { model, slotText, queuedText, phaseText },
      session: {
        label: 'Chờ phê duyệt',
        detail: `${input.activePermissionsCount} yêu cầu quyền`,
        tone: 'warning',
        isActive: true,
      },
    }
  }

  if (input.activeQuestionsCount > 0) {
    return {
      connection: { state: connState, label: connLabel, updatedAtText },
      infra: { model, slotText, queuedText, phaseText },
      session: {
        label: 'Chờ trả lời câu hỏi',
        detail: `${input.activeQuestionsCount} câu hỏi`,
        tone: 'info',
        isActive: true,
      },
    }
  }

  if (isServerRetry) {
    return {
      connection: { state: connState, label: connLabel, updatedAtText },
      infra: { model, slotText, queuedText, phaseText },
      session: {
        label: 'Đang thử lại (Retry)',
        detail: null,
        tone: 'warning',
        isActive: true,
      },
    }
  }

  if (input.isSubmitting || input.isStreaming || isServerBusy) {
    const runningTool = parts.find(
      (p) =>
        p.type === 'tool' &&
        (p.state?.status === 'running' || p.state?.status === 'pending')
    )
    if (runningTool) {
      const desc =
        typeof runningTool.state?.input?.description === 'string'
          ? runningTool.state.input.description.trim()
          : null
      const toolLabel = desc || runningTool.tool || null
      return {
        connection: { state: connState, label: connLabel, updatedAtText },
        infra: { model, slotText, queuedText, phaseText },
        session: {
          label: 'Đang chạy công cụ',
          detail: toolLabel,
          tone: 'info',
          isActive: true,
        },
      }
    }

    const hasReasoning = parts.some(
      (p) => p.type === 'reasoning' && (p.text ?? '').trim().length > 0
    )
    const hasText = parts.some(
      (p) => p.type === 'text' && (p.text ?? '').trim().length > 0
    )
    if (hasReasoning && !hasText) {
      return {
        connection: { state: connState, label: connLabel, updatedAtText },
        infra: { model, slotText, queuedText, phaseText },
        session: {
          label: 'Đang suy luận',
          detail: null,
          tone: 'info',
          isActive: true,
        },
      }
    }

    if (hasText && input.lastMsg?.info?.role === 'assistant') {
      return {
        connection: { state: connState, label: connLabel, updatedAtText },
        infra: { model, slotText, queuedText, phaseText },
        session: {
          label: 'Đang nhận câu trả lời',
          detail: null,
          tone: 'info',
          isActive: true,
        },
      }
    }

    const isSessionCorrelatedPrefill =
      Boolean(input.activeSessionId) &&
      input.liveCorrelationSessionId === input.activeSessionId &&
      input.livePhase === 'prefill'

    return {
      connection: { state: connState, label: connLabel, updatedAtText },
      infra: { model, slotText, queuedText, phaseText },
      session: {
        label: isSessionCorrelatedPrefill
          ? 'Đang nạp context'
          : 'Đang gửi / Chờ phản hồi đầu tiên',
        detail: null,
        tone: 'info',
        isActive: true,
      },
    }
  }

  const assistantInfo = input.lastMsg?.info
  if (
    assistantInfo?.role === 'assistant' &&
    assistantInfo.error &&
    typeof assistantInfo.error === 'object' &&
    (assistantInfo.error as { name?: string }).name === 'MessageAbortedError'
  ) {
    return {
      connection: { state: connState, label: connLabel, updatedAtText },
      infra: { model, slotText, queuedText, phaseText },
      session: {
        label: 'Đã dừng (Aborted)',
        detail: null,
        tone: 'neutral',
        isActive: false,
      },
    }
  }

  if (
    input.runStateType === 'error' ||
    (assistantInfo?.role === 'assistant' && Boolean(assistantInfo.error))
  ) {
    return {
      connection: { state: connState, label: connLabel, updatedAtText },
      infra: { model, slotText, queuedText, phaseText },
      session: {
        label: 'Lỗi runtime',
        detail: null,
        tone: 'error',
        isActive: false,
      },
    }
  }

  if (input.messageOrderLength > 0) {
    if (input.isMock) {
      return {
        connection: { state: connState, label: connLabel, updatedAtText },
        infra: { model, slotText, queuedText, phaseText },
        session: {
          label: 'Hoàn tất',
          detail: null,
          tone: 'success',
          isActive: false,
        },
      }
    }

    if (input.sessionStatusReachable === false && !input.serverSessionStatus) {
      return {
        connection: { state: connState, label: connLabel, updatedAtText },
        infra: { model, slotText, queuedText, phaseText },
        session: {
          label: 'Chưa rõ (UNKNOWN)',
          detail: 'Mất kết nối trạng thái phiên',
          tone: 'neutral',
          isActive: false,
        },
      }
    }

    if (assistantInfo?.role !== 'assistant' || !assistantInfo.time?.completed) {
      return {
        connection: { state: connState, label: connLabel, updatedAtText },
        infra: { model, slotText, queuedText, phaseText },
        session: {
          label: 'Chưa rõ (UNKNOWN)',
          detail: null,
          tone: 'neutral',
          isActive: false,
        },
      }
    }

    if (assistantInfo.finish === 'length') {
      return {
        connection: { state: connState, label: connLabel, updatedAtText },
        infra: { model, slotText, queuedText, phaseText },
        session: {
          label: 'Chưa hoàn thành (length)',
          detail: null,
          tone: 'warning',
          isActive: false,
        },
      }
    }

    let lastToolIdx = -1
    let lastTextIdx = -1
    for (let i = 0; i < parts.length; i += 1) {
      const p = parts[i]
      if (p.type === 'tool') lastToolIdx = i
      else if (p.type === 'text' && (p.text ?? '').trim().length > 0) {
        lastTextIdx = i
      }
    }

    if (
      assistantInfo.finish === 'tool-calls' ||
      (lastToolIdx >= 0 && lastTextIdx < lastToolIdx)
    ) {
      return {
        connection: { state: connState, label: connLabel, updatedAtText },
        infra: { model, slotText, queuedText, phaseText },
        session: {
          label: 'Đã chạy công cụ (chưa có báo cáo cuối)',
          detail: null,
          tone: 'warning',
          isActive: false,
        },
      }
    }

    if (
      lastTextIdx === -1 ||
      (assistantInfo.finish &&
        assistantInfo.finish !== 'stop' &&
        assistantInfo.finish !== 'end_turn')
    ) {
      return {
        connection: { state: connState, label: connLabel, updatedAtText },
        infra: { model, slotText, queuedText, phaseText },
        session: {
          label: 'Chưa rõ (UNKNOWN)',
          detail: null,
          tone: 'neutral',
          isActive: false,
        },
      }
    }

    return {
      connection: { state: connState, label: connLabel, updatedAtText },
      infra: { model, slotText, queuedText, phaseText },
      session: {
        label: 'Hoàn tất',
        detail: null,
        tone: 'success',
        isActive: false,
      },
    }
  }

  return {
    connection: { state: connState, label: connLabel, updatedAtText },
    infra: { model, slotText, queuedText, phaseText },
    session: {
      label: null,
      detail: null,
      tone: 'neutral',
      isActive: false,
    },
  }
}

export interface WriteArtifactCandidate {
  partId: string
  messageId: string | null
  workspacePath: string
}

export interface SyncWriteArtifactsState {
  ackedKeys: Set<string>
  inFlightKeys: Set<string>
  attemptsByKey: Map<string, number>
}

export async function syncCompletedWriteArtifacts(params: {
  sessionId: string
  artifacts: WriteArtifactCandidate[]
  state: SyncWriteArtifactsState
  provenanceScope?: string
  evaluationScope?: string
  sessionDirectory?: string
  defaultDirectory?: string
  maxAttempts?: number
  registerFn: (payload: {
    session_id: string
    message_id?: string | null
    workspace_path: string
    provenance_scope?: string
    evaluation_scope?: string
    directory?: string
  }) => Promise<{ id: string; sha256?: string | null } | null>
}): Promise<{ ackedCount: number; failedKeys: string[]; skippedScope: boolean }> {
  const {
    sessionId,
    artifacts,
    state,
    provenanceScope,
    evaluationScope,
    sessionDirectory,
    defaultDirectory,
    maxAttempts = 2,
    registerFn,
  } = params

  if (!sessionId || artifacts.length === 0) {
    return { ackedCount: 0, failedKeys: [], skippedScope: false }
  }

  // Never copy/register unknown or evaluation artifacts without an authoritative resolved scope & directory
  if (!provenanceScope || provenanceScope === 'unknown') {
    return { ackedCount: 0, failedKeys: [], skippedScope: true }
  }
  if (
    provenanceScope === 'evaluation' &&
    (!sessionDirectory || (defaultDirectory && sessionDirectory === defaultDirectory))
  ) {
    return { ackedCount: 0, failedKeys: [], skippedScope: true }
  }

  const pending = artifacts.filter((art) => {
    const key = `${sessionId}:${art.partId}:${art.workspacePath}`
    const attempts = state.attemptsByKey.get(key) ?? 0
    return (
      !state.ackedKeys.has(key) &&
      !state.inFlightKeys.has(key) &&
      attempts < maxAttempts
    )
  })

  if (pending.length === 0) {
    return { ackedCount: 0, failedKeys: [], skippedScope: false }
  }

  for (const art of pending) {
    const key = `${sessionId}:${art.partId}:${art.workspacePath}`
    state.inFlightKeys.add(key)
    state.attemptsByKey.set(key, (state.attemptsByKey.get(key) ?? 0) + 1)
  }

  let ackedCount = 0
  const failedKeys: string[] = []

  await Promise.all(
    pending.map(async (art) => {
      const key = `${sessionId}:${art.partId}:${art.workspacePath}`
      try {
        const item = await registerFn({
          session_id: sessionId,
          message_id: art.messageId,
          workspace_path: art.workspacePath,
          ...(provenanceScope ? { provenance_scope: provenanceScope } : {}),
          ...(evaluationScope ? { evaluation_scope: evaluationScope } : {}),
          ...(sessionDirectory ? { directory: sessionDirectory } : {}),
        })
        if (item && item.id) {
          state.ackedKeys.add(key)
          ackedCount += 1
        } else {
          failedKeys.push(key)
        }
      } catch {
        failedKeys.push(key)
      } finally {
        state.inFlightKeys.delete(key)
      }
    })
  )

  return { ackedCount, failedKeys, skippedScope: false }
}
