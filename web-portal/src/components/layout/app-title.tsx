import { Link } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { Badge } from '@/components/ui/badge'
import { adminApi } from '@/lib/admin-api'
import { IS_ROUND_A_MOCK } from '@/lib/opencode-client'
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from '@/components/ui/sidebar'

export function AppTitle() {
  const { setOpenMobile } = useSidebar()
  const { data: statusData } = useQuery({
    queryKey: ['admin-status'],
    queryFn: () => adminApi.getStatus(),
    enabled: !IS_ROUND_A_MOCK,
    retry: false,
    staleTime: 30_000,
  })
  const envBadgeLabel = IS_ROUND_A_MOCK
    ? 'Mock Vòng A'
    : statusData?.is_mock === false
      ? 'Vận hành Live'
      : 'Cổng AIOps'
  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <SidebarMenuButton
          size='lg'
          className='gap-2 py-0 hover:bg-transparent active:bg-transparent'
          asChild
        >
          <Link
            to='/'
            onClick={() => setOpenMobile(false)}
            className='flex items-center justify-between gap-2 text-start text-sm leading-tight'
          >
            <div className='grid min-w-0 flex-1'>
              <span className='truncate font-bold text-slate-900'>
                AIOps Qwen4
              </span>
              <span className='truncate text-xs text-slate-500'>
                Cổng Điều Hành
              </span>
            </div>
            <Badge
              variant='outline'
              className='shrink-0 border-slate-200 bg-slate-100 px-1.5 py-0 text-[10px] font-medium text-slate-600 group-data-[collapsible=icon]:hidden'
            >
              {envBadgeLabel}
            </Badge>
          </Link>
        </SidebarMenuButton>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
