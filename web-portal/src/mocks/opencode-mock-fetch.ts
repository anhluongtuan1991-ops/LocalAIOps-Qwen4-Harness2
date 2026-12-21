import type {
  AssistantMessage,
  Event,
  Part,
  PermissionRequest,
  QuestionAnswer,
  QuestionRequest,
  Session,
  SessionStatus,
  UserMessage,
} from '@opencode-ai/sdk/v2/client'
import {
  DEMO_PERMISSION_FIXTURE,
  DEMO_QUESTION_FIXTURE,
  INITIAL_SESSION_STATUS,
  MOCK_MESSAGES_BY_SESSION,
  MOCK_SESSIONS,
  type MockMessageWithParts,
} from './opencode-fixtures'

type SseListener = (event: Event) => void

class MockOpenCodeServer {
  private sessions = new Map<string, Session>(
    MOCK_SESSIONS.map((s) => [s.id, structuredClone(s)])
  )
  private messagesBySession = new Map<string, MockMessageWithParts[]>(
    Object.entries(MOCK_MESSAGES_BY_SESSION).map(([k, v]) => [
      k,
      structuredClone(v),
    ])
  )
  private statuses = new Map<string, SessionStatus>(
    Object.entries(INITIAL_SESSION_STATUS).map(([k, v]) => [k, { ...v }])
  )
  private permissions = new Map<string, PermissionRequest>()
  private questions = new Map<string, QuestionRequest>()
  private listeners = new Set<SseListener>()
  private activeTimers = new Map<string, number[]>()

  subscribe(listener: SseListener): () => void {
    this.listeners.add(listener)
    return () => {
      this.listeners.delete(listener)
    }
  }

  private emit(event: Event) {
    for (const listener of this.listeners) {
      listener(event)
    }
  }

  private clearTimers(sessionId: string) {
    const timers = this.activeTimers.get(sessionId) ?? []
    for (const id of timers) {
      window.clearTimeout(id)
    }
    this.activeTimers.delete(sessionId)
  }

  listSessions(): Session[] {
    return Array.from(this.sessions.values()).sort(
      (a, b) => b.time.updated - a.time.updated
    )
  }

  getSession(id: string): Session | undefined {
    return this.sessions.get(id)
  }

  createSession(title?: string): Session {
    const id = `ses_mock_${Date.now().toString(36)}`
    const now = Date.now()
    const session: Session = {
      id,
      slug: id,
      projectID: 'proj_aiops_qwen4',
      directory: '/data/aiops-qwen4/workspace',
      title: title || 'Phiên hội thoại mới (Mock)',
      version: '1.14.18',
      time: { created: now, updated: now },
    }
    this.sessions.set(id, session)
    this.messagesBySession.set(id, [])
    this.statuses.set(id, { type: 'idle' })
    this.emit({
      type: 'session.created',
      properties: { sessionID: id, info: session },
    })
    return session
  }

  updateSession(id: string, patch: { title?: string }): Session | undefined {
    const existing = this.sessions.get(id)
    if (!existing) return undefined
    const updated: Session = {
      ...existing,
      title: patch.title ?? existing.title,
      time: { ...existing.time, updated: Date.now() },
    }
    this.sessions.set(id, updated)
    this.emit({
      type: 'session.updated',
      properties: { sessionID: id, info: updated },
    })
    return updated
  }

  deleteSession(id: string): boolean {
    this.clearTimers(id)
    const existed = this.sessions.delete(id)
    this.messagesBySession.delete(id)
    this.statuses.delete(id)
    if (existed) {
      const s = { id } as Session
      this.emit({
        type: 'session.deleted',
        properties: { sessionID: id, info: s },
      })
    }
    return existed
  }

  getMessages(sessionId: string): MockMessageWithParts[] {
    return this.messagesBySession.get(sessionId) ?? []
  }

  getStatuses(): Record<string, SessionStatus> {
    const out: Record<string, SessionStatus> = {}
    for (const [k, v] of this.statuses.entries()) {
      out[k] = v
    }
    return out
  }

  listPermissions(): PermissionRequest[] {
    return Array.from(this.permissions.values())
  }

  listQuestions(): QuestionRequest[] {
    return Array.from(this.questions.values())
  }

  triggerDemoPermission(sessionId: string) {
    const req: PermissionRequest = {
      ...structuredClone(DEMO_PERMISSION_FIXTURE),
      id: `perm_${Date.now().toString(36)}`,
      sessionID: sessionId,
    }
    this.permissions.set(req.id, req)
    this.emit({
      type: 'permission.asked',
      properties: req,
    })
    return req
  }

