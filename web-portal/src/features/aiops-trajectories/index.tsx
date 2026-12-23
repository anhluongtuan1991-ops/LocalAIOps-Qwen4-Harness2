import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  Activity,
  ChevronDown,
  ChevronRight,
  Copy,
  Download,
  FileJson,
  Search,
  Terminal,
} from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { adminApi } from '@/lib/admin-api'
import type {
  TrajectoryCommand,
  TrajectoryRecord,
} from '@/mocks/admin-fixtures'

function formatToken(val: number | null | undefined): string {
  if (val === null || val === undefined) return 'Chưa đồng bộ telemetry'
  return val.toLocaleString('vi-VN')
}

function StatusBadge({ status }: { status: TrajectoryRecord['status'] }) {
  if (status === 'completed') {
    return (
      <Badge
        variant='outline'
        className='shrink-0 border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
      >
        Hoàn tất
      </Badge>
    )
  }
  if (status === 'error') {
    return (
      <Badge
        variant='outline'
        className='shrink-0 border-rose-200 bg-rose-50 text-[10px] text-rose-700'
      >
        Lỗi
      </Badge>
    )
  }
  return (
    <Badge
      variant='outline'
      className='shrink-0 border-amber-200 bg-amber-50 text-[10px] text-amber-700'
    >
      Đã dừng
    </Badge>
  )
}

