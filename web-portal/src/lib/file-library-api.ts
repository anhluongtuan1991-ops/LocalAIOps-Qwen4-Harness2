import { IS_ROUND_A_MOCK } from '@/lib/opencode-client'
import {
  INITIAL_SYNTHETIC_FILE_LIBRARY,
  type FileAssetRecord,
} from '@/mocks/file-library-fixtures'

export interface FileLibraryResponse {
  items: FileAssetRecord[]
  is_mock: boolean
  core_contract_ready: boolean
}

export async function computeSha256Hex(text: string): Promise<string> {
  const bytes = new TextEncoder().encode(text)
  if (typeof crypto !== 'undefined' && crypto.subtle) {
    const hashBuffer = await crypto.subtle.digest('SHA-256', bytes)
    return Array.from(new Uint8Array(hashBuffer))
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('')
  }
  return 'unavailable-in-context'
}

/**
 * Truy xuất danh sách tệp dùng chung cho cả Panel Tệp hội thoại (FE-A03)
 * và Thư viện tệp tổng (FE-A04).
 * - Khi IS_ROUND_A_MOCK = true: dùng synthetic fixtures (có bytes thật cho test copy/download).
 * - Khi IS_ROUND_A_MOCK = false (Live): KHÔNG trả mock, báo WAIT_CORE_CONTRACT đến khi Core cung cấp API.
 */
export const fileLibraryApi = {
  async listFiles(sessionId?: string): Promise<FileLibraryResponse> {
    if (!IS_ROUND_A_MOCK) {
      return {
        items: [],
        is_mock: false,
        core_contract_ready: false,
      }
    }
    const items = structuredClone(INITIAL_SYNTHETIC_FILE_LIBRARY)
    const filtered = sessionId
      ? items.filter((item) => item.session_id === sessionId)
      : items
    return {
      items: filtered,
      is_mock: true,
      core_contract_ready: false,
    }
  },
}
