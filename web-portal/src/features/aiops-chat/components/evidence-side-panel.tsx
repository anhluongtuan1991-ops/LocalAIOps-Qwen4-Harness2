import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  BookOpen,
  Brain,
  Check,
  Copy,
  Download,
  Eye,
  FileCode2,
  FileJson,
  FileText,
  FolderOpen,
  GitCompareArrows,
  Maximize2,
  Minimize2,
  Plus,
  RefreshCw,
  Terminal,
  Wrench,
  X,
} from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { FilePreviewDialog } from '@/components/file-preview-dialog'
import {
  ExecutionPlanCompareView,
  ExecutionPlanViewer,
} from '@/components/execution-plan-viewer'
import { formatFileSize } from '@/features/aiops-chat/hooks/use-chat-attachments'
import {
  adminApi,
  type LearningRetrievalEvidenceResponse,
  type LearningStatusResponse,
} from '@/lib/admin-api'
import { WatcherProgressBar } from '@/components/watcher-progress-bar'
import type { WatcherProgressInfo } from '@/mocks/admin-fixtures'
import {
  downloadAssetOriginalBytes,
  fetchFullPlanTextWithQuota,
  fileLibraryApi,
} from '@/lib/file-library-api'
import { IS_ROUND_A_MOCK, opencodeClient } from '@/lib/opencode-client'
import type {
  AdminStatus,
  KnowledgeToolStatus,
  KnowledgeUsageEvent,
  KnowledgeUsageInfo,
  TelemetrySnapshot,
} from '@/mocks/admin-fixtures'
import {
  INITIAL_SYNTHETIC_FILE_LIBRARY,
  SYNTHETIC_SP_TECH_REPORT,
  SYNTHETIC_SQLPLAN_AFTER_TEXT,
  SYNTHETIC_SQLPLAN_TEXT,
  type FileAssetRecord,
} from '@/mocks/file-library-fixtures'

export interface SessionFileDiff {
  file: string
  patch: string
  additions: number
  deletions: number
  status?: 'added' | 'deleted' | 'modified'
}

export type PanelTabKind =
  | 'json'
  | 'terminal'
  | 'diff'
  | 'jsonl'
  | 'files'
  | 'report'
  | 'knowledge'

export interface LiveKnowledgeTrace {
  skillCalls: Array<{
    id: string
    name: string
    status: KnowledgeToolStatus
    output?: string
  }>
  memoryReads: Array<{
    id: string
    path: string
    status: KnowledgeToolStatus
  }>
  experienceReads: Array<{
    id: string
    path: string
    provenance: 'teacher_candidate' | 'local_learned' | 'unknown'
    status: KnowledgeToolStatus
  }>
}

export function resolveKnowledgeFileParams(
  rawPath: string
): { sessionId?: string; relPath?: string } | null {
  const normalized = rawPath.replace(/\\/g, '/').trim()
  if (!normalized) return null
  if (normalized.includes('harness_active/memory/')) {
    const rest = normalized.split('harness_active/memory/')[1]
    return rest ? { relPath: `memory/${rest}` } : null
  }
  if (
    normalized.endsWith('/LongTermMEMORY.md') ||
    normalized === 'LongTermMEMORY.md'
  ) {
    return { relPath: 'LongTermMEMORY.md' }
  }
  if (normalized.includes('knowledge_teacher/candidate_experiences/')) {
    const rest = normalized.split('knowledge_teacher/candidate_experiences/')[1]
    return rest ? { relPath: `teacher_experiences/${rest}` } : null
  }
  const localExpMatch = normalized.match(
    /(?:^|\/)(?:harness_library\/aiops\/)?harnesses\/([^/]+)\/EXPERIENCE\.md$/
  )
  if (localExpMatch?.[1]) {
    return { sessionId: localExpMatch[1] }
  }
  if (
    normalized.endsWith('/harness_library/aiops/INDEX.md') ||
    normalized === 'INDEX.md'
  ) {
    return { relPath: 'INDEX.md' }
  }
  const skillMatch = normalized.match(
    /(?:^|\/)(?:\.opencode\/)?skills\/(.+\.md)$/
  )
  if (skillMatch?.[1]) {
    return { relPath: `skills/${skillMatch[1]}` }
  }
  if (
    normalized.startsWith('memory/') ||
    normalized.startsWith('teacher_experiences/') ||
    normalized.startsWith('skills/')
  ) {
    return { relPath: normalized }
  }
  return null
}

function normalizeStatus(s: unknown): KnowledgeToolStatus {
  if (s === 'completed' || s === 'error' || s === 'running' || s === 'unknown') {
    return s
  }
  return 'unknown'
}

export interface MergedKnowledgeRecord {
  key: string
  label: string
  status: KnowledgeToolStatus
  provenance?: 'teacher_candidate' | 'local_learned' | 'memory' | 'unknown'
}

export function mergeSkillCalls(
  liveCalls: LiveKnowledgeTrace['skillCalls'] | undefined,
  coreUsage: KnowledgeUsageInfo | null
): MergedKnowledgeRecord[] {
  const result: MergedKnowledgeRecord[] = []
  const seenKeys = new Set<string>()
  const seenNames = new Set<string>()

  for (const s of liveCalls ?? []) {
    const key = s.id ? `id:${s.id}` : `live:${s.name}:${result.length}`
    if (seenKeys.has(key)) continue
    seenKeys.add(key)
    seenNames.add(s.name)
    result.push({
      key,
      label: s.name,
      status: normalizeStatus(s.status),
    })
  }

  if (coreUsage?.measured) {
    coreUsage.skill_calls.forEach((item: string | KnowledgeUsageEvent, idx: number) => {
      if (typeof item === 'string') {
        if (!seenNames.has(item)) {
          result.push({
            key: `legacy:${item}:${idx}`,
            label: item,
            status: 'unknown',
          })
        }
        return
      }
      const name = item.name || item.path || `skill_${idx}`
      const eventId = item.tool_call_id || item.id
      const key = eventId ? `id:${eventId}` : `core:${name}:${idx}`
      if (seenKeys.has(key)) return
      seenKeys.add(key)
      result.push({
        key,
        label: name,
        status: normalizeStatus(item.status),
      })
    })
  }

  return result
}

export function mergeReadCalls(
  liveReads:
    | Array<{
        id: string
        path: string
        status: KnowledgeToolStatus
        provenance?: 'teacher_candidate' | 'local_learned' | 'unknown'
      }>
    | undefined,
  coreItems: Array<string | KnowledgeUsageEvent> | undefined,
  coreMeasured: boolean | null | undefined,
  defaultProvenance: 'memory' | 'teacher_candidate' | 'local_learned' | 'unknown'
): MergedKnowledgeRecord[] {
  const result: MergedKnowledgeRecord[] = []
  const seenKeys = new Set<string>()
  const seenPaths = new Set<string>()

  for (const r of liveReads ?? []) {
    const key = r.id ? `id:${r.id}` : `live:${r.path}:${result.length}`
    if (seenKeys.has(key)) continue
    seenKeys.add(key)
    seenPaths.add(r.path)
    result.push({
      key,
      label: r.path,
      status: normalizeStatus(r.status),
      provenance: r.provenance ?? defaultProvenance,
    })
  }

  if (coreMeasured) {
    ;(coreItems ?? []).forEach((item, idx) => {
      if (typeof item === 'string') {
        if (!seenPaths.has(item)) {
          const prov =
            item.includes('knowledge_teacher') ||
            item.includes('teacher_experiences')
              ? 'teacher_candidate'
              : item.includes('harness_library') || item.includes('EXPERIENCE.md')
                ? 'local_learned'
                : defaultProvenance
          result.push({
            key: `legacy:${item}:${idx}`,
            label: item,
            status: 'unknown',
            provenance: prov,
          })
        }
        return
      }
      const p = item.path || item.name || `read_${idx}`
      const eventId = item.tool_call_id || item.id
      const key = eventId ? `id:${eventId}` : `core:${p}:${idx}`
      if (seenKeys.has(key)) return
      seenKeys.add(key)
      const prov =
        item.provenance === 'teacher_candidate' ||
        item.provenance === 'local_learned' ||
        item.provenance === 'memory'
          ? item.provenance
          : p.includes('knowledge_teacher') || p.includes('teacher_experiences')
            ? 'teacher_candidate'
            : p.includes('harness_library') || p.includes('EXPERIENCE.md')
              ? 'local_learned'
              : defaultProvenance
      result.push({
        key,
        label: p,
        status: normalizeStatus(item.status),
        provenance: prov,
      })
    })
  }

  return result
}

export interface LiveTerminalCommand {
  id: string
  command: string
  status: 'completed' | 'error' | 'running'
  exitCode?: number | null
  durationMs?: number | null
  startedAt?: number
  stdout: string
  stderr: string
  combinedOutput?: string
}

export interface LiveArtifactFile {
  id: string
  filename: string
  mime: string
  url: string
}

export interface LiveTokenTotals {
  input: number | null
  cacheRead: number | null
  output: number | null
  reasoning: number | null
}

export interface PanelTabItem {
  id: string
  kind: PanelTabKind
  title: string
  breadcrumb: string
}

export const CATALOG_TABS: Record<PanelTabKind, PanelTabItem> = {
  json: {
    id: 'tab_json_health',
    kind: 'json',
    title: 'Báo cáo (JSON)',
    breadcrumb: 'OpenCode › Báo cáo (JSON)',
  },
  terminal: {
    id: 'tab_terminal_ssh',
    kind: 'terminal',
    title: 'Lệnh đã chạy',
    breadcrumb: 'OpenCode › Lệnh đã chạy',
  },
  diff: {
    id: 'tab_diff_mock',
    kind: 'diff',
    title: 'Thay đổi (Diff)',
    breadcrumb: 'OpenCode › Thay đổi (Diff)',
  },
  jsonl: {
    id: 'tab_jsonl_mock',
    kind: 'jsonl',
    title: 'Log kiểm toán (JSONL)',
    breadcrumb: 'OpenCode › Log kiểm toán (JSONL)',
  },
  files: {
    id: 'tab_session_files',
    kind: 'files',
    title: 'Tệp hội thoại',
    breadcrumb: 'OpenCode › Tệp hội thoại',
  },
  report: {
    id: 'tab_report_sp',
    kind: 'report',
    title: 'Báo cáo & So sánh Plan',
    breadcrumb: 'OpenCode › Báo cáo kỹ thuật & Execution Plan',
  },
  knowledge: {
    id: 'tab_knowledge_trace',
    kind: 'knowledge',
    title: 'Kiến thức & Truy xuất',
    breadcrumb: 'OpenCode › Kiến thức & Truy xuất',
  },
}

