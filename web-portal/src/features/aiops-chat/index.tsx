import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  ComposerPrimitive,
  ThreadPrimitive,
  useAui,
  useAuiState,
} from '@assistant-ui/react'
import {
  useOpenCodePermissions,
  useOpenCodeQuestions,
  useOpenCodeSession,
  useOpenCodeThreadState,
} from '@assistant-ui/react-opencode'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import {
  AlertTriangle,
  FileText,
  PanelRight,
  Paperclip,
  RefreshCw,
  SendHorizontal,
  ShieldAlert,
  Slash,
  Square,
  X,
} from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from '@/components/ui/popover'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import {
  adminApi,
  computeEffectiveContextLimit,
  fetchOpenCodeProviderLimits,
} from '@/lib/admin-api'
import { fileLibraryApi } from '@/lib/file-library-api'
import {
  ensureSessionScopeHydrated,
  getSessionDirectory,
  getSessionProvenanceScope,
  IS_ROUND_A_MOCK,
  OPENCODE_DIRECTORY,
  opencodeClient,
} from '@/lib/opencode-client'
import { mockOpenCodeServer } from '@/mocks/opencode-mock-fetch'
import {
  resolveThreeLayerStatus,
  syncCompletedWriteArtifacts,
  useChatRecovery,
  type SyncWriteArtifactsState,
  type ThreeLayerStatusInput,
} from './chat-recovery'
import {
  CATALOG_TABS,
  EvidenceSplitPanel,
  type LiveArtifactFile,
  type LiveKnowledgeTrace,
  type LiveTerminalCommand,
  type LiveTokenTotals,
  type PanelTabItem,
  type PanelTabKind,
} from './components/evidence-side-panel'
import {
  AssistantMessageView,
  OpenSidePanelContext,
  UserMessageView,
} from './components/message-parts'
import {
  normalizePolledPermission,
  normalizePolledQuestion,
  OpenCodeInteractionsBar,
} from './components/opencode-interactions'
import {
  buildTargetOptions,
  InlineMentionPopover,
  TargetPicker,
  type SelectedTarget,
} from './components/target-picker'

interface MentionTrigger {
  start: number
  end: number
  query: string
}

function findMentionTrigger(text: string, caret: number): MentionTrigger | null {
  const before = text.slice(0, caret)
  const match = before.match(/(?:^|\s)(@([^\s@]*))$/)
  if (!match) return null
  const fullToken = match[1]
  const query = match[2] ?? ''
  const start = caret - fullToken.length
  return { start, end: caret, query }
}

function renderComposerBackdrop(
  text: string,
  targets: SelectedTarget[]
): React.ReactNode {
  if (!targets.length || !text) return text
  const names = [...new Set(targets.map((t) => t.displayName))]
    .filter(Boolean)
    .sort((a, b) => b.length - a.length)
  if (!names.length) return text
  const escaped = names.map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
  const re = new RegExp(`(@(?:${escaped.join('|')}))(?=\\s|$|[.,!?;:])`, 'g')
  return text.split(re).map((part, idx) =>
    part.startsWith('@') && names.includes(part.slice(1)) ? (
      <mark
        key={`${idx}-${part}`}
        className='rounded-sm bg-sky-100 text-transparent'
      >
        {part}
      </mark>
    ) : (
      part
    )
  )
}
import {
  ALLOWED_ATTACHMENT_EXTENSIONS,
  consumeStagedReuseFiles,
  useChatAttachments,
} from './hooks/use-chat-attachments'

const SLASH_COMMANDS = [
  { cmd: '/plan', desc: 'Lập kế hoạch kiểm tra từng bước' },
  { cmd: '/compact', desc: 'Tóm tắt ngữ cảnh phiên hiện tại' },
  { cmd: '/skill', desc: 'Tra cứu kỹ năng vận hành phù hợp' },
]

export interface AiStateBadgeInput {
  isMock?: boolean
  activePermissionsCount: number
  activeQuestionsCount: number
  serverSessionStatus?: string
  isStreaming: boolean
  isSessionBusyOnServer: boolean
  runStateType?: string
  messageOrderLength: number
  lastMsg?: {
    info?: {
      role?: string
      finish?: string
      error?: unknown
      time?: { completed?: number }
    }
    parts?: Array<{
      type: string
      text?: string
      state?: { status?: string }
    }>
  }
}

export function resolveAiStateBadge(
  input: AiStateBadgeInput
): { label: string; className: string } | null {
  const {
    isMock = false,
    activePermissionsCount,
    activeQuestionsCount,
    serverSessionStatus,
    isStreaming,
    isSessionBusyOnServer,
    runStateType,
    messageOrderLength,
    lastMsg,
  } = input

  if (activePermissionsCount > 0) {
    return {
      label: 'Chờ phê duyệt',
      className: 'border-amber-200 bg-amber-50 text-amber-800',
    }
  }
  if (activeQuestionsCount > 0) {
    return {
      label: 'Chờ trả lời câu hỏi',
      className: 'border-blue-200 bg-blue-50 text-blue-700',
    }
  }
  if (serverSessionStatus === 'retry') {
    return {
      label: 'Đang thử lại (Retry)',
      className: 'border-amber-200 bg-amber-50 text-amber-800',
    }
  }
  if (isStreaming || isSessionBusyOnServer) {
    const parts = lastMsg?.parts ?? []
    const hasRunningTool = parts.some(
      (p) =>
        p.type === 'tool' &&
        (p.state?.status === 'running' || p.state?.status === 'pending')
    )
    if (hasRunningTool) {
      return {
        label: 'Đang thực thi công cụ',
        className: 'border-sky-200 bg-sky-50 text-sky-700',
      }
    }
    const hasReasoning = parts.some((p) => p.type === 'reasoning')
    const hasText = parts.some((p) => p.type === 'text' && (p.text ?? '').trim())
    if (hasReasoning && !hasText) {
      return {
        label: 'Đang suy luận',
        className: 'border-violet-200 bg-violet-50 text-violet-700',
      }
    }
    return {
      label: 'Đang phản hồi',
      className: 'border-sky-200 bg-sky-50 text-sky-700',
    }
  }
  if (
    lastMsg?.info?.role === 'assistant' &&
    lastMsg.info.error &&
    typeof lastMsg.info.error === 'object' &&
    (lastMsg.info.error as { name?: string }).name === 'MessageAbortedError'
  ) {
    return {
      label: 'Đã dừng (Aborted)',
      className: 'border-slate-200 bg-slate-100 text-slate-700',
    }
  }
  if (
    runStateType === 'error' ||
    (lastMsg?.info?.role === 'assistant' && Boolean(lastMsg.info.error))
  ) {
    return {
      label: 'Lỗi runtime',
      className: 'border-rose-200 bg-rose-50 text-rose-700',
    }
  }
  if (messageOrderLength > 0) {
    if (isMock) {
      return {
        label: 'Hoàn tất',
        className: 'border-emerald-200 bg-emerald-50 text-emerald-700',
      }
    }
    if (lastMsg?.info?.role !== 'assistant') {
      return {
        label: 'Chưa rõ (UNKNOWN)',
        className: 'border-slate-200 bg-slate-100 text-slate-600',
      }
    }
    const assistantInfo = lastMsg.info
    if (!assistantInfo.time?.completed) {
      return {
        label: 'Chưa rõ (UNKNOWN)',
        className: 'border-slate-200 bg-slate-100 text-slate-600',
      }
    }
    if (assistantInfo.finish === 'length') {
      return {
        label: 'Chưa hoàn thành (length)',
        className: 'border-amber-200 bg-amber-50 text-amber-800',
      }
    }
    const parts = lastMsg.parts ?? []
    let lastToolIdx = -1
    let lastTextIdx = -1
    for (let i = 0; i < parts.length; i += 1) {
      const p = parts[i]
      if (p.type === 'tool') {
        lastToolIdx = i
      } else if (p.type === 'text' && (p.text ?? '').trim().length > 0) {
        lastTextIdx = i
      }
    }
    // Preamble text before tool calls without a final text report after the last tool is NOT completed.
    if (
      assistantInfo.finish === 'tool-calls' ||
      (lastToolIdx >= 0 && lastTextIdx < lastToolIdx)
    ) {
      return {
        label: 'Đã chạy công cụ (chưa có báo cáo cuối)',
        className: 'border-amber-200 bg-amber-50 text-amber-800',
      }
    }
    if (lastTextIdx === -1) {
      return {
        label: 'Chưa rõ (UNKNOWN)',
        className: 'border-slate-200 bg-slate-100 text-slate-600',
      }
    }
    if (
      assistantInfo.finish &&
      assistantInfo.finish !== 'stop' &&
      assistantInfo.finish !== 'end_turn'
    ) {
      return {
        label: 'Chưa rõ (UNKNOWN)',
        className: 'border-slate-200 bg-slate-100 text-slate-600',
      }
    }
    return {
      label: 'Hoàn tất',
      className: 'border-emerald-200 bg-emerald-50 text-emerald-700',
    }
  }
  return null
}

