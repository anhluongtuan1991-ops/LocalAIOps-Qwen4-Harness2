import { useCallback, useRef, useState } from 'react'
import { toast } from 'sonner'
import { getOriginalAssetBytes } from '@/lib/file-library-api'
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

export interface NativeFilePartInput {
  type: 'file'
  sourceType: 'id'
  data: string
  mimeType: string
  filename: string
}

export interface PrepareSubmissionResult {
  contextPrefix: string
  fileParts: NativeFilePartInput[]
  uploadedAssetIds: string[]
}

export interface ChatAttachmentItem {
  id: string
  file: File | null
  name: string
  size: number
  sizeLabel: string
  status: AttachmentUploadStatus
  errorMessage?: string
  duplicateIndex?: number
  reusedFromId?: string
  uploadedAssetId?: string
  sha256?: string | null
  workspaceRef?: string | null
  downloadUrl?: string | null
  opencodeFilePart?: {
    type: 'file'
    mime: string
    filename: string
    url: string
  } | null
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function isNativeFilePartSupportedMime(mime: string): boolean {
  const m = mime.toLowerCase().split(';')[0].trim()
  if (!m) return false
  if (m.startsWith('text/')) return true
  if (m.startsWith('image/')) return true
  return (
    m === 'application/pdf' ||
    m === 'application/json' ||
    m === 'application/xml' ||
    m === 'application/sql' ||
    m === 'application/javascript'
  )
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
  const controllersRef = useRef<Map<string, AbortController>>(new Map())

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
    const origBytes = getOriginalAssetBytes(record)
    let file: File | null = null
    if (origBytes) {
      const copy = new Uint8Array(origBytes.byteLength)
      copy.set(origBytes)
      file = new File([copy.buffer], record.filename, {
        type: record.mime_type || 'application/octet-stream',
      })
    }
    const effectiveSize = file?.size || record.size_bytes
    const item: ChatAttachmentItem = {
      id: `att_reuse_${record.id}_${Date.now().toString(36)}`,
      file,
      name: record.filename,
      size: effectiveSize,
      sizeLabel: formatFileSize(effectiveSize),
      status: file ? 'selected' : 'uploaded',
      reusedFromId: record.id,
      uploadedAssetId: record.id,
      sha256: record.sha256,
      workspaceRef: record.workspace_ref ?? null,
      downloadUrl: record.download_url ?? null,
    }
    setAttachments((prev) => withDuplicateIndices([...prev, item]))
  }, [])

  const removeAttachment = useCallback((id: string) => {
    controllersRef.current.get(id)?.abort()
    controllersRef.current.delete(id)
    setAttachments((prev) =>
      withDuplicateIndices(prev.filter((item) => item.id !== id))
    )
  }, [])

  const cancelAttachment = useCallback((id: string) => {
    controllersRef.current.get(id)?.abort()
    controllersRef.current.delete(id)
    setAttachments((prev) =>
      prev.map((item) =>
        item.id === id
          ? { ...item, status: 'error', errorMessage: 'Đã hủy tải lên' }
          : item
      )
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

  const prepareSubmissionPayload = useCallback(
    async (
      sessionId?: string,
      sessionTitle?: string
    ): Promise<PrepareSubmissionResult> => {
      if (attachments.length === 0) {
        return { contextPrefix: '', fileParts: [], uploadedAssetIds: [] }
      }
      if (!IS_ROUND_A_MOCK && import.meta.env.VITE_ENABLE_LIVE_UPLOAD !== 'true') {
        throw new Error(
          'Chức năng upload tệp live chưa được bật (VITE_ENABLE_LIVE_UPLOAD).'
        )
      }

      const resolvedMeta = new Map<
        string,
        {
          assetId?: string
          sha256?: string | null
          workspaceRef?: string | null
          downloadUrl?: string | null
          opencodeFilePart?: ChatAttachmentItem['opencodeFilePart']
        }
      >()

      if (!IS_ROUND_A_MOCK && import.meta.env.VITE_ENABLE_LIVE_UPLOAD === 'true') {
        for (const item of attachments) {
          if (item.reusedFromId && !item.uploadedAssetId && sessionId) {
            setAttachmentStatus(item.id, 'uploading')
            try {
              const reuseRes = await fetch('/api/library/reuse', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                  asset_id: item.reusedFromId,
                  session_id: sessionId,
                  session_title: sessionTitle,
                }),
              })
              if (!reuseRes.ok) {
                throw new Error(`Không thể tái sử dụng tệp (HTTP ${reuseRes.status})`)
              }
              const reuseJson = (await reuseRes.json()) as {
                item?: {
                  id?: string
                  sha256?: string
                  workspace_path?: string
                  download_url?: string
                  opencode_file_part?: ChatAttachmentItem['opencodeFilePart']
                }
              }
              const linked = reuseJson.item
              resolvedMeta.set(item.id, {
                assetId: linked?.id ?? item.reusedFromId,
                sha256: linked?.sha256 ?? item.sha256 ?? null,
                workspaceRef: linked?.workspace_path ?? item.workspaceRef ?? null,
                downloadUrl: linked?.download_url ?? item.downloadUrl ?? null,
                opencodeFilePart:
                  linked?.opencode_file_part ?? item.opencodeFilePart ?? null,
              })
              setAttachmentStatus(item.id, 'uploaded')
            } catch (err) {
              const msg =
                err instanceof Error ? err.message : 'Tái sử dụng tệp thất bại'
              setAttachmentStatus(item.id, 'error', msg)
              throw err
            }
            continue
          }

          if (item.uploadedAssetId) {
            resolvedMeta.set(item.id, {
              assetId: item.uploadedAssetId,
              sha256: item.sha256,
              workspaceRef: item.workspaceRef,
              downloadUrl: item.downloadUrl,
              opencodeFilePart: item.opencodeFilePart,
            })
            setAttachmentStatus(item.id, 'uploaded')
            continue
          }

          if (!item.file) {
            setAttachmentStatus(item.id, 'error', 'Thiếu dữ liệu tệp gốc')
            throw new Error(`Thiếu dữ liệu tệp gốc: ${item.name}`)
          }

          const ctrl = new AbortController()
          controllersRef.current.set(item.id, ctrl)
          setAttachmentStatus(item.id, 'uploading')
          try {
            const form = new FormData()
            form.append('files', item.file)
            if (sessionId) form.append('session_id', sessionId)
            if (sessionTitle) form.append('session_title', sessionTitle)

            const res = await fetch('/api/admin/upload', {
              method: 'POST',
              body: form,
              signal: ctrl.signal,
            })
            const json = (await res.json().catch(() => ({}))) as {
              ok?: boolean
              items?: Array<{
                id?: string
                sha256?: string
                workspace_path?: string
                download_url?: string
                opencode_file_part?: ChatAttachmentItem['opencodeFilePart']
              }>
              errors?: Array<{ filename?: string; error?: string; message?: string }>
            }
            if (!res.ok || (json.errors && json.errors.length > 0 && !json.items?.length)) {
              const errDetail =
                json.errors?.[0]?.message ||
                json.errors?.[0]?.error ||
                `Upload thất bại (HTTP ${res.status})`
              throw new Error(errDetail)
            }
            const first = json.items?.[0]
            if (!first?.id) {
              throw new Error('Phản hồi upload thiếu asset ID theo hợp đồng C0')
            }
            resolvedMeta.set(item.id, {
              assetId: first.id,
              sha256: first.sha256 ?? null,
              workspaceRef: first.workspace_path ?? null,
              downloadUrl: first.download_url ?? null,
              opencodeFilePart: first.opencode_file_part ?? null,
            })
            setAttachments((prev) =>
              prev.map((p) =>
                p.id === item.id
                  ? {
                      ...p,
                      status: 'uploaded',
                      uploadedAssetId: first.id,
                      sha256: first.sha256 ?? null,
                      workspaceRef: first.workspace_path ?? null,
                      downloadUrl: first.download_url ?? null,
                      opencodeFilePart: first.opencode_file_part ?? null,
                    }
                  : p
              )
            )
          } catch (err) {
            const msg =
              err instanceof Error ? err.message : 'Upload thất bại'
            setAttachmentStatus(item.id, 'error', msg)
            controllersRef.current.delete(item.id)
            throw err
          } finally {
            controllersRef.current.delete(item.id)
          }
        }
      }

      const fileParts: NativeFilePartInput[] = []
      const uploadedAssetIds: string[] = []
      const summary = attachments
        .map((a) => {
          const meta = resolvedMeta.get(a.id)
          const fp = meta?.opencodeFilePart ?? a.opencodeFilePart
          const fpMime = fp?.mime || 'application/octet-stream'
          const canSendNativePart = Boolean(
            fp?.url && isNativeFilePartSupportedMime(fpMime)
          )
          if (fp?.url && canSendNativePart) {
            fileParts.push({
              type: 'file',
              sourceType: 'id',
              data: fp.url,
              mimeType: fpMime,
              filename: fp.filename || a.name,
            })
          }
          const idPart = meta?.assetId ?? a.uploadedAssetId
          if (idPart) uploadedAssetIds.push(idPart)
          const wsPart = meta?.workspaceRef ?? a.workspaceRef
          const extras = [
            a.sizeLabel,
            idPart ? `id=${idPart}` : null,
            wsPart ? `workspace=${wsPart}` : null,
            fp?.url && !canSendNativePart
              ? 'đọc qua bash/python từ workspace'
              : null,
          ]
            .filter(Boolean)
            .join(', ')
          return `${a.name}${a.duplicateIndex ? ` #${a.duplicateIndex}` : ''} (${extras})`
        })
        .join(', ')

      return {
        contextPrefix: !IS_ROUND_A_MOCK
          ? `[Tệp đính kèm: ${summary}] `
          : `[Tệp đính kèm (Staging-Mock): ${summary}] `,
        fileParts,
        uploadedAssetIds,
      }
    },
    [attachments, setAttachmentStatus]
  )

  const preparePayloadContext = useCallback(
    async (sessionId?: string, sessionTitle?: string) => {
      const res = await prepareSubmissionPayload(sessionId, sessionTitle)
      return res.contextPrefix
    },
    [prepareSubmissionPayload]
  )

  return {
    attachments,
    rejectedFiles,
    addFiles,
    addReusedRecord,
    removeAttachment,
    cancelAttachment,
    clearAttachments,
    clearRejectedFiles,
    setAttachmentStatus,
    retryAttachment,
    preparePayloadContext,
    prepareSubmissionPayload,
  }
}
