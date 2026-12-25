import { Badge } from '@/components/ui/badge'
import type { WatcherProgressInfo } from '@/mocks/admin-fixtures'

function formatDuration(sec?: number): string {
  if (typeof sec !== 'number' || !Number.isFinite(sec) || sec <= 0) return '—'
  const rounded = Math.round(sec)
  if (rounded < 60) return `${rounded}s`
  const m = Math.floor(rounded / 60)
  const s = rounded % 60
  return s > 0 ? `${m}m ${s}s` : `${m}m`
}

const STATE_BADGE: Record<string, { label: string; className: string }> = {
  idle: {
    label: 'Chờ (idle)',
    className: 'border-slate-200 bg-slate-100 text-slate-600',
  },
  scanning: {
    label: 'Đang quét (scanning)',
    className: 'border-sky-200 bg-sky-50 text-sky-700',
  },
  yielding_to_chat: {
    label: 'Nhường Chat Live',
    className: 'border-amber-200 bg-amber-50 text-amber-800',
  },
  running_reflection: {
    label: 'Đang rút kinh nghiệm (reflection)',
    className: 'border-sky-200 bg-sky-50 text-sky-700',
  },
  running_assessment: {
    label: 'Đang đánh giá vận dụng (assessment)',
    className: 'border-violet-200 bg-violet-50 text-violet-700',
  },
  error: {
    label: 'Lỗi Watcher',
    className: 'border-rose-200 bg-rose-50 text-rose-700',
  },
}

export function WatcherProgressBar({ wp }: { wp: WatcherProgressInfo | null | undefined }) {
  if (!wp) return null
  const pct =
    typeof wp.percent === 'number' && Number.isFinite(wp.percent)
      ? Math.max(0, Math.min(100, wp.percent))
      : 0
  const st = wp.state ?? 'idle'
  const badge = STATE_BADGE[st] ?? {
    label: st,
    className: 'border-slate-200 bg-slate-100 text-slate-600',
  }
  const isActive =
    st === 'scanning' ||
    st === 'running_reflection' ||
    st === 'running_assessment' ||
    st === 'yielding_to_chat'

  return (
    <div className='space-y-1.5 rounded-md border border-slate-200 bg-white p-2.5 text-[11px]'>
      <div className='flex flex-wrap items-center justify-between gap-2'>
        <div className='flex flex-wrap items-center gap-1.5'>
          <span className='font-medium text-slate-800'>Tiến độ Watcher</span>
          <Badge variant='outline' className={`text-[10px] ${badge.className}`}>
            {badge.label}
          </Badge>
        </div>
        <span className='font-mono text-[11px] font-semibold text-slate-800'>
          {pct.toFixed(1)}% ({wp.processed_sessions ?? 0}/{wp.eligible_sessions ?? wp.total_sessions ?? 0} phiên)
        </span>
      </div>

      <div className='h-2 w-full overflow-hidden rounded-full bg-slate-100'>
        <div
          className={`h-full transition-all duration-300 ${
            st === 'error'
              ? 'bg-rose-500'
              : isActive
                ? 'bg-sky-500'
                : 'bg-emerald-500'
          }`}
          style={{ width: `${pct}%` }}
        />
      </div>

      <div className='flex flex-wrap items-center justify-between gap-x-3 gap-y-0.5 text-[10px] text-slate-600'>
        <span>
          Còn lại: <strong>{wp.remaining_sessions ?? 0}</strong>
          {typeof wp.busy_skipped_sessions === 'number' && wp.busy_skipped_sessions > 0
            ? ` · Bỏ qua bận: ${wp.busy_skipped_sessions}`
            : ''}
        </span>
        <span>
          ETA:{' '}
          <strong>
            {typeof wp.eta_seconds === 'number' && wp.eta_seconds > 0
              ? `~${formatDuration(wp.eta_seconds)}`
              : isActive
                ? 'Đang tính...'
                : '—'}
          </strong>
          {typeof wp.current_elapsed_seconds === 'number' && wp.current_elapsed_seconds > 0
            ? ` · Đã chạy: ${formatDuration(wp.current_elapsed_seconds)}`
            : ''}
        </span>
      </div>

      {(wp.current_session_id || wp.current_session_title) && (
        <div className='truncate font-mono text-[10px] text-slate-600' title={wp.current_session_id ?? undefined}>
          Phiên đang xử lý: <strong>{wp.current_session_title || wp.current_session_id}</strong>
          {wp.current_session_title && wp.current_session_id ? ` (${wp.current_session_id})` : ''}
          {wp.current_stage ? ` · stage: ${wp.current_stage}` : ''}
        </div>
      )}
    </div>
  )
}
