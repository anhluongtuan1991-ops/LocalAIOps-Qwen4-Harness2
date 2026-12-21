import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  Cpu,
  Database,
  Gauge,
  HardDrive,
  RefreshCw,
  Server,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { adminApi, type MonitorTelemetryData } from '@/lib/admin-api'

interface SamplePoint {
  at: string
  liveState: string | null
  tokS: number | null
  gpu0VramMib: number | null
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

function fmtGiBFromBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined) return 'Không có dữ liệu'
  return `${(bytes / 1024 ** 3).toFixed(2)} GiB`
}

function statusBadgeMeta(state: MonitorTelemetryData['connection_state']) {
  switch (state) {
    case 'ready':
      return {
        label: 'Model Loaded · Sẵn sàng',
        cls: 'border-emerald-200 bg-emerald-50 text-emerald-700',
      }
    case 'busy':
      return {
        label: 'Đang xử lý (Generating/Busy)',
        cls: 'border-sky-200 bg-sky-50 text-sky-700',
      }
    case 'disconnected':
      return {
        label: 'Mất kết nối',
        cls: 'border-rose-200 bg-rose-50 text-rose-700',
      }
    default:
      return {
        label: 'Dữ liệu cũ / Chưa rõ',
        cls: 'border-amber-200 bg-amber-50 text-amber-700',
      }
  }
}

