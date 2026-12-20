import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
  SidebarRail,
} from '@/components/ui/sidebar'
import { Badge } from '@/components/ui/badge'
import { AppTitle } from './app-title'
import { sidebarData } from './data/sidebar-data'
import { NavGroup } from './nav-group'

export function AppSidebar() {
  return (
    <Sidebar collapsible='icon' variant='inset'>
      <SidebarHeader>
        <AppTitle />
      </SidebarHeader>
      <SidebarContent>
        {sidebarData.navGroups.map((props) => (
          <NavGroup key={props.title} {...props} />
        ))}
      </SidebarContent>
      <SidebarFooter className='group-data-[collapsible=icon]:hidden'>
        <div className='rounded-lg border bg-muted/40 p-2.5 text-xs'>
          <div className='flex items-center justify-between gap-2'>
            <span className='font-medium text-foreground'>Chế độ Demo</span>
            <Badge variant='secondary' className='text-[10px]'>
              Vòng A Mock
            </Badge>
          </div>
          <p className='mt-1 text-[11px] leading-snug text-muted-foreground'>
            Dữ liệu giả lập cục bộ theo schema OpenCode v1.14.18. Không kết nối
            AI Server thật.
          </p>
        </div>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}