  triggerDemoQuestion(sessionId: string) {
    const req: QuestionRequest = {
      ...structuredClone(DEMO_QUESTION_FIXTURE),
      id: `qst_${Date.now().toString(36)}`,
      sessionID: sessionId,
    }
    this.questions.set(req.id, req)
    this.emit({
      type: 'question.asked',
      properties: req,
    })
    return req
  }

  replyPermission(requestId: string, reply: 'once' | 'always' | 'reject') {
    const req = this.permissions.get(requestId)
    if (!req) return false
    this.permissions.delete(requestId)
    this.emit({
      type: 'permission.replied',
      properties: {
        sessionID: req.sessionID,
        requestID: requestId,
        reply,
      },
    })
    const msgId = `msg_perm_res_${Date.now().toString(36)}`
    const now = Date.now()
    const assistantMsg: AssistantMessage = {
      id: msgId,
      sessionID: req.sessionID,
      role: 'assistant',
      parentID: '',
      modelID: 'qwen4-harness2',
      providerID: 'strata',
      mode: 'aiops',
      agent: 'aiops',
      path: {
        cwd: '/data/aiops-qwen4/workspace',
        root: '/data/aiops-qwen4/workspace',
      },
      cost: 0,
      tokens: {
        input: 320,
        output: 64,
        reasoning: 0,
        cache: { read: 0, write: 0 },
      },
      time: { created: now, completed: now },
      finish: 'stop',
    }
    const textPart: Part = {
      id: `prt_${Date.now().toString(36)}`,
      sessionID: req.sessionID,
      messageID: msgId,
      type: 'text',
      text:
        reply === 'reject'
          ? `Đã từ chối quyền \`${req.permission}\` theo lựa chọn của người vận hành. Lệnh không được thực thi.`
          : `Đã nhận phê duyệt (\`${reply}\`) cho quyền \`${req.permission}\`. Đang tiếp tục quy trình giả lập Vòng A.`,
    }
    const list = this.messagesBySession.get(req.sessionID) ?? []
    list.push({ info: assistantMsg, parts: [textPart] })
    this.messagesBySession.set(req.sessionID, list)
    this.emit({
      type: 'message.updated',
      properties: { sessionID: req.sessionID, info: assistantMsg },
    })
    this.emit({
      type: 'message.part.updated',
      properties: { sessionID: req.sessionID, part: textPart, time: now },
    })
    return true
  }

  replyQuestion(requestId: string, answers: QuestionAnswer[]) {
    const req = this.questions.get(requestId)
    if (!req) return false
    this.questions.delete(requestId)
    this.emit({
      type: 'question.replied',
      properties: {
        sessionID: req.sessionID,
        requestID: requestId,
        answers,
      },
    })
    const msgId = `msg_qst_res_${Date.now().toString(36)}`
    const now = Date.now()
    const assistantMsg: AssistantMessage = {
      id: msgId,
      sessionID: req.sessionID,
      role: 'assistant',
      parentID: '',
      modelID: 'qwen4-harness2',
      providerID: 'strata',
      mode: 'aiops',
      agent: 'aiops',
      path: {
        cwd: '/data/aiops-qwen4/workspace',
        root: '/data/aiops-qwen4/workspace',
      },
      cost: 0,
      tokens: {
        input: 280,
        output: 52,
        reasoning: 0,
        cache: { read: 0, write: 0 },
      },
      time: { created: now, completed: now },
      finish: 'stop',
    }
    const flat = answers.flat().join(', ') || 'Không có lựa chọn'
    const textPart: Part = {
      id: `prt_${Date.now().toString(36)}`,
      sessionID: req.sessionID,
      messageID: msgId,
      type: 'text',
      text: `Đã ghi nhận phản hồi câu hỏi: **${flat}**. Tiếp tục tổng hợp kết quả giả lập Vòng A.`,
    }
    const list = this.messagesBySession.get(req.sessionID) ?? []
    list.push({ info: assistantMsg, parts: [textPart] })
    this.messagesBySession.set(req.sessionID, list)
    this.emit({
      type: 'message.updated',
      properties: { sessionID: req.sessionID, info: assistantMsg },
    })
    this.emit({
      type: 'message.part.updated',
      properties: { sessionID: req.sessionID, part: textPart, time: now },
    })
    return true
  }

