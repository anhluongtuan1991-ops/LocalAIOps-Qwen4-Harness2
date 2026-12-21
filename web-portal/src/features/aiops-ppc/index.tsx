import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  BookOpen,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Cpu,
  FileCode2,
  FolderOpen,
  Layers,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { adminApi } from '@/lib/admin-api'
import type { ExperienceEntry } from '@/mocks/admin-fixtures'

function renderInlineMarkdown(text: string): ReactNode[] {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g)
  return parts.map((part, idx) => {
    if (part.startsWith('`') && part.endsWith('`') && part.length >= 2) {
      return (
        <code
          key={idx}
          className='rounded bg-slate-100 px-1 py-0.5 font-mono text-[11px] text-slate-800'
        >
          {part.slice(1, -1)}
        </code>
      )
    }
    if (part.startsWith('**') && part.endsWith('**') && part.length >= 4) {
      return (
        <strong key={idx} className='font-semibold text-slate-900'>
          {part.slice(2, -2)}
        </strong>
      )
    }
    return <span key={idx}>{part}</span>
  })
}

function SafeMarkdownView({ markdown }: { markdown: string }) {
  const lines = markdown.replace(/\r\n/g, '\n').split('\n')
  const blocks: ReactNode[] = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]
    if (line.trim().startsWith('```')) {
      const codeLines: string[] = []
      i += 1
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i])
        i += 1
      }
      i += 1
      blocks.push(
        <pre
          key={blocks.length}
          className='overflow-x-auto rounded-md border border-slate-200 bg-slate-900 p-3 font-mono text-xs text-slate-100'
        >
          <code>{codeLines.join('\n')}</code>
        </pre>
      )
      continue
    }

    if (
      line.includes('|') &&
      i + 1 < lines.length &&
      /^\s*\|?[\s:-]+\|/.test(lines[i + 1])
    ) {
      const parseRow = (r: string) =>
        r
          .trim()
          .replace(/^\|/, '')
          .replace(/\|$/, '')
          .split('|')
          .map((c) => c.trim())
      const headers = parseRow(line)
      i += 2
      const rows: string[][] = []
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
        rows.push(parseRow(lines[i]))
        i += 1
      }
      blocks.push(
        <div
          key={blocks.length}
          className='overflow-x-auto rounded-md border border-slate-200 bg-white'
        >
          <table className='w-full border-collapse text-left text-xs'>
            <thead className='bg-slate-50 text-slate-600'>
              <tr>
                {headers.map((h, idx) => (
                  <th
                    key={idx}
                    className='border-b border-slate-200 px-3 py-1.5 font-medium whitespace-nowrap'
                  >
                    {renderInlineMarkdown(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className='divide-y divide-slate-100'>
              {rows.map((r, rIdx) => (
                <tr key={rIdx}>
                  {headers.map((_, cIdx) => (
                    <td
                      key={cIdx}
                      className='px-3 py-1.5 align-top text-slate-700'
                    >
                      {renderInlineMarkdown(r[cIdx] ?? '')}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )
      continue
    }

    const headingMatch = line.match(/^(#{1,4})\s+(.*)$/)
    if (headingMatch) {
      const level = headingMatch[1].length
      const cls =
        level === 1
          ? 'text-sm font-semibold text-slate-900'
          : level === 2
            ? 'text-xs font-semibold text-slate-900'
            : 'text-xs font-medium text-slate-800'
      blocks.push(
        <div key={blocks.length} className={cls}>
          {renderInlineMarkdown(headingMatch[2])}
        </div>
      )
      i += 1
      continue
    }

    if (/^\s*[-*]\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*]\s+/, ''))
        i += 1
      }
      blocks.push(
        <ul
          key={blocks.length}
          className='list-disc space-y-1 pl-5 text-xs text-slate-700'
        >
          {items.map((it, idx) => (
            <li key={idx}>{renderInlineMarkdown(it)}</li>
          ))}
        </ul>
      )
      continue
    }

    if (!line.trim()) {
      i += 1
      continue
    }

    blocks.push(
      <p key={blocks.length} className='text-xs leading-relaxed text-slate-700'>
        {renderInlineMarkdown(line)}
      </p>
    )
    i += 1
  }

  return <div className='space-y-2'>{blocks}</div>
}

function ExperienceDetailPanel({
  exp,
}: {
  exp: ExperienceEntry
}) {
  const [copied, setCopied] = useState(false)
  const { data, isLoading, error } = useQuery({
    queryKey: ['harness-experience', exp.id],
    queryFn: () => adminApi.getExperienceMarkdown(exp.id),
    enabled: !exp.content,
    retry: false,
  })
  const content = exp.content || data?.content || ''

  return (
    <div className='mt-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700'>
      <div className='mb-2 flex items-center justify-between gap-2 border-b border-slate-200 pb-1.5'>
        <span className='font-mono text-[11px] text-slate-500'>
          {data?.path || exp.why_path || `harnesses/${exp.id}/EXPERIENCE.md`}
        </span>
        {content && (
          <button
            type='button'
            className='inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-700 hover:bg-slate-100'
            onClick={() => {
              void navigator.clipboard?.writeText(content)
              setCopied(true)
              setTimeout(() => setCopied(false), 1500)
            }}
          >
            {copied ? (
              <Check className='size-3 text-emerald-600' />
            ) : (
              <Copy className='size-3' />
            )}
            <span>{copied ? 'Đã chép' : 'Copy'}</span>
          </button>
        )}
      </div>
      {content ? (
        <SafeMarkdownView markdown={content} />
      ) : isLoading ? (
        <span className='text-slate-500'>Đang tải nội dung EXPERIENCE.md...</span>
      ) : (
        <span className='text-amber-800'>
          {error instanceof Error
            ? error.message
            : `Chưa có nội dung tệp ${exp.why_path ?? 'EXPERIENCE.md'} từ Core.`}
        </span>
      )}
    </div>
  )
}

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
  const [expandedExpId, setExpandedExpId] = useState<string | null>(null)

  const { data, isLoading } = useQuery({
    queryKey: ['admin-harness'],
    queryFn: () => adminApi.getHarnessState(),
  })

  const filteredExp = (data?.experiences ?? []).filter(
    (e) => modeFilter === 'ALL' || e.mode === modeFilter
  )

  const engineMode = data?.ppc_state.mode ?? 'IDLE'
  const hasHarness2Count =
    typeof data?.harness2_count === 'number' &&
    typeof data?.harness2_total === 'number'
  const headerBadgeText = hasHarness2Count
    ? `Harness² ${data.harness2_count}/${data.harness2_total} tệp`
    : `Harness Active: ${data?.files.length ?? 0} tệp`
  const workspacePreview = (data?.workspace_files ?? []).slice(0, 50)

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
            {headerBadgeText}
          </Badge>
        </div>
      </Header>

      <Main fluid className='space-y-4 bg-slate-50'>
        {/* 3 thẻ chỉ số gọn nhẹ */}
        <div className='grid grid-cols-1 gap-3 md:grid-cols-3'>
          <div className='flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-3'>
            <div className='flex min-w-0 items-center gap-3'>
              <div className='flex size-8 shrink-0 items-center justify-center rounded-md bg-sky-50 text-sky-600'>
                <Cpu className='size-4' />
              </div>
              <div className='min-w-0'>
                <div className='text-xs text-slate-500'>Chế độ PPC</div>
                <div className='text-sm font-semibold text-slate-900'>
                  SEQ / AGG Pipeline
                </div>
                <div className='truncate text-[11px] text-slate-500'>
                  {data?.last_manifest?.summary ||
                    data?.last_manifest?.timestamp ||
                    data?.ppc_state.last_run_at ||
                    'Chưa có MANIFEST đối chứng từ /api/harness'}
                </div>
              </div>
            </div>
            <Badge
              variant='outline'
              className={
                engineMode === 'IDLE'
                  ? 'shrink-0 border-amber-200 bg-amber-50 font-mono text-[11px] text-amber-700'
                  : 'shrink-0 border-emerald-200 bg-emerald-50 font-mono text-[11px] text-emerald-700'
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
              {typeof data?.skills_count === 'number' && (
                <div className='text-[11px] text-slate-500'>
                  SKILL.md: <strong>{data.skills_count}</strong> tệp
                </div>
              )}
            </div>
          </div>

          <div className='flex items-center gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3'>
            <div className='flex size-8 shrink-0 items-center justify-center rounded-md bg-teal-50 text-teal-600'>
              <FileCode2 className='size-4' />
            </div>
            <div>
              <div className='text-xs text-slate-500'>Kiểm kê tệp</div>
              <div className='text-xs font-medium text-slate-800'>
                <strong>{data?.files.length ?? 0}</strong> harness_active ·{' '}
                <strong>{data?.workspace_files.length ?? 0}</strong> workspace
                {hasHarness2Count && (
                  <>
                    {' '}
                    · <strong>{data.harness2_count}/{data.harness2_total}</strong>{' '}
                    Harness²
                  </>
                )}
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
            ) : filteredExp.length === 0 ? (
              <div className='rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500'>
                Không có bài học nào khớp bộ lọc hiện tại.
              </div>
            ) : (
              <div className='divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white'>
                {filteredExp.map((exp) => {
                  const isOpen = expandedExpId === exp.id
                  return (
                    <div key={exp.id} className='px-4 py-3'>
                      <div className='flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between'>
                        <div className='min-w-0 flex-1 space-y-1'>
                          <div className='flex flex-wrap items-center gap-2'>
                            <BookOpen className='size-4 shrink-0 text-slate-400' />
                            <span className='font-mono text-sm font-medium text-slate-900'>
                              {exp.title}
                            </span>
                            {exp.always_on_chars && (
                              <span className='text-[11px] text-slate-500'>
                                · {exp.always_on_chars}
                              </span>
                            )}
                          </div>
                          <p className='text-xs leading-relaxed text-slate-700'>
                            {exp.summary}
                          </p>
                          <div className='flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-500'>
                            <span>Nhóm: {exp.category}</span>
                            {exp.harness_path && (
                              <span>
                                Harness:{' '}
                                <code className='font-mono'>
                                  {exp.harness_path}
                                </code>
                              </span>
                            )}
                            {exp.why_path && (
                              <span>
                                Chi tiết:{' '}
                                <code className='font-mono'>
                                  {exp.why_path}
                                </code>
                              </span>
                            )}
                          </div>
                        </div>
                        <div className='flex shrink-0 items-center gap-1.5'>
                          <PpcModeBadge mode={exp.mode} />
                          <Badge
                            variant='outline'
                            className='border-emerald-200 bg-emerald-50 text-[11px] text-emerald-700'
                          >
                            INDEX.md
                          </Badge>
                          <button
                            type='button'
                            onClick={() =>
                              setExpandedExpId(isOpen ? null : exp.id)
                            }
                            className='inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700 hover:bg-slate-100'
                          >
                            {isOpen ? (
                              <ChevronDown className='size-3' />
                            ) : (
                              <ChevronRight className='size-3' />
                            )}
                            <span>EXPERIENCE.md</span>
                          </button>
                        </div>
                      </div>
                      {isOpen && <ExperienceDetailPanel exp={exp} />}
                    </div>
                  )
                })}
              </div>
            )}
          </TabsContent>

          <TabsContent
            value='harness'
            className='mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2'
          >
            <div className='space-y-3 rounded-lg border border-slate-200 bg-white p-4'>
              <div className='flex items-center gap-2 text-sm font-semibold text-slate-900'>
                <Layers className='size-4 text-slate-500' />
                <span>
                  Đối soát đồng bộ harness_active/ ↔ portal_live/
                </span>
              </div>
              {data?.sync_items && data.sync_items.length > 0 ? (
                <div className='space-y-2 text-xs'>
                  {data.sync_items.map((item) => (
                    <div
                      key={item.name}
                      className='rounded border border-slate-200 bg-slate-50 p-2.5'
                    >
                      <div className='flex items-center justify-between gap-2'>
                        <span className='font-mono font-medium text-slate-900'>
                          {item.name}
                        </span>
                        <Badge
                          variant='outline'
                          className={
                            item.status === 'synced'
                              ? 'border-emerald-200 bg-emerald-50 text-[11px] text-emerald-700'
                              : item.status === 'drifted'
                                ? 'border-amber-200 bg-amber-50 text-[11px] text-amber-700'
                                : 'border-rose-200 bg-rose-50 text-[11px] text-rose-700'
                          }
                        >
                          {item.status === 'synced'
                            ? 'Khớp SHA-256'
                            : item.status === 'drifted'
                              ? 'Lệch SHA-256'
                              : item.status}
                        </Badge>
                      </div>
                      {(item.active_sha256 || item.live_sha256) && (
                        <div className='mt-1 space-y-0.5 font-mono text-[11px] text-slate-500'>
                          <div>active: {item.active_sha256 ?? '—'}</div>
                          <div>live: {item.live_sha256 ?? '—'}</div>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <div className='rounded-md border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900'>
                  Core <code className='font-mono'>/api/harness</code> hiện chưa
                  trả về mã SHA-256 giữa{' '}
                  <code className='font-mono'>harness_active/</code> và{' '}
                  <code className='font-mono'>portal_live/</code>, số lượng{' '}
                  <code className='font-mono'>SKILL.md</code>, hoặc bộ đếm{' '}
                  <code className='font-mono'>39/39</code> của{' '}
                  <code className='font-mono'>harness2/</code>.
                </div>
              )}

              <div className='pt-1 text-xs font-medium text-slate-700'>
                Chỉ mục Experience Library (INDEX.md)
              </div>
              <pre className='max-h-72 overflow-auto rounded-md border border-slate-200 bg-slate-50 p-3 font-mono text-xs whitespace-pre-wrap text-slate-800'>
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
                  harness_active/ ({data?.files.length ?? 0} tệp)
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
                  <span>
                    workspace/ ({data?.workspace_files.length ?? 0} mục
                    {(data?.workspace_files.length ?? 0) > 50
                      ? ', hiển thị 50 mục đầu'
                      : ''}
                    )
                  </span>
                </div>
                <ul className='max-h-64 space-y-1 overflow-y-auto font-mono text-slate-700'>
                  {workspacePreview.map((f) => (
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
