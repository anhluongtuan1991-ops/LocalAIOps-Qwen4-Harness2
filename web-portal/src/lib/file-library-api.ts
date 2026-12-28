import { IS_ROUND_A_MOCK } from '@/lib/opencode-client'
import {
  INITIAL_SYNTHETIC_FILE_LIBRARY,
  type FileAssetRecord,
} from '@/mocks/file-library-fixtures'

export interface FileLibraryResponse {
  items: FileAssetRecord[]
  is_mock: boolean
  core_contract_ready: boolean
  contract_version?: string
}

export interface FilePreviewApiResponse {
  ok: boolean
  id: string
  preview_kind: 'text' | 'image' | 'binary'
  is_derivative: boolean
  content: string
  offset: number
  limit: number
  total_bytes: number
  has_more: boolean
  sha256: string | null
}

export function decodeBase64ToBytes(base64: string): Uint8Array {
  const clean = base64.replace(/\s+/g, '')
  const binary = atob(clean)
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i)
  }
  return bytes
}

export function getOriginalAssetBytes(
  file: Pick<FileAssetRecord, 'raw_bytes_base64' | 'raw_bytes_text'>
): Uint8Array | null {
  if (file.raw_bytes_base64) {
    return decodeBase64ToBytes(file.raw_bytes_base64)
  }
  if (typeof file.raw_bytes_text === 'string') {
    return new TextEncoder().encode(file.raw_bytes_text)
  }
  return null
}

/**
 * Tính SHA-256 trên bytes gốc (Uint8Array / ArrayBuffer) nếu có;
 * chỉ encode UTF-8 khi đầu vào là chuỗi thuần.
 */
export async function computeSha256Hex(
  input: string | Uint8Array | ArrayBuffer
): Promise<string> {
  let bytes: Uint8Array
  if (typeof input === 'string') {
    bytes = new TextEncoder().encode(input)
  } else if (input instanceof ArrayBuffer) {
    bytes = new Uint8Array(input)
  } else {
    bytes = input
  }
  if (typeof crypto !== 'undefined' && crypto.subtle) {
    const copy = new Uint8Array(bytes.byteLength)
    copy.set(bytes)
    const hashBuffer = await crypto.subtle.digest('SHA-256', copy.buffer)
    return Array.from(new Uint8Array(hashBuffer))
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('')
  }
  return 'unavailable-in-context'
}

