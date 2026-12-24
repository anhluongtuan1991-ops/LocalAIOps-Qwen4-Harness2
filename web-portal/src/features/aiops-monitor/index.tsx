import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  Cpu,
  Database,
  Gauge,
  HardDrive,
  Layers,
  Plug,
  RefreshCw,
  Server,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import {
  adminApi,
  computeEffectiveContextLimit,
  fetchOpenCodeProviderContextLimit,
  type MonitorTelemetryData,
} from '@/lib/admin-api'
import { IS_ROUND_A_MOCK, opencodeClient } from '@/lib/opencode-client'

interface SamplePoint {
  at: string
  liveState: string | null
  tokS: number | null
  gpu0VramMib: number | null
  gpu0UtilPct: number | null
  ramUsedGib: number | null
}

function fmtVal(
  val: number | string | null | undefined,
  unit = ''
): string {
  if (val === null || val === undefined || val === '') {
    return 'Không có dữ liệu'
  }
  return unit ? `${val} ${unit}` : String(val)
}

function fmtMiBFromBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined) return 'Không có dữ liệu'
  return `${Math.round(bytes / (1024 * 1024))} MiB`
}

function fmtTime(iso: string | null | undefined): string {
  if (!iso) return 'Không có dữ liệu'
  const d = new Date(iso)
  return Number.isNaN(d.getTime())
    ? 'Không có dữ liệu'
    : d.toLocaleTimeString('vi-VN')
}

function statusBadgeMeta(
  state: MonitorTelemetryData['connection_state'],
  liveState: string | null
) {
  if (state === 'disconnected') {
    return {
      label: 'Mất kết nối',
      cls: 'border-rose-200 bg-rose-50 text-rose-700',
    }
  }
  if (state === 'busy' || liveState === 'generating' || liveState === 'reading') {
    return {
      label: `Đang xử lý (${liveState ?? 'busy'})`,
      cls: 'border-sky-200 bg-sky-50 text-sky-700',
    }
  }
  if (state === 'ready') {
    return {
      label: 'Model Loaded · Idle',
      cls: 'border-emerald-200 bg-emerald-50 text-emerald-700',
    }
  }
  return {
    label: 'Dữ liệu cũ / Chưa rõ',
    cls: 'border-amber-200 bg-amber-50 text-amber-700',
  }
}

/**
 * Sparkline SVG nhẹ từ các mẫu thực trong phiên; bỏ qua khoảng trống `null` (không nối giả).
 */
function RealSparkline({
  values,
  stroke = '#0284c7',
  label,
}: {
  values: Array<number | null>
  stroke?: string
  label: string
}) {
  const ordered = [...values].reverse()
  const nums = ordered.filter((v): v is number => v !== null)
  if (nums.length < 2) {
    return (
      <div className='mt-2 flex h-7 items-center text-[11px] text-slate-400'>
        Chưa đủ mẫu thực ({nums.length}/2)
      </div>
    )
  }
  const min = Math.min(...nums)
  const max = Math.max(...nums)
  const span = max - min || 1
  const w = 160
  const h = 28

  const segments: string[] = []
  let currentPath = ''
  ordered.forEach((v, idx) => {
    if (v === null) {
      if (currentPath) {
        segments.push(currentPath)
        currentPath = ''
      }
      return
    }
    const x =
      ordered.length === 1 ? w / 2 : (idx / (ordered.length - 1)) * (w - 4) + 2
    const y = h - 3 - ((v - min) / span) * (h - 6)
    currentPath += currentPath ? ` L ${x.toFixed(1)} ${y.toFixed(1)}` : `M ${x.toFixed(1)} ${y.toFixed(1)}`
  })
  if (currentPath) segments.push(currentPath)

  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      className='mt-2 h-7 w-full'
      role='img'
      aria-label={label}
    >
      {segments.map((d, i) => (
        <path
          key={i}
          d={d}
          fill='none'
          stroke={stroke}
          strokeWidth='1.75'
          strokeLinecap='round'
          strokeLinejoin='round'
        />
      ))}
    </svg>
  )
}

