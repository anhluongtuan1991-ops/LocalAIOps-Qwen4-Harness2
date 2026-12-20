import { useEffect, useRef, useState } from 'react'
import {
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
import type { AdminStatus, TelemetrySnapshot } from '@/mocks/admin-fixtures'

export type PanelTabKind = 'json' | 'terminal' | 'diff' | 'jsonl'

export interface LiveTerminalCommand {
  id: string
  command: string
  status: 'completed' | 'error' | 'running'
  durationMs?: number
  stdout: string
  stderr: string
}

export interface PanelTabItem {
  id: string
  kind: PanelTabKind
  title: string
  breadcrumb: string
}

export const CATALOG_TABS: Record<
  'json' | 'terminal' | 'diff' | 'jsonl',
  PanelTabItem
> = {
  json: {
    id: 'tab_json_health',
    kind: 'json',
    title: 'Báo cáo (JSON)',
    breadcrumb: 'Lab Linux 01 › ses_demo_lab_01 › health-report-lab-01.json',
  },
  terminal: {
    id: 'tab_terminal_ssh',
    kind: 'terminal',
    title: 'Lệnh đã chạy',
    breadcrumb: 'Lab Linux 01 › ses_demo_lab_01 › Lệnh đã chạy',
  },
  diff: {
    id: 'tab_diff_mock',
    kind: 'diff',
    title: 'Thay đổi (Diff)',
    breadcrumb: 'Lab Linux 01 › ses_demo_lab_01 › Thay đổi (Diff)',
  },
  jsonl: {
    id: 'tab_jsonl_mock',
    kind: 'jsonl',
    title: 'Log kiểm toán (JSONL)',
    breadcrumb: 'Lab Linux 01 › ses_demo_lab_01 › Log kiểm toán (JSONL)',
  },
}

const HEALTH_REPORT_DATA = {
  host: 'lab-app-01.internal',
  checked_at: '2026-12-20T22:30:00+07:00',
  partitions: [
    { mount: '/', used: '18G', size: '50G', use_pct: 38, status: 'Bình thường' },
    { mount: '/data', used: '142G', size: '500G', use_pct: 29, status: 'Bình thường' },
  ],
  systemd_failed: 0,
  journal_err_24h: 0,
}

const FALLBACK_COMMANDS: LiveTerminalCommand[] = [
  {
    id: 'fallback_1',
    command: 'df -h / /data',
    status: 'completed',
    durationMs: 240,
    stdout:
      'Filesystem      Size  Used Avail Use% Mounted on\n/dev/sda2        50G   18G   30G  38% /\n/dev/sdb1       500G  142G  358G  29% /data',
    stderr: '',
  },
  {
    id: 'fallback_2',
    command: 'systemctl --failed --no-pager',
    status: 'completed',
    durationMs: 185,
    stdout: '0 loaded units listed.',
    stderr: '',
  },
  {
    id: 'fallback_3',
    command: 'journalctl -p err -n 5 --no-pager',
    status: 'completed',
    durationMs: 310,
    stdout: '-- No entries --\nKhông ghi nhận lỗi mức ERR trong 24 giờ qua.',
    stderr: '',
  },
]

const JSONL_RAW_LOG = [
  '{"type":"step_start","session":"ses_demo_lab_01","target":"lab-app-01.internal"}',
  '{"type":"tool","tool":"ssh_exec","cmd":"df -h / /data","exit":0,"ms":240}',
  '{"type":"tool","tool":"ssh_exec","cmd":"systemctl --failed --no-pager","exit":0,"ms":185}',
  '{"type":"tool","tool":"ssh_exec","cmd":"journalctl -p err -n 5 --no-pager","exit":0,"ms":310}',
  '{"type":"step_finish","tokens":{"input":1840,"cache_read":1024,"output":412,"reasoning":196}}',
].join('\n')

function TabIcon({ kind }: { kind: PanelTabKind }) {
  if (kind === 'json') return <FileJson className='size-3.5 shrink-0 text-sky-600' />
  if (kind === 'terminal') return <Terminal className='size-3.5 shrink-0 text-emerald-600' />
  if (kind === 'diff') return <FileCode2 className='size-3.5 shrink-0 text-violet-600' />
  return <FileText className='size-3.5 shrink-0 text-amber-600' />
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
  tabs: PanelTabItem[]
  activeTabId: string | null
  liveCommands: LiveTerminalCommand[]
  focusCommand: string | null
  onClearFocusCommand: () => void
  onSelectTab: (id: string) => void
  onCloseTab: (id: string) => void
  onOpenCatalogTab: (kind: 'json' | 'terminal' | 'diff' | 'jsonl') => void
  onClosePanel: () => void
  telemetry?: TelemetrySnapshot
  statusData?: AdminStatus
  onTriggerPermission: () => void
  onTriggerQuestion: () => void
  onToggleLock: () => void
  onToggleQuickApproval: () => void
}

function PanelInner({
  tabs,
  activeTab,
  liveCommands,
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
  tabs: PanelTabItem[]
  activeTab: PanelTabItem
  liveCommands: LiveTerminalCommand[]
  focusCommand: string | null
  onClearFocusCommand: () => void
  onSelectTab: (id: string) => void
  onCloseTab: (id: string) => void
  onOpenCatalogTab: (kind: 'json' | 'terminal' | 'diff' | 'jsonl') => void
  onClosePanel: () => void
  isMaximized: boolean
  onToggleMaximize: () => void
  isMobile: boolean
  telemetry?: TelemetrySnapshot
  statusData?: AdminStatus
  onTriggerPermission: () => void
  onTriggerQuestion: () => void
  onToggleLock: () => void
  onToggleQuickApproval: () => void
}) {
  const [jsonAsTable, setJsonAsTable] = useState(false)
  const [refreshTick, setRefreshTick] = useState(0)

  const commandsToRender =
    liveCommands.length > 0 ? liveCommands : FALLBACK_COMMANDS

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

  const getActiveText = () => {
    if (activeTab.kind === 'json') {
      return JSON.stringify(HEALTH_REPORT_DATA, null, 2)
    }
    if (activeTab.kind === 'terminal') {
      return commandsToRender
        .map((c) => `$ ${c.command}\n${c.stdout || c.stderr}`)
        .join('\n\n')
    }
    if (activeTab.kind === 'jsonl') {
      return JSONL_RAW_LOG
    }
    return 'proxy_read_timeout 3600s; proxy_buffering off;'
  }

  const copyActiveContent = async () => {
    const text = getActiveText()
    try {
      await navigator.clipboard?.writeText(text)
      toast.success('Đã sao chép nội dung tab hiện tại')
    } catch {
      toast.error('Không thể sao chép trong ngữ cảnh hiện tại')
    }
  }

  const downloadActiveContent = () => {
    const text = getActiveText()
    const ext =
      activeTab.kind === 'json'
        ? 'json'
        : activeTab.kind === 'jsonl'
          ? 'jsonl'
          : activeTab.kind === 'diff'
            ? 'diff'
            : 'log'
    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${activeTab.id}.${ext}`
    a.click()
    URL.revokeObjectURL(url)
  }

  const catalogKeys = ['json', 'terminal', 'diff', 'jsonl'] as const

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
          {activeTab.breadcrumb}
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
            aria-label='Làm mới dữ liệu mock'
            title='Làm mới'
            onClick={() => {
              setRefreshTick((n) => n + 1)
              toast.success('Đã làm mới dữ liệu giả lập')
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
            <div className='flex items-center justify-between'>
              <span className='font-medium text-slate-700'>
                Báo cáo kiểm tra hệ thống
              </span>
              <Button
                type='button'
                size='sm'
                variant='outline'
                className='h-6 border-slate-200 px-2 text-[11px]'
                onClick={() => setJsonAsTable((v) => !v)}
              >
                {jsonAsTable ? 'Xem JSON' : 'Xem dạng bảng'}
              </Button>
            </div>

            {jsonAsTable ? (
              <div className='overflow-x-auto rounded-lg border border-slate-200'>
                <table className='w-full border-collapse text-xs'>
                  <thead>
                    <tr className='border-b border-slate-200 bg-slate-50 text-start'>
                      <th className='px-2.5 py-1.5 text-start font-medium text-slate-600'>
                        Phân vùng
                      </th>
                      <th className='px-2.5 py-1.5 text-start font-medium text-slate-600'>
                        Đã dùng
                      </th>
                      <th className='px-2.5 py-1.5 text-start font-medium text-slate-600'>
                        Trạng thái
                      </th>
                    </tr>
                  </thead>
                  <tbody className='divide-y divide-slate-200'>
                    {HEALTH_REPORT_DATA.partitions.map((p) => (
                      <tr key={p.mount}>
                        <td className='px-2.5 py-1.5 font-mono'>{p.mount}</td>
                        <td className='px-2.5 py-1.5 font-mono'>
                          {p.used} / {p.size} ({p.use_pct}%)
                        </td>
                        <td className='px-2.5 py-1.5'>
                          <span className='inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] text-emerald-700'>
                            <span className='size-1.5 rounded-full bg-emerald-500' />
                            {p.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <JsonSyntaxView data={HEALTH_REPORT_DATA} />
            )}

            <div className='rounded-lg border border-slate-200 bg-slate-50/70 p-2.5'>
              <div className='mb-1 font-medium text-slate-700'>
                Tài nguyên (/api/telemetry)
              </div>
              <div className='flex flex-wrap justify-between gap-2 text-[11px] text-slate-600'>
                <span>Host: {telemetry?.hostname ?? '—'}</span>
                <span>
                  CPU/RAM:{' '}
                  {telemetry
                    ? `${telemetry.cpu_percent}% · ${telemetry.ram_used_gb}/${telemetry.ram_total_gb} GB`
                    : '—'}
                </span>
                <span>Strata: --parallel {telemetry?.strata_parallel ?? 1}</span>
              </div>
            </div>
          </div>
        )}

        {activeTab.kind === 'terminal' && (
          <div className='space-y-2.5'>
            {commandsToRender.map((cmd) => (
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
                      {cmd.status === 'error'
                        ? 'exit: 1'
                        : cmd.status === 'running'
                          ? 'đang chạy'
                          : 'exit: 0'}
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
                  <pre className='overflow-x-auto bg-rose-50 p-2.5 font-mono text-[11px] whitespace-pre-wrap text-rose-700'>
                    {cmd.stderr}
                  </pre>
                )}
              </div>
            ))}
          </div>
        )}

        {activeTab.kind === 'diff' && (
          <div className='space-y-3'>
            <div className='overflow-hidden rounded-lg border border-slate-200 bg-white'>
              <div className='border-b border-slate-200 bg-slate-50 px-3 py-1.5 font-mono text-[11px] font-medium text-slate-700'>
                /etc/nginx/conf.d/aiops-portal.conf
              </div>
              <pre className='overflow-x-auto p-2.5 font-mono text-[11px] leading-relaxed'>
                <span className='block text-slate-500'>@@ -12,4 +12,5 @@</span>
                <span className='block text-slate-700'>
                  {'  proxy_http_version 1.1;'}
                </span>
                <span className='block bg-rose-50 text-rose-700'>
                  {'- proxy_read_timeout 60s;'}
                </span>
                <span className='block bg-emerald-50 text-emerald-700'>
                  {'+ proxy_read_timeout 3600s;'}
                </span>
                <span className='block bg-emerald-50 text-emerald-700'>
                  {'+ proxy_buffering off;'}
                </span>
              </pre>
            </div>
            <div className='overflow-hidden rounded-lg border border-slate-200 bg-white'>
              <div className='border-b border-slate-200 bg-slate-50 px-3 py-1.5 font-mono text-[11px] font-medium text-slate-700'>
                /etc/systemd/system/opencode-serve.service
              </div>
              <pre className='overflow-x-auto p-2.5 font-mono text-[11px] leading-relaxed'>
                <span className='block text-slate-500'>@@ -6,3 +6,3 @@</span>
                <span className='block bg-rose-50 text-rose-700'>
                  {'- Restart=on-failure'}
                </span>
                <span className='block bg-emerald-50 text-emerald-700'>
                  {'+ Restart=always'}
                </span>
              </pre>
            </div>
          </div>
        )}

        {activeTab.kind === 'jsonl' && (
          <div className='space-y-3'>
            <div className='grid grid-cols-2 gap-2 sm:grid-cols-4'>
              <div className='rounded-md border border-slate-200 bg-slate-50 p-2'>
                <div className='text-[10px] text-slate-500'>Input</div>
                <div className='font-mono font-semibold text-slate-900'>
                  1.840
                </div>
              </div>
              <div className='rounded-md border border-slate-200 bg-slate-50 p-2'>
                <div className='text-[10px] text-slate-500'>Cache Read</div>
                <div className='font-mono font-semibold text-emerald-700'>
                  1.024
                </div>
              </div>
              <div className='rounded-md border border-slate-200 bg-slate-50 p-2'>
                <div className='text-[10px] text-slate-500'>Output</div>
                <div className='font-mono font-semibold text-slate-900'>
                  412
                </div>
              </div>
              <div className='rounded-md border border-slate-200 bg-slate-50 p-2'>
                <div className='text-[10px] text-slate-500'>Reasoning</div>
                <div className='font-mono font-semibold text-slate-900'>
                  196
                </div>
              </div>
            </div>

            <pre className='overflow-x-auto rounded-lg border border-slate-200 bg-slate-50 p-2.5 font-mono text-[11px] text-slate-800'>
              {JSONL_RAW_LOG}
            </pre>

            <div className='space-y-1.5 border-t border-slate-200 pt-2.5'>
              <div className='font-medium text-slate-700'>
                Kiểm thử nhanh tương tác (Vòng A)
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
          </div>
        )}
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
            tabs={props.tabs}
            activeTab={activeTab}
            liveCommands={props.liveCommands}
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
        tabs={props.tabs}
        activeTab={activeTab}
        liveCommands={props.liveCommands}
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
