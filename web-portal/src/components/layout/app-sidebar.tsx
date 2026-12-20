import {
  ThreadListItemPrimitive,
  ThreadListPrimitive,
} from '@assistant-ui/react'
import { useLocation, useNavigate } from '@tanstack/react-router'
import { Plus, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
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
import { AppTitle } from './app-title'
import { sidebarData } from './data/sidebar-data'
import { NavGroup } from './nav-group'

export function AppSidebar() {
  const { setOpenMobile } = useSidebar()
  const location = useLocation()
  const navigate = useNavigate()

  const ensureChatRoute = () => {
    setOpenMobile(false)
    if (location.pathname !== '/' && location.pathname !== '/chat') {
      void navigate({ to: '/chat' })
    }
  }

  return (
    <Sidebar collapsible='icon' variant='inset'>
      <SidebarHeader>
        <AppTitle />
      </SidebarHeader>
      <SidebarContent>
        {sidebarData.navGroups.map((props) => (
          <NavGroup key={props.title} {...props} />
        ))}

        <SidebarSeparator className='mx-2 my-1 group-data-[collapsible=icon]:hidden' />

        {/* Nửa dưới sidebar: Nút + Phiên mới & danh sách phiên gần đây (ẩn khi thu gọn) */}
        <SidebarGroup className='flex-1 overflow-hidden group-data-[collapsible=icon]:hidden'>
          <div className='mb-1.5 flex items-center justify-between px-2'>
            <SidebarGroupLabel className='h-auto p-0 text-xs font-medium text-slate-500'>
              Phiên gần đây
            </SidebarGroupLabel>
            <ThreadListPrimitive.New asChild>
              <Button
                type='button'
                size='sm'
                variant='ghost'
                className='h-6 gap-1 px-1.5 text-xs text-slate-700 hover:bg-slate-100'
                onClick={ensureChatRoute}
              >
                <Plus className='size-3.5' />
                <span>Phiên mới</span>
              </Button>
            </ThreadListPrimitive.New>
          </div>

          <div className='flex-1 overflow-y-auto px-1'>
            <ThreadListPrimitive.Root className='space-y-0.5'>
              <ThreadListPrimitive.Items
                components={{
                  ThreadListItem: () => (
                    <ThreadListItemPrimitive.Root className='group flex items-center gap-1 rounded-md px-2 py-1.5 text-xs text-slate-700 hover:bg-slate-100 data-[active]:border-l-2 data-[active]:border-l-slate-900 data-[active]:bg-slate-100 data-[active]:font-medium data-[active]:text-slate-900'>
                      <ThreadListItemPrimitive.Trigger
                        className='min-w-0 flex-1 truncate text-start'
                        onClick={ensureChatRoute}
                      >
                        <ThreadListItemPrimitive.Title fallback='Phiên chưa đặt tên' />
                      </ThreadListItemPrimitive.Trigger>
                      <ThreadListItemPrimitive.Delete asChild>
                        <Button
                          type='button'
                          variant='ghost'
                          size='icon'
                          className='size-5 shrink-0 text-slate-400 opacity-0 group-hover:opacity-100 hover:text-slate-700'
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
        </SidebarGroup>
      </SidebarContent>
      <SidebarRail />
    </Sidebar>
  )
}