  rejectQuestion(requestId: string) {
    const req = this.questions.get(requestId)
    if (!req) return false
    this.questions.delete(requestId)
    this.emit({
      type: 'question.rejected',
      properties: {
        sessionID: req.sessionID,
        requestID: requestId,
      },
    })
    return true
  }

  promptAsync(sessionId: string, body: { parts?: Array<{ type: string; text?: string }> }) {
    if (!this.sessions.has(sessionId)) {
      this.createSession('Phiên hội thoại mới')
    }
    this.clearTimers(sessionId)

    const userText =
      body.parts
        ?.filter((p) => p.type === 'text' && p.text)
        .map((p) => p.text)
        .join('\n') ?? ''

    const now = Date.now()
    const userMsgId = `msg_u_${now.toString(36)}`
    const userMsg: UserMessage = {
      id: userMsgId,
      sessionID: sessionId,
      role: 'user',
      time: { created: now },
      agent: 'aiops',
      model: { providerID: 'strata', modelID: 'qwen4-harness2' },
    }
    const userPart: Part = {
      id: `prt_u_${now.toString(36)}`,
      sessionID: sessionId,
      messageID: userMsgId,
      type: 'text',
      text: userText,
    }

    const list = this.messagesBySession.get(sessionId) ?? []
    list.push({ info: userMsg, parts: [userPart] })
    this.messagesBySession.set(sessionId, list)

    this.statuses.set(sessionId, { type: 'busy' })
    this.emit({
      type: 'session.status',
      properties: { sessionID: sessionId, status: { type: 'busy' } },
    })
    this.emit({
      type: 'message.updated',
      properties: { sessionID: sessionId, info: userMsg },
    })
    this.emit({
      type: 'message.part.updated',
      properties: { sessionID: sessionId, part: userPart, time: now },
    })

    const assistantMsgId = `msg_a_${(now + 1).toString(36)}`
    const assistantMsg: AssistantMessage = {
      id: assistantMsgId,
      sessionID: sessionId,
      role: 'assistant',
      parentID: userMsgId,
      modelID: 'qwen4-harness2',
      providerID: 'strata',
      mode: 'aiops',
      agent: 'aiops',
      path: {
        cwd: '/data/aiops-qwen4/workspace',
        root: '/data/aiops-qwen4/workspace',
      },
      cost: 0,
      tokens: {
        input: 960,
        output: 184,
        reasoning: 72,
        cache: { read: 512, write: 0 },
      },
      time: { created: now + 50 },
    }

    const toolPartRunning: Part = {
      id: `prt_t_${now.toString(36)}`,
      sessionID: sessionId,
      messageID: assistantMsgId,
      type: 'tool',
      callID: `call_${now.toString(36)}`,
      tool: 'ssh_exec',
      state: {
        status: 'running',
        input: {
          command: 'uptime && free -m',
          mode: 'mock-vong-a',
        },
        title: 'Thu thập thông số hệ thống (Mock)',
        time: { start: now + 100 },
      },
    }

    const toolPartDone: Part = {
      ...toolPartRunning,
      state: {
        status: 'completed',
        input: {
          command: 'uptime && free -m',
          mode: 'mock-vong-a',
        },
        output:
          ' 21:50:00 up 14 days,  3:12,  1 user,  load average: 0.42, 0.38, 0.35\nMem: 32768Mi total, 12410Mi used, 20358Mi free',
        title: 'Thu thập thông số hệ thống (Mock)',
        metadata: { exitCode: 0, durationMs: 210 },
        time: { start: now + 100, end: now + 450 },
      },
    }

    const lower = userText.toLowerCase()
    const isErrorTrigger = lower.includes('[mock:error]')
    const isPermTrigger = lower.includes('[mock:permission]')
    const isQstTrigger = lower.includes('[mock:question]')

    const textPart: Part = {
      id: `prt_txt_${now.toString(36)}`,
      sessionID: sessionId,
      messageID: assistantMsgId,
      type: 'text',
      text: isErrorTrigger
        ? 'Không thể hoàn tất tác vụ do lỗi mô phỏng `[mock:error]`.'
        : `Đã xử lý yêu cầu trong chế độ **Mock Vòng A** (không gọi AI Server thật).\n\n- **Nội dung nhận:** \`${userText.slice(0, 140)}\`\n- **Trạng thái công cụ:** Hoàn tất kiểm tra giả lập (\`exitCode: 0\`).`,
    }

    const timers: number[] = []
    timers.push(
      window.setTimeout(() => {
        const msgs = this.messagesBySession.get(sessionId) ?? []
        msgs.push({ info: assistantMsg, parts: [toolPartRunning] })
        this.emit({
          type: 'message.updated',
          properties: { sessionID: sessionId, info: assistantMsg },
        })
        this.emit({
          type: 'message.part.updated',
          properties: { sessionID: sessionId, part: toolPartRunning, time: now + 100 },
        })
      }, 150)
    )

    if (isPermTrigger) {
      timers.push(
        window.setTimeout(() => {
          this.triggerDemoPermission(sessionId)
        }, 400)
      )
    }

    if (isQstTrigger) {
      timers.push(
        window.setTimeout(() => {
          this.triggerDemoQuestion(sessionId)
        }, 400)
      )
    }

    timers.push(
      window.setTimeout(() => {
        const msgs = this.messagesBySession.get(sessionId) ?? []
        const entry = msgs.find((m) => m.info.id === assistantMsgId)
        const finalInfo: AssistantMessage = {
          ...assistantMsg,
          time: { ...assistantMsg.time, completed: Date.now() },
          finish: isErrorTrigger ? 'error' : 'stop',
          ...(isErrorTrigger
            ? {
                error: {
                  name: 'UnknownError',
                  data: {
                    message:
                      'Lỗi mô phỏng Vòng A: Kết nối đích bị từ chối trong fixture.',
                  },
                },
              }
            : {}),
        }
        if (entry) {
          entry.info = finalInfo
          entry.parts = [toolPartDone, textPart]
        }
        this.emit({
          type: 'message.updated',
          properties: { sessionID: sessionId, info: finalInfo },
        })
        this.emit({
          type: 'message.part.updated',
          properties: { sessionID: sessionId, part: toolPartDone, time: Date.now() },
        })
        this.emit({
          type: 'message.part.updated',
          properties: { sessionID: sessionId, part: textPart, time: Date.now() },
        })
        this.statuses.set(sessionId, { type: 'idle' })
        this.emit({
          type: 'session.status',
          properties: { sessionID: sessionId, status: { type: 'idle' } },
        })
        this.emit({
          type: 'session.idle',
          properties: { sessionID: sessionId },
        })
      }, 750)
    )

    this.activeTimers.set(sessionId, timers)
  }

