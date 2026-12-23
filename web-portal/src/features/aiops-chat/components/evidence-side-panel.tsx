import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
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
import {
  downloadTextAsOriginalFile,
  FilePreviewDialog,
} from '@/components/file-preview-dialog'
import {
  ExecutionPlanCompareView,
  ExecutionPlanViewer,
} from '@/components/execution-plan-viewer'
import { formatFileSize } from '@/features/aiops-chat/hooks/use-chat-attachments'
import {
  downloadAssetOriginalBytes,
  fetchFullPlanTextWithQuota,
  fileLibraryApi,
} from '@/lib/file-library-api'
import { IS_ROUND_A_MOCK, opencodeClient } from '@/lib/opencode-client'
import type { AdminStatus, TelemetrySnapshot } from '@/mocks/admin-fixtures'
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

  const catalogKeys = ['json', 'terminal', 'diff', 'jsonl', 'files', 'report'] as const
  const breadcrumbText = `${sessionId} › ${activeTab.title}`

  return (
    <div className='flex min-h-0 flex-1 flex-col bg-white'>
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
            {!IS_ROUND_A_MOCK && (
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
                        {f.raw_bytes_text && (
                          <Button
                            type='button'
                            size='icon'
                            variant='ghost'
                            className='size-7 text-slate-500'
                            aria-label={`Tải ${f.filename}`}
                            onClick={() =>
                              downloadTextAsOriginalFile(
                                f.filename,
                                f.raw_bytes_text ?? '',
                                f.mime_type
                              )
                            }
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
      className='relative flex shrink-0 border-l border-slate-200 bg-white'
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