export function AiopsChatPage() {
  const aui = useAui()
  const isRunning = useAuiState((s) => s.thread.isRunning)
  const runtimeRefresh = useAuiState(
    (s) =>
      (s.thread.extras as { refresh?: () => Promise<void> } | undefined)
        ?.refresh
  )
  const session = useOpenCodeSession()
  const threadState = useOpenCodeThreadState()
  const { pending: allPermissions } = useOpenCodePermissions()
  const allQuestions = useOpenCodeQuestions()
  const queryClient = useQueryClient()

  const [panelOpen, setPanelOpen] = useState(false)
  const [tabs, setTabs] = useState<PanelTabItem[]>([])
  const [activeTabId, setActiveTabId] = useState<string | null>(null)
  const [focusCommand, setFocusCommand] = useState<string | null>(null)

  const {
    liveCommands,
    liveFiles,
    liveTokens,
    liveJsonlLines,
    liveKnowledge,
    completedWriteArtifacts,
  } = useMemo(() => {
    const cmds: LiveTerminalCommand[] = []
    const files: LiveArtifactFile[] = []
    const writeArtifacts: Array<{
      partId: string
      messageId: string | null
      workspacePath: string
    }> = []
    const jsonl: string[] = []
    const knowledge: LiveKnowledgeTrace = {
      skillCalls: [],
      memoryReads: [],
      experienceReads: [],
    }
    let inputSum = 0
    let cacheReadSum = 0
    let outputSum = 0
    let reasoningSum = 0
    let hasInput = false
    let hasCacheRead = false
    let hasOutput = false
    let hasReasoning = false

    for (const msgId of threadState.messageOrder) {
      const msg = threadState.messagesById[msgId]
      if (!msg) continue
      const info = msg.info
      if (info) {
        jsonl.push(
          JSON.stringify({
            type: 'message',
            id: info.id,
            role: info.role,
            sessionID: info.sessionID,
            created: info.time?.created,
          })
        )
        if (info.role === 'assistant' && info.tokens) {
          if (typeof info.tokens.input === 'number') {
            inputSum += info.tokens.input
            hasInput = true
          }
          if (typeof info.tokens.cache?.read === 'number') {
            cacheReadSum += info.tokens.cache.read
            hasCacheRead = true
          }
          if (typeof info.tokens.output === 'number') {
            outputSum += info.tokens.output
            hasOutput = true
          }
          if (typeof info.tokens.reasoning === 'number') {
            reasoningSum += info.tokens.reasoning
            hasReasoning = true
          }
        }
      }

      for (const part of msg.parts) {
        if (part.type === 'tool') {
          const state = part.state
          const input = (state.input ?? {}) as Record<string, unknown>
          const cmd =
            typeof input.command === 'string'
              ? input.command
              : typeof input.query === 'string'
                ? input.query
                : part.tool
          const status: LiveTerminalCommand['status'] =
            state.status === 'error'
              ? 'error'
              : state.status === 'completed'
                ? 'completed'
                : 'running'
          const meta = (
            'metadata' in state ? state.metadata : undefined
          ) as Record<string, unknown> | undefined
          const exitCode =
            typeof meta?.exitCode === 'number' ? meta.exitCode : null
          const durationMs =
            typeof meta?.durationMs === 'number' ? meta.durationMs : undefined
          const startedAt =
            'time' in state && state.time && typeof state.time.start === 'number'
              ? state.time.start
              : undefined

          const rawStdout = typeof meta?.stdout === 'string' ? meta.stdout : ''
          const rawStderr = typeof meta?.stderr === 'string' ? meta.stderr : ''
          const rawCombined =
            state.status === 'completed' && typeof state.output === 'string'
              ? state.output
              : ''
          const errText =
            state.status === 'error' && typeof state.error === 'string'
              ? state.error
              : ''

          if (part.tool === 'skill') {
            const skillName =
              typeof input.name === 'string'
                ? input.name
                : typeof input.skill === 'string'
                  ? input.skill
                  : 'skill'
            knowledge.skillCalls.push({
              id: part.id,
              name: skillName,
              status,
              output: rawCombined || rawStdout || undefined,
            })
          } else if (part.tool === 'read') {
            const readPath =
              typeof input.filePath === 'string'
                ? input.filePath
                : typeof input.path === 'string'
                  ? input.path
                  : ''
            if (readPath) {
              if (
                readPath.includes('LongTermMEMORY') ||
                readPath.includes('harness_active/memory')
              ) {
                knowledge.memoryReads.push({
                  id: part.id,
                  path: readPath,
                  status,
                })
              } else if (
                readPath.includes('knowledge_teacher') ||
                readPath.includes('teacher_experiences')
              ) {
                knowledge.experienceReads.push({
                  id: part.id,
                  path: readPath,
                  provenance: 'teacher_candidate',
                  status,
                })
              } else if (
                readPath.includes('harness_library') ||
                readPath.includes('EXPERIENCE.md')
              ) {
                knowledge.experienceReads.push({
                  id: part.id,
                  path: readPath,
                  provenance: 'local_learned',
                  status,
                })
              }
            }
          } else if (
            (part.tool === 'write' || part.tool === 'edit') &&
            state.status === 'completed'
          ) {
            const writePath =
              typeof input.filePath === 'string'
                ? input.filePath.trim()
                : typeof input.path === 'string'
                  ? input.path.trim()
                  : ''
            if (writePath) {
              writeArtifacts.push({
                partId: part.id,
                messageId: info?.id ?? null,
                workspacePath: writePath,
              })
            }
          }

          cmds.push({
            id: part.id,
            command: cmd,
            status,
            exitCode,
            durationMs,
            startedAt,
            stdout: rawStdout,
            stderr: rawStderr || errText,
            combinedOutput: !rawStdout && !rawStderr ? rawCombined : undefined,
          })
          jsonl.push(
            JSON.stringify({
              type: 'tool',
              id: part.id,
              tool: part.tool,
              command: cmd,
              status,
              exitCode,
              durationMs,
            })
          )
        } else if (part.type === 'file') {
          files.push({
            id: part.id,
            filename: part.filename || 'artifact.json',
            mime: part.mime || 'application/json',
            url: part.url || '',
          })
          jsonl.push(
            JSON.stringify({
              type: 'file',
              id: part.id,
              filename: part.filename,
              mime: part.mime,
            })
          )
        }
      }
    }

    cmds.sort((a, b) => (a.startedAt ?? 0) - (b.startedAt ?? 0))

    const tokens: LiveTokenTotals = {
      input: hasInput ? inputSum : null,
      cacheRead: hasCacheRead ? cacheReadSum : null,
      output: hasOutput ? outputSum : null,
      reasoning: hasReasoning ? reasoningSum : null,
    }

    return {
      liveCommands: cmds,
      liveFiles: files,
      liveTokens: tokens,
      liveJsonlLines: jsonl,
      liveKnowledge: knowledge,
      completedWriteArtifacts: writeArtifacts,
    }
  }, [threadState.messageOrder, threadState.messagesById])

  const [showQuickApproval, setShowQuickApproval] = useState(IS_ROUND_A_MOCK)
  const [slashOpen, setSlashOpen] = useState(false)
  const [selectedTargets, setSelectedTargets] = useState<SelectedTarget[]>([])
  const [mentionTrigger, setMentionTrigger] = useState<MentionTrigger | null>(
    null
  )
  const [mentionIndex, setMentionIndex] = useState(0)
  const [draftText, setDraftText] = useState('')
  const [isDraggingFile, setIsDraggingFile] = useState(false)
  const textareaRef = useRef<HTMLTextAreaElement | null>(null)
  const isComposingRef = useRef(false)
  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const {
    attachments,
    rejectedFiles,
    addFiles,
    addReusedRecord,
    removeAttachment,
    clearAttachments,
    clearRejectedFiles,
    retryAttachment,
    prepareSubmissionPayload,
  } = useChatAttachments()

  useEffect(() => {
    const reused = consumeStagedReuseFiles()
    for (const rec of reused) {
      addReusedRecord(rec)
    }
  }, [addReusedRecord])

  const activeSessionId =
    session?.id ??
    threadState.sessionId ??
    (IS_ROUND_A_MOCK ? 'ses_demo_lab_01' : '')

  useEffect(() => {
    if (IS_ROUND_A_MOCK || typeof window === 'undefined') return
    if (!activeSessionId || activeSessionId.startsWith('__')) return
    try {
      window.sessionStorage?.setItem('aiops_active_session_id', activeSessionId)
      const url = new URL(window.location.href)
      if (url.searchParams.get('session') !== activeSessionId) {
        url.searchParams.set('session', activeSessionId)
        window.history.replaceState(null, '', url.toString())
      }
    } catch {
      // ignore storage/history errors
    }
  }, [activeSessionId])

  const openCatalogTab = useCallback((kind: PanelTabKind) => {
      const template = CATALOG_TABS[kind]
      setTabs((prev) => {
        if (prev.some((t) => t.id === template.id)) return prev
        return [...prev, template]
      })
      setActiveTabId(template.id)
      setPanelOpen(true)
    }, [])

  const openTerminalCommand = useCallback(
    (command: string) => {
      const template = CATALOG_TABS.terminal
      setTabs((prev) => {
        if (prev.some((t) => t.id === template.id)) return prev
        return [...prev, template]
      })
      setActiveTabId(template.id)
      setFocusCommand(command)
      setPanelOpen(true)
    },
    []
  )

  const closeTab = useCallback(
    (id: string) => {
      setTabs((prev) => {
        const next = prev.filter((t) => t.id !== id)
        if (next.length === 0) {
          setPanelOpen(false)
          setActiveTabId(null)
        } else if (activeTabId === id) {
          setActiveTabId(next[next.length - 1].id)
        }
        return next
      })
    },
    [activeTabId]
  )

  const toggleHeaderEvidence = useCallback(() => {
    if (panelOpen) {
      setPanelOpen(false)
      return
    }
    if (tabs.length === 0) {
      openCatalogTab('json')
    } else {
      setPanelOpen(true)
    }
  }, [openCatalogTab, panelOpen, tabs.length])

  const panelActions = useMemo(
    () => ({ openCatalogTab, openTerminalCommand }),
    [openCatalogTab, openTerminalCommand]
  )

  const {
    data: statusData,
    isError: isStatusError,
    isFetched: isStatusFetched,
  } = useQuery({
    queryKey: ['admin-status'],
    queryFn: () => adminApi.getStatus(),
    refetchInterval: () =>
      typeof document !== 'undefined' && document.visibilityState !== 'visible'
        ? false
        : 5000,
    refetchIntervalInBackground: false,
  })

  const { data: telemetry } = useQuery({
    queryKey: ['admin-telemetry'],
    queryFn: () => adminApi.getTelemetry(),
    staleTime: 15_000,
  })

  const {
    data: monitorTelemetry,
    isError: isTelemetryError,
    isFetched: isTelemetryFetched,
  } = useQuery({
    queryKey: ['admin-monitor-telemetry'],
    queryFn: () => adminApi.getMonitorTelemetry(),
    staleTime: 5_000,
    refetchInterval: () =>
      typeof document !== 'undefined' && document.visibilityState !== 'visible'
        ? false
        : 10_000,
    refetchIntervalInBackground: false,
  })

  const activeSessionModel = useMemo(() => {
    for (let i = threadState.messageOrder.length - 1; i >= 0; i--) {
      const m = threadState.messagesById[threadState.messageOrder[i]]
      if (m?.info?.role === 'assistant') {
        const info = m.info as { providerID?: string; modelID?: string }
        if (info.providerID && info.modelID) {
          return { providerID: info.providerID, modelID: info.modelID }
        }
      }
    }
    return {
      providerID: null,
      modelID: monitorTelemetry?.model || telemetry?.active_model || null,
    }
  }, [
    monitorTelemetry?.model,
    telemetry?.active_model,
    threadState.messageOrder,
    threadState.messagesById,
  ])

  const { data: providerLimits } = useQuery({
    queryKey: [
      'opencode-provider-context',
      activeSessionModel.providerID ?? '',
      activeSessionModel.modelID ?? '',
    ],
    enabled: !IS_ROUND_A_MOCK && Boolean(activeSessionModel.modelID),
    queryFn: () =>
      fetchOpenCodeProviderLimits(opencodeClient, activeSessionModel),
    staleTime: 60_000,
  })

  const effectiveContext = useMemo(
    () =>
      computeEffectiveContextLimit({
        providerContext: providerLimits?.context ?? null,
        strataContext: monitorTelemetry?.context_max_tokens ?? null,
      }),
    [providerLimits?.context, monitorTelemetry?.context_max_tokens]
  )

  const latestContextUsageTokens = useMemo(() => {
    for (let i = threadState.messageOrder.length - 1; i >= 0; i--) {
      const m = threadState.messagesById[threadState.messageOrder[i]]
      if (m?.info?.role === 'assistant' && m.info.tokens) {
        const inp = typeof m.info.tokens.input === 'number' ? m.info.tokens.input : 0
        const cacheR =
          typeof m.info.tokens.cache?.read === 'number' ? m.info.tokens.cache.read : 0
        if (inp + cacheR > 0) return inp + cacheR
      }
    }
    return null
  }, [threadState.messageOrder, threadState.messagesById])

  const { data: inventory } = useQuery({
    queryKey: ['admin-inventory'],
    queryFn: () => adminApi.listInventory(),
  })

  const lockState = statusData?.lock_state ?? 'unknown'
  const busySessionsCount = statusData?.opencode_busy_count ?? null
  const lockLabel =
    lockState === 'idle'
      ? busySessionsCount === null
        ? 'Chat sẵn sàng · Phiên chạy: Không rõ'
        : busySessionsCount > 0
          ? `Chat sẵn sàng · ${busySessionsCount} phiên đang chạy`
          : 'Chat sẵn sàng · 0 phiên đang chạy'
      : lockState === 'busy'
        ? 'Lock đang bận'
        : 'Không rõ'

  const lockBadgeClass =
    lockState === 'idle'
      ? busySessionsCount === null
        ? 'border-amber-200 bg-amber-50 text-amber-800'
        : busySessionsCount > 0
          ? 'border-sky-200 bg-sky-50 text-sky-700'
          : 'border-emerald-200 bg-emerald-50 text-emerald-700'
      : lockState === 'busy'
        ? 'border-rose-200 bg-rose-50 text-rose-700'
        : 'border-amber-200 bg-amber-50 text-amber-700'

  const missingLiveDirectory = !IS_ROUND_A_MOCK && !OPENCODE_DIRECTORY
  const isBusyLock =
    lockState === 'busy' ||
    (!IS_ROUND_A_MOCK && (lockState === 'unknown' || missingLiveDirectory))
  const isStreaming =
    isRunning || threadState.runState.type === 'streaming'

  const lastThreadMsgId =
    threadState.messageOrder[threadState.messageOrder.length - 1]
  const lastThreadMsg = lastThreadMsgId
    ? threadState.messagesById[lastThreadMsgId]
    : undefined
  const hasRunningToolInThread = Boolean(
    lastThreadMsg?.parts?.some(
      (p) =>
        p.type === 'tool' &&
        (p.state?.status === 'running' || p.state?.status === 'pending')
    )
  )

  const {
    data: polledPermissions = [],
    isFetched: isPolledPermissionsFetched,
    isError: isPolledPermissionsError,
  } = useQuery({
    queryKey: ['opencode-pending-permissions', activeSessionId ?? ''],
    enabled: !IS_ROUND_A_MOCK && Boolean(activeSessionId),
    queryFn: async () => {
      const res = await opencodeClient.permission.list()
      if (res.error || !Array.isArray(res.data)) {
        throw new Error('Failed to list permissions')
      }
      return res.data
        .map(normalizePolledPermission)
        .filter((x): x is NonNullable<typeof x> => x !== null)
    },
    refetchInterval:
      hasRunningToolInThread || allPermissions.length > 0 ? 2000 : 4000,
  })

  const {
    data: polledQuestions = [],
    isFetched: isPolledQuestionsFetched,
    isError: isPolledQuestionsError,
  } = useQuery({
    queryKey: ['opencode-pending-questions', activeSessionId ?? ''],
    enabled: !IS_ROUND_A_MOCK && Boolean(activeSessionId),
    queryFn: async () => {
      const res = await opencodeClient.question.list()
      if (res.error || !Array.isArray(res.data)) {
        throw new Error('Failed to list questions')
      }
      return res.data
        .map(normalizePolledQuestion)
        .filter((x): x is NonNullable<typeof x> => x !== null)
    },
    refetchInterval:
      hasRunningToolInThread || allQuestions.length > 0 ? 2000 : 4000,
  })

  const {
    data: sessionStatusMap,
    isError: isSessionStatusError,
    isFetched: isSessionStatusFetched,
  } = useQuery({
    queryKey: ['opencode-session-status', activeSessionId ?? ''],
    enabled: !IS_ROUND_A_MOCK && Boolean(activeSessionId),
    queryFn: async () => {
      const res = await opencodeClient.session.status()
      if (res.error || !res.data || typeof res.data !== 'object') {
        throw new Error('Failed to fetch OpenCode session status')
      }
      return res.data as Record<string, { type?: string }>
    },
    refetchInterval: () =>
      typeof document !== 'undefined' && document.visibilityState !== 'visible'
        ? false
        : hasRunningToolInThread || isStreaming
          ? 2000
          : 5000,
    refetchIntervalInBackground: false,
  })

  const isSessionBusyOnServer = Boolean(
    activeSessionId &&
      (sessionStatusMap?.[activeSessionId]?.type === 'busy' ||
        sessionStatusMap?.[activeSessionId]?.type === 'retry')
  )

  const activeSessionPermissions = useMemo(() => {
    if (!activeSessionId) return []
    const sseById = new Map<string, (typeof allPermissions)[number]>()
    for (const p of allPermissions) {
      if (p.sessionId === activeSessionId) sseById.set(p.id, p)
    }
    if (!IS_ROUND_A_MOCK && isPolledPermissionsFetched && !isPolledPermissionsError) {
      return polledPermissions
        .filter((p) => p.sessionId === activeSessionId)
        .map((p) => {
          const sse = sseById.get(p.id)
          if (!sse) return p
          const hasSseMeta = sse.metadata && Object.keys(sse.metadata).length > 0
          return {
            ...sse,
            ...p,
            metadata: hasSseMeta ? sse.metadata : p.metadata,
            toolInput: sse.toolInput ?? p.toolInput,
            title: sse.title ?? p.title,
          }
        })
    }
    const byId = new Map(sseById)
    for (const p of polledPermissions) {
      if (p.sessionId === activeSessionId && !byId.has(p.id)) byId.set(p.id, p)
    }
    return Array.from(byId.values())
  }, [
    activeSessionId,
    allPermissions,
    isPolledPermissionsError,
    isPolledPermissionsFetched,
    polledPermissions,
  ])

  const activeSessionQuestions = useMemo(() => {
    if (!activeSessionId) return []
    const sseById = new Map<string, (typeof allQuestions)[number]>()
    for (const q of allQuestions) {
      if (q.sessionID === activeSessionId) sseById.set(q.id, q)
    }
    if (!IS_ROUND_A_MOCK && isPolledQuestionsFetched && !isPolledQuestionsError) {
      return polledQuestions
        .filter((q) => q.sessionID === activeSessionId)
        .map((q) => sseById.get(q.id) ?? q)
    }
    const byId = new Map(sseById)
    for (const q of polledQuestions) {
      if (q.sessionID === activeSessionId && !byId.has(q.id)) byId.set(q.id, q)
    }
    return Array.from(byId.values())
  }, [
    activeSessionId,
    allQuestions,
    isPolledQuestionsError,
    isPolledQuestionsFetched,
    polledQuestions,
  ])

  const [isSubmitting, setIsSubmitting] = useState(false)
  const submittingRef = useRef(false)
  const activeSessionIdRef = useRef(activeSessionId)
  activeSessionIdRef.current = activeSessionId

  const currServerStatus = activeSessionId
    ? sessionStatusMap?.[activeSessionId]?.type
    : undefined

  const isLocalIncomplete = useMemo(() => {
    if (threadState.messageOrder.length === 0) return false
    if (lastThreadMsg?.info?.role === 'user') return true
    if (
      lastThreadMsg?.info?.role === 'assistant' &&
      !(lastThreadMsg.info as { time?: { completed?: number } }).time?.completed
    ) {
      return true
    }
    return false
  }, [lastThreadMsg, threadState.messageOrder.length])

  const activitySignature = useMemo(() => {
    const parts = lastThreadMsg?.parts ?? []
    let textLen = 0
    const toolStates: string[] = []
    for (const p of parts) {
      if (p.type === 'text' || p.type === 'reasoning') {
        textLen += (p.text ?? '').length
      } else if (p.type === 'tool') {
        toolStates.push(p.state?.status ?? '')
      }
    }
    const info = lastThreadMsg?.info as
      | { time?: { completed?: number }; finish?: string }
      | undefined
    return `${threadState.messageOrder.length}:${threadState.runState.type}:${parts.length}:${textLen}:${toolStates.join(',')}:${info?.time?.completed ?? ''}:${info?.finish ?? ''}:${activeSessionPermissions.length}:${activeSessionQuestions.length}`
  }, [
    activeSessionPermissions.length,
    activeSessionQuestions.length,
    lastThreadMsg,
    threadState.messageOrder.length,
    threadState.runState.type,
  ])

  const onAfterRefresh = useCallback(
    (sessionAtCall: string) => {
      void queryClient.invalidateQueries({
        queryKey: ['opencode-session-status', sessionAtCall],
      })
      void queryClient.invalidateQueries({
        queryKey: ['opencode-pending-permissions', sessionAtCall],
      })
      void queryClient.invalidateQueries({
        queryKey: ['opencode-pending-questions', sessionAtCall],
      })
    },
    [queryClient]
  )

  const { isOnline, isSyncing, triggerSafeRefresh } = useChatRecovery({
    activeSessionId: activeSessionId || undefined,
    isMock: IS_ROUND_A_MOCK,
    isStreaming,
    isSubmitting,
    isLocalIncomplete,
    currServerStatus,
    sessionStatusMapLoaded: isSessionStatusFetched && !isSessionStatusError,
    activitySignature,
    runtimeRefresh,
    onAfterRefresh,
  })

  const statusReachable = isStatusFetched
    ? !isStatusError && statusData?.api_reachable !== false
    : null
  const sessionStatusReachable = isSessionStatusFetched
    ? !isSessionStatusError
    : null
  const telemetryReachable = isTelemetryFetched
    ? !isTelemetryError && monitorTelemetry?.api_reachable !== false
    : null

  const threeLayerStatus = useMemo(
    () =>
      resolveThreeLayerStatus({
        activeSessionId: activeSessionId || undefined,
        isMock: IS_ROUND_A_MOCK,
        isOnline,
        isSyncing,
        statusReachable,
        sessionStatusReachable,
        telemetryReachable,
        metricsStale: monitorTelemetry?.metrics_stale ?? null,
        metricsStatus: monitorTelemetry?.metrics_status ?? null,
        sourceTimeIso: monitorTelemetry?.source_time ?? null,
        checkedAtIso: monitorTelemetry?.checked_at ?? null,
        modelName:
          activeSessionModel.modelID ||
          monitorTelemetry?.model ||
          telemetry?.active_model ||
          null,
        activeRequests: monitorTelemetry?.active_requests ?? null,
        parallelSlots: monitorTelemetry?.parallel ?? null,
        queuedRequests: monitorTelemetry?.queued_requests ?? null,
        livePhase: monitorTelemetry?.live_phase ?? null,
        promptRead: monitorTelemetry?.prompt_read ?? null,
        promptTotal: monitorTelemetry?.prompt_total ?? null,
        liveCorrelationSessionId:
          monitorTelemetry?.live_correlation_session_id ?? null,
        activePermissionsCount: activeSessionPermissions.length,
        activeQuestionsCount: activeSessionQuestions.length,
        serverSessionStatus: currServerStatus,
        isSubmitting,
        isStreaming,
        runStateType: threadState.runState.type,
        messageOrderLength: threadState.messageOrder.length,
        lastMsg: lastThreadMsg as ThreeLayerStatusInput['lastMsg'],
      }),
    [
      activeSessionId,
      activeSessionModel.modelID,
      activeSessionPermissions.length,
      activeSessionQuestions.length,
      currServerStatus,
      isOnline,
      isStreaming,
      isSubmitting,
      isSyncing,
      lastThreadMsg,
      monitorTelemetry?.active_requests,
      monitorTelemetry?.checked_at,
      monitorTelemetry?.live_correlation_session_id,
      monitorTelemetry?.live_phase,
      monitorTelemetry?.metrics_stale,
      monitorTelemetry?.metrics_status,
      monitorTelemetry?.model,
      monitorTelemetry?.parallel,
      monitorTelemetry?.prompt_read,
      monitorTelemetry?.prompt_total,
      monitorTelemetry?.queued_requests,
      monitorTelemetry?.source_time,
      sessionStatusReachable,
      statusReachable,
      telemetry?.active_model,
      telemetryReachable,
      threadState.messageOrder.length,
      threadState.runState.type,
    ]
  )

  const writeSyncStateRef = useRef<SyncWriteArtifactsState>({
    ackedKeys: new Set(),
    inFlightKeys: new Set(),
    attemptsByKey: new Map(),
  })
  useEffect(() => {
    if (IS_ROUND_A_MOCK || !activeSessionId || completedWriteArtifacts.length === 0) {
      return
    }
    let cancelled = false
    void (async () => {
      if (
        !getSessionProvenanceScope(activeSessionId) ||
        !getSessionDirectory(activeSessionId)
      ) {
        await ensureSessionScopeHydrated(activeSessionId)
      }
      if (cancelled) return
      const prov = getSessionProvenanceScope(activeSessionId)
      const dir = getSessionDirectory(activeSessionId)
      const res = await syncCompletedWriteArtifacts({
        sessionId: activeSessionId,
        artifacts: completedWriteArtifacts,
        state: writeSyncStateRef.current,
        provenanceScope: prov?.provenance_scope,
        evaluationScope: prov?.evaluation_scope,
        sessionDirectory: dir,
        defaultDirectory: OPENCODE_DIRECTORY,
        registerFn: (payload) => fileLibraryApi.registerArtifact(payload),
      })
      if (cancelled || res.ackedCount === 0) return
      void queryClient.invalidateQueries({
        queryKey: ['session-files', activeSessionId],
      })
      void queryClient.invalidateQueries({
        queryKey: ['file-library'],
      })
    })()
    return () => {
      cancelled = true
    }
  }, [activeSessionId, completedWriteArtifacts, queryClient])

  const turnStartMsRef = useRef<number | null>(null)
  const [elapsedSeconds, setElapsedSeconds] = useState<number | null>(null)

  useEffect(() => {
    if (!threeLayerStatus.session.isActive) {
      turnStartMsRef.current = null
      setElapsedSeconds(null)
      return
    }
    if (turnStartMsRef.current === null) {
      turnStartMsRef.current = Date.now()
      setElapsedSeconds(0)
    }
    const timer = window.setInterval(() => {
      const now = Date.now()
      if (turnStartMsRef.current !== null) {
        setElapsedSeconds(
          Math.max(0, Math.floor((now - turnStartMsRef.current) / 1000))
        )
      }
    }, 1000)
    return () => window.clearInterval(timer)
  }, [threeLayerStatus.session.isActive])

  const aiStateBadge = useMemo(() => {
    const lastId = threadState.messageOrder[threadState.messageOrder.length - 1]
    const lastMsg = lastId ? threadState.messagesById[lastId] : undefined
    const serverSessionStatus = activeSessionId
      ? sessionStatusMap?.[activeSessionId]?.type
      : undefined
    return resolveAiStateBadge({
      isMock: IS_ROUND_A_MOCK,
      activePermissionsCount: activeSessionPermissions.length,
      activeQuestionsCount: activeSessionQuestions.length,
      serverSessionStatus,
      isStreaming,
      isSessionBusyOnServer,
      runStateType: threadState.runState.type,
      messageOrderLength: threadState.messageOrder.length,
      lastMsg: lastMsg as AiStateBadgeInput['lastMsg'],
    })
  }, [
    activeSessionId,
    activeSessionPermissions.length,
    activeSessionQuestions.length,
    isSessionBusyOnServer,
    isStreaming,
    sessionStatusMap,
    threadState.messageOrder,
    threadState.messagesById,
    threadState.runState.type,
  ])

  const allTargetOptions = useMemo(
    () => buildTargetOptions(inventory?.groups ?? [], inventory?.systems ?? []),
    [inventory?.groups, inventory?.systems]
  )

  const filteredTargetOptions = useMemo(() => {
    if (!mentionTrigger) return []
    const q = mentionTrigger.query.trim().toLowerCase()
    if (!q) return allTargetOptions
    return allTargetOptions.filter((opt) => opt.searchText.includes(q))
  }, [allTargetOptions, mentionTrigger])

  const pendingAssetIdsRef = useRef<{
    ids: string[]
    sessionIdAtUpload: string
  } | null>(null)
  useEffect(() => {
    setSelectedTargets([])
    setMentionTrigger(null)
    setMentionIndex(0)
  }, [activeSessionId])

  useEffect(() => {
    const pending = pendingAssetIdsRef.current
    if (
      activeSessionId &&
      pending &&
      pending.ids.length > 0 &&
      pending.sessionIdAtUpload !== activeSessionId &&
      !IS_ROUND_A_MOCK
    ) {
      pendingAssetIdsRef.current = null
      void Promise.all(
        pending.ids.map((id) =>
          fileLibraryApi.reuseAsset(id, activeSessionId).catch(() => null)
        )
      ).then(() => {
        void queryClient.invalidateQueries({
          queryKey: ['session-files', activeSessionId],
        })
        void queryClient.invalidateQueries({
          queryKey: ['file-library'],
        })
      })
    }
  }, [activeSessionId, queryClient])

  const wasStreamingRef = useRef(false)
  useEffect(() => {
    if (wasStreamingRef.current && !isStreaming && activeSessionId) {
      void queryClient.invalidateQueries({
        queryKey: ['session-files', activeSessionId],
      })
      void queryClient.invalidateQueries({
        queryKey: ['file-library'],
      })
    }
    wasStreamingRef.current = isStreaming
  }, [activeSessionId, isStreaming, queryClient])

  const syncTargetsWithText = useCallback((nextText: string) => {
    setSelectedTargets((prev) => {
      const next = prev.filter((t) => nextText.includes(`@${t.displayName}`))
      return next.length === prev.length ? prev : next
    })
  }, [])

  const updateMentionFromCaret = useCallback(
    (nextText: string, caret: number | null) => {
      if (caret === null || isComposingRef.current) {
        return
      }
      const trigger = findMentionTrigger(nextText, caret)
      setMentionTrigger(trigger)
      setMentionIndex(0)
    },
    []
  )

  const insertMentionAtTrigger = useCallback(
    (opt: SelectedTarget) => {
      const el = textareaRef.current
      const trigger = mentionTrigger
      const caret = el?.selectionStart ?? draftText.length
      const start = trigger ? trigger.start : caret
      const end = trigger ? trigger.end : caret
      const before = draftText.slice(0, start)
      const after = draftText.slice(end)
      const inserted = `@${opt.displayName} `
      const nextText = `${before}${inserted}${after}`
      const nextCaret = before.length + inserted.length

      setDraftText(nextText)
      setSelectedTargets((prev) => {
        const deduped = prev.some(
          (s) => s.id === opt.id && s.kind === opt.kind
        )
          ? prev
          : [...prev, opt]
        return deduped.filter((t) => nextText.includes(`@${t.displayName}`))
      })
      setMentionTrigger(null)
      setMentionIndex(0)

      requestAnimationFrame(() => {
        if (textareaRef.current) {
          textareaRef.current.focus()
          textareaRef.current.setSelectionRange(nextCaret, nextCaret)
        }
      })
    },
    [draftText, mentionTrigger]
  )

  const handleTargetShortcutClick = useCallback(() => {
    const el = textareaRef.current
    const caret = el?.selectionStart ?? draftText.length
    const before = draftText.slice(0, caret)
    const after = draftText.slice(caret)
    const needsSpace = before.length > 0 && !/\s$/.test(before)
    const insert = needsSpace ? ' @' : '@'
    const nextText = `${before}${insert}${after}`
    const nextCaret = before.length + insert.length
    setDraftText(nextText)
    setMentionTrigger({ start: nextCaret - 1, end: nextCaret, query: '' })
    setMentionIndex(0)
    requestAnimationFrame(() => {
      if (textareaRef.current) {
        textareaRef.current.focus()
        textareaRef.current.setSelectionRange(nextCaret, nextCaret)
      }
    })
  }, [draftText])

  const handleSendWithTargets = useCallback(async () => {
    const trimmed = draftText.trim()
    if (
      (!trimmed && attachments.length === 0) ||
      isBusyLock ||
      isStreaming ||
      isSessionBusyOnServer ||
      submittingRef.current
    ) {
      return
    }
    submittingRef.current = true
    setIsSubmitting(true)
    const sessionAtSubmit = activeSessionId
    try {
      const activeTargets = selectedTargets.filter((t) =>
        trimmed.includes(`@${t.displayName}`)
      )
      const targetPrefix =
        activeTargets.length > 0
          ? `[Target được chọn từ danh mục: ${activeTargets.map((t) => `${t.label} (${t.kind}:${t.id})`).join(', ')}] `
          : ''
      let filePrefix = ''
      let fileParts: Array<{
        type: 'file'
        sourceType: 'id'
        data: string
        mimeType: string
        filename: string
      }> = []
      try {
        const sub = await prepareSubmissionPayload(sessionAtSubmit)
        if (activeSessionIdRef.current !== sessionAtSubmit) {
          toast.warning(
            'Đã chuyển phiên trong lúc tải tệp — giữ nguyên nháp để tránh gửi nhầm phiên.'
          )
          return
        }
        filePrefix = sub.contextPrefix
        fileParts = sub.fileParts
        if (sub.uploadedAssetIds.length > 0) {
          pendingAssetIdsRef.current = {
            ids: sub.uploadedAssetIds,
            sessionIdAtUpload: sessionAtSubmit,
          }
        }
      } catch (err) {
        toast.error(
          err instanceof Error
            ? err.message
            : 'Không thể đính kèm tệp. Dữ liệu nháp vẫn được giữ nguyên.'
        )
        return
      }

      aui.thread().append({
        role: 'user',
        content: [
          ...fileParts,
          {
            type: 'text',
            text: `${targetPrefix}${filePrefix}${trimmed || 'Đã đính kèm tập tin để phân tích.'}`,
          },
        ] as unknown as Array<{ type: 'text'; text: string }>,
      })
      setDraftText('')
      setSelectedTargets([])
      setMentionTrigger(null)
      setMentionIndex(0)
      clearAttachments()
    } finally {
      submittingRef.current = false
      setIsSubmitting(false)
    }
  }, [
    activeSessionId,
    attachments.length,
    aui,
    clearAttachments,
    draftText,
    isBusyLock,
    isSessionBusyOnServer,
    isStreaming,
    prepareSubmissionPayload,
    selectedTargets,
  ])

  return (
    <>
      <Header fixed className='border-b border-slate-200 bg-white'>
        <div className='flex w-full min-w-0 items-center justify-between gap-2'>
          <div className='flex min-w-0 flex-1 flex-wrap items-center gap-1.5 sm:gap-2'>
            <h1 className='shrink-0 text-sm font-semibold text-slate-900 sm:text-base'>
              Trợ lý AIOps
            </h1>
            <Badge
              variant='outline'
              title={lockLabel}
              className={`max-w-[120px] truncate px-2 py-0 text-[11px] font-normal opacity-90 sm:max-w-none ${lockBadgeClass}`}
            >
              {lockLabel}
            </Badge>
            {aiStateBadge && (
              <Badge
                variant='outline'
                className={`max-w-[110px] truncate px-2 py-0 text-[11px] font-normal opacity-85 sm:max-w-none ${aiStateBadge.className}`}
              >
                {aiStateBadge.label}
              </Badge>
            )}
          </div>
          <Button
            type='button'
            variant={panelOpen ? 'secondary' : 'outline'}
            size='sm'
            className='h-8 shrink-0 gap-1.5 border-slate-200 text-xs'
            onClick={toggleHeaderEvidence}
            aria-label='Mở bảng bằng chứng và tài nguyên'
          >
            <PanelRight className='size-3.5' />
            <span>Bằng chứng</span>
          </Button>
        </div>
      </Header>

      <Main fixed fluid className='flex flex-col bg-white p-0'>
        <div
          data-testid='chat-three-layer-status'
          className='flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-b border-slate-100 bg-slate-50/70 px-4 py-1.5 text-[11px] text-slate-600 md:px-6'
        >
          <div className='flex flex-wrap items-center gap-x-3 gap-y-1'>
            <span className='inline-flex items-center gap-1.5'>
              <span
                className={`size-1.5 rounded-full ${
                  threeLayerStatus.connection.state === 'connected'
                    ? 'bg-emerald-500'
                    : threeLayerStatus.connection.state === 'syncing'
                      ? 'bg-sky-500 animate-pulse'
                      : threeLayerStatus.connection.state === 'stale'
                        ? 'bg-amber-500'
                        : 'bg-rose-500'
                }`}
              />
              <span className='font-medium text-slate-700'>
                {threeLayerStatus.connection.label}
              </span>
              {threeLayerStatus.connection.updatedAtText && (
                <span className='text-slate-400'>
                  ({threeLayerStatus.connection.updatedAtText})
                </span>
              )}
              {!IS_ROUND_A_MOCK &&
                (threeLayerStatus.connection.state === 'disconnected' ||
                  threeLayerStatus.connection.state === 'stale') && (
                  <button
                    type='button'
                    onClick={() => void triggerSafeRefresh('manual_sync')}
                    className='inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-1.5 py-0 text-[10px] font-medium text-slate-700 hover:bg-slate-100'
                  >
                    <RefreshCw className='size-2.5' />
                    Đồng bộ
                  </button>
                )}
            </span>

            <span className='text-slate-300'>|</span>

            <span className='inline-flex flex-wrap items-center gap-1.5'>
              <span className='font-medium text-slate-700'>
                {threeLayerStatus.infra.model}
              </span>
              <span className='text-slate-400'>·</span>
              <span>{threeLayerStatus.infra.slotText}</span>
              {threeLayerStatus.infra.queuedText && (
                <>
                  <span className='text-slate-400'>·</span>
                  <span className='text-amber-700'>
                    {threeLayerStatus.infra.queuedText}
                  </span>
                </>
              )}
              {threeLayerStatus.infra.phaseText && (
                <>
                  <span className='text-slate-400'>·</span>
                  <span className='text-sky-700'>
                    {threeLayerStatus.infra.phaseText}
                  </span>
                </>
              )}
              <Link
                to='/monitor'
                className='ml-0.5 text-sky-700 underline-offset-2 hover:underline'
              >
                Monitor
              </Link>
            </span>
          </div>

          {threeLayerStatus.session.label && (
            <div className='flex flex-wrap items-center gap-1.5'>
              <span className='text-slate-400'>Phiên:</span>
              <span
                className={`font-medium ${
                  threeLayerStatus.session.tone === 'error'
                    ? 'text-rose-700'
                    : threeLayerStatus.session.tone === 'warning'
                      ? 'text-amber-700'
                      : threeLayerStatus.session.tone === 'success'
                        ? 'text-emerald-700'
                        : threeLayerStatus.session.tone === 'info'
                          ? 'text-sky-700'
                          : 'text-slate-700'
                }`}
              >
                {threeLayerStatus.session.label}
              </span>
              {threeLayerStatus.session.detail && (
                <span className='max-w-[260px] truncate text-slate-500'>
                  ({threeLayerStatus.session.detail})
                </span>
              )}
              {elapsedSeconds !== null && (
                <span className='font-mono text-[10px] text-slate-500'>
                  · {elapsedSeconds}s
                </span>
              )}
            </div>
          )}
        </div>
        <OpenSidePanelContext.Provider value={panelActions}>
          <div className='flex min-h-0 flex-1 overflow-hidden'>
            <ThreadPrimitive.Root className='flex min-w-0 flex-1 flex-col bg-white'>
              <ThreadPrimitive.Viewport className='flex-1 overflow-y-auto py-2'>
                <ThreadPrimitive.Empty>
                  <div className='flex h-full w-full flex-col items-center justify-center p-6 text-center'>
                    <h2 className='text-lg font-semibold text-slate-900'>
                      Trợ lý Vận hành AIOps Qwen4
                    </h2>
                    <p className='mt-1 max-w-xl text-sm text-slate-500'>
                      Chọn máy chủ mục tiêu bằng nút @ bên dưới hoặc nhập yêu
                      cầu kiểm tra hệ thống.
                    </p>
                  </div>
                </ThreadPrimitive.Empty>

                <ThreadPrimitive.Messages
                  components={{
                    UserMessage: UserMessageView,
                    AssistantMessage: AssistantMessageView,
                  }}
                />
              </ThreadPrimitive.Viewport>

              <div className='w-full px-4 md:px-6'>
                <OpenCodeInteractionsBar
                  ownerIngressVerified={
                    IS_ROUND_A_MOCK ||
                    statusData?.owner_ingress_verified === true
                  }
                  activeSessionId={activeSessionId}
                  hasRunningTool={hasRunningToolInThread}
                />
              </div>

              <div className='w-full border-t border-slate-100 bg-slate-50/60 px-4 py-2.5 md:px-6'>
                {isBusyLock && (
                  <div className='mb-2.5 flex items-center justify-between gap-2 rounded-lg border border-amber-200/80 bg-amber-50/90 px-3 py-1.5 text-xs text-amber-800'>
                    <div className='flex min-w-0 items-center gap-2'>
                      <AlertTriangle className='size-3.5 shrink-0 text-amber-600' />
                      <span className='truncate' title={statusData?.detail || ''}>
                        {missingLiveDirectory ? (
                          <>
                            Thiếu <code className='font-mono'>VITE_OPENCODE_DIRECTORY</code> (fail-closed).
                          </>
                        ) : lockState === 'busy' ? (
                          <>
                            Hạ tầng <strong>Đang bận</strong> — tạm khóa gửi{statusData?.detail ? ` (${statusData.detail})` : ''}.
                          </>
                        ) : (
                          <>
                            Chưa xác minh trạng thái sẵn sàng — tạm khóa gửi{statusData?.detail ? ` (${statusData.detail})` : ''}.
                          </>
                        )}
                      </span>
                    </div>
                    {!missingLiveDirectory && (
                      <Button
                        type='button'
                        size='sm'
                        variant='outline'
                        className='h-6 shrink-0 border-amber-300 bg-white px-2 text-[11px] text-amber-900 hover:bg-amber-100'
                        onClick={() =>
                          void queryClient.invalidateQueries({
                            queryKey: ['admin-status'],
                          })
                        }
                      >
                        Thử lại
                      </Button>
                    )}
                  </div>
                )}

                <div className='relative'>
                  <InlineMentionPopover
                    open={Boolean(mentionTrigger) && !isBusyLock}
                    query={mentionTrigger?.query ?? ''}
                    options={filteredTargetOptions}
                    selected={selectedTargets}
                    activeIndex={mentionIndex}
                    onHoverIndex={setMentionIndex}
                    onSelect={insertMentionAtTrigger}
                  />

                  <div
                    className={`overflow-hidden rounded-xl border bg-white transition-colors focus-within:border-slate-300 ${
                      isDraggingFile
                        ? 'border-blue-400 ring-2 ring-blue-100'
                        : 'border-slate-200'
                    }`}
                  onDragOver={(e) => {
                    e.preventDefault()
                    setIsDraggingFile(true)
                  }}
                  onDragLeave={() => setIsDraggingFile(false)}
                  onDrop={(e) => {
                    e.preventDefault()
                    setIsDraggingFile(false)
                    if (e.dataTransfer.files?.length) {
                      addFiles(e.dataTransfer.files)
                    }
                  }}
                >
                  {showQuickApproval && (
                    <div className='flex flex-wrap items-center justify-between gap-2 border-b border-amber-200 bg-amber-50/80 px-3 py-1.5 text-xs'>
                      <div className='flex items-center gap-1.5 text-amber-900'>
                        <ShieldAlert className='size-3.5 shrink-0 text-amber-600' />
                        <span>
                          Chờ xác nhận: chạy lệnh kiểm tra trên{' '}
                          <strong>Lab Linux 01</strong>
                        </span>
                      </div>
                      <div className='flex items-center gap-1.5'>
                        <Button
                          type='button'
                          size='sm'
                          className='h-6 bg-emerald-600 px-2.5 text-[11px] text-white hover:bg-emerald-700'
                          onClick={() => {
                            toast.success('Đã cho phép lệnh kiểm tra (Mock)')
                            setShowQuickApproval(false)
                          }}
                        >
                          Cho phép
                        </Button>
                        <Button
                          type='button'
                          size='sm'
                          variant='outline'
                          className='h-6 border-amber-300 bg-white px-2.5 text-[11px] text-amber-900 hover:bg-amber-100'
                          onClick={() => {
                            toast.info('Đã từ chối lệnh kiểm tra (Mock)')
                            setShowQuickApproval(false)
                          }}
                        >
                          Từ chối
                        </Button>
                      </div>
                    </div>
                  )}

                  <ComposerPrimitive.Root
                    className='px-3 py-2'
                    onSubmit={(e) => {
                      e.preventDefault()
                      void handleSendWithTargets()
                    }}
                  >
                    {rejectedFiles.length > 0 && (
                      <div className='mb-1.5 flex items-center justify-between gap-2 rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-xs text-rose-700'>
                        <span>
                          Tệp chưa hỗ trợ:{' '}
                          <strong>{rejectedFiles.join(', ')}</strong>
                        </span>
                        <button
                          type='button'
                          className='font-medium underline'
                          onClick={clearRejectedFiles}
                        >
                          Đóng
                        </button>
                      </div>
                    )}

                    {attachments.length > 0 && (
                      <div className='mb-1.5 flex flex-wrap gap-1.5'>
                        {attachments.map((att) => (
                          <div
                            key={att.id}
                            className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs ${
                              att.status === 'error'
                                ? 'border-rose-200 bg-rose-50 text-rose-800'
                                : 'border-slate-200 bg-slate-50 text-slate-700'
                            }`}
                          >
                            <FileText className='size-3.5 shrink-0 text-slate-500' />
                            <span className='max-w-[160px] truncate font-medium'>
                              {att.name}
                              {att.duplicateIndex
                                ? ` #${att.duplicateIndex}`
                                : ''}
                            </span>
                            <span className='text-[11px] text-slate-400'>
                              {att.sizeLabel}
                            </span>
                            <Badge
                              variant='outline'
                              className='border-slate-200 bg-white px-1 py-0 text-[10px] text-slate-500'
                            >
                              {att.status === 'uploading'
                                ? 'Đang upload'
                                : att.status === 'uploaded'
                                  ? 'Đã tải lên'
                                  : att.status === 'error'
                                    ? 'Lỗi upload'
                                    : IS_ROUND_A_MOCK
                                      ? 'Đã chọn (Mock)'
                                      : import.meta.env
                                            .VITE_ENABLE_LIVE_UPLOAD === 'true'
                                        ? 'Chờ upload'
                                        : 'Chỉ tên tệp'}
                            </Badge>
                            {att.status === 'error' && (
                              <button
                                type='button'
                                className='font-medium text-rose-700 underline hover:text-rose-900'
                                onClick={() => retryAttachment(att.id)}
                              >
                                Thử lại
                              </button>
                            )}
                            <button
                              type='button'
                              aria-label={`Gỡ tệp ${att.name}`}
                              className='rounded p-0.5 text-slate-400 hover:bg-slate-200/70 hover:text-slate-700'
                              onClick={() => removeAttachment(att.id)}
                            >
                              <X className='size-3' />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}

                    <input
                      ref={fileInputRef}
                      type='file'
                      multiple
                      accept={ALLOWED_ATTACHMENT_EXTENSIONS.join(',')}
                      className='hidden'
                      aria-label='Chọn tập tin đính kèm'
                      onChange={(e) => {
                        if (e.target.files?.length) {
                          addFiles(e.target.files)
                          e.target.value = ''
                        }
                      }}
                    />

                    <div className='relative w-full'>
                      <div
                        aria-hidden='true'
                        className='pointer-events-none min-h-[36px] w-full px-1 py-1 text-sm leading-5 whitespace-pre-wrap break-words text-transparent'
                      >
                        {renderComposerBackdrop(draftText, selectedTargets)}
                      </div>
                      <textarea
                        ref={textareaRef}
                        value={draftText}
                        disabled={isBusyLock}
                        rows={1}
                        placeholder={
                          isDraggingFile
                            ? 'Thả tập tin vào đây để đính kèm...'
                            : isBusyLock
                              ? 'Hệ thống đang bận — tạm khóa gửi tin nhắn...'
                              : 'Nhập lệnh hoặc câu hỏi AIOps... (gõ @ chọn mục tiêu, / gợi ý lệnh, hoặc kéo thả tệp)'
                        }
                        aria-label='Ô nhập nội dung hội thoại AIOps'
                        className='absolute inset-0 min-h-[36px] w-full resize-none border-0 bg-transparent px-1 py-1 text-sm leading-5 text-slate-900 caret-slate-900 placeholder:text-slate-400 outline-none disabled:cursor-not-allowed disabled:opacity-60'
                        onCompositionStart={() => {
                          isComposingRef.current = true
                        }}
                        onCompositionEnd={(e) => {
                          isComposingRef.current = false
                          const el = e.currentTarget
                          updateMentionFromCaret(el.value, el.selectionStart)
                        }}
                        onClick={(e) => {
                          updateMentionFromCaret(
                            e.currentTarget.value,
                            e.currentTarget.selectionStart
                          )
                        }}
                        onChange={(e) => {
                          const val = e.target.value
                          const caret = e.target.selectionStart
                          setDraftText(val)
                          syncTargetsWithText(val)
                          updateMentionFromCaret(val, caret)
                          if (val === '/') {
                            setSlashOpen(true)
                          }
                        }}
                        onPaste={(e) => {
                          const pastedFiles: File[] = []
                          const items = e.clipboardData?.items
                          if (items) {
                            for (const item of Array.from(items)) {
                              if (item.kind === 'file') {
                                const f = item.getAsFile()
                                if (f) {
                                  const ext =
                                    f.type === 'image/jpeg'
                                      ? 'jpg'
                                      : f.type === 'image/webp'
                                        ? 'webp'
                                        : 'png'
                                  const named =
                                    f.name && f.name !== 'image.png'
                                      ? f
                                      : new File(
                                          [f],
                                          `clipboard-${Date.now()}.${ext}`,
                                          { type: f.type || 'image/png' }
                                        )
                                  pastedFiles.push(named)
                                }
                              }
                            }
                          }
                          if (pastedFiles.length > 0) {
                            e.preventDefault()
                            addFiles(pastedFiles)
                          }
                        }}
                        onKeyDown={(e) => {
                          if (e.nativeEvent.isComposing || isComposingRef.current) {
                            return
                          }
                          if (mentionTrigger) {
                            if (e.key === 'ArrowDown') {
                              e.preventDefault()
                              if (filteredTargetOptions.length > 0) {
                                setMentionIndex(
                                  (i) => (i + 1) % filteredTargetOptions.length
                                )
                              }
                              return
                            }
                            if (e.key === 'ArrowUp') {
                              e.preventDefault()
                              if (filteredTargetOptions.length > 0) {
                                setMentionIndex(
                                  (i) =>
                                    (i - 1 + filteredTargetOptions.length) %
                                    filteredTargetOptions.length
                                )
                              }
                              return
                            }
                            if (e.key === 'Enter' && !e.shiftKey) {
                              e.preventDefault()
                              const chosen =
                                filteredTargetOptions[mentionIndex] ??
                                filteredTargetOptions[0]
                              if (chosen) {
                                insertMentionAtTrigger(chosen)
                              } else {
                                setMentionTrigger(null)
                              }
                              return
                            }
                            if (e.key === 'Escape') {
                              e.preventDefault()
                              setMentionTrigger(null)
                              return
                            }
                          }
                          if (e.key === 'Enter' && !e.shiftKey) {
                            e.preventDefault()
                            void handleSendWithTargets()
                          }
                        }}
                      />
                    </div>

                    <div className='mt-1.5 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-1.5'>
                      <div className='flex flex-wrap items-center gap-1'>
                        <TargetPicker
                          onShortcutClick={handleTargetShortcutClick}
                          disabled={isBusyLock}
                        />

                        <Button
                          type='button'
                          variant='ghost'
                          size='sm'
                          className='h-7 gap-1 px-2 text-xs text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                          aria-label='Đính kèm tập tin'
                          onClick={() => fileInputRef.current?.click()}
                        >
                          <Paperclip className='size-3.5' />
                          <span className='hidden sm:inline'>Đính kèm</span>
                        </Button>

                        <Popover open={slashOpen} onOpenChange={setSlashOpen}>
                          <PopoverTrigger asChild>
                            <Button
                              type='button'
                              variant='ghost'
                              size='sm'
                              className='h-7 gap-1 px-2 text-xs text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                              aria-label='Gợi ý lệnh nhanh'
                            >
                              <Slash className='size-3' />
                              <span className='hidden sm:inline'>Lệnh</span>
                            </Button>
                          </PopoverTrigger>
                          <PopoverContent className='w-64 p-1' align='start'>
                            {SLASH_COMMANDS.map((item) => (
                              <button
                                key={item.cmd}
                                type='button'
                                className='flex w-full flex-col rounded-md px-2.5 py-1.5 text-start text-xs hover:bg-slate-100'
                                onClick={() => {
                                  setDraftText((prev) =>
                                    prev === '/'
                                      ? `${item.cmd} `
                                      : `${item.cmd} ${prev}`
                                  )
                                  setSlashOpen(false)
                                }}
                              >
                                <span className='font-mono font-medium text-slate-900'>
                                  {item.cmd}
                                </span>
                                <span className='text-[11px] text-slate-500'>
                                  {item.desc}
                                </span>
                              </button>
                            ))}
                          </PopoverContent>
                        </Popover>

                        <Badge
                          variant='outline'
                          title={
                            effectiveContext.effectiveTokens
                              ? `Context hiệu lực: ${effectiveContext.effectiveTokens.toLocaleString('vi-VN')} tokens${
                                  effectiveContext.providerTokens
                                    ? ` · Provider: ${effectiveContext.providerTokens.toLocaleString('vi-VN')}`
                                    : ''
                                }${
                                  effectiveContext.strataTokens
                                    ? ` · Strata: ${effectiveContext.strataTokens.toLocaleString('vi-VN')}`
                                    : ''
                                }${
                                  providerLimits?.output
                                    ? ` · Output limit: ${providerLimits.output.toLocaleString('vi-VN')}`
                                    : ''
                                }${
                                  latestContextUsageTokens
                                    ? ` · Đang dùng: ${latestContextUsageTokens.toLocaleString('vi-VN')} tok`
                                    : ''
                                }`
                              : 'Chưa có dữ liệu context window từ runtime'
                          }
                          className={`px-1.5 py-0 font-mono text-[10px] font-normal ${
                            effectiveContext.isProviderCapped
                              ? 'border-amber-200 bg-amber-50 text-amber-800'
                              : 'border-slate-200 bg-slate-50 text-slate-500'
                          }`}
                        >
                          {activeSessionModel.modelID ||
                            monitorTelemetry?.model ||
                            telemetry?.active_model ||
                            'Unknown'}
                          {effectiveContext.effectiveTokens
                            ? ` · ${Math.round(effectiveContext.effectiveTokens / 1024)}K`
                            : ' · Unknown'}
                          {latestContextUsageTokens
                            ? ` (${Math.round(latestContextUsageTokens / 1024)}K used)`
                            : ''}
                          {effectiveContext.isProviderCapped ? ' (giới hạn provider)' : ''}
                        </Badge>
                      </div>

                      {isStreaming || isSessionBusyOnServer ? (
                        <Button
                          type='button'
                          size='sm'
                          className='h-7 gap-1.5 bg-rose-600 px-3 text-xs text-white hover:bg-rose-700'
                          onClick={async () => {
                            try {
                              aui.thread().cancelRun()
                            } catch {
                              // ignore runtime cancel error
                            }
                            if (!IS_ROUND_A_MOCK && activeSessionId) {
                              await opencodeClient.session
                                .abort({ sessionID: activeSessionId })
                                .catch(() => null)
                            }
                            void queryClient.invalidateQueries({
                              queryKey: ['opencode-pending-permissions'],
                            })
                            void queryClient.invalidateQueries({
                              queryKey: ['opencode-session-status'],
                            })
                            void queryClient.invalidateQueries({
                              queryKey: ['admin-status'],
                            })
                          }}
                        >
                          <Square className='size-3 fill-current' />
                          <span>Dừng</span>
                        </Button>
                      ) : (
                        <Button
                          type='button'
                          size='sm'
                          title={
                            isBusyLock
                              ? 'Tạm khóa gửi vì trạng thái hệ thống chưa sẵn sàng'
                              : !draftText.trim() && attachments.length === 0
                                ? 'Nhập nội dung hoặc đính kèm tệp để gửi'
                                : 'Gửi yêu cầu'
                          }
                          className={`h-7 gap-1.5 px-3 text-xs ${
                            (draftText.trim() || attachments.length > 0) &&
                            !isBusyLock
                              ? 'bg-slate-900 text-white hover:bg-slate-800'
                              : 'bg-slate-100 text-slate-400'
                          }`}
                          disabled={
                            isBusyLock ||
                            isSubmitting ||
                            isSessionBusyOnServer ||
                            (!draftText.trim() && attachments.length === 0)
                          }
                          onClick={() => void handleSendWithTargets()}
                        >
                          <SendHorizontal className='size-3.5' />
                          <span>Gửi</span>
                        </Button>
                      )}
                    </div>
                  </ComposerPrimitive.Root>
                </div>
                </div>
              </div>
            </ThreadPrimitive.Root>

            <EvidenceSplitPanel
              open={panelOpen}
              sessionId={activeSessionId}
              tabs={tabs}
              activeTabId={activeTabId}
              liveCommands={liveCommands}
              liveFiles={liveFiles}
              liveTokens={liveTokens}
              liveJsonlLines={liveJsonlLines}
              liveKnowledge={liveKnowledge}
              focusCommand={focusCommand}
              onClearFocusCommand={() => setFocusCommand(null)}
              onSelectTab={setActiveTabId}
              onCloseTab={closeTab}
              onOpenCatalogTab={openCatalogTab}
              onClosePanel={() => setPanelOpen(false)}
              telemetry={telemetry}
              statusData={statusData}
              onTriggerPermission={() => {
                if (!IS_ROUND_A_MOCK) return
                mockOpenCodeServer.triggerDemoPermission(activeSessionId)
              }}
              onTriggerQuestion={() => {
                if (!IS_ROUND_A_MOCK) return
                mockOpenCodeServer.triggerDemoQuestion(activeSessionId)
              }}
              onToggleLock={async () => {
                if (!IS_ROUND_A_MOCK) return
                const next =
                  statusData?.lock_state === 'busy'
                    ? 'unknown'
                    : statusData?.lock_state === 'unknown'
                      ? 'idle'
                      : 'busy'
                await adminApi.setMockLockState(next)
                await queryClient.invalidateQueries({
                  queryKey: ['admin-status'],
                })
              }}
              onToggleQuickApproval={() => setShowQuickApproval((v) => !v)}
            />
          </div>
        </OpenSidePanelContext.Provider>
      </Main>
    </>
  )
}
