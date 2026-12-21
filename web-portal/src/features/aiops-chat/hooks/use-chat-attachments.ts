import { useCallback, useState } from 'react'
import { toast } from 'sonner'
import { IS_ROUND_A_MOCK } from '@/lib/opencode-client'

export const ALLOWED_ATTACHMENT_EXTENSIONS = [
  '.log',
  '.txt',
  '.json',
  '.csv',
  '.sql',
  '.md',
  '.pdf',
  '.docx',
  '.xlsx',
  '.png',
  '.jpg',
] as const

export interface ChatAttachmentItem {
  id: string
  file: File
  name: string
  size: number
  sizeLabel: string
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function isAllowedFileName(name: string): boolean {
  const lower = name.toLowerCase()
  return ALLOWED_ATTACHMENT_EXTENSIONS.some((ext) => lower.endsWith(ext))
}

/**
 * Hook quản lý tệp đính kèm cho composer `/chat`.
 * Vòng A: chỉ giữ metadata cục bộ (không nhét base64 vào luồng tin nhắn).
 * Vòng B: gọi `uploadToAdminEndpoint()` để đẩy `FormData` tới `/api/admin/upload`.
 */
export function useChatAttachments() {
  const [attachments, setAttachments] = useState<ChatAttachmentItem[]>([])

  const addFiles = useCallback((fileList: FileList | File[]) => {
    const incoming = Array.from(fileList)
    const valid: ChatAttachmentItem[] = []
    const rejected: string[] = []

    for (const file of incoming) {
      if (!isAllowedFileName(file.name)) {
        rejected.push(file.name)
        continue
      }
      valid.push({
        id: `att_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`,
        file,
        name: file.name,
        size: file.size,
        sizeLabel: formatFileSize(file.size),
      })
    }

    if (rejected.length > 0) {
      toast.error(
        `Định dạng chưa hỗ trợ: ${rejected.join(', ')}. Chỉ chấp nhận ${ALLOWED_ATTACHMENT_EXTENSIONS.join(', ')}`
      )
    }

    if (valid.length > 0) {
      setAttachments((prev) => [...prev, ...valid])
    }
  }, [])

  const removeAttachment = useCallback((id: string) => {
    setAttachments((prev) => prev.filter((item) => item.id !== id))
  }, [])

  const clearAttachments = useCallback(() => {
    setAttachments([])
  }, [])

  /** Hook chuẩn bị sẵn cho Vòng B khi nối `/api/admin/upload`. */
  const preparePayloadContext = useCallback(async () => {
    if (attachments.length === 0) return ''
    if (import.meta.env.VITE_ENABLE_LIVE_UPLOAD === 'true') {
      const form = new FormData()
      for (const item of attachments) {
        form.append('files', item.file)
      }
      const res = await fetch('/api/admin/upload', {
        method: 'POST',
        body: form,
      })
      if (!res.ok) {
        throw new Error(`Upload thất bại (${res.status})`)
      }
    }
    const summary = attachments
      .map((a) => `${a.name} (${a.sizeLabel})`)
      .join(', ')
    if (!IS_ROUND_A_MOCK) {
      return `[Tệp đính kèm: ${summary}] `
    }
    return `[Tệp đính kèm (Staging-Mock): ${summary}] `
  }, [attachments])

  return {
    attachments,
    addFiles,
    removeAttachment,
    clearAttachments,
    preparePayloadContext,
  }
}
