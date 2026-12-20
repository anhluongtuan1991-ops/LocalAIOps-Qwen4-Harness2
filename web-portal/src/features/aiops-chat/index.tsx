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
  X,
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
    <div className='flex min-h-0 flex-1 overflow-hidden bg-slate-50'>
      {/* Danh sách phiên hội thoại (~240px, đóng mở linh hoạt) */}
      {showSessions && (
        <aside className='flex w-60 shrink-0 flex-col border-e border-slate-200 bg-white max-md:absolute max-md:inset-y-16 max-md:z-30 max-md:shadow-md'>
          <div className='flex items-center justify-between border-b border-slate-200 px-3 py-2'>
            <span className='text-xs font-semibold text-slate-700'>
              Phiên hội thoại
            </span>
            <div className='flex items-center gap-1'>
              <ThreadListPrimitive.New asChild>
                <Button
                  size='sm'
                  variant='ghost'
                  className='h-7 gap-1 px-2 text-xs text-slate-700 hover:bg-slate-100'
                  onClick={() => {
                    if (window.innerWidth < 768) onCloseSessions()
                  }}
                >
                  <Plus className='size-3.5' />
                  <span>Mới</span>
                </Button>
              </ThreadListPrimitive.New>
              <Button
                type='button'
                size='icon'
                variant='ghost'
                className='size-7 text-slate-500 hover:bg-slate-100'
                aria-label='Đóng danh sách phiên'
                onClick={onCloseSessions}
              >
                <X className='size-3.5' />
              </Button>
            </div>
          </div>
          <div className='flex-1 overflow-y-auto p-2'>
            <ThreadListPrimitive.Root className='space-y-1'>
              <ThreadListPrimitive.Items
                components={{
                  ThreadListItem: () => (
                    <ThreadListItemPrimitive.Root className='group flex items-center gap-1 rounded-md px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-100 data-[active]:border-l-2 data-[active]:border-l-slate-900 data-[active]:bg-slate-100 data-[active]:font-medium data-[active]:text-slate-900'>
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
                          className='size-6 text-slate-400 opacity-0 group-hover:opacity-100 hover:text-slate-700'
                          aria-label='Xóa phiên hội thoại'
                        >
                          <Trash2 className='size-3' />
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

      {/* Vùng hội thoại chính: vùng đọc căn giữa max-width 820px */}
      <ThreadPrimitive.Root className='flex min-w-0 flex-1 flex-col bg-slate-50'>
        <ThreadPrimitive.Viewport className='flex-1 overflow-y-auto py-4'>
          <ThreadPrimitive.Empty>
            <div className='mx-auto flex h-full max-w-[820px] flex-col items-center justify-center p-6 text-center'>
              <h2 className='text-lg font-semibold text-slate-900'>
                Trợ lý Vận hành AIOps Qwen4
              </h2>
              <p className='mt-1 max-w-xl text-sm text-slate-500'>
                Chọn máy chủ mục tiêu bằng nút @ bên dưới hoặc nhập yêu cầu kiểm
                tra hệ thống.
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
        <div className='mx-auto w-full max-w-[820px] px-4'>
          <OpenCodeInteractionsBar />
        </div>

        {/* Composer 1 khung liền gọn gàng */}
        <div className='mx-auto w-full max-w-[820px] px-4 pt-2 pb-4'>
          {isBusyLock && (
            <div className='mb-2 flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800'>
              <AlertTriangle className='size-4 shrink-0 text-amber-600' />
              <span>
                Trạng thái hạ tầng đang <strong>Đang bận</strong> (
                {statusData?.detail}). Nút gửi tạm khóa trên giao diện; khóa
                thực thi do máy chủ kiểm soát.
              </span>
            </div>
          )}

          <ComposerPrimitive.Root
            className='rounded-xl border border-slate-200 bg-white p-2.5 focus-within:border-slate-300'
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
              className='min-h-[44px] w-full resize-none border-0 bg-transparent px-1.5 py-1 text-sm text-slate-900 placeholder:text-slate-400 outline-none disabled:cursor-not-allowed disabled:opacity-60'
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

            <div className='mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2'>
              <TargetPicker
                groups={inventory?.groups ?? []}
                systems={inventory?.systems ?? []}
                selected={selectedTargets}
                onChange={setSelectedTargets}
                open={targetPickerOpen}
                onOpenChange={setTargetPickerOpen}
              />

              {isStreaming ? (
                <Button
                  type='button'
                  size='sm'
                  className='h-8 gap-1.5 bg-rose-600 px-3 text-xs text-white hover:bg-rose-700'
                  onClick={() => aui.thread().cancelRun()}
                >
                  <Square className='size-3 fill-current' />
                  <span>Dừng</span>
                </Button>
              ) : (
                <Button
                  type='button'
                  size='sm'
                  className='h-8 gap-1.5 bg-blue-600 px-3 text-xs text-white hover:bg-blue-700 disabled:bg-slate-200 disabled:text-slate-400'
                  disabled={isBusyLock || !draftText.trim()}
                  onClick={handleSendWithTargets}
                >
                  <SendHorizontal className='size-3.5' />
                  <span>Gửi</span>
                </Button>
              )}
            </div>
          </ComposerPrimitive.Root>
        </div>
      </ThreadPrimitive.Root>

      {/* Panel Bằng chứng & Tài nguyên tùy chọn */}
      {showEvidence && (
        <aside className='flex w-72 shrink-0 flex-col gap-3 overflow-y-auto border-s border-slate-200 bg-white p-3 text-xs max-lg:hidden'>
          <div>
            <div className='mb-1.5 flex items-center gap-1.5 font-semibold text-slate-800'>
              <Cpu className='size-3.5 text-slate-500' />
              <span>Tài nguyên (/api/telemetry)</span>
            </div>
            <div className='space-y-1 rounded-lg border border-slate-200 bg-slate-50/70 p-2.5'>
              <div className='flex justify-between'>
                <span className='text-slate-500'>Máy chủ:</span>
                <span className='font-mono text-slate-800'>
                  {telemetry?.hostname ?? '—'}
                </span>
              </div>
              <div className='flex justify-between'>
                <span className='text-slate-500'>CPU / RAM:</span>
                <span className='text-slate-800'>
                  {telemetry
                    ? `${telemetry.cpu_percent}% · ${telemetry.ram_used_gb}/${telemetry.ram_total_gb} GB`
                    : '—'}
                </span>
              </div>
              <div className='flex justify-between'>
                <span className='text-slate-500'>Strata:</span>
                <span className='text-slate-800'>
                  --parallel {telemetry?.strata_parallel ?? 1}
                </span>
              </div>
              <div className='text-[11px] text-slate-500'>
                {telemetry?.gpu_summary ?? 'Không có dữ liệu'}
              </div>
            </div>
          </div>

          <Separator className='bg-slate-200' />

          <div>
            <div className='mb-1.5 flex items-center gap-1.5 font-semibold text-slate-800'>
              <Activity className='size-3.5 text-slate-500' />
              <span>Phiên OpenCode hiện tại</span>
            </div>
            <div className='space-y-1 rounded-lg border border-slate-200 bg-slate-50/70 p-2.5'>
              <div className='flex justify-between gap-2'>
                <span className='text-slate-500'>Session ID:</span>
                <span className='truncate font-mono text-slate-800'>
                  {session?.id ?? threadState.sessionId ?? 'Chưa gắn'}
                </span>
              </div>
              <div className='flex justify-between'>
                <span className='text-slate-500'>Trạng thái run:</span>
                <Badge
                  variant='outline'
                  className='border-slate-200 bg-white text-[10px] text-slate-700'
                >
                  {threadState.runState.type}
                </Badge>
              </div>
              <div className='flex justify-between'>
                <span className='text-slate-500'>Số tin nhắn:</span>
                <span className='text-slate-800'>
                  {threadState.messageOrder.length}
                </span>
              </div>
            </div>
          </div>

          <Separator className='bg-slate-200' />

          <div>
            <div className='mb-1.5 font-semibold text-slate-800'>
              Kiểm thử nhanh tương tác
            </div>
            <div className='grid grid-cols-1 gap-1.5'>
              <Button
                type='button'
                variant='outline'
                size='sm'
                className='h-7 justify-start border-slate-200 text-xs'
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
                className='h-7 justify-start border-slate-200 text-xs'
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
                className='h-7 justify-start border-slate-200 text-xs'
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
    if (window.innerWidth < 1024) {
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

  const lockBadgeClass =
    lockState === 'idle'
      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
      : lockState === 'busy'
        ? 'border-rose-200 bg-rose-50 text-rose-700'
        : 'border-amber-200 bg-amber-50 text-amber-700'

  return (
    <>
      <Header fixed className='border-b border-slate-200 bg-white'>
        <div className='flex w-full items-center justify-between gap-2'>
          <div className='flex items-center gap-2'>
            <h1 className='text-sm font-semibold text-slate-900 sm:text-base'>
              Trợ lý AIOps
            </h1>
            <Badge variant='outline' className={`text-xs ${lockBadgeClass}`}>
              {lockLabel}
            </Badge>
          </div>
          <div className='flex items-center gap-1.5'>
            {!showSessions && (
              <Button
                type='button'
                variant='outline'
                size='sm'
                className='h-8 gap-1.5 border-slate-200 text-xs'
                onClick={() => setShowSessions(true)}
                aria-label='Hiện danh sách phiên'
              >
                <History className='size-3.5' />
                <span className='hidden sm:inline'>Phiên</span>
              </Button>
            )}
            <Button
              type='button'
              variant={showEvidence ? 'secondary' : 'outline'}
              size='sm'
              className='hidden h-8 gap-1.5 border-slate-200 text-xs lg:inline-flex'
              onClick={() => setShowEvidence((v) => !v)}
              aria-label='Ẩn hoặc hiện bảng bằng chứng và tài nguyên'
            >
              <PanelRight className='size-3.5' />
              <span>Bằng chứng</span>
            </Button>
          </div>
        </div>
      </Header>

      <Main fixed fluid className='flex flex-col p-0'>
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
