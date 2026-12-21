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
import { computeSha256Hex } from '@/lib/file-library-api'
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

  useEffect(() => {
    setVisibleLines(PREVIEW_PAGE_LINES)
    setCopied(false)
    setComputedSha(null)
    setPlanViewMode('visual')
    if (file?.raw_bytes_text && !file.sha256) {
      let active = true
      void computeSha256Hex(file.raw_bytes_text).then((hex) => {
        if (active) setComputedSha(hex)
      })
      return () => {
        active = false
      }
    }
  }, [file])

  const allLines = useMemo(() => {
    if (!file?.raw_bytes_text) return []
    return file.raw_bytes_text.split('\n')
  }, [file?.raw_bytes_text])

  if (!file) return null

  const totalLines = allLines.length
  const shownLines = allLines.slice(0, visibleLines)
  const hasMoreLines = totalLines > visibleLines
  const shaDisplay = file.sha256 || computedSha
  const isSqlPlan =
    file.extension.toLowerCase() === '.sqlplan' ||
    (file.mime_type.includes('xml') &&
      (file.raw_bytes_text?.includes('ShowPlanXML') ?? false))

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
            {totalLines > 0 && <span>Tổng: {totalLines} dòng</span>}
            {shaDisplay && (
              <span className='font-mono'>
                SHA-256: {shaDisplay.slice(0, 16)}…
              </span>
            )}
          </DialogDescription>
        </DialogHeader>

        <div className='flex flex-wrap items-center justify-between gap-2 border-y border-slate-200 bg-slate-50/70 px-3 py-2 text-xs'>
          <span className='text-slate-600'>
            {file.preview_kind === 'text' && totalLines > 0
              ? hasMoreLines
                ? `Preview giới hạn ${shownLines.length}/${totalLines} dòng (không cắt tệp gốc)`
                : `Đang hiển thị toàn bộ ${totalLines} dòng`
              : 'Metadata tệp'}
          </span>
          <div className='flex items-center gap-1.5'>
            {isSqlPlan && file.raw_bytes_text && (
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
            {file.raw_bytes_text && (
              <>
                <Button
                  type='button'
                  size='sm'
                  variant='outline'
                  className='h-7 gap-1 bg-white px-2 text-xs'
                  onClick={async () => {
                    try {
                      await navigator.clipboard?.writeText(
                        file.raw_bytes_text ?? ''
                      )
                      setCopied(true)
                      toast.success('Đã sao chép toàn bộ nội dung gốc')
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
                <Button
                  type='button'
                  size='sm'
                  variant='outline'
                  className='h-7 gap-1 bg-white px-2 text-xs'
                  onClick={() =>
                    downloadTextAsOriginalFile(
                      file.filename,
                      file.raw_bytes_text ?? '',
                      file.mime_type
                    )
                  }
                >
                  <Download className='size-3' />
                  <span>Tải về</span>
                </Button>
              </>
            )}
          </div>
        </div>

        <div className='min-h-0 flex-1 overflow-auto rounded-md border border-slate-200 bg-slate-50 p-2'>
          {isSqlPlan && file.raw_bytes_text && planViewMode === 'visual' ? (
            <ExecutionPlanViewer
              rawText={file.raw_bytes_text}
              title={file.filename}
            />
          ) : file.preview_kind === 'text' && file.raw_bytes_text ? (
            <div className='font-mono text-xs'>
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
