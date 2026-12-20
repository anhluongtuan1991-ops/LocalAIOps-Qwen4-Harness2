import { createOpencodeClient } from '@opencode-ai/sdk/v2/client'
import { mockOpenCodeFetch } from '@/mocks/opencode-mock-fetch'

export const IS_ROUND_A_MOCK =
  import.meta.env.VITE_OPENCODE_MOCK !== 'false'

export const OPENCODE_BASE_URL =
  import.meta.env.VITE_OPENCODE_BASE_URL || '/api/opencode'

/**
 * Khởi tạo OpenCode SDK client đúng một lần ngoài render (A-04).
 * Trong Vòng A, sử dụng `mockOpenCodeFetch` theo schema native v1.14.18,
 * tuyệt đối không kết nối tới AI Server thật.
 */
export const opencodeClient = createOpencodeClient({
  baseUrl: OPENCODE_BASE_URL,
  ...(IS_ROUND_A_MOCK ? { fetch: mockOpenCodeFetch } : {}),
})
