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
  const [expanded, setExpanded] = useState(true)
  const isError = props.isError || props.status?.type === 'incomplete'
  const isRunning = props.status?.type === 'running'
  const resultText =
    typeof props.result === 'string'
      ? props.result
      : props.result != null
        ? JSON.stringify(props.result, null, 2)
        : ''

  return (
    <div className='my-2 overflow-hidden rounded-lg border bg-card'>
      <div className='flex items-center justify-between gap-2 border-b bg-muted/40 px-3 py-2'>
        <button
          type='button'
          className='flex min-w-0 flex-1 items-center gap-2 text-start text-xs font-medium'
          onClick={() => setExpanded((v) => !v)}
          aria-expanded={expanded}
        >
          {expanded ? (
            <ChevronDown className='size-3.5 shrink-0 text-muted-foreground' />
          ) : (
            <ChevronRight className='size-3.5 shrink-0 text-muted-foreground' />
          )}
          <Terminal className='size-3.5 shrink-0 text-muted-foreground' />
          <span className='truncate font-mono'>{props.toolName}</span>
          <Badge
            variant={
              isError ? 'destructive' : isRunning ? 'secondary' : 'outline'
            }
            className='text-[10px]'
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
        <div className='space-y-2 p-3 text-xs'>
          {props.argsText && (
            <div>
              <div className='mb-1 flex items-center gap-1 text-[11px] font-medium text-muted-foreground'>
                <Wrench className='size-3' />
                <span>Tham số đầu vào</span>
              </div>
              <pre className='overflow-x-auto rounded bg-muted/60 p-2 font-mono text-[11px]'>
                {props.argsText}
              </pre>
            </div>
          )}
          {resultText && (
            <div>
              <div className='mb-1 text-[11px] font-medium text-muted-foreground'>
                {isError ? 'Chi tiết lỗi' : 'Kết quả thực thi'}
              </div>
              <pre
                className={`max-h-64 overflow-auto rounded p-2 font-mono text-[11px] whitespace-pre-wrap ${
                  isError
                    ? 'border border-destructive/30 bg-destructive/5 text-destructive'
                    : 'bg-muted/40 text-foreground'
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
    <MessagePrimitive.Root className='flex w-full justify-end px-4 py-2'>
      <div className='max-w-4xl rounded-xl border bg-primary/5 px-4 py-2.5 text-sm text-foreground'>
        <MessagePrimitive.Parts />
      </div>
    </MessagePrimitive.Root>
  )
}

export function AssistantMessageView() {
  return (
    <MessagePrimitive.Root className='group w-full px-4 py-3'>
      <div className='w-full rounded-xl border bg-card p-4 shadow-2xs'>
        <div className='mb-2 flex items-center justify-between gap-2'>
          <div className='flex items-center gap-2'>
            <Badge variant='secondary' className='text-[11px]'>
              AIOps Qwen4
            </Badge>
          </div>
          <ActionBarPrimitive.Root className='flex items-center gap-1'>
            <ActionBarPrimitive.Copy asChild>
              <Button
                type='button'
                variant='ghost'
                size='icon'
                className='size-7'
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
          <div className='mt-2 flex items-start gap-2 rounded-md border border-destructive/40 bg-destructive/10 p-2.5 text-xs text-destructive'>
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
