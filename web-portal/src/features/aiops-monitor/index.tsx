import { useCallback, useEffect, useRef, useState } from 'react'
import { Activity, Cpu, Gauge, HardDrive, RefreshCw, Server } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { adminApi, type MonitorTelemetryData } from '@/lib/admin-api'

interface SamplePoint {
  at: string
  ramUsedGib: number | null
  gpu0VramMib: number | null
  gpu0UtilPct: number | null
  state: MonitorTelemetryData['connection_state']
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

function statusBadgeMeta(state: MonitorTelemetryData['connection_state']) {
  switch (state) {
    case 'ready':
      return {
        label: 'Model Loaded · Sẵn sàng',
        cls: 'border-emerald-200 bg-emerald-50 text-emerald-700',
      }
    case 'busy':
      return {
        label: 'Đang xử lý (Busy)',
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
      }
      setSamples((prev) => {
        const next: SamplePoint = {
          at: new Date(res.checked_at).toLocaleTimeString('vi-VN'),
          ramUsedGib: res.ram_used_gib,
          gpu0VramMib: res.gpus[0]?.vram_used_mib ?? null,
          gpu0UtilPct: res.gpus[0]?.util_pct ?? null,
          state: res.connection_state,
        }
        return [next, ...prev].slice(0, 15)
      })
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

      <Main fluid className='min-w-0 overflow-x-hidden bg-slate-50/70 p-4 md:p-6'>
        <div className='min-w-0 space-y-4'>
          <div className='flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600'>
            <span>
              Nguồn: <strong>{data?.source_label ?? 'Strata native / :18000'}</strong>
            </span>
            <span>
              Chế độ: <strong>{data?.mode ?? 'Không có dữ liệu'}</strong> ·
              OpenCode Serve (:4096):{' '}
              <strong>
                {data?.opencode_serve_up === true
                  ? 'Hoạt động'
                  : data?.opencode_serve_up === false
                    ? 'Ngắt kết nối'
                    : 'Không có dữ liệu'}
              </strong>
            </span>
          </div>

          {loading && !data ? (
            <div className='rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-500'>
              Đang tải dữ liệu Monitor AI...
            </div>
          ) : (
            <>
              <div className='grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4'>
                <div className='rounded-lg border border-slate-200 bg-white p-4'>
                  <div className='flex items-center justify-between text-xs text-slate-500'>
                    <span>Model & Parallel</span>
                    <Cpu className='size-4 text-sky-600' />
                  </div>
                  <div className='mt-2 truncate text-sm font-semibold text-slate-900'>
                    {fmtVal(data?.model)}
                  </div>
                  <div className='mt-1 text-xs text-slate-500'>
                    Parallel:{' '}
                    {data?.parallel !== null && data?.parallel !== undefined
                      ? `--parallel ${data.parallel}`
                      : 'Không có dữ liệu'}
                  </div>
                </div>

                <div className='rounded-lg border border-slate-200 bg-white p-4'>
                  <div className='flex items-center justify-between text-xs text-slate-500'>
                    <span>Hàng đợi & Active</span>
                    <Activity className='size-4 text-emerald-600' />
                  </div>
                  <div className='mt-2 text-sm font-semibold text-slate-900'>
                    Active: {fmtVal(data?.active_requests)} · Queue:{' '}
                    {fmtVal(data?.queued_requests)}
                  </div>
                  <div className='mt-1 text-xs text-slate-500'>
                    Tích lũy: {fmtVal(data?.cumulative_requests, 'req')} (không phải delta)
                  </div>
                </div>

                <div className='rounded-lg border border-slate-200 bg-white p-4'>
                  <div className='flex items-center justify-between text-xs text-slate-500'>
                    <span>Tốc độ & TTFT</span>
                    <Gauge className='size-4 text-violet-600' />
                  </div>
                  <div className='mt-2 text-sm font-semibold text-slate-900'>
                    Decode: {fmtVal(data?.decode_tok_s, 'tok/s')}
                  </div>
                  <div className='mt-1 text-xs text-slate-500'>
                    Prefill: {fmtVal(data?.prefill_tok_s, 'tok/s')} · TTFT:{' '}
                    {fmtVal(data?.ttft_ms, 'ms')}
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
                    CPU: {fmtVal(data?.cpu_percent, '%')} · Context:{' '}
                    {fmtVal(data?.context_used_tokens, 'tok')}
                  </div>
                </div>
              </div>

              <div className='rounded-lg border border-slate-200 bg-white'>
                <div className='flex items-center justify-between border-b border-slate-200 px-4 py-3'>
                  <div className='flex items-center gap-2'>
                    <Server className='size-4 text-slate-600' />
                    <h2 className='text-sm font-semibold text-slate-900'>
                      Phần cứng GPU (Thực tế từ máy chủ)
                    </h2>
                  </div>
                  <span className='text-xs text-slate-500'>
                    Lưu ý: GPU hiện diện vật lý (như P5000 OFF) không đồng nghĩa đang được inference sử dụng
                  </span>
                </div>

                {data?.gpus && data.gpus.length > 0 ? (
                  <div className='divide-y divide-slate-100'>
                    {data.gpus.map((gpu) => {
                      const isP5000Idle =
                        gpu.name.toLowerCase().includes('p5000') &&
                        (gpu.vram_used_mib ?? 0) < 100
                      return (
                        <div
                          key={gpu.index}
                          className='flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs'
                        >
                          <div className='flex items-center gap-2'>
                            <Badge variant='outline' className='font-mono'>
                              GPU {gpu.index}
                            </Badge>
                            <span className='font-medium text-slate-900'>
                              {gpu.name}
                            </span>
                            {isP5000Idle && (
                              <Badge
                                variant='outline'
                                className='border-slate-200 bg-slate-100 text-[11px] text-slate-600'
                              >
                                P5000 OFF (Không dùng inference)
                              </Badge>
                            )}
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
                            <span>Power: {fmtVal(gpu.power_w, 'W')}</span>
                            <span>PCIe: {fmtVal(gpu.pcie_info)}</span>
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
                          <th className='px-4 py-2 font-medium'>Trạng thái</th>
                          <th className='px-4 py-2 font-medium'>GPU 0 VRAM</th>
                          <th className='px-4 py-2 font-medium'>GPU 0 Util</th>
                          <th className='px-4 py-2 font-medium'>RAM đã dùng</th>
                        </tr>
                      </thead>
                      <tbody className='divide-y divide-slate-100 font-mono'>
                        {samples.map((s, idx) => (
                          <tr key={`${s.at}-${idx}`}>
                            <td className='px-4 py-2 text-slate-700'>{s.at}</td>
                            <td className='px-4 py-2'>{s.state}</td>
                            <td className='px-4 py-2'>
                              {fmtVal(s.gpu0VramMib, 'MiB')}
                            </td>
                            <td className='px-4 py-2'>
                              {fmtVal(s.gpu0UtilPct, '%')}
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
