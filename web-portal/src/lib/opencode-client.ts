import { createOpencodeClient } from '@opencode-ai/sdk/v2/client'
import { mockOpenCodeFetch } from '@/mocks/opencode-mock-fetch'

export const IS_ROUND_A_MOCK =
  import.meta.env.VITE_OPENCODE_MOCK !== 'false'

export const OPENCODE_BASE_URL =
  import.meta.env.VITE_OPENCODE_BASE_URL || '/api/opencode'

export const OPENCODE_DIRECTORY =
  import.meta.env.VITE_OPENCODE_DIRECTORY || undefined

const sessionDirectoryMap = new Map<string, string>()
const sessionDirListeners = new Set<() => void>()
let sessionDirVersion = 0

function updateSessionDirectories(items: unknown) {
  if (!Array.isArray(items)) return
  let changed = false
  for (const item of items) {
    if (
      item &&
      typeof item === 'object' &&
      typeof (item as { id?: unknown }).id === 'string' &&
      typeof (item as { directory?: unknown }).directory === 'string'
    ) {
      const id = (item as { id: string }).id
      const dir = (item as { directory: string }).directory
      if (sessionDirectoryMap.get(id) !== dir) {
        sessionDirectoryMap.set(id, dir)
        changed = true
      }
    }
  }
  if (changed) {
    sessionDirVersion += 1
    for (const fn of sessionDirListeners) fn()
  }
}

export function subscribeSessionDirectories(listener: () => void) {
  sessionDirListeners.add(listener)
  return () => {
    sessionDirListeners.delete(listener)
  }
}

export function getSessionDirectoryVersion() {
  return sessionDirVersion
}

export function getSessionDirectory(
  sessionId: string | undefined
): string | undefined {
  return sessionId ? sessionDirectoryMap.get(sessionId) : undefined
}

const liveFetchWithDirectory: typeof fetch = async (input, init) => {
  const req = new Request(input, init)
  const url = new URL(req.url, window.location.origin)
  const isSessionList =
    req.method === 'GET' && url.pathname.endsWith('/experimental/session')

  if (isSessionList) {
    url.searchParams.delete('directory')
    const headers = new Headers(req.headers)
    headers.delete('x-opencode-directory')
    const res = await fetch(new Request(url.toString(), req), { headers })
    try {
      const cloned = res.clone()
      const data = await cloned.json()
      updateSessionDirectories(data)
    } catch {
      // ignore non-JSON responses
    }
    return res
  }

  if (!OPENCODE_DIRECTORY) {
    return fetch(req)
  }
  const sessionReadMatch =
    req.method === 'GET'
      ? url.pathname.match(/\/session\/([^/]+)(?:\/message)?$/)
      : null
  const sessionKnownDir = sessionReadMatch?.[1]
    ? getSessionDirectory(sessionReadMatch[1])
    : undefined
  const targetDirectory = sessionKnownDir || OPENCODE_DIRECTORY
  if (sessionKnownDir || !url.searchParams.has('directory')) {
    url.searchParams.set('directory', targetDirectory)
  }
  const headers = new Headers(req.headers)
  if (sessionKnownDir || !headers.has('x-opencode-directory')) {
    headers.set('x-opencode-directory', encodeURIComponent(targetDirectory))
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
