import { Badge } from '@/components/ui/badge'
import type { WatcherProgressInfo } from '@/mocks/admin-fixtures'

function formatDuration(sec?: number | null): string {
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
    label: 'Nhường Chat Live (yielding_to_chat)',
    className: 'border-amber-200 bg-amber-50 text-amber-800',
  },
  quantum_yielded: {
    label: 'Nhường lượt hết quantum (quantum_yielded)',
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
  resuming_admission: {
    label: 'Đang tiếp tục Admission (resuming_admission)',
    className: 'border-sky-200 bg-sky-50 text-sky-700',
  },
  resuming_registry_sync: {
    label: 'Đang đồng bộ Registry (resuming_registry_sync)',
    className: 'border-sky-200 bg-sky-50 text-sky-700',
  },
  partial_pending: {
    label: 'Chờ xử lý phần còn lại (partial_pending)',
    className: 'border-amber-200 bg-amber-50 text-amber-800',
  },
  all_backoff: {
    label: 'Tạm giãn (Backoff)',
    className: 'border-amber-200 bg-amber-50 text-amber-800',
  },
  deferred_pending: {
    label: 'Hoãn chờ xử lý (Deferred)',
    className: 'border-amber-200 bg-amber-50 text-amber-800',
  },
  error: {
    label: 'Lỗi Watcher',
    className: 'border-rose-200 bg-rose-50 text-rose-700',
  },
}

