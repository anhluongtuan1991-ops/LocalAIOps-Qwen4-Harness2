import { Fragment, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import {
  Copy,
  Download,
  Eye,
  FileText,
  FolderOpen,
  MessageSquare,
  RotateCcw,
  Search,
} from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { FilePreviewDialog } from '@/components/file-preview-dialog'
import {
  formatFileSize,
  stageReuseFileForChat,
} from '@/features/aiops-chat/hooks/use-chat-attachments'
import {
  downloadAssetOriginalBytes,
  fileLibraryApi,
} from '@/lib/file-library-api'
import { IS_ROUND_A_MOCK } from '@/lib/opencode-client'
import type { FileAssetRecord } from '@/mocks/file-library-fixtures'

type TypeCategoryFilter =
  | 'all'
  | 'sql'
  | 'log'
  | 'script'
  | 'table'
  | 'media'

function matchesTypeCategory(
  ext: string,
  category: TypeCategoryFilter
): boolean {
  if (category === 'all') return true
  const e = ext.toLowerCase()
  if (category === 'sql') return e === '.sql' || e === '.sqlplan' || e === '.xml'
  if (category === 'log') return e === '.log' || e === '.txt' || e === '.md'
  if (category === 'script')
    return e === '.ps1' || e === '.sh' || e === '.py' || e === '.conf'
  if (category === 'table') return e === '.csv' || e === '.json' || e === '.xlsx'
  if (category === 'media')
    return e === '.png' || e === '.jpg' || e === '.jpeg' || e === '.pdf' || e === '.docx'
  return true
}

export function AiopsFilesPage() {
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const [directionFilter, setDirectionFilter] = useState<
    'all' | 'input' | 'output'
  >('all')
  const [typeFilter, setTypeFilter] = useState<TypeCategoryFilter>('all')
  const [sessionFilter, setSessionFilter] = useState<string>('all')
  const [groupDuplicates, setGroupDuplicates] = useState(true)
  const [expandedGroups, setExpandedGroups] = useState<Record<string, boolean>>({})
  const [previewFile, setPreviewFile] = useState<FileAssetRecord | null>(null)

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['file-library'],
    queryFn: () => fileLibraryApi.listFiles(),
    refetchInterval: (q) => {
      const list = q.state.data?.items ?? []
      const hasPending = list.some(
        (it) => it.status === 'uploading' || it.status === 'pending_upload'
      )
      return hasPending ? 3000 : false
    },
  })

  const items = data?.items ?? []

  const sessionOptions = useMemo(() => {
    const map = new Map<string, string>()
    for (const item of items) {
      if (!map.has(item.session_id)) {
        map.set(item.session_id, item.session_title || item.session_id)
      }
    }
    return Array.from(map.entries())
  }, [items])

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    return items.filter((item) => {
      if (directionFilter !== 'all' && item.direction !== directionFilter)
        return false
      if (!matchesTypeCategory(item.extension, typeFilter)) return false
      if (sessionFilter !== 'all' && item.session_id !== sessionFilter)
        return false
      if (!q) return true
      return (
        item.filename.toLowerCase().includes(q) ||
        item.session_title.toLowerCase().includes(q) ||
        item.session_id.toLowerCase().includes(q) ||
        item.extension.toLowerCase().includes(q)
      )
    })
  }, [directionFilter, items, search, sessionFilter, typeFilter])

  const displayedItems = useMemo(() => {
    if (!groupDuplicates) {
      return filtered.map((item) => ({
        key: item.id,
        item,
        records: [item],
        distinctHashes: item.sha256?.trim() ? 1 : 0,
        missingHashCount: item.sha256?.trim() ? 0 : 1,
      }))
    }
    const grouped = new Map<
      string,
      { key: string; item: FileAssetRecord; records: FileAssetRecord[] }
    >()
    for (const item of filtered) {
      const key = `${item.direction}:${item.filename}`
      const existing = grouped.get(key)
      if (!existing) {
        grouped.set(key, { key, item, records: [item] })
      } else {
        existing.records.push(item)
        if (item.created_at > existing.item.created_at) {
          existing.item = item
        }
      }
    }
    return Array.from(grouped.values()).map((g) => {
      const knownHashes = new Set(
        g.records
          .map((r) => r.sha256?.trim())
          .filter((h): h is string => Boolean(h))
      )
      const missingHashCount = g.records.filter(
        (r) => !r.sha256?.trim()
      ).length
      return {
        ...g,
        records: [...g.records].sort((a, b) =>
          b.created_at.localeCompare(a.created_at)
        ),
        distinctHashes: knownHashes.size,
        missingHashCount,
      }
    })
  }, [filtered, groupDuplicates])

  const hasMultiGroups = displayedItems.some((g) => g.records.length > 1)
  const allGroupsExpanded =
    hasMultiGroups &&
    displayedItems
      .filter((g) => g.records.length > 1)
      .every((g) => expandedGroups[g.key])

  return (
    <>
      <Header fixed className='border-b border-slate-200 bg-white'>
        <div className='flex w-full items-center justify-between gap-2'>
          <div className='flex items-center gap-2'>
            <h1 className='text-sm font-semibold text-slate-900 sm:text-base'>
              Thư viện tệp
            </h1>
            <Badge
              variant='outline'
              className='border-slate-200 bg-slate-50 text-xs text-slate-600'
            >
              {groupDuplicates && displayedItems.length !== filtered.length
                ? `${displayedItems.length} nhóm (${filtered.length} bản ghi)`
                : `${filtered.length} tệp`}
            </Badge>
            {filtered.length > 0 && (
              <>
                <Button
                  type='button'
                  variant='outline'
                  size='sm'
                  className='h-7 px-2.5 text-xs'
                  onClick={() => setGroupDuplicates((prev) => !prev)}
                >
                  {groupDuplicates ? 'Hiện tất cả bản ghi' : 'Gom tệp trùng tên'}
                </Button>
                {groupDuplicates && hasMultiGroups && (
                  <Button
                    type='button'
                    variant='outline'
                    size='sm'
                    className='h-7 px-2.5 text-xs'
                    onClick={() => {
                      const next: Record<string, boolean> = {}
                      if (!allGroupsExpanded) {
                        for (const g of displayedItems) {
                          if (g.records.length > 1) next[g.key] = true
                        }
                      }
                      setExpandedGroups(next)
                    }}
                  >
                    {allGroupsExpanded ? 'Thu gọn tất cả' : 'Mở rộng tất cả'}
                  </Button>
                )}
              </>
            )}
          </div>
          {IS_ROUND_A_MOCK && (
            <Badge
              variant='outline'
              className='border-amber-200 bg-amber-50 text-[11px] text-amber-800'
            >
              Fixtures Vòng A (Synthetic)
            </Badge>
          )}
        </div>
      </Header>

      <Main fluid className='space-y-4 bg-slate-50'>
        {!IS_ROUND_A_MOCK && data && !data.core_contract_ready && (
          <div className='rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900'>
            <strong>WAIT_CORE_CONTRACT:</strong> Core chưa cung cấp API thư
            viện tệp dùng chung (<code className='font-mono'>/api/admin/files</code>
            ). Chế độ live không hiển thị dữ liệu giả.
          </div>
        )}

        <div className='grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4'>
          <div className='relative'>
            <Search className='absolute start-2.5 top-2.5 size-4 text-slate-400' />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder='Tìm tên tệp, hội thoại, định dạng...'
              className='border-slate-200 bg-white ps-8'
            />
          </div>

          <Select
            value={directionFilter}
            onValueChange={(v) =>
              setDirectionFilter(v as 'all' | 'input' | 'output')
            }
          >
            <SelectTrigger className='w-full border-slate-200 bg-white'>
              <SelectValue placeholder='Nguồn đầu vào/đầu ra' />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value='all'>Tất cả nguồn</SelectItem>
              <SelectItem value='input'>Đầu vào (Owner)</SelectItem>
              <SelectItem value='output'>Đầu ra (AI sinh)</SelectItem>
            </SelectContent>
          </Select>

          <Select
            value={typeFilter}
            onValueChange={(v) => setTypeFilter(v as TypeCategoryFilter)}
          >
            <SelectTrigger className='w-full border-slate-200 bg-white'>
              <SelectValue placeholder='Loại tệp' />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value='all'>Tất cả loại tệp</SelectItem>
              <SelectItem value='sql'>SQL / .sqlplan / XML</SelectItem>
              <SelectItem value='log'>Log / Text / Markdown</SelectItem>
              <SelectItem value='script'>Script / Config (.ps1/.sh/.py)</SelectItem>
              <SelectItem value='table'>Bảng / JSON / XLSX</SelectItem>
              <SelectItem value='media'>Ảnh / PDF / DOCX</SelectItem>
            </SelectContent>
          </Select>

          <Select value={sessionFilter} onValueChange={setSessionFilter}>
            <SelectTrigger className='w-full border-slate-200 bg-white'>
              <SelectValue placeholder='Hội thoại' />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value='all'>Tất cả hội thoại</SelectItem>
              {sessionOptions.map(([id, title]) => (
                <SelectItem key={id} value={id}>
                  {title}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className='overflow-x-auto rounded-lg border border-slate-200 bg-white'>
          {isLoading ? (
            <div className='p-6 text-center text-sm text-slate-500'>
              Đang tải thư viện tệp...
            </div>
          ) : isError ? (
            <div className='flex flex-col items-center gap-2 p-6 text-center text-sm text-rose-700'>
              <span>Không thể tải danh sách tệp.</span>
              <Button
                type='button'
                size='sm'
                variant='outline'
                onClick={() => void refetch()}
              >
                Thử lại
              </Button>
            </div>
          ) : filtered.length === 0 ? (
            <div className='flex flex-col items-center gap-1 p-8 text-center text-sm text-slate-500'>
              <FolderOpen className='size-6 text-slate-300' />
              <span>Không có tệp nào phù hợp bộ lọc hiện tại.</span>
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow className='bg-slate-50/70'>
                  <TableHead>Tên tệp</TableHead>
                  <TableHead>Nguồn</TableHead>
                  <TableHead>Loại / Dung lượng</TableHead>
                  <TableHead>Hội thoại gốc</TableHead>
                  <TableHead>Ngày tạo</TableHead>
                  <TableHead className='text-right'>Thao tác</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {displayedItems.map(({ key, item, records, distinctHashes, missingHashCount }) => {
                  const dupCount = records.length
                  const isExpanded = Boolean(expandedGroups[key])
                  return (
                    <Fragment key={key}>
                      <TableRow>
                        <TableCell className='font-mono text-xs font-medium text-slate-900'>
                          <div className='flex flex-wrap items-center gap-1.5'>
                            <FileText className='size-3.5 shrink-0 text-slate-400' />
                            <span>{item.filename}</span>
                            {item.status === 'pending_upload' && (
                              <Badge
                                variant='outline'
                                className='border-amber-200 bg-amber-50 px-1.5 py-0 font-sans text-[10px] text-amber-800'
                              >
                                Đang chờ đồng bộ
                              </Badge>
                            )}
                            {item.status === 'uploading' && (
                              <Badge
                                variant='outline'
                                className='border-sky-200 bg-sky-50 px-1.5 py-0 font-sans text-[10px] text-sky-700'
                              >
                                Đang tải lên
                              </Badge>
                            )}
                            {(item.status === 'unavailable' ||
                              item.status === 'error') && (
                              <Badge
                                variant='outline'
                                className='border-rose-200 bg-rose-50 px-1.5 py-0 font-sans text-[10px] text-rose-700'
                              >
                                {item.status === 'error'
                                  ? 'Lỗi đồng bộ'
                                  : 'Không khả dụng'}
                              </Badge>
                            )}
                            {item.session_id === '__pending__' && (
                              <Badge
                                variant='outline'
                                className='border-amber-200 bg-amber-50 px-1.5 py-0 font-sans text-[10px] text-amber-800'
                              >
                                Chưa gắn phiên
                              </Badge>
                            )}
                            {dupCount > 1 && (
                              <>
                                <Badge
                                  variant='outline'
                                  className='border-slate-200 bg-slate-100 px-1.5 py-0 font-mono text-[10px] text-slate-700'
                                >
                                  ×{dupCount}
                                </Badge>
                                {distinctHashes > 1 && (
                                  <Badge
                                    variant='outline'
                                    className='border-amber-200 bg-amber-50 px-1.5 py-0 text-[10px] text-amber-800'
                                  >
                                    {distinctHashes} nội dung khác nhau
                                  </Badge>
                                )}
                                {missingHashCount > 0 && (
                                  <Badge
                                    variant='outline'
                                    className='border-slate-200 bg-slate-50 px-1.5 py-0 font-sans text-[10px] text-slate-600'
                                  >
                                    Chưa xác định nội dung (thiếu SHA-256)
                                  </Badge>
                                )}
                                <button
                                  type='button'
                                  onClick={() =>
                                    setExpandedGroups((prev) => ({
                                      ...prev,
                                      [key]: !prev[key],
                                    }))
                                  }
                                  className='rounded border border-slate-200 bg-white px-1.5 py-0.5 font-sans text-[10px] text-slate-600 hover:bg-slate-50'
                                >
                                  {isExpanded ? 'Thu gọn' : 'Mở rộng'}
                                </button>
                              </>
                            )}
                          </div>
                        </TableCell>
                    <TableCell>
                      <Badge
                        variant='outline'
                        className={
                          item.direction === 'input'
                            ? 'border-sky-200 bg-sky-50 text-[11px] text-sky-700'
                            : 'border-emerald-200 bg-emerald-50 text-[11px] text-emerald-700'
                        }
                      >
                        {item.direction === 'input'
                          ? item.source === 'reused'
                            ? 'Đầu vào (Tái sử dụng)'
                            : 'Đầu vào'
                          : 'Đầu ra AI'}
                      </Badge>
                    </TableCell>
                    <TableCell className='text-xs text-slate-600'>
                      <span className='font-mono'>{item.extension}</span> ·{' '}
                      {formatFileSize(item.size_bytes)}
                    </TableCell>
                    <TableCell className='max-w-[160px] truncate text-xs text-slate-600'>
                      <span title={item.session_id}>{item.session_title}</span>
                    </TableCell>
                    <TableCell className='whitespace-nowrap text-xs text-slate-500'>
                      {new Date(item.created_at).toLocaleDateString('vi-VN')}
                    </TableCell>
                    <TableCell className='whitespace-nowrap text-right'>
                      <div className='inline-flex items-center gap-0.5'>
                        <Button
                          type='button'
                          size='sm'
                          variant='ghost'
                          className='h-7 gap-1 px-1.5 text-xs'
                          onClick={() => setPreviewFile(item)}
                        >
                          <Eye className='size-3.5' />
                          <span>Xem</span>
                        </Button>
                        {item.raw_bytes_text && (
                          <Button
                            type='button'
                            size='icon'
                            variant='ghost'
                            className='size-7 text-slate-500'
                            aria-label={`Copy ${item.filename}`}
                            onClick={async () => {
                              await navigator.clipboard?.writeText(
                                item.raw_bytes_text ?? ''
                              )
                              toast.success(`Đã sao chép ${item.filename}`)
                            }}
                          >
                            <Copy className='size-3.5' />
                          </Button>
                        )}
                        {(item.download_url ||
                          item.raw_bytes_base64 ||
                          item.raw_bytes_text) && (
                          <Button
                            type='button'
                            size='icon'
                            variant='ghost'
                            className='size-7 text-slate-500'
                            aria-label={`Tải ${item.filename}`}
                            onClick={() => void downloadAssetOriginalBytes(item)}
                          >
                            <Download className='size-3.5' />
                          </Button>
                        )}
                        <Button
                          type='button'
                          size='icon'
                          variant='ghost'
                          className='size-7 text-slate-600'
                          aria-label={`Mở hội thoại ${item.session_title}`}
                          title='Mở hội thoại gốc'
                          onClick={() => void navigate({ to: '/chat' })}
                        >
                          <MessageSquare className='size-3.5' />
                        </Button>
                        <Button
                          type='button'
                          size='sm'
                          variant='outline'
                          className='h-7 gap-1 px-2 text-xs'
                          onClick={() => {
                            stageReuseFileForChat(item)
                            toast.success(
                              `Đã chọn tái sử dụng "${item.filename}" cho hội thoại`
                            )
                            void navigate({ to: '/chat' })
                          }}
                        >
                          <RotateCcw className='size-3' />
                          <span>Dùng lại</span>
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                      {isExpanded &&
                        records.map((rec) => (
                          <TableRow key={rec.id} className='bg-slate-50/70'>
                            <TableCell className='pl-8 font-mono text-[11px] text-slate-700'>
                              <div>
                                ID: <span className='font-semibold'>{rec.id}</span>
                              </div>
                              <div className='text-[10px] text-slate-500'>
                                SHA-256:{' '}
                                {rec.sha256 ? `${rec.sha256.slice(0, 12)}…` : 'UNKNOWN'}
                              </div>
                            </TableCell>
                            <TableCell className='text-[11px] text-slate-600'>
                              {rec.source}
                            </TableCell>
                            <TableCell className='text-[11px] text-slate-600'>
                              {formatFileSize(rec.size_bytes)}
                            </TableCell>
                            <TableCell className='max-w-[180px] truncate text-[11px] text-slate-600'>
                              <div className='truncate' title={rec.session_id}>
                                {rec.session_title || rec.session_id}
                              </div>
                              <div className='truncate font-mono text-[10px] text-slate-400'>
                                {rec.session_id}
                              </div>
                            </TableCell>
                            <TableCell className='whitespace-nowrap text-[11px] text-slate-500'>
                              {new Date(rec.created_at).toLocaleString('vi-VN')}
                            </TableCell>
                            <TableCell className='whitespace-nowrap text-right'>
                              <div className='inline-flex items-center gap-0.5'>
                                <Button
                                  type='button'
                                  size='sm'
                                  variant='ghost'
                                  className='h-6 gap-1 px-1.5 text-[11px]'
                                  onClick={() => setPreviewFile(rec)}
                                >
                                  <Eye className='size-3' />
                                  <span>Xem</span>
                                </Button>
                                {(rec.download_url ||
                                  rec.raw_bytes_base64 ||
                                  rec.raw_bytes_text) && (
                                  <Button
                                    type='button'
                                    size='icon'
                                    variant='ghost'
                                    className='size-6 text-slate-500'
                                    aria-label={`Tải ${rec.id}`}
                                    onClick={() => void downloadAssetOriginalBytes(rec)}
                                  >
                                    <Download className='size-3' />
                                  </Button>
                                )}
                              </div>
                            </TableCell>
                          </TableRow>
                        ))}
                    </Fragment>
                  )
                })}
              </TableBody>
            </Table>
          )}
        </div>
      </Main>

      <FilePreviewDialog
        file={previewFile}
        open={Boolean(previewFile)}
        onOpenChange={(open) => {
          if (!open) setPreviewFile(null)
        }}
      />
    </>
  )
}
