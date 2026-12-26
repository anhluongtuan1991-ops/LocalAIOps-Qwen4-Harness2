import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  useOpenCodePermissions,
  useOpenCodeQuestions,
  useOpenCodeRuntimeExtras,
  useOpenCodeSession,
} from '@assistant-ui/react-opencode'
import { AlertCircle, HelpCircle, ShieldAlert } from 'lucide-react'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { adminApi } from '@/lib/admin-api'
import { IS_ROUND_A_MOCK, opencodeClient } from '@/lib/opencode-client'

type SqlInspectResult = {
  ok?: boolean
  endpoint_id?: string
  endpoint_name?: string
  system_name?: string
  database?: string
  protocol?: string
  operation_category?: string
  reason?: string
  risk?: string
  is_safe_read?: boolean
}

function redactSecrets(text: string): string {
  return text
    .replace(/(Bearer\s+)[A-Za-z0-9._-]+/gi, '$1[REDACTED]')
    .replace(/((?:password|passwd|secret|token|api[_-]?key)\s*[:=]\s*)([^\s'"]+)/gi, '$1[REDACTED]')
}

function extractInventoryEndpointId(
  perm: {
    toolInput?: unknown
    metadata: Record<string, unknown>
  },
  commandText: string
): string | null {
  const inputObj =
    perm.toolInput && typeof perm.toolInput === 'object'
      ? (perm.toolInput as Record<string, unknown>)
      : null
  const metaEndpoint =
    perm.metadata?.endpoint && typeof perm.metadata.endpoint === 'object'
      ? (perm.metadata.endpoint as Record<string, unknown>)
      : null
  const metaEid =
    typeof perm.metadata?.endpoint_id === 'string'
      ? perm.metadata.endpoint_id.trim()
      : typeof inputObj?.endpoint_id === 'string'
        ? inputObj.endpoint_id.trim()
        : typeof metaEndpoint?.id === 'string'
          ? metaEndpoint.id.trim()
          : ''
  if (metaEid) return metaEid
  const flagMatch = commandText.match(
    /(?:--endpoint|-e)\s+["']?([A-Za-z0-9_-]+)["']?/i
  )
  if (flagMatch?.[1]) return flagMatch[1]
  // Positional form: python3 -m runtime.inventory exec <endpoint_id> "..."
  const posMatch = commandText.match(
    /runtime\.inventory\s+exec(?:-ro|-rw)?\s+(?:--?[A-Za-z0-9_-]+(?:=\S+)?\s+)*["']?(ep_[A-Za-z0-9_-]+|[A-Za-z0-9_-]+)["']?/i
  )
  const candidate = posMatch?.[1]?.trim()
  if (candidate && !candidate.startsWith('-')) return candidate
  return null
}

function isSqlProtocol(protocol?: string | null): boolean {
  if (!protocol) return false
  const p = protocol.trim().toLowerCase()
  return p === 'sql server' || p === 'mssql' || p === 'postgresql' || p === 'postgres'
}

function formatPermissionCommand(perm: {
  patterns: readonly string[]
  toolInput?: unknown
  metadata: Record<string, unknown>
}): string {
  const inputObj =
    perm.toolInput && typeof perm.toolInput === 'object'
      ? (perm.toolInput as Record<string, unknown>)
      : null
  const cmd =
    typeof perm.metadata?.command === 'string'
      ? perm.metadata.command
      : typeof inputObj?.command === 'string'
        ? inputObj.command
        : ''
  if (cmd) return redactSecrets(cmd)
  if (perm.patterns.length > 0) {
    return redactSecrets(perm.patterns.join(', '))
  }
  if (perm.toolInput !== undefined) {
    return redactSecrets(JSON.stringify(perm.toolInput))
  }
  return ''
}

type OpenCodePermissionItem = ReturnType<typeof useOpenCodePermissions>['pending'][number]
type OpenCodeQuestionItem = ReturnType<typeof useOpenCodeQuestions>[number]

export function mergePermissionItems(
  existing: OpenCodePermissionItem | undefined,
  incoming: OpenCodePermissionItem
): OpenCodePermissionItem {
  if (!existing) return incoming
  const mergedMeta: Record<string, unknown> = { ...existing.metadata }
  for (const [k, val] of Object.entries(incoming.metadata ?? {})) {
    if (val !== undefined && val !== null && val !== '') {
      mergedMeta[k] = val
    }
  }
  const existingInput =
    existing.toolInput && typeof existing.toolInput === 'object'
      ? (existing.toolInput as Record<string, unknown>)
      : null
  const incomingInput =
    incoming.toolInput && typeof incoming.toolInput === 'object'
      ? (incoming.toolInput as Record<string, unknown>)
      : null
  const mergedToolInput =
    existingInput || incomingInput
      ? { ...(existingInput ?? {}), ...(incomingInput ?? {}) }
      : incoming.toolInput ?? existing.toolInput
  return {
    ...existing,
    ...incoming,
    metadata: mergedMeta,
    patterns:
      incoming.patterns.length > 0 ? incoming.patterns : existing.patterns,
    always: incoming.always.length > 0 ? incoming.always : existing.always,
    tool: incoming.tool ?? existing.tool,
    toolName: incoming.toolName || existing.toolName,
    toolInput: mergedToolInput,
    title: incoming.title || existing.title,
  }
}

export function normalizePolledPermission(
  value: unknown
): OpenCodePermissionItem | null {
  if (!value || typeof value !== 'object') return null
  const v = value as Record<string, unknown>
  const sessionId =
    typeof v.sessionID === 'string'
      ? v.sessionID
      : typeof v.session_id === 'string'
        ? v.session_id
        : null
  if (
    typeof v.id !== 'string' ||
    !sessionId ||
    typeof v.permission !== 'string'
  ) {
    return null
  }
  const metadata =
    v.metadata && typeof v.metadata === 'object'
      ? (v.metadata as Record<string, unknown>)
      : {}
  const titleVal = metadata.title ?? metadata.message ?? metadata.prompt
  const toolNameVal =
    metadata.toolName ?? metadata.tool ?? metadata.name ?? metadata.permission
  const toolInputVal =
    metadata.toolInput ?? metadata.input ?? metadata.args ?? metadata.arguments
  return {
    id: v.id,
    sessionId,
    permission: v.permission,
    patterns: Array.isArray(v.patterns)
      ? v.patterns.filter((x): x is string => typeof x === 'string')
      : [],
    metadata,
    always: Array.isArray(v.always)
      ? v.always.filter((x): x is string => typeof x === 'string')
      : [],
    tool: v.tool as OpenCodePermissionItem['tool'],
    toolName: typeof toolNameVal === 'string' ? toolNameVal : v.permission,
    toolInput: toolInputVal,
    title: typeof titleVal === 'string' ? titleVal : undefined,
    askedAt: Date.now(),
    raw: v as unknown as OpenCodePermissionItem['raw'],
  }
}

export function normalizePolledQuestion(
  value: unknown
): OpenCodeQuestionItem | null {
  if (!value || typeof value !== 'object') return null
  const v = value as Record<string, unknown>
  if (
    typeof v.id !== 'string' ||
    typeof v.sessionID !== 'string' ||
    !Array.isArray(v.questions)
  ) {
    return null
  }
  return {
    ...(v as unknown as OpenCodeQuestionItem),
    askedAt: Date.now(),
  }
}

export function OpenCodeInteractionsBar({
  ownerIngressVerified: _ownerIngressVerified = true,
  activeSessionId: propSessionId,
  hasRunningTool = false,
  onReplied,
}: {
  ownerIngressVerified?: boolean
  activeSessionId?: string
  hasRunningTool?: boolean
  onReplied?: () => void
}) {
  const queryClient = useQueryClient()
  const { pending: allPermissions, reply: replyPermission } =
    useOpenCodePermissions()
  const session = useOpenCodeSession()
  const rawQuestions = useOpenCodeQuestions()
  const [busyId, setBusyId] = useState<string | null>(null)
  const [settledIds, setSettledIds] = useState<Record<string, true>>({})
  const [errorById, setErrorById] = useState<Record<string, string>>({})
  const [inspectedById, setInspectedById] = useState<
    Record<string, SqlInspectResult>
  >({})
  const [inspectErrorById, setInspectErrorById] = useState<
    Record<string, string>
  >({})
  const inFlightRef = useRef<Set<string>>(new Set())
  const inspectedAttemptedRef = useRef<Set<string>>(new Set())

  const activeSessionId = session?.id ?? propSessionId

  const { data: inventoryData, isLoading: isInventoryLoading } = useQuery({
    queryKey: ['admin-inventory'],
    queryFn: () => adminApi.listInventory(),
    staleTime: 30_000,
  })

  const endpointsById = useMemo(() => {
    const map = new Map<
      string,
      {
        id: string
        system_id: string
        display_name?: string
        protocol: string
        host?: string
        port?: number
        database_name?: string
        system_name?: string
      }
    >()
    for (const sys of inventoryData?.systems ?? []) {
      const sysName = sys.display_name || sys.hostname
      for (const ep of sys.endpoints ?? []) {
        map.set(ep.id, {
          id: ep.id,
          system_id: ep.system_id,
          display_name: ep.display_name,
          protocol: ep.protocol,
          host: ep.address,
          port: ep.port,
          database_name: ep.database_name,
          system_name: sysName,
        })
      }
    }
    return map
  }, [inventoryData])

  const { data: polledPermissions = [] } = useQuery({
    queryKey: ['opencode-pending-permissions', activeSessionId ?? ''],
    enabled: !IS_ROUND_A_MOCK && Boolean(activeSessionId),
    queryFn: async () => {
      const res = await opencodeClient.permission.list()
      const items = Array.isArray(res.data) ? res.data : []
      return items
        .map(normalizePolledPermission)
        .filter((x): x is OpenCodePermissionItem => x !== null)
    },
    refetchInterval: hasRunningTool || allPermissions.length > 0 ? 2000 : 4000,
  })

  const { data: polledQuestions = [] } = useQuery({
    queryKey: ['opencode-pending-questions', activeSessionId ?? ''],
    enabled: !IS_ROUND_A_MOCK && Boolean(activeSessionId),
    queryFn: async () => {
      const res = await opencodeClient.question.list()
      const items = Array.isArray(res.data) ? res.data : []
      return items
        .map(normalizePolledQuestion)
        .filter((x): x is OpenCodeQuestionItem => x !== null)
    },
    refetchInterval: hasRunningTool || rawQuestions.length > 0 ? 2000 : 4000,
  })

  const permissions = useMemo(() => {
    if (!activeSessionId) return []
    const byId = new Map<string, OpenCodePermissionItem>()
    for (const p of allPermissions) {
      if (p.sessionId === activeSessionId && !settledIds[p.id]) {
        byId.set(p.id, mergePermissionItems(byId.get(p.id), p))
      }
    }
    for (const p of polledPermissions) {
      if (p.sessionId === activeSessionId && !settledIds[p.id]) {
        byId.set(p.id, mergePermissionItems(byId.get(p.id), p))
      }
    }
    return Array.from(byId.values())
  }, [activeSessionId, allPermissions, polledPermissions, settledIds])

  const missingToolLookupKeys = useMemo(() => {
    const keys: string[] = []
    for (const p of permissions) {
      const inp =
        p.toolInput && typeof p.toolInput === 'object'
          ? (p.toolInput as Record<string, unknown>)
          : null
      const hasDirect = [
        p.metadata?.description,
        inp?.description,
        p.metadata?.reason,
        inp?.reason,
        p.title,
      ].some((v) => typeof v === 'string' && v.trim().length > 0)
      const toolRef = p.tool as { messageID?: string; callID?: string } | undefined
      if (!hasDirect && toolRef?.messageID && toolRef?.callID) {
        keys.push(`${toolRef.messageID}:${toolRef.callID}`)
      }
    }
    return keys.sort().join(',')
  }, [permissions])

  const { data: toolCallInputByKey = {} } = useQuery({
    queryKey: ['opencode-perm-tool-lookup', activeSessionId, missingToolLookupKeys],
    enabled: !IS_ROUND_A_MOCK && Boolean(activeSessionId) && missingToolLookupKeys.length > 0,
    staleTime: 10000,
    retry: false,
    queryFn: async () => {
      if (!activeSessionId) return {}
      const res = await opencodeClient.session.messages({
        sessionID: activeSessionId,
      })
      const msgs = Array.isArray(res?.data) ? res.data : []
      const map: Record<string, Record<string, unknown>> = {}
      for (const m of msgs as Array<{
        info?: { id?: string; sessionID?: string }
        parts?: Array<{
          type?: string
          sessionID?: string
          messageID?: string
          callID?: string
          state?: { input?: Record<string, unknown> }
        }>
      }>) {
        const msgId = m.info?.id
        if (!msgId) continue
        if (m.info?.sessionID && m.info.sessionID !== activeSessionId) continue
        for (const pt of m.parts ?? []) {
          if (pt.type === 'tool' && pt.callID && pt.state?.input) {
            map[`${msgId}:${pt.callID}`] = pt.state.input
          }
        }
      }
      return map
    },
  })

  const questions = useMemo(() => {
    if (!activeSessionId) return []
    const byId = new Map<string, OpenCodeQuestionItem>()
    for (const q of rawQuestions) {
      if (q.sessionID === activeSessionId && !settledIds[q.id]) {
        byId.set(q.id, q)
      }
    }
    for (const q of polledQuestions) {
      if (q.sessionID === activeSessionId && !settledIds[q.id] && !byId.has(q.id)) {
        byId.set(q.id, q)
      }
    }
    return Array.from(byId.values())
  }, [activeSessionId, rawQuestions, polledQuestions, settledIds])

  const runSqlInspect = useCallback(async (permId: string, cmd: string) => {
    setInspectErrorById((prev) => {
      const next = { ...prev }
      delete next[permId]
      return next
    })
    try {
      const res = await fetch('/api/admin/sql/inspect', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify({ command: cmd }),
      })
      if (!res.ok) {
        setInspectErrorById((prev) => ({
          ...prev,
          [permId]: `Metadata SQL chưa khả dụng (HTTP ${res.status})`,
        }))
        return
      }
      const data = (await res.json()) as SqlInspectResult
      if (data && typeof data === 'object') {
        setInspectedById((prev) => ({ ...prev, [permId]: data }))
      }
    } catch {
      setInspectErrorById((prev) => ({
        ...prev,
        [permId]: 'Metadata SQL chưa khả dụng (lỗi kết nối)',
      }))
    }
  }, [])

  useEffect(() => {
    if (IS_ROUND_A_MOCK || permissions.length === 0 || isInventoryLoading) return
    for (const perm of permissions) {
      if (perm.permission !== 'bash') continue
      if (inspectedAttemptedRef.current.has(perm.id)) continue
      const cmd = formatPermissionCommand(perm)
      if (!/runtime\.inventory\s+exec(?:-ro|-rw)?\b/i.test(cmd)) continue
      const eid = extractInventoryEndpointId(perm, cmd)
      const invEp = eid ? endpointsById.get(eid) : undefined
      if (invEp && !isSqlProtocol(invEp.protocol)) {
        // SSH / HTTP / non-SQL endpoints must NOT trigger SQL Inspector
        inspectedAttemptedRef.current.add(perm.id)
        continue
      }
      inspectedAttemptedRef.current.add(perm.id)
      void runSqlInspect(perm.id, cmd)
    }
  }, [endpointsById, isInventoryLoading, permissions, runSqlInspect])

  if (permissions.length === 0 && questions.length === 0) {
    return null
  }

  const handlePermissionReply = async (
    permId: string,
    decision: 'once' | 'reject'
  ) => {
    if (inFlightRef.current.has(permId)) return
    inFlightRef.current.add(permId)
    setBusyId(permId)
    setErrorById((prev) => {
      const next = { ...prev }
      delete next[permId]
      return next
    })
    try {
      const inRuntime = allPermissions.some((p) => p.id === permId)
      if (inRuntime) {
        try {
          await replyPermission(permId, decision)
        } catch {
          await opencodeClient.permission.reply({
            requestID: permId,
            reply: decision,
          })
        }
      } else {
        await opencodeClient.permission.reply({
          requestID: permId,
          reply: decision,
        })
      }
      setSettledIds((prev) => ({ ...prev, [permId]: true }))
      void queryClient.invalidateQueries({
        queryKey: ['opencode-pending-permissions'],
      })
      void queryClient.invalidateQueries({
        queryKey: ['opencode-session-status'],
      })
      void queryClient.invalidateQueries({
        queryKey: ['admin-status'],
      })
      onReplied?.()
    } catch (err) {
      const rawMsg = err instanceof Error && err.message ? err.message : ''
      const lower = rawMsg.toLowerCase()
      const msg = lower.includes('expired')
        ? 'Yêu cầu phê duyệt đã hết hạn trên máy chủ.'
        : lower.includes('not found') || lower.includes('404')
          ? 'Yêu cầu phê duyệt không còn tồn tại hoặc đã được xử lý trên máy chủ.'
          : rawMsg ||
            'Không thể gửi phản hồi phê duyệt (máy chủ từ chối hoặc mất kết nối).'
      setErrorById((prev) => ({ ...prev, [permId]: msg }))
      void queryClient.invalidateQueries({
        queryKey: ['opencode-pending-permissions'],
      })
      void queryClient.invalidateQueries({
        queryKey: ['opencode-session-status'],
      })
      void queryClient.invalidateQueries({
        queryKey: ['admin-status'],
      })
    } finally {
      inFlightRef.current.delete(permId)
      setBusyId((curr) => (curr === permId ? null : curr))
    }
  }

  return (
    <div className='space-y-2 border-t bg-muted/30 px-4 py-3'>
      {permissions.map((perm) => {
        const isBusy = busyId === perm.id
        const commandText = formatPermissionCommand(perm)
        const toolInputObj =
          perm.toolInput && typeof perm.toolInput === 'object'
            ? (perm.toolInput as Record<string, unknown>)
            : null
        const eid = extractInventoryEndpointId(perm, commandText)
        const invEp = eid ? endpointsById.get(eid) : undefined
        const rawInspect = inspectedById[perm.id]
        const inspectIsNonSql = Boolean(
          rawInspect?.protocol && !isSqlProtocol(rawInspect.protocol)
        )
        const inspect = inspectIsNonSql ? undefined : rawInspect
        const protocolLabel =
          invEp?.protocol ??
          (rawInspect?.protocol && rawInspect.protocol !== 'unknown'
            ? rawInspect.protocol
            : null)

        const invTarget = invEp
          ? `${invEp.system_name ?? ''}${
              invEp.system_name && invEp.display_name ? ' / ' : ''
            }${invEp.display_name ?? invEp.id}${
              invEp.database_name && isSqlProtocol(invEp.protocol)
                ? ` (${invEp.database_name})`
                : invEp.host
                  ? ` (${invEp.host}${invEp.port ? `:${invEp.port}` : ''})`
                  : ''
            }`
          : null

        const inspectedTarget =
          inspect && (inspect.system_name || inspect.endpoint_name)
            ? `${inspect.system_name ?? ''}${
                inspect.system_name && inspect.endpoint_name ? ' / ' : ''
              }${inspect.endpoint_name ?? ''}${
                inspect.database ? ` (${inspect.database})` : ''
              }`
            : null
        const targetText =
          invTarget ??
          inspectedTarget ??
          (typeof perm.metadata?.target === 'string'
            ? perm.metadata.target
            : typeof perm.metadata?.host === 'string'
              ? perm.metadata.host
              : null)
        const opCategory =
          typeof inspect?.operation_category === 'string' &&
          inspect.operation_category
            ? inspect.operation_category
            : typeof perm.metadata?.operation_category === 'string'
              ? perm.metadata.operation_category
              : null
        const toolRef = perm.tool as { messageID?: string; callID?: string } | undefined
        const matchedToolInput =
          toolRef?.messageID && toolRef?.callID
            ? toolCallInputByKey[`${toolRef.messageID}:${toolRef.callID}`]
            : undefined
        // Mục đích của AI: chỉ lấy từ model (metadata.description, toolInput.description, matched tool call), tuyệt đối không lấy từ inspect.reason.
        const aiPurposeCandidate = [
          perm.metadata?.description,
          toolInputObj?.description,
          matchedToolInput?.description,
          perm.metadata?.reason,
          toolInputObj?.reason,
          matchedToolInput?.reason,
          perm.title,
        ].find((v): v is string => typeof v === 'string' && v.trim().length > 0)
        const aiPurposeText = aiPurposeCandidate
          ? redactSecrets(aiPurposeCandidate.trim())
          : 'Chưa có mô tả mục đích từ AI'

        // Phạm vi / tác động kỹ thuật: tách riêng từ SQL Inspector hoặc metadata kỹ thuật.
        const technicalImpactText =
          typeof inspect?.reason === 'string' && inspect.reason.trim().length > 0
            ? inspect.reason.trim()
            : null

        const rawRisk =
          typeof inspect?.risk === 'string' && inspect.risk
            ? inspect.risk
            : typeof perm.metadata?.risk === 'string'
              ? perm.metadata.risk
              : null
        const riskText =
          rawRisk && rawRisk !== 'Unsupported SQL protocol' ? rawRisk : null
        const inspectErr = invEp && !isSqlProtocol(invEp.protocol) ? undefined : inspectErrorById[perm.id]
        const errMsg = errorById[perm.id]
        const showToolNameBadge = Boolean(
          perm.toolName &&
            perm.toolName.trim().toLowerCase() !==
              perm.permission.trim().toLowerCase()
        )
        const serverStatusLabel =
          typeof perm.metadata?.status === 'string' &&
          perm.metadata.status.toLowerCase() === 'expired'
            ? 'Đã hết hạn'
            : 'Đang chờ phê duyệt'

        return (
          <Alert key={perm.id} className='border-amber-300 bg-amber-50/70'>
            <ShieldAlert className='size-4 text-amber-700' />
            <AlertTitle className='flex flex-wrap items-center gap-2 text-sm text-amber-950'>
              <span>Yêu cầu cấp quyền thực thi</span>
              <Badge variant='outline' className='font-mono text-xs'>
                {perm.permission}
              </Badge>
              {showToolNameBadge && (
                <Badge variant='outline' className='font-mono text-[11px]'>
                  {perm.toolName}
                </Badge>
              )}
              {protocolLabel && (
                <Badge
                  variant='outline'
                  className='border-sky-300 bg-sky-50 font-mono text-[11px] text-sky-800'
                >
                  {protocolLabel}
                </Badge>
              )}
              {opCategory && (
                <Badge
                  variant='outline'
                  className='border-rose-300 bg-rose-50 font-mono text-[11px] text-rose-800'
                >
                  {opCategory}
                </Badge>
              )}
              <Badge
                variant='outline'
                className='border-amber-300 bg-amber-100/70 text-[11px] text-amber-900'
              >
                {serverStatusLabel}
              </Badge>
            </AlertTitle>
            <AlertDescription className='mt-1.5 space-y-2 text-xs text-amber-900'>
              <div className='flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-amber-800'>
                <span>
                  Phiên: <code className='font-mono'>{perm.sessionId}</code>
                </span>
                <span>
                  Mục đích của AI: <strong>{aiPurposeText}</strong>
                </span>
                {targetText && (
                  <span>
                    Mục tiêu: <strong>{targetText}</strong>
                  </span>
                )}
                {technicalImpactText && (
                  <span>Phạm vi / tác động kỹ thuật: {technicalImpactText}</span>
                )}
                {riskText && <span>Rủi ro: {riskText}</span>}
              </div>

              {inspectErr && (
                <div className='flex flex-wrap items-center justify-between gap-2 rounded border border-amber-200 bg-white/80 px-2.5 py-1 text-[11px] text-amber-800'>
                  <span>
                    {inspectErr} — vẫn có thể phê duyệt hoặc từ chối bình
                    thường.
                  </span>
                  <button
                    type='button'
                    className='font-medium underline hover:text-amber-950'
                    onClick={() => void runSqlInspect(perm.id, commandText)}
                  >
                    Thử lại
                  </button>
                </div>
              )}

              {commandText && (
                <div className='max-h-36 overflow-auto rounded border border-amber-200 bg-background px-2.5 py-1.5 font-mono text-xs whitespace-pre-wrap break-all text-slate-800'>
                  {commandText}
                </div>
              )}

              {errMsg && (
                <div className='flex items-start gap-1.5 rounded border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-xs text-rose-700'>
                  <AlertCircle className='mt-0.5 size-3.5 shrink-0' />
                  <span>{errMsg}</span>
                </div>
              )}

              <div className='flex flex-wrap gap-2'>
                <Button
                  type='button'
                  size='sm'
                  variant='default'
                  disabled={isBusy}
                  onClick={() => void handlePermissionReply(perm.id, 'once')}
                >
                  Cho phép một lần
                </Button>
                <Button
                  type='button'
                  size='sm'
                  variant='destructive'
                  disabled={isBusy}
                  onClick={() => void handlePermissionReply(perm.id, 'reject')}
                >
                  Từ chối
                </Button>
              </div>
            </AlertDescription>
          </Alert>
        )
      })}

      {questions.length > 0 && (
        <QuestionList
          questions={questions}
          runtimeQuestions={rawQuestions}
          onSettled={(qstId) => {
            setSettledIds((prev) => ({ ...prev, [qstId]: true }))
            void queryClient.invalidateQueries({
              queryKey: ['opencode-pending-questions'],
            })
            void queryClient.invalidateQueries({
              queryKey: ['opencode-session-status'],
            })
            onReplied?.()
          }}
        />
      )}
    </div>
  )
}

function QuestionList({
  questions,
  runtimeQuestions,
  onSettled,
}: {
  questions: ReturnType<typeof useOpenCodeQuestions>
  runtimeQuestions: ReturnType<typeof useOpenCodeQuestions>
  onSettled: (qstId: string) => void
}) {
  const extras = useOpenCodeRuntimeExtras()
  const [busyId, setBusyId] = useState<string | null>(null)
  const [errorById, setErrorById] = useState<Record<string, string>>({})
  const [answersByQst, setAnswersByQst] = useState<
    Record<string, Record<number, string[]>>
  >({})

  return (
    <>
      {questions.map((qst) => {
        const isBusy = busyId === qst.id
        const qstAnswersMap = answersByQst[qst.id] ?? {}
        const allAnswered = qst.questions.every(
          (_, idx) => (qstAnswersMap[idx] ?? []).length > 0
        )
        const errMsg = errorById[qst.id]
        return (
          <Alert key={qst.id} className='border-blue-200 bg-blue-50/70'>
            <HelpCircle className='size-4 text-blue-700' />
            <AlertTitle className='flex flex-wrap items-center gap-2 text-sm text-blue-950'>
              <span>Câu hỏi xác nhận từ tác nhân OpenCode</span>
              <Badge
                variant='outline'
                className='border-blue-300 bg-white/80 text-[11px] font-normal text-blue-800'
              >
                Chỉ trả lời câu hỏi · Không cấp quyền thực thi
              </Badge>
            </AlertTitle>
            <AlertDescription className='mt-2 space-y-3 text-xs text-blue-950'>
              {qst.questions.map((item, idx) => {
                const currentSelected = qstAnswersMap[idx] ?? []
                return (
                  <div key={idx} className='space-y-1.5'>
                    <p className='font-medium'>{item.question}</p>
                    {item.options && item.options.length > 0 && (
                      <div className='flex flex-wrap gap-1.5'>
                        {item.options.map((opt) => {
                          const active = currentSelected.includes(opt.label)
                          return (
                            <Button
                              key={opt.label}
                              type='button'
                              size='sm'
                              variant={active ? 'default' : 'outline'}
                              className='h-auto py-1 text-xs'
                              onClick={() => {
                                setAnswersByQst((prev) => {
                                  const qMap = prev[qst.id] ?? {}
                                  return {
                                    ...prev,
                                    [qst.id]: {
                                      ...qMap,
                                      [idx]: item.multiple
                                        ? active
                                          ? currentSelected.filter(
                                              (x) => x !== opt.label
                                            )
                                          : [...currentSelected, opt.label]
                                        : [opt.label],
                                    },
                                  }
                                })
                              }}
                            >
                              {opt.label}
                            </Button>
                          )
                        })}
                      </div>
                    )}
                    {item.custom && (
                      <Input
                        placeholder='Hoặc nhập câu trả lời tùy chỉnh...'
                        className='h-8 bg-background text-xs'
                        value={currentSelected[0] ?? ''}
                        onChange={(e) => {
                          const val = e.target.value
                          setAnswersByQst((prev) => {
                            const qMap = prev[qst.id] ?? {}
                            return {
                              ...prev,
                              [qst.id]: {
                                ...qMap,
                                [idx]: val ? [val] : [],
                              },
                            }
                          })
                        }}
                      />
                    )}
                  </div>
                )
              })}
              {errMsg && (
                <div className='flex items-start gap-1.5 rounded border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-xs text-rose-700'>
                  <AlertCircle className='mt-0.5 size-3.5 shrink-0' />
                  <span>{errMsg}</span>
                </div>
              )}
              <div className='flex flex-wrap gap-2'>
                <Button
                  type='button'
                  size='sm'
                  disabled={isBusy || !allAnswered}
                  onClick={async () => {
                    setBusyId(qst.id)
                    setErrorById((prev) => {
                      const next = { ...prev }
                      delete next[qst.id]
                      return next
                    })
                    try {
                      const payload = qst.questions.map(
                        (_, idx) => qstAnswersMap[idx] ?? []
                      )
                      const inRuntime = runtimeQuestions.some(
                        (q) => q.id === qst.id
                      )
                      if (inRuntime) {
                        try {
                          await extras.replyToQuestion(qst.id, payload)
                        } catch {
                          await opencodeClient.question.reply({
                            requestID: qst.id,
                            answers: payload,
                          })
                        }
                      } else {
                        await opencodeClient.question.reply({
                          requestID: qst.id,
                          answers: payload,
                        })
                      }
                      onSettled(qst.id)
                    } catch (err) {
                      setErrorById((prev) => ({
                        ...prev,
                        [qst.id]:
                          err instanceof Error && err.message
                            ? err.message
                            : 'Không thể gửi câu trả lời.',
                      }))
                    } finally {
                      setBusyId(null)
                    }
                  }}
                >
                  Gửi câu trả lời
                </Button>
                <Button
                  type='button'
                  size='sm'
                  variant='outline'
                  disabled={isBusy}
                  onClick={async () => {
                    setBusyId(qst.id)
                    setErrorById((prev) => {
                      const next = { ...prev }
                      delete next[qst.id]
                      return next
                    })
                    try {
                      const inRuntime = runtimeQuestions.some(
                        (q) => q.id === qst.id
                      )
                      if (inRuntime) {
                        try {
                          await extras.rejectQuestion(qst.id)
                        } catch {
                          await opencodeClient.question.reject({
                            requestID: qst.id,
                          })
                        }
                      } else {
                        await opencodeClient.question.reject({
                          requestID: qst.id,
                        })
                      }
                      onSettled(qst.id)
                    } catch (err) {
                      setErrorById((prev) => ({
                        ...prev,
                        [qst.id]:
                          err instanceof Error && err.message
                            ? err.message
                            : 'Không thể từ chối câu hỏi.',
                      }))
                    } finally {
                      setBusyId(null)
                    }
                  }}
                >
                  Bỏ qua / Từ chối
                </Button>
              </div>
            </AlertDescription>
          </Alert>
        )
      })}
    </>
  )
}