function TabIcon({ kind }: { kind: PanelTabKind }) {
  if (kind === 'json')
    return <FileJson className='size-3.5 shrink-0 text-sky-600' />
  if (kind === 'terminal')
    return <Terminal className='size-3.5 shrink-0 text-emerald-600' />
  if (kind === 'diff')
    return <FileCode2 className='size-3.5 shrink-0 text-violet-600' />
  if (kind === 'files')
    return <FolderOpen className='size-3.5 shrink-0 text-teal-600' />
  if (kind === 'report')
    return <GitCompareArrows className='size-3.5 shrink-0 text-indigo-600' />
  if (kind === 'knowledge')
    return <BookOpen className='size-3.5 shrink-0 text-teal-600' />
  return <FileText className='size-3.5 shrink-0 text-amber-600' />
}

function formatTokenCount(val: number | null): string {
  if (val === null) return 'Không có dữ liệu'
  return val.toLocaleString('vi-VN')
}

export function formatCommandExportText(c: LiveTerminalCommand): string {
  const exitLabel =
    c.exitCode !== null && c.exitCode !== undefined
      ? String(c.exitCode)
      : 'Không có dữ liệu'
  const durLabel =
    c.durationMs !== null && c.durationMs !== undefined
      ? `${c.durationMs}ms`
      : 'Không có dữ liệu'
  const parts = [
    `$ ${c.command}`,
    `status: ${c.status} | exit: ${exitLabel} | duration: ${durLabel}`,
  ]
  if (c.stdout) {
    parts.push(`[stdout]\n${c.stdout}`)
  }
  if (c.stderr) {
    parts.push(`[stderr]\n${c.stderr}`)
  }
  if (c.combinedOutput && !c.stdout && !c.stderr) {
    parts.push(`[output tổng hợp]\n${c.combinedOutput}`)
  }
  return parts.join('\n')
}

export function formatExitBadgeLabel(
  status: LiveTerminalCommand['status'],
  exitCode?: number | null
): string {
  const statusText =
    status === 'error'
      ? 'Lỗi'
      : status === 'running'
        ? 'Đang chạy'
        : 'Hoàn tất'
  if (exitCode !== null && exitCode !== undefined) {
    return `${statusText} · exit: ${exitCode}`
  }
  return `${statusText} · exit: Không có dữ liệu`
}

function JsonSyntaxView({ data }: { data: unknown }) {
  const lines = JSON.stringify(data, null, 2).split('\n')
  return (
    <pre className='overflow-x-auto rounded-lg border border-slate-200 bg-slate-50/70 p-3 font-mono text-[11px] leading-relaxed'>
      {lines.map((line, i) => {
        const keyMatch = line.match(/^(\s*)"([^"]+)":(.*)$/)
        if (!keyMatch) {
          return (
            <div key={i} className='text-slate-600'>
              {line}
            </div>
          )
        }
        return (
          <div key={i}>
            <span>{keyMatch[1]}</span>
            <span className='text-sky-700'>"{keyMatch[2]}"</span>
            <span className='text-slate-500'>:</span>
            <span className='text-emerald-700'>{keyMatch[3]}</span>
          </div>
        )
      })}
    </pre>
  )
}

interface EvidenceSplitPanelProps {
  open: boolean
  sessionId: string
  tabs: PanelTabItem[]
  activeTabId: string | null
  liveCommands: LiveTerminalCommand[]
  liveFiles: LiveArtifactFile[]
  liveTokens: LiveTokenTotals
  liveJsonlLines: string[]
  liveKnowledge?: LiveKnowledgeTrace
  focusCommand: string | null
  onClearFocusCommand: () => void
  onSelectTab: (id: string) => void
  onCloseTab: (id: string) => void
  onOpenCatalogTab: (kind: PanelTabKind) => void
  onClosePanel: () => void
  telemetry?: TelemetrySnapshot | null
  statusData?: AdminStatus
  onTriggerPermission: () => void
  onTriggerQuestion: () => void
  onToggleLock: () => void
  onToggleQuickApproval: () => void
}

