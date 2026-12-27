import { useEffect, useState } from 'react'
import { render } from 'vitest-browser-react'
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { OpenCodeThreadController } from '@assistant-ui/react-opencode'
import {
  resolveThreeLayerStatus,
  shouldReconcileSession,
  useChatRecovery,
} from './chat-recovery'
import { parseAdminStatus } from '@/lib/admin-api'
import { resolveAiStateBadge } from './index'

type EventListener = (event: {
  type: string
  sessionId?: string
  properties: Record<string, unknown>
  raw?: unknown
}) => void

function createControlledTransport(
  initialSessions: Record<
    string,
    {
      title: string
      messages: Array<{
        info: Record<string, unknown>
        parts: Array<Record<string, unknown>>
      }>
      status?: { type: string }
      permissions?: Array<Record<string, unknown>>
      questions?: Array<Record<string, unknown>>
    }
  >
) {
  const listeners = new Set<EventListener>()
  const promptAsyncCalls: Array<{ sessionID: string; parts: unknown }> = []
  const sessionGetCalls: string[] = []
  const sessionMessagesCalls: string[] = []
  const permissionReplyCalls: Array<{ requestID: string; reply: string }> = []

  const client = {
    session: {
      get: vi.fn(async ({ sessionID }: { sessionID: string }) => {
        sessionGetCalls.push(sessionID)
        const s = initialSessions[sessionID]
        return { data: { id: sessionID, title: s?.title ?? 'Test' } }
      }),
      messages: vi.fn(async ({ sessionID }: { sessionID: string }) => {
        sessionMessagesCalls.push(sessionID)
        const s = initialSessions[sessionID]
        return { data: structuredClone(s?.messages ?? []) }
      }),
      promptAsync: vi.fn(async (args: { sessionID: string; parts: unknown }) => {
        promptAsyncCalls.push({ sessionID: args.sessionID, parts: args.parts })
        return { data: {} }
      }),
      status: vi.fn(async () => {
        const out: Record<string, { type: string }> = {}
        for (const [id, s] of Object.entries(initialSessions)) {
          if (s.status) out[id] = s.status
        }
        return { data: out }
      }),
      abort: vi.fn(async () => ({ data: true })),
    },
    permission: {
      list: vi.fn(async () => {
        const all: Array<Record<string, unknown>> = []
        for (const s of Object.values(initialSessions)) {
          if (s.permissions) all.push(...s.permissions)
        }
        return { data: all }
      }),
      reply: vi.fn(async (args: { requestID: string; reply: string }) => {
        permissionReplyCalls.push(args)
        return { data: true }
      }),
    },
    question: {
      list: vi.fn(async () => {
        const all: Array<Record<string, unknown>> = []
        for (const s of Object.values(initialSessions)) {
          if (s.questions) all.push(...s.questions)
        }
        return { data: all }
      }),
      reply: vi.fn(async () => ({ data: true })),
      reject: vi.fn(async () => ({ data: true })),
    },
  }

  const getEventSource = () => ({
    subscribe: (listener: EventListener) => {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
  })

  const emit = (event: Parameters<EventListener>[0]) => {
    for (const l of listeners) l(event)
  }

  return {
    client,
    getEventSource,
    emit,
    promptAsyncCalls,
    sessionGetCalls,
    sessionMessagesCalls,
    permissionReplyCalls,
  }
}

function MountedRecoveryHarness({
  controller,
  activeSessionId,
  currServerStatus,
  sessionStatusMapLoaded,
}: {
  controller: OpenCodeThreadController
  activeSessionId: string
  currServerStatus: string | undefined
  sessionStatusMapLoaded: boolean
}) {
  const [threadState, setThreadState] = useState(() => controller.getState())
  useEffect(() => {
    setThreadState(controller.getState())
    return controller.subscribe(() => setThreadState(controller.getState()))
  }, [controller])

  const lastId = threadState.messageOrder[threadState.messageOrder.length - 1]
  const lastMsg = lastId ? threadState.messagesById[lastId] : undefined
  const isLocalIncomplete = Boolean(
    threadState.messageOrder.length > 0 &&
      (lastMsg?.info?.role === 'user' ||
        (lastMsg?.info?.role === 'assistant' &&
          !(lastMsg.info as { time?: { completed?: number } }).time?.completed))
  )
  const isStreaming = threadState.runState.type === 'streaming'
  const parts = lastMsg?.parts ?? []
  const sig = `${threadState.messageOrder.length}:${threadState.runState.type}:${parts.length}:${parts.reduce((acc, p) => acc + ('text' in p && typeof p.text === 'string' ? p.text.length : 0), 0)}`

  useChatRecovery({
    activeSessionId,
    isMock: false,
    isStreaming,
    isSubmitting: false,
    isLocalIncomplete,
    currServerStatus,
    sessionStatusMapLoaded,
    activitySignature: sig,
    runtimeRefresh: () => controller.refresh(),
    cooldownMs: 50,
  })

  const finalText =
    lastMsg?.parts
      ?.map((p) => ('text' in p && typeof p.text === 'string' ? p.text : ''))
      .join('') ?? ''

  return <div data-testid="recovered-text">{finalText}</div>
}

describe('F01–F03 Chat Recovery, Mounted Hook, Core Status & Session Safety', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('F01: mounted useChatRecovery automatically reconciles when final metadata arrived (isStreaming=false, isLocalIncomplete=false) but final text delta was lost, without manual refresh or prompt replay', async () => {
    const sid = 'ses_f01_mounted'
    const sessions: Record<string, { title: string; messages: Array<{ info: Record<string, unknown>; parts: Array<Record<string, unknown>> }>; status?: { type: string } }> = {
      [sid]: {
        title: 'F01 Test',
        messages: [],
        status: { type: 'busy' },
      },
    }
    const transport = createControlledTransport(sessions)
    const controller = new OpenCodeThreadController(
      transport.client as never,
      transport.getEventSource as never,
      sid
    )
    const unsub = controller.subscribe(() => {})
    await controller.load()

    const screen = await render(
      <MountedRecoveryHarness
        controller={controller}
        activeSessionId={sid}
        currServerStatus="busy"
        sessionStatusMapLoaded={true}
      />
    )

    // Wait past initial session_switch refresh cooldown
    await new Promise((r) => setTimeout(r, 150))

    // Send 1 prompt
    await controller.sendMessage({
      role: 'user',
      content: [{ type: 'text', text: 'Kiểm tra F01' }],
      attachments: [],
    } as never)
    expect(transport.promptAsyncCalls).toHaveLength(1)

    // Simulate SSE: final metadata (time.completed + finish='stop') arrived,
    // making isStreaming=false & isLocalIncomplete=false, BUT final text delta was lost!
    transport.emit({
      type: 'message.updated',
      sessionId: sid,
      properties: {
        info: { id: 'msg_u1', sessionID: sid, role: 'user', time: { created: 1000 } },
      },
    })
    transport.emit({
      type: 'message.updated',
      sessionId: sid,
      properties: {
        info: {
          id: 'msg_a1',
          sessionID: sid,
          role: 'assistant',
          finish: 'stop',
          time: { created: 1001, completed: 1005 },
        },
      },
    })
    transport.emit({
      type: 'message.part.updated',
      sessionId: sid,
      properties: {
        part: {
          id: 'prt_t1',
          sessionID: sid,
          messageID: 'msg_a1',
          type: 'text',
          text: 'Đang kiểm...',
        },
      },
    })

    // Server persisted full text and transitioned to idle
    sessions[sid].messages = [
      {
        info: { id: 'msg_u1', sessionID: sid, role: 'user', time: { created: 1000 } },
        parts: [{ id: 'prt_u1', sessionID: sid, messageID: 'msg_u1', type: 'text', text: 'Kiểm tra F01' }],
      },
      {
        info: {
          id: 'msg_a1',
          sessionID: sid,
          role: 'assistant',
          finish: 'stop',
          time: { created: 1001, completed: 1005 },
        },
        parts: [
          {
            id: 'prt_t1',
            sessionID: sid,
            messageID: 'msg_a1',
            type: 'text',
            text: 'Đang kiểm... Kết quả cuối cùng đã lưu đầy đủ.',
          },
        ],
      },
    ]
    sessions[sid].status = undefined

    const messagesCallsBeforeTransition = transport.sessionMessagesCalls.length

    // Status poll transitions from busy -> undefined (idle)
    await screen.rerender(
      <MountedRecoveryHarness
        controller={controller}
        activeSessionId={sid}
        currServerStatus={undefined}
        sessionStatusMapLoaded={true}
      />
    )

    // Mounted hook MUST automatically trigger refresh() without test calling controller.refresh()
    await expect
      .element(screen.getByTestId('recovered-text'))
      .toHaveTextContent('Đang kiểm... Kết quả cuối cùng đã lưu đầy đủ.')

    expect(transport.sessionMessagesCalls.length).toBeGreaterThan(messagesCallsBeforeTransition)
    expect(transport.promptAsyncCalls).toHaveLength(1)
    expect(controller.getState().messageOrder).toEqual(['msg_u1', 'msg_a1'])

    // Verify it does NOT repeatedly refresh once completed
    const settledCalls = transport.sessionMessagesCalls.length
    await new Promise((r) => setTimeout(r, 200))
    expect(transport.sessionMessagesCalls.length).toBe(settledCalls)

    unsub()
    controller.dispose()
  })

  it('F01 unit: shouldReconcileSession returns status_transition_to_idle when turnPendingReconcile=true even if isStreaming=false & isLocalIncomplete=false', () => {
    const reason = shouldReconcileSession({
      activeSessionId: 'ses_test',
      isMock: false,
      isStreaming: false,
      isLocalIncomplete: false,
      turnPendingReconcile: true,
      prevServerStatus: 'busy',
      currServerStatus: undefined,
      sessionStatusMapLoaded: true,
      nowMs: 20000,
      lastActivityMs: 1000,
      lastRefreshMs: 0,
    })
    expect(reason).toBe('status_transition_to_idle')
  })

  it('F02: parseAdminStatus & resolveThreeLayerStatus never report Đã kết nối before first server data or mask stale Strata telemetry with fresh /status', () => {
    // 1. Exact Core payload with chat_live_exclusive=true, chat_busy_count=2, opencode_session_statuses.count=19
    const parsed = parseAdminStatus({
      ok: true,
      status: 'idle',
      chat_live_exclusive: true,
      opencode_serve_up: true,
      strata_up: true,
      parallel: 3,
      chat_busy_count: 2,
      ai_chat_status: 'busy',
      opencode_session_statuses: { status: 'ok', count: 19 },
      opencode_busy_sessions: ['ses_1', 'ses_2'],
      opencode_pending_permissions: { status: 'ok', count: 0 },
    })
    expect(parsed.lock_state).toBe('idle')
    expect(parsed.api_reachable).toBe(true)
    expect(parsed.opencode_busy_count).toBe(2)

    // 2. Network/HTTP failure -> api_reachable=false, unknown
    const failed = parseAdminStatus(null)
    expect(failed.api_reachable).toBe(false)
    expect(failed.lock_state).toBe('unknown')

    // 3. Before first successful server data -> 'Chưa xác minh' (NOT 'Đã kết nối')
    const baseInput = {
      activeSessionId: 'ses_a',
      isMock: false,
      isOnline: true,
      isSyncing: false,
      statusReachable: null,
      sessionStatusReachable: null,
      telemetryReachable: null,
      metricsStale: null,
      metricsStatus: null,
      sourceTimeIso: null,
      checkedAtIso: null,
      modelName: null,
      activeRequests: null,
      parallelSlots: null,
      queuedRequests: null,
      livePhase: null,
      promptRead: null,
      promptTotal: null,
      liveCorrelationSessionId: null,
      activePermissionsCount: 0,
      activeQuestionsCount: 0,
      serverSessionStatus: undefined,
      isSubmitting: false,
      isStreaming: false,
      runStateType: 'idle',
      messageOrderLength: 0,
    }
    const initial = resolveThreeLayerStatus(baseInput)
    expect(initial.connection.state).toBe('unknown')
    expect(initial.connection.label).toBe('Chưa xác minh')

    // 4. Fresh /status + /session/status, BUT Strata telemetry is stale -> 'Dữ liệu cũ'
    const staleTel = resolveThreeLayerStatus({
      activeSessionId: 'ses_a',
      isMock: false,
      isOnline: true,
      isSyncing: false,
      statusReachable: true,
      sessionStatusReachable: true,
      telemetryReachable: true,
      metricsStale: true,
      metricsStatus: 'stale',
      sourceTimeIso: '2026-12-27T02:00:00.000Z',
      checkedAtIso: '2026-12-27T03:00:00.000Z',
      modelName: 'qwen4-35b-a3b-compact',
      activeRequests: 2,
      parallelSlots: 3,
      queuedRequests: 1,
      livePhase: 'prefill',
      promptRead: 500,
      promptTotal: 2000,
      liveCorrelationSessionId: null,
      activePermissionsCount: 0,
      activeQuestionsCount: 0,
      serverSessionStatus: 'busy',
      isSubmitting: false,
      isStreaming: true,
      runStateType: 'streaming',
      messageOrderLength: 1,
      lastMsg: { info: { role: 'user' }, parts: [] },
    })
    expect(staleTel.connection.state).toBe('stale')
    expect(staleTel.connection.label).toBe('Dữ liệu cũ')
    expect(staleTel.infra.slotText).toBe('Slot: 2/3')
    expect(staleTel.infra.queuedText).toBe('Hàng đợi: 1')
    expect(staleTel.session.label).toBe('Đang gửi / Chờ phản hồi đầu tiên')

    // 5. Unknown freshness (metricsStale=null) -> 'Đã kết nối (chưa rõ độ tươi)'
    const unknownFresh = resolveThreeLayerStatus({
      ...baseInput,
      statusReachable: true,
      sessionStatusReachable: true,
      telemetryReachable: true,
      metricsStale: null,
      metricsStatus: 'ok',
    })
    expect(unknownFresh.connection.state).toBe('stale')
    expect(unknownFresh.connection.label).toBe('Đã kết nối (chưa rõ độ tươi)')
  })

  it('F01/F02 terminal states: Aborted, length, tool-calls, and lost session status', () => {
    expect(
      resolveAiStateBadge({
        activePermissionsCount: 0,
        activeQuestionsCount: 0,
        serverSessionStatus: undefined,
        isStreaming: false,
        isSessionBusyOnServer: false,
        runStateType: 'idle',
        messageOrderLength: 2,
        lastMsg: {
          info: { role: 'assistant', error: { name: 'MessageAbortedError' } },
        },
      })?.label
    ).toBe('Đã dừng (Aborted)')

    expect(
      resolveAiStateBadge({
        activePermissionsCount: 0,
        activeQuestionsCount: 0,
        serverSessionStatus: undefined,
        isStreaming: false,
        isSessionBusyOnServer: false,
        runStateType: 'idle',
        messageOrderLength: 2,
        lastMsg: {
          info: { role: 'assistant', finish: 'length', time: { completed: 10 } },
          parts: [{ type: 'text', text: 'partial' }],
        },
      })?.label
    ).toBe('Chưa hoàn thành (length)')

    expect(
      resolveAiStateBadge({
        activePermissionsCount: 0,
        activeQuestionsCount: 0,
        serverSessionStatus: undefined,
        isStreaming: false,
        isSessionBusyOnServer: false,
        runStateType: 'idle',
        messageOrderLength: 2,
        lastMsg: {
          info: { role: 'assistant', finish: 'tool-calls', time: { completed: 10 } },
          parts: [
            { type: 'text', text: 'Mở đầu...' },
            { type: 'tool', state: { status: 'completed' } },
          ],
        },
      })?.label
    ).toBe('Đã chạy công cụ (chưa có báo cáo cuối)')
  })
})
