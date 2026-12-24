/**
 * TEST ONLY — K3.3 / K3-FINAL-UI Knowledge Core->UI Contract & Regression Tests.
 * Covers U-F1, U-F2, U-F3 requirements.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('./opencode-client', () => ({
  IS_ROUND_A_MOCK: false,
  OPENCODE_BASE_URL: '/api/opencode',
  OPENCODE_DIRECTORY: '/data/aiops-qwen4/workspace/portal_live',
}))

import {
  adminApi,
  computeEffectiveContextLimit,
  fetchOpenCodeProviderLimits,
} from './admin-api'
import {
  mergeReadCalls,
  mergeSkillCalls,
  resolveKnowledgeFileParams,
} from '@/features/aiops-chat/components/evidence-side-panel'

describe('K3-FINAL-UI Knowledge API Contract & Status Regression (TEST ONLY)', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('supports nonempty Native Library with 3 string IDs + 34 Teacher entries + null discovered_count', async () => {
    const samplePayload = {
      files: ['systemprompt.md', 'guardrails.md', 'LongTermMEMORY.md'],
      library_index: [
        '## harnesses/ses_051a9acd7181',
        '- cue: Kiểm tra Nginx proxy',
        '- harness: `harnesses/ses_051a9acd7181/harness.md` — 120 chars',
        '- why: `harnesses/ses_051a9acd7181/EXPERIENCE.md`',
        '## harnesses/ses_a9a74ddcfe76',
        '- cue: Kiểm tra SQL Server blocking',
        '- harness: `harnesses/ses_a9a74ddcfe76/harness.md` — 140 chars',
        '- why: `harnesses/ses_a9a74ddcfe76/EXPERIENCE.md`',
        '## harnesses/ses_b3e5fe1bf905',
        '- cue: Kiểm tra disk /data',
        '- harness: `harnesses/ses_b3e5fe1bf905/harness.md` — 110 chars',
        '- why: `harnesses/ses_b3e5fe1bf905/EXPERIENCE.md`',
      ].join('\n'),
      library_entries: [
        'ses_051a9acd7181',
        'ses_a9a74ddcfe76',
        'ses_b3e5fe1bf905',
      ],
      workspace_files: ['LongTermMEMORY.md'],
      active_workspace: '/data/aiops-qwen4/workspace/portal_live',
      skills: {
        installed_count: 22,
        discovered_count: null,
        installed: [
          {
            id: 'nginx-reverse-proxy-diagnostics',
            name: 'nginx-reverse-proxy-diagnostics',
            description: 'Diagnose Nginx reverse proxy',
            rel_path: 'skills/nginx-reverse-proxy-diagnostics/SKILL.md',
            bytes: 4120,
          },
        ],
        discovered: [],
      },
      memory: {
        primary_source: 'harness_active/LongTermMEMORY.md',
        rel_path: 'LongTermMEMORY.md',
        bytes: 2910,
        sha256: 'abc123',
        in_sync_with_live: true,
        on_demand_modules: ['universal_infra_invariants.md'],
      },
      teacher_experiences: {
        count: 34,
        provenance: 'teacher_candidate',
        index_path: 'teacher_experiences/INDEX.md',
        entries: [
          {
            id: 'EXP-INFRA-01',
            domain: 'infrastructure',
            rel_path:
              'teacher_experiences/infrastructure/EXP-INFRA-01.md',
            provenance: 'teacher_candidate',
            bytes: 3840,
          },
        ],
      },
      reflection_status: {
        live_session_reflect: 'unavailable',
        http_status: 501,
        reason: 'upstream_task_scoped_only',
        ppc_endpoint: '/api/harness/improve',
      },
      ppc_state: { running: false, mode: 'IDLE' },
    }

    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(samplePayload), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    )

    const state = await adminApi.getHarnessState()
    expect(state?.experiences.map((e) => e.id)).toEqual([
      'ses_051a9acd7181',
      'ses_a9a74ddcfe76',
      'ses_b3e5fe1bf905',
    ])
    expect(state?.skills?.installed_count).toBe(22)
    expect(state?.skills?.discovered_count).toBeNull()
    expect(state?.memory?.rel_path).toBe('LongTermMEMORY.md')
    expect(state?.teacher_experiences?.count).toBe(34)
  })

  it('preserves repeated skill call statuses and marks legacy string fallbacks as unknown', () => {
    const merged = mergeSkillCalls(
      [
        { id: 'call_1', name: 'sqlserver-triage', status: 'error' },
        { id: 'call_2', name: 'sqlserver-triage', status: 'completed' },
        { id: 'call_3', name: 'nginx-diag', status: 'running' },
      ],
      {
        measured: true,
        skill_calls: ['legacy-skill-no-status'],
        experience_reads: [],
        memory_reads: [],
      }
    )

    expect(merged).toHaveLength(4)
    expect(merged[0]).toMatchObject({
      label: 'sqlserver-triage',
      status: 'error',
    })
    expect(merged[1]).toMatchObject({
      label: 'sqlserver-triage',
      status: 'completed',
    })
    expect(merged[2]).toMatchObject({
      label: 'nginx-diag',
      status: 'running',
    })
    expect(merged[3]).toMatchObject({
      label: 'legacy-skill-no-status',
      status: 'unknown',
    })
  })

  it('preserves read status (error/running/completed/unknown) without labeling failed reads as retrieved', () => {
    const merged = mergeReadCalls(
      [
        {
          id: 'r1',
          path: '/data/aiops-qwen4/harness_active/memory/universal_infra_invariants.md',
          status: 'error',
        },
        {
          id: 'r2',
          path: '/data/aiops-qwen4/knowledge_teacher/candidate_experiences/infrastructure/EXP-INFRA-01.md',
          status: 'running',
          provenance: 'teacher_candidate',
        },
      ],
      [
        {
          id: 'r3',
          path: 'harnesses/ses_051a9acd7181/EXPERIENCE.md',
          status: 'completed',
          provenance: 'local_learned',
        },
        '/data/aiops-qwen4/harness_library/aiops/INDEX.md',
      ],
      true,
      'unknown'
    )

    expect(merged[0].status).toBe('error')
    expect(merged[1].status).toBe('running')
    expect(merged[2]).toMatchObject({
      status: 'completed',
      provenance: 'local_learned',
    })
    expect(merged[3].status).toBe('unknown')
  })

  it('resolves all 5 Knowledge file path types to /api/admin/harness/file params', () => {
    expect(
      resolveKnowledgeFileParams(
        '/data/aiops-qwen4/workspace/portal_live/.opencode/skills/nginx-diag/SKILL.md'
      )
    ).toEqual({ relPath: 'skills/nginx-diag/SKILL.md' })

    expect(
      resolveKnowledgeFileParams('/data/aiops-qwen4/harness_active/LongTermMEMORY.md')
    ).toEqual({ relPath: 'LongTermMEMORY.md' })

    expect(
      resolveKnowledgeFileParams(
        '/data/aiops-qwen4/harness_active/memory/universal_infra_invariants.md'
      )
    ).toEqual({ relPath: 'memory/universal_infra_invariants.md' })

    expect(
      resolveKnowledgeFileParams(
        '/data/aiops-qwen4/knowledge_teacher/candidate_experiences/infrastructure/EXP-INFRA-01.md'
      )
    ).toEqual({ relPath: 'teacher_experiences/infrastructure/EXP-INFRA-01.md' })

    expect(
      resolveKnowledgeFileParams(
        '/data/aiops-qwen4/harness_library/aiops/harnesses/ses_051a9acd7181/EXPERIENCE.md'
      )
    ).toEqual({ sessionId: 'ses_051a9acd7181' })
  })

  it('does not mask backend HTTP 500 or 403 errors', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response('forbidden_path', { status: 403 })
    )
    await expect(
      adminApi.getHarnessFile({ relPath: '../etc/passwd' })
    ).rejects.toThrow('HTTP 403')
  })

  it('maps candidate_experience_entries separately from Local & Teacher and preserves ppc_state conflict', async () => {
    const payload = {
      files: ['LongTermMEMORY.md'],
      library_index: '',
      library_entries: ['ses_051a9acd7181'],
      local_experience_entries: [
        { session_id: 'ses_051a9acd7181', rel_path: 'harnesses/ses_051a9acd7181/EXPERIENCE.md', provenance: 'local_learned', bytes: 1200 },
      ],
      candidate_experience_entries: [
        {
          task_id: 'k4_lab_pg_locks_v1',
          rel_path: 'candidate_experiences/k4_lab_pg_locks_v1/EXPERIENCE.md',
          provenance: 'ppc_candidate',
          bytes: 9303,
          confidence: 'low',
          review_status: 'candidate',
        },
      ],
      teacher_experiences: { count: 34, provenance: 'teacher_candidate', index_path: 'teacher_experiences/INDEX.md', entries: [] },
      ppc_state: {
        running: false,
        last_result: {
          ok: false,
          status: 'CONFLICT',
          error_code: 'DUPLICATE_TASK_ID',
          task_id: 'k4_lab_pg_locks_v1',
          error: "Task ID 'k4_lab_pg_locks_v1' already exists",
        },
      },
    }

    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(payload), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    )

    const state = await adminApi.getHarnessState()
    expect(state?.experiences).toHaveLength(1)
    expect(state?.candidate_experiences).toHaveLength(1)
    expect(state?.candidate_experiences?.[0]).toMatchObject({
      task_id: 'k4_lab_pg_locks_v1',
      provenance: 'ppc_candidate',
      confidence: 'low',
      bytes: 9303,
    })
    expect(state?.ppc_state.last_result?.error_code).toBe('DUPLICATE_TASK_ID')
  })

  it('runManualPpc sends candidate_only=true (never owner_approved_promote) and surfaces conflict errors', async () => {
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: false,
            status: 'CONFLICT',
            error_code: 'DUPLICATE_TASK_ID',
            error: 'Task ID already exists',
          }),
          { status: 409, headers: { 'Content-Type': 'application/json' } }
        )
      )

    await expect(
      adminApi.runManualPpc({ task_id: 'k4_lab_pg_locks_v1', prompt: 'test' })
    ).rejects.toThrow('Task ID already exists')

    const sentBody = JSON.parse(String(fetchSpy.mock.calls[0][1]?.body))
    expect(sentBody.candidate_only).toBe(true)
    expect(sentBody.owner_approved_promote).toBeUndefined()
  })

  it('reviewPpcCandidate requires valid 64-hex sha256 in request and response and rejects backend failures', async () => {
    const validSha = '2fd296114275b5c0c9883a76a04133e22f8791df64a1fc102826c15f47692bd2'
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            status: 'accepted',
            task_id: 'k4_rem_e2e_accept',
            sha256: validSha,
            version: validSha,
          }),
          {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({ ok: false, error_code: 'STALE_CHECKSUM', error: 'STALE_CHECKSUM' }),
          {
            status: 409,
            headers: { 'Content-Type': 'application/json' },
          }
        )
      )

    const ok = await adminApi.reviewPpcCandidate({
      task_id: 'k4_rem_e2e_accept',
      decision: 'accept',
      version: validSha,
      sha256: validSha,
    })
    expect(ok.status).toBe('accepted')
    expect(ok.sha256).toBe(validSha)
    expect(fetchSpy.mock.calls[0][0]).toBe(
      '/api/admin/harness/candidates/k4_rem_e2e_accept/accept'
    )
    const sent = JSON.parse(String(fetchSpy.mock.calls[0][1]?.body))
    expect(sent).toMatchObject({
      sha256: validSha,
      expected_sha256: validSha,
      version: validSha,
    })

    await expect(
      adminApi.reviewPpcCandidate({
        task_id: 'k4_rem_e2e_accept',
        decision: 'reject',
        sha256: validSha,
      })
    ).rejects.toThrow('STALE_CHECKSUM')
    expect(fetchSpy.mock.calls[1][0]).toBe(
      '/api/admin/harness/candidates/k4_rem_e2e_accept/reject'
    )
  })

  it('FIX 1: maps top-level Core strata_slots (status/parallel/running/queued/available) without fabricating missing telemetry', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          files: ['LongTermMEMORY.md'],
          library_index: '',
          library_entries: [],
          strata_slots: {
            status: 'measured',
            parallel: 3,
            running: 1,
            queued: 2,
            available: 2,
          },
          ppc_state: { running: false, active_task_id: null, last_result: null },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    )

    const measured = await adminApi.getHarnessState()
    expect(measured?.candidate_experiences).toBeNull()
    expect(measured?.strata_slots).toEqual({
      status: 'measured',
      parallel: 3,
      running: 1,
      queued: 2,
      available: 2,
    })

    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          files: ['LongTermMEMORY.md'],
          library_index: '',
          library_entries: [],
          strata_slots: { status: 'unknown' },
          candidate_experience_entries: [
            { task_id: 'cand_no_status', conditions: null },
          ],
          ppc_state: { running: false },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    )

    const unknownSlots = await adminApi.getHarnessState()
    expect(unknownSlots?.strata_slots).toEqual({
      status: 'unknown',
      parallel: null,
      running: null,
      queued: null,
      available: null,
    })
    expect(unknownSlots?.candidate_experiences).toHaveLength(1)
    expect(unknownSlots?.candidate_experiences?.[0].review_status).toBe('unknown')
    expect(unknownSlots?.candidate_experiences?.[0].conditions).toBeNull()
  })

  it('FIX 3 & 4: rejects missing/invalid/mismatched SHA-256 on reviewPpcCandidate and invalid status/path on runManualPpc', async () => {
    const validSha = '1b5906093afa52355d11778abcdbf17c89106a7b51f655cd7d0d2f76db969c63'
    const otherSha = '2fd296114275b5c0c9883a76a04133e22f8791df64a1fc102826c15f47692bd2'

    // runManualPpc valid Core response with experience_rel_path
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            status: 'ok',
            task_id: 't1',
            experience_rel_path: 'candidate_experiences/t1/EXPERIENCE.md',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      // status=unknown should fail
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            status: 'unknown',
            task_id: 't1',
            experience_rel_path: 'candidate_experiences/t1/EXPERIENCE.md',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      // mismatched experience_rel_path should fail
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            status: 'ok',
            task_id: 't1',
            experience_rel_path: 'candidate_experiences/other_task/EXPERIENCE.md',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      // reviewPpcCandidate HTTP 200 missing sha256
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({ ok: true, task_id: 'k4_test', status: 'accepted' }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      // reviewPpcCandidate HTTP 200 invalid sha256
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            task_id: 'k4_test',
            status: 'accepted',
            sha256: 'not_hex',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      // reviewPpcCandidate HTTP 200 mismatched sha256
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            task_id: 'k4_test',
            status: 'accepted',
            sha256: otherSha,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )

    const ppcOk = await adminApi.runManualPpc({ task_id: 't1', prompt: 'check' })
    expect(ppcOk.rel_path).toBe('candidate_experiences/t1/EXPERIENCE.md')

    await expect(
      adminApi.runManualPpc({ task_id: 't1', prompt: 'check' })
    ).rejects.toThrow("status='unknown'")

    await expect(
      adminApi.runManualPpc({ task_id: 't1', prompt: 'check' })
    ).rejects.toThrow('không khớp task_id')

    await expect(
      adminApi.reviewPpcCandidate({
        task_id: 'k4_test',
        decision: 'accept',
        sha256: '',
      })
    ).rejects.toThrow('SHA-256')

    await expect(
      adminApi.reviewPpcCandidate({
        task_id: 'k4_test',
        decision: 'accept',
        sha256: validSha,
      })
    ).rejects.toThrow('thiếu hoặc sai định dạng mã kiểm tra SHA-256')

    await expect(
      adminApi.reviewPpcCandidate({
        task_id: 'k4_test',
        decision: 'accept',
        sha256: validSha,
      })
    ).rejects.toThrow('thiếu hoặc sai định dạng mã kiểm tra SHA-256')

    await expect(
      adminApi.reviewPpcCandidate({
        task_id: 'k4_test',
        decision: 'accept',
        sha256: validSha,
      })
    ).rejects.toThrow('stale checksum')
  })

  it('DEF-01: computeEffectiveContextLimit reflects real provider cap (e.g. 64K vs Strata 256K) without hardcoding', () => {
    expect(
      computeEffectiveContextLimit({
        providerContext: 65536,
        strataContext: 262144,
      })
    ).toEqual({
      effectiveTokens: 65536,
      providerTokens: 65536,
      strataTokens: 262144,
      isProviderCapped: true,
    })

    expect(
      computeEffectiveContextLimit({
        providerContext: 262144,
        strataContext: 262144,
      })
    ).toEqual({
      effectiveTokens: 262144,
      providerTokens: 262144,
      strataTokens: 262144,
      isProviderCapped: false,
    })

    expect(
      computeEffectiveContextLimit({
        providerContext: null,
        strataContext: null,
      })
    ).toEqual({
      effectiveTokens: null,
      providerTokens: null,
      strataTokens: null,
      isProviderCapped: false,
    })
  })

  it('F07 & F08: selects exact providerID/modelID without picking first default, and keeps unknown status counts as null (never 0)', async () => {
    const fakeClient = {
      config: {
        providers: async () => ({
          data: {
            default: {
              opencode: 'big-pickle',
              strata: 'qwen4-35b-a3b-compact',
            },
            providers: [
              {
                id: 'opencode',
                models: {
                  'big-pickle': { id: 'big-pickle', limit: { context: 200000, output: 32000 } },
                },
              },
              {
                id: 'strata',
                models: {
                  'qwen4-35b-a3b-compact': {
                    id: 'qwen4-35b-a3b-compact',
                    limit: { context: 262144, output: 65536 },
                  },
                },
              },
            ],
          },
        }),
      },
    }

    const exact = await fetchOpenCodeProviderLimits(fakeClient, {
      providerID: 'strata',
      modelID: 'qwen4-35b-a3b-compact',
    })
    expect(exact).toEqual({
      context: 262144,
      output: 65536,
      providerID: 'strata',
      modelID: 'qwen4-35b-a3b-compact',
    })

    const unknownModel = await fetchOpenCodeProviderLimits(fakeClient, {
      providerID: 'strata',
      modelID: 'missing-model',
    })
    expect(unknownModel.context).toBeNull()

    const noTarget = await fetchOpenCodeProviderLimits(fakeClient)
    expect(noTarget.context).toBeNull()

    // F08: unknown status counts must remain null, not 0
    vi.stubEnv('VITE_OPENCODE_MOCK', 'false')
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          chat_live_exclusive: true,
          opencode_serve_up: true,
          strata_up: true,
          status: 'idle',
          opencode_session_statuses: { status: 'unknown' },
          opencode_pending_permissions: { status: 'unknown' },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    )
    const st = await adminApi.getStatus()
    expect(st.opencode_busy_count).toBeNull()
    expect(st.opencode_pending_count).toBeNull()
  })

  it('Learning API integration parses /api/learning/status, /candidates, and /retrieval-evidence faithfully and surfaces HTTP errors', async () => {
    vi.stubEnv('VITE_OPENCODE_MOCK', 'false')
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            auto_reflection_enabled: false,
            model_driven: true,
            requires_owner_admission: true,
            live_reflect_501_preserved: true,
            total_candidates: 21,
            counts_by_lifecycle_state: {
              FAILED_UNKNOWN: 18,
              STALE: 2,
              SCHEMA_VALID: 1,
            },
            last_watcher_error: null,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ ok: false, error: 'Forbidden' }), {
          status: 403,
          headers: { 'Content-Type': 'application/json' },
        })
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            items: [
              {
                session_id: 'ses_target',
                msg_id: 'msg_1',
                filePath: '/data/aiops-qwen4/harness_library/aiops/INDEX.md',
                retrieved_sha256: '9c35858cd9405653068878cade3bb79d1d4bc123dfca0ab5791a4a833ad30cb6',
                retrieval_status: 'RETRIEVED',
                application_status: 'APPLIED',
                subsequent_action_tools: 5,
                output_bytes: 1839,
              },
              {
                session_id: 'ses_other',
                msg_id: 'msg_2',
                filePath: '/data/aiops-qwen4/harness_library/aiops/harnesses/ses_051a9acd7181/EXPERIENCE.md',
                retrieval_status: 'RETRIEVED',
                output_bytes: 2563,
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            candidates: [
              {
                candidate_id: 'auto_82a982aa77',
                lifecycle_state: 'SCHEMA_VALID',
                schema_valid: true,
                knowledge_verified: false,
                session_id: 'ses_d5a724fc4ffexUr91WSbnDt2gs',
                sha256: '6db12c3e8d30fb04177467b5923a188e5817abce867962fd8edb92165485ae98',
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )

    const statusOk = await adminApi.getLearningStatus()
    expect(statusOk?.ok).toBe(true)
    expect(statusOk?.model_driven).toBe(true)
    expect(statusOk?.counts_by_lifecycle_state?.SCHEMA_VALID).toBe(1)

    const status403 = await adminApi.getLearningStatus()
    expect(status403?.ok).toBe(false)
    expect(status403?.http_status).toBe(403)

    const evidence = await adminApi.getLearningRetrievalEvidence('ses_target')
    expect(evidence?.ok).toBe(true)
    expect(evidence?.items).toHaveLength(1)
    expect(evidence?.items[0].retrieval_status).toBe('RETRIEVED')
    expect(evidence?.items[0].application_status).toBe('APPLIED')
    expect(evidence?.items[0].subsequent_action_tools).toBe(5)

    const cands = await adminApi.getLearningCandidates()
    expect(cands?.ok).toBe(true)
    expect(cands?.candidates[0].lifecycle_state).toBe('SCHEMA_VALID')
    expect(cands?.candidates[0].knowledge_verified).toBe(false)
  })

  it('v2.1 contract: parses context_capability, SAME/CHANGED/UNKNOWN provenance, and handles historical export 200 vs 409 revision_unavailable', async () => {
    vi.stubEnv('VITE_OPENCODE_MOCK', 'false')
    const curSha = 'a'.repeat(64)
    const oldSha = 'b'.repeat(64)
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            contract_version: 'v2.1',
            context_capability: {
              context_limit: 262144,
              output_reserve: 16384,
              source: 'strata_v1_models',
              context_verified: true,
              mode: 'ESTIMATED',
            },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            contract_version: 'v2.1',
            items: [
              {
                session_id: 'ses_1',
                filePath: '/data/aiops-qwen4/harness_library/aiops/INDEX.md',
                revision_status: 'UNKNOWN',
                original_artifact_sha256: 'UNKNOWN',
                read_time_artifact_sha256: 'UNKNOWN',
                tool_output_sha256: curSha,
                current_disk_sha256: curSha,
              },
              {
                session_id: 'ses_1',
                filePath: '/data/aiops-qwen4/workspace/portal_live/a.log',
                revision_status: 'SAME',
                read_time_artifact_sha256: curSha,
                current_disk_sha256: curSha,
              },
              {
                session_id: 'ses_1',
                filePath: '/data/aiops-qwen4/workspace/portal_live/b.log',
                revision_status: 'CHANGED',
                read_time_artifact_sha256: oldSha,
                current_disk_sha256: curSha,
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      .mockResolvedValueOnce(
        new Response('raw-bytes', {
          status: 200,
          headers: {
            'Content-Type': 'application/octet-stream',
            'X-Artifact-SHA256': curSha,
            'Content-Disposition': 'attachment; filename="INDEX.md"',
          },
        })
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: false,
            error: 'revision_unavailable',
            requested_revision: oldSha,
            current_disk_sha256: curSha,
          }),
          { status: 409, headers: { 'Content-Type': 'application/json' } }
        )
      )

    const status = await adminApi.getLearningStatus()
    expect(status?.context_capability?.context_verified).toBe(true)
    expect(status?.context_capability?.mode).toBe('ESTIMATED')

    const ret = await adminApi.getLearningRetrievalEvidence('ses_1')
    expect(ret?.contract_version).toBe('v2.1')
    expect(ret?.items.map((i) => i.revision_status)).toEqual(['UNKNOWN', 'SAME', 'CHANGED'])

    const okExp = await adminApi.exportLearningArtifact({
      path: '/data/aiops-qwen4/harness_library/aiops/INDEX.md',
      revision: curSha,
    })
    expect(okExp.ok).toBe(true)
    expect(okExp.sha256).toBe(curSha)
    expect(String(fetchSpy.mock.calls[2][0])).toContain(`revision=${curSha}`)

    const conflictExp = await adminApi.exportLearningArtifact({
      path: '/data/aiops-qwen4/workspace/portal_live/b.log',
      revision: oldSha,
    })
    expect(conflictExp.ok).toBe(false)
    expect(conflictExp.status).toBe(409)
    expect(conflictExp.error).toBe('revision_unavailable')
    expect(conflictExp.requested_revision).toBe(oldSha)
  })
})