function PanelInner({
  sessionId,
  tabs,
  activeTab,
  liveCommands,
  liveFiles,
  liveTokens,
  liveJsonlLines,
  liveKnowledge,
  focusCommand,
  onClearFocusCommand,
  onSelectTab,
  onCloseTab,
  onOpenCatalogTab,
  onClosePanel,
  isMaximized,
  onToggleMaximize,
  isMobile,
  telemetry,
  statusData,
  onTriggerPermission,
  onTriggerQuestion,
  onToggleLock,
  onToggleQuickApproval,
}: {
  sessionId: string
  tabs: PanelTabItem[]
  activeTab: PanelTabItem
  liveCommands: LiveTerminalCommand[]
  liveFiles: LiveArtifactFile[]
  liveTokens: LiveTokenTotals
  liveJsonlLines: string[]
  liveKnowledge?: LiveKnowledgeTrace
  focusCommand: string | null
  onClearFocusCommand: () => void
  onSelectTab: (id: string) => void
  onCloseTab: (id: string) => void
  onOpenCatalogTab: (kind: PanelTabKind) => void
  onClosePanel: () => void
  isMaximized: boolean
  onToggleMaximize: () => void
  isMobile: boolean
  telemetry?: TelemetrySnapshot | null
  statusData?: AdminStatus
  onTriggerPermission: () => void
  onTriggerQuestion: () => void
  onToggleLock: () => void
  onToggleQuickApproval: () => void
}) {
  const [refreshTick, setRefreshTick] = useState(0)
  const [selectedKnowledgePath, setSelectedKnowledgePath] = useState<
    string | null
  >(null)

  const {
    data: coreTrajectoryDetail,
    isLoading: isKnowledgeLoading,
    isError: isKnowledgeError,
    error: knowledgeError,
    refetch: refetchKnowledge,
  } = useQuery({
    queryKey: ['chat-knowledge-usage', sessionId],
    enabled:
      !IS_ROUND_A_MOCK &&
      Boolean(sessionId) &&
      activeTab.kind === 'knowledge',
    queryFn: () => adminApi.getTrajectoryDetail(sessionId),
    retry: false,
  })

  const { data: harnessStateForReflect } = useQuery({
    queryKey: ['admin-harness'],
    enabled: activeTab.kind === 'knowledge',
    queryFn: () => adminApi.getHarnessState(),
    retry: false,
  })

  const { data: learningRetrievalResp } = useQuery({
    queryKey: ['learning-retrieval-evidence', sessionId],
    enabled: !IS_ROUND_A_MOCK && activeTab.kind === 'knowledge',
    queryFn: () => adminApi.getLearningRetrievalEvidence(sessionId || undefined),
    retry: false,
  })

  const { data: learningStatusResp } = useQuery({
    queryKey: ['learning-status'],
    enabled: !IS_ROUND_A_MOCK && activeTab.kind === 'knowledge',
    queryFn: () => adminApi.getLearningStatus(),
    retry: false,
  })

  const knowledgeFileParams = useMemo(
    () =>
      selectedKnowledgePath
        ? resolveKnowledgeFileParams(selectedKnowledgePath)
        : null,
    [selectedKnowledgePath]
  )

  const {
    data: selectedKnowledgeFile,
    isLoading: isKnowledgeFileLoading,
    error: knowledgeFileError,
  } = useQuery({
    queryKey: ['harness-file', knowledgeFileParams],
    enabled: Boolean(knowledgeFileParams),
    queryFn: () => adminApi.getHarnessFile(knowledgeFileParams!),
    retry: false,
  })

  const [previewFile, setPreviewFile] = useState<FileAssetRecord | null>(null)

  const { data: sessionFilesResp } = useQuery({
    queryKey: ['session-files', sessionId, refreshTick],
    queryFn: () => fileLibraryApi.listFiles(sessionId || undefined),
    enabled: activeTab.kind === 'files' || activeTab.kind === 'report',
  })
  const sessionFiles = sessionFilesResp?.items ?? []
  const inputSessionFiles = sessionFiles.filter((f) => f.direction === 'input')
  const outputSessionFiles = sessionFiles.filter(
    (f) => f.direction === 'output'
  )

  const [selectedPlanAId, setSelectedPlanAId] = useState<string>('')
  const [selectedPlanBId, setSelectedPlanBId] = useState<string>('')

  const planFileAssets = useMemo(
    () =>
      sessionFiles.filter((f) => {
        const ext = f.extension.toLowerCase()
        return ext === '.sqlplan' || ext === '.xml' || ext === '.json'
      }),
    [sessionFiles]
  )

  const planAssetA = useMemo(
    () => planFileAssets.find((f) => f.id === selectedPlanAId) ?? null,
    [planFileAssets, selectedPlanAId]
  )
  const planAssetB = useMemo(
    () => planFileAssets.find((f) => f.id === selectedPlanBId) ?? null,
    [planFileAssets, selectedPlanBId]
  )

  const {
    data: loadedPlanA,
    isLoading: isLoadingPlanA,
    error: errorPlanA,
  } = useQuery({
    queryKey: ['live-plan-full', sessionId, planAssetA?.id],
    queryFn: () => fetchFullPlanTextWithQuota(planAssetA!),
    enabled: !IS_ROUND_A_MOCK && activeTab.kind === 'report' && Boolean(planAssetA),
  })

  const {
    data: loadedPlanB,
    isLoading: isLoadingPlanB,
    error: errorPlanB,
  } = useQuery({
    queryKey: ['live-plan-full', sessionId, planAssetB?.id],
    queryFn: () => fetchFullPlanTextWithQuota(planAssetB!),
    enabled: !IS_ROUND_A_MOCK && activeTab.kind === 'report' && Boolean(planAssetB),
  })

  const {
    data: sessionDiffs = [],
    isLoading: isDiffLoading,
    refetch: refetchDiff,
  } = useQuery({
    queryKey: ['opencode-session-diff', sessionId],
    queryFn: async (): Promise<SessionFileDiff[]> => {
      if (!sessionId) return []
      const res = await opencodeClient.session.diff({ sessionID: sessionId })
      return Array.isArray(res.data) ? res.data : []
    },
    enabled: activeTab.kind === 'diff' && !!sessionId,
  })

  useEffect(() => {
    if (activeTab.kind !== 'terminal' || !focusCommand) return
    const el = document.querySelector(
      `[data-cmd-name="${CSS.escape(focusCommand)}"]`
    )
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' })
      onClearFocusCommand()
    }
  }, [activeTab.kind, focusCommand, onClearFocusCommand])

  const decodedReportObjects = useMemo(() => {
    return liveFiles.map((f) => {
      let parsed: unknown = null
      if (f.url.startsWith('data:application/json')) {
        try {
          const comma = f.url.indexOf(',')
          if (comma !== -1) {
            parsed = JSON.parse(decodeURIComponent(f.url.slice(comma + 1)))
          }
        } catch {
          parsed = null
        }
      }
      return { ...f, parsed }
    })
  }, [liveFiles])

  const jsonlText = liveJsonlLines.join('\n')

  const getActiveText = () => {
    if (activeTab.kind === 'json') {
      return JSON.stringify(
        { sessionId, artifacts: decodedReportObjects, telemetry: telemetry ?? null },
        null,
        2
      )
    }
    if (activeTab.kind === 'terminal') {
      return liveCommands.map(formatCommandExportText).join('\n\n')
    }
    if (activeTab.kind === 'jsonl') {
      return jsonlText
    }
    if (activeTab.kind === 'knowledge') {
      return JSON.stringify(
        {
          sessionId,
          liveKnowledge: liveKnowledge ?? null,
          coreKnowledgeUsage: coreTrajectoryDetail?.knowledge_usage ?? null,
          reflectionStatus: harnessStateForReflect?.reflection_status ?? null,
        },
        null,
        2
      )
    }
    if (activeTab.kind === 'report') {
      return IS_ROUND_A_MOCK
        ? `${SYNTHETIC_SP_TECH_REPORT.title}\n${SYNTHETIC_SP_TECH_REPORT.provenance}\n\n${SYNTHETIC_SP_TECH_REPORT.summaryMarkdown}`
        : 'WAIT_CORE_CONTRACT: Báo cáo kỹ thuật & Execution Plan live chưa có dữ liệu từ Core.'
    }
    return JSON.stringify(sessionDiffs, null, 2)
  }

  const copyActiveContent = async () => {
    const text = getActiveText()
    if (!text) {
      toast.info('Chưa có dữ liệu để sao chép')
      return
    }
    try {
      await navigator.clipboard?.writeText(text)
      toast.success('Đã sao chép nội dung tab hiện tại')
    } catch {
      toast.error('Không thể sao chép trong ngữ cảnh hiện tại')
    }
  }

  const downloadActiveContent = () => {
    const text = getActiveText()
    if (!text) {
      toast.info('Chưa có dữ liệu để tải xuống')
      return
    }
    const ext =
      activeTab.kind === 'json'
        ? 'json'
        : activeTab.kind === 'jsonl'
          ? 'jsonl'
          : activeTab.kind === 'diff'
            ? 'json'
            : 'log'
    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${sessionId || 'session'}-${activeTab.id}.${ext}`
    a.click()
    URL.revokeObjectURL(url)
  }

  const catalogKeys = [
    'json',
    'terminal',
    'diff',
    'jsonl',
    'files',
    'report',
    'knowledge',
  ] as const
  const breadcrumbText = `${sessionId} › ${activeTab.title}`

  return (
    <div className='flex min-h-0 min-w-0 w-full flex-1 flex-col overflow-hidden bg-white'>
      {/* Hàng 1 — Tab bar */}
      <div className='flex items-center border-b border-slate-200 bg-slate-50/50 px-2 pt-1.5'>
        <div className='flex min-w-0 flex-1 items-center gap-1 overflow-x-auto pb-1.5'>
          {tabs.map((tab) => {
            const active = tab.id === activeTab.id
            return (
              <div
                key={tab.id}
                className={`group flex shrink-0 items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs transition-colors ${
                  active
                    ? 'border-slate-200 bg-white font-medium text-slate-900'
                    : 'border-transparent bg-transparent text-slate-600 hover:bg-slate-100'
                }`}
              >
                <button
                  type='button'
                  className='flex items-center gap-1.5 text-start'
                  onClick={() => onSelectTab(tab.id)}
                >
                  <TabIcon kind={tab.kind} />
                  <span className='max-w-[160px] truncate'>{tab.title}</span>
                </button>
                <button
                  type='button'
                  aria-label={`Đóng tab ${tab.title}`}
                  className='rounded p-0.5 text-slate-400 hover:bg-slate-200/70 hover:text-slate-700'
                  onClick={() => onCloseTab(tab.id)}
                >
                  <X className='size-3' />
                </button>
              </div>
            )
          })}

          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                type='button'
                variant='ghost'
                size='icon'
                className='size-7 shrink-0 text-slate-500 hover:bg-slate-200/70 hover:text-slate-900'
                aria-label='Mở thêm tab bằng chứng'
                title='Mở thêm tab'
              >
                <Plus className='size-3.5' />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align='end' className='z-50 w-56'>
              {catalogKeys.map((key) => {
                const item = CATALOG_TABS[key]
                const isOpen = tabs.some((t) => t.id === item.id)
                return (
                  <DropdownMenuItem
                    key={key}
                    disabled={isOpen}
                    className='flex items-center justify-between gap-2'
                    onClick={() => onOpenCatalogTab(key)}
                  >
                    <span className='flex items-center gap-2 truncate'>
                      <TabIcon kind={item.kind} />
                      <span className='truncate'>{item.title}</span>
                    </span>
                    {isOpen && (
                      <Check className='size-3.5 shrink-0 text-emerald-600' />
                    )}
                  </DropdownMenuItem>
                )
              })}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>

      {/* Hàng 2 — Breadcrumb & Toolbar */}
      <div className='flex items-center justify-between gap-2 border-b border-slate-200 bg-slate-50/70 px-3 py-1.5 text-xs'>
        <div className='min-w-0 truncate font-mono text-[11px] text-slate-600'>
          {breadcrumbText}
        </div>
        <div className='flex shrink-0 items-center gap-0.5'>
          <Button
            type='button'
            variant='ghost'
            size='icon'
            className='size-7 text-slate-500 hover:text-slate-900'
            aria-label='Sao chép nội dung tab'
            title='Sao chép'
            onClick={copyActiveContent}
          >
            <Copy className='size-3.5' />
          </Button>
          <Button
            type='button'
            variant='ghost'
            size='icon'
            className='size-7 text-slate-500 hover:text-slate-900'
            aria-label='Tải xuống nội dung tab'
            title='Tải xuống'
            onClick={downloadActiveContent}
          >
            <Download className='size-3.5' />
          </Button>
          <Button
            type='button'
            variant='ghost'
            size='icon'
            className='size-7 text-slate-500 hover:text-slate-900'
            aria-label='Làm mới dữ liệu'
            title='Làm mới'
            onClick={() => {
              setRefreshTick((n) => n + 1)
              if (activeTab.kind === 'diff') void refetchDiff()
              toast.success('Đã làm mới dữ liệu phiên')
            }}
          >
            <RefreshCw className='size-3.5' />
          </Button>
          {!isMobile && (
            <Button
              type='button'
              variant='ghost'
              size='icon'
              className='size-7 text-slate-500 hover:text-slate-900'
              aria-label={isMaximized ? 'Thu nhỏ panel' : 'Phóng to panel'}
              title={isMaximized ? 'Thu nhỏ' : 'Phóng to'}
              onClick={onToggleMaximize}
            >
              {isMaximized ? (
                <Minimize2 className='size-3.5' />
              ) : (
                <Maximize2 className='size-3.5' />
              )}
            </Button>
          )}
          <Button
            type='button'
            variant='ghost'
            size='icon'
            className='size-7 text-slate-500 hover:text-slate-900'
            aria-label='Đóng panel bằng chứng'
            title='Đóng panel'
            onClick={onClosePanel}
          >
            <X className='size-3.5' />
          </Button>
        </div>
      </div>

      {/* Hàng 3 — Viewer body (cuộn dọc độc lập) */}
      <div
        key={`${activeTab.id}-${refreshTick}`}
        className='flex-1 space-y-3 overflow-y-auto p-3 text-xs'
      >
        {activeTab.kind === 'json' && (
          <div className='space-y-2.5'>
            <div className='text-[11px] text-slate-500'>
              Nguồn:{' '}
              {IS_ROUND_A_MOCK
                ? 'OpenCode native FilePart (Staging-Mock)'
                : 'OpenCode native FilePart (Live)'}
            </div>

            {decodedReportObjects.length === 0 ? (
              <div className='rounded-lg border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500'>
                Chưa có báo cáo JSON hoặc tệp đính kèm từ phiên hiện tại.
              </div>
            ) : (
              decodedReportObjects.map((item) => (
                <div key={item.id} className='space-y-1.5'>
                  <div className='flex items-center justify-between'>
                    <span className='font-mono font-medium text-slate-800'>
                      {item.filename}
                    </span>
                    <Badge
                      variant='outline'
                      className='border-slate-200 bg-slate-50 text-[10px] text-slate-600'
                    >
                      {item.mime}
                    </Badge>
                  </div>
                  {item.parsed ? (
                    <JsonSyntaxView data={item.parsed} />
                  ) : (
                    <div className='rounded-lg border border-slate-200 bg-slate-50 p-2.5 font-mono text-[11px] text-slate-600'>
                      {item.url || 'Không có nội dung xem trước'}
                    </div>
                  )}
                </div>
              ))
            )}

            <div className='rounded-lg border border-slate-200 bg-slate-50/70 p-2.5'>
              <div className='mb-1 font-medium text-slate-700'>
                Tài nguyên (/api/telemetry)
              </div>
              {telemetry ? (
                <div className='flex flex-wrap justify-between gap-2 text-[11px] text-slate-600'>
                  <span>
                    Host: {telemetry.hostname ?? 'Không có dữ liệu'}
                  </span>
                  <span>
                    CPU/RAM:{' '}
                    {telemetry.cpu_percent !== null
                      ? `${telemetry.cpu_percent}%`
                      : 'Không có dữ liệu'}{' '}
                    ·{' '}
                    {telemetry.ram_used_gb !== null &&
                    telemetry.ram_total_gb !== null
                      ? `${telemetry.ram_used_gb}/${telemetry.ram_total_gb} GB`
                      : 'Không có dữ liệu'}
                  </span>
                  <span>
                    Strata:{' '}
                    {telemetry.strata_parallel !== null
                      ? `--parallel ${telemetry.strata_parallel}`
                      : 'Không có dữ liệu'}
                  </span>
                </div>
              ) : (
                <div className='text-[11px] text-slate-500'>
                  Không khả dụng trong chế độ hiện tại.
                </div>
              )}
            </div>
          </div>
        )}

        {activeTab.kind === 'terminal' && (
          <div className='space-y-2.5'>
            <div className='text-[11px] text-slate-500'>
              Nguồn: OpenCode native ToolPart · Session{' '}
              <span className='font-mono'>{sessionId}</span>
            </div>

            {liveCommands.length === 0 ? (
              <div className='rounded-lg border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500'>
                Chưa có lệnh nào được thực thi trong phiên này.
              </div>
            ) : (
              liveCommands.map((cmd) => (
                <div
                  key={cmd.id}
                  data-cmd-name={cmd.command}
                  className='overflow-hidden rounded-lg border border-slate-200'
                >
                  <div className='flex items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-3 py-1.5'>
                    <span className='truncate font-mono font-medium text-slate-800'>
                      $ {cmd.command}
                    </span>
                    <div className='flex shrink-0 items-center gap-2'>
                      <Badge
                        variant='outline'
                        className={
                          cmd.status === 'error'
                            ? 'border-rose-200 bg-rose-50 text-[10px] text-rose-700'
                            : cmd.status === 'running'
                              ? 'border-amber-200 bg-amber-50 text-[10px] text-amber-700'
                              : 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                        }
                      >
                        {formatExitBadgeLabel(cmd.status, cmd.exitCode)}
                      </Badge>
                      {cmd.durationMs != null && (
                        <span className='text-[11px] text-slate-400'>
                          {cmd.durationMs}ms
                        </span>
                      )}
                    </div>
                  </div>
                  {cmd.stdout && (
                    <pre className='overflow-x-auto bg-white p-2.5 font-mono text-[11px] whitespace-pre-wrap text-slate-800'>
                      {cmd.stdout}
                    </pre>
                  )}
                  {cmd.stderr && (
                    <pre className='overflow-x-auto border-t border-rose-100 bg-rose-50 p-2.5 font-mono text-[11px] whitespace-pre-wrap text-rose-700'>
                      {cmd.stderr}
                    </pre>
                  )}
                  {cmd.combinedOutput && !cmd.stdout && !cmd.stderr && (
                    <div className='bg-white p-2.5'>
                      <div className='mb-1 text-[10px] font-medium text-slate-400'>
                        Output tổng hợp (native không tách stdout/stderr)
                      </div>
                      <pre className='overflow-x-auto font-mono text-[11px] whitespace-pre-wrap text-slate-800'>
                        {cmd.combinedOutput}
                      </pre>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        )}

        {activeTab.kind === 'diff' && (
          <div className='space-y-3'>
            <div className='text-[11px] text-slate-500'>
              Nguồn: OpenCode native <code>/session/{sessionId}/diff</code>
            </div>

            {isDiffLoading ? (
              <div className='rounded-lg border border-slate-200 p-4 text-center text-xs text-slate-500'>
                Đang tải thay đổi (diff)...
              </div>
            ) : sessionDiffs.length === 0 ? (
              <div className='rounded-lg border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500'>
                Không có thay đổi tệp (diff) trong phiên này.
              </div>
            ) : (
              sessionDiffs.map((diff) => (
                <div
                  key={diff.file}
                  className='overflow-hidden rounded-lg border border-slate-200 bg-white'
                >
                  <div className='flex items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-3 py-1.5 font-mono text-[11px] font-medium text-slate-700'>
                    <span className='truncate'>{diff.file}</span>
                    <span className='shrink-0 text-[10px]'>
                      <span className='text-emerald-700'>
                        +{diff.additions}
                      </span>{' '}
                      <span className='text-rose-700'>-{diff.deletions}</span>
                    </span>
                  </div>
                  <pre className='overflow-x-auto p-2.5 font-mono text-[11px] leading-relaxed'>
                    {diff.patch.split('\n').map((line, i) => {
                      const cls = line.startsWith('+')
                        ? 'bg-emerald-50 text-emerald-700'
                        : line.startsWith('-')
                          ? 'bg-rose-50 text-rose-700'
                          : line.startsWith('@@')
                            ? 'text-slate-500'
                            : 'text-slate-700'
                      return (
                        <span key={i} className={`block ${cls}`}>
                          {line}
                        </span>
                      )
                    })}
                  </pre>
                </div>
              ))
            )}
          </div>
        )}

        {activeTab.kind === 'files' && (
          <div className='space-y-3'>
            {!IS_ROUND_A_MOCK &&
              sessionFilesResp &&
              !sessionFilesResp.core_contract_ready && (
              <div className='rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-900'>
                <strong>WAIT_CORE_CONTRACT:</strong> Core chưa cung cấp API danh
                sách tệp theo hội thoại. Hiển thị metadata native nếu có.
              </div>
            )}

            <div>
              <div className='mb-1.5 text-[11px] font-semibold tracking-wide text-slate-500 uppercase'>
                Đầu vào ({inputSessionFiles.length})
              </div>
              {inputSessionFiles.length === 0 ? (
                <div className='rounded-md border border-dashed border-slate-200 p-3 text-center text-[11px] text-slate-500'>
                  Chưa có tệp đầu vào trong hội thoại này.
                </div>
              ) : (
                <div className='space-y-1.5'>
                  {inputSessionFiles.map((f) => (
                    <div
                      key={f.id}
                      className='flex items-center justify-between gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-2'
                    >
                      <div className='min-w-0 flex-1'>
                        <div className='truncate font-mono text-xs font-medium text-slate-900'>
                          {f.filename}
                        </div>
                        <div className='text-[11px] text-slate-500'>
                          {f.mime_type} · {formatFileSize(f.size_bytes)} ·{' '}
                          {f.source === 'reused' ? 'Tái sử dụng' : 'Upload'}
                        </div>
                      </div>
                      <div className='flex shrink-0 items-center gap-1'>
                        <Button
                          type='button'
                          size='icon'
                          variant='ghost'
                          className='size-7 text-slate-500'
                          aria-label={`Xem trước ${f.filename}`}
                          onClick={() => setPreviewFile(f)}
                        >
                          <Eye className='size-3.5' />
                        </Button>
                        {(f.download_url ||
                          f.raw_bytes_base64 ||
                          f.raw_bytes_text) && (
                          <Button
                            type='button'
                            size='icon'
                            variant='ghost'
                            className='size-7 text-slate-500'
                            aria-label={`Tải ${f.filename}`}
                            onClick={() => void downloadAssetOriginalBytes(f)}
                          >
                            <Download className='size-3.5' />
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <div className='mb-1.5 text-[11px] font-semibold tracking-wide text-slate-500 uppercase'>
                Đầu ra AI ({outputSessionFiles.length})
              </div>
              {outputSessionFiles.length === 0 ? (
                <div className='rounded-md border border-dashed border-slate-200 p-3 text-center text-[11px] text-slate-500'>
                  Chưa có tệp đầu ra do AI tạo trong hội thoại này.
                </div>
              ) : (
                <div className='space-y-1.5'>
                  {outputSessionFiles.map((f) => (
                    <div
                      key={f.id}
                      className='flex items-center justify-between gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-2'
                    >
                      <div className='min-w-0 flex-1'>
                        <div className='truncate font-mono text-xs font-medium text-slate-900'>
                          {f.filename}
                        </div>
                        <div className='text-[11px] text-slate-500'>
                          {f.extension} · {formatFileSize(f.size_bytes)} ·{' '}
                          {f.status === 'ready' ? 'Sẵn sàng' : f.status}
                        </div>
                      </div>
                      <div className='flex shrink-0 items-center gap-1'>
                        <Button
                          type='button'
                          size='icon'
                          variant='ghost'
                          className='size-7 text-slate-500'
                          aria-label={`Xem trước ${f.filename}`}
                          onClick={() => setPreviewFile(f)}
                        >
                          <Eye className='size-3.5' />
                        </Button>
                        {f.raw_bytes_text && (
                          <Button
                            type='button'
                            size='icon'
                            variant='ghost'
                            className='size-7 text-slate-500'
                            aria-label={`Copy ${f.filename}`}
                            onClick={async () => {
                              await navigator.clipboard?.writeText(
                                f.raw_bytes_text ?? ''
                              )
                              toast.success(`Đã sao chép ${f.filename}`)
                            }}
                          >
                            <Copy className='size-3.5' />
                          </Button>
                        )}
                        {(f.download_url ||
                          f.raw_bytes_base64 ||
                          f.raw_bytes_text) && (
                          <Button
                            type='button'
                            size='icon'
                            variant='ghost'
                            className='size-7 text-slate-500'
                            aria-label={`Tải ${f.filename}`}
                            onClick={() => void downloadAssetOriginalBytes(f)}
                          >
                            <Download className='size-3.5' />
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {activeTab.kind === 'report' && (
          <div className='space-y-4'>
            {!IS_ROUND_A_MOCK ? (
              <div className='space-y-4'>
                <div className='flex flex-wrap items-center justify-between gap-2'>
                  <h4 className='text-sm font-semibold text-slate-900'>
                    Đối chiếu Execution Plan &amp; Tệp bằng chứng (Live)
                  </h4>
                  <Badge
                    variant='outline'
                    className='border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                  >
                    {sessionFilesResp?.core_contract_ready
                      ? 'Core C0 v1.0.0'
                      : 'Chưa có dữ liệu phiên'}
                  </Badge>
                </div>

                {planFileAssets.length === 0 ? (
                  <div className='rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600'>
                    Phiên hiện tại chưa có tệp `.sqlplan`, `.xml` hoặc `.json`
                    để đối chiếu Execution Plan. Báo cáo phân tích và kết luận
                    do AI sinh nằm trực tiếp trong luồng hội thoại và các tệp
                    đính kèm bên dưới.
                  </div>
                ) : (
                  <div className='space-y-3'>
                    <div className='grid grid-cols-1 gap-2 rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 text-xs sm:grid-cols-2'>
                      <label className='space-y-1'>
                        <span className='block font-medium text-slate-700'>
                          Chọn Plan A (độc lập)
                        </span>
                        <select
                          value={selectedPlanAId}
                          onChange={(e) => setSelectedPlanAId(e.target.value)}
                          className='h-8 w-full rounded-md border border-slate-200 bg-white px-2 text-xs'
                        >
                          <option value=''>-- Chọn tệp Plan A --</option>
                          {planFileAssets.map((f) => (
                            <option key={f.id} value={f.id}>
                              {f.filename} ({f.direction === 'input' ? 'Đầu vào' : 'Đầu ra AI'})
                            </option>
                          ))}
                        </select>
                      </label>
                      <label className='space-y-1'>
                        <span className='block font-medium text-slate-700'>
                          Chọn Plan B (tùy chọn so sánh)
                        </span>
                        <select
                          value={selectedPlanBId}
                          onChange={(e) => setSelectedPlanBId(e.target.value)}
                          className='h-8 w-full rounded-md border border-slate-200 bg-white px-2 text-xs'
                        >
                          <option value=''>-- Chọn tệp Plan B --</option>
                          {planFileAssets.map((f) => (
                            <option key={f.id} value={f.id}>
                              {f.filename} ({f.direction === 'input' ? 'Đầu vào' : 'Đầu ra AI'})
                            </option>
                          ))}
                        </select>
                      </label>
                    </div>

                    {(isLoadingPlanA || isLoadingPlanB) && (
                      <div className='rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-500'>
                        Đang tải toàn bộ nội dung Plan theo quota (tối đa 2 MB)...
                      </div>
                    )}

                    {(errorPlanA || loadedPlanA?.error) && (
                      <div className='rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800'>
                        Plan A: {loadedPlanA?.error || (errorPlanA as Error)?.message}
                      </div>
                    )}
                    {(errorPlanB || loadedPlanB?.error) && (
                      <div className='rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800'>
                        Plan B: {loadedPlanB?.error || (errorPlanB as Error)?.message}
                      </div>
                    )}

                    {loadedPlanA?.content && loadedPlanB?.content ? (
                      <ExecutionPlanCompareView
                        beforeXml={loadedPlanA.content}
                        afterXml={loadedPlanB.content}
                        beforeLabel={planAssetA?.filename ?? 'Plan A'}
                        afterLabel={planAssetB?.filename ?? 'Plan B'}
                      />
                    ) : loadedPlanA?.content ? (
                      <ExecutionPlanViewer
                        rawText={loadedPlanA.content}
                        title={planAssetA?.filename}
                      />
                    ) : loadedPlanB?.content ? (
                      <ExecutionPlanViewer
                        rawText={loadedPlanB.content}
                        title={planAssetB?.filename}
                      />
                    ) : (
                      !isLoadingPlanA &&
                      !isLoadingPlanB && (
                        <div className='rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600'>
                          Chọn Plan A (và Plan B nếu cần so sánh) từ danh sách
                          tệp của phiên. Giao diện không tự ghép cặp theo thứ tự
                          hay tên tệp.
                        </div>
                      )
                    )}
                  </div>
                )}

                {sessionFiles.length > 0 && (
                  <div className='space-y-1.5'>
                    <div className='text-xs font-medium text-slate-700'>
                      Tệp chứng minh trong phiên ({sessionFiles.length})
                    </div>
                    <div className='flex flex-wrap gap-1.5'>
                      {sessionFiles.map((f) => (
                        <button
                          key={f.id}
                          type='button'
                          onClick={() => setPreviewFile(f)}
                          className='inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 font-mono text-[11px] text-slate-700 hover:border-slate-300 hover:bg-slate-50'
                        >
                          <Eye className='size-3 text-slate-500' />
                          <span>{f.filename}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <>
                <div className='space-y-1'>
                  <div className='flex flex-wrap items-center justify-between gap-2'>
                    <h4 className='text-sm font-semibold text-slate-900'>
                      {SYNTHETIC_SP_TECH_REPORT.title}
                    </h4>
                    <Badge
                      variant='outline'
                      className='border-amber-200 bg-amber-50 text-[10px] text-amber-800'
                    >
                      Fixture Synthetic Vòng A
                    </Badge>
                  </div>
                  <p className='text-[11px] text-slate-500'>
                    {SYNTHETIC_SP_TECH_REPORT.provenance}
                  </p>
                </div>

                <ExecutionPlanCompareView
                  beforeXml={SYNTHETIC_SQLPLAN_TEXT}
                  afterXml={SYNTHETIC_SQLPLAN_AFTER_TEXT}
                  beforeLabel='sp_GetPatientOrders.sqlplan (Before)'
                  afterLabel='sp_GetPatientOrders_after.sqlplan (After)'
                  availablePlans={[
                    {
                      id: 'att_input_sqlplan_02',
                      label: 'sp_GetPatientOrders.sqlplan (Before)',
                      rawText: SYNTHETIC_SQLPLAN_TEXT,
                    },
                    {
                      id: 'art_output_sqlplan_after',
                      label: 'sp_GetPatientOrders_after.sqlplan (After)',
                      rawText: SYNTHETIC_SQLPLAN_AFTER_TEXT,
                    },
                  ]}
                />

                <div className='space-y-1.5'>
                  <div className='text-xs font-medium text-slate-700'>
                    Bảng đối chiếu hiệu năng & nguồn chứng minh
                  </div>
                  <div className='overflow-x-auto rounded-lg border border-slate-200'>
                    <table className='w-full border-collapse text-left text-[11px]'>
                      <thead className='bg-slate-50 text-slate-600'>
                        <tr className='border-b border-slate-200'>
                          <th className='px-2.5 py-1.5 font-medium'>Chỉ số</th>
                          <th className='px-2.5 py-1.5 font-medium'>Trước</th>
                          <th className='px-2.5 py-1.5 font-medium'>Sau</th>
                          <th className='px-2.5 py-1.5 font-medium'>Nguồn</th>
                        </tr>
                      </thead>
                      <tbody className='divide-y divide-slate-100'>
                        {SYNTHETIC_SP_TECH_REPORT.metrics.map((m) => (
                          <tr key={m.label}>
                            <td className='px-2.5 py-1.5 font-medium text-slate-800'>
                              {m.label}
                            </td>
                            <td className='px-2.5 py-1.5 text-slate-600'>
                              {m.before}
                            </td>
                            <td className='px-2.5 py-1.5 font-medium text-emerald-700'>
                              {m.after}
                            </td>
                            <td className='px-2.5 py-1.5 font-mono text-[10px] text-slate-500'>
                              {m.source}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className='space-y-1.5 rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs text-slate-700'>
                  {SYNTHETIC_SP_TECH_REPORT.summaryMarkdown
                    .split('\n')
                    .map((line, i) =>
                      line.startsWith('### ') ? (
                        <div
                          key={i}
                          className='pt-1 font-semibold text-slate-900'
                        >
                          {line.replace('### ', '')}
                        </div>
                      ) : line.trim() ? (
                        <p key={i} className='leading-relaxed'>
                          {line}
                        </p>
                      ) : null
                    )}
                </div>

                <div className='space-y-1.5'>
                  <div className='text-xs font-medium text-slate-700'>
                    Tệp chứng minh liên kết (bấm để xem chi tiết / sơ đồ Plan)
                  </div>
                  <div className='flex flex-wrap gap-1.5'>
                    {SYNTHETIC_SP_TECH_REPORT.linkedFileIds
                      .map((id) =>
                        INITIAL_SYNTHETIC_FILE_LIBRARY.find((f) => f.id === id)
                      )
                      .filter((f): f is FileAssetRecord => Boolean(f))
                      .map((f) => (
                        <button
                          key={f.id}
                          type='button'
                          onClick={() => setPreviewFile(f)}
                          className='inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 font-mono text-[11px] text-slate-700 hover:border-slate-300 hover:bg-slate-50'
                        >
                          <Eye className='size-3 text-slate-500' />
                          <span>{f.filename}</span>
                        </button>
                      ))}
                  </div>
                </div>
              </>
            )}
          </div>
        )}

        {activeTab.kind === 'jsonl' && (
          <div className='space-y-3'>
            <div className='text-[11px] text-slate-500'>
              {IS_ROUND_A_MOCK
                ? 'Bản trích xuất từ OpenCode (Staging-Mock). Raw audit log chưa khả dụng.'
                : 'Bản trích xuất từ OpenCode native session/event stream. Raw audit log chưa khả dụng.'}
            </div>

            <div className='grid grid-cols-2 gap-2 sm:grid-cols-4'>
              <div className='rounded-md border border-slate-200 bg-slate-50 p-2'>
                <div className='text-[10px] text-slate-500'>Input</div>
                <div className='font-mono font-semibold text-slate-900'>
                  {formatTokenCount(liveTokens.input)}
                </div>
              </div>
              <div className='rounded-md border border-slate-200 bg-slate-50 p-2'>
                <div className='text-[10px] text-slate-500'>Cache Read</div>
                <div className='font-mono font-semibold text-emerald-700'>
                  {formatTokenCount(liveTokens.cacheRead)}
                </div>
              </div>
              <div className='rounded-md border border-slate-200 bg-slate-50 p-2'>
                <div className='text-[10px] text-slate-500'>Output</div>
                <div className='font-mono font-semibold text-slate-900'>
                  {formatTokenCount(liveTokens.output)}
                </div>
              </div>
              <div className='rounded-md border border-slate-200 bg-slate-50 p-2'>
                <div className='text-[10px] text-slate-500'>Reasoning</div>
                <div className='font-mono font-semibold text-slate-900'>
                  {formatTokenCount(liveTokens.reasoning)}
                </div>
              </div>
            </div>

            {liveJsonlLines.length === 0 ? (
              <div className='rounded-lg border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500'>
                Chưa có dữ liệu sự kiện JSONL trong phiên này.
              </div>
            ) : (
              <pre className='overflow-x-auto rounded-lg border border-slate-200 bg-slate-50 p-2.5 font-mono text-[11px] text-slate-800'>
                {jsonlText}
              </pre>
            )}

            {IS_ROUND_A_MOCK && (
              <div className='space-y-1.5 border-t border-slate-200 pt-2.5'>
                <div className='font-medium text-slate-700'>
                  Kiểm thử nhanh tương tác (Staging-Mock)
                </div>
                <div className='grid grid-cols-1 gap-1.5'>
                  <Button
                    type='button'
                    variant='outline'
                    size='sm'
                    className='h-7 justify-start border-slate-200 text-xs'
                    onClick={onTriggerPermission}
                  >
                    Kích hoạt yêu cầu cấp quyền (Permission)
                  </Button>
                  <Button
                    type='button'
                    variant='outline'
                    size='sm'
                    className='h-7 justify-start border-slate-200 text-xs'
                    onClick={onTriggerQuestion}
                  >
                    Kích hoạt câu hỏi (Question)
                  </Button>
                  <Button
                    type='button'
                    variant='outline'
                    size='sm'
                    className='h-7 justify-start border-slate-200 text-xs'
                    onClick={onToggleLock}
                  >
                    Đổi khóa trạng thái ({statusData?.lock_state ?? 'idle'})
                  </Button>
                  <Button
                    type='button'
                    variant='outline'
                    size='sm'
                    className='h-7 justify-start border-slate-200 text-xs'
                    onClick={onToggleQuickApproval}
                  >
                    Ẩn/hiện thanh duyệt nhanh trên composer
                  </Button>
                </div>
              </div>
            )}
          </div>
        )}

        {activeTab.kind === 'knowledge' && (
          <KnowledgeTraceTabView
            liveKnowledge={liveKnowledge}
            coreUsage={coreTrajectoryDetail?.knowledge_usage ?? null}
            isLoading={isKnowledgeLoading}
            isError={isKnowledgeError}
            errorMessage={
              knowledgeError instanceof Error
                ? knowledgeError.message
                : undefined
            }
            onRetry={() => void refetchKnowledge()}
            reflectionStatus={harnessStateForReflect?.reflection_status ?? null}
            automaticLearning={harnessStateForReflect?.automatic_learning ?? null}
            learningRetrieval={learningRetrievalResp ?? null}
            learningStatus={learningStatusResp ?? null}
            sessionId={sessionId}
            selectedPath={selectedKnowledgePath}
            onSelectPath={(p) =>
              setSelectedKnowledgePath((prev) => (prev === p ? null : p))
            }
            hasWhitelistedParams={Boolean(knowledgeFileParams)}
            selectedFileContent={selectedKnowledgeFile?.content}
            isFileLoading={isKnowledgeFileLoading}
            fileError={
              knowledgeFileError instanceof Error
                ? knowledgeFileError.message
                : undefined
            }
          />
        )}
      </div>

      <FilePreviewDialog
        file={previewFile}
        open={Boolean(previewFile)}
        onOpenChange={(open) => {
          if (!open) setPreviewFile(null)
        }}
      />
    </div>
  )
}

function StatusBadge({
  status,
  prefix,
}: {
  status: KnowledgeToolStatus
  prefix?: string
}) {
  const label =
    status === 'completed'
      ? 'Thành công (Đã truy xuất)'
      : status === 'running'
        ? 'Đang thực hiện'
        : status === 'error'
          ? 'Thất bại'
          : 'Chưa có dữ liệu kiểm chứng'
  const cls =
    status === 'completed'
      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
      : status === 'running'
        ? 'border-sky-200 bg-sky-50 text-sky-700'
        : status === 'error'
          ? 'border-rose-200 bg-rose-50 text-rose-700'
          : 'border-amber-200 bg-amber-50 text-amber-800'
  return (
    <Badge variant='outline' className={`shrink-0 text-[10px] ${cls}`}>
      {prefix ? `${prefix} · ${label}` : label}
    </Badge>
  )
}

function KnowledgeTraceTabView({
  liveKnowledge,
  coreUsage,
  isLoading,
  isError,
  errorMessage,
  onRetry,
  reflectionStatus,
  automaticLearning,
  learningRetrieval,
  learningStatus,
  sessionId,
  selectedPath,
  onSelectPath,
  hasWhitelistedParams,
  selectedFileContent,
  isFileLoading,
  fileError,
}: {
  liveKnowledge?: LiveKnowledgeTrace
  coreUsage: KnowledgeUsageInfo | null
  isLoading: boolean
  isError: boolean
  errorMessage?: string
  onRetry: () => void
  reflectionStatus: {
    live_session_reflect: string
    http_status?: number
    reason?: string
    ppc_endpoint?: string
    automatic_reflection_enabled?: boolean
    automatic_admission_enabled?: boolean
    teacher_mcp_enabled?: boolean
    note?: string
  } | null
  automaticLearning?: {
    reflected_sessions_count?: number
    total_candidates?: number
    counts_by_lifecycle_state?: Record<string, number>
    watcher_progress?: WatcherProgressInfo | null
  } | null
  learningRetrieval: LearningRetrievalEvidenceResponse | null
  learningStatus: LearningStatusResponse | null
  sessionId?: string
  selectedPath: string | null
  onSelectPath: (path: string) => void
  hasWhitelistedParams: boolean
  selectedFileContent?: string
  isFileLoading: boolean
  fileError?: string
}) {
  const [exportStatusByKey, setExportStatusByKey] = useState<
    Record<string, { ok: boolean; message: string }>
  >({})

  const handleExportRevision = async (
    exportKey: string,
    filePath: string,
    revision?: string
  ) => {
    setExportStatusByKey((prev) => ({
      ...prev,
      [exportKey]: { ok: true, message: 'Đang tải...' },
    }))
    try {
      const res = await adminApi.exportLearningArtifact({
        path: filePath,
        revision,
      })
      if (!res.ok) {
        if (res.status === 409) {
          setExportStatusByKey((prev) => ({
            ...prev,
            [exportKey]: {
              ok: false,
              message: `Phiên bản lịch sử không còn khả dụng (HTTP 409 · ${res.error ?? 'revision_unavailable'}). Không tự động tải bản hiện tại.`,
            },
          }))
          return
        }
        setExportStatusByKey((prev) => ({
          ...prev,
          [exportKey]: {
            ok: false,
            message: `Lỗi xuất tệp (HTTP ${res.status}): ${res.error ?? 'UNKNOWN'}`,
          },
        }))
        return
      }
      if (res.blob && typeof window !== 'undefined') {
        const url = URL.createObjectURL(res.blob)
        const a = document.createElement('a')
        a.href = url
        a.download = res.filename || 'artifact'
        document.body.appendChild(a)
        a.click()
        a.remove()
        URL.revokeObjectURL(url)
      }
      setExportStatusByKey((prev) => ({
        ...prev,
        [exportKey]: {
          ok: true,
          message: `Đã tải (SHA-256: ${res.sha256 ? `${res.sha256.slice(0, 12)}…` : 'UNKNOWN'})`,
        },
      }))
    } catch (e) {
      setExportStatusByKey((prev) => ({
        ...prev,
        [exportKey]: {
          ok: false,
          message: e instanceof Error ? e.message : 'Lỗi xuất tệp',
        },
      }))
    }
  }

  const skillRecords = useMemo(
    () => mergeSkillCalls(liveKnowledge?.skillCalls, coreUsage),
    [coreUsage, liveKnowledge?.skillCalls]
  )

  const memoryRecords = useMemo(
    () =>
      mergeReadCalls(
        liveKnowledge?.memoryReads,
        coreUsage?.memory_reads,
        coreUsage?.measured,
        'memory'
      ),
    [coreUsage?.measured, coreUsage?.memory_reads, liveKnowledge?.memoryReads]
  )

  const expRecords = useMemo(
    () =>
      mergeReadCalls(
        liveKnowledge?.experienceReads,
        coreUsage?.experience_reads,
        coreUsage?.measured,
        'unknown'
      ),
    [
      coreUsage?.experience_reads,
      coreUsage?.measured,
      liveKnowledge?.experienceReads,
    ]
  )

  const isTelemetryMeasured = coreUsage?.measured === true

  return (
    <div className='min-w-0 space-y-3'>
      <div className='rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-600'>
        Chỉ hiển thị bằng chứng truy xuất thật từ OpenCode tool trace và{' '}
        <code className='font-mono'>knowledge_usage</code>.{' '}
        <strong>Đã truy xuất (Retrieved) ≠ Đã vận dụng (Applied)</strong>.
        {coreUsage?.application_status && (
          <div className='mt-1 font-mono text-[10px] text-slate-500'>
            application_status: {coreUsage.application_status}
            {typeof coreUsage.failed_or_pending_calls === 'number' &&
              ` · failed_or_pending: ${coreUsage.failed_or_pending_calls}`}
          </div>
        )}
      </div>

      {isError && (
        <div className='flex items-center justify-between gap-2 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-[11px] text-rose-700'>
          <span className='min-w-0 truncate'>
            Không tải được telemetry kiến thức:{' '}
            {errorMessage || 'Lỗi kết nối Core'}
          </span>
          <button
            type='button'
            onClick={onRetry}
            className='shrink-0 rounded border border-rose-200 bg-white px-2 py-0.5 font-medium text-rose-700 hover:bg-rose-100'
          >
            Thử lại
          </button>
        </div>
      )}

      <div className='space-y-1.5 rounded-lg border border-slate-200 bg-white p-3'>
        <div className='flex items-center justify-between gap-2'>
          <div className='flex items-center gap-1.5 font-medium text-slate-900'>
            <Wrench className='size-3.5 text-emerald-600' />
            <span>Native Skill AI đã chủ động gọi</span>
          </div>
          <Badge variant='outline' className='text-[10px] text-slate-600'>
            {skillRecords.length > 0
              ? skillRecords.length
              : isTelemetryMeasured
                ? 0
                : 'Chưa có dữ liệu kiểm chứng'}
          </Badge>
        </div>
        {isLoading && skillRecords.length === 0 ? (
          <div className='text-slate-500'>Đang kiểm tra trace từ Core...</div>
        ) : skillRecords.length === 0 ? (
          <div className='flex items-center justify-between gap-2 text-slate-500'>
            <span>
              {isTelemetryMeasured
                ? 'Phiên này chưa có lệnh gọi skill nào.'
                : 'Chưa có dữ liệu kiểm chứng từ Core telemetry.'}
            </span>
            {!isTelemetryMeasured && !isError && (
              <button
                type='button'
                onClick={onRetry}
                className='shrink-0 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700 hover:bg-slate-100'
              >
                Làm mới
              </button>
            )}
          </div>
        ) : (
          <ul className='space-y-1'>
            {skillRecords.map((sk) => (
              <li
                key={sk.key}
                className='flex items-center justify-between gap-2 rounded border border-slate-100 bg-slate-50 px-2.5 py-1.5'
              >
                <span className='min-w-0 truncate font-mono font-medium text-slate-900'>
                  {sk.label}
                </span>
                <StatusBadge status={sk.status} />
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className='space-y-2 rounded-lg border border-slate-200 bg-white p-3'>
        <div className='flex items-center gap-1.5 font-medium text-slate-900'>
          <Brain className='size-3.5 text-violet-600' />
          <span>Memory & Experience đã đọc (read tool)</span>
        </div>

        {memoryRecords.length === 0 && expRecords.length === 0 ? (
          <div className='text-slate-500'>
            {isTelemetryMeasured
              ? 'Phiên này chưa đọc tệp Memory hoặc Experience nào.'
              : 'Chưa có dữ liệu kiểm chứng từ Core telemetry.'}
          </div>
        ) : (
          <div className='space-y-1.5'>
            {memoryRecords.map((m) => (
              <button
                key={m.key}
                type='button'
                onClick={() => onSelectPath(m.label)}
                className='flex w-full items-center justify-between gap-2 rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-left hover:bg-slate-100'
              >
                <span className='min-w-0 truncate font-mono text-[11px] text-slate-800'>
                  {m.label}
                </span>
                <StatusBadge status={m.status} prefix='Memory' />
              </button>
            ))}
            {expRecords.map((e) => (
              <button
                key={e.key}
                type='button'
                onClick={() => onSelectPath(e.label)}
                className='flex w-full items-center justify-between gap-2 rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-left hover:bg-slate-100'
              >
                <span className='min-w-0 truncate font-mono text-[11px] text-slate-800'>
                  {e.label}
                </span>
                <StatusBadge
                  status={e.status}
                  prefix={
                    e.provenance === 'teacher_candidate'
                      ? 'Teacher'
                      : e.provenance === 'local_learned'
                        ? 'Local'
                        : 'Experience'
                  }
                />
              </button>
            ))}
          </div>
        )}

        {selectedPath && (
          <div className='mt-2 rounded-md border border-slate-200 bg-slate-50 p-2.5'>
            <div className='mb-1 truncate font-mono text-[11px] text-slate-500'>
              {selectedPath}
            </div>
            {!hasWhitelistedParams ? (
              <div className='text-[11px] text-slate-600'>
                Đường dẫn nằm ngoài whitelist `/api/admin/harness/file` — chỉ
                hiển thị đường dẫn đã ghi nhận trong trace.
              </div>
            ) : isFileLoading ? (
              <div className='text-[11px] text-slate-500'>
                Đang tải nội dung kiến thức...
              </div>
            ) : fileError ? (
              <div className='text-[11px] text-amber-800'>{fileError}</div>
            ) : (
              <pre className='max-h-60 overflow-auto whitespace-pre-wrap font-mono text-[11px] text-slate-800'>
                {selectedFileContent}
              </pre>
            )}
          </div>
        )}
      </div>

      <div className='space-y-2 rounded-lg border border-slate-200 bg-white p-3'>
        <div className='flex flex-wrap items-center justify-between gap-2'>
          <span className='font-medium text-slate-900'>
            Ngữ cảnh &amp; Ngân sách Token (Context Contract {learningStatus?.contract_version ?? 'v2.1'})
          </span>
          {learningStatus?.context_capability ? (
            <Badge
              variant='outline'
              className={
                learningStatus.context_capability.context_verified === true
                  ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                  : 'border-amber-200 bg-amber-50 text-[10px] text-amber-800'
              }
            >
              {learningStatus.context_capability.context_verified === true
                ? `Runtime Verified (${learningStatus.context_capability.source ?? 'UNKNOWN'})`
                : `Unverified (${learningStatus.context_capability.source ?? 'UNKNOWN'})`}
            </Badge>
          ) : (
            <Badge variant='outline' className='border-slate-200 bg-slate-100 text-[10px] text-slate-600'>
              UNKNOWN
            </Badge>
          )}
        </div>
        {learningStatus?.context_capability ? (
          <div className='grid grid-cols-2 gap-x-3 gap-y-1 text-[10px] text-slate-600'>
            <span>
              configured_context:{' '}
              <code className='font-mono'>
                {learningStatus.context_capability.configured_context ?? 'UNKNOWN'}
              </code>
            </span>
            <span>
              runtime_verified_context:{' '}
              <code className='font-mono'>
                {learningStatus.context_capability.context_verified === true
                  ? (learningStatus.context_capability.runtime_verified_context ??
                    learningStatus.context_capability.context_limit ??
                    'UNKNOWN')
                  : 'UNKNOWN'}
              </code>
            </span>
            <span>
              effective_context:{' '}
              <code className='font-mono'>
                {learningStatus.context_capability.effective_context ??
                  learningStatus.context_capability.context_limit ??
                  'UNKNOWN'}
              </code>
            </span>
            <span>
              output_reserve:{' '}
              <code className='font-mono'>
                {learningStatus.context_capability.output_reserve ?? 'UNKNOWN'}
              </code>
            </span>
            <span>
              safety_margin:{' '}
              <code className='font-mono'>
                {learningStatus.context_capability.safety_margin ?? 'UNKNOWN'}
              </code>
            </span>
            <span>
              available_input_budget:{' '}
              <code className='font-mono'>
                {learningStatus.context_capability.available_input_budget ?? 'UNKNOWN'}
              </code>
            </span>
            <span>
              token_count ({learningStatus.context_capability.mode ?? 'UNKNOWN'}):{' '}
              <code className='font-mono'>
                {learningStatus.context_capability.token_count ?? 'UNKNOWN'}
              </code>
            </span>
            <span>
              safe_fit:{' '}
              <code className='font-mono'>
                {learningStatus.context_capability.safe_fit === undefined ||
                learningStatus.context_capability.safe_fit === null
                  ? 'UNKNOWN'
                  : String(learningStatus.context_capability.safe_fit)}
              </code>
            </span>
          </div>
        ) : (
          <div className='text-[11px] text-slate-500'>
            Chưa có dữ liệu <code className='font-mono'>context_capability</code> từ Core (UNKNOWN).
          </div>
        )}
      </div>

      <div className='space-y-2 rounded-lg border border-slate-200 bg-white p-3'>
        <div className='flex flex-wrap items-center justify-between gap-2'>
          <span className='font-medium text-slate-900'>
            Bằng chứng truy xuất từ Core (/api/learning/retrieval-evidence)
          </span>
          {learningStatus?.ok && (
            <div className='flex flex-wrap items-center gap-1'>
              <Badge
                variant='outline'
                className='border-slate-200 bg-slate-50 text-[10px] text-slate-700'
              >
                model_driven: {String(learningStatus.model_driven ?? 'unknown')}
              </Badge>
              <Badge
                variant='outline'
                className='border-slate-200 bg-slate-50 text-[10px] text-slate-700'
              >
                auto_reflection: {String(learningStatus.auto_reflection_enabled ?? 'unknown')}
              </Badge>
            </div>
          )}
        </div>
        {!learningRetrieval ? (
          <div className='text-[11px] text-slate-500'>
            Chưa có dữ liệu từ <code className='font-mono'>/api/learning/retrieval-evidence</code>.
          </div>
        ) : !learningRetrieval.ok ? (
          <div className='rounded border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-[11px] text-rose-700'>
            Không đọc được <code className='font-mono'>/api/learning/retrieval-evidence</code>
            {learningRetrieval.http_status ? ` (HTTP ${learningRetrieval.http_status})` : ''}
            {learningRetrieval.error ? `: ${learningRetrieval.error}` : ''}
          </div>
        ) : learningRetrieval.items.length === 0 ? (
          <div className='text-[11px] text-slate-500'>
            {sessionId
              ? `Phiên ${sessionId} chưa ghi nhận lượt truy xuất kiến thức hoàn tất nào trên Core.`
              : 'Chưa ghi nhận lượt truy xuất kiến thức hoàn tất nào trên Core.'}
          </div>
        ) : (
          <div className='space-y-2'>
            {learningRetrieval.items.map((item, idx) => {
              const retStatus = item.retrieval_status?.trim() || 'UNKNOWN'
              const appStatus = item.application_status?.trim() || 'UNKNOWN'
              const revStatus = item.revision_status?.trim() || 'UNKNOWN'
              const analysisStatus = item.analysis_status?.trim() || 'UNKNOWN'
              const readTimeRev =
                item.read_time_artifact_sha256 &&
                item.read_time_artifact_sha256 !== 'UNKNOWN'
                  ? item.read_time_artifact_sha256
                  : item.artifact_revision && item.artifact_revision !== 'UNKNOWN'
                    ? item.artifact_revision
                    : undefined
              const toolOutHash = item.tool_output_sha256 || item.retrieved_sha256
              const diskHash =
                item.current_disk_sha256 && item.current_disk_sha256 !== 'UNKNOWN'
                  ? item.current_disk_sha256
                  : undefined
              const isHex64 = (v?: string) => Boolean(v && /^[0-9a-fA-F]{64}$/.test(v))
              const ranges = item.read_coverage?.ranges ?? item.read_ranges ?? []
              const hasTruncatedRange = ranges.some((r) => r.truncated === true)
              const itemKey = `${item.session_id}-${item.msg_id ?? idx}-${item.filePath}`
              const expState = exportStatusByKey[itemKey]
              const evRefs =
                item.evidence_references?.length
                  ? item.evidence_references
                  : item.evidence_citations ?? []
              return (
                <div
                  key={itemKey}
                  className='space-y-1.5 rounded border border-slate-200 bg-slate-50 px-2.5 py-2 text-[11px]'
                >
                  <div className='flex flex-wrap items-start justify-between gap-2'>
                    <div className='min-w-0 flex-1'>
                      <div className='truncate font-mono text-slate-800' title={item.filePath}>
                        {item.filePath}
                      </div>
                      <div className='flex flex-wrap items-center gap-x-2 text-[10px] text-slate-500'>
                        {item.discovery_status && <span>Discovery: {item.discovery_status}</span>}
                        {item.msg_id && <span>msg: {item.msg_id}</span>}
                        {item.artifact_size !== undefined && (
                          <span>artifact: {item.artifact_size} B</span>
                        )}
                        {item.output_bytes !== undefined && <span>output: {item.output_bytes} B</span>}
                      </div>
                    </div>
                    <div className='flex flex-wrap items-center gap-1'>
                      <Badge
                        variant='outline'
                        className={
                          retStatus === 'RETRIEVED'
                            ? 'border-sky-200 bg-sky-50 text-[10px] text-sky-700'
                            : 'border-slate-200 bg-slate-100 text-[10px] text-slate-600'
                        }
                      >
                        Truy xuất: {retStatus}
                      </Badge>
                      <Badge
                        variant='outline'
                        className={
                          appStatus === 'APPLIED'
                            ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                            : appStatus === 'NOT_APPLIED'
                              ? 'border-amber-200 bg-amber-50 text-[10px] text-amber-800'
                              : 'border-slate-200 bg-slate-100 text-[10px] text-slate-600'
                        }
                      >
                        Vận dụng: {appStatus}
                      </Badge>
                      <Badge
                        variant='outline'
                        className={
                          revStatus === 'SAME'
                            ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                            : revStatus === 'CHANGED'
                              ? 'border-amber-200 bg-amber-50 text-[10px] text-amber-800'
                              : 'border-slate-200 bg-slate-100 text-[10px] text-slate-600'
                        }
                      >
                        Revision: {revStatus}
                      </Badge>
                    </div>
                  </div>

                  {/* Provenance hashes (strictly separated) */}
                  <div className='grid grid-cols-1 gap-0.5 rounded border border-slate-200/80 bg-white px-2 py-1 text-[10px] text-slate-600'>
                    <div>
                      original_artifact_sha256:{' '}
                      <code className='font-mono'>
                        {item.original_artifact_sha256 || 'UNKNOWN'}
                      </code>
                    </div>
                    <div>
                      read_time_artifact_sha256:{' '}
                      <code className='font-mono'>
                        {item.read_time_artifact_sha256 || 'UNKNOWN'}
                      </code>
                    </div>
                    <div>
                      artifact_content_sha256:{' '}
                      <code className='font-mono'>
                        {item.artifact_content_sha256 || 'UNKNOWN'}
                      </code>
                    </div>
                    <div>
                      tool_output_sha256:{' '}
                      <code className='font-mono'>{toolOutHash || 'UNKNOWN'}</code>
                    </div>
                    <div>
                      normalized_text_sha256:{' '}
                      <code className='font-mono'>
                        {item.normalized_text_sha256 || 'UNKNOWN'}
                      </code>
                    </div>
                    <div>
                      current_disk_sha256:{' '}
                      <code className='font-mono'>{diskHash || 'UNKNOWN'}</code>
                    </div>
                    <div>
                      artifact_revision:{' '}
                      <code className='font-mono'>{item.artifact_revision || 'UNKNOWN'}</code>
                      {' · '}file_changed_since_read:{' '}
                      <code className='font-mono'>
                        {item.file_changed_since_read === undefined
                          ? 'UNKNOWN'
                          : String(item.file_changed_since_read)}
                      </code>
                      {item.provenance_note ? ` · ${item.provenance_note}` : ''}
                    </div>
                    <div className='flex flex-wrap gap-x-3 gap-y-0.5'>
                      <span>
                        CAS Integrity:{' '}
                        <code className='font-mono'>
                          {item.cas_integrity_verified === undefined ||
                          item.cas_integrity_verified === null
                            ? 'UNKNOWN'
                            : String(item.cas_integrity_verified)}
                        </code>
                      </span>
                      <span>
                        Normalized Range Match:{' '}
                        <code className='font-mono'>
                          {item.normalized_range_match === undefined ||
                          item.normalized_range_match === null
                            ? 'UNKNOWN'
                            : String(item.normalized_range_match)}
                        </code>
                      </span>
                      <span>
                        Exact Revision Verified:{' '}
                        <code className='font-mono'>
                          {item.full_revision_verified === undefined ||
                          item.full_revision_verified === null
                            ? 'UNKNOWN'
                            : String(item.full_revision_verified)}
                        </code>
                      </span>
                    </div>
                  </div>

                  {/* Data Coverage (Stored / Accessible / Tool scanned / Read / Sent to Model / Analyzed / Incomplete / Unknown) */}
                  <div className='flex flex-wrap gap-x-3 gap-y-0.5 text-[10px] text-slate-600'>
                    <span>
                      Stored: <code>{item.stored_status || (diskHash ? 'STORED' : 'UNKNOWN')}</code>
                    </span>
                    <span>
                      Accessible:{' '}
                      <code>{item.accessible_status || (diskHash ? 'ACCESSIBLE' : 'UNKNOWN')}</code>
                    </span>
                    <span>
                      Tool scanned: <code>{item.tool_scanned_status || 'UNKNOWN'}</code>
                    </span>
                    <span>
                      Read:{' '}
                      <code>
                        {item.read_coverage?.status || 'UNKNOWN'}
                        {ranges.length > 0
                          ? ` (${ranges.map((r) => `L${r.start_line ?? '?'}-${r.end_line ?? '?'}/${r.total_lines ?? '?'}`).join(', ')})`
                          : ''}
                      </code>
                    </span>
                    <span>
                      Sent to Model: <code>{item.model_exposure_status || 'UNKNOWN'}</code>
                    </span>
                    <span>
                      Analyzed: <code>{analysisStatus}</code>
                    </span>
                    {hasTruncatedRange && (
                      <span className='font-medium text-amber-800'>Incomplete (truncated)</span>
                    )}
                  </div>

                  {/* Verification / Admission / Benefit */}
                  <div className='flex flex-wrap gap-x-3 gap-y-0.5 text-[10px] text-slate-600'>
                    <span>
                      knowledge_verification:{' '}
                      <code>{item.knowledge_verification || 'UNKNOWN'}</code>
                    </span>
                    <span>
                      admission_status: <code>{item.admission_status || 'UNKNOWN'}</code>
                    </span>
                    <span>
                      demonstrated_benefit: <code>{item.demonstrated_benefit ?? 'UNKNOWN'}</code>
                    </span>
                    {item.assessment_reason && (
                      <span className='text-slate-500'>{item.assessment_reason}</span>
                    )}
                  </div>

                  {evRefs.length > 0 && (
                    <div className='text-[10px] text-slate-600'>
                      Evidence refs: {evRefs.join(' · ')}
                    </div>
                  )}

                  {/* Historical Export controls */}
                  <div className='flex flex-wrap items-center gap-1.5 pt-0.5'>
                    <Button
                      type='button'
                      size='sm'
                      variant='outline'
                      className='h-6 px-2 text-[10px]'
                      disabled={!isHex64(readTimeRev)}
                      onClick={() =>
                        void handleExportRevision(itemKey, item.filePath, readTimeRev)
                      }
                    >
                      {isHex64(readTimeRev)
                        ? `Xuất bản lịch sử (${readTimeRev!.slice(0, 8)})`
                        : 'Bản lịch sử: UNKNOWN'}
                    </Button>
                    {isHex64(diskHash) && (
                      <Button
                        type='button'
                        size='sm'
                        variant='outline'
                        className='h-6 px-2 text-[10px]'
                        onClick={() =>
                          void handleExportRevision(itemKey, item.filePath, diskHash)
                        }
                      >
                        Xuất bản hiện tại ({diskHash!.slice(0, 8)})
                      </Button>
                    )}
                    {expState && (
                      <span
                        className={`text-[10px] ${
                          expState.ok ? 'text-emerald-700' : 'text-rose-700'
                        }`}
                      >
                        {expState.message}
                      </span>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      <div className='space-y-2 rounded-lg border border-slate-200 bg-white p-3'>
        <div className='flex flex-wrap items-center justify-between gap-2'>
          <span className='font-medium text-slate-900'>
            Trạng thái Reflection (Rút kinh nghiệm)
          </span>
          <Badge
            variant='outline'
            className='border-amber-200 bg-amber-50 text-[10px] text-amber-800'
          >
            {reflectionStatus
              ? reflectionStatus.http_status
                ? `Legacy: ${reflectionStatus.live_session_reflect} (${reflectionStatus.http_status})`
                : reflectionStatus.live_session_reflect
              : 'Chưa có dữ liệu kiểm chứng'}
          </Badge>
        </div>
        {reflectionStatus && (
          <div className='flex flex-wrap items-center gap-1.5'>
            <Badge
              variant='outline'
              className={
                reflectionStatus.automatic_reflection_enabled
                  ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                  : 'border-slate-200 bg-slate-50 text-[10px] text-slate-600'
              }
            >
              Automatic Reflection:{' '}
              {reflectionStatus.automatic_reflection_enabled === true
                ? 'ON'
                : reflectionStatus.automatic_reflection_enabled === false
                  ? 'OFF'
                  : 'UNKNOWN'}
            </Badge>
            <Badge
              variant='outline'
              className={
                reflectionStatus.automatic_admission_enabled
                  ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                  : 'border-slate-200 bg-slate-50 text-[10px] text-slate-600'
              }
            >
              Automatic Admission:{' '}
              {reflectionStatus.automatic_admission_enabled === true
                ? 'ON'
                : reflectionStatus.automatic_admission_enabled === false
                  ? 'OFF'
                  : 'UNKNOWN'}
            </Badge>
            <Badge variant='outline' className='border-slate-200 bg-slate-50 text-[10px] text-slate-600'>
              Teacher MCP:{' '}
              {reflectionStatus.teacher_mcp_enabled === true
                ? 'ON'
                : reflectionStatus.teacher_mcp_enabled === false
                  ? 'OFF'
                  : 'UNKNOWN'}
            </Badge>
          </div>
        )}
        {automaticLearning && (
          <div className='flex flex-wrap gap-x-3 gap-y-0.5 text-[10px] text-slate-600'>
            <span>reflected_sessions: {automaticLearning.reflected_sessions_count ?? '—'}</span>
            <span>total_candidates: {automaticLearning.total_candidates ?? '—'}</span>
            {automaticLearning.counts_by_lifecycle_state && (
              <span className='font-mono'>
                {Object.entries(automaticLearning.counts_by_lifecycle_state)
                  .map(([k, v]) => `${k}: ${v}`)
                  .join(' · ')}
              </span>
            )}
          </div>
        )}
        {(learningStatus?.watcher_progress || automaticLearning?.watcher_progress) && (
          <WatcherProgressBar
            wp={learningStatus?.watcher_progress ?? automaticLearning?.watcher_progress}
            recoveryRequired={learningStatus?.recovery_required}
            recoveryError={learningStatus?.recovery_error}
            lastError={learningStatus?.last_watcher_error}
            lastRegistrySyncError={learningStatus?.last_registry_sync_error}
            perSessionErrors={learningStatus?.per_session_errors}
          />
        )}
        <div className='text-[11px] text-slate-500'>
          {reflectionStatus?.note
            ? reflectionStatus.note
            : reflectionStatus?.reason
              ? `Lý do: ${reflectionStatus.reason} — không hỗ trợ rút kinh nghiệm tự động từ phiên chat đã đóng; không replay hội thoại cũ.`
              : 'Chưa có dữ liệu trạng thái Reflection.'}
        </div>
      </div>
    </div>
  )
}

export function EvidenceSplitPanel(props: EvidenceSplitPanelProps) {
  const [isDesktop, setIsDesktop] = useState(
    typeof window !== 'undefined' ? window.innerWidth >= 1024 : true
  )
  const [widthPx, setWidthPx] = useState(560)
  const [isMaximized, setIsMaximized] = useState(false)
  const draggingRef = useRef(false)

  useEffect(() => {
    const onResize = () => setIsDesktop(window.innerWidth >= 1024)
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  useEffect(() => {
    const onMouseMove = (e: MouseEvent) => {
      if (!draggingRef.current) return
      const next = Math.max(
        380,
        Math.min(window.innerWidth - 360, window.innerWidth - e.clientX)
      )
      setWidthPx(next)
    }
    const onMouseUp = () => {
      draggingRef.current = false
    }
    window.addEventListener('mousemove', onMouseMove)
    window.addEventListener('mouseup', onMouseUp)
    return () => {
      window.removeEventListener('mousemove', onMouseMove)
      window.removeEventListener('mouseup', onMouseUp)
    }
  }, [])

  if (!props.open || props.tabs.length === 0) return null
  const activeTab =
    props.tabs.find((t) => t.id === props.activeTabId) ?? props.tabs[0]

  if (!isDesktop) {
    return (
      <Sheet open={props.open} onOpenChange={(o) => !o && props.onClosePanel()}>
        <SheetContent
          side='right'
          className='flex w-full max-w-full flex-col p-0 sm:max-w-lg [&>button]:hidden'
        >
          <SheetHeader className='sr-only'>
            <SheetTitle>Bằng chứng & Tổng quan</SheetTitle>
            <SheetDescription>Xem chi tiết bằng chứng</SheetDescription>
          </SheetHeader>
          <PanelInner
            sessionId={props.sessionId}
            tabs={props.tabs}
            activeTab={activeTab}
            liveCommands={props.liveCommands}
            liveFiles={props.liveFiles}
            liveTokens={props.liveTokens}
            liveJsonlLines={props.liveJsonlLines}
            liveKnowledge={props.liveKnowledge}
            focusCommand={props.focusCommand}
            onClearFocusCommand={props.onClearFocusCommand}
            onSelectTab={props.onSelectTab}
            onCloseTab={props.onCloseTab}
            onOpenCatalogTab={props.onOpenCatalogTab}
            onClosePanel={props.onClosePanel}
            isMaximized={false}
            onToggleMaximize={() => {}}
            isMobile
            telemetry={props.telemetry}
            statusData={props.statusData}
            onTriggerPermission={props.onTriggerPermission}
            onTriggerQuestion={props.onTriggerQuestion}
            onToggleLock={props.onToggleLock}
            onToggleQuickApproval={props.onToggleQuickApproval}
          />
        </SheetContent>
      </Sheet>
    )
  }

  return (
    <aside
      style={{
        width: isMaximized ? '62%' : `${Math.max(380, widthPx)}px`,
        minWidth: '380px',
      }}
      className='relative flex shrink-0 overflow-hidden border-l border-slate-200 bg-white'
    >
      <div
        role='separator'
        aria-orientation='vertical'
        aria-label='Kéo để thay đổi độ rộng bảng bằng chứng'
        onMouseDown={() => {
          draggingRef.current = true
        }}
        className='absolute inset-y-0 -start-1 z-10 w-2 cursor-col-resize hover:bg-slate-300/60'
      />
      <PanelInner
        sessionId={props.sessionId}
        tabs={props.tabs}
        activeTab={activeTab}
        liveCommands={props.liveCommands}
        liveFiles={props.liveFiles}
        liveTokens={props.liveTokens}
        liveJsonlLines={props.liveJsonlLines}
        liveKnowledge={props.liveKnowledge}
        focusCommand={props.focusCommand}
        onClearFocusCommand={props.onClearFocusCommand}
        onSelectTab={props.onSelectTab}
        onCloseTab={props.onCloseTab}
        onOpenCatalogTab={props.onOpenCatalogTab}
        onClosePanel={props.onClosePanel}
        isMaximized={isMaximized}
        onToggleMaximize={() => setIsMaximized((v) => !v)}
        isMobile={false}
        telemetry={props.telemetry}
        statusData={props.statusData}
        onTriggerPermission={props.onTriggerPermission}
        onTriggerQuestion={props.onTriggerQuestion}
        onToggleLock={props.onToggleLock}
        onToggleQuickApproval={props.onToggleQuickApproval}
      />
    </aside>
  )
}
