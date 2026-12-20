import { useCallback, useState } from 'react'
import {
  ComposerPrimitive,
  ThreadPrimitive,
  useAui,
  useAuiState,
} from '@assistant-ui/react'
import {
  useOpenCodeSession,
  useOpenCodeThreadState,
} from '@assistant-ui/react-opencode'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Activity,
  AlertTriangle,
  Cpu,
  PanelRight,
  SendHorizontal,
  Square,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { adminApi } from '@/lib/admin-api'
import { mockOpenCodeServer } from '@/mocks/opencode-mock-fetch'
import {
  AssistantMessageView,
  UserMessageView,
} from './components/message-parts'
import { OpenCodeInteractionsBar } from './components/opencode-interactions'
import { TargetPicker, type SelectedTarget } from './components/target-picker'

export function AiopsChatPage() {
  const aui = useAui()
  const isRunning = useAuiState((s) => s.thread.isRunning)
  const session = useOpenCodeSession()
  const threadState = useOpenCodeThreadState()
  const queryClient = useQueryClient()

  const [evidenceOpen, setEvidenceOpen] = useState(false)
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

  const isBusyLock = lockState === 'busy'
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
          <Button
            type='button'
            variant='outline'
            size='sm'
            className='h-8 gap-1.5 border-slate-200 text-xs'
            onClick={() => setEvidenceOpen(true)}
            aria-label='Mở bảng bằng chứng và tài nguyên'
          >
            <PanelRight className='size-3.5' />
            <span>Bằng chứng</span>
          </Button>
        </div>
      </Header>

      <Main fixed fluid className='flex flex-col bg-white p-0'>
        <ThreadPrimitive.Root className='flex min-h-0 flex-1 flex-col'>
          <ThreadPrimitive.Viewport className='flex-1 overflow-y-auto py-2'>
            <ThreadPrimitive.Empty>
              <div className='flex h-full w-full flex-col items-center justify-center p-6 text-center'>
                <h2 className='text-lg font-semibold text-slate-900'>
                  Trợ lý Vận hành AIOps Qwen4
                </h2>
                <p className='mt-1 max-w-xl text-sm text-slate-500'>
                  Chọn máy chủ mục tiêu bằng nút @ bên dưới hoặc nhập yêu cầu
                  kiểm tra hệ thống.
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
            <OpenCodeInteractionsBar />
          </div>

          <div className='w-full border-t border-slate-100 bg-slate-50/60 px-4 py-3 md:px-6'>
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
              className='rounded-xl border border-slate-200 bg-white px-3 py-2 focus-within:border-slate-300'
              onSubmit={(e) => {
                e.preventDefault()
                handleSendWithTargets()
              }}
            >
              <textarea
                value={draftText}
                disabled={isBusyLock}
                rows={1}
                placeholder={
                  isBusyLock
                    ? 'Hệ thống đang bận — tạm khóa gửi tin nhắn...'
                    : 'Nhập lệnh hoặc câu hỏi AIOps... (gõ @ để chọn mục tiêu)'
                }
                aria-label='Ô nhập nội dung hội thoại AIOps'
                className='min-h-[36px] w-full resize-none border-0 bg-transparent px-1 py-1 text-sm text-slate-900 placeholder:text-slate-400 outline-none disabled:cursor-not-allowed disabled:opacity-60'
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

              <div className='mt-1.5 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-1.5'>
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
                    className='h-7 gap-1.5 bg-rose-600 px-3 text-xs text-white hover:bg-rose-700'
                    onClick={() => aui.thread().cancelRun()}
                  >
                    <Square className='size-3 fill-current' />
                    <span>Dừng</span>
                  </Button>
                ) : (
                  <Button
                    type='button'
                    size='sm'
                    className={`h-7 gap-1.5 px-3 text-xs ${
                      draftText.trim() && !isBusyLock
                        ? 'bg-slate-900 text-white hover:bg-slate-800'
                        : 'bg-slate-100 text-slate-400'
                    }`}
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
      </Main>

      {/* Sheet Bằng chứng & Tài nguyên trượt ra khi bấm */}
      <Sheet open={evidenceOpen} onOpenChange={setEvidenceOpen}>
        <SheetContent side='right' className='w-80 overflow-y-auto sm:w-96'>
          <SheetHeader>
            <SheetTitle className='text-sm'>Bằng chứng & Tài nguyên</SheetTitle>
            <SheetDescription className='text-xs'>
              Thông số phiên OpenCode hiện tại và kiểm thử nhanh Vòng A.
            </SheetDescription>
          </SheetHeader>

          <div className='mt-4 space-y-4 text-xs'>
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
                  className='h-8 justify-start border-slate-200 text-xs'
                  onClick={() => {
                    const sid = session?.id ?? threadState.sessionId
                    if (sid) mockOpenCodeServer.triggerDemoPermission(sid)
                    setEvidenceOpen(false)
                  }}
                >
                  Kích hoạt yêu cầu cấp quyền (Permission)
                </Button>
                <Button
                  type='button'
                  variant='outline'
                  size='sm'
                  className='h-8 justify-start border-slate-200 text-xs'
                  onClick={() => {
                    const sid = session?.id ?? threadState.sessionId
                    if (sid) mockOpenCodeServer.triggerDemoQuestion(sid)
                    setEvidenceOpen(false)
                  }}
                >
                  Kích hoạt câu hỏi (Question)
                </Button>
                <Button
                  type='button'
                  variant='outline'
                  size='sm'
                  className='h-8 justify-start border-slate-200 text-xs'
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
          </div>
        </SheetContent>
      </Sheet>
    </>
  )
}
