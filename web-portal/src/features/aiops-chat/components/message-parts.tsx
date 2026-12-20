import { createContext, useContext, useState, type ReactNode } from 'react'
import {
  ActionBarPrimitive,
  MessagePrimitive,
  useAuiState,
  type ToolCallMessagePartProps,
} from '@assistant-ui/react'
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
  Terminal,
  Wrench,
} from 'lucide-react'
import remarkGfm from 'remark-gfm'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

export interface SidePanelActions {
  openCatalogTab: (kind: 'json' | 'terminal' | 'diff' | 'jsonl') => void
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
      className={`size-7 text-slate-500 hover:text-slate-900 ${className}`}
      aria-label={label}
      title={label}
      onClick={async () => {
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
        <Check className='size-3.5 text-emerald-600' />
      ) : (
        <Copy className='size-3.5' />
      )}
    </Button>
  )
}

const POSITIVE_CELL_VALUES = new Set(['Bình thường', 'Ổn định', 'Sạch'])

function extractNodeText(node: ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(extractNodeText).join('')
  return ''
}

export function MarkdownText() {
  return (
    <MarkdownTextPrimitive
      remarkPlugins={[remarkGfm]}
      components={{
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
      className='max-w-none space-y-2 text-sm text-slate-800 [&_blockquote]:border-s-2 [&_blockquote]:border-slate-200 [&_blockquote]:ps-3 [&_blockquote]:text-slate-500 [&_code]:rounded [&_code]:bg-slate-100 [&_code]:px-0.5 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-xs [&_h3]:text-sm [&_h3]:font-semibold [&_h3]:text-slate-900 [&_pre]:overflow-x-auto [&_pre]:rounded-md [&_pre]:border [&_pre]:border-slate-200 [&_pre]:bg-slate-50 [&_pre]:p-3 [&_table]:my-2 [&_table]:w-full [&_table]:border-collapse [&_table]:text-xs [&_td]:border [&_td]:border-slate-200 [&_td]:px-2.5 [&_td]:py-1.5 [&_th]:border [&_th]:border-slate-200 [&_th]:bg-slate-50 [&_th]:px-2.5 [&_th]:py-1.5 [&_th]:text-start [&_th]:font-semibold [&_th]:text-slate-700 [&_ul]:list-disc [&_ul]:ps-5'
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

export function ToolCallCard(props: ToolCallMessagePartProps) {
  const { openTerminalCommand } = useContext(OpenSidePanelContext)
  const isError = props.isError || props.status?.type === 'incomplete'
  const isRunning = props.status?.type === 'running'
  const isCompletedSsh =
    props.toolName === 'ssh_exec' && !isError && !isRunning
  const [expanded, setExpanded] = useState(!isCompletedSsh)
  const cmdPreview = getCommandPreview(props.argsText)
  const resultText =
    typeof props.result === 'string'
      ? props.result
      : props.result != null
        ? JSON.stringify(props.result, null, 2)
        : ''

  return (
    <div className='group/tool my-1.5 overflow-hidden rounded-lg border border-slate-200 bg-white'>
      <div className='flex items-center justify-between gap-2 bg-slate-50/70 px-3 py-1.5'>
        <button
          type='button'
          className='flex min-w-0 flex-1 items-center gap-2 text-start text-xs font-medium text-slate-700'
          onClick={() => setExpanded((v) => !v)}
          aria-expanded={expanded}
        >
          {expanded ? (
            <ChevronDown className='size-3.5 shrink-0 text-slate-400' />
          ) : (
            <ChevronRight className='size-3.5 shrink-0 text-slate-400' />
          )}
          <Terminal className='size-3.5 shrink-0 text-slate-500' />
          <span className='shrink-0 font-mono'>{props.toolName}</span>
          {cmdPreview && (
            <span className='min-w-0 truncate font-mono text-[11px] font-normal text-slate-400'>
              · {cmdPreview}
            </span>
          )}
          <Badge
            variant='outline'
            className={
              isError
                ? 'shrink-0 border-rose-200 bg-rose-50 text-[10px] text-rose-700'
                : isRunning
                  ? 'shrink-0 border-amber-200 bg-amber-50 text-[10px] text-amber-700'
                  : 'shrink-0 border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
            }
          >
            {isError ? 'Lỗi' : isRunning ? 'Đang chạy' : 'Hoàn tất'}
          </Badge>
        </button>
        <div
          className={`flex shrink-0 items-center gap-1 ${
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
              className='h-6 gap-1 px-1.5 text-[11px] text-slate-600 hover:text-slate-900'
              onClick={() =>
                openTerminalCommand(
                  cmdPreview || props.toolName,
                  resultText,
                  isError
                )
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
      {expanded && (
        <div className='space-y-2 border-t border-slate-200 p-3 text-xs'>
          {props.argsText && (
            <div>
              <div className='mb-1 flex items-center gap-1 text-[11px] font-medium text-slate-500'>
                <Wrench className='size-3' />
                <span>Tham số đầu vào</span>
              </div>
              <pre className='overflow-x-auto rounded bg-slate-50 p-2 font-mono text-[11px] text-slate-800'>
                {props.argsText}
              </pre>
            </div>
          )}
          {resultText && (
            <div>
              <div className='mb-1 text-[11px] font-medium text-slate-500'>
                {isError ? 'Chi tiết lỗi' : 'Kết quả thực thi'}
              </div>
              <pre
                className={`max-h-64 overflow-auto rounded p-2 font-mono text-[11px] whitespace-pre-wrap ${
                  isError
                    ? 'border border-rose-200 bg-rose-50 text-rose-700'
                    : 'bg-slate-50 text-slate-800'
                }`}
              >
                {resultText}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export function ReasoningBlock({ text }: { text: string }) {
  const [open, setOpen] = useState(false)
  return (
    <div className='my-1.5 rounded-md border border-slate-200 bg-slate-50/70 px-3 py-1.5 text-xs'>
      <button
        type='button'
        className='flex w-full items-center gap-1.5 font-medium text-slate-600'
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        {open ? (
          <ChevronDown className='size-3.5' />
        ) : (
          <ChevronRight className='size-3.5' />
        )}
        <span>Quá trình suy luận</span>
      </button>
      {open && (
        <p className='mt-1.5 whitespace-pre-wrap text-slate-600'>{text}</p>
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
  const hasFilePart = useAuiState((s) =>
    s.message.content.some((p) => p.type === 'file')
  )
  if (!hasFilePart) return null

  return (
    <div className='mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2'>
      <div className='flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs'>
        <div className='flex min-w-0 items-center gap-2'>
          <BookOpenCheck className='size-4 shrink-0 text-emerald-600' />
          <div className='min-w-0'>
            <div className='font-medium leading-snug text-slate-900'>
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

      <div className='flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs'>
        <div className='flex min-w-0 items-center gap-2'>
          <ClipboardList className='size-4 shrink-0 text-sky-600' />
          <div className='min-w-0'>
            <div className='truncate font-medium text-slate-900'>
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
            toast.info('Đang mở xem trước thay đổi (Mock Vòng A)')
            openCatalogTab('diff')
          }}
        >
          <Play className='size-3 fill-current' />
          <span>Tiến hành</span>
        </Button>
      </div>
    </div>
  )
}

function UserTextPart({ text }: { text: string }) {
  const match = text.match(/^\[Target được chọn từ danh mục:\s*([^\]]+)\]\s*(.*)$/s)
  if (!match) {
    return <p className='whitespace-pre-wrap'>{text}</p>
  }
  const targets = match[1]
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)
  const body = match[2]

  return (
    <div className='space-y-1.5'>
      <div className='flex flex-wrap gap-1'>
        {targets.map((t) => (
          <Badge
            key={t}
            variant='outline'
            className='gap-1 border-slate-200 bg-white px-2 py-0 text-[11px] font-normal text-slate-700'
          >
            <AtSign className='size-3 text-slate-400' />
            <span>{t}</span>
          </Badge>
        ))}
      </div>
      {body && <p className='whitespace-pre-wrap'>{body}</p>}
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

export function AssistantMessageView() {
  return (
    <MessagePrimitive.Root className='group w-full border-b border-slate-100 bg-white px-4 py-4 md:px-6'>
      <div className='w-full'>
        <div className='mb-2 flex items-center justify-between gap-2'>
          <span className='text-xs font-semibold text-slate-700'>
            AIOps Qwen4
          </span>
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

        <div className='space-y-1 text-sm'>
          <MessagePrimitive.Parts
            components={{
              Text: MarkdownText,
              Reasoning: ReasoningBlock,
              File: FilePartCard,
              tools: {
                Fallback: ToolCallCard,
              },
            }}
          />
          <InlineAntigravityArtifacts />
        </div>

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
