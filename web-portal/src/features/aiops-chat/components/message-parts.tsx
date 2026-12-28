import {
  createContext,
  isValidElement,
  useContext,
  useState,
  type PropsWithChildren,
  type ReactNode,
} from 'react'
import {
  ActionBarPrimitive,
  MessagePrimitive,
  useAuiState,
  useMessagePartText,
  type ToolCallMessagePartProps,
} from '@assistant-ui/react'
import { useOpenCodeThreadState } from '@assistant-ui/react-opencode'
import { MarkdownTextPrimitive } from '@assistant-ui/react-markdown'
import {
  AlertCircle,
  AtSign,
  BookOpenCheck,
  Check,
  ChevronDown,
  ChevronRight,
  ClipboardList,
  Copy,
  FileText,
  PanelRightOpen,
  Play,
} from 'lucide-react'
import remarkGfm from 'remark-gfm'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  downloadTextAsOriginalFile,
  FilePreviewDialog,
} from '@/components/file-preview-dialog'
import { formatFileSize } from '@/features/aiops-chat/hooks/use-chat-attachments'
import { IS_ROUND_A_MOCK } from '@/lib/opencode-client'
import {
  INITIAL_SYNTHETIC_FILE_LIBRARY,
  type FileAssetRecord,
} from '@/mocks/file-library-fixtures'
import type { PanelTabKind } from './evidence-side-panel'
import {
  formatExactLocalDateTime,
  formatRelativeResponseTime,
  resolveAssistantTimestampInfo,
  useRelativeNowMs,
  type AssistantMessageTimeInfo,
  type ResolvedAssistantTimestamp,
} from '../utils/relative-time'

export interface SidePanelActions {
  openCatalogTab: (kind: PanelTabKind) => void
  openTerminalCommand: (
    command: string,
    output: string,
    isError?: boolean
  ) => void
}

export const OpenSidePanelContext = createContext<SidePanelActions>({
  openCatalogTab: () => {},
  openTerminalCommand: () => {},
})

