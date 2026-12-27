import { useState, useSyncExternalStore } from 'react'
import {
  ThreadListItemPrimitive,
  ThreadListPrimitive,
  useAuiState,
} from '@assistant-ui/react'
import { useLocation, useNavigate } from '@tanstack/react-router'
import { ChevronDown, Plus, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarRail,
  SidebarSeparator,
  useSidebar,
} from '@/components/ui/sidebar'
import {
  getPendingNewSessionScope,
  getSessionDirectory,
  getSessionDirectoryVersion,
  getSessionProvenanceScope,
  OPENCODE_DIRECTORY,
  setPendingNewSessionScope,
  subscribePendingNewSessionScope,
  subscribeSessionDirectories,
} from '@/lib/opencode-client'
import { AppTitle } from './app-title'
import { sidebarData } from './data/sidebar-data'
import { NavGroup } from './nav-group'

function matchesLegacyTestNameHeuristic(title?: string | null): boolean {
  if (!title) return false
  return /^(PROD_E2E_|FP2_|AL_|V[2345][_-]|_Smoke)/.test(title.trim())
}

function SidebarThreadItem({
  onSelect,
  hideSmoke,
}: {
  onSelect: () => void
  hideSmoke: boolean
}) {
  useSyncExternalStore(
    subscribeSessionDirectories,
    getSessionDirectoryVersion,
    getSessionDirectoryVersion
  )
  const threadId = useAuiState(
    (s) => s.threadListItem.remoteId ?? s.threadListItem.id
  )
  const threadTitle = useAuiState((s) => s.threadListItem.title)
  const dir = getSessionDirectory(threadId)
  const prov = getSessionProvenanceScope(threadId)
  const isEvalSession = prov?.provenance_scope === 'evaluation'
  const isLegacyCwd =
    Boolean(dir) && Boolean(OPENCODE_DIRECTORY) && dir !== OPENCODE_DIRECTORY

  const matchesHeuristic = matchesLegacyTestNameHeuristic(threadTitle)
  if (hideSmoke && matchesHeuristic) return null

  return (
    <ThreadListItemPrimitive.Root className='group flex min-h-8 shrink-0 items-center gap-1 rounded-md px-2 text-xs text-slate-600 transition-colors hover:bg-slate-100/80 data-[active]:bg-slate-200/75 data-[active]:font-medium data-[active]:text-slate-900'>
      <ThreadListItemPrimitive.Trigger
        className='flex min-w-0 flex-1 items-center gap-1.5 py-1.5 text-start'
        title={threadTitle || 'Phiên chưa đặt tên'}
        onClick={onSelect}
      >
        <span className='block min-w-0 flex-1 truncate'>
          <ThreadListItemPrimitive.Title fallback='Phiên chưa đặt tên' />
        </span>
        {isEvalSession && (
          <span
            className='shrink-0 rounded border border-violet-200 bg-violet-50 px-1 py-0.5 text-[9px] font-medium text-violet-700'
            title={
              prov?.evaluation_scope
                ? `Evaluation scope: ${prov.evaluation_scope}`
                : 'Evaluation session'
            }
          >
            Eval
          </span>
        )}
        {isLegacyCwd && (
          <span
            className='shrink-0 rounded border border-slate-200 bg-slate-50 px-1 py-0.5 text-[9px] font-normal text-slate-500'
            title={`Thư mục cũ: ${dir}`}
          >
            cwd cũ
          </span>
        )}
      </ThreadListItemPrimitive.Trigger>
      <ThreadListItemPrimitive.Delete asChild>
        <Button
          type='button'
          variant='ghost'
          size='icon'
          className='hidden size-6 shrink-0 text-slate-400 group-hover:inline-flex hover:text-slate-700'
          aria-label='Xóa phiên hội thoại'
        >
          <Trash2 className='size-3' />
        </Button>
      </ThreadListItemPrimitive.Delete>
    </ThreadListItemPrimitive.Root>
  )
}

