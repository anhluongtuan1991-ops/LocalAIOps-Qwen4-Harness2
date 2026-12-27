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
  qaEvalToken?: string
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
    ...(next.qaEvalToken?.trim()
      ? { qaEvalToken: next.qaEvalToken.trim() }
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
const hydratedScopeSessions = new Set<string>()
const inflightHydrationMap = new Map<
  string,
  Promise<{
    ok: boolean
    provenance_scope?: string
    evaluation_scope?: string
    directory?: string
  }>
>()
const interactionSessionMap = new Map<string, string>()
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

export function setSessionRoutingMetadata(
  sessionId: string,
  meta: {
    directory?: string
    provenance_scope?: string
    evaluation_scope?: string
  }
) {
  updateSessionDirectories([{ id: sessionId, ...meta }])
}

export function resetSessionClientCachesForTest() {
  sessionDirectoryMap.clear()
  sessionProvenanceMap.clear()
  hydratedScopeSessions.clear()
  inflightHydrationMap.clear()
  interactionSessionMap.clear()
}

export async function ensureSessionScopeHydrated(sessionId: string): Promise<{
  ok: boolean
  provenance_scope?: string
  evaluation_scope?: string
  directory?: string
}> {
  if (!sessionId) return { ok: false }
  if (
    hydratedScopeSessions.has(sessionId) &&
    sessionProvenanceMap.has(sessionId) &&
    sessionDirectoryMap.has(sessionId)
  ) {
    const prov = sessionProvenanceMap.get(sessionId)
    return {
      ok: true,
      provenance_scope: prov?.provenance_scope,
      evaluation_scope: prov?.evaluation_scope,
      directory: sessionDirectoryMap.get(sessionId),
    }
  }
  const existingPromise = inflightHydrationMap.get(sessionId)
  if (existingPromise) return existingPromise

  const promise = (async () => {
    try {
      const res = await fetch(
        `/api/learning/session-scopes/${encodeURIComponent(sessionId)}`,
        { headers: { Accept: 'application/json' } }
      )
      if (!res.ok) {
        return { ok: false }
      }
      const data = (await res.json()) as {
        ok?: unknown
        session_id?: unknown
        provenance_scope?: unknown
        evaluation_scope?: unknown
        directory?: unknown
      }
      const prov =
        typeof data.provenance_scope === 'string'
          ? data.provenance_scope
          : undefined
      const evScope =
        typeof data.evaluation_scope === 'string'
          ? data.evaluation_scope
          : undefined
      const dir =
        typeof data.directory === 'string' && data.directory.trim()
          ? data.directory.trim()
          : undefined
      if (prov || dir) {
        updateSessionDirectories([
          {
            id: sessionId,
            ...(dir ? { directory: dir } : {}),
            ...(prov ? { provenance_scope: prov } : {}),
            ...(evScope ? { evaluation_scope: evScope } : {}),
          },
        ])
        hydratedScopeSessions.add(sessionId)
        return {
          ok: true,
          provenance_scope: prov,
          evaluation_scope: evScope,
          directory: dir,
        }
      }
      return { ok: false }
    } catch {
      return { ok: false }
    } finally {
      inflightHydrationMap.delete(sessionId)
    }
  })()

  inflightHydrationMap.set(sessionId, promise)
  return promise
}

export const liveFetchWithDirectory: typeof fetch = async (input, init) => {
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

  if (
    isSessionCreate &&
    pendingNewSessionScope.provenance_scope === 'evaluation'
  ) {
    const expectedEvalScope =
      pendingNewSessionScope.evaluation_scope?.trim() || ''
    if (!expectedEvalScope) {
      return new Response(
        JSON.stringify({
          ok: false,
          error: 'missing_evaluation_scope',
          detail:
            'Evaluation mode yêu cầu nhập evaluation_scope trước khi tạo phiên.',
        }),
        { status: 400, headers: { 'Content-Type': 'application/json' } }
      )
    }

    // Never send global portal_live directory on evaluation session creation
    url.searchParams.delete('directory')
    const headers = new Headers(req.headers)
    headers.delete('x-opencode-directory')
    headers.set('content-type', 'application/json')
    headers.set('X-AIOPS-Provenance-Scope', 'evaluation')
    headers.set('X-AIOPS-Evaluation-Scope', expectedEvalScope)
    if (pendingNewSessionScope.qaEvalToken) {
      headers.set('X-QA-Eval-Token', pendingNewSessionScope.qaEvalToken)
    }

    let bodyObj: Record<string, unknown> = {}
    try {
      const rawText = await req.clone().text()
      if (rawText.trim()) bodyObj = JSON.parse(rawText) as Record<string, unknown>
    } catch {
      bodyObj = {}
    }
    bodyObj.provenance_scope = 'evaluation'
    bodyObj.evaluation_scope = expectedEvalScope

    const res = await fetch(url.toString(), {
      method: 'POST',
      headers,
      body: JSON.stringify(bodyObj),
      signal: req.signal,
    })
    if (!res.ok) {
      return res
    }
    try {
      const created = (await res.clone().json()) as {
        id?: unknown
        directory?: unknown
        provenance_scope?: unknown
        evaluation_scope?: unknown
      }
      const validId = typeof created.id === 'string' && created.id.length > 0
      const validProv = created.provenance_scope === 'evaluation'
      const validScope =
        typeof created.evaluation_scope === 'string' &&
        created.evaluation_scope.trim() === expectedEvalScope
      const validDir =
        typeof created.directory === 'string' &&
        created.directory.trim().length > 0 &&
        (!OPENCODE_DIRECTORY || created.directory !== OPENCODE_DIRECTORY)

      if (!validId || !validProv || !validScope || !validDir) {
        return new Response(
          JSON.stringify({
            ok: false,
            error: 'eval_scope_mismatch',
            detail:
              'Server không xác nhận đúng provenance_scope=evaluation, evaluation_scope hoặc workspace riêng; chặn chạy inference.',
          }),
          { status: 403, headers: { 'Content-Type': 'application/json' } }
        )
      }
      hydratedScopeSessions.add(created.id as string)
      updateSessionDirectories([created])
    } catch {
      return new Response(
        JSON.stringify({
          ok: false,
          error: 'eval_scope_unverified',
          detail: 'Không đọc được metadata scope từ phản hồi tạo phiên QA.',
        }),
        { status: 502, headers: { 'Content-Type': 'application/json' } }
      )
    }
    return res
  }

  const sessionScopedMatch = url.pathname.match(
    /\/session\/([^/]+)(?:\/(?:message|prompt_async|abort|revert|unrevert|fork|shell|command|share|summarize))?$/
  )
  const interactionMatch = url.pathname.match(
    /\/(?:permission|question)\/([^/]+)\/(?:reply|reject)$/
  )
  const resolvedSid =
    sessionScopedMatch?.[1] ??
    (interactionMatch?.[1]
      ? interactionSessionMap.get(interactionMatch[1])
      : undefined)
  if (
    resolvedSid &&
    (!getSessionDirectory(resolvedSid) || !getSessionProvenanceScope(resolvedSid))
  ) {
    await ensureSessionScopeHydrated(resolvedSid)
  }
  const sessionKnownDir = resolvedSid
    ? getSessionDirectory(resolvedSid)
    : undefined
  const sessionKnownProv = resolvedSid
    ? getSessionProvenanceScope(resolvedSid)
    : undefined

  if (
    resolvedSid &&
    sessionKnownProv?.provenance_scope === 'evaluation' &&
    (!sessionKnownDir || (OPENCODE_DIRECTORY && sessionKnownDir === OPENCODE_DIRECTORY))
  ) {
    return new Response(
      JSON.stringify({
        ok: false,
        error: 'eval_directory_unresolved',
        detail:
          'Không xác định được workspace riêng cho phiên Evaluation; chặn gửi request vào operational.',
      }),
      { status: 403, headers: { 'Content-Type': 'application/json' } }
    )
  }

  if (
    resolvedSid &&
    req.method !== 'GET' &&
    !sessionKnownDir &&
    (!sessionKnownProv || sessionKnownProv.provenance_scope === 'unknown')
  ) {
    return new Response(
      JSON.stringify({
        ok: false,
        error: 'session_scope_unresolved',
        detail:
          'Chưa xác minh được scope/directory của phiên từ Core; chặn thao tác mutation/inference.',
      }),
      { status: 403, headers: { 'Content-Type': 'application/json' } }
    )
  }

  const targetDirectory = sessionKnownDir || OPENCODE_DIRECTORY

  if (targetDirectory) {
    if (sessionKnownDir || !url.searchParams.has('directory')) {
      url.searchParams.set('directory', targetDirectory)
    }
  }
  const headers = new Headers(req.headers)
  if (targetDirectory && (sessionKnownDir || !headers.has('x-opencode-directory'))) {
    headers.set('x-opencode-directory', encodeURIComponent(targetDirectory))
  }

  const res = await fetch(new Request(url.toString(), req), { headers })
  if (res.ok && req.method === 'GET') {
    if (url.pathname.match(/\/session\/[^/]+$/)) {
      try {
        const data = await res.clone().json()
        updateSessionDirectories([data])
      } catch {
        // ignore
      }
    } else if (
      url.pathname.endsWith('/permission') ||
      url.pathname.endsWith('/question')
    ) {
      try {
        const list = await res.clone().json()
        if (Array.isArray(list)) {
          for (const item of list) {
            if (
              item &&
              typeof item === 'object' &&
              typeof (item as { id?: unknown }).id === 'string' &&
              typeof (item as { sessionID?: unknown }).sessionID === 'string'
            ) {
              interactionSessionMap.set(
                (item as { id: string }).id,
                (item as { sessionID: string }).sessionID
              )
            }
          }
        }
      } catch {
        // ignore
      }
    }
  }
  return res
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
