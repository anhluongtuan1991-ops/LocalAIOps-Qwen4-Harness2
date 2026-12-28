import { useEffect, useRef, useState } from 'react'
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { render } from 'vitest-browser-react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createOpencodeClient } from '@opencode-ai/sdk/v2/client'
import { SidebarProvider } from '@/components/ui/sidebar'
import { WatcherProgressBar } from '@/components/watcher-progress-bar'
import { adminApi, type LearningCandidateEntry } from '@/lib/admin-api'
import { fileLibraryApi } from '@/lib/file-library-api'
import {
  getPendingNewSessionScope,
  liveFetchWithDirectory,
  resetSessionClientCachesForTest,
  setPendingNewSessionScope,
} from '@/lib/opencode-client'
import {
  syncCompletedWriteArtifacts,
  type SyncWriteArtifactsState,
} from '@/features/aiops-chat/chat-recovery'
import {
  CandidateCardErrorBoundary,
  CandidateDetailPanel,
} from './learning-renderers'
import { AiopsPpcPage } from './index'

function ThrowOnce(): never {
  throw new Error('Malformed card boom')
}

describe('U01–U03 V5 Web UI Integration & Stability Remediation', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    resetSessionClientCachesForTest()
    setPendingNewSessionScope({ provenance_scope: 'operational' })
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('U01: CandidateDetailPanel renders object evidence_citations {msg_id, tool, claim, verified_by_output}, mixed string, malformed/null, and Unicode without React Error #31', async () => {
    const cand: LearningCandidateEntry = {
      candidate_id: 'auto_b36be52649',
      session_id: 'ses_eval_01',
      cue: 'Kiểm tra Nginx & UTF-16LE offset',
      generalized_lesson: 'Giữ nguyên ký tự kỹ thuật tiếng Việt và Unicode.',
      applicability_conditions: [
        'Nginx >= 1.18',
        { scope: 'lab', condition: 'only read-only' },
      ],
      evidence_citations: [
        {
          msg_id: 'msg_101',
          tool: 'bash',
          claim: 'Nginx worker_connections 1024 verified',
          verified_by_output: true,
        },
        {
          msg_id: 'msg_102',
          tool: 'db_read',
          claim: 'Unsupported claim phrasing 34/35',
          verified_by_output: false,
        },
        {
          msg_id: 'msg_103',
          tool: 'read',
          claim: 'Unchecked output claim',
          verified_by_output: null,
        },
        'legacy_string_citation: part_99',
        { unexpected_key: 'raw fallback value' },
        null as unknown as string,
      ],
      unsupported_claims: ['rows[1] chưa chứng minh sửa trong shipped code'],
      hypotheses_or_recommendations: ['Kiểm tra keepalive_timeout trên Nginx'],
      source_trace_refs: ['trace/ses_eval_01.json#L42'],
      schema_valid: true,
      knowledge_verified: false,
      admission_status: 'QUARANTINED',
      admission_actor: 'auto',
      admission_reason: '3 unsupported claims remain',
      retrieval_status: 'NOT_RETRIEVED',
      application_status: 'NOT_APPLIED',
      provenance_scope: 'evaluation',
      evaluation_scope: 'infra',
    }

    const screen = await render(<CandidateDetailPanel cand={cand} />)
    await expect
      .element(screen.getByText('verified_by_output: true'))
      .toBeVisible()
    await expect
      .element(screen.getByText('verified_by_output: false'))
      .toBeVisible()
    await expect
      .element(screen.getByText('verified_by_output: UNKNOWN'))
      .toBeVisible()
    await expect
      .element(screen.getByText('Nginx worker_connections 1024 verified'))
      .toBeVisible()
    await expect
      .element(screen.getByText('legacy_string_citation: part_99'))
      .toBeVisible()
    await expect
      .element(screen.getByText(/raw fallback value/))
      .toBeVisible()
    await expect
      .element(screen.getByText(/rows\[1\] chưa chứng minh/))
      .toBeVisible()
    await expect
      .element(screen.getByText(/Kiểm tra keepalive_timeout trên Nginx/))
      .toBeVisible()
    await expect
      .element(screen.getByText('sha256: UNAVAILABLE', { exact: true }))
      .toBeVisible()
  })

  it('U01: CandidateCardErrorBoundary isolates malformed card failure without crashing parent page', async () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {})
    const screen = await render(
      <div>
        <CandidateCardErrorBoundary candidateId='cand_bad'>
          <ThrowOnce />
        </CandidateCardErrorBoundary>
        <div data-testid='sibling-ok'>Sibling still alive</div>
      </div>
    )
    await expect
      .element(screen.getByTestId('candidate-card-error-cand_bad'))
      .toBeVisible()
    await expect.element(screen.getByTestId('sibling-ok')).toBeVisible()
    spy.mockRestore()
  })

  it('U01/U02: mounted AiopsPpcPage opens candidate Chi tiết with object citations without crashing', async () => {
    vi.spyOn(adminApi, 'getHarnessState').mockResolvedValue({
      harness_files_count: 39,
      files: [],
      workspace_files: [],
      experiences: [],
      library_index: '',
      strata_slots: { status: 'measured', parallel: 3, running: 0, queued: 0, available: 3 },
      ppc_state: { running: false, active_task_id: null, last_result: null },
      candidate_experiences: [],
      provenance_counts: {
        teacher_experiences: 34,
        total_stored_candidates: 5,
        operational_usable: 0,
        evaluation_archived: 2,
        unknown_provenance: 1,
      },
      teacher_experiences: { count: 34, entries: [] },
    } as never)

    vi.spyOn(adminApi, 'getLearningStatus').mockResolvedValue({
      ok: true,
      auto_reflection_enabled: true,
      auto_admit_enabled: true,
      auto_admit_policy: { operational: true, evaluation: true, unknown: false },
      teacher_mcp_enabled: false,
      model_driven: true,
      requires_owner_admission: false,
      total_candidates: 1,
      counts_by_lifecycle_state: { VALIDATION_FAILED: 1 },
      provenance_counts: {
        teacher_experiences: 34,
        total_stored_candidates: 5,
        operational_usable: 0,
        evaluation_archived: 2,
        unknown_provenance: 1,
      },
    })

    vi.spyOn(adminApi, 'getLearningCandidates').mockResolvedValue({
      ok: true,
      candidates: [
        {
          candidate_id: 'auto_cit_obj_1',
          session_id: 'ses_cit_1',
          cue: 'Test object citation in full page',
          generalized_lesson: 'Safe citation rendering',
          lifecycle_state: 'KNOWLEDGE_VERIFIED',
          knowledge_verified: true,
          admission_status: 'AUTO_ADMITTED',
          admission_actor: 'auto',
          provenance_scope: 'operational',
          evidence_citations: [
            {
              msg_id: 'msg_9',
              tool: 'bash',
              claim: 'Citation object rendered cleanly on /ppc',
              verified_by_output: true,
            },
          ],
        },
      ],
    })

    vi.spyOn(adminApi, 'getLearningRetrievalEvidence').mockResolvedValue({
      ok: true,
      items: [],
    })
    vi.spyOn(adminApi, 'getLearningArchive').mockResolvedValue({
      ok: true,
      candidates: [],
      scripts: [],
      research: [],
    })

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })

    const screen = await render(
      <QueryClientProvider client={qc}>
        <SidebarProvider>
          <AiopsPpcPage />
        </SidebarProvider>
      </QueryClientProvider>
    )

    await screen.getByRole('tab', { name: /Experience Library/i }).click()
    await expect
      .element(screen.getByText(/op=true, eval=true, unk=false/))
      .toBeVisible()
    await expect.element(screen.getByText('auto_cit_obj_1')).toBeVisible()
    await screen.getByRole('button', { name: 'Chi tiết' }).first().click()
    await expect
      .element(screen.getByText('Citation object rendered cleanly on /ppc'))
      .toBeVisible()
  })

  it('F01 HTTP contract: eval session creation sends headers+body without /portal_live, blocks downgrade mismatch, and routes prompt_async/abort/messages to eval directory', async () => {
    const captured: Array<{
      url: string
      method: string
      headers: Record<string, string>
      body: string | null
    }> = []

    vi.spyOn(window, 'fetch').mockImplementation(async (input, init) => {
      const req = new Request(input, init)
      const hdrs: Record<string, string> = {}
      req.headers.forEach((v, k) => {
        hdrs[k.toLowerCase()] = v
      })
      const body = req.method === 'POST' ? await req.clone().text() : null
      captured.push({ url: req.url, method: req.method, headers: hdrs, body })

      if (req.url.endsWith('/session') && req.method === 'POST') {
        return new Response(
          JSON.stringify({
            id: 'ses_eval_99',
            title: 'Eval Infra',
            directory: '/data/aiops-qwen4/workspace/eval_infra',
            provenance_scope: 'evaluation',
            evaluation_scope: 'infra',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      return new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    })

    setPendingNewSessionScope({
      provenance_scope: 'evaluation',
      evaluation_scope: 'infra',
      qaEvalToken: 'qa_tok_123',
    })

    const sdk = createOpencodeClient({
      baseUrl: '/api/opencode',
      directory: '/data/aiops-qwen4/workspace/portal_live',
      fetch: liveFetchWithDirectory,
    })

    const created = await sdk.session.create({ title: 'Eval Infra' })
    expect(created.error).toBeUndefined()
    expect(captured[0].url).not.toContain('portal_live')
    expect(captured[0].headers['x-aiops-provenance-scope']).toBe('evaluation')
    expect(captured[0].headers['x-aiops-evaluation-scope']).toBe('infra')
    expect(captured[0].headers['x-qa-eval-token']).toBe('qa_tok_123')
    expect(captured[0].headers['x-opencode-directory']).toBeUndefined()
    expect(JSON.parse(captured[0].body || '{}')).toMatchObject({
      provenance_scope: 'evaluation',
      evaluation_scope: 'infra',
    })

    await sdk.session.promptAsync({
      sessionID: 'ses_eval_99',
      parts: [{ type: 'text', text: 'Check Nginx' }],
    })
    await sdk.session.abort({ sessionID: 'ses_eval_99' })

    expect(captured[1].url).toContain(
      encodeURIComponent('/data/aiops-qwen4/workspace/eval_infra')
    )
    expect(
      decodeURIComponent(captured[1].headers['x-opencode-directory'] || '')
    ).toBe('/data/aiops-qwen4/workspace/eval_infra')
    expect(
      decodeURIComponent(captured[2].headers['x-opencode-directory'] || '')
    ).toBe('/data/aiops-qwen4/workspace/eval_infra')

    // Silent downgrade mismatch -> blocked 403
    vi.spyOn(window, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          id: 'ses_bad_op',
          directory: '/data/aiops-qwen4/workspace/portal_live',
          provenance_scope: 'operational',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    )
    const downgraded = await sdk.session.create({ title: 'Should Block' })
    expect(downgraded.response.status).toBe(403)
  })

  it('F02: syncCompletedWriteArtifacts only marks acked after server ID, retries after 403/error, and blocks eval without distinct directory', async () => {
    const state: SyncWriteArtifactsState = {
      ackedKeys: new Set(),
      inFlightKeys: new Set(),
      attemptsByKey: new Map(),
    }
    const artifacts = [
      { partId: 'prt_1', messageId: 'msg_1', workspacePath: 'scratch/check.py' },
    ]

    // Attempt 1 fails (403) -> NOT acked, allows retry
    const failRes = await syncCompletedWriteArtifacts({
      sessionId: 'ses_op_1',
      artifacts,
      state,
      provenanceScope: 'operational',
      registerFn: async () => {
        throw new Error('HTTP 403')
      },
    })
    expect(failRes.ackedCount).toBe(0)
    expect(failRes.failedKeys).toHaveLength(1)
    expect(state.ackedKeys.size).toBe(0)

    // Attempt 2 succeeds with server ACK -> acked
    const okRes = await syncCompletedWriteArtifacts({
      sessionId: 'ses_op_1',
      artifacts,
      state,
      provenanceScope: 'operational',
      registerFn: async () => ({ id: 'art_99', sha256: 'abc123' }),
    })
    expect(okRes.ackedCount).toBe(1)
    expect(state.ackedKeys.size).toBe(1)

    // Eval without distinct directory -> skippedScope=true
    const evalSkip = await syncCompletedWriteArtifacts({
      sessionId: 'ses_eval_1',
      artifacts,
      state,
      provenanceScope: 'evaluation',
      sessionDirectory: '/data/aiops-qwen4/workspace/portal_live',
      defaultDirectory: '/data/aiops-qwen4/workspace/portal_live',
      registerFn: async () => ({ id: 'should_not_run' }),
    })
    expect(evalSkip.skippedScope).toBe(true)
    expect(evalSkip.ackedCount).toBe(0)
  })

  it('R3: missing evaluation_scope blocked, cold reload hydrates session-scopes, unknown scope blocked', async () => {
    setPendingNewSessionScope({
      provenance_scope: 'evaluation',
      evaluation_scope: 'infra',
      qaEvalToken: 'qa_tok_123',
    })
    const sdk = createOpencodeClient({
      baseUrl: '/api/opencode',
      directory: '/data/aiops-qwen4/workspace/portal_live',
      fetch: liveFetchWithDirectory,
    })

    // Missing/null evaluation_scope in response -> blocked 403
    vi.spyOn(window, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          id: 'ses_missing_eval_scope',
          directory: '/data/aiops-qwen4/workspace/eval_infra',
          provenance_scope: 'evaluation',
          evaluation_scope: null,
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    )
    const missingEvalScope = await sdk.session.create({ title: 'Missing Scope' })
    expect(missingEvalScope.response.status).toBe(403)

    // Cold reload (fresh maps) -> hydrates from GET /api/learning/session-scopes/<sid>
    resetSessionClientCachesForTest()
    const coldCaptured: Array<{ url: string; dirHeader?: string }> = []
    vi.spyOn(window, 'fetch').mockImplementation(async (input, init) => {
      const req = new Request(input, init)
      if (req.url.includes('/api/learning/session-scopes/ses_cold_eval')) {
        return new Response(
          JSON.stringify({
            ok: true,
            session_id: 'ses_cold_eval',
            provenance_scope: 'evaluation',
            evaluation_scope: 'sql',
            directory: '/data/aiops-qwen4/workspace/eval_sql',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      if (req.url.includes('/api/learning/session-scopes/ses_cold_unk')) {
        return new Response(
          JSON.stringify({ ok: false, error: 'not_found' }),
          { status: 404, headers: { 'Content-Type': 'application/json' } }
        )
      }
      coldCaptured.push({
        url: req.url,
        dirHeader: req.headers.get('x-opencode-directory') ?? undefined,
      })
      return new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    })

    await sdk.session.promptAsync({
      sessionID: 'ses_cold_eval',
      parts: [{ type: 'text', text: 'SQL eval after reload' }],
    })
    expect(coldCaptured[0].url).toContain(
      encodeURIComponent('/data/aiops-qwen4/workspace/eval_sql')
    )
    expect(decodeURIComponent(coldCaptured[0].dirHeader || '')).toBe(
      '/data/aiops-qwen4/workspace/eval_sql'
    )

    // Unknown/unresolved session on cold reload -> blocked 403, never falls back to portal_live
    const unkRes = await sdk.session.promptAsync({
      sessionID: 'ses_cold_unk',
      parts: [{ type: 'text', text: 'Should block' }],
    })
    expect(unkRes.response.status).toBe(403)
  })

  it('R3.1: cached directory from GET /experimental/session does NOT bypass Core unknown (200) or 404 guard on mutation, keeps history readable, and avoids redundant GETs when operational is verified', async () => {
    const sdk = createOpencodeClient({
      baseUrl: '/api/opencode',
      directory: '/data/aiops-qwen4/workspace/portal_live',
      fetch: liveFetchWithDirectory,
    })

    let upstreamMutationCalls = 0
    let opScopeGetCount = 0

    vi.spyOn(window, 'fetch').mockImplementation(async (input, init) => {
      const req = new Request(input, init)
      if (req.url.includes('/experimental/session')) {
        return new Response(
          JSON.stringify([
            { id: 'ses_old', directory: '/data/aiops-qwen4/workspace/portal_live' },
            { id: 'ses_404', directory: '/data/aiops-qwen4/workspace/portal_live' },
            { id: 'ses_op_ok', directory: '/data/aiops-qwen4/workspace/portal_live' },
          ]),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      if (req.url.includes('/api/learning/session-scopes/ses_old')) {
        return new Response(
          JSON.stringify({
            ok: true,
            session_id: 'ses_old',
            provenance_scope: 'unknown',
            evaluation_scope: null,
            directory: null,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      if (req.url.includes('/api/learning/session-scopes/ses_404')) {
        return new Response(
          JSON.stringify({ ok: false, error: 'not_found' }),
          { status: 404, headers: { 'Content-Type': 'application/json' } }
        )
      }
      if (req.url.includes('/api/learning/session-scopes/ses_op_ok')) {
        opScopeGetCount += 1
        return new Response(
          JSON.stringify({
            ok: true,
            session_id: 'ses_op_ok',
            provenance_scope: 'operational',
            evaluation_scope: null,
            directory: '/data/aiops-qwen4/workspace/portal_live',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      if (req.method !== 'GET') {
        upstreamMutationCalls += 1
      }
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    })

    // 1. Native list caches directory=/portal_live for ses_old & ses_404
    await sdk.experimental.session.list()

    // 2. ses_old returns 200 unknown -> prompt_async MUST be blocked 403, 0 upstream mutations
    const oldPrompt = await sdk.session.promptAsync({
      sessionID: 'ses_old',
      parts: [{ type: 'text', text: 'Should be blocked' }],
    })
    expect(oldPrompt.response.status).toBe(403)
    expect(upstreamMutationCalls).toBe(0)

    // 3. ses_404 returns 404 -> prompt_async MUST be blocked 403, 0 upstream mutations
    const notFoundPrompt = await sdk.session.promptAsync({
      sessionID: 'ses_404',
      parts: [{ type: 'text', text: 'Should be blocked' }],
    })
    expect(notFoundPrompt.response.status).toBe(403)
    expect(upstreamMutationCalls).toBe(0)

    // 4. Read-only history GET for ses_old remains readable (200)
    const oldHistory = await sdk.session.messages({ sessionID: 'ses_old' })
    expect(oldHistory.response.status).toBe(200)

    // 5. Verified operational session succeeds and caches authoritative scope (1 GET only)
    const opPrompt = await sdk.session.promptAsync({
      sessionID: 'ses_op_ok',
      parts: [{ type: 'text', text: 'Alo' }],
    })
    expect(opPrompt.response.status).toBe(200)
    const opAbort = await sdk.session.abort({ sessionID: 'ses_op_ok' })
    expect(opAbort.response.status).toBe(200)
    expect(opScopeGetCount).toBe(1)
    expect(upstreamMutationCalls).toBe(2)
  })

  it('F02 mounted: artifact sync holds unknown scope, fails on 403 without fake ACK, retries and invalidates query on 200 ACK', async () => {
    const qc = new QueryClient()
    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries')
    let callCount = 0

    function MountedArtifactSyncHarness() {
      const [attemptTick, setAttemptTick] = useState(0)
      const [acked, setAcked] = useState(0)
      const stateRef = useRef<SyncWriteArtifactsState>({
        ackedKeys: new Set(),
        inFlightKeys: new Set(),
        attemptsByKey: new Map(),
      })

      useEffect(() => {
        void syncCompletedWriteArtifacts({
          sessionId: 'ses_mounted_op',
          artifacts: [
            { partId: 'p1', messageId: 'm1', workspacePath: 'scratch/out.sql' },
          ],
          state: stateRef.current,
          provenanceScope: 'operational',
          registerFn: async () => {
            callCount += 1
            if (callCount === 1) throw new Error('HTTP 403')
            return { id: 'art_200', sha256: 'deadbeef' }
          },
        }).then((res) => {
          if (res.ackedCount > 0) {
            setAcked((n) => n + res.ackedCount)
            void qc.invalidateQueries({ queryKey: ['file-library'] })
          } else {
            setAttemptTick((t) => t + 1)
          }
        })
      }, [attemptTick])

      return <div data-testid='mounted-acked'>{acked}</div>
    }

    const screen = await render(
      <QueryClientProvider client={qc}>
        <MountedArtifactSyncHarness />
      </QueryClientProvider>
    )
    await expect.element(screen.getByTestId('mounted-acked')).toHaveTextContent('1')
    expect(callCount).toBe(2)
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['file-library'] })

    // Unknown scope must be skipped (never sync)
    const unkSkip = await syncCompletedWriteArtifacts({
      sessionId: 'ses_unk',
      artifacts: [{ partId: 'p2', messageId: 'm2', workspacePath: 'scratch/a.txt' }],
      state: { ackedKeys: new Set(), inFlightKeys: new Set(), attemptsByKey: new Map() },
      provenanceScope: 'unknown',
      registerFn: async () => ({ id: 'never' }),
    })
    expect(unkSkip.skippedScope).toBe(true)
    expect(unkSkip.ackedCount).toBe(0)
  })

  it('U03: pendingNewSessionScope toggles cleanly between operational and evaluation', () => {
    expect(getPendingNewSessionScope().provenance_scope).toBe('operational')
    setPendingNewSessionScope({
      provenance_scope: 'evaluation',
      evaluation_scope: 'sql',
    })
    expect(getPendingNewSessionScope()).toEqual({
      provenance_scope: 'evaluation',
      evaluation_scope: 'sql',
    })
  })

  it('U1: WatcherProgressBar renders quantum_yielded, yielding_to_chat, fresh/aged queue, active/queue/wall timers, yield/resume, and historical vs new failures accurately', async () => {
    const screen = await render(
      <WatcherProgressBar
        wp={{
          state: 'quantum_yielded',
          eligible_sessions: 39,
          processed_sessions: 3,
          remaining_sessions: 36,
          pending_count: 36,
          retry_count: 0,
          deferred_count: 6,
          failed_count: 0,
          success_count: 2,
          no_learning_count: 1,
          percent: 100,
          eta_status: 'UNKNOWN',
          eta_seconds: null,
          fair_queue_fresh_count: 4,
          fair_queue_aged_count: 35,
          yield_count: 2,
          resume_count: 1,
          active_inference_seconds: 290.6,
          queue_wait_seconds: 27.0,
          wall_elapsed_seconds: 317.4,
          deferred_historical_count: 6,
          new_failure_count: 0,
        }}
        recoveryRequired={false}
      />
    )
    const text = screen.container.textContent || ''
    expect(text).toContain('Nhường lượt hết quantum (quantum_yielded)')
    expect(text).toContain('99.9%')
    expect(text).toContain('UNKNOWN (chưa đủ dữ liệu)')
    expect(text).toContain('Mới 4 · Cũ 35')
    expect(text).toContain('Nhường/Tiếp tục: 2/1')
    expect(text).toContain('Active: 4m 51s')
    expect(text).toContain('Chờ hàng: 27s')
    expect(text).toContain('Tổng: 5m 17s')
    expect(text).toContain('Lỗi mới: 0')
    expect(text).toContain('Hoãn lịch sử: 6')
  })

  it('U2: fileLibraryApi.listFiles labels __pending__ session_id clearly without faking ready or hiding status', async () => {
    vi.spyOn(window, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          ok: true,
          contract_version: 'v1.0.0',
          core_contract_ready: true,
          is_mock: false,
          items: [
            {
              id: 'file_pend_1',
              session_id: '__pending__',
              session_title: null,
              filename: 'al_attach.txt',
              mime_type: 'text/plain',
              size_bytes: 21,
              direction: 'input',
              source: 'owner_upload',
              status: 'ready',
              created_at: '2026-12-28T00:00:00Z',
            },
          ],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    )
    const res = await fileLibraryApi.listFiles()
    expect(res.items).toHaveLength(1)
    expect(res.items[0].session_id).toBe('__pending__')
    expect(res.items[0].session_title).toBe('Chưa gắn phiên (__pending__)')
  })
})