function CopyIconButton({
  text,
  label,
  className = '',
}: {
  text: string
  label: string
  className?: string
}) {
  const [copied, setCopied] = useState(false)
  return (
    <Button
      type='button'
      variant='ghost'
      size='icon'
      className={`size-6 text-slate-400 hover:text-slate-900 ${className}`}
      aria-label={label}
      title={label}
      onClick={async (e) => {
        e.stopPropagation()
        try {
          if (navigator.clipboard?.writeText) {
            await navigator.clipboard.writeText(text)
          }
          setCopied(true)
          toast.success('Đã sao chép vào bộ nhớ tạm')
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
    </Button>
  )
}

const POSITIVE_CELL_VALUES = new Set(['Bình thường', 'Ổn định', 'Sạch'])

function extractNodeText(node: ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(extractNodeText).join('')
  if (isValidElement<{ children?: ReactNode }>(node)) {
    return extractNodeText(node.props.children)
  }
  return ''
}

function formatByteSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function CodeBlockWithCopy({
  children,
}: {
  children?: ReactNode
}) {
  const [copied, setCopied] = useState(false)
  const rawText = extractNodeText(children).replace(/\n$/, '')
  const lineCount = rawText ? rawText.split('\n').length : 0
  const byteCount = rawText ? new TextEncoder().encode(rawText).length : 0

  return (
    <div className='my-2 overflow-hidden rounded-md border border-slate-200 bg-slate-50'>
      <div className='flex items-center justify-between gap-2 border-b border-slate-200/80 bg-slate-100/70 px-3 py-1 text-[11px] text-slate-500'>
        <span className='font-mono'>
          {lineCount} dòng · {formatByteSize(byteCount)}
        </span>
        <button
          type='button'
          className='inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-slate-600 transition-colors hover:bg-white hover:text-slate-900'
          aria-label='Copy khối mã'
          onClick={async (e) => {
            e.stopPropagation()
            try {
              if (navigator.clipboard?.writeText) {
                await navigator.clipboard.writeText(rawText)
              }
              setCopied(true)
              setTimeout(() => setCopied(false), 1500)
            } catch {
              toast.error('Không thể sao chép trong ngữ cảnh hiện tại')
            }
          }}
        >
          {copied ? (
            <>
              <Check className='size-3 text-emerald-600' />
              <span className='text-emerald-700'>Đã copy</span>
            </>
          ) : (
            <>
              <Copy className='size-3' />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <pre className='overflow-x-auto p-3 font-mono text-xs text-slate-800'>
        {children}
      </pre>
    </div>
  )
}

export function MarkdownText() {
  return (
    <MarkdownTextPrimitive
      remarkPlugins={[remarkGfm]}
      components={{
        pre: ({ children }) => <CodeBlockWithCopy>{children}</CodeBlockWithCopy>,
        td: ({ children, ...rest }) => {
          const raw = extractNodeText(children).trim()
          if (POSITIVE_CELL_VALUES.has(raw)) {
            return (
              <td {...rest}>
                <span className='inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700'>
                  <span className='size-1.5 rounded-full bg-emerald-500' />
                  <span>{raw}</span>
                </span>
              </td>
            )
          }
          return <td {...rest}>{children}</td>
        },
      }}
      className='max-w-none space-y-2 text-sm text-slate-800 [&_blockquote]:border-s-2 [&_blockquote]:border-slate-200 [&_blockquote]:ps-3 [&_blockquote]:text-slate-500 [&_code]:rounded [&_code]:bg-slate-100/90 [&_code]:px-1 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-[12px] [&_h3]:text-sm [&_h3]:font-semibold [&_h3]:text-slate-900 [&_pre]:overflow-x-auto [&_pre]:px-3 [&_pre]:py-2 [&_pre]:text-xs [&_pre]:leading-relaxed [&_pre_code]:bg-transparent [&_pre_code]:p-0 [&_table]:my-2 [&_table]:w-full [&_table]:border-collapse [&_table]:text-xs [&_td]:border [&_td]:border-slate-200 [&_td]:px-2.5 [&_td]:py-1.5 [&_th]:border [&_th]:border-slate-200 [&_th]:bg-slate-50 [&_th]:px-2.5 [&_th]:py-1.5 [&_th]:text-start [&_th]:font-semibold [&_th]:text-slate-700 [&_ul]:list-disc [&_ul]:ps-5'
    />
  )
}

function getCommandPreview(argsText?: string): string {
  if (!argsText) return ''
  try {
    const parsed = JSON.parse(argsText) as Record<string, unknown>
    if (typeof parsed.command === 'string') return parsed.command
    if (typeof parsed.query === 'string') return parsed.query
    if (typeof parsed.host === 'string') return parsed.host
  } catch {
    // ignore
  }
  return ''
}

const ConsolidatedToolRunContext = createContext<{
  expandedRuns: Record<number, boolean>
  toggleRun: (runKey: number, currentExpanded: boolean) => void
}>({
  expandedRuns: {},
  toggleRun: () => {},
})

function isIgnorableGapPart(part: { type: string; text?: unknown }): boolean {
  if (part.type === 'reasoning') return true
  if (part.type === 'text' && !String(part.text ?? '').trim()) return true
  return false
}

export function FlatToolGroup({
  startIndex,
  endIndex,
  children,
}: PropsWithChildren<{ startIndex: number; endIndex: number }>) {
  const { expandedRuns, toggleRun } = useContext(ConsolidatedToolRunContext)
  const runInfo = useAuiState((s) => {
    const content = s.message.content
    let firstStart = startIndex
    while (firstStart > 0) {
      const prev = content[firstStart - 1]
      if (prev.type === 'tool-call' || isIgnorableGapPart(prev)) {
        firstStart -= 1
      } else {
        break
      }
    }
    while (
      firstStart < startIndex &&
      content[firstStart].type !== 'tool-call'
    ) {
      firstStart += 1
    }

    let lastEnd = endIndex
    while (lastEnd + 1 < content.length) {
      const next = content[lastEnd + 1]
      if (next.type === 'tool-call' || isIgnorableGapPart(next)) {
        lastEnd += 1
      } else {
        break
      }
    }

    const summaryKey = content
      .slice(firstStart, lastEnd + 1)
      .filter((p) => p.type === 'tool-call')
      .map(
        (p) =>
          `${p.toolName}:${p.isError ? 'e' : p.result === undefined ? 'r' : 'd'}`
      )
      .join('|')

    return `${firstStart}::${summaryKey}`
  })

  const [firstStartStr, summaryKey = ''] = runInfo.split('::')
  const firstStart = Number(firstStartStr)
  const isRunLeader = startIndex === firstStart

  const items = summaryKey ? summaryKey.split('|') : []
  const count = items.length
  const parsed = items.map((s) => {
    const [name, st] = s.split(':')
    return { name, st }
  })
  const hasRunning = parsed.some((p) => p.st === 'r')
  const hasError = parsed.some((p) => p.st === 'e')
  const expanded =
    firstStart in expandedRuns
      ? expandedRuns[firstStart]
      : hasRunning || hasError

  const firstTool = parsed[0]?.name ?? 'công cụ'
  const allSameTool = parsed.every((p) => p.name === firstTool)
  const labelTool = allSameTool ? firstTool : 'công cụ'

  const summaryText = hasRunning
    ? `Chi tiết thực thi / Tool logs · Đang chạy ${count} lệnh ${labelTool}`
    : hasError
      ? `Chi tiết thực thi / Tool logs · ${count} lệnh ${labelTool} · Có lỗi`
      : `Chi tiết thực thi / Tool logs · ${count} lệnh ${labelTool} · Hoàn tất`

  if (!isRunLeader) {
    if (!expanded) return null
    return (
      <div className='space-y-1.5 border-l border-slate-200 pl-4'>
        {children}
      </div>
    )
  }

  return (
    <div className='my-1'>
      <button
        type='button'
        onClick={() => toggleRun(firstStart, expanded)}
        aria-expanded={expanded}
        className={`inline-flex items-center gap-1 py-0.5 text-xs transition-colors ${
          hasError
            ? 'text-rose-600 hover:text-rose-800'
            : 'text-slate-500 hover:text-slate-800'
        }`}
      >
        <span>{summaryText}</span>
        {expanded ? (
          <ChevronDown className='size-3.5 text-slate-400' />
        ) : (
          <ChevronRight className='size-3.5 text-slate-400' />
        )}
      </button>

      {expanded && (
        <div className='mt-1.5 space-y-1.5 border-l border-slate-200 pl-4'>
          {children}
        </div>
      )}
    </div>
  )
}

export function ToolCallCard(props: ToolCallMessagePartProps) {
  const { openTerminalCommand } = useContext(OpenSidePanelContext)
  const isError = props.isError || props.status?.type === 'incomplete'
  const isRunning = props.status?.type === 'running'
  const [expanded, setExpanded] = useState(isError)
  const cmdPreview = getCommandPreview(props.argsText) || props.toolName
  const resultText =
    typeof props.result === 'string'
      ? props.result
      : props.result != null
        ? JSON.stringify(props.result, null, 2)
        : ''

  return (
    <div className='group/tool'>
      <div className='flex items-center justify-between gap-2 py-0.5'>
        <button
          type='button'
          className='flex min-w-0 flex-1 items-center gap-1.5 text-start font-mono text-xs text-slate-600 hover:text-slate-900'
          onClick={() => setExpanded((v) => !v)}
          aria-expanded={expanded}
        >
          <span
            className={`size-1.5 shrink-0 rounded-full ${
              isError
                ? 'bg-rose-500'
                : isRunning
                  ? 'bg-amber-500'
                  : 'bg-emerald-500'
            }`}
          />
          <span className='truncate'>{cmdPreview}</span>
          {expanded ? (
            <ChevronDown className='size-3 shrink-0 text-slate-400' />
          ) : (
            <ChevronRight className='size-3 shrink-0 text-slate-400' />
          )}
        </button>

        <div
          className={`flex shrink-0 items-center gap-0.5 ${
            expanded
              ? 'opacity-100'
              : 'opacity-0 transition-opacity group-hover/tool:opacity-100'
          }`}
        >
          {resultText && (
            <Button
              type='button'
              variant='ghost'
              size='sm'
              className='h-6 gap-1 px-1.5 text-[11px] text-slate-500 hover:text-slate-900'
              onClick={() =>
                openTerminalCommand(cmdPreview, resultText, isError)
              }
            >
              <PanelRightOpen className='size-3' />
              <span className='hidden sm:inline'>Xem ở tab bên phải</span>
            </Button>
          )}
          {resultText && (
            <CopyIconButton
              text={resultText}
              label={`Sao chép kết quả công cụ ${props.toolName}`}
            />
          )}
        </div>
      </div>

      {expanded && resultText && (
        <pre
          className={`mt-1 max-h-48 overflow-auto border-l border-slate-200 pl-3 font-mono text-[11px] whitespace-pre-wrap ${
            isError ? 'text-rose-700' : 'text-slate-600'
          }`}
        >
          {resultText}
        </pre>
      )}
    </div>
  )
}

export function ReasoningBlock({ text }: { text: string }) {
  const [open, setOpen] = useState(false)
  if (!text?.trim()) return null
  return (
    <div className='my-0.5'>
      <button
        type='button'
        className='inline-flex items-center gap-1 py-0.5 text-xs text-slate-500 hover:text-slate-800'
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        <span>Quá trình suy luận</span>
        {open ? (
          <ChevronDown className='size-3.5 text-slate-400' />
        ) : (
          <ChevronRight className='size-3.5 text-slate-400' />
        )}
      </button>
      {open && (
        <p className='mt-1 border-l border-slate-200 pl-4 text-xs whitespace-pre-wrap text-slate-500'>
          {text}
        </p>
      )}
    </div>
  )
}

export function FilePartCard({
  filename,
  mimeType,
}: {
  filename?: string
  mimeType?: string
}) {
  const { openCatalogTab } = useContext(OpenSidePanelContext)
  return (
    <div
      role='button'
      tabIndex={0}
      onClick={() => openCatalogTab('json')}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          openCatalogTab('json')
        }
      }}
      className='my-1.5 flex cursor-pointer flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs hover:bg-slate-100/70'
    >
      <div className='flex items-center gap-2'>
        <FileText className='size-3.5 text-slate-500' />
        <span className='font-medium text-slate-800'>
          {filename || 'Tệp đính kèm'}
        </span>
        {mimeType && (
          <Badge
            variant='outline'
            className='border-slate-200 bg-white text-[10px] text-slate-600'
          >
            {mimeType}
          </Badge>
        )}
      </div>
      <Button
        type='button'
        size='sm'
        variant='outline'
        className='h-7 border-slate-200 bg-white px-2.5 text-xs'
        onClick={(e) => {
          e.stopPropagation()
          openCatalogTab('json')
        }}
      >
        Mở xem
      </Button>
    </div>
  )
}

function InlineAntigravityArtifacts() {
  const { openCatalogTab } = useContext(OpenSidePanelContext)
  const [previewArtifact, setPreviewArtifact] =
    useState<FileAssetRecord | null>(null)
  const filePartCount = useAuiState(
    (s) => s.message.content.filter((p) => p.type === 'file').length
  )
  if (filePartCount === 0) return null

  const syntheticOutputs = IS_ROUND_A_MOCK
    ? INITIAL_SYNTHETIC_FILE_LIBRARY.filter(
        (f) => f.direction === 'output'
      ).slice(0, 2)
    : []

  return (
    <div className='mt-2 space-y-2'>
      {!IS_ROUND_A_MOCK && (
        <div className='flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs'>
          <span className='text-slate-600'>
            Có {filePartCount} tệp / artifact đính kèm trong phản hồi này
          </span>
          <div className='flex items-center gap-1.5'>
            <Button
              type='button'
              size='sm'
              variant='outline'
              className='h-7 border-slate-200 bg-white px-2.5 text-xs'
              onClick={() => openCatalogTab('files')}
            >
              Tệp hội thoại
            </Button>
            <Button
              type='button'
              size='sm'
              variant='outline'
              className='h-7 border-slate-200 bg-white px-2.5 text-xs'
              onClick={() => openCatalogTab('report')}
            >
              So sánh Plan
            </Button>
          </div>
        </div>
      )}

      {IS_ROUND_A_MOCK && syntheticOutputs.length > 0 && (
        <div className='grid grid-cols-1 gap-2 sm:grid-cols-2'>
          {syntheticOutputs.map((art) => (
            <div
              key={art.id}
              className='flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs'
            >
              <div className='flex min-w-0 items-center gap-2'>
                <FileText className='size-4 shrink-0 text-sky-600' />
                <div className='min-w-0'>
                  <div className='truncate font-mono leading-snug font-medium text-slate-900'>
                    {art.filename}
                  </div>
                  <div className='text-[11px] text-slate-500'>
                    Đầu ra AI · {art.extension} ·{' '}
                    {formatFileSize(art.size_bytes)}
                  </div>
                </div>
              </div>
              <div className='flex shrink-0 items-center gap-1'>
                <Button
                  type='button'
                  size='sm'
                  variant='outline'
                  className='h-7 border-slate-200 bg-white px-2 text-xs'
                  onClick={() => setPreviewArtifact(art)}
                >
                  Xem
                </Button>
                {art.raw_bytes_text && (
                  <Button
                    type='button'
                    size='sm'
                    variant='outline'
                    className='h-7 border-slate-200 bg-white px-2 text-xs'
                    onClick={() =>
                      downloadTextAsOriginalFile(
                        art.filename,
                        art.raw_bytes_text ?? '',
                        art.mime_type
                      )
                    }
                  >
                    Tải
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {IS_ROUND_A_MOCK && (
        <div className='grid grid-cols-1 gap-2 sm:grid-cols-2'>
        <div className='flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs'>
          <div className='flex min-w-0 items-center gap-2'>
            <BookOpenCheck className='size-4 shrink-0 text-emerald-600' />
            <div className='min-w-0'>
              <div className='leading-snug font-medium text-slate-900'>
                Báo cáo kiểm tra · Walkthrough
              </div>
              <div className='text-[11px] text-slate-500'>
                Tổng hợp đĩa & dịch vụ Lab-01
              </div>
            </div>
          </div>
          <Button
            type='button'
            size='sm'
            variant='outline'
            className='h-7 shrink-0 border-slate-200 bg-white px-2.5 text-xs'
            onClick={() => openCatalogTab('json')}
          >
            Mở xem
          </Button>
        </div>

        <div className='flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs sm:col-span-2'>
          <div className='flex min-w-0 items-center gap-2'>
            <BookOpenCheck className='size-4 shrink-0 text-indigo-600' />
            <div className='min-w-0'>
              <div className='leading-snug font-medium text-slate-900'>
                Báo cáo tối ưu SP & So sánh Execution Plan
              </div>
              <div className='text-[11px] text-slate-500'>
                Đối chiếu Before/After .sqlplan, hiệu năng & tệp chứng minh
              </div>
            </div>
          </div>
          <Button
            type='button'
            size='sm'
            variant='outline'
            className='h-7 shrink-0 border-slate-200 bg-white px-2.5 text-xs'
            onClick={() => openCatalogTab('report')}
          >
            So sánh Plan
          </Button>
        </div>

      <div className='flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs'>
        <div className='flex min-w-0 items-center gap-2'>
          <ClipboardList className='size-4 shrink-0 text-sky-600' />
          <div className='min-w-0'>
            <div className='leading-snug font-medium text-slate-900'>
              Kế hoạch xử lý
            </div>
            <div className='text-[11px] text-slate-500'>
              2 thay đổi cấu hình đề xuất
            </div>
          </div>
        </div>
          <Button
            type='button'
            size='sm'
            className='h-7 shrink-0 gap-1 bg-slate-900 px-2.5 text-xs text-white hover:bg-slate-800'
            onClick={() => {
              openCatalogTab('files')
            }}
          >
            <Play className='size-3 fill-current' />
            <span>Tệp hội thoại</span>
          </Button>
        </div>
      </div>
      )}

      <FilePreviewDialog
        file={previewArtifact}
        open={Boolean(previewArtifact)}
        onOpenChange={(open) => {
          if (!open) setPreviewArtifact(null)
        }}
      />
    </div>
  )
}

function extractDisplayNameFromTargetToken(raw: string): string {
  const withoutId = raw.replace(/\s*\[(?:system|group):[^\]]+\]\s*$/, '').trim()
  const parenIdx = withoutId.indexOf(' (')
  return (parenIdx > 0 ? withoutId.slice(0, parenIdx) : withoutId).trim()
}

function renderInlineMentions(
  text: string,
  mentionNames: string[]
): ReactNode {
  if (!mentionNames.length) return text
  const sorted = [...new Set(mentionNames)]
    .filter(Boolean)
    .sort((a, b) => b.length - a.length)
  if (!sorted.length) return text

  const escaped = sorted.map((n) =>
    n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  )
  const re = new RegExp(`(@(?:${escaped.join('|')}))(?=\\s|$|[.,!?;:])`, 'g')
  const parts = text.split(re)
  return parts.map((part, idx) => {
    if (part.startsWith('@') && sorted.includes(part.slice(1))) {
      return (
        <span
          key={`${idx}-${part}`}
          className='inline-flex items-center rounded border border-sky-200 bg-sky-50 px-1.5 py-0 text-xs font-medium text-sky-800'
        >
          {part}
        </span>
      )
    }
    return part
  })
}

interface ParsedAttachmentChip {
  label: string
  tooltip: string
}

function parseAttachmentChips(rawList: string): ParsedAttachmentChip[] {
  const entries = rawList
    .split(/\),\s*/)
    .map((s) => s.trim())
    .filter(Boolean)
    .map((s) => (s.endsWith(')') ? s : `${s})`))

  return entries.map((entry) => {
    const m = entry.match(/^(.+?)\s*\(([^)]+)\)\s*$/)
    if (!m) return { label: entry, tooltip: entry }
    const name = m[1].trim()
    const metaParts = m[2]
      .split(',')
      .map((p) => p.trim())
      .filter(Boolean)
    const size = metaParts.find(
      (p) => !p.startsWith('id=') && !p.startsWith('workspace=') && !p.startsWith('đọc qua')
    )
    const extraMeta = metaParts.filter(
      (p) => p.startsWith('id=') || p.startsWith('workspace=') || p.startsWith('đọc qua')
    )
    return {
      label: size ? `${name} · ${size}` : name,
      tooltip: extraMeta.length > 0 ? extraMeta.join(' · ') : entry,
    }
  })
}

function extractInjectedReadToolLogs(input: string): {
  toolLogs: string[]
  cleanText: string
} {
  const toolLogs: string[] = []
  let cleanText = input

  // Strip OpenCode injected "Called the Read tool with the following input: ... </content>" blocks
  const readToolWithContentRe =
    /Called the Read tool with the following input:\s*\{[\s\S]*?<\/content>\s*/g
  cleanText = cleanText.replace(readToolWithContentRe, (match) => {
    toolLogs.push(match.trim())
    return ''
  })

  // Also strip standalone "Called the Read tool with the following input: {...}" when OpenCode splits it into a separate part
  const standaloneReadRe =
    /Called the Read tool with the following input:\s*\{[^\n]*\}\s*/g
  cleanText = cleanText.replace(standaloneReadRe, (match) => {
    toolLogs.push(match.trim())
    return ''
  })

  // Also catch standalone <path>...</path><type>file</type><content>...</content> blocks if any
  const xmlBlockRe = /<path>[\s\S]*?<\/content>\s*/g
  cleanText = cleanText.replace(xmlBlockRe, (match) => {
    toolLogs.push(match.trim())
    return ''
  })

  return { toolLogs, cleanText: cleanText.trim() }
}

function UserTextPart({ text }: { text: string }) {
  const [showToolLogs, setShowToolLogs] = useState(false)
  const { toolLogs, cleanText } = extractInjectedReadToolLogs(text)

  let remaining = cleanText
  const targetMatch = remaining.match(
    /^\[Target được chọn từ danh mục:\s*([^\]]+)\]\s*(.*)$/s
  )
  const rawTargets = targetMatch
    ? targetMatch[1]
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean)
    : []
  if (targetMatch) {
    remaining = targetMatch[2]
  }

  const fileMatch = remaining.match(
    /^\[Tệp đính kèm(?:\s*\([^)]+\))?:\s*([^\]]+)\]\s*(.*)$/s
  )
  const files = fileMatch ? parseAttachmentChips(fileMatch[1]) : []
  if (fileMatch) {
    remaining = fileMatch[2]
  }

  const inlineMentionNames = rawTargets
    .map(extractDisplayNameFromTargetToken)
    .filter(Boolean)
  const fallbackBadges = rawTargets.filter((raw) => {
    const name = extractDisplayNameFromTargetToken(raw)
    return !name || !remaining.includes(`@${name}`)
  })

  if (
    rawTargets.length === 0 &&
    files.length === 0 &&
    toolLogs.length === 0
  ) {
    return <p className='whitespace-pre-wrap'>{text}</p>
  }

  return (
    <div className='space-y-1.5'>
      {(fallbackBadges.length > 0 || files.length > 0) && (
        <div className='flex flex-wrap gap-1.5'>
          {fallbackBadges.map((t) => (
            <Badge
              key={t}
              variant='outline'
              className='gap-1 border-slate-200 bg-white px-2 py-0.5 text-[11px] font-normal text-slate-700'
            >
              <AtSign className='size-3 text-slate-400' />
              <span>{t.replace(/\s*\[(?:system|group):[^\]]+\]\s*$/, '')}</span>
            </Badge>
          ))}
          {files.map((f, idx) => (
            <Badge
              key={`${f.label}-${idx}`}
              variant='outline'
              title={f.tooltip}
              className='cursor-help gap-1.5 border-slate-200 bg-white px-2 py-0.5 text-[11px] font-normal text-slate-700'
            >
              <FileText className='size-3 shrink-0 text-slate-400' />
              <span>{f.label}</span>
            </Badge>
          ))}
        </div>
      )}
      {toolLogs.length > 0 && (
        <div>
          <button
            type='button'
            onClick={() => setShowToolLogs((v) => !v)}
            aria-expanded={showToolLogs}
            className='inline-flex items-center gap-1 py-0.5 text-[11px] text-slate-500 transition-colors hover:text-slate-800'
          >
            <span>
              Chi tiết thực thi / Tool logs ({toolLogs.length} tệp đã nạp)
            </span>
            {showToolLogs ? (
              <ChevronDown className='size-3 text-slate-400' />
            ) : (
              <ChevronRight className='size-3 text-slate-400' />
            )}
          </button>
          {showToolLogs && (
            <pre className='mt-1 max-h-48 overflow-auto rounded-md border border-slate-200 bg-white p-2 font-mono text-[11px] whitespace-pre-wrap text-slate-600'>
              {toolLogs.join('\n\n')}
            </pre>
          )}
        </div>
      )}
      {remaining && (
        <p className='whitespace-pre-wrap'>
          {renderInlineMentions(remaining, inlineMentionNames)}
        </p>
      )}
    </div>
  )
}

export function UserMessageView() {
  const isEmpty = useAuiState((s) =>
    s.message.content.every(
      (p) => p.type !== 'text' || !String(p.text ?? '').trim()
    )
  )
  if (isEmpty) return null

  return (
    <MessagePrimitive.Root className='flex w-full justify-end px-4 py-2 md:px-6'>
      <div className='max-w-[75%] rounded-2xl bg-slate-100 px-4 py-2.5 text-sm text-slate-900'>
        <MessagePrimitive.Parts
          components={{
            Text: UserTextPart,
          }}
        />
      </div>
    </MessagePrimitive.Root>
  )
}

const HiddenReasoningPart = () => null

function LiveRuntimeStatusLine() {
  const statusLabel = useAuiState((s) => {
    const status = s.message.status
    if (!status) return null
    if (status.type === 'requires-action') {
      return 'Đang chờ xác nhận...'
    }
    if (status.type !== 'running') return null
    const runningTool = s.message.content.find(
      (p) => p.type === 'tool-call' && p.result === undefined
    )
    if (runningTool && runningTool.type === 'tool-call') {
      const name = runningTool.toolName.toLowerCase()
      if (
        name.includes('websearch') ||
        name.includes('web_search') ||
        name.includes('exa')
      ) {
        return 'Đang tìm kiếm...'
      }
      return 'Đang thực thi...'
    }
    return 'Đang phân tích...'
  })

  if (!statusLabel) return null

  return (
    <div
      role='status'
      aria-live='polite'
      className='mt-1 inline-flex items-center gap-1.5 text-xs text-slate-500'
    >
      <span className='size-1.5 animate-pulse rounded-full bg-sky-500' />
      <span>{statusLabel}</span>
    </div>
  )
}

const CompactionPartIdsContext = createContext<Set<string>>(new Set())

export function isCompactionMessageInfo(info: unknown): boolean {
  if (!info || typeof info !== 'object') return false
  const m = info as { summary?: unknown; mode?: unknown; agent?: unknown }
  return (
    m.summary === true ||
    m.mode === 'compaction' ||
    m.agent === 'compaction'
  )
}

function AssistantTextPart() {
  const compactionPartIds = useContext(CompactionPartIdsContext)
  const part = useMessagePartText() as { id?: string }
  if (part?.id && compactionPartIds.has(part.id)) {
    return null
  }
  return <MarkdownText />
}

function CompactionCollapsedNotice({
  texts,
}: {
  texts: string[]
}) {
  const [expanded, setExpanded] = useState(false)
  return (
    <div className='my-1.5 rounded-md border border-slate-200 bg-slate-50/80 px-3 py-2 text-xs text-slate-600'>
      <div className='flex flex-wrap items-center justify-between gap-2'>
        <span className='font-medium text-slate-700'>
          Đã nén ngữ cảnh hội thoại (Compaction nội bộ)
        </span>
        {texts.length > 0 && (
          <button
            type='button'
            onClick={() => setExpanded((v) => !v)}
            className='inline-flex items-center gap-1 text-[11px] font-medium text-slate-600 hover:text-slate-900'
          >
            <span>{expanded ? 'Ẩn tóm tắt nội bộ' : 'Xem tóm tắt nội bộ'}</span>
            {expanded ? (
              <ChevronDown className='size-3' />
            ) : (
              <ChevronRight className='size-3' />
            )}
          </button>
        )}
      </div>
      {expanded && texts.length > 0 && (
        <pre className='mt-2 max-h-64 overflow-auto rounded border border-slate-200 bg-white p-2.5 font-mono text-[11px] whitespace-pre-wrap text-slate-600'>
          {texts.join('\n\n')}
        </pre>
      )}
    </div>
  )
}

function AssistantResponseTimestamp({
  info,
}: {
  info: ResolvedAssistantTimestamp | null
}) {
  const nowMs = useRelativeNowMs()
  if (!info) return null
  const rel = formatRelativeResponseTime(info.timestampMs, nowMs)
  const label = info.kind === 'started' ? `Bắt đầu ${rel}` : rel
  const exact = formatExactLocalDateTime(info.timestampMs)
  const tooltip =
    info.kind === 'started' ? `Bắt đầu: ${exact}` : `Hoàn tất: ${exact}`

  return (
    <span
      tabIndex={0}
      title={tooltip}
      aria-label={tooltip}
      data-testid='assistant-response-timestamp'
      className='cursor-default whitespace-nowrap text-[11px] text-slate-400 outline-none hover:text-slate-600 focus-visible:text-slate-600 focus-visible:underline'
    >
      {label}
    </span>
  )
}

export function AssistantMessageView() {
  const [expandedRuns, setExpandedRuns] = useState<Record<number, boolean>>({})
  const toggleRun = (runKey: number, currentExpanded: boolean) => {
    setExpandedRuns((prev) => ({ ...prev, [runKey]: !currentExpanded }))
  }
  const threadState = useOpenCodeThreadState()
  const messageStatusType = useAuiState((s) => s.message.status?.type)
  const opencodeMeta = useAuiState(
    (s) =>
      s.message.metadata?.custom?.opencode as
        | {
            originalMessage?: {
              id?: string
              summary?: boolean
              mode?: string
              agent?: string
              time?: { created?: unknown; completed?: unknown } | null
              error?: unknown
              finish?: unknown
            }
            parts?: Array<{
              id?: string
              messageID?: string
              type?: string
              text?: string
            }>
          }
        | undefined
  )

  const isWholeMessageCompaction = isCompactionMessageInfo(
    opencodeMeta?.originalMessage
  )
  const compactionPartIds = new Set<string>()
  const compactionTexts: string[] = []
  const partMessagesInfo: AssistantMessageTimeInfo[] = []
  let hasCompactionPart = isWholeMessageCompaction

  for (const p of opencodeMeta?.parts ?? []) {
    if (p.type === 'compaction') {
      hasCompactionPart = true
    }
    const msgInfo = p.messageID
      ? threadState.messagesById[p.messageID]?.info
      : undefined
    if (msgInfo) {
      partMessagesInfo.push(msgInfo as AssistantMessageTimeInfo)
    }
    const isFromCompactionMsg =
      isWholeMessageCompaction || isCompactionMessageInfo(msgInfo)
    if (isFromCompactionMsg && p.type === 'text') {
      if (p.id) compactionPartIds.add(p.id)
      if (typeof p.text === 'string' && p.text.trim()) {
        compactionTexts.push(p.text.trim())
      }
    }
  }

  const responseTimestamp = resolveAssistantTimestampInfo({
    messageStatusType,
    originalMessage: opencodeMeta?.originalMessage,
    partMessagesInfo,
  })

  return (
    <MessagePrimitive.Root className='group w-full border-b border-slate-100 bg-white px-4 py-4 md:px-6'>
      <div className='w-full'>
        <div className='mb-1.5 flex items-center justify-between gap-2'>
          <span className='text-xs font-semibold text-slate-700'>
            AIOps Qwen4
          </span>
          <div className='flex shrink-0 items-center gap-1.5'>
            <AssistantResponseTimestamp info={responseTimestamp} />
            <ActionBarPrimitive.Root className='flex items-center gap-1'>
              <ActionBarPrimitive.Copy asChild>
                <Button
                  type='button'
                  variant='ghost'
                  size='icon'
                  className='size-7 text-slate-400 hover:text-slate-900'
                  aria-label='Sao chép phản hồi'
                  title='Sao chép phản hồi'
                >
                  <Copy className='size-3.5' />
                </Button>
              </ActionBarPrimitive.Copy>
            </ActionBarPrimitive.Root>
          </div>
        </div>

        <CompactionPartIdsContext.Provider value={compactionPartIds}>
          <ConsolidatedToolRunContext.Provider value={{ expandedRuns, toggleRun }}>
            <div className='space-y-1 text-sm'>
              {hasCompactionPart && (
                <CompactionCollapsedNotice texts={compactionTexts} />
              )}
              {!isWholeMessageCompaction && (
                <MessagePrimitive.Parts
                  components={{
                    Text: AssistantTextPart,
                    Reasoning: HiddenReasoningPart,
                    File: FilePartCard,
                    ToolGroup: FlatToolGroup,
                    tools: {
                      Fallback: ToolCallCard,
                    },
                  }}
                />
              )}
              <LiveRuntimeStatusLine />
              <InlineAntigravityArtifacts />
            </div>
          </ConsolidatedToolRunContext.Provider>
        </CompactionPartIdsContext.Provider>

        <MessagePrimitive.Error>
          <div className='mt-2 flex items-start gap-2 rounded-md border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-700'>
            <AlertCircle className='mt-0.5 size-4 shrink-0' />
            <span>
              Phiên xử lý gặp lỗi hoặc đã bị dừng. Kiểm tra thông tin chi tiết
              trong kết quả công cụ hoặc thử gửi lại.
            </span>
          </div>
        </MessagePrimitive.Error>
      </div>
    </MessagePrimitive.Root>
  )
}
