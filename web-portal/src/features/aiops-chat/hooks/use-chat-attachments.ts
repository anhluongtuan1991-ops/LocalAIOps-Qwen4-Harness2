import { useCallback, useState } from 'react'
import { toast } from 'sonner'
import { IS_ROUND_A_MOCK } from '@/lib/opencode-client'
import type { FileAssetRecord } from '@/mocks/file-library-fixtures'

export const ALLOWED_ATTACHMENT_EXTENSIONS = [
  '.log',
  '.txt',
  '.sql',
  '.sqlplan',
  '.xml',
  '.json',
  '.csv',
  '.md',
  '.py',
  '.sh',
  '.ps1',
  '.conf',
  '.yaml',
  '.yml',
  '.pdf',
  '.docx',
  '.xlsx',
  '.png',
  '.jpg',
  '.jpeg',
  '.webp',
] as const

export type AttachmentUploadStatus =
  | 'selected'
  | 'queued'
  | 'uploading'
  | 'uploaded'
  | 'error'

export interface ChatAttachmentItem {
  id: string
  file: File
  name: string
  size: number
  sizeLabel: string
  status: AttachmentUploadStatus
  errorMessage?: string
  duplicateIndex?: number
  reusedFromId?: string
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

function withDuplicateIndices(
  list: ChatAttachmentItem[]
): ChatAttachmentItem[] {
  const counts = new Map<string, number>()
  for (const item of list) {
    counts.set(item.name, (counts.get(item.name) ?? 0) + 1)
  }
  const seen = new Map<string, number>()
  return list.map((item) => {
    const total = counts.get(item.name) ?? 1
    if (total <= 1) {
      return { ...item, duplicateIndex: undefined }
    }
    const idx = (seen.get(item.name) ?? 0) + 1
    seen.set(item.name, idx)
    return { ...item, duplicateIndex: idx }
  })
}

// Ephemeral in-memory bridge cho thao tác "Dùng lại trong hội thoại" từ /files (không lưu localStorage)
let pendingReuseRecords: FileAssetRecord[] = []

export function stageReuseFileForChat(record: FileAssetRecord) {
  if (!pendingReuseRecords.some((r) => r.id === record.id)) {
    pendingReuseRecords = [...pendingReuseRecords, record]
  }
}

export function consumeStagedReuseFiles(): FileAssetRecord[] {
  const items = pendingReuseRecords
  pendingReuseRecords = []
  return items
}

/**
 * Hook quản lý tệp đính kèm cho composer `/chat` (FE-A02).
 * Giữ đối tượng `File` trong state bộ nhớ phiên (không lưu bytes vào localStorage).
 */
export function useChatAttachments() {
  const [attachments, setAttachments] = useState<ChatAttachmentItem[]>([])
  const [rejectedFiles, setRejectedFiles] = useState<string[]>([])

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
        status: 'selected',
      })
    }

    if (rejected.length > 0) {
      setRejectedFiles((prev) => [...new Set([...prev, ...rejected])])
      toast.error(
        `Định dạng chưa hỗ trợ: ${rejected.join(', ')}. Chỉ chấp nhận ${ALLOWED_ATTACHMENT_EXTENSIONS.join(', ')}`
      )
    }

    if (valid.length > 0) {
      setAttachments((prev) => withDuplicateIndices([...prev, ...valid]))
    }
  }, [])

  const addReusedRecord = useCallback((record: FileAssetRecord) => {
    const content = record.raw_bytes_text ?? ''
    const file = new File([content], record.filename, {
      type: record.mime_type || 'text/plain',
    })
    const item: ChatAttachmentItem = {
      id: `att_reuse_${record.id}_${Date.now().toString(36)}`,
      file,
      name: record.filename,
      size: file.size || record.size_bytes,
      sizeLabel: formatFileSize(file.size || record.size_bytes),
      status: 'selected',
      reusedFromId: record.id,
    }
    setAttachments((prev) => withDuplicateIndices([...prev, item]))
  }, [])

  const removeAttachment = useCallback((id: string) => {
    setAttachments((prev) =>
      withDuplicateIndices(prev.filter((item) => item.id !== id))
    )
  }, [])

  const clearAttachments = useCallback(() => {
    setAttachments([])
  }, [])

  const clearRejectedFiles = useCallback(() => {
    setRejectedFiles([])
  }, [])

  const setAttachmentStatus = useCallback(
    (id: string, status: AttachmentUploadStatus, errorMessage?: string) => {
      setAttachments((prev) =>
        prev.map((item) =>
          item.id === id ? { ...item, status, errorMessage } : item
        )
      )
    },
    []
  )

  const retryAttachment = useCallback(
    (id: string) => {
      setAttachmentStatus(id, 'selected', undefined)
    },
    [setAttachmentStatus]
  )

  const preparePayloadContext = useCallback(async () => {
    if (attachments.length === 0) return ''
    if (!IS_ROUND_A_MOCK && import.meta.env.VITE_ENABLE_LIVE_UPLOAD === 'true') {
      for (const item of attachments) {
        setAttachmentStatus(item.id, 'uploading')
      }
      try {
        const form = new FormData()
        for (const item of attachments) {
          form.append('files', item.file)
        }
        const res = await fetch('/api/admin/upload', {
          method: 'POST',
          body: form,
        })
        if (!res.ok) {
          throw new Error(`Upload thất bại (HTTP ${res.status})`)
        }
        for (const item of attachments) {
          setAttachmentStatus(item.id, 'uploaded')
        }
      } catch (err) {
        const msg =
          err instanceof Error ? err.message : 'Upload thất bại'
        for (const item of attachments) {
          setAttachmentStatus(item.id, 'error', msg)
        }
        throw err
      }
    }
    const summary = attachments
      .map(
        (a) =>
          `${a.name}${a.duplicateIndex ? ` #${a.duplicateIndex}` : ''} (${a.sizeLabel})`
      )
      .join(', ')
    if (!IS_ROUND_A_MOCK) {
      return `[Tệp đính kèm: ${summary}] `
    }
    return `[Tệp đính kèm (Staging-Mock): ${summary}] `
  }, [attachments, setAttachmentStatus])

  return {
    attachments,
    rejectedFiles,
    addFiles,
    addReusedRecord,
    removeAttachment,
    clearAttachments,
    clearRejectedFiles,
    setAttachmentStatus,
    retryAttachment,
    preparePayloadContext,
  }
}
