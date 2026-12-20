import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { BookOpen, Cpu, FileCode2, FolderOpen, Layers } from 'lucide-react'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { adminApi } from '@/lib/admin-api'

export function AiopsPpcPage() {
  const [modeFilter, setModeFilter] = useState<'ALL' | 'SEQ' | 'AGG' | 'Selector'>('ALL')

  const { data, isLoading } = useQuery({
    queryKey: ['admin-harness'],
    queryFn: () => adminApi.getHarnessState(),
  })

  const filteredExp = (data?.experiences ?? []).filter(
    (e) => modeFilter === 'ALL' || e.mode === modeFilter
  )

  return (
    <>
      <Header fixed>
        <div className='flex w-full items-center justify-between gap-2'>
          <div className='flex items-center gap-2'>
            <h1 className='text-sm font-semibold sm:text-base'>
              Tối ưu Harness (PPC)
            </h1>
            <Badge variant='secondary' className='text-xs'>
              Mock Vòng A
            </Badge>
          </div>
          <Badge variant='outline' className='text-xs'>
            Harness² {data?.harness_files_count ?? 39}/39 tệp
          </Badge>
        </div>
      </Header>

      <Main fluid className='space-y-4'>
        <Alert>
          <Cpu className='size-4' />
          <AlertTitle className='text-sm'>
            Trạng thái PPC Engine (Vòng A — Chỉ đọc Mock)
          </AlertTitle>
          <AlertDescription className='text-xs'>
            {data?.ppc_state.note ??
              'Hiển thị dữ liệu giả lập SEQ/AGG, Selector và Experience Library theo schema /api/harness.'}
          </AlertDescription>
        </Alert>

        <div className='grid grid-cols-1 gap-4 md:grid-cols-3'>
          <Card>
            <CardHeader className='pb-2'>
              <CardTitle className='text-sm'>Chế độ PPC hiện tại</CardTitle>
              <CardDescription className='text-xs'>
                Sequential (SEQ) / Aggregation (AGG)
              </CardDescription>
            </CardHeader>
            <CardContent className='flex items-center justify-between'>
              <Badge variant='outline' className='font-mono'>
                {data?.ppc_state.mode ?? 'IDLE'}
              </Badge>
              <span className='text-xs text-muted-foreground'>
                Không tự suy diễn điểm chất lượng
              </span>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className='pb-2'>
              <CardTitle className='text-sm'>Chiến lược Selector</CardTitle>
              <CardDescription className='text-xs'>
                Bộ chọn tác vụ & kinh nghiệm
              </CardDescription>
            </CardHeader>
            <CardContent className='text-xs font-medium'>
              {data?.ppc_state.selector_strategy ?? '—'}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className='pb-2'>
              <CardTitle className='text-sm'>Tệp Harness & Workspace</CardTitle>
              <CardDescription className='text-xs'>
                Kiểm kê cấu trúc upstream
              </CardDescription>
            </CardHeader>
            <CardContent className='flex items-center gap-3 text-xs'>
              <span>
                <strong>{data?.harness_files_count ?? 39}</strong> tệp upstream
              </span>
              <span>·</span>
              <span>
                <strong>{data?.workspace_files.length ?? 0}</strong> tệp
                workspace
              </span>
            </CardContent>
          </Card>
        </div>

        <Tabs defaultValue='library' className='w-full'>
          <TabsList>
            <TabsTrigger value='library'>
              Experience Library ({data?.experiences.length ?? 0})
            </TabsTrigger>
            <TabsTrigger value='harness'>Tệp Harness & Index</TabsTrigger>
          </TabsList>

          <TabsContent value='library' className='mt-4 space-y-3'>
            <div className='flex flex-wrap gap-2'>
              {(['ALL', 'SEQ', 'AGG', 'Selector'] as const).map((m) => (
                <button
                  key={m}
                  type='button'
                  onClick={() => setModeFilter(m)}
                  className={`rounded-md border px-3 py-1 text-xs font-medium transition-colors ${
                    modeFilter === m
                      ? 'bg-primary text-primary-foreground'
                      : 'bg-background hover:bg-muted'
                  }`}
                >
                  {m === 'ALL' ? 'Tất cả' : m}
                </button>
              ))}
            </div>

            {isLoading ? (
              <div className='rounded-lg border p-6 text-sm text-muted-foreground'>
                Đang tải dữ liệu Experience Library...
              </div>
            ) : (
              <div className='grid grid-cols-1 gap-3 lg:grid-cols-2'>
                {filteredExp.map((exp) => (
                  <Card key={exp.id}>
                    <CardHeader className='pb-2'>
                      <div className='flex flex-wrap items-start justify-between gap-2'>
                        <CardTitle className='flex items-center gap-2 text-sm'>
                          <BookOpen className='size-4 text-muted-foreground' />
                          <span>{exp.title}</span>
                        </CardTitle>
                        <div className='flex items-center gap-1.5'>
                          <Badge variant='outline' className='text-[10px]'>
                            {exp.mode}
                          </Badge>
                          <Badge
                            variant={
                              exp.status === 'native_fixture'
                                ? 'secondary'
                                : 'outline'
                            }
                            className='text-[10px]'
                          >
                            {exp.status === 'native_fixture'
                              ? 'Fixture Native'
                              : 'Mock Preview'}
                          </Badge>
                        </div>
                      </div>
                      <CardDescription className='text-xs'>
                        Nhóm: {exp.category} · Phiên nguồn:{' '}
                        <span className='font-mono'>{exp.source_session}</span>
                      </CardDescription>
                    </CardHeader>
                    <CardContent className='text-xs text-muted-foreground'>
                      {exp.summary}
                    </CardContent>
                  </Card>
                ))}
              </div>
            )}
          </TabsContent>

          <TabsContent value='harness' className='mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2'>
            <Card>
              <CardHeader className='pb-2'>
                <CardTitle className='flex items-center gap-2 text-sm'>
                  <Layers className='size-4' />
                  <span>Chỉ mục Experience Library (library_index)</span>
                </CardTitle>
              </CardHeader>
              <CardContent>
                <pre className='overflow-x-auto rounded-md border bg-muted/40 p-3 font-mono text-xs whitespace-pre-wrap'>
                  {data?.library_index || 'Không có dữ liệu'}
                </pre>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className='pb-2'>
                <CardTitle className='flex items-center gap-2 text-sm'>
                  <FileCode2 className='size-4' />
                  <span>Danh sách tệp mẫu Harness & Workspace</span>
                </CardTitle>
              </CardHeader>
              <CardContent className='space-y-3 text-xs'>
                <div>
                  <div className='mb-1 font-medium text-muted-foreground'>
                    harness_active/
                  </div>
                  <ul className='space-y-1 font-mono'>
                    {(data?.files ?? []).map((f) => (
                      <li key={f} className='rounded bg-muted/40 px-2 py-1'>
                        {f}
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <div className='mb-1 flex items-center gap-1 font-medium text-muted-foreground'>
                    <FolderOpen className='size-3.5' />
                    <span>workspace/</span>
                  </div>
                  <ul className='space-y-1 font-mono'>
                    {(data?.workspace_files ?? []).map((f) => (
                      <li key={f} className='rounded bg-muted/40 px-2 py-1'>
                        {f}
                      </li>
                    ))}
                  </ul>
                </div>
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </Main>
    </>
  )
}
