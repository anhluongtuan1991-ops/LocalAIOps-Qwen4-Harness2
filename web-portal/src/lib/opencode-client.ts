import { createOpencodeClient } from '@opencode-ai/sdk/v2/client'
import { mockOpenCodeFetch } from '@/mocks/opencode-mock-fetch'

export const IS_ROUND_A_MOCK =
  import.meta.env.VITE_OPENCODE_MOCK !== 'false'

export const OPENCODE_BASE_URL =
  import.meta.env.VITE_OPENCODE_BASE_URL || '/api/opencode'

export const OPENCODE_DIRECTORY =
  import.meta.env.VITE_OPENCODE_DIRECTORY || undefined

export interface NewSessionScopeConfig {
  provenance_scope: 'operational' | 'evaluation'
  evaluation_scope?: string
}

let pendingNewSessionScope: NewSessionScopeConfig = {
  provenance_scope: 'operational',
}
const scopeListeners = new Set<() => void>()

export function getPendingNewSessionScope(): NewSessionScopeConfig {
  return pendingNewSessionScope
}

export function setPendingNewSessionScope(next: NewSessionScopeConfig) {
  pendingNewSessionScope = {
    provenance_scope:
      next.provenance_scope === 'evaluation' ? 'evaluation' : 'operational',
    ...(next.evaluation_scope?.trim()
      ? { evaluation_scope: next.evaluation_scope.trim() }
      : {}),
  }
  for (const fn of scopeListeners) fn()
}

export function subscribePendingNewSessionScope(listener: () => void) {
  scopeListeners.add(listener)
  return () => {
    scopeListeners.delete(listener)
  }
}

const sessionDirectoryMap = new Map<string, string>()
const sessionProvenanceMap = new Map<
  string,
  { provenance_scope: string; evaluation_scope?: string }
>()
const sessionDirListeners = new Set<() => void>()
let sessionDirVersion = 0

function updateSessionDirectories(items: unknown) {
  if (!Array.isArray(items)) return
  let changed = false
  for (const item of items) {
    if (
      item &&
      typeof item === 'object' &&
      typeof (item as { id?: unknown }).id === 'string'
    ) {
      const rec = item as {
        id: string
        directory?: unknown
        provenance_scope?: unknown
        evaluation_scope?: unknown
      }
      if (typeof rec.directory === 'string') {
        if (sessionDirectoryMap.get(rec.id) !== rec.directory) {
          sessionDirectoryMap.set(rec.id, rec.directory)
          changed = true
        }
      }
      if (typeof rec.provenance_scope === 'string') {
        const prev = sessionProvenanceMap.get(rec.id)
        const evScope =
          typeof rec.evaluation_scope === 'string'
            ? rec.evaluation_scope
            : undefined
        if (
          prev?.provenance_scope !== rec.provenance_scope ||
          prev?.evaluation_scope !== evScope
        ) {
          sessionProvenanceMap.set(rec.id, {
            provenance_scope: rec.provenance_scope,
            ...(evScope ? { evaluation_scope: evScope } : {}),
          })
          changed = true
        }
      }
    }
  }
  if (changed) {
    sessionDirVersion += 1
    for (const fn of sessionDirListeners) fn()
  }
}

export function getSessionProvenanceScope(sessionId: string | undefined) {
  return sessionId ? sessionProvenanceMap.get(sessionId) : undefined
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

  const isSessionCreate =
    req.method === 'POST' && url.pathname.endsWith('/session')

  if (isSessionCreate && pendingNewSessionScope.provenance_scope === 'evaluation') {
    const headers = new Headers(req.headers)
    headers.set('content-type', 'application/json')
    let bodyObj: Record<string, unknown> = {}
    try {
      const rawText = await req.clone().text()
      if (rawText.trim()) bodyObj = JSON.parse(rawText) as Record<string, unknown>
    } catch {
      bodyObj = {}
    }
    bodyObj.provenance_scope = 'evaluation'
    if (pendingNewSessionScope.evaluation_scope) {
      bodyObj.evaluation_scope = pendingNewSessionScope.evaluation_scope
    }
    const res = await fetch(url.toString(), {
      method: 'POST',
      headers,
      body: JSON.stringify(bodyObj),
      signal: req.signal,
    })
    if (res.ok) {
      try {
        const created = await res.clone().json()
        updateSessionDirectories([created])
      } catch {
        // ignore non-JSON
      }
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
