import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  Activity,
  Copy,
  Download,
  FileJson,
  Search,
  Terminal,
} from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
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
import type { TrajectoryRecord } from '@/mocks/admin-fixtures'

function formatToken(val: number | null | undefined): string {
  if (val === null || val === undefined) return 'Không có dữ liệu'
  return val.toLocaleString('vi-VN')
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

  const selected: TrajectoryRecord | undefined =
    filtered.find((t) => t.id === selectedId) ?? filtered[0]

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
      <Header fixed>
        <div className='flex w-full items-center justify-between gap-2'>
          <div className='flex items-center gap-2'>
            <h1 className='text-sm font-semibold sm:text-base'>
              Nhật ký Quỹ đạo
            </h1>
            <Badge variant='secondary' className='text-xs'>
              Mock Vòng A
            </Badge>
          </div>
          <span className='text-xs text-muted-foreground'>
            {filtered.length} quỹ đạo
          </span>
        </div>
      </Header>

      <Main fluid className='space-y-4'>
        <div className='flex flex-col gap-2 sm:flex-row sm:items-center'>
          <div className='relative flex-1'>
            <Search className='absolute start-2.5 top-2.5 size-4 text-muted-foreground' />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder='Tìm theo tiêu đề, session ID, máy chủ mục tiêu...'
              className='ps-8'
            />
          </div>
          <Select value={statusFilter} onValueChange={setStatusFilter}>
            <SelectTrigger className='w-full sm:w-48'>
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

        <div className='grid grid-cols-1 gap-4 lg:grid-cols-12'>
          {/* Danh sách */}
          <div className='space-y-2 lg:col-span-4'>
            {isLoading ? (
              <div className='rounded-lg border p-4 text-xs text-muted-foreground'>
                Đang tải nhật ký quỹ đạo...
              </div>
            ) : filtered.length === 0 ? (
              <div className='rounded-lg border p-4 text-xs text-muted-foreground'>
                Không có quỹ đạo phù hợp.
              </div>
            ) : (
              filtered.map((traj) => {
                const active = selected?.id === traj.id
                return (
                  <button
                    key={traj.id}
                    type='button'
                    onClick={() => setSelectedId(traj.id)}
                    className={`w-full rounded-lg border p-3 text-start transition-colors ${
                      active
                        ? 'border-primary bg-primary/5'
                        : 'bg-card hover:bg-muted/40'
                    }`}
                  >
                    <div className='flex items-start justify-between gap-2'>
                      <span className='text-sm font-medium'>{traj.title}</span>
                      <Badge
                        variant={
                          traj.status === 'error'
                            ? 'destructive'
                            : traj.status === 'completed'
                              ? 'secondary'
                              : 'outline'
                        }
                        className='shrink-0 text-[10px]'
                      >
                        {traj.status === 'completed'
                          ? 'Hoàn tất'
                          : traj.status === 'error'
                            ? 'Lỗi'
                            : 'Đã dừng'}
                      </Badge>
                    </div>
                    <div className='mt-1 truncate text-xs text-muted-foreground'>
                      {traj.target}
                    </div>
                    <div className='mt-1 font-mono text-[11px] text-muted-foreground'>
                      {traj.session_id}
                    </div>
                  </button>
                )
              })
            )}
          </div>

          {/* Chi tiết */}
          <div className='lg:col-span-8'>
            {!selected ? (
              <div className='rounded-lg border p-6 text-center text-sm text-muted-foreground'>
                Chọn một quỹ đạo ở danh sách bên trái để xem chi tiết.
              </div>
            ) : (
              <Card>
                <CardHeader className='pb-3'>
                  <div className='flex flex-wrap items-start justify-between gap-2'>
                    <div>
                      <CardTitle className='flex items-center gap-2 text-base'>
                        <Activity className='size-4' />
                        <span>{selected.title}</span>
                      </CardTitle>
                      <CardDescription className='mt-1 text-xs'>
                        Mục tiêu: {selected.target} · Session:{' '}
                        <span className='font-mono'>{selected.session_id}</span>
                      </CardDescription>
                    </div>
                    <Button
                      size='sm'
                      variant='outline'
                      className='h-8 gap-1.5 text-xs'
                      onClick={() => downloadRawJson(selected)}
                    >
                      <Download className='size-3.5' />
                      <span>Tải Raw JSON</span>
                    </Button>
                  </div>

                  {/* Phân tách Token rõ ràng, không tự suy diễn khi thiếu */}
                  <div className='mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4'>
                    <div className='rounded-md border bg-muted/20 p-2 text-xs'>
                      <div className='text-[11px] text-muted-foreground'>
                        Input
                      </div>
                      <div className='font-mono font-semibold'>
                        {formatToken(selected.tokens.input)}
                      </div>
                    </div>
                    <div className='rounded-md border bg-muted/20 p-2 text-xs'>
                      <div className='text-[11px] text-muted-foreground'>
                        Cache Read
                      </div>
                      <div className='font-mono font-semibold'>
                        {formatToken(selected.tokens.cache_read)}
                      </div>
                    </div>
                    <div className='rounded-md border bg-muted/20 p-2 text-xs'>
                      <div className='text-[11px] text-muted-foreground'>
                        Output
                      </div>
                      <div className='font-mono font-semibold'>
                        {formatToken(selected.tokens.output)}
                      </div>
                    </div>
                    <div className='rounded-md border bg-muted/20 p-2 text-xs'>
                      <div className='text-[11px] text-muted-foreground'>
                        Reasoning
                      </div>
                      <div className='font-mono font-semibold'>
                        {formatToken(selected.tokens.reasoning)}
                      </div>
                    </div>
                  </div>
                </CardHeader>

                <CardContent>
                  <Tabs defaultValue='commands'>
                    <TabsList>
                      <TabsTrigger value='commands'>
                        Lệnh & Kết quả ({selected.commands.length})
                      </TabsTrigger>
                      <TabsTrigger value='raw'>Raw JSON</TabsTrigger>
                    </TabsList>

                    <TabsContent value='commands' className='mt-3 space-y-3'>
                      {selected.commands.map((cmd) => (
                        <div
                          key={cmd.id}
                          className='overflow-hidden rounded-lg border'
                        >
                          <div className='flex items-center justify-between gap-2 border-b bg-muted/30 px-3 py-2 text-xs'>
                            <div className='flex min-w-0 items-center gap-2'>
                              <Terminal className='size-3.5 shrink-0 text-muted-foreground' />
                              <span className='font-mono font-medium'>
                                {cmd.tool}
                              </span>
                              <Badge
                                variant={
                                  cmd.exit_code === 0
                                    ? 'outline'
                                    : 'destructive'
                                }
                                className='text-[10px]'
                              >
                                exit: {cmd.exit_code ?? '—'}
                              </Badge>
                              {cmd.duration_ms != null && (
                                <span className='text-[11px] text-muted-foreground'>
                                  {cmd.duration_ms}ms
                                </span>
                              )}
                            </div>
                            <Button
                              type='button'
                              size='icon'
                              variant='ghost'
                              className='size-7'
                              aria-label={`Sao chép lệnh ${cmd.command}`}
                              onClick={() =>
                                copyText(
                                  cmd.stdout || cmd.stderr || cmd.command,
                                  'Đã sao chép kết quả lệnh'
                                )
                              }
                            >
                              <Copy className='size-3.5' />
                            </Button>
                          </div>
                          <div className='space-y-2 p-3 text-xs'>
                            <pre className='overflow-x-auto rounded bg-muted p-2 font-mono text-[11px]'>
                              {cmd.command}
                            </pre>
                            {cmd.stdout && (
                              <div>
                                <div className='mb-1 text-[11px] font-medium text-muted-foreground'>
                                  stdout (đầy đủ, không cắt)
                                </div>
                                <pre className='overflow-x-auto rounded border bg-background p-2 font-mono text-[11px] whitespace-pre-wrap'>
                                  {cmd.stdout}
                                </pre>
                              </div>
                            )}
                            {cmd.stderr && (
                              <div>
                                <div className='mb-1 text-[11px] font-medium text-destructive'>
                                  stderr
                                </div>
                                <pre className='overflow-x-auto rounded border border-destructive/30 bg-destructive/5 p-2 font-mono text-[11px] text-destructive whitespace-pre-wrap'>
                                  {cmd.stderr}
                                </pre>
                              </div>
                            )}
                          </div>
                        </div>
                      ))}
                    </TabsContent>

                    <TabsContent value='raw' className='mt-3'>
                      <div className='relative rounded-lg border bg-muted/30 p-3'>
                        <div className='mb-2 flex items-center justify-between'>
                          <span className='flex items-center gap-1.5 text-xs font-medium'>
                            <FileJson className='size-3.5' />
                            <span>Dữ liệu gốc (Raw JSON)</span>
                          </span>
                          <Button
                            type='button'
                            size='icon'
                            variant='ghost'
                            className='size-7'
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
                        <pre className='max-h-96 overflow-auto font-mono text-xs'>
                          {JSON.stringify(selected.raw_json, null, 2)}
                        </pre>
                      </div>
                    </TabsContent>
                  </Tabs>
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      </Main>
    </>
  )
}
