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

import { adminApi } from './admin-api'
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

  it('reviewPpcCandidate sends version/sha256 and rejects backend failures without fake success', async () => {
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ ok: true, status: 'admitted', task_id: 'k4_test' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ ok: false, error: 'STALE_SHA256' }), {
          status: 409,
          headers: { 'Content-Type': 'application/json' },
        })
      )

    const ok = await adminApi.reviewPpcCandidate({
      task_id: 'k4_test',
      decision: 'accept',
      version: 'v1',
      sha256: 'abc123',
    })
    expect(ok.status).toBe('admitted')
    expect(fetchSpy.mock.calls[0][0]).toBe(
      '/api/admin/harness/candidates/k4_test/accept'
    )
    const sent = JSON.parse(String(fetchSpy.mock.calls[0][1]?.body))
    expect(sent).toMatchObject({
      sha256: 'abc123',
      expected_sha256: 'abc123',
      version: 'v1',
    })

    await expect(
      adminApi.reviewPpcCandidate({
        task_id: 'k4_test',
        decision: 'reject',
        sha256: 'abc123',
      })
    ).rejects.toThrow('STALE_SHA256')
    expect(fetchSpy.mock.calls[1][0]).toBe(
      '/api/admin/harness/candidates/k4_test/reject'
    )
  })

  it('K4-09/K4-08/K4-05: preserves missing candidate_experience_entries as null, missing status as unknown, conditions as null, and slots', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          files: ['LongTermMEMORY.md'],
          library_index: '',
          library_entries: [],
          ppc_state: {
            running: false,
            status: 'SLOTS_BUSY',
            slots: { parallel: 3, active: 2, queued: 1, available: 0 },
          },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    )

    const missingCand = await adminApi.getHarnessState()
    expect(missingCand?.candidate_experiences).toBeNull()
    expect(missingCand?.ppc_state.status).toBe('SLOTS_BUSY')
    expect(missingCand?.ppc_state.slots).toEqual({
      parallel: 3,
      active: 2,
      queued: 1,
      available: 0,
    })

    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          files: ['LongTermMEMORY.md'],
          library_index: '',
          library_entries: [],
          candidate_experience_entries: [
            { task_id: 'cand_no_status', conditions: null },
          ],
          ppc_state: { running: false },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    )

    const missingStatus = await adminApi.getHarnessState()
    expect(missingStatus?.candidate_experiences).toHaveLength(1)
    expect(missingStatus?.candidate_experiences?.[0].review_status).toBe('unknown')
    expect(missingStatus?.candidate_experiences?.[0].conditions).toBeNull()
  })

  it('K4-06/K4-10/K4-01: rejects malformed HTTP 200 on runManualPpc and missing/mismatched checksum on reviewPpcCandidate', async () => {
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ task_id: 't1', status: 'done' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({ ok: true, task_id: 't1', status: 'done' }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            task_id: 'k4_test',
            status: 'accepted',
            sha256: 'different_server_sha',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )

    await expect(
      adminApi.runManualPpc({ task_id: 't1', prompt: 'check' })
    ).rejects.toThrow('Không thể khởi chạy PPC')

    await expect(
      adminApi.runManualPpc({ task_id: 't1', prompt: 'check' })
    ).rejects.toThrow('thiếu thông tin ứng viên')

    await expect(
      adminApi.reviewPpcCandidate({
        task_id: 'k4_test',
        decision: 'accept',
        sha256: '',
      })
    ).rejects.toThrow('Thiếu mã kiểm tra SHA-256')

    await expect(
      adminApi.reviewPpcCandidate({
        task_id: 'k4_test',
        decision: 'accept',
        sha256: 'viewed_sha',
      })
    ).rejects.toThrow('stale checksum')
  })
})