export function AiopsMonitorPage() {
  const [data, setData] = useState<MonitorTelemetryData | null>(null)
  const [samples, setSamples] = useState<SamplePoint[]>([])
  const [loading, setLoading] = useState(true)
  const [errorCount, setErrorCount] = useState(0)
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
            ramUsedGib: res.ram_used_gib,
          }
          return [next, ...prev].slice(0, 15)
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

  const badge = statusBadgeMeta(data?.connection_state ?? 'stale')
  const isDisconnected = data?.connection_state === 'disconnected'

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
              Kiểm tra:{' '}
              {data
                ? new Date(data.checked_at).toLocaleTimeString('vi-VN')
                : '—'}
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
          <div className='flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600'>
            <span>
              Nguồn:{' '}
              <strong>{data?.source_label ?? 'strata_native_metrics'}</strong>
              {data?.source_time && (
                <span className='ml-2 text-slate-400'>
                  (mẫu nguồn:{' '}
                  {new Date(data.source_time).toLocaleTimeString('vi-VN')})
                </span>
              )}
            </span>
            <span>
              Chế độ: <strong>{fmtVal(data?.mode)}</strong> · OpenCode Serve
              (:4096):{' '}
              <strong>
                {data?.opencode_serve_up === true
                  ? 'Hoạt động'
                  : data?.opencode_serve_up === false
                    ? 'Ngắt kết nối'
                    : 'Không có dữ liệu'}
              </strong>
            </span>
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
              <div className='grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4'>
                <div className='rounded-lg border border-slate-200 bg-white p-4'>
                  <div className='flex items-center justify-between text-xs text-slate-500'>
                    <span>Model & Context</span>
                    <Cpu className='size-4 text-sky-600' />
                  </div>
                  <div className='mt-2 truncate text-sm font-semibold text-slate-900'>
                    {fmtVal(data?.model)}
                  </div>
                  <div className='mt-1 text-xs text-slate-500'>
                    Max Context:{' '}
                    {fmtVal(data?.context_max_tokens, 'tok')} · KV:{' '}
                    {fmtVal(data?.kv_dtype)}
                  </div>
                </div>

                <div className='rounded-lg border border-slate-200 bg-white p-4'>
                  <div className='flex items-center justify-between text-xs text-slate-500'>
                    <span>Trạng thái & Hàng đợi</span>
                    <Activity className='size-4 text-emerald-600' />
                  </div>
                  <div className='mt-2 text-sm font-semibold text-slate-900'>
                    State: {fmtVal(data?.live_state)} · Queue:{' '}
                    {fmtVal(data?.queued_requests)}
                  </div>
                  <div className='mt-1 text-xs text-slate-500'>
                    Tổng tích lũy: {fmtVal(data?.cumulative_requests, 'req')} (không phải delta)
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
                    Mean: {fmtVal(data?.tok_s_mean, 'tok/s')} · Prefill mean:{' '}
                    {fmtVal(data?.prefill_tok_s_mean, 'tok/s')}
                  </div>
                </div>

                <div className='rounded-lg border border-slate-200 bg-white p-4'>
                  <div className='flex items-center justify-between text-xs text-slate-500'>
                    <span>CPU & RAM Máy chủ</span>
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
                    CPU: {fmtVal(data?.cpu_percent, '%')} · Parallel:{' '}
                    {data?.parallel !== null && data?.parallel !== undefined
                      ? `--parallel ${data.parallel}`
                      : 'Không có dữ liệu'}
                  </div>
                </div>
              </div>

              <div className='rounded-lg border border-slate-200 bg-white p-4'>
                <div className='mb-2 flex flex-wrap items-center justify-between gap-2'>
                  <div className='flex items-center gap-2'>
                    <Database className='size-4 text-sky-600' />
                    <h2 className='text-sm font-semibold text-slate-900'>
                      Conversation Cache & Tích lũy
                    </h2>
                  </div>
                  <span className='text-xs text-slate-500'>
                    Bộ đếm tích lũy từ khi Strata khởi động (không phải delta)
                  </span>
                </div>
                <div className='grid grid-cols-1 gap-2 text-xs text-slate-700 sm:grid-cols-3 lg:grid-cols-6'>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>Cache Bytes / Budget</div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {fmtGiBFromBytes(data?.cache_bytes)} /{' '}
                      {fmtVal(data?.cache_budget_mib, 'MiB')}
                    </div>
                  </div>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>Slots / Parked</div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {fmtVal(data?.cache_slots)} / {fmtVal(data?.cache_parked)}
                    </div>
                  </div>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>Evictions (tích lũy)</div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {fmtVal(data?.cache_evictions)}
                    </div>
                  </div>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>Req Reused / Total</div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {fmtVal(data?.cache_requests_reused)} /{' '}
                      {fmtVal(data?.cache_requests)}
                    </div>
                  </div>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>Prompt / Reused (tích lũy)</div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {fmtVal(data?.cumulative_prompt_tokens)} /{' '}
                      {fmtVal(data?.cache_reused_tokens)}
                    </div>
                  </div>
                  <div className='rounded border border-slate-100 bg-slate-50/70 px-3 py-2'>
                    <div className='text-slate-500'>Output Tokens (tích lũy)</div>
                    <div className='mt-0.5 font-mono font-medium'>
                      {fmtVal(data?.cumulative_output_tokens)}
                    </div>
                  </div>
                </div>
              </div>

              <div className='rounded-lg border border-slate-200 bg-white'>
                <div className='flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3'>
                  <div className='flex items-center gap-2'>
                    <Server className='size-4 text-slate-600' />
                    <h2 className='text-sm font-semibold text-slate-900'>
                      Phần cứng GPU (Theo phân bổ Strata thực tế)
                    </h2>
                  </div>
                  <span className='text-xs text-slate-500'>
                    Chỉ gán Power/PCIe cho đúng GPU được Strata sử dụng
                  </span>
                </div>

                {data?.gpus && data.gpus.length > 0 ? (
                  <div className='divide-y divide-slate-100'>
                    {data.gpus.map((gpu) => (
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
                          <Badge
                            variant='outline'
                            className={
                              gpu.placement_label === 'Strata Inference GPU'
                                ? 'border-emerald-200 bg-emerald-50 text-[11px] text-emerald-700'
                                : 'border-slate-200 bg-slate-100 text-[11px] text-slate-600'
                            }
                          >
                            {gpu.placement_label}
                          </Badge>
                        </div>
                        <div className='flex flex-wrap gap-4 font-mono text-slate-700'>
                          <span>
                            VRAM:{' '}
                            {gpu.vram_used_mib !== null &&
                            gpu.vram_total_mib !== null
                              ? `${gpu.vram_used_mib}/${gpu.vram_total_mib} MiB`
                              : 'Không có dữ liệu'}
                          </span>
                          <span>Nhiệt độ: {fmtVal(gpu.temp_c, '°C')}</span>
                          <span>Util: {fmtVal(gpu.util_pct, '%')}</span>
                          <span>
                            Power:{' '}
                            {gpu.power_w !== null
                              ? `${gpu.power_w}${gpu.power_limit_w !== null ? `/${gpu.power_limit_w}` : ''} W`
                              : 'Không có dữ liệu'}
                          </span>
                          <span>PCIe: {fmtVal(gpu.pcie_info)}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className='p-4 text-xs text-slate-500'>
                    Không có dữ liệu GPU.
                  </div>
                )}
              </div>

              {data?.recent_requests && data.recent_requests.length > 0 && (
                <div className='overflow-hidden rounded-lg border border-slate-200 bg-white'>
                  <div className='flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3'>
                    <h2 className='text-sm font-semibold text-slate-900'>
                      Request gần nhất từ Strata ({data.recent_requests.length})
                    </h2>
                    <span className='text-xs text-slate-500'>
                      First Engine Token (s) là thời gian engine, không phải end-to-end TTFT
                    </span>
                  </div>
                  <div className='max-h-60 w-full overflow-auto'>
                    <table className='w-full text-left text-xs'>
                      <thead className='border-b border-slate-100 bg-slate-50 text-slate-500'>
                        <tr>
                          <th className='px-4 py-2 font-medium'>ID</th>
                          <th className='px-4 py-2 font-medium'>Prompt / Out</th>
                          <th className='px-4 py-2 font-medium'>Decode tok/s</th>
                          <th className='px-4 py-2 font-medium'>First Engine Token</th>
                          <th className='px-4 py-2 font-medium'>Cache Hit</th>
                          <th className='px-4 py-2 font-medium'>Duration</th>
                        </tr>
                      </thead>
                      <tbody className='divide-y divide-slate-100 font-mono'>
                        {data.recent_requests.map((req) => (
                          <tr key={req.id}>
                            <td className='px-4 py-2 text-slate-700'>
                              {req.id}
                            </td>
                            <td className='px-4 py-2'>
                              {fmtVal(req.prompt_tokens)} /{' '}
                              {fmtVal(req.output_tokens)}
                            </td>
                            <td className='px-4 py-2'>
                              {fmtVal(req.decode_tok_s, 'tok/s')}
                            </td>
                            <td className='px-4 py-2'>
                              {fmtVal(req.first_engine_token_s, 's')}
                            </td>
                            <td className='px-4 py-2'>
                              {req.hit_rate !== null
                                ? `${(req.hit_rate * 100).toFixed(1)}%`
                                : 'Không có dữ liệu'}
                            </td>
                            <td className='px-4 py-2'>
                              {fmtVal(req.duration_s, 's')}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              <div className='overflow-hidden rounded-lg border border-slate-200 bg-white'>
                <div className='flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3'>
                  <h2 className='text-sm font-semibold text-slate-900'>
                    Mẫu đo thực trong phiên ({samples.length} mẫu)
                  </h2>
                  <span className='text-xs text-slate-500'>
                    Chỉ lưu mẫu thực vừa đọc trong trình duyệt (không giả lập dữ liệu lịch sử)
                  </span>
                </div>
                {samples.length === 0 ? (
                  <div className='p-4 text-xs text-slate-500'>
                    Chưa có mẫu nào trong phiên này.
                  </div>
                ) : (
                  <div className='max-h-60 w-full overflow-auto'>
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
              </div>
            </>
          )}
        </div>
      </Main>
    </>
  )
}