export async function downloadAssetOriginalBytes(
  file: Pick<
    FileAssetRecord,
    'filename' | 'mime_type' | 'raw_bytes_base64' | 'raw_bytes_text' | 'download_url'
  >
): Promise<void> {
  if (file.download_url) {
    const res = await fetch(file.download_url)
    if (!res.ok) {
      throw new Error(`Không thể tải tệp gốc (HTTP ${res.status})`)
    }
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = file.filename
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
    return
  }

  const bytes = getOriginalAssetBytes(file)
  if (!bytes) return
  const copy = new Uint8Array(bytes.byteLength)
  copy.set(bytes)
  const blob = new Blob([copy.buffer], {
    type: file.mime_type || 'application/octet-stream',
  })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = file.filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function normalizeServerAsset(raw: Record<string, unknown>): FileAssetRecord {
  const filename = String(raw.filename ?? 'unknown')
  const dotIdx = filename.lastIndexOf('.')
  const ext =
    typeof raw.extension === 'string' && raw.extension
      ? raw.extension
      : dotIdx >= 0
        ? filename.slice(dotIdx).toLowerCase()
        : ''
  return {
    id: String(raw.id ?? ''),
    session_id: String(raw.session_id ?? ''),
    session_title:
      typeof raw.session_title === 'string' && raw.session_title
        ? raw.session_title
        : raw.session_id === '__pending__'
          ? 'Chưa gắn phiên (__pending__)'
          : String(raw.session_id ?? ''),
    message_id:
      typeof raw.message_id === 'string' ? raw.message_id : null,
    filename,
    mime_type: String(raw.mime_type ?? 'application/octet-stream'),
    extension: ext,
    size_bytes: Number(raw.size_bytes ?? 0),
    sha256: typeof raw.sha256 === 'string' ? raw.sha256 : null,
    direction: raw.direction === 'output' ? 'output' : 'input',
    source:
      raw.source === 'ai_generated' || raw.source === 'reused'
        ? raw.source
        : 'owner_upload',
    status:
      raw.status === 'error' ||
      raw.status === 'unavailable' ||
      raw.status === 'uploading' ||
      raw.status === 'pending_upload'
        ? raw.status
        : 'ready',
    created_at: String(raw.created_at ?? new Date().toISOString()),
    preview_kind:
      raw.preview_kind === 'image' || raw.preview_kind === 'binary'
        ? raw.preview_kind
        : 'text',
    download_url:
      typeof raw.download_url === 'string' ? raw.download_url : null,
    preview_url:
      typeof raw.preview_url === 'string' ? raw.preview_url : null,
    workspace_ref:
      typeof raw.workspace_path === 'string'
        ? raw.workspace_path
        : typeof raw.workspace_ref === 'string'
          ? raw.workspace_ref
          : null,
    note: typeof raw.note === 'string' ? raw.note : undefined,
  }
}

export function decodeBytesSmart(bytes: Uint8Array): string {
  if (bytes.length >= 2 && bytes[0] === 0xff && bytes[1] === 0xfe) {
    return new TextDecoder('utf-16le').decode(bytes.subarray(2))
  }
  if (bytes.length >= 2 && bytes[0] === 0xfe && bytes[1] === 0xff) {
    return new TextDecoder('utf-16be').decode(bytes.subarray(2))
  }
  if (
    bytes.length >= 3 &&
    bytes[0] === 0xef &&
    bytes[1] === 0xbb &&
    bytes[2] === 0xbf
  ) {
    return new TextDecoder('utf-8').decode(bytes.subarray(3))
  }
  return new TextDecoder('utf-8', { fatal: false }).decode(bytes)
}

export const MAX_UI_PLAN_BYTES = 2 * 1024 * 1024 // 2 MiB safe browser quota

export async function fetchFullPlanTextWithQuota(
  file: Pick<FileAssetRecord, 'id' | 'size_bytes' | 'download_url' | 'raw_bytes_text' | 'raw_bytes_base64'>
): Promise<{
  content: string
  truncatedByQuota: boolean
  totalBytes: number
  error?: string
}> {
  if (file.raw_bytes_text) {
    return {
      content: file.raw_bytes_text,
      truncatedByQuota: false,
      totalBytes: file.size_bytes,
    }
  }
  if (file.raw_bytes_base64) {
    const bytes = decodeBase64ToBytes(file.raw_bytes_base64)
    return {
      content: decodeBytesSmart(bytes),
      truncatedByQuota: false,
      totalBytes: bytes.byteLength,
    }
  }
  if (file.size_bytes > MAX_UI_PLAN_BYTES) {
    return {
      content: '',
      truncatedByQuota: true,
      totalBytes: file.size_bytes,
      error: `Tệp vượt quá giới hạn xem trực tiếp trên trình duyệt (${(file.size_bytes / (1024 * 1024)).toFixed(1)} MB > 2 MB). Vui lòng tải tệp gốc.`,
    }
  }
  if (file.download_url) {
    const res = await fetch(file.download_url)
    if (!res.ok) {
      throw new Error(`Không thể tải tệp Plan gốc (HTTP ${res.status})`)
    }
    const buf = new Uint8Array(await res.arrayBuffer())
    if (buf.byteLength > MAX_UI_PLAN_BYTES) {
      return {
        content: '',
        truncatedByQuota: true,
        totalBytes: buf.byteLength,
        error: 'Tệp vượt quá giới hạn 2 MB để dựng sơ đồ trực tiếp.',
      }
    }
    return {
      content: decodeBytesSmart(buf),
      truncatedByQuota: false,
      totalBytes: buf.byteLength,
    }
  }

  let offset = 0
  const chunks: string[] = []
  let totalBytes = file.size_bytes
  let hasMore = true
  while (hasMore && offset < MAX_UI_PLAN_BYTES) {
    const page = await fileLibraryApi.fetchPreview(file.id, offset, 65536)
    if (page.content) chunks.push(page.content)
    totalBytes = page.total_bytes || totalBytes
    hasMore = Boolean(page.has_more)
    if (!hasMore || page.limit <= 0) break
    offset += page.limit
  }
  return {
    content: chunks.join(''),
    truncatedByQuota: hasMore,
    totalBytes,
    error: hasMore
      ? 'Tệp vượt quá giới hạn 2 MB để dựng sơ đồ trực tiếp.'
      : undefined,
  }
}

/**
 * Truy xuất danh sách tệp dùng chung cho cả Panel Tệp hội thoại (FE-A03)
 * và Thư viện tệp tổng (FE-A04) theo Core C0 Contract v1.0.0.
 */
export const fileLibraryApi = {
  async listFiles(sessionId?: string): Promise<FileLibraryResponse> {
    if (IS_ROUND_A_MOCK) {
      const items = structuredClone(INITIAL_SYNTHETIC_FILE_LIBRARY)
      const filtered = sessionId
        ? items.filter((item) => item.session_id === sessionId)
        : items
      return {
        items: filtered,
        is_mock: true,
        core_contract_ready: false,
      }
    }

    try {
      const params = new URLSearchParams()
      if (sessionId) params.set('session_id', sessionId)
      const qs = params.toString()
      const res = await fetch(`/api/library/files${qs ? `?${qs}` : ''}`)
      if (!res.ok) {
        return {
          items: [],
          is_mock: false,
          core_contract_ready: false,
        }
      }
      const data = (await res.json()) as {
        ok?: boolean
        contract_version?: string
        core_contract_ready?: boolean
        is_mock?: boolean
        items?: Array<Record<string, unknown>>
      }
      return {
        items: Array.isArray(data.items)
          ? data.items.map(normalizeServerAsset)
          : [],
        is_mock: Boolean(data.is_mock),
        core_contract_ready: data.core_contract_ready ?? true,
        contract_version: data.contract_version,
      }
    } catch {
      return {
        items: [],
        is_mock: false,
        core_contract_ready: false,
      }
    }
  },

  async reuseAsset(
    assetId: string,
    sessionId: string,
    sessionTitle?: string
  ): Promise<FileAssetRecord | null> {
    if (IS_ROUND_A_MOCK) return null
    const res = await fetch('/api/library/reuse', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        asset_id: assetId,
        session_id: sessionId,
        session_title: sessionTitle,
      }),
    })
    if (!res.ok) {
      throw new Error(`Không thể tái sử dụng tệp (HTTP ${res.status})`)
    }
    const data = (await res.json()) as {
      ok?: boolean
      item?: Record<string, unknown>
    }
    return data.item ? normalizeServerAsset(data.item) : null
  },

  async fetchPreview(
    assetId: string,
    offset = 0,
    limit = 65536
  ): Promise<FilePreviewApiResponse> {
    const res = await fetch(
      `/api/library/files/${encodeURIComponent(assetId)}/preview?offset=${offset}&limit=${limit}`
    )
    if (!res.ok) {
      throw new Error(`Không thể tải preview tệp (HTTP ${res.status})`)
    }
    return (await res.json()) as FilePreviewApiResponse
  },

  async registerArtifact(payload: {
    session_id: string
    message_id?: string | null
    workspace_path: string
    filename?: string
    provenance_scope?: string
    evaluation_scope?: string
    directory?: string
  }): Promise<FileAssetRecord | null> {
    if (IS_ROUND_A_MOCK) return null
    const res = await fetch('/api/library/artifacts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    if (!res.ok) {
      throw new Error(`Không thể đăng ký artifact (HTTP ${res.status})`)
    }
    const data = (await res.json()) as {
      ok?: boolean
      item?: Record<string, unknown>
    }
    if (!data.ok || !data.item || !data.item.id) {
      throw new Error('Core chưa xác nhận ID artifact sau khi đồng bộ')
    }
    return normalizeServerAsset(data.item)
  },
}