export function AiopsMonitorPage() {
  const [data, setData] = useState<MonitorTelemetryData | null>(null)
  const [samples, setSamples] = useState<SamplePoint[]>([])
  const [loading, setLoading] = useState(true)
  const [errorCount, setErrorCount] = useState(0)
  const [showAllRequests, setShowAllRequests] = useState(false)
  const abortRef = useRef<AbortController | null>(null)
  const inFlightRef = useRef(false)

  const pollOnce = useCallback(async () => {
    if (inFlightRef.current) return
    inFlightRef.current = true
    abortRef.current?.abort()
    const ctrl = new AbortController()
    abortRef.current = ctrl

    try {
      const res = await adminApi.getMonitorTelemetry(ctrl.signal)
      if (ctrl.signal.aborted) return
      setData(res)
      setLoading(false)
      if (res.connection_state === 'disconnected') {
        setErrorCount((c) => c + 1)
      } else {
        setErrorCount(0)
        setSamples((prev) => {
          const next: SamplePoint = {
            at: new Date(res.checked_at).toLocaleTimeString('vi-VN'),
            liveState: res.live_state ?? res.connection_state,
            tokS: res.tok_s,
            gpu0VramMib: res.gpus[0]?.vram_used_mib ?? null,
            gpu0UtilPct: res.gpus[0]?.util_pct ?? null,
            ramUsedGib: res.ram_used_gib,
          }
          return [next, ...prev].slice(0, 20)
        })
      }
    } catch {
      if (!ctrl.signal.aborted) {
        setErrorCount((c) => c + 1)
        setLoading(false)
      }
    } finally {
      inFlightRef.current = false
    }
  }, [])

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | null = null
    let cancelled = false

    const schedule = () => {
      if (cancelled) return
      const delayMs = errorCount > 0 ? 10000 : 3000
      timer = setTimeout(async () => {
        if (!cancelled && document.visibilityState === 'visible') {
          await pollOnce()
        }
        schedule()
      }, delayMs)
    }

    if (document.visibilityState === 'visible') {
      void pollOnce()
    }
    schedule()

    const onVisibility = () => {
      if (document.visibilityState === 'visible') {
        void pollOnce()
      }
    }
    document.addEventListener('visibilitychange', onVisibility)

    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
      abortRef.current?.abort()
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [pollOnce, errorCount])

  const [providerContextTokens, setProviderContextTokens] = useState<
    number | null
  >(null)

  useEffect(() => {
    if (IS_ROUND_A_MOCK || !data?.model) return
    let active = true
    void fetchOpenCodeProviderContextLimit(opencodeClient, {
      modelID: data.model,
    }).then((val) => {
      if (active) setProviderContextTokens(val)
    })
    return () => {
      active = false
    }
  }, [data?.model])

  const effectiveContext = computeEffectiveContextLimit({
    providerContext: providerContextTokens,
    strataContext: data?.context_max_tokens ?? null,
  })

  const badge = statusBadgeMeta(
    data?.connection_state ?? 'stale',
    data?.live_state ?? null
  )
  const isDisconnected = data?.connection_state === 'disconnected'
  const isGenerating =
    data?.live_state === 'generating' || data?.live_state === 'reading'

  const progressPct =
    data?.generated_tokens !== null &&
    data?.generated_tokens !== undefined &&
    data?.live_max_tokens !== null &&
    data?.live_max_tokens !== undefined &&
    data.live_max_tokens > 0
      ? Math.min(100, Math.round((data.generated_tokens / data.live_max_tokens) * 100))
      : null

  const cacheHitRatio =
    data?.cache_reused_tokens !== null &&
    data?.cache_reused_tokens !== undefined &&
    data?.cumulative_prompt_tokens !== null &&
    data?.cumulative_prompt_tokens !== undefined &&
    data.cumulative_prompt_tokens > 0
      ? `${((data.cache_reused_tokens / data.cumulative_prompt_tokens) * 100).toFixed(1)}%`
      : 'Không có dữ liệu'

  const visibleRequests = showAllRequests
    ? data?.recent_requests ?? []
    : (data?.recent_requests ?? []).slice(0, 5)

  return (
    <>
      <Header fixed className='border-b border-slate-200 bg-white'>
        <div className='flex w-full min-w-0 items-center justify-between gap-2'>
          <div className='flex min-w-0 items-center gap-2'>
            <h1 className='shrink-0 text-sm font-semibold text-slate-900 sm:text-base'>
              Monitor AI
            </h1>
            <Badge variant='outline' className={`truncate text-xs ${badge.cls}`}>
              {badge.label}
            </Badge>
          </div>
          <div className='flex shrink-0 items-center gap-2'>
            <span className='hidden text-xs text-slate-500 sm:inline'>
              Kiểm tra: {fmtTime(data?.checked_at)}
            </span>
            <Button
              type='button'
              variant='outline'
              size='sm'
              className='h-8 gap-1.5 border-slate-200 text-xs'
              aria-label='Làm mới'
              onClick={() => void pollOnce()}
            >
              <RefreshCw className='size-3.5' />
              <span className='hidden sm:inline'>Làm mới</span>
            </Button>
          </div>
        </div>
      </Header>

      <Main
        fluid
        className='min-w-0 overflow-x-hidden bg-slate-50/70 p-4 md:p-6'
      >
        <div className='min-w-0 space-y-4'>
          {/* Hàng đầu: Trạng thái Model & Tiến trình Inference */}
          <div className='rounded-lg border border-slate-200 bg-white px-4 py-3 text-xs'>
            <div className='flex flex-wrap items-center justify-between gap-2 text-slate-600'>
              <div className='flex flex-wrap items-center gap-x-4 gap-y-1'>
                <span>
                  Nguồn:{' '}
                  <strong>{data?.source_label ?? 'strata_native_metrics'}</strong>
                </span>
                <span>
                  Mẫu nguồn: <strong>{fmtTime(data?.source_time)}</strong>
                </span>
                <span>
                  Phase: <strong>{fmtVal(data?.live_phase)}</strong>
                </span>
                <span>
                  Hàng đợi: <strong>{fmtVal(data?.queued_requests)}</strong>
                </span>
                <span>
                  Generated / Prompt / Reused:{' '}
                  <strong className='font-mono'>
                    {fmtVal(data?.generated_tokens)} /{' '}
                    {fmtVal(data?.live_prompt_tokens)} /{' '}
                    {fmtVal(data?.live_reused)}
                  </strong>
                </span>
                <span>
                  Elapsed: <strong>{fmtVal(data?.live_elapsed_s, 's')}</strong>
                </span>
              </div>
              <span className='text-slate-500'>
                Mode: <strong>{fmtVal(data?.mode)}</strong>
              </span>
            </div>
            {isGenerating && (
              <div className='mt-2.5'>
                {progressPct !== null ? (
                  <div className='space-y-1'>
                    <div className='flex justify-between text-[11px] text-slate-500'>
                      <span>Tiến độ sinh token</span>
                      <span className='font-mono'>
                        {data?.generated_tokens}/{data?.live_max_tokens} ({progressPct}%)
                      </span>
                    </div>
                    <div className='h-1.5 w-full overflow-hidden rounded-full bg-slate-100'>
                      <div
                        className='h-full bg-sky-500 transition-all'
                        style={{ width: `${progressPct}%` }}
                      />
                    </div>
                  </div>
                ) : (
                  <div className='h-1.5 w-full overflow-hidden rounded-full bg-slate-100'>
                    <div className='h-full w-1/3 animate-pulse rounded-full bg-sky-500' />
                  </div>
                )}
              </div>
            )}
          </div>

          {isDisconnected && (
            <div className='flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700'>
              <AlertTriangle className='size-4 shrink-0' />
              <span>
                Không thể lấy dữ liệu telemetry từ Strata/Core. Các chỉ số hiện
                tại không khả dụng (không hiển thị số cũ làm số hiện tại).
              </span>
            </div>
          )}

          {loading && !data ? (
            <div className='rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-500'>
              Đang tải dữ liệu Monitor AI...
            </div>
          ) : (
            <>
              {/* KPI Cards + Realtime Sparklines */}
              <div className='grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4'>
                <div className='rounded-lg border border-slate-200 bg-white p-4'>
                  <div className='flex items-center justify-between text-xs text-slate-500'>
                    <span>Model & Engine</span>
                    <Cpu className='size-4 text-sky-600' />
                  </div>
                  <div className='mt-2 truncate text-sm font-semibold text-slate-900'>
                    {fmtVal(data?.model)}
                  </div>
                  <div className='mt-1 text-xs text-slate-500'>
                    Ver: {fmtVal(data?.engine_version)} · KV:{' '}
                    {fmtVal(data?.kv_dtype)}
                  </div>
                  <div className='mt-1 text-xs text-slate-500'>
                    Context hiệu lực:{' '}
                    {fmtVal(effectiveContext.effectiveTokens, 'tok')}
                    {effectiveContext.isProviderCapped &&
                    effectiveContext.strataTokens !== null
                      ? ` (Strata ${effectiveContext.strataTokens.toLocaleString('vi-VN')} tok)`
                      : ''}{' '}
                    ·{' '}
                    {data?.parallel !== null && data?.parallel !== undefined
                      ? `--parallel ${data.parallel}`
                      : 'Parallel: Không có dữ liệu'}
                  </div>
                </div>

                <div className='rounded-lg border border-slate-200 bg-white p-4'>
                  <div className='flex items-center justify-between text-xs text-slate-500'>
                    <span>Tốc độ Inference (Live)</span>
                    <Gauge className='size-4 text-violet-600' />
                  </div>
                  <div className='mt-2 text-sm font-semibold text-slate-900'>
                    Current: {fmtVal(data?.tok_s, 'tok/s')}
                  </div>
                  <div className='mt-1 text-xs text-slate-500'>
                    Mean: {fmtVal(data?.tok_s_mean, 'tok/s')} · Prefill:{' '}
                    {fmtVal(data?.prefill_tok_s_mean, 'tok/s')}
                  </div>
                  <RealSparkline
                    values={samples.map((s) => s.tokS)}
                    stroke='#7c3aed'
                    label='Biểu đồ tốc độ tok/s thực trong phiên'
                  />
                </div>

                <div className='rounded-lg border border-slate-200 bg-white p-4'>
                  <div className='flex items-center justify-between text-xs text-slate-500'>
                    <span>MoE Experts & VRAM Engine</span>
                    <Layers className='size-4 text-emerald-600' />
                  </div>
                  <div className='mt-2 text-sm font-semibold text-slate-900'>
                    Experts: {fmtVal(data?.expert_slots)} /{' '}
                    {fmtVal(data?.experts_total)}
                  </div>
                  <div className='mt-1 text-xs text-slate-500'>
                    Expert Cache: {fmtVal(data?.expert_cache_mib, 'MiB')} · VRAM
                    Free: {fmtVal(data?.vram_free_mib, 'MiB')}
                  </div>
                  <RealSparkline
                    values={samples.map((s) => s.gpu0VramMib)}
                    stroke='#059669'
                    label='Biểu đồ VRAM GPU 0 thực trong phiên'
                  />
                </div>

                <div className='rounded-lg border border-slate-200 bg-white p-4'>
                  <div className='flex items-center justify-between text-xs text-slate-500'>
                    <span>CPU, RAM & Disk I/O</span>
                    <HardDrive className='size-4 text-amber-600' />
                  </div>
                  <div className='mt-2 text-sm font-semibold text-slate-900'>
                    RAM:{' '}
                    {data?.ram_used_gib !== null &&
                    data?.ram_total_gib !== null &&
                    data?.ram_used_gib !== undefined &&
                    data?.ram_total_gib !== undefined
                      ? `${data.ram_used_gib} / ${data.ram_total_gib} GiB`
                      : 'Không có dữ liệu'}
                  </div>
                  <div className='mt-1 text-xs text-slate-500'>
                    CPU: {fmtVal(data?.cpu_percent, '%')} · Disk R/W:{' '}
                    {fmtVal(data?.disk_read_mb)}/{fmtVal(data?.disk_write_mb)} MB
                  </div>
                  <RealSparkline
                    values={samples.map((s) => s.ramUsedGib)}
                    stroke='#d97706'
                    label='Biểu đồ RAM đã dùng thực trong phiên'
                  />
                </div>
              </div>

              {/* Trạng thái kết nối Strata, OpenCode & MCP */}
              <div className='rounded-lg border border-slate-200 bg-white p-4'>
                <div className='mb-2 flex items-center gap-2'>
                  <Plug className='size-4 text-slate-600' />
                  <h2 className='text-sm font-semibold text-slate-900'>
                    Kết nối Strata, OpenCode & MCP
                  </h2>
                </div>
                <div className='flex flex-wrap gap-2 text-xs'>
                  <Badge
                    variant='outline'
                    className={
                      data?.strata_ok
                        ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                        : 'border-rose-200 bg-rose-50 text-rose-700'
                    }
                  >
                    Strata (:8080): {data?.strata_ok ? 'Connected' : 'Error'}
                  </Badge>
                  <Badge
                    variant='outline'
                    className={
                      data?.opencode_serve_up
                        ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                        : 'border-rose-200 bg-rose-50 text-rose-700'
                    }
                  >
                    OpenCode Serve (:4096):{' '}
                    {data?.opencode_serve_up ? 'Connected' : 'Disconnected'}
                  </Badge>
                  {data?.mcp_servers && data.mcp_servers.length > 0 ? (
                    data.mcp_servers.map((m) => (
                      <Badge
                        key={m.name}
                        variant='outline'
                        className={
                          m.status === 'connected'
                            ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                            : m.status === 'error'
                              ? 'border-rose-200 bg-rose-50 text-rose-700'
                              : 'border-amber-200 bg-amber-50 text-amber-700'
                        }
                      >
                        MCP {m.name}: {m.status}
                        {m.tool_count !== null ? ` (${m.tool_count} tools)` : ''}
                      </Badge>
                    ))
                  ) : (
                    <Badge
                      variant='outline'
                      className='border-slate-200 bg-slate-50 text-slate-600'
                    >
                      MCP: Không có dữ liệu từ Core
                    </Badge>
                  )}
                </div>
              </div>

              {/* Conversation Cache & Context Fill */}
              <div className='rounded-lg border border-slate-200 bg-white p-4'>
                <div className='mb-2 flex flex-wrap items-center justify-between gap-2'>
                  <div className='flex items-center gap-2'>
                    <Database className='size-4 text-sky-600' />
                    <h2 className='text-sm font-semibold text-slate-900'>
                      Conversation Cache & Tích lũy
                    </h2>
                  </div>
                  <span className='text-xs text-slate-500'>
                    Bộ đếm tích lũy từ lúc Strata khởi động (không phải delta)
                  </span>
                </div>
                <div className='grid grid-cols-1 gap-2 text-xs text-slate-700 sm:grid-cols-2 lg:grid-cols-4'>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>Cache Bytes / Budget</div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {fmtMiBFromBytes(data?.cache_bytes)} /{' '}
                      {fmtVal(data?.cache_budget_mib, 'MiB')}
                    </div>
                  </div>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>Parked / Slots</div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {fmtVal(data?.cache_parked)} / {fmtVal(data?.cache_slots)}
                    </div>
                  </div>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>
                      Parks / Restores / Evictions (tích lũy)
                    </div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {fmtVal(data?.cache_parks)} / {fmtVal(data?.cache_restores)}{' '}
                      / {fmtVal(data?.cache_evictions)}
                    </div>
                  </div>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>
                      Reused Ratio (tích lũy)
                    </div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {cacheHitRatio} ({fmtVal(data?.cache_reused_tokens)} /{' '}
                      {fmtVal(data?.cumulative_prompt_tokens)})
                    </div>
                  </div>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>Last Switch / Event</div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {fmtVal(data?.cache_last_event)} ·{' '}
                      {fmtVal(data?.cache_last_tokens, 'tok')} (
                      {fmtTime(data?.cache_last_at)})
                    </div>
                  </div>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>
                      Last Request Reused / Prompt
                    </div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {fmtVal(data?.cache_last_reused)} /{' '}
                      {fmtVal(data?.cache_last_prompt)}
                    </div>
                  </div>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>
                      Req Reused / Total (tích lũy)
                    </div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {fmtVal(data?.cache_requests_reused)} /{' '}
                      {fmtVal(data?.cache_requests)}
                    </div>
                  </div>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>
                      Output Tokens (tích lũy)
                    </div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {fmtVal(data?.cumulative_output_tokens)}
                    </div>
                  </div>
                </div>
              </div>

              {/* Phần cứng GPU */}
              <div className='rounded-lg border border-slate-200 bg-white'>
                <div className='flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3'>
                  <div className='flex items-center gap-2'>
                    <Server className='size-4 text-slate-600' />
                    <h2 className='text-sm font-semibold text-slate-900'>
                      Phần cứng GPU (Theo phân bổ Strata thực tế)
                    </h2>
                  </div>
                  <span className='text-xs text-slate-500'>
                    Ngưỡng cảnh báo nhiệt độ GPU:{' '}
                    {data?.gpus?.some((g) => g.temp_warn_c !== null)
                      ? data.gpus
                          .map((g) =>
                            g.temp_warn_c !== null
                              ? `GPU ${g.index}: ≥ ${g.temp_warn_c}°C`
                              : null
                          )
                          .filter(Boolean)
                          .join(' · ')
                      : '≥ 83°C'}
                  </span>
                </div>

                {data?.gpus && data.gpus.length > 0 ? (
                  <div className='divide-y divide-slate-100'>
                    {data.gpus.map((gpu) => {
                      const warnThresh = gpu.temp_warn_c ?? 83
                      const highTemp =
                        gpu.temp_c !== null && gpu.temp_c >= warnThresh
                      const badgeTone =
                        gpu.role === 'main' ||
                        gpu.placement_label.includes('Strata Inference')
                          ? 'border-emerald-200 bg-emerald-50 text-[11px] text-emerald-700'
                          : gpu.role === 'helper'
                            ? 'border-sky-200 bg-sky-50 text-[11px] text-sky-700'
                            : 'border-slate-200 bg-slate-100 text-[11px] text-slate-600'
                      return (
                        <div
                          key={gpu.index}
                          className='flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs'
                        >
                          <div className='flex flex-wrap items-center gap-2'>
                            <Badge variant='outline' className='font-mono'>
                              GPU {gpu.index}
                            </Badge>
                            <span className='font-medium text-slate-900'>
                              {gpu.name}
                            </span>
                            <Badge variant='outline' className={badgeTone}>
                              {gpu.placement_label}
                            </Badge>
                            {highTemp && (
                              <Badge
                                variant='outline'
                                className='border-rose-200 bg-rose-50 text-[11px] text-rose-700'
                              >
                                Cảnh báo nhiệt ≥ {warnThresh}°C
                              </Badge>
                            )}
                          </div>
                          <div className='flex flex-wrap gap-4 font-mono text-slate-700'>
                            <span>
                              VRAM:{' '}
                              {gpu.vram_used_mib !== null &&
                              gpu.vram_total_mib !== null
                                ? `${gpu.vram_used_mib}/${gpu.vram_total_mib} MiB (Free: ${fmtVal(gpu.vram_free_mib, 'MiB')})`
                                : 'Không có dữ liệu'}
                            </span>
                            <span className={highTemp ? 'font-bold text-rose-600' : ''}>
                              Temp: {fmtVal(gpu.temp_c, '°C')}
                              {gpu.temp_warn_c !== null ? ` / ${gpu.temp_warn_c}°C` : ''}
                            </span>
                            <span>Load: {fmtVal(gpu.util_pct, '%')}</span>
                            <span>
                              Power:{' '}
                              {gpu.power_w !== null
                                ? `${gpu.power_w}${gpu.power_limit_w !== null ? `/${gpu.power_limit_w}` : ''} W`
                                : 'Không có dữ liệu'}
                            </span>
                            <span>
                              PCIe: {fmtVal(gpu.pcie_info)}
                              {gpu.pcie_rx_mb !== null &&
                              gpu.pcie_tx_mb !== null
                                ? ` (RX ${gpu.pcie_rx_mb.toFixed(2)} / TX ${gpu.pcie_tx_mb.toFixed(2)} MB)`
                                : ''}
                            </span>
                          </div>
                        </div>
                      )
                    })}
                  </div>
                ) : (
                  <div className='p-4 text-xs text-slate-500'>
                    Không có dữ liệu GPU.
                  </div>
                )}
              </div>

              {/* Recent Requests */}
              {data?.recent_requests && data.recent_requests.length > 0 && (
                <div className='overflow-hidden rounded-lg border border-slate-200 bg-white'>
                  <div className='flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3'>
                    <div className='flex items-center gap-2'>
                      <Activity className='size-4 text-slate-600' />
                      <h2 className='text-sm font-semibold text-slate-900'>
                        Recent Requests từ Strata ({data.recent_requests.length} bản ghi native)
                      </h2>
                    </div>
                    <div className='flex items-center gap-2'>
                      <span className='text-xs text-slate-500'>
                        First Engine Token (s) không phải end-to-end TTFT
                      </span>
                      {data.recent_requests.length > 5 && (
                        <Button
                          type='button'
                          variant='outline'
                          size='sm'
                          className='h-7 border-slate-200 text-xs'
                          onClick={() => setShowAllRequests((v) => !v)}
                        >
                          {showAllRequests
                            ? 'Thu gọn (5)'
                            : `Mở rộng (${data.recent_requests.length})`}
                        </Button>
                      )}
                    </div>
                  </div>
                  <div className='max-h-72 w-full overflow-auto'>
                    <table className='w-full text-left text-xs'>
                      <thead className='border-b border-slate-100 bg-slate-50 text-slate-500'>
                        <tr>
                          <th className='px-3 py-2 font-medium'>Thời gian</th>
                          <th className='px-3 py-2 font-medium'>ID / Trạng thái</th>
                          <th className='px-3 py-2 font-medium'>Prompt (Read/Total)</th>
                          <th className='px-3 py-2 font-medium'>Reused</th>
                          <th className='px-3 py-2 font-medium'>Output</th>
                          <th className='px-3 py-2 font-medium'>Decode</th>
                          <th className='px-3 py-2 font-medium'>VRAM/Expert Hit</th>
                          <th className='px-3 py-2 font-medium'>First Engine Tok</th>
                          <th className='px-3 py-2 font-medium'>Duration</th>
                        </tr>
                      </thead>
                      <tbody className='divide-y divide-slate-100 font-mono'>
                        {visibleRequests.map((req) => (
                          <tr key={req.id}>
                            <td className='px-3 py-2 text-slate-600'>
                              {fmtTime(req.time_iso)}
                            </td>
                            <td className='px-3 py-2 text-slate-700'>
                              {req.id} · {fmtVal(req.finish)}
                            </td>
                            <td className='px-3 py-2'>
                              {req.prompt_read !== null || req.prompt_total !== null
                                ? `${fmtVal(req.prompt_read)}/${fmtVal(req.prompt_total)}`
                                : fmtVal(req.prompt_tokens)}
                            </td>
                            <td className='px-3 py-2'>{fmtVal(req.reused)}</td>
                            <td className='px-3 py-2'>
                              {fmtVal(req.output_tokens)}
                            </td>
                            <td className='px-3 py-2'>
                              {fmtVal(req.decode_tok_s, 'tok/s')}
                            </td>
                            <td className='px-3 py-2'>
                              {req.hit_rate !== null
                                ? `${(req.hit_rate * 100).toFixed(1)}%`
                                : 'Không có dữ liệu'}
                            </td>
                            <td className='px-3 py-2'>
                              {fmtVal(req.first_engine_token_s, 's')}
                            </td>
                            <td className='px-3 py-2'>
                              {fmtVal(req.duration_s, 's')}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Chi tiết mẫu đo phiên (thu gọn mặc định) */}
              <details className='overflow-hidden rounded-lg border border-slate-200 bg-white'>
                <summary className='cursor-pointer select-none px-4 py-3 text-xs font-medium text-slate-700 hover:bg-slate-50'>
                  Chi tiết mẫu đo thực trong phiên ({samples.length} mẫu)
                </summary>
                {samples.length === 0 ? (
                  <div className='border-t border-slate-100 p-4 text-xs text-slate-500'>
                    Chưa có mẫu nào trong phiên này.
                  </div>
                ) : (
                  <div className='max-h-60 w-full overflow-auto border-t border-slate-100'>
                    <table className='w-full text-left text-xs'>
                      <thead className='border-b border-slate-100 bg-slate-50 text-slate-500'>
                        <tr>
                          <th className='px-4 py-2 font-medium'>Thời điểm</th>
                          <th className='px-4 py-2 font-medium'>Live State</th>
                          <th className='px-4 py-2 font-medium'>Current tok/s</th>
                          <th className='px-4 py-2 font-medium'>GPU 0 VRAM</th>
                          <th className='px-4 py-2 font-medium'>RAM đã dùng</th>
                        </tr>
                      </thead>
                      <tbody className='divide-y divide-slate-100 font-mono'>
                        {samples.map((s, idx) => (
                          <tr key={`${s.at}-${idx}`}>
                            <td className='px-4 py-2 text-slate-700'>{s.at}</td>
                            <td className='px-4 py-2'>{fmtVal(s.liveState)}</td>
                            <td className='px-4 py-2'>
                              {fmtVal(s.tokS, 'tok/s')}
                            </td>
                            <td className='px-4 py-2'>
                              {fmtVal(s.gpu0VramMib, 'MiB')}
                            </td>
                            <td className='px-4 py-2'>
                              {fmtVal(s.ramUsedGib, 'GiB')}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </details>
            </>
          )}
        </div>
      </Main>
    </>
  )
}
