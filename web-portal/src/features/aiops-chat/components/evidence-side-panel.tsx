import { useState } from 'react'
import {
  Activity,
  Cpu,
  FileCode2,
  FileJson,
  Maximize2,
  Minimize2,
  Terminal,
  X,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import type { AdminStatus, TelemetrySnapshot } from '@/mocks/admin-fixtures'

export type EvidenceTab = 'evidence' | 'changes' | 'terminal'

interface EvidenceSidePanelProps {
  open: boolean
  activeTab: EvidenceTab
  onTabChange: (tab: EvidenceTab) => void
  onClose: () => void
  telemetry?: TelemetrySnapshot
  statusData?: AdminStatus
  sessionId?: string
  runStateType: string
  messageCount: number
  onTriggerPermission: () => void
  onTriggerQuestion: () => void
  onToggleLock: () => void
  onToggleQuickApproval: () => void
}

const MOCK_JSON_PREVIEW = `{
  "host": "lab-app-01.internal",
  "checked_at": "2026-12-20T22:30:00+07:00",
  "partitions": [
    { "mount": "/", "used": "18G", "size": "50G", "use_pct": 38, "status": "Bình thường" },
    { "mount": "/data", "used": "142G", "size": "500G", "use_pct": 29, "status": "Bình thường" }
  ],
  "systemd_failed": 0,
  "journal_err_24h": 0
}`

const MOCK_TERMINAL_OUTPUT = `$ ssh lab-app-01.internal "df -h / /data"
Filesystem      Size  Used Avail Use% Mounted on
/dev/sda2        50G   18G   30G  38% /
/dev/sdb1       500G  142G  358G  29% /data

$ ssh lab-app-01.internal "systemctl --failed --no-pager"
0 loaded units listed.

$ ssh lab-app-01.internal "journalctl -p err -n 5 --no-pager"
-- No entries --`

export function EvidenceSidePanel({
  open,
  activeTab,
  onTabChange,
  onClose,
  telemetry,
  statusData,
  sessionId,
  runStateType,
  messageCount,
  onTriggerPermission,
  onTriggerQuestion,
  onToggleLock,
  onToggleQuickApproval,
}: EvidenceSidePanelProps) {
  const [expanded, setExpanded] = useState(false)

  if (!open) return null

  return (
    <aside
      className={`flex shrink-0 flex-col border-s border-slate-200 bg-white max-md:fixed max-md:inset-0 max-md:z-40 ${
        expanded ? 'w-full md:w-[560px]' : 'w-full md:w-[400px]'
      }`}
    >
      <div className='flex items-center justify-between border-b border-slate-200 px-3 py-2.5'>
        <span className='text-xs font-semibold text-slate-900'>
          Tổng quan & Bằng chứng
        </span>
        <div className='flex items-center gap-1'>
          <Button
            type='button'
            variant='ghost'
            size='icon'
            className='hidden size-7 text-slate-500 hover:text-slate-900 md:inline-flex'
            aria-label={expanded ? 'Thu nhỏ bảng bằng chứng' : 'Phóng to bảng bằng chứng'}
            title={expanded ? 'Thu nhỏ' : 'Phóng to'}
            onClick={() => setExpanded((v) => !v)}
          >
            {expanded ? (
              <Minimize2 className='size-3.5' />
            ) : (
              <Maximize2 className='size-3.5' />
            )}
          </Button>
          <Button
            type='button'
            variant='ghost'
            size='icon'
            className='size-7 text-slate-500 hover:text-slate-900'
            aria-label='Đóng bảng bằng chứng'
            title='Đóng'
            onClick={onClose}
          >
            <X className='size-3.5' />
          </Button>
        </div>
      </div>

      <Tabs
        value={activeTab}
        onValueChange={(v) => onTabChange(v as EvidenceTab)}
        className='flex min-h-0 flex-1 flex-col'
      >
        <div className='border-b border-slate-200 px-3 py-2'>
          <TabsList className='h-8 w-fit justify-start'>
            <TabsTrigger value='evidence' className='text-xs'>
              Bằng chứng
            </TabsTrigger>
            <TabsTrigger value='changes' className='text-xs'>
              Thay đổi
            </TabsTrigger>
            <TabsTrigger value='terminal' className='text-xs'>
              Terminal
            </TabsTrigger>
          </TabsList>
        </div>

        <TabsContent
          value='evidence'
          className='mt-0 flex-1 space-y-4 overflow-y-auto p-3 text-xs'
        >
          <div>
            <div className='mb-1.5 flex items-center gap-1.5 font-semibold text-slate-800'>
              <FileJson className='size-3.5 text-slate-500' />
              <span>health-report-lab-01.json</span>
            </div>
            <pre className='overflow-x-auto rounded-lg border border-slate-200 bg-slate-50 p-2.5 font-mono text-[11px] text-slate-800'>
              {MOCK_JSON_PREVIEW}
            </pre>
          </div>

          <Separator className='bg-slate-200' />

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
            </div>
          </div>

          <div>
            <div className='mb-1.5 flex items-center gap-1.5 font-semibold text-slate-800'>
              <Activity className='size-3.5 text-slate-500' />
              <span>Phiên OpenCode</span>
            </div>
            <div className='space-y-1 rounded-lg border border-slate-200 bg-slate-50/70 p-2.5'>
              <div className='flex justify-between gap-2'>
                <span className='text-slate-500'>Session ID:</span>
                <span className='truncate font-mono text-slate-800'>
                  {sessionId ?? 'Chưa gắn'}
                </span>
              </div>
              <div className='flex justify-between'>
                <span className='text-slate-500'>Trạng thái:</span>
                <Badge
                  variant='outline'
                  className='border-slate-200 bg-white text-[10px] text-slate-700'
                >
                  {runStateType}
                </Badge>
              </div>
              <div className='flex justify-between'>
                <span className='text-slate-500'>Số tin nhắn:</span>
                <span className='text-slate-800'>{messageCount}</span>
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
                onClick={onTriggerPermission}
              >
                Kích hoạt yêu cầu cấp quyền (Permission)
              </Button>
              <Button
                type='button'
                variant='outline'
                size='sm'
                className='h-8 justify-start border-slate-200 text-xs'
                onClick={onTriggerQuestion}
              >
                Kích hoạt câu hỏi (Question)
              </Button>
              <Button
                type='button'
                variant='outline'
                size='sm'
                className='h-8 justify-start border-slate-200 text-xs'
                onClick={onToggleLock}
              >
                Đổi khóa trạng thái ({statusData?.lock_state ?? 'idle'})
              </Button>
              <Button
                type='button'
                variant='outline'
                size='sm'
                className='h-8 justify-start border-slate-200 text-xs'
                onClick={onToggleQuickApproval}
              >
                Ẩn/hiện thanh duyệt nhanh trên composer
              </Button>
            </div>
          </div>
        </TabsContent>

        <TabsContent
          value='changes'
          className='mt-0 flex-1 space-y-3 overflow-y-auto p-3 text-xs'
        >
          <div className='rounded-lg border border-slate-200 bg-white'>
            <div className='flex items-center gap-2 border-b border-slate-200 bg-slate-50 px-3 py-2 font-mono text-[11px] font-medium text-slate-700'>
              <FileCode2 className='size-3.5 text-slate-500' />
              <span>/etc/nginx/conf.d/aiops-portal.conf</span>
            </div>
            <pre className='overflow-x-auto p-2.5 font-mono text-[11px] leading-relaxed'>
              <span className='block text-slate-500'>@@ -12,4 +12,5 @@</span>
              <span className='block text-slate-700'>
                {'  proxy_http_version 1.1;'}
              </span>
              <span className='block bg-rose-50 text-rose-700'>
                {'- proxy_read_timeout 60s;'}
              </span>
              <span className='block bg-emerald-50 text-emerald-700'>
                {'+ proxy_read_timeout 3600s;'}
              </span>
              <span className='block bg-emerald-50 text-emerald-700'>
                {'+ proxy_buffering off;'}
              </span>
            </pre>
          </div>

          <div className='rounded-lg border border-slate-200 bg-white'>
            <div className='flex items-center gap-2 border-b border-slate-200 bg-slate-50 px-3 py-2 font-mono text-[11px] font-medium text-slate-700'>
              <FileCode2 className='size-3.5 text-slate-500' />
              <span>/etc/systemd/system/opencode-serve.service</span>
            </div>
            <pre className='overflow-x-auto p-2.5 font-mono text-[11px] leading-relaxed'>
              <span className='block text-slate-500'>@@ -6,3 +6,3 @@</span>
              <span className='block bg-rose-50 text-rose-700'>
                {'- Restart=on-failure'}
              </span>
              <span className='block bg-emerald-50 text-emerald-700'>
                {'+ Restart=always'}
              </span>
            </pre>
          </div>
        </TabsContent>

        <TabsContent
          value='terminal'
          className='mt-0 flex-1 space-y-2 overflow-y-auto p-3 text-xs'
        >
          <div className='flex items-center gap-1.5 font-medium text-slate-700'>
            <Terminal className='size-3.5 text-slate-500' />
            <span>Nhật ký stdout / stderr thô</span>
          </div>
          <pre className='overflow-x-auto rounded-lg border border-slate-200 bg-slate-50 p-3 font-mono text-[11px] whitespace-pre-wrap text-slate-800'>
            {MOCK_TERMINAL_OUTPUT}
          </pre>
        </TabsContent>
      </Tabs>
    </aside>
  )
}