export function AppSidebar() {
  const { setOpenMobile } = useSidebar()
  const location = useLocation()
  const navigate = useNavigate()
  const [showAllSessions, setShowAllSessions] = useState(false)
  const [hideSmokeSessions, setHideSmokeSessions] = useState(false)
  const [evalScopeText, setEvalScopeText] = useState('infra')
  const [qaEvalTokenText, setQaEvalTokenText] = useState('')
  const pendingScope = useSyncExternalStore(
    subscribePendingNewSessionScope,
    getPendingNewSessionScope,
    getPendingNewSessionScope
  )
  const totalThreads = useAuiState((s) => s.threads.threadIds.length)

  const ensureChatRoute = () => {
    setOpenMobile(false)
    if (location.pathname !== '/' && location.pathname !== '/chat') {
      void navigate({ to: '/chat' })
    }
  }

  return (
    <Sidebar collapsible='icon' variant='inset'>
      <SidebarHeader className='shrink-0'>
        <AppTitle />
      </SidebarHeader>
      <SidebarContent className='flex min-h-0 flex-1 flex-col overflow-hidden'>
        <div className='shrink-0'>
          {sidebarData.navGroups.map((props) => (
            <NavGroup key={props.title} {...props} />
          ))}
        </div>

        <SidebarSeparator className='mx-2 my-1 shrink-0 group-data-[collapsible=icon]:hidden' />

        {/* Nửa dưới sidebar: Nút + Phiên mới & danh sách phiên cuộn độc lập, chống dồn chiều cao */}
        <SidebarGroup className='flex min-h-0 flex-1 flex-col overflow-hidden group-data-[collapsible=icon]:hidden'>
          <div className='mb-1.5 flex shrink-0 items-center justify-between gap-1 px-2'>
            <SidebarGroupLabel className='h-auto p-0 text-xs font-medium text-slate-500'>
              Phiên gần đây
            </SidebarGroupLabel>
            <div className='flex items-center gap-1'>
              <button
                type='button'
                onClick={() => {
                  const nextMode =
                    pendingScope.provenance_scope === 'evaluation'
                      ? 'operational'
                      : 'evaluation'
                  setPendingNewSessionScope({
                    provenance_scope: nextMode,
                    ...(nextMode === 'evaluation'
                      ? {
                          evaluation_scope: evalScopeText,
                          qaEvalToken: qaEvalTokenText,
                        }
                      : {}),
                  })
                }}
                className={`rounded border px-1.5 py-0.5 text-[10px] ${
                  pendingScope.provenance_scope === 'evaluation'
                    ? 'border-violet-300 bg-violet-50 font-medium text-violet-800'
                    : 'border-slate-200 bg-white text-slate-500 hover:bg-slate-50'
                }`}
                title='Chọn scope khi tạo phiên mới: Operational (mặc định) hoặc Eval QA'
              >
                {pendingScope.provenance_scope === 'evaluation'
                  ? 'Eval QA'
                  : 'Op'}
              </button>
              <button
                type='button'
                onClick={() => setHideSmokeSessions((v) => !v)}
                className={`rounded border px-1.5 py-0.5 text-[10px] ${
                  hideSmokeSessions
                    ? 'border-amber-300 bg-amber-50 text-amber-900'
                    : 'border-slate-200 bg-white text-slate-500 hover:bg-slate-50'
                }`}
                title='Bộ lọc heuristic tùy chọn theo tiền tố tên cũ (không phải phân loại nguồn gốc chính thức; mặc định hiển thị tất cả)'
              >
                {hideSmokeSessions ? 'Hiện tất cả' : 'Lọc tên mẫu'}
              </button>
              <ThreadListPrimitive.New asChild>
              <Button
                type='button'
                size='sm'
                variant='ghost'
                className='h-6 gap-1 px-1.5 text-xs text-slate-700 hover:bg-slate-100'
                onClick={() => {
                  try {
                    window.sessionStorage?.removeItem('aiops_active_session_id')
                    const url = new URL(window.location.href)
                    if (url.searchParams.has('session')) {
                      url.searchParams.delete('session')
                      window.history.replaceState(null, '', url.toString())
                    }
                  } catch {
                    // ignore
                  }
                  ensureChatRoute()
                }}
              >
                <Plus className='size-3.5' />
                <span>Phiên mới</span>
              </Button>
            </ThreadListPrimitive.New>
            </div>
          {pendingScope.provenance_scope === 'evaluation' && (
            <div className='mx-2 mb-1.5 space-y-1 rounded border border-violet-200 bg-violet-50/70 px-2 py-1.5 text-[10px] text-violet-900'>
              <div className='flex items-center gap-1.5'>
                <span className='shrink-0 font-medium'>Eval scope:</span>
                <input
                  type='text'
                  value={evalScopeText}
                  onChange={(e) => {
                    const val = e.target.value
                    setEvalScopeText(val)
                    setPendingNewSessionScope({
                      provenance_scope: 'evaluation',
                      evaluation_scope: val,
                      qaEvalToken: qaEvalTokenText,
                    })
                  }}
                  placeholder='infra / sql / v5'
                  aria-label='Evaluation scope'
                  className='min-w-0 flex-1 rounded border border-violet-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-800 outline-none focus:border-violet-400'
                />
              </div>
              <div className='flex items-center gap-1.5'>
                <span className='shrink-0 font-medium'>QA Token:</span>
                <input
                  type='password'
                  value={qaEvalTokenText}
                  onChange={(e) => {
                    const val = e.target.value
                    setQaEvalTokenText(val)
                    setPendingNewSessionScope({
                      provenance_scope: 'evaluation',
                      evaluation_scope: evalScopeText,
                      qaEvalToken: val,
                    })
                  }}
                  placeholder='X-QA-Eval-Token (in-memory)'
                  aria-label='QA Eval Token'
                  className='min-w-0 flex-1 rounded border border-violet-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-800 outline-none focus:border-violet-400'
                />
              </div>
            </div>
          )}
          </div>
          {pendingScope.provenance_scope === 'evaluation' && (
            <div className='mx-2 mb-1.5 space-y-1 rounded border border-violet-200 bg-violet-50/70 px-2 py-1.5 text-[10px] text-violet-900'>
              <div className='flex items-center gap-1.5'>
                <span className='shrink-0 font-medium'>Eval scope:</span>
                <input
                  type='text'
                  value={evalScopeText}
                  onChange={(e) => {
                    const val = e.target.value
                    setEvalScopeText(val)
                    setPendingNewSessionScope({
                      provenance_scope: 'evaluation',
                      evaluation_scope: val,
                      qaEvalToken: qaEvalTokenText,
                    })
                  }}
                  placeholder='infra / sql / v5'
                  aria-label='Evaluation scope'
                  className='min-w-0 flex-1 rounded border border-violet-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-800 outline-none focus:border-violet-400'
                />
              </div>
              <div className='flex items-center gap-1.5'>
                <span className='shrink-0 font-medium'>QA Token:</span>
                <input
                  type='password'
                  value={qaEvalTokenText}
                  onChange={(e) => {
                    const val = e.target.value
                    setQaEvalTokenText(val)
                    setPendingNewSessionScope({
                      provenance_scope: 'evaluation',
                      evaluation_scope: evalScopeText,
                      qaEvalToken: val,
                    })
                  }}
                  placeholder='X-QA-Eval-Token (in-memory)'
                  aria-label='QA Eval Token'
                  className='min-w-0 flex-1 rounded border border-violet-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-800 outline-none focus:border-violet-400'
                />
              </div>
            </div>
          )}

          <ScrollArea className='min-h-0 flex-1'>
            <div className='px-1 pb-2'>
              <div className='px-2 py-1 text-[10px] font-medium tracking-wide text-slate-400 uppercase'>
                Hôm nay & 7 ngày trước
              </div>
          {pendingScope.provenance_scope === 'evaluation' && (
            <div className='mx-2 mb-1.5 space-y-1 rounded border border-violet-200 bg-violet-50/70 px-2 py-1.5 text-[10px] text-violet-900'>
              <div className='flex items-center gap-1.5'>
                <span className='shrink-0 font-medium'>Eval scope:</span>
                <input
                  type='text'
                  value={evalScopeText}
                  onChange={(e) => {
                    const val = e.target.value
                    setEvalScopeText(val)
                    setPendingNewSessionScope({
                      provenance_scope: 'evaluation',
                      evaluation_scope: val,
                      qaEvalToken: qaEvalTokenText,
                    })
                  }}
                  placeholder='infra / sql / v5'
                  aria-label='Evaluation scope'
                  className='min-w-0 flex-1 rounded border border-violet-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-800 outline-none focus:border-violet-400'
                />
              </div>
              <div className='flex items-center gap-1.5'>
                <span className='shrink-0 font-medium'>QA Token:</span>
                <input
                  type='password'
                  value={qaEvalTokenText}
                  onChange={(e) => {
                    const val = e.target.value
                    setQaEvalTokenText(val)
                    setPendingNewSessionScope({
                      provenance_scope: 'evaluation',
                      evaluation_scope: evalScopeText,
                      qaEvalToken: val,
                    })
                  }}
                  placeholder='X-QA-Eval-Token (in-memory)'
                  aria-label='QA Eval Token'
                  className='min-w-0 flex-1 rounded border border-violet-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-800 outline-none focus:border-violet-400'
                />
              </div>
            </div>
          )}
              <ThreadListPrimitive.Root
                className={`flex flex-col gap-0.5 ${
                  !showAllSessions ? '[&>*:nth-child(n+11)]:hidden' : ''
                }`}
              >
                <ThreadListPrimitive.Items
                  components={{
                    ThreadListItem: () => (
                      <SidebarThreadItem
                        onSelect={ensureChatRoute}
                        hideSmoke={hideSmokeSessions}
                      />
                    ),
                  }}
                />
              </ThreadListPrimitive.Root>

              {totalThreads > 10 && (
                <Button
                  type='button'
                  variant='ghost'
                  size='sm'
                  className='mt-1 h-7 w-full justify-start gap-1.5 px-2 text-xs text-slate-500 hover:bg-slate-100 hover:text-slate-900'
                  onClick={() => setShowAllSessions((v) => !v)}
                >
                  <ChevronDown
                    className={`size-3.5 transition-transform ${
                      showAllSessions ? 'rotate-180' : ''
                    }`}
                  />
                  <span>
                    {showAllSessions
                      ? 'Thu gọn danh sách'
                      : `Xem thêm (${totalThreads - 10} phiên)`}
                  </span>
                </Button>
              )}
            </div>
          {pendingScope.provenance_scope === 'evaluation' && (
            <div className='mx-2 mb-1.5 space-y-1 rounded border border-violet-200 bg-violet-50/70 px-2 py-1.5 text-[10px] text-violet-900'>
              <div className='flex items-center gap-1.5'>
                <span className='shrink-0 font-medium'>Eval scope:</span>
                <input
                  type='text'
                  value={evalScopeText}
                  onChange={(e) => {
                    const val = e.target.value
                    setEvalScopeText(val)
                    setPendingNewSessionScope({
                      provenance_scope: 'evaluation',
                      evaluation_scope: val,
                      qaEvalToken: qaEvalTokenText,
                    })
                  }}
                  placeholder='infra / sql / v5'
                  aria-label='Evaluation scope'
                  className='min-w-0 flex-1 rounded border border-violet-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-800 outline-none focus:border-violet-400'
                />
              </div>
              <div className='flex items-center gap-1.5'>
                <span className='shrink-0 font-medium'>QA Token:</span>
                <input
                  type='password'
                  value={qaEvalTokenText}
                  onChange={(e) => {
                    const val = e.target.value
                    setQaEvalTokenText(val)
                    setPendingNewSessionScope({
                      provenance_scope: 'evaluation',
                      evaluation_scope: evalScopeText,
                      qaEvalToken: val,
                    })
                  }}
                  placeholder='X-QA-Eval-Token (in-memory)'
                  aria-label='QA Eval Token'
                  className='min-w-0 flex-1 rounded border border-violet-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-800 outline-none focus:border-violet-400'
                />
              </div>
            </div>
          )}
          </ScrollArea>
        </SidebarGroup>
      </SidebarContent>
      <SidebarRail />
    </Sidebar>
  )
}
