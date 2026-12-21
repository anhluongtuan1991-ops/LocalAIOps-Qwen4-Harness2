import {
  Activity,
  BotMessageSquare,
  Cpu,
  FolderOpen,
  Gauge,
  Server,
} from 'lucide-react'
import { type SidebarData } from '../types'

export const sidebarData: SidebarData = {
  user: {
    name: 'Vận hành AIOps',
    email: 'vong-a-demo@local-mock',
    avatar: '',
  },
  teams: [
    {
      name: 'AIOps Qwen4',
      logo: BotMessageSquare,
      plan: 'Harness² Portal',
    },
  ],
  navGroups: [
    {
      title: 'Điều hành',
      items: [
        {
          title: 'Trợ lý AIOps',
          url: '/chat',
          icon: BotMessageSquare,
        },
        {
          title: 'Danh mục Hệ thống',
          url: '/inventory',
          icon: Server,
        },
        {
          title: 'Tối ưu Harness (PPC)',
          url: '/ppc',
          icon: Cpu,
        },
        {
          title: 'Lịch sử thực thi',
          url: '/trajectories',
          icon: Activity,
        },
        {
          title: 'Monitor AI',
          url: '/monitor',
          icon: Gauge,
        },
        {
          title: 'Thư viện tệp',
          url: '/files',
          icon: FolderOpen,
        },
      ],
    },
  ],
}