  abort(sessionId: string) {
    this.clearTimers(sessionId)
    this.statuses.set(sessionId, { type: 'idle' })
    this.emit({
      type: 'session.status',
      properties: { sessionID: sessionId, status: { type: 'idle' } },
    })
    this.emit({
      type: 'session.idle',
      properties: { sessionID: sessionId },
    })
  }
}

export const mockOpenCodeServer = new MockOpenCodeServer()

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

export const mockOpenCodeFetch: typeof fetch = async (input, init) => {
  const urlStr =
    typeof input === 'string'
      ? input
      : input instanceof URL
        ? input.toString()
        : input.url
  const url = new URL(urlStr, window.location.origin)
  const method = (init?.method ?? (input instanceof Request ? input.method : 'GET')).toUpperCase()
  const path = url.pathname.replace(/^\/api\/opencode/, '') || '/'

  // SSE stream endpoint
  if (method === 'GET' && path === '/event') {
    const encoder = new TextEncoder()
    let unsubscribe: (() => void) | undefined
    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(
          encoder.encode(
            `data: ${JSON.stringify({ type: 'server.connected', properties: {} })}\n\n`
          )
        )
        unsubscribe = mockOpenCodeServer.subscribe((evt) => {
          try {
            controller.enqueue(
              encoder.encode(`data: ${JSON.stringify(evt)}\n\n`)
            )
          } catch {
            unsubscribe?.()
          }
        })
        if (init?.signal) {
          init.signal.addEventListener('abort', () => {
            unsubscribe?.()
            try {
              controller.close()
            } catch {
              // ignore
            }
          })
        }
      },
      cancel() {
        unsubscribe?.()
      },
    })
    return new Response(stream, {
      status: 200,
      headers: {
        'Content-Type': 'text/event-stream',
        'Cache-Control': 'no-cache',
      },
    })
  }

  let body: Record<string, unknown> = {}
  let rawBody: string | undefined
  if (typeof init?.body === 'string') {
    rawBody = init.body
  } else if (input instanceof Request && method !== 'GET' && method !== 'HEAD') {
    try {
      rawBody = await input.clone().text()
    } catch {
      rawBody = undefined
    }
  }
  if (rawBody) {
    try {
      body = JSON.parse(rawBody)
    } catch {
      body = {}
    }
  }

  if (method === 'GET' && path === '/session/status') {
    return jsonResponse(mockOpenCodeServer.getStatuses())
  }
  if (
    method === 'GET' &&
    (path === '/session' || path === '/experimental/session')
  ) {
    return jsonResponse(mockOpenCodeServer.listSessions())
  }
  if (method === 'POST' && path === '/session') {
    const created = mockOpenCodeServer.createSession(
      typeof body.title === 'string' ? body.title : undefined
    )
    return jsonResponse(created)
  }

  if (method === 'GET' && path === '/permission') {
    return jsonResponse(mockOpenCodeServer.listPermissions())
  }
  if (method === 'GET' && path === '/question') {
    return jsonResponse(mockOpenCodeServer.listQuestions())
  }

  const permReplyMatch = path.match(/^\/permission\/([^/]+)\/reply$/)
  if (method === 'POST' && permReplyMatch) {
    const reply = (body.reply as 'once' | 'always' | 'reject') ?? 'once'
    const ok = mockOpenCodeServer.replyPermission(permReplyMatch[1], reply)
    return jsonResponse(ok)
  }

  const qstReplyMatch = path.match(/^\/question\/([^/]+)\/reply$/)
  if (method === 'POST' && qstReplyMatch) {
    const answers = Array.isArray(body.answers)
      ? (body.answers as QuestionAnswer[])
      : []
    const ok = mockOpenCodeServer.replyQuestion(qstReplyMatch[1], answers)
    return jsonResponse(ok)
  }

  const qstRejectMatch = path.match(/^\/question\/([^/]+)\/reject$/)
  if (method === 'POST' && qstRejectMatch) {
    const ok = mockOpenCodeServer.rejectQuestion(qstRejectMatch[1])
    return jsonResponse(ok)
  }

  const msgMatch = path.match(/^\/session\/([^/]+)\/message$/)
  if (method === 'GET' && msgMatch) {
    return jsonResponse(mockOpenCodeServer.getMessages(msgMatch[1]))
  }

  const diffMatch = path.match(/^\/session\/([^/]+)\/diff$/)
  if (method === 'GET' && diffMatch) {
    if (diffMatch[1] === 'ses_demo_lab_01') {
      return jsonResponse([
        {
          file: '/etc/nginx/conf.d/aiops-portal.conf',
          patch:
            '@@ -12,4 +12,5 @@\n   proxy_http_version 1.1;\n-  proxy_read_timeout 60s;\n+  proxy_read_timeout 3600s;\n+  proxy_buffering off;',
          additions: 2,
          deletions: 1,
          status: 'modified',
        },
        {
          file: '/etc/systemd/system/opencode-serve.service',
          patch: '@@ -6,1 +6,1 @@\n-Restart=on-failure\n+Restart=always',
          additions: 1,
          deletions: 1,
          status: 'modified',
        },
      ])
    }
    return jsonResponse([])
  }

  const promptAsyncMatch = path.match(/^\/session\/([^/]+)\/prompt_async$/)
  if (method === 'POST' && promptAsyncMatch) {
    mockOpenCodeServer.promptAsync(
      promptAsyncMatch[1],
      body as { parts?: Array<{ type: string; text?: string }> }
    )
    return new Response(null, { status: 204 })
  }

  const abortMatch = path.match(/^\/session\/([^/]+)\/abort$/)
  if (method === 'POST' && abortMatch) {
    mockOpenCodeServer.abort(abortMatch[1])
    return jsonResponse(true)
  }

  const sessionMatch = path.match(/^\/session\/([^/]+)$/)
  if (sessionMatch) {
    const sid = sessionMatch[1]
    if (method === 'GET') {
      const s = mockOpenCodeServer.getSession(sid)
      return s ? jsonResponse(s) : jsonResponse({ error: 'Not found' }, 404)
    }
    if (method === 'PATCH') {
      const s = mockOpenCodeServer.updateSession(sid, body as { title?: string })
      return s ? jsonResponse(s) : jsonResponse({ error: 'Not found' }, 404)
    }
    if (method === 'DELETE') {
      return jsonResponse(mockOpenCodeServer.deleteSession(sid))
    }
  }

  return jsonResponse({ error: `Unhandled mock route: ${method} ${path}` }, 404)
}
