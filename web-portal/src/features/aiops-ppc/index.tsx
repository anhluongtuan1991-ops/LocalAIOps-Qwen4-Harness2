import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { BookOpen, Cpu, FileCode2, FolderOpen, Layers } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { adminApi } from '@/lib/admin-api'
import type { ExperienceEntry } from '@/mocks/admin-fixtures'

function PpcModeBadge({ mode }: { mode: ExperienceEntry['mode'] }) {
  const cls =
    mode === 'SEQ'
      ? 'border-sky-200 bg-sky-50 text-sky-700'
      : mode === 'AGG'
        ? 'border-violet-200 bg-violet-50 text-violet-700'
        : 'border-teal-200 bg-teal-50 text-teal-700'
  return (
    <Badge variant='outline' className={`text-[11px] font-medium ${cls}`}>
      {mode}
    </Badge>
  )
}

export function AiopsPpcPage() {
  const [modeFilter, setModeFilter] = useState<
    'ALL' | 'SEQ' | 'AGG' | 'Selector'
  >('ALL')

  const { data, isLoading } = useQuery({
    queryKey: ['admin-harness'],
    queryFn: () => adminApi.getHarnessState(),
  })

  const filteredExp = (data?.experiences ?? []).filter(
    (e) => modeFilter === 'ALL' || e.mode === modeFilter
  )

  const engineMode = data?.ppc_state.mode ?? 'IDLE'

  return (
    <>
      <Header fixed className='border-b border-slate-200 bg-white'>
        <div className='flex w-full items-center justify-between gap-2'>
          <h1 className='text-sm font-semibold text-slate-900 sm:text-base'>
            Tối ưu Harness (PPC)
          </h1>
          <Badge
            variant='outline'
            className='border-slate-200 bg-slate-50 text-xs text-slate-700'
          >
            Harness² {data?.harness_files_count ?? 39}/39 tệp
          </Badge>
        </div>
      </Header>

      <Main fluid className='space-y-4 bg-slate-50'>
        {/* 3 thẻ chỉ số gọn nhẹ */}
        <div className='grid grid-cols-1 gap-3 md:grid-cols-3'>
          <div className='flex items-center justify-between rounded-lg border border-slate-200 bg-white px-4 py-3'>
            <div className='flex items-center gap-3'>
              <div className='flex size-8 items-center justify-center rounded-md bg-sky-50 text-sky-600'>
                <Cpu className='size-4' />
              </div>
              <div>
                <div className='text-xs text-slate-500'>Chế độ PPC</div>
                <div className='text-sm font-semibold text-slate-900'>
                  SEQ / AGG Pipeline
                </div>
              </div>
            </div>
            <Badge
              variant='outline'
              className={
                engineMode === 'IDLE'
                  ? 'border-amber-200 bg-amber-50 font-mono text-[11px] text-amber-700'
                  : 'border-emerald-200 bg-emerald-50 font-mono text-[11px] text-emerald-700'
              }
            >
              {engineMode}
            </Badge>
          </div>

          <div className='flex items-center gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3'>
            <div className='flex size-8 shrink-0 items-center justify-center rounded-md bg-violet-50 text-violet-600'>
              <Layers className='size-4' />
            </div>
            <div className='min-w-0'>
              <div className='text-xs text-slate-500'>Chiến lược Selector</div>
              <div className='truncate text-xs font-medium text-slate-800'>
                {data?.ppc_state.selector_strategy ?? '—'}
              </div>
            </div>
          </div>

          <div className='flex items-center gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3'>
            <div className='flex size-8 shrink-0 items-center justify-center rounded-md bg-teal-50 text-teal-600'>
              <FileCode2 className='size-4' />
            </div>
            <div>
              <div className='text-xs text-slate-500'>Kiểm kê tệp</div>
              <div className='text-xs font-medium text-slate-800'>
                <strong>{data?.harness_files_count ?? 39}</strong> upstream ·{' '}
                <strong>{data?.workspace_files.length ?? 0}</strong> workspace
              </div>
            </div>
          </div>
        </div>

        <Tabs defaultValue='library' className='w-full'>
          <TabsList className='h-auto w-fit flex-wrap justify-start'>
            <TabsTrigger value='library'>
              Experience Library ({data?.experiences.length ?? 0})
            </TabsTrigger>
            <TabsTrigger value='harness'>Tệp Harness</TabsTrigger>
          </TabsList>

          <TabsContent value='library' className='mt-4 space-y-3'>
            <div className='flex flex-wrap gap-1.5'>
              {(['ALL', 'SEQ', 'AGG', 'Selector'] as const).map((m) => (
                <button
                  key={m}
                  type='button'
                  onClick={() => setModeFilter(m)}
                  className={`rounded-md border px-3 py-1 text-xs font-medium transition-colors ${
                    modeFilter === m
                      ? 'border-slate-900 bg-slate-900 text-white'
                      : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  {m === 'ALL' ? 'Tất cả' : m}
                </button>
              ))}
            </div>

            {isLoading ? (
              <div className='rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500'>
                Đang tải dữ liệu Experience Library...
              </div>
            ) : (
              <div className='divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white'>
                {filteredExp.map((exp) => (
                  <div
                    key={exp.id}
                    className='flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between'
                  >
                    <div className='min-w-0 flex-1 space-y-1'>
                      <div className='flex flex-wrap items-center gap-2'>
                        <BookOpen className='size-4 shrink-0 text-slate-400' />
                        <span className='text-sm font-medium text-slate-900'>
                          {exp.title}
                        </span>
                      </div>
                      <p className='text-xs text-slate-600'>{exp.summary}</p>
                      <div className='text-[11px] text-slate-500'>
                        Nhóm: {exp.category} · Phiên nguồn:{' '}
                        <span className='font-mono'>{exp.source_session}</span>
                      </div>
                    </div>
                    <div className='flex shrink-0 items-center gap-1.5'>
                      <PpcModeBadge mode={exp.mode} />
                      <Badge
                        variant='outline'
                        className={
                          exp.status === 'native_fixture'
                            ? 'border-emerald-200 bg-emerald-50 text-[11px] text-emerald-700'
                            : 'border-slate-200 bg-slate-50 text-[11px] text-slate-600'
                        }
                      >
                        {exp.status === 'native_fixture'
                          ? 'Fixture Native'
                          : 'Mock Preview'}
                      </Badge>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </TabsContent>

          <TabsContent
            value='harness'
            className='mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2'
          >
            <div className='rounded-lg border border-slate-200 bg-white p-4'>
              <div className='mb-2 flex items-center gap-2 text-sm font-semibold text-slate-900'>
                <Layers className='size-4 text-slate-500' />
                <span>Chỉ mục Experience Library (library_index)</span>
              </div>
              <pre className='overflow-x-auto rounded-md border border-slate-200 bg-slate-50 p-3 font-mono text-xs whitespace-pre-wrap text-slate-800'>
                {data?.library_index || 'Không có dữ liệu'}
              </pre>
            </div>

            <div className='space-y-3 rounded-lg border border-slate-200 bg-white p-4 text-xs'>
              <div className='flex items-center gap-2 text-sm font-semibold text-slate-900'>
                <FileCode2 className='size-4 text-slate-500' />
                <span>Danh sách tệp Harness & Workspace</span>
              </div>
              <div>
                <div className='mb-1 font-medium text-slate-500'>
                  harness_active/
                </div>
                <ul className='space-y-1 font-mono text-slate-700'>
                  {(data?.files ?? []).map((f) => (
                    <li
                      key={f}
                      className='rounded border border-slate-100 bg-slate-50 px-2 py-1'
                    >
                      {f}
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <div className='mb-1 flex items-center gap-1 font-medium text-slate-500'>
                  <FolderOpen className='size-3.5' />
                  <span>workspace/</span>
                </div>
                <ul className='space-y-1 font-mono text-slate-700'>
                  {(data?.workspace_files ?? []).map((f) => (
                    <li
                      key={f}
                      className='rounded border border-slate-100 bg-slate-50 px-2 py-1'
                    >
                      {f}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </TabsContent>
        </Tabs>
      </Main>
    </>
  )
}
