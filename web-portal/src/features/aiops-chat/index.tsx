import { useCallback, useEffect, useState } from 'react'
import {
  AssistantRuntimeProvider,
  ComposerPrimitive,
  ThreadListItemPrimitive,
  ThreadListPrimitive,
  ThreadPrimitive,
  useAui,
  useAuiState,
} from '@assistant-ui/react'
import {
  useOpenCodeRuntime,
  useOpenCodeSession,
  useOpenCodeThreadState,
} from '@assistant-ui/react-opencode'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Activity,
  AlertTriangle,
  Cpu,
  History,
  PanelRight,
  Plus,
  SendHorizontal,
  Square,
  Trash2,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { adminApi } from '@/lib/admin-api'
import { opencodeClient } from '@/lib/opencode-client'
import { mockOpenCodeServer } from '@/mocks/opencode-mock-fetch'
import {
  AssistantMessageView,
  UserMessageView,
} from './components/message-parts'
import { OpenCodeInteractionsBar } from './components/opencode-interactions'
import { TargetPicker, type SelectedTarget } from './components/target-picker'

function ChatThreadWorkspace({
  showSessions,
  showEvidence,
  onCloseSessions,
}: {
  showSessions: boolean
  showEvidence: boolean
  onCloseSessions: () => void
}) {
  const aui = useAui()
  const isRunning = useAuiState((s) => s.thread.isRunning)
  const session = useOpenCodeSession()
  const threadState = useOpenCodeThreadState()
  const queryClient = useQueryClient()

  const [selectedTargets, setSelectedTargets] = useState<SelectedTarget[]>([])
  const [targetPickerOpen, setTargetPickerOpen] = useState(false)
  const [draftText, setDraftText] = useState('')

  const { data: statusData } = useQuery({
    queryKey: ['admin-status'],
    queryFn: () => adminApi.getStatus(),
    refetchInterval: 5000,
  })

  const { data: telemetry } = useQuery({
    queryKey: ['admin-telemetry'],
    queryFn: () => adminApi.getTelemetry(),
  })

  const { data: inventory } = useQuery({
    queryKey: ['admin-inventory'],
    queryFn: () => adminApi.listInventory(),
  })

  const isBusyLock = statusData?.lock_state === 'busy'
  const isStreaming =
    isRunning || threadState.runState.type === 'streaming'

  const handleSendWithTargets = useCallback(() => {
    const trimmed = draftText.trim()
    if (!trimmed || isBusyLock || isStreaming) return

    const prefix =
      selectedTargets.length > 0
        ? `[Target được chọn từ danh mục: ${selectedTargets.map((t) => t.label).join(', ')}] `
        : ''

    aui.thread().append({
      role: 'user',
      content: [{ type: 'text', text: `${prefix}${trimmed}` }],
    })
    setDraftText('')
  }, [aui, draftText, isBusyLock, isStreaming, selectedTargets])

  return (
    <div className='flex min-h-0 flex-1 overflow-hidden rounded-lg border bg-background'>
      {/* Danh sách phiên hội thoại (có thể thu gọn) */}
      {showSessions && (
        <aside className='flex w-64 shrink-0 flex-col border-e bg-muted/20 max-md:absolute max-md:inset-y-16 max-md:z-30 max-md:bg-background max-md:shadow-lg'>
          <div className='flex items-center justify-between border-b px-3 py-2.5'>
            <span className='text-xs font-semibold'>Phiên hội thoại</span>
            <ThreadListPrimitive.New asChild>
              <Button
                size='sm'
                variant='outline'
                className='h-7 gap-1 px-2 text-xs'
                onClick={() => {
                  if (window.innerWidth < 768) onCloseSessions()
                }}
              >
                <Plus className='size-3.5' />
                <span>Mới</span>
              </Button>
            </ThreadListPrimitive.New>
          </div>
          <div className='flex-1 overflow-y-auto p-2'>
            <ThreadListPrimitive.Root className='space-y-1'>
              <ThreadListPrimitive.Items
                components={{
                  ThreadListItem: () => (
                    <ThreadListItemPrimitive.Root className='group flex items-center gap-1 rounded-md px-2 py-1.5 text-xs hover:bg-muted data-[active]:bg-accent data-[active]:font-medium'>
                      <ThreadListItemPrimitive.Trigger
                        className='min-w-0 flex-1 truncate text-start'
                        onClick={() => {
                          if (window.innerWidth < 768) onCloseSessions()
                        }}
                      >
                        <ThreadListItemPrimitive.Title fallback='Phiên chưa đặt tên' />
                      </ThreadListItemPrimitive.Trigger>
                      <ThreadListItemPrimitive.Delete asChild>
                        <Button
                          type='button'
                          variant='ghost'
                          size='icon'
                          className='size-6 opacity-0 group-hover:opacity-100'
                          aria-label='Xóa phiên hội thoại'
                        >
                          <Trash2 className='size-3 text-muted-foreground' />
                        </Button>
                      </ThreadListItemPrimitive.Delete>
                    </ThreadListItemPrimitive.Root>
                  ),
                }}
              />
            </ThreadListPrimitive.Root>
          </div>
        </aside>
      )}

      {/* Vùng hội thoại chính full-width */}
      <ThreadPrimitive.Root className='flex min-w-0 flex-1 flex-col'>
        <ThreadPrimitive.Viewport className='flex-1 overflow-y-auto py-3'>
          <ThreadPrimitive.Empty>
            <div className='flex h-full flex-col items-center justify-center p-6 text-center'>
              <Badge variant='secondary' className='mb-3'>
                OpenCode Native v1.14.18 · Mock Vòng A
              </Badge>
              <h2 className='text-lg font-semibold'>
                Trợ lý Vận hành AIOps Qwen4
              </h2>
              <p className='mt-1 max-w-xl text-sm text-muted-foreground'>
                Chọn máy chủ mục tiêu bằng nút @ bên dưới hoặc nhập yêu cầu kiểm
                tra hệ thống. Toàn bộ phản hồi trong Vòng A sử dụng dữ liệu giả
                lập cục bộ.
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

        {/* Thanh tương tác Permission / Question native */}
        <OpenCodeInteractionsBar />

        {/* Composer */}
        <div className='border-t bg-card p-3'>
          {isBusyLock && (
            <div className='mb-2 flex items-center gap-2 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900'>
              <AlertTriangle className='size-4 shrink-0 text-amber-700' />
              <span>
                Trạng thái hạ tầng đang <strong>Bận</strong> (
                {statusData?.detail}). Khóa nút gửi trên giao diện để tránh gửi
                nhầm; khóa thực thi được kiểm soát ở tầng máy chủ.
              </span>
            </div>
          )}

          <div className='mb-2'>
            <TargetPicker
              groups={inventory?.groups ?? []}
              systems={inventory?.systems ?? []}
              selected={selectedTargets}
              onChange={setSelectedTargets}
              open={targetPickerOpen}
              onOpenChange={setTargetPickerOpen}
            />
          </div>

          <ComposerPrimitive.Root
            className='flex items-end gap-2'
            onSubmit={(e) => {
              e.preventDefault()
              handleSendWithTargets()
            }}
          >
            <textarea
              value={draftText}
              disabled={isBusyLock}
              rows={2}
              placeholder={
                isBusyLock
                  ? 'Hệ thống đang bận — tạm khóa gửi tin nhắn...'
                  : 'Nhập lệnh hoặc câu hỏi AIOps... (gõ @ để chọn mục tiêu)'
              }
              aria-label='Ô nhập nội dung hội thoại AIOps'
              className='min-h-[44px] flex-1 resize-none rounded-lg border bg-background px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-60'
              onChange={(e) => {
                const val = e.target.value
                setDraftText(val)
                if (val.endsWith('@')) {
                  setTargetPickerOpen(true)
                }
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  handleSendWithTargets()
                }
              }}
            />

            {isStreaming ? (
              <Button
                type='button'
                variant='destructive'
                size='sm'
                className='h-10 gap-1.5 px-3'
                onClick={() => aui.thread().cancelRun()}
              >
                <Square className='size-3.5 fill-current' />
                <span>Dừng</span>
              </Button>
            ) : (
              <Button
                type='button'
                size='sm'
                className='h-10 gap-1.5 px-3'
                disabled={isBusyLock || !draftText.trim()}
                onClick={handleSendWithTargets}
              >
                <SendHorizontal className='size-4' />
                <span>Gửi</span>
              </Button>
            )}
          </ComposerPrimitive.Root>
        </div>
      </ThreadPrimitive.Root>

      {/* Panel Bằng chứng & Tài nguyên tùy chọn */}
      {showEvidence && (
        <aside className='flex w-80 shrink-0 flex-col gap-3 overflow-y-auto border-s bg-muted/15 p-3 text-xs max-lg:hidden'>
          <div>
            <div className='mb-1.5 flex items-center gap-1.5 font-semibold'>
              <Cpu className='size-3.5 text-muted-foreground' />
              <span>Tài nguyên (/api/telemetry)</span>
            </div>
            <div className='space-y-1 rounded-md border bg-card p-2.5'>
              <div className='flex justify-between'>
                <span className='text-muted-foreground'>Máy chủ:</span>
                <span className='font-mono'>{telemetry?.hostname ?? '—'}</span>
              </div>
              <div className='flex justify-between'>
                <span className='text-muted-foreground'>CPU / RAM:</span>
                <span>
                  {telemetry
                    ? `${telemetry.cpu_percent}% · ${telemetry.ram_used_gb}/${telemetry.ram_total_gb} GB`
                    : '—'}
                </span>
              </div>
              <div className='flex justify-between'>
                <span className='text-muted-foreground'>Strata:</span>
                <span>--parallel {telemetry?.strata_parallel ?? 1}</span>
              </div>
              <div className='text-[11px] text-muted-foreground'>
                {telemetry?.gpu_summary ?? 'Không có dữ liệu'}
              </div>
            </div>
          </div>

          <Separator />

          <div>
            <div className='mb-1.5 flex items-center gap-1.5 font-semibold'>
              <Activity className='size-3.5 text-muted-foreground' />
              <span>Phiên OpenCode hiện tại</span>
            </div>
            <div className='space-y-1 rounded-md border bg-card p-2.5'>
              <div className='flex justify-between gap-2'>
                <span className='text-muted-foreground'>Session ID:</span>
                <span className='truncate font-mono'>
                  {session?.id ?? threadState.sessionId ?? 'Chưa gắn'}
                </span>
              </div>
              <div className='flex justify-between'>
                <span className='text-muted-foreground'>Trạng thái run:</span>
                <Badge variant='outline' className='text-[10px]'>
                  {threadState.runState.type}
                </Badge>
              </div>
              <div className='flex justify-between'>
                <span className='text-muted-foreground'>Số tin nhắn:</span>
                <span>{threadState.messageOrder.length}</span>
              </div>
            </div>
          </div>

          <Separator />

          <div>
            <div className='mb-1.5 font-semibold'>
              Kiểm thử nhanh Vòng A (Mock)
            </div>
            <div className='grid grid-cols-1 gap-1.5'>
              <Button
                type='button'
                variant='outline'
                size='sm'
                className='h-7 justify-start text-xs'
                onClick={() => {
                  const sid = session?.id ?? threadState.sessionId
                  if (sid) mockOpenCodeServer.triggerDemoPermission(sid)
                }}
              >
                Kích hoạt yêu cầu cấp quyền (Permission)
              </Button>
              <Button
                type='button'
                variant='outline'
                size='sm'
                className='h-7 justify-start text-xs'
                onClick={() => {
                  const sid = session?.id ?? threadState.sessionId
                  if (sid) mockOpenCodeServer.triggerDemoQuestion(sid)
                }}
              >
                Kích hoạt câu hỏi (Question)
              </Button>
              <Button
                type='button'
                variant='outline'
                size='sm'
                className='h-7 justify-start text-xs'
                onClick={async () => {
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
              >
                Đổi khóa trạng thái ({statusData?.lock_state ?? 'idle'})
              </Button>
            </div>
          </div>
        </aside>
      )}
    </div>
  )
}

export function AiopsChatPage() {
  const runtime = useOpenCodeRuntime({
    client: opencodeClient,
    initialSessionId: 'ses_demo_lab_01',
  })

  const [showSessions, setShowSessions] = useState(true)
  const [showEvidence, setShowEvidence] = useState(false)

  useEffect(() => {
    if (window.innerWidth < 768) {
      setShowSessions(false)
    }
  }, [])

  const { data: statusData } = useQuery({
    queryKey: ['admin-status'],
    queryFn: () => adminApi.getStatus(),
    refetchInterval: 5000,
  })

  const lockState = statusData?.lock_state ?? 'unknown'
  const lockLabel =
    lockState === 'idle'
      ? 'Sẵn sàng'
      : lockState === 'busy'
        ? 'Đang bận'
        : 'Không rõ'

  return (
    <>
      <Header fixed>
        <div className='flex w-full items-center justify-between gap-2'>
          <div className='flex items-center gap-2'>
            <h1 className='text-sm font-semibold sm:text-base'>Trợ lý AIOps</h1>
            <Badge
              variant={
                lockState === 'busy'
                  ? 'destructive'
                  : lockState === 'idle'
                    ? 'secondary'
                    : 'outline'
              }
              className='text-xs'
            >
              {lockLabel}
            </Badge>
          </div>
          <div className='flex items-center gap-1.5'>
            <Button
              type='button'
              variant='outline'
              size='sm'
              className='h-8 gap-1.5 text-xs'
              onClick={() => setShowSessions((v) => !v)}
              aria-label='Ẩn hoặc hiện danh sách phiên'
            >
              <History className='size-3.5' />
              <span className='hidden sm:inline'>Phiên</span>
            </Button>
            <Button
              type='button'
              variant={showEvidence ? 'secondary' : 'outline'}
              size='sm'
              className='hidden h-8 gap-1.5 text-xs lg:inline-flex'
              onClick={() => setShowEvidence((v) => !v)}
              aria-label='Ẩn hoặc hiện bảng bằng chứng và tài nguyên'
            >
              <PanelRight className='size-3.5' />
              <span>Bằng chứng</span>
            </Button>
          </div>
        </div>
      </Header>

      <Main fixed fluid className='flex flex-col gap-2 py-3'>
        <AssistantRuntimeProvider runtime={runtime}>
          <ChatThreadWorkspace
            showSessions={showSessions}
            showEvidence={showEvidence}
            onCloseSessions={() => setShowSessions(false)}
          />
        </AssistantRuntimeProvider>
      </Main>
    </>
  )
}
