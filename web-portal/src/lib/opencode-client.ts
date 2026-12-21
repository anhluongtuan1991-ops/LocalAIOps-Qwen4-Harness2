import { createOpencodeClient } from '@opencode-ai/sdk/v2/client'
import { mockOpenCodeFetch } from '@/mocks/opencode-mock-fetch'

export const IS_ROUND_A_MOCK =
  import.meta.env.VITE_OPENCODE_MOCK !== 'false'

export const OPENCODE_BASE_URL =
  import.meta.env.VITE_OPENCODE_BASE_URL || '/api/opencode'

export const OPENCODE_DIRECTORY =
  import.meta.env.VITE_OPENCODE_DIRECTORY || undefined

const liveFetchWithDirectory: typeof fetch = (input, init) => {
  const req = new Request(input, init)
  if (!OPENCODE_DIRECTORY) {
    return fetch(req)
  }
  const url = new URL(req.url, window.location.origin)
  if (!url.searchParams.has('directory')) {
    url.searchParams.set('directory', OPENCODE_DIRECTORY)
  }
  const headers = new Headers(req.headers)
  if (!headers.has('x-opencode-directory')) {
    headers.set('x-opencode-directory', encodeURIComponent(OPENCODE_DIRECTORY))
  }
  return fetch(new Request(url.toString(), req), { headers })
}

/**
 * Khởi tạo OpenCode SDK client đúng một lần ngoài render (A-04 / F2).
 * Trong Vòng A, sử dụng `mockOpenCodeFetch` theo schema native v1.14.18.
 */
export const opencodeClient = createOpencodeClient({
  baseUrl: OPENCODE_BASE_URL,
  ...(OPENCODE_DIRECTORY ? { directory: OPENCODE_DIRECTORY } : {}),
  fetch: IS_ROUND_A_MOCK ? mockOpenCodeFetch : liveFetchWithDirectory,
})
