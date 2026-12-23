import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  BookOpen,
  Brain,
  Check,
  Copy,
  Download,
  FileCode2,
  FileJson,
  FileText,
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
import { adminApi } from '@/lib/admin-api'
import { IS_ROUND_A_MOCK, opencodeClient } from '@/lib/opencode-client'
import type {
  AdminStatus,
  KnowledgeUsageInfo,
  TelemetrySnapshot,
} from '@/mocks/admin-fixtures'

export interface SessionFileDiff {
  file: string
  patch: string
  additions: number
  deletions: number
  status?: 'added' | 'deleted' | 'modified'
}

export type PanelTabKind = 'json' | 'terminal' | 'diff' | 'jsonl' | 'knowledge'

export interface LiveKnowledgeTrace {
  skillCalls: Array<{
    id: string
    name: string
    status: 'completed' | 'error' | 'running'
    output?: string
  }>
  memoryReads: Array<{
    id: string
    path: string
    status: 'completed' | 'error' | 'running'
  }>
  experienceReads: Array<{
    id: string
    path: string
    provenance: 'teacher_candidate' | 'local_learned' | 'unknown'
    status: 'completed' | 'error' | 'running'
  }>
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

export const CATALOG_TABS: Record<
  'json' | 'terminal' | 'diff' | 'jsonl' | 'knowledge',
  PanelTabItem
> = {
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
  onOpenCatalogTab: (
    kind: 'json' | 'terminal' | 'diff' | 'jsonl' | 'knowledge'
  ) => void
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
  onOpenCatalogTab: (
    kind: 'json' | 'terminal' | 'diff' | 'jsonl' | 'knowledge'
  ) => void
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

  const { data: coreTrajectoryDetail, isLoading: isKnowledgeLoading } =
    useQuery({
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

  const knowledgeRelPath = useMemo(() => {
    if (!selectedKnowledgePath) return null
    if (selectedKnowledgePath.includes('harness_active/memory/')) {
      return `memory/${selectedKnowledgePath.split('harness_active/memory/')[1]}`
    }
    if (
      selectedKnowledgePath.includes(
        'knowledge_teacher/candidate_experiences/'
      )
    ) {
      return `teacher_experiences/${selectedKnowledgePath.split('knowledge_teacher/candidate_experiences/')[1]}`
    }
    if (
      selectedKnowledgePath.startsWith('memory/') ||
      selectedKnowledgePath.startsWith('teacher_experiences/')
    ) {
      return selectedKnowledgePath
    }
    return null
  }, [selectedKnowledgePath])

  const {
    data: selectedKnowledgeFile,
    isLoading: isKnowledgeFileLoading,
    error: knowledgeFileError,
  } = useQuery({
    queryKey: ['harness-file', knowledgeRelPath],
    enabled: Boolean(knowledgeRelPath),
    queryFn: () => adminApi.getHarnessFile({ relPath: knowledgeRelPath! }),
    retry: false,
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
            reflectionStatus={harnessStateForReflect?.reflection_status ?? null}
            selectedPath={selectedKnowledgePath}
            onSelectPath={(p) =>
              setSelectedKnowledgePath((prev) => (prev === p ? null : p))
            }
            knowledgeRelPath={knowledgeRelPath}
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
    </div>
  )
}

function KnowledgeTraceTabView({
  liveKnowledge,
  coreUsage,
  isLoading,
  reflectionStatus,
  selectedPath,
  onSelectPath,
  knowledgeRelPath,
  selectedFileContent,
  isFileLoading,
  fileError,
}: {
  liveKnowledge?: LiveKnowledgeTrace
  coreUsage: KnowledgeUsageInfo | null
  isLoading: boolean
  reflectionStatus: {
    live_session_reflect: string
    http_status?: number
    reason?: string
    ppc_endpoint?: string
  } | null
  selectedPath: string | null
  onSelectPath: (path: string) => void
  knowledgeRelPath: string | null
  selectedFileContent?: string
  isFileLoading: boolean
  fileError?: string
}) {
  const skillNames = useMemo(() => {
    const map = new Map<
      string,
      { name: string; status: 'completed' | 'error' | 'running' }
    >()
    for (const s of liveKnowledge?.skillCalls ?? []) {
      map.set(s.name, { name: s.name, status: s.status })
    }
    if (coreUsage?.measured) {
      for (const name of coreUsage.skill_calls) {
        if (!map.has(name)) map.set(name, { name, status: 'completed' })
      }
    }
    return Array.from(map.values())
  }, [coreUsage, liveKnowledge?.skillCalls])

  const memoryPaths = useMemo(() => {
    const set = new Set<string>()
    for (const m of liveKnowledge?.memoryReads ?? []) set.add(m.path)
    if (coreUsage?.measured) {
      for (const p of coreUsage.memory_reads) set.add(p)
    }
    return Array.from(set)
  }, [coreUsage, liveKnowledge?.memoryReads])

  const expPaths = useMemo(() => {
    const set = new Set<string>()
    for (const e of liveKnowledge?.experienceReads ?? []) set.add(e.path)
    if (coreUsage?.measured) {
      for (const p of coreUsage.experience_reads) set.add(p)
    }
    return Array.from(set)
  }, [coreUsage, liveKnowledge?.experienceReads])

  return (
    <div className='min-w-0 space-y-3'>
      <div className='rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-600'>
        Chỉ hiển thị bằng chứng truy xuất thật từ OpenCode tool trace và{' '}
        <code className='font-mono'>knowledge_usage</code>.{' '}
        <strong>Đã truy xuất (Retrieved) ≠ Đã vận dụng (Applied)</strong>.
      </div>

      <div className='space-y-1.5 rounded-lg border border-slate-200 bg-white p-3'>
        <div className='flex items-center justify-between gap-2'>
          <div className='flex items-center gap-1.5 font-medium text-slate-900'>
            <Wrench className='size-3.5 text-emerald-600' />
            <span>Native Skill AI đã chủ động gọi</span>
          </div>
          <Badge variant='outline' className='text-[10px] text-slate-600'>
            {skillNames.length}
          </Badge>
        </div>
        {isLoading && skillNames.length === 0 ? (
          <div className='text-slate-500'>Đang kiểm tra trace từ Core...</div>
        ) : skillNames.length === 0 ? (
          <div className='text-slate-500'>
            {coreUsage?.measured === false
              ? 'Chưa đồng bộ telemetry từ Core (measured: false).'
              : 'Phiên này chưa có lệnh gọi skill nào.'}
          </div>
        ) : (
          <ul className='space-y-1'>
            {skillNames.map((sk) => (
              <li
                key={sk.name}
                className='flex items-center justify-between gap-2 rounded border border-slate-100 bg-slate-50 px-2.5 py-1.5'
              >
                <span className='font-mono font-medium text-slate-900'>
                  {sk.name}
                </span>
                <Badge
                  variant='outline'
                  className={
                    sk.status === 'error'
                      ? 'border-rose-200 bg-rose-50 text-[10px] text-rose-700'
                      : sk.status === 'running'
                        ? 'border-sky-200 bg-sky-50 text-[10px] text-sky-700'
                        : 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                  }
                >
                  {sk.status === 'error'
                    ? 'Lỗi'
                    : sk.status === 'running'
                      ? 'Đang gọi'
                      : 'Đã truy xuất'}
                </Badge>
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

        {memoryPaths.length === 0 && expPaths.length === 0 ? (
          <div className='text-slate-500'>
            {coreUsage?.measured === false
              ? 'Chưa đồng bộ telemetry từ Core (measured: false).'
              : 'Phiên này chưa đọc tệp Memory hoặc Experience nào.'}
          </div>
        ) : (
          <div className='space-y-1.5'>
            {memoryPaths.map((p) => (
              <button
                key={`mem-${p}`}
                type='button'
                onClick={() => onSelectPath(p)}
                className='flex w-full items-center justify-between gap-2 rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-left hover:bg-slate-100'
              >
                <span className='min-w-0 truncate font-mono text-[11px] text-slate-800'>
                  {p}
                </span>
                <Badge
                  variant='outline'
                  className='shrink-0 border-violet-200 bg-violet-50 text-[10px] text-violet-700'
                >
                  Memory · Đã truy xuất
                </Badge>
              </button>
            ))}
            {expPaths.map((p) => (
              <button
                key={`exp-${p}`}
                type='button'
                onClick={() => onSelectPath(p)}
                className='flex w-full items-center justify-between gap-2 rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-left hover:bg-slate-100'
              >
                <span className='min-w-0 truncate font-mono text-[11px] text-slate-800'>
                  {p}
                </span>
                <Badge
                  variant='outline'
                  className='shrink-0 border-sky-200 bg-sky-50 text-[10px] text-sky-700'
                >
                  {p.includes('knowledge_teacher') ||
                  p.includes('teacher_experiences')
                    ? 'Teacher · Đã truy xuất'
                    : 'Experience · Đã truy xuất'}
                </Badge>
              </button>
            ))}
          </div>
        )}

        {selectedPath && (
          <div className='mt-2 rounded-md border border-slate-200 bg-slate-50 p-2.5'>
            <div className='mb-1 truncate font-mono text-[11px] text-slate-500'>
              {selectedPath}
            </div>
            {!knowledgeRelPath ? (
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

      <div className='space-y-1 rounded-lg border border-slate-200 bg-white p-3'>
        <div className='flex items-center justify-between gap-2'>
          <span className='font-medium text-slate-900'>
            Trạng thái Reflection (Rút kinh nghiệm)
          </span>
          <Badge
            variant='outline'
            className='border-amber-200 bg-amber-50 text-[10px] text-amber-800'
          >
            {reflectionStatus
              ? reflectionStatus.http_status
                ? `${reflectionStatus.live_session_reflect} (${reflectionStatus.http_status})`
                : reflectionStatus.live_session_reflect
              : 'Chưa có dữ liệu kiểm chứng'}
          </Badge>
        </div>
        <div className='text-[11px] text-slate-500'>
          {reflectionStatus?.reason
            ? `Lý do: ${reflectionStatus.reason}`
            : 'Core chưa bật rút kinh nghiệm tự động theo phiên live.'}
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
