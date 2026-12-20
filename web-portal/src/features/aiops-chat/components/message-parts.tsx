import { useState } from 'react'
import {
  ActionBarPrimitive,
  MessagePrimitive,
  type ToolCallMessagePartProps,
} from '@assistant-ui/react'
import { MarkdownTextPrimitive } from '@assistant-ui/react-markdown'
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  FileText,
  Terminal,
  Wrench,
} from 'lucide-react'
import remarkGfm from 'remark-gfm'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

function CopyIconButton({
  text,
  label,
}: {
  text: string
  label: string
}) {
  const [copied, setCopied] = useState(false)
  return (
    <Button
      type='button'
      variant='ghost'
      size='icon'
      className='size-7'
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
      {copied ? <Check className='size-3.5 text-emerald-600' /> : <Copy className='size-3.5' />}
    </Button>
  )
}

export function MarkdownText() {
  return (
    <MarkdownTextPrimitive
      remarkPlugins={[remarkGfm]}
      className='max-w-none space-y-2 text-sm text-foreground [&_blockquote]:border-s-2 [&_blockquote]:ps-3 [&_blockquote]:text-muted-foreground [&_code]:rounded [&_code]:bg-muted [&_code]:px-1 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-xs [&_h3]:text-sm [&_h3]:font-semibold [&_pre]:overflow-x-auto [&_pre]:rounded-md [&_pre]:border [&_pre]:bg-muted [&_pre]:p-3 [&_table]:my-2 [&_table]:w-full [&_table]:border-collapse [&_table]:text-xs [&_td]:border [&_td]:px-2.5 [&_td]:py-1.5 [&_th]:border [&_th]:bg-muted/60 [&_th]:px-2.5 [&_th]:py-1.5 [&_th]:text-start [&_th]:font-semibold [&_ul]:list-disc [&_ul]:ps-5'
    />
  )
}

export function ToolCallCard(props: ToolCallMessagePartProps) {
  const isError = props.isError || props.status?.type === 'incomplete'
  const isRunning = props.status?.type === 'running'
  const isCompletedSsh =
    props.toolName === 'ssh_exec' && !isError && !isRunning
  const [expanded, setExpanded] = useState(!isCompletedSsh)
  const resultText =
    typeof props.result === 'string'
      ? props.result
      : props.result != null
        ? JSON.stringify(props.result, null, 2)
        : ''

  return (
    <div className='my-1.5 overflow-hidden rounded-lg border border-slate-200 bg-white'>
      <div className='flex items-center justify-between gap-2 bg-slate-50/80 px-3 py-1.5'>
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
          <span className='truncate font-mono'>{props.toolName}</span>
          <Badge
            variant='outline'
            className={
              isError
                ? 'border-rose-200 bg-rose-50 text-[10px] text-rose-700'
                : isRunning
                  ? 'border-amber-200 bg-amber-50 text-[10px] text-amber-700'
                  : 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
            }
          >
            {isError ? 'Lỗi' : isRunning ? 'Đang chạy' : 'Hoàn tất'}
          </Badge>
        </button>
        {resultText && (
          <CopyIconButton
            text={resultText}
            label={`Sao chép kết quả công cụ ${props.toolName}`}
          />
        )}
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
    <div className='my-1.5 rounded-md border bg-muted/25 px-3 py-1.5 text-xs'>
      <button
        type='button'
        className='flex w-full items-center gap-1.5 font-medium text-muted-foreground'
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
        <p className='mt-1.5 whitespace-pre-wrap text-muted-foreground'>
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
  return (
    <div className='my-1.5 inline-flex items-center gap-2 rounded-md border bg-muted/40 px-2.5 py-1.5 text-xs'>
      <FileText className='size-3.5 text-muted-foreground' />
      <span className='font-medium'>{filename || 'Tệp đính kèm'}</span>
      {mimeType && (
        <Badge variant='outline' className='text-[10px]'>
          {mimeType}
        </Badge>
      )}
    </div>
  )
}

export function UserMessageView() {
  return (
    <MessagePrimitive.Root className='mx-auto flex w-full max-w-[820px] justify-end px-4 py-2'>
      <div className='max-w-2xl rounded-xl border border-slate-200 bg-slate-100 px-4 py-2.5 text-sm text-slate-900'>
        <MessagePrimitive.Parts />
      </div>
    </MessagePrimitive.Root>
  )
}

export function AssistantMessageView() {
  return (
    <MessagePrimitive.Root className='group mx-auto w-full max-w-[820px] px-4 py-2.5'>
      <div className='w-full rounded-xl border border-slate-200 bg-white p-4'>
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
                className='size-7 text-slate-500 hover:text-slate-900'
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