export function WatcherProgressBar({
  wp,
  recoveryRequired,
  recoveryError,
  lastError,
  lastRegistrySyncError,
  perSessionErrors,
}: {
  wp: WatcherProgressInfo | null | undefined
  recoveryRequired?: boolean | null
  recoveryError?: string | null
  lastError?: string | null
  lastRegistrySyncError?: string | null
  perSessionErrors?: Record<string, unknown> | null
}) {
  if (!wp) return null
  const st = wp.state ?? 'idle'
  const badge = STATE_BADGE[st] ?? {
    label: st,
    className: 'border-slate-200 bg-slate-100 text-slate-600',
  }
  const isYielded = st === 'yielding_to_chat' || st === 'quantum_yielded'
  const isActive =
    st === 'scanning' ||
    st === 'running_reflection' ||
    st === 'running_assessment' ||
    st === 'resuming_admission' ||
    st === 'resuming_registry_sync' ||
    isYielded

  const isPartialOrDeferred =
    st === 'partial_pending' || st === 'deferred_pending' || st === 'all_backoff'

  const hasOpenWork =
    isActive ||
    isPartialOrDeferred ||
    (wp.pending_count ?? 0) > 0 ||
    (wp.retry_count ?? 0) > 0 ||
    (wp.deferred_count ?? 0) > 0 ||
    (wp.remaining_sessions ?? 0) > 0

  const rawPct =
    typeof wp.percent === 'number' && Number.isFinite(wp.percent)
      ? Math.max(0, Math.min(100, wp.percent))
      : null
  // Never display a false 100% completion while active/partial/pending/retry/deferred work remains.
  const displayPct = rawPct !== null && rawPct >= 100 && hasOpenWork ? 99.9 : rawPct

  const etaDisplay =
    wp.eta_status === 'UNKNOWN'
      ? 'UNKNOWN (chưa đủ dữ liệu)'
      : typeof wp.eta_seconds === 'number' && wp.eta_seconds > 0
        ? `~${formatDuration(wp.eta_seconds)}`
        : isActive || isPartialOrDeferred
          ? 'UNKNOWN'
          : '—'

  const effectiveLastError = lastError ?? wp.last_error ?? null
  const sessionErrorEntries = perSessionErrors ? Object.entries(perSessionErrors) : []

  return (
    <div className='space-y-1.5 rounded-md border border-slate-200 bg-white p-2.5 text-[11px]'>
      <div className='flex flex-wrap items-center justify-between gap-2'>
        <div className='flex flex-wrap items-center gap-1.5'>
          <span className='font-medium text-slate-800'>Tiến độ Watcher</span>
          <Badge variant='outline' className={`text-[10px] ${badge.className}`}>
            {badge.label}
          </Badge>
          {typeof recoveryRequired === 'boolean' && (
            <Badge
              variant='outline'
              className={`text-[10px] ${
                recoveryRequired
                  ? 'border-amber-200 bg-amber-50 text-amber-800'
                  : 'border-emerald-200 bg-emerald-50 text-emerald-700'
              }`}
            >
              {recoveryRequired ? 'Cần phục hồi (recovery_required)' : 'Phục hồi: OK'}
            </Badge>
          )}
        </div>
        <span className='font-mono text-[11px] font-semibold text-slate-800'>
          {displayPct !== null ? `${displayPct.toFixed(1)}%` : 'Chưa đo'} (
          {wp.processed_sessions ?? '—'}/{wp.eligible_sessions ?? wp.total_sessions ?? '—'} phiên)
        </span>
      </div>

      <div className='h-2 w-full overflow-hidden rounded-full bg-slate-100'>
        <div
          className={`h-full transition-all duration-300 ${
            st === 'error'
              ? 'bg-rose-500'
              : isPartialOrDeferred || isYielded
                ? 'bg-amber-500'
                : isActive
                  ? 'bg-sky-500'
                  : 'bg-emerald-500'
          }`}
          style={{ width: `${displayPct ?? 0}%` }}
        />
      </div>

      <div className='flex flex-wrap items-center justify-between gap-x-3 gap-y-0.5 text-[10px] text-slate-600'>
        <div className='flex flex-wrap items-center gap-x-2.5 gap-y-0.5'>
          <span>
            Chờ: <strong>{wp.pending_count ?? wp.remaining_sessions ?? '—'}</strong>
          </span>
          <span>
            Thử lại: <strong>{wp.retry_count ?? wp.transient_retry_count ?? '—'}</strong>
          </span>
          <span>
            Hoãn: <strong>{wp.deferred_count ?? wp.deferred_error_count ?? '—'}</strong>
          </span>
          <span>
            Lỗi: <strong>{wp.failed_count ?? '—'}</strong>
          </span>
          <span>
            Thành công: <strong>{wp.success_count ?? '—'}</strong>
          </span>
          <span>
            Không có bài học: <strong>{wp.no_learning_count ?? '—'}</strong>
          </span>
          {typeof wp.busy_skipped_sessions === 'number' && wp.busy_skipped_sessions > 0 && (
            <span>· Bỏ qua bận: {wp.busy_skipped_sessions}</span>
          )}
          {typeof wp.new_failure_count === 'number' && (
            <span>
              · Lỗi mới: <strong>{wp.new_failure_count}</strong>
            </span>
          )}
          {typeof wp.deferred_historical_count === 'number' && (
            <span>
              · Hoãn lịch sử: <strong>{wp.deferred_historical_count}</strong>
            </span>
          )}
        </div>
        <span>
          ETA: <strong>{etaDisplay}</strong>
          {typeof wp.current_elapsed_seconds === 'number' && wp.current_elapsed_seconds > 0
            ? ` · Đã chạy: ${formatDuration(wp.current_elapsed_seconds)}`
            : ''}
        </span>
      </div>

      {(typeof wp.fair_queue_fresh_count === 'number' ||
        typeof wp.fair_queue_aged_count === 'number' ||
        typeof wp.yield_count === 'number' ||
        typeof wp.resume_count === 'number' ||
        typeof wp.active_inference_seconds === 'number' ||
        typeof wp.queue_wait_seconds === 'number' ||
        typeof wp.wall_elapsed_seconds === 'number') && (
        <div className='flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[10px] text-slate-600'>
          {(typeof wp.fair_queue_fresh_count === 'number' ||
            typeof wp.fair_queue_aged_count === 'number') && (
            <span>
              Hàng đợi: Mới <strong>{wp.fair_queue_fresh_count ?? '—'}</strong> · Cũ{' '}
              <strong>{wp.fair_queue_aged_count ?? '—'}</strong>
            </span>
          )}
          {(typeof wp.yield_count === 'number' || typeof wp.resume_count === 'number') && (
            <span>
              Nhường/Tiếp tục:{' '}
              <strong>
                {wp.yield_count ?? 0}/{wp.resume_count ?? 0}
              </strong>
            </span>
          )}
          {(typeof wp.active_inference_seconds === 'number' ||
            typeof wp.queue_wait_seconds === 'number' ||
            typeof wp.wall_elapsed_seconds === 'number') && (
            <span>
              Active: <strong>{formatDuration(wp.active_inference_seconds)}</strong> · Chờ hàng:{' '}
              <strong>{formatDuration(wp.queue_wait_seconds)}</strong> · Tổng:{' '}
              <strong>{formatDuration(wp.wall_elapsed_seconds)}</strong>
            </span>
          )}
        </div>
      )}

      {(wp.current_session_id || wp.current_session_title) && (
        <div className='truncate font-mono text-[10px] text-slate-600' title={wp.current_session_id ?? undefined}>
          Phiên đang xử lý: <strong>{wp.current_session_title || wp.current_session_id}</strong>
          {wp.current_session_title && wp.current_session_id ? ` (${wp.current_session_id})` : ''}
          {wp.current_stage ? ` · stage: ${wp.current_stage}` : ''}
        </div>
      )}

      {(effectiveLastError || recoveryError || lastRegistrySyncError || sessionErrorEntries.length > 0) && (
        <div className='space-y-0.5 rounded border border-rose-200 bg-rose-50 px-2 py-1 font-mono text-[10px] text-rose-800'>
          {effectiveLastError && <div>Lỗi Watcher gần nhất: {effectiveLastError}</div>}
          {recoveryError && <div>Lỗi phục hồi: {recoveryError}</div>}
          {lastRegistrySyncError && <div>Lỗi đồng bộ Registry: {lastRegistrySyncError}</div>}
          {sessionErrorEntries.map(([sid, errVal]) => (
            <div key={sid} className='truncate' title={`${sid}: ${String(errVal)}`}>
              Lỗi phiên {sid}: {typeof errVal === 'string' ? errVal : JSON.stringify(errVal)}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
