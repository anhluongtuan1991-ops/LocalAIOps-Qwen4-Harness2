import { useMemo, useState } from 'react'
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
  const [previewFile, setPreviewFile] = useState<FileAssetRecord | null>(null)

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['file-library'],
    queryFn: () => fileLibraryApi.listFiles(),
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
      return filtered.map((item) => ({ item, dupCount: 1 }))
    }
    const grouped = new Map<string, { item: FileAssetRecord; dupCount: number }>()
    for (const item of filtered) {
      const key = `${item.direction}:${item.filename}`
      const existing = grouped.get(key)
      if (!existing) {
        grouped.set(key, { item, dupCount: 1 })
      } else {
        existing.dupCount += 1
        if (item.created_at > existing.item.created_at) {
          existing.item = item
        }
      }
    }
    return Array.from(grouped.values())
  }, [filtered, groupDuplicates])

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
              <Button
                type='button'
                variant='outline'
                size='sm'
                className='h-7 px-2.5 text-xs'
                onClick={() => setGroupDuplicates((prev) => !prev)}
              >
                {groupDuplicates ? 'Hiện tất cả bản ghi' : 'Gom tệp trùng tên'}
              </Button>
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
                {displayedItems.map(({ item, dupCount }) => (
                  <TableRow key={item.id}>
                    <TableCell className='font-mono text-xs font-medium text-slate-900'>
                      <div className='flex items-center gap-2'>
                        <FileText className='size-3.5 shrink-0 text-slate-400' />
                        <span>{item.filename}</span>
                        {dupCount > 1 && (
                          <Badge
                            variant='outline'
                            className='border-slate-200 bg-slate-100 px-1.5 py-0 font-mono text-[10px] text-slate-600'
                            title={`Có ${dupCount} bản ghi trùng tên (bấm 'Hiện tất cả bản ghi' để xem từng bản ghi)`}
                          >
                            ×{dupCount}
                          </Badge>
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
                ))}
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
