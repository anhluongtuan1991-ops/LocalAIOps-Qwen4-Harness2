import { useEffect, useMemo, useState } from 'react'
import { Check, Copy, Download, FileText, ImageIcon, Package } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { formatFileSize } from '@/features/aiops-chat/hooks/use-chat-attachments'
import {
  computeSha256Hex,
  downloadAssetOriginalBytes,
  fetchFullPlanTextWithQuota,
  fileLibraryApi,
  getOriginalAssetBytes,
} from '@/lib/file-library-api'
import { IS_ROUND_A_MOCK } from '@/lib/opencode-client'
import type { FileAssetRecord } from '@/mocks/file-library-fixtures'
import { ExecutionPlanViewer } from './execution-plan-viewer'

const PREVIEW_PAGE_LINES = 50

export function downloadTextAsOriginalFile(
  filename: string,
  content: string,
  mimeType = 'text/plain;charset=utf-8'
) {
  const blob = new Blob([content], { type: mimeType })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

export function FilePreviewDialog({
  file,
  open,
  onOpenChange,
}: {
  file: FileAssetRecord | null
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const [copied, setCopied] = useState(false)
  const [visibleLines, setVisibleLines] = useState(PREVIEW_PAGE_LINES)
  const [computedSha, setComputedSha] = useState<string | null>(null)
  const [planViewMode, setPlanViewMode] = useState<'visual' | 'raw'>('visual')
  const [remoteContent, setRemoteContent] = useState<string | null>(null)
  const [remoteIsDerivative, setRemoteIsDerivative] = useState(false)
  const [remoteHasMore, setRemoteHasMore] = useState(false)
  const [remoteTotalBytes, setRemoteTotalBytes] = useState<number | null>(null)
  const [remoteLoadedOffset, setRemoteLoadedOffset] = useState(0)
  const [remoteLoading, setRemoteLoading] = useState(false)
  const [remoteLoadingMore, setRemoteLoadingMore] = useState(false)
  const [remoteError, setRemoteError] = useState<string | null>(null)

  useEffect(() => {
    setVisibleLines(PREVIEW_PAGE_LINES)
    setCopied(false)
    setComputedSha(null)
    setPlanViewMode('visual')
    setRemoteContent(null)
    setRemoteIsDerivative(false)
    setRemoteHasMore(false)
    setRemoteTotalBytes(null)
    setRemoteLoadedOffset(0)
    setRemoteError(null)

    const origBytes = file ? getOriginalAssetBytes(file) : null
    if (origBytes && !file?.sha256) {
      let active = true
      void computeSha256Hex(origBytes).then((hex) => {
        if (active) setComputedSha(hex)
      })
      return () => {
        active = false
      }
    }

    if (
      file &&
      !IS_ROUND_A_MOCK &&
      !file.raw_bytes_text &&
      file.id &&
      (file.preview_kind === 'text' || file.preview_url)
    ) {
      let active = true
      setRemoteLoading(true)
      void fileLibraryApi
        .fetchPreview(file.id, 0, 65536)
        .then((res) => {
          if (!active) return
          if (typeof res.content === 'string') {
            setRemoteContent(res.content)
            setRemoteIsDerivative(Boolean(res.is_derivative))
            setRemoteHasMore(Boolean(res.has_more))
            setRemoteTotalBytes(res.total_bytes ?? file.size_bytes)
            setRemoteLoadedOffset(res.limit || 65536)
          }
          if (res.sha256) setComputedSha(res.sha256)
        })
        .catch((err) => {
          if (!active) return
          setRemoteError(
            err instanceof Error ? err.message : 'Không thể tải preview'
          )
        })
        .finally(() => {
          if (active) setRemoteLoading(false)
        })
      return () => {
        active = false
      }
    }
  }, [file])

  const loadMoreRemotePreview = async () => {
    if (!file || remoteLoadingMore || !remoteHasMore) return
    setRemoteLoadingMore(true)
    try {
      const res = await fileLibraryApi.fetchPreview(
        file.id,
        remoteLoadedOffset,
        65536
      )
      setRemoteContent((prev) => `${prev ?? ''}${res.content ?? ''}`)
      setRemoteHasMore(Boolean(res.has_more))
      setRemoteTotalBytes(res.total_bytes ?? remoteTotalBytes)
      setRemoteLoadedOffset((prev) => prev + (res.limit || 65536))
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : 'Không thể tải thêm nội dung'
      )
    } finally {
      setRemoteLoadingMore(false)
    }
  }

  const loadFullPlanForViewer = async () => {
    if (!file || remoteLoadingMore) return
    setRemoteLoadingMore(true)
    setRemoteError(null)
    try {
      const res = await fetchFullPlanTextWithQuota(file)
      if (res.error) {
        setRemoteError(res.error)
      }
      if (res.content) {
        setRemoteContent(res.content)
        setRemoteHasMore(res.truncatedByQuota)
        setRemoteTotalBytes(res.totalBytes)
        setRemoteLoadedOffset(res.totalBytes)
      }
    } catch (err) {
      setRemoteError(
        err instanceof Error ? err.message : 'Không thể tải toàn bộ Plan'
      )
    } finally {
      setRemoteLoadingMore(false)
    }
  }

  const effectiveText = file?.raw_bytes_text ?? remoteContent ?? undefined

  const allLines = useMemo(() => {
    if (!effectiveText) return []
    return effectiveText.split('\n')
  }, [effectiveText])

  if (!file) return null

  const totalLines = allLines.length
  const shownLines = allLines.slice(0, visibleLines)
  const hasMoreLines = totalLines > visibleLines
  const shaDisplay = file.sha256 || computedSha
  const isSqlPlan =
    file.extension.toLowerCase() === '.sqlplan' ||
    (file.mime_type.includes('xml') &&
      (effectiveText?.includes('ShowPlanXML') ?? false))

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className='flex max-h-[85vh] flex-col sm:max-w-3xl'>
        <DialogHeader>
          <DialogTitle className='flex flex-wrap items-center gap-2 font-mono text-sm'>
            {file.preview_kind === 'image' ? (
              <ImageIcon className='size-4 text-slate-500' />
            ) : file.preview_kind === 'binary' ? (
              <Package className='size-4 text-slate-500' />
            ) : (
              <FileText className='size-4 text-slate-500' />
            )}
            <span>{file.filename}</span>
            <Badge variant='outline' className='font-sans text-[11px]'>
              {file.direction === 'input' ? 'Đầu vào' : 'Đầu ra AI'}
            </Badge>
          </DialogTitle>
          <DialogDescription className='flex flex-wrap gap-x-3 gap-y-1 text-xs'>
            <span>MIME: {file.mime_type}</span>
            <span>Dung lượng: {formatFileSize(file.size_bytes)}</span>
            {totalLines > 0 && !remoteHasMore && (
              <span>Tổng: {totalLines} dòng</span>
            )}
            {remoteHasMore && remoteTotalBytes !== null && (
              <span className='text-amber-700'>
                Preview chưa hết ({formatFileSize(remoteLoadedOffset)} /{' '}
                {formatFileSize(remoteTotalBytes)})
              </span>
            )}
            {shaDisplay && (
              <span className='font-mono'>
                SHA-256: {shaDisplay.slice(0, 16)}…
              </span>
            )}
          </DialogDescription>
        </DialogHeader>

        <div className='flex flex-wrap items-center justify-between gap-2 border-y border-slate-200 bg-slate-50/70 px-3 py-2 text-xs'>
          <span className='text-slate-600'>
            {remoteHasMore
              ? `Đang xem phần đầu (${shownLines.length} dòng đã tải — tệp gốc còn tiếp)`
              : file.preview_kind === 'text' && totalLines > 0
                ? hasMoreLines
                  ? `Preview giới hạn ${shownLines.length}/${totalLines} dòng (không cắt tệp gốc)`
                  : `Đang hiển thị toàn bộ ${totalLines} dòng`
                : 'Metadata tệp'}
          </span>
          <div className='flex items-center gap-1.5'>
            {isSqlPlan && effectiveText && (
              <div className='mr-1 flex items-center rounded-md border border-slate-200 bg-white p-0.5'>
                <button
                  type='button'
                  onClick={() => setPlanViewMode('visual')}
                  className={`rounded px-2 py-0.5 text-xs transition-colors ${
                    planViewMode === 'visual'
                      ? 'bg-slate-900 text-white'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  Sơ đồ Plan
                </button>
                <button
                  type='button'
                  onClick={() => setPlanViewMode('raw')}
                  className={`rounded px-2 py-0.5 text-xs transition-colors ${
                    planViewMode === 'raw'
                      ? 'bg-slate-900 text-white'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  Raw XML
                </button>
              </div>
            )}
            {effectiveText && (
              <Button
                type='button'
                size='sm'
                variant='outline'
                className='h-7 gap-1 bg-white px-2 text-xs'
                onClick={async () => {
                  try {
                    await navigator.clipboard?.writeText(effectiveText)
                    setCopied(true)
                    toast.success('Đã sao chép toàn bộ nội dung văn bản')
                    setTimeout(() => setCopied(false), 1500)
                  } catch {
                    toast.error('Không thể sao chép trong ngữ cảnh hiện tại')
                  }
                }}
              >
                {copied ? (
                  <Check className='size-3 text-emerald-600' />
                ) : (
                  <Copy className='size-3' />
                )}
                <span>{copied ? 'Đã copy' : 'Copy gốc'}</span>
              </Button>
            )}
            {(file.download_url ||
              file.raw_bytes_base64 ||
              file.raw_bytes_text) && (
              <Button
                type='button'
                size='sm'
                variant='outline'
                className='h-7 gap-1 bg-white px-2 text-xs'
                onClick={() => void downloadAssetOriginalBytes(file)}
              >
                <Download className='size-3' />
                <span>Tải về</span>
              </Button>
            )}
          </div>
        </div>

        <div className='min-h-0 flex-1 overflow-auto rounded-md border border-slate-200 bg-slate-50 p-2'>
          {remoteLoading ? (
            <div className='p-6 text-center text-xs text-slate-500'>
              Đang tải preview từ Core...
            </div>
          ) : remoteError ? (
            <div className='p-4 text-xs text-rose-700'>{remoteError}</div>
          ) : isSqlPlan && effectiveText && planViewMode === 'visual' ? (
            remoteHasMore ? (
              <div className='space-y-2 rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900'>
                <div className='font-medium'>
                  Tệp Execution Plan mới tải một phần ({formatFileSize(remoteLoadedOffset)}{' '}
                  / {formatFileSize(remoteTotalBytes ?? file.size_bytes)})
                </div>
                <p className='text-amber-800'>
                  Không phân tích XML chưa đầy đủ để tránh sai lệch cây toán tử.
                  Bấm nút bên dưới để tải toàn bộ tệp (giới hạn 2 MB) hoặc tải
                  nguyên tệp gốc.
                </p>
                <Button
                  type='button'
                  size='sm'
                  variant='outline'
                  disabled={remoteLoadingMore}
                  className='border-amber-300 bg-white text-xs'
                  onClick={() => void loadFullPlanForViewer()}
                >
                  {remoteLoadingMore
                    ? 'Đang tải toàn bộ Plan...'
                    : 'Tải toàn bộ Plan để dựng sơ đồ'}
                </Button>
              </div>
            ) : (
              <ExecutionPlanViewer
                rawText={effectiveText}
                title={file.filename}
              />
            )
          ) : effectiveText ? (
            <div className='font-mono text-xs'>
              {remoteIsDerivative && (
                <div className='mb-2 rounded border border-sky-200 bg-sky-50 px-2.5 py-1 font-sans text-[11px] text-sky-800'>
                  Bản trích xuất văn bản (derivative) từ tệp gốc — bấm Tải về để
                  nhận nguyên bytes gốc.
                </div>
              )}
              <table className='w-full border-collapse'>
                <tbody>
                  {shownLines.map((line, idx) => (
                    <tr key={idx} className='hover:bg-slate-100/80'>
                      <td className='w-10 pr-3 text-right text-slate-400 select-none'>
                        {idx + 1}
                      </td>
                      <td className='whitespace-pre text-slate-800'>
                        {line || ' '}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {hasMoreLines && (
                <div className='mt-2 flex items-center justify-center border-t border-slate-200 pt-2'>
                  <Button
                    type='button'
                    size='sm'
                    variant='outline'
                    className='h-7 bg-white text-xs'
                    onClick={() =>
                      setVisibleLines((v) => v + PREVIEW_PAGE_LINES)
                    }
                  >
                    Xem thêm {Math.min(PREVIEW_PAGE_LINES, totalLines - visibleLines)}{' '}
                    dòng ({totalLines - visibleLines} dòng còn lại)
                  </Button>
                </div>
              )}
              {!hasMoreLines && remoteHasMore && (
                <div className='mt-2 flex items-center justify-between border-t border-slate-200 pt-2 font-sans text-xs'>
                  <span className='text-amber-700'>
                    Còn dữ liệu trên máy chủ ({formatFileSize(remoteLoadedOffset)}{' '}
                    / {formatFileSize(remoteTotalBytes ?? file.size_bytes)})
                  </span>
                  <Button
                    type='button'
                    size='sm'
                    variant='outline'
                    disabled={remoteLoadingMore}
                    className='h-7 bg-white text-xs'
                    onClick={() => void loadMoreRemotePreview()}
                  >
                    {remoteLoadingMore ? 'Đang tải...' : 'Tải thêm (+64 KB)'}
                  </Button>
                </div>
              )}
            </div>
          ) : (
            <div className='p-4 text-xs leading-relaxed text-slate-600'>
              {file.note ||
                'Không hỗ trợ xem trước trực tiếp trên trình duyệt cho định dạng này.'}
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