function CommandAccordionItem({
  cmd,
  onCopy,
}: {
  cmd: TrajectoryCommand
  onCopy: (text: string, msg: string) => void
}) {
  const isOk = cmd.exit_code === 0
  const [expanded, setExpanded] = useState(!isOk)

  return (
    <div className='overflow-hidden rounded-lg border border-slate-200 bg-white'>
      <div className='flex items-center justify-between gap-2 bg-slate-50/70 px-3 py-2 text-xs'>
        <button
          type='button'
          className='flex min-w-0 flex-1 items-center gap-2 text-start'
          onClick={() => setExpanded((v) => !v)}
          aria-expanded={expanded}
        >
          {expanded ? (
            <ChevronDown className='size-3.5 shrink-0 text-slate-400' />
          ) : (
            <ChevronRight className='size-3.5 shrink-0 text-slate-400' />
          )}
          <Terminal className='size-3.5 shrink-0 text-slate-500' />
          <span className='font-mono font-medium text-slate-800'>
            {cmd.tool}
          </span>
          <span className='truncate font-mono text-[11px] text-slate-500'>
            {cmd.command}
          </span>
          <Badge
            variant='outline'
            className={
              isOk
                ? 'shrink-0 border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                : 'shrink-0 border-rose-200 bg-rose-50 text-[10px] text-rose-700'
            }
          >
            exit: {cmd.exit_code ?? '—'}
          </Badge>
          {cmd.duration_ms != null && (
            <span className='shrink-0 text-[11px] text-slate-400'>
              {cmd.duration_ms}ms
            </span>
          )}
        </button>
        <Button
          type='button'
          size='icon'
          variant='ghost'
          className='size-7 shrink-0 text-slate-500'
          aria-label={`Sao chép lệnh ${cmd.command}`}
          onClick={() =>
            onCopy(
              cmd.stdout || cmd.stderr || cmd.command,
              'Đã sao chép kết quả lệnh'
            )
          }
        >
          <Copy className='size-3.5' />
        </Button>
      </div>
      {expanded && (
        <div className='space-y-2 border-t border-slate-200 p-3 text-xs'>
          <pre className='overflow-x-auto rounded bg-slate-50 p-2 font-mono text-[11px] text-slate-800'>
            {cmd.command}
          </pre>
          {cmd.stdout && (
            <div>
              <div className='mb-1 text-[11px] font-medium text-slate-500'>
                stdout (đầy đủ, không cắt)
              </div>
              <pre className='overflow-x-auto rounded border border-slate-200 bg-white p-2 font-mono text-[11px] whitespace-pre-wrap text-slate-800'>
                {cmd.stdout}
              </pre>
            </div>
          )}
          {cmd.stderr && (
            <div>
              <div className='mb-1 text-[11px] font-medium text-rose-700'>
                stderr
              </div>
              <pre className='overflow-x-auto rounded border border-rose-200 bg-rose-50 p-2 font-mono text-[11px] whitespace-pre-wrap text-rose-700'>
                {cmd.stderr}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export function AiopsTrajectoriesPage() {
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState<string>('all')
  const [selectedId, setSelectedId] = useState<string>('traj_demo_001')

  const { data: trajectories = [], isLoading } = useQuery({
    queryKey: ['admin-trajectories'],
    queryFn: () => adminApi.listTrajectories(),
  })

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    return trajectories.filter((t) => {
      if (statusFilter !== 'all' && t.status !== statusFilter) return false
      if (!q) return true
      return (
        t.title.toLowerCase().includes(q) ||
        t.session_id.toLowerCase().includes(q) ||
        t.target.toLowerCase().includes(q)
      )
    })
  }, [trajectories, search, statusFilter])

  const selectedBase: TrajectoryRecord | undefined =
    filtered.find((t) => t.id === selectedId) ?? filtered[0]

  const { data: detailData } = useQuery({
    queryKey: ['admin-trajectory-detail', selectedBase?.session_id],
    queryFn: () =>
      adminApi.getTrajectoryDetail(selectedBase?.session_id ?? ''),
    enabled: Boolean(selectedBase?.session_id),
  })

  const selected: TrajectoryRecord | undefined = useMemo(() => {
    if (!selectedBase) return undefined
    if (!detailData) return selectedBase
    const mergedTokens = {
      input: detailData.tokens.input ?? selectedBase.tokens.input,
      cache_read:
        detailData.tokens.cache_read ?? selectedBase.tokens.cache_read,
      output: detailData.tokens.output ?? selectedBase.tokens.output,
      reasoning: detailData.tokens.reasoning ?? selectedBase.tokens.reasoning,
    }
    const mergedCommands =
      detailData.commands.length > 0
        ? detailData.commands
        : selectedBase.commands
    return {
      ...selectedBase,
      tokens: mergedTokens,
      commands: mergedCommands,
      raw_json: {
        ...selectedBase.raw_json,
        ...(detailData.oc_session_id !== undefined
          ? { oc_session_id: detailData.oc_session_id }
          : {}),
        ...(detailData.telemetry_synced !== undefined
          ? { telemetry_synced: detailData.telemetry_synced }
          : {}),
        tokens: mergedTokens,
        tool_calls: mergedCommands,
        parts: detailData.parts,
        messages: detailData.messages,
      },
    }
  }, [selectedBase, detailData])

  const hasTelemetrySynced = Boolean(
    selected &&
      detailData?.telemetry_synced !== false &&
      (detailData?.telemetry_synced === true ||
        selected.tokens.input !== null ||
        selected.tokens.cache_read !== null ||
        selected.tokens.output !== null ||
        selected.tokens.reasoning !== null ||
        (detailData?.parts.length ?? 0) > 0)
  )

  const cacheHitPct = useMemo(() => {
    if (!selected) return null
    const { input, cache_read } = selected.tokens
    if (
      input == null ||
      cache_read == null ||
      input <= 0
    ) {
      return null
    }
    return Math.min(100, Math.round((cache_read / input) * 100))
  }, [selected])

  const copyText = async (text: string, msg: string) => {
    try {
      await navigator.clipboard?.writeText(text)
      toast.success(msg)
    } catch {
      toast.error('Không thể sao chép trong ngữ cảnh hiện tại')
    }
  }

  const downloadRawJson = (traj: TrajectoryRecord) => {
    const blob = new Blob([JSON.stringify(traj.raw_json, null, 2)], {
      type: 'application/json',
    })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${traj.id}.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <>
      <Header fixed className='border-b border-slate-200 bg-white'>
        <div className='flex w-full items-center justify-between gap-2'>
          <h1 className='text-sm font-semibold text-slate-900 sm:text-base'>
            Lịch sử thực thi
          </h1>
          <span className='text-xs text-slate-500'>
            {filtered.length} phiên chạy
          </span>
        </div>
      </Header>

      <Main fluid className='space-y-4 bg-slate-50'>
        <div className='flex flex-col gap-2 sm:flex-row sm:items-center'>
          <div className='relative flex-1'>
            <Search className='absolute start-2.5 top-2.5 size-4 text-slate-400' />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder='Tìm theo tiêu đề, session ID, máy chủ mục tiêu...'
              className='border-slate-200 bg-white ps-8'
            />
          </div>
          <Select value={statusFilter} onValueChange={setStatusFilter}>
            <SelectTrigger className='w-full border-slate-200 bg-white sm:w-48'>
              <SelectValue placeholder='Trạng thái' />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value='all'>Tất cả trạng thái</SelectItem>
              <SelectItem value='completed'>Hoàn tất</SelectItem>
              <SelectItem value='error'>Lỗi</SelectItem>
              <SelectItem value='aborted'>Đã dừng</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div className='flex flex-col gap-4 lg:flex-row'>
          {/* Cột danh sách thu hẹp ~300px, chống cắt badge Hoàn tất */}
          <div className='w-full shrink-0 lg:w-[300px]'>
            {isLoading ? (
              <div className='rounded-lg border border-slate-200 bg-white p-4 text-xs text-slate-500'>
                Đang tải lịch sử thực thi...
              </div>
            ) : filtered.length === 0 ? (
              <div className='rounded-lg border border-slate-200 bg-white p-4 text-xs text-slate-500'>
                Không có phiên chạy phù hợp.
              </div>
            ) : (
              <div className='divide-y divide-slate-200 overflow-hidden rounded-lg border border-slate-200 bg-white'>
                {filtered.map((traj) => {
                  const active = selected?.id === traj.id
                  return (
                    <button
                      key={traj.id}
                      type='button'
                      onClick={() => setSelectedId(traj.id)}
                      className={`w-full px-3.5 py-3 text-start transition-colors ${
                        active
                          ? 'border-l-2 border-l-slate-900 bg-slate-100'
                          : 'bg-white hover:bg-slate-50'
                      }`}
                    >
                      <div className='flex items-start justify-between gap-2.5'>
                        <span className='min-w-0 flex-1 break-words text-sm font-medium text-slate-900'>
                          {traj.title}
                        </span>
                        <StatusBadge status={traj.status} />
                      </div>
                      <div className='mt-1 truncate text-xs text-slate-600'>
                        {traj.target}
                      </div>
                      <div className='mt-1 truncate font-mono text-[11px] text-slate-400'>
                        {traj.session_id}
                      </div>
                    </button>
                  )
                })}
              </div>
            )}
          </div>

          {/* Chi tiết phẳng trên nền trắng */}
          <div className='min-w-0 flex-1'>
            {!selected ? (
              <div className='rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-500'>
                Chọn một phiên chạy ở danh sách bên trái để xem chi tiết.
              </div>
            ) : (
              <div className='space-y-4 rounded-lg border border-slate-200 bg-white p-4'>
                <div className='flex flex-wrap items-start justify-between gap-2'>
                  <div>
                    <div className='flex items-center gap-2 text-base font-semibold text-slate-900'>
                      <Activity className='size-4 text-slate-500' />
                      <span>{selected.title}</span>
                    </div>
                    <div className='mt-1 text-xs text-slate-500'>
                      Mục tiêu: {selected.target} · Session:{' '}
                      <span className='font-mono text-slate-700'>
                        {selected.session_id}
                      </span>
                    </div>
                  </div>
                  <Button
                    size='sm'
                    variant='outline'
                    className='h-8 gap-1.5 border-slate-200 text-xs'
                    onClick={() => downloadRawJson(selected)}
                  >
                    <Download className='size-3.5' />
                    <span>Tải Raw JSON</span>
                  </Button>
                </div>

                {/* Phân tách Token + Progress tỷ lệ % trúng cache */}
                <div className='grid grid-cols-2 gap-2.5 sm:grid-cols-4'>
                  <div className='rounded-md border border-slate-200 bg-slate-50/70 p-2.5 text-xs'>
                    <div className='text-[11px] text-slate-500'>Input</div>
                    <div className='mt-0.5 font-mono font-semibold text-slate-900'>
                      {formatToken(selected.tokens.input)}
                    </div>
                  </div>
                  <div className='rounded-md border border-slate-200 bg-slate-50/70 p-2.5 text-xs'>
                    <div className='flex items-center justify-between text-[11px] text-slate-500'>
                      <span>Cache Read</span>
                      {cacheHitPct !== null && (
                        <span className='font-mono font-medium text-emerald-700'>
                          {cacheHitPct}%
                        </span>
                      )}
                    </div>
                    <div className='mt-0.5 font-mono font-semibold text-slate-900'>
                      {formatToken(selected.tokens.cache_read)}
                    </div>
                    {cacheHitPct !== null && (
                      <div className='mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-200'>
                        <div
                          className='h-full rounded-full bg-emerald-500'
                          style={{ width: `${cacheHitPct}%` }}
                        />
                      </div>
                    )}
                  </div>
                  <div className='rounded-md border border-slate-200 bg-slate-50/70 p-2.5 text-xs'>
                    <div className='text-[11px] text-slate-500'>Output</div>
                    <div className='mt-0.5 font-mono font-semibold text-slate-900'>
                      {formatToken(selected.tokens.output)}
                    </div>
                  </div>
                  <div className='rounded-md border border-slate-200 bg-slate-50/70 p-2.5 text-xs'>
                    <div className='text-[11px] text-slate-500'>Reasoning</div>
                    <div className='mt-0.5 font-mono font-semibold text-slate-900'>
                      {formatToken(selected.tokens.reasoning)}
                    </div>
                  </div>
                </div>

                {detailData?.knowledge_usage && (
                  <div className='rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs'>
                    <div className='flex flex-wrap items-center justify-between gap-2'>
                      <span className='font-medium text-slate-800'>
                        Truy xuất kiến thức (Knowledge Usage)
                      </span>
                      <Badge
                        variant='outline'
                        className={
                          detailData.knowledge_usage.measured
                            ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                            : 'border-amber-200 bg-amber-50 text-[10px] text-amber-700'
                        }
                      >
                        {detailData.knowledge_usage.measured
                          ? 'Đã đo từ trace'
                          : 'Chưa đồng bộ telemetry'}
                      </Badge>
                    </div>
                    {detailData.knowledge_usage.measured && (
                      <div className='mt-2 flex flex-wrap gap-3 text-[11px] text-slate-600'>
                        <span>
                          Skill calls:{' '}
                          <strong>
                            {detailData.knowledge_usage.skill_calls.length > 0
                              ? detailData.knowledge_usage.skill_calls.join(', ')
                              : '0'}
                          </strong>
                        </span>
                        <span>
                          Memory reads:{' '}
                          <strong>
                            {detailData.knowledge_usage.memory_reads.length}
                          </strong>
                        </span>
                        <span>
                          Experience reads:{' '}
                          <strong>
                            {detailData.knowledge_usage.experience_reads.length}
                          </strong>
                        </span>
                      </div>
                    )}
                  </div>
                )}

                <Tabs defaultValue='commands'>
                  <TabsList className='h-auto w-fit flex-wrap justify-start'>
                    <TabsTrigger value='commands'>
                      Lệnh & Kết quả ({selected.commands.length})
                    </TabsTrigger>
                    <TabsTrigger value='raw'>Raw JSON</TabsTrigger>
                  </TabsList>

                  <TabsContent value='commands' className='mt-3 space-y-2'>
                    {selected.commands.length === 0 ? (
                      <div className='rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600'>
                        {hasTelemetrySynced
                          ? 'Phiên không gọi tool.'
                          : 'Chưa đồng bộ telemetry từ máy chủ (:18000 / opencode-local.db).'}
                      </div>
                    ) : (
                      selected.commands.map((cmd) => (
                        <CommandAccordionItem
                          key={cmd.id}
                          cmd={cmd}
                          onCopy={copyText}
                        />
                      ))
                    )}
                  </TabsContent>

                  <TabsContent value='raw' className='mt-3'>
                    <div className='relative rounded-lg border border-slate-200 bg-slate-50 p-3'>
                      <div className='mb-2 flex items-center justify-between'>
                        <span className='flex items-center gap-1.5 text-xs font-medium text-slate-700'>
                          <FileJson className='size-3.5' />
                          <span>Dữ liệu gốc (Raw JSON)</span>
                        </span>
                        <Button
                          type='button'
                          size='icon'
                          variant='ghost'
                          className='size-7 text-slate-500'
                          aria-label='Sao chép Raw JSON'
                          onClick={() =>
                            copyText(
                              JSON.stringify(selected.raw_json, null, 2),
                              'Đã sao chép Raw JSON'
                            )
                          }
                        >
                          <Copy className='size-3.5' />
                        </Button>
                      </div>
                      <pre className='max-h-96 overflow-auto font-mono text-xs text-slate-800'>
                        {JSON.stringify(selected.raw_json, null, 2)}
                      </pre>
                    </div>
                  </TabsContent>
                </Tabs>
              </div>
            )}
          </div>
        </div>
      </Main>
    </>
  )
}
