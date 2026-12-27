export interface ReconcileCheckInput {
  activeSessionId: string | undefined
  isMock: boolean
  isStreaming: boolean
  isLocalIncomplete: boolean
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

  if (wasBusy && !isNowBusy && (isStreaming || isLocalIncomplete)) {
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

export interface ThreeLayerStatusInput {
  activeSessionId: string | undefined
  isMock: boolean
  isOnline: boolean
  isSyncing: boolean
  statusError: boolean
  sessionStatusError: boolean
  telemetryError: boolean
  lastDataUpdatedMs: number | null
  nowMs: number
  staleThresholdMs?: number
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
    state: 'connected' | 'syncing' | 'disconnected' | 'stale'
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

function formatTimeShort(ms: number | null): string | null {
  if (!ms || !Number.isFinite(ms)) return null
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
  const staleThresholdMs = input.staleThresholdMs ?? 30_000
  const updatedAtText = formatTimeShort(input.lastDataUpdatedMs)

  // 1. Connection layer
  let connState: ThreeLayerStatus['connection']['state'] = 'connected'
  let connLabel = 'Đã kết nối'
  if (!input.isOnline || (input.statusError && input.sessionStatusError)) {
    connState = 'disconnected'
    connLabel = 'Mất kết nối'
  } else if (input.isSyncing) {
    connState = 'syncing'
    connLabel = 'Đang đồng bộ lại'
  } else if (
    input.telemetryError ||
    input.statusError ||
    input.sessionStatusError ||
    (input.lastDataUpdatedMs !== null &&
      input.nowMs - input.lastDataUpdatedMs > staleThresholdMs)
  ) {
    connState = 'stale'
    connLabel = 'Dữ liệu cũ'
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

    if (input.sessionStatusError && !input.serverSessionStatus) {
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
