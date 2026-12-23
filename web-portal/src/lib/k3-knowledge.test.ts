/**
 * TEST ONLY — K3.3 Knowledge Core->UI Contract tests.
 * Verifies adminApi mapping against docs/research/evidence/k3_native_knowledge/sample_responses.json.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('./opencode-client', () => ({
  IS_ROUND_A_MOCK: false,
  OPENCODE_BASE_URL: '/api/opencode',
  OPENCODE_DIRECTORY: '/data/aiops-qwen4/workspace/portal_live',
}))

import { adminApi } from './admin-api'

describe('K3.3 Knowledge API Contract (TEST ONLY)', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('maps skills, memory, teacher_experiences, and reflection_status without mixing local_learned', async () => {
    const samplePayload = {
      files: ['systemprompt.md', 'guardrails.md', 'LongTermMEMORY.md'],
      library_index:
        '## harnesses/ses_051a9acd7181\n- cue: Kiểm tra Nginx proxy\n- harness: `harnesses/ses_051a9acd7181/harness.md` — 120 chars\n- why: `harnesses/ses_051a9acd7181/EXPERIENCE.md`',
      library_entries: [
        { session_id: 'ses_051a9acd7181', provenance: 'local_learned' },
      ],
      workspace_files: ['LongTermMEMORY.md'],
      active_workspace: '/data/aiops-qwen4/workspace/portal_live',
      skills: {
        installed_count: 22,
        discovered_count: 22,
        installed: [
          {
            id: 'nginx-reverse-proxy-diagnostics',
            name: 'nginx-reverse-proxy-diagnostics',
            description: 'Diagnose Nginx reverse proxy',
            bytes: 4120,
          },
        ],
        discovered: [],
      },
      memory: {
        primary_source: 'harness_active/LongTermMEMORY.md',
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
            id: 'EXP-INFRA-01_nginx_maintenance_query_and_webview_referer',
            domain: 'infrastructure',
            rel_path:
              'teacher_experiences/infrastructure/EXP-INFRA-01_nginx_maintenance_query_and_webview_referer.md',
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
    expect(state).not.toBeNull()
    expect(state?.skills?.installed_count).toBe(22)
    expect(state?.memory?.in_sync_with_live).toBe(true)
    expect(state?.memory?.on_demand_modules).toEqual([
      'universal_infra_invariants.md',
    ])
    expect(state?.teacher_experiences?.count).toBe(34)
    expect(state?.teacher_experiences?.provenance).toBe('teacher_candidate')
    expect(state?.experiences.length).toBe(1)
    expect(state?.experiences[0].id).toBe('ses_051a9acd7181')
    expect(state?.reflection_status?.http_status).toBe(501)
  })

  it('reads whitelisted knowledge files via /api/admin/harness/file and rejects 403', async () => {
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ok: true,
            rel_path: 'memory/universal_infra_invariants.md',
            provenance: 'memory_module',
            content: '# Universal Infra Invariants\n\nRule 1',
            bytes: 36,
            sha256: 'deadbeef',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      .mockResolvedValueOnce(new Response('forbidden_path', { status: 403 }))

    const okRes = await adminApi.getHarnessFile({
      relPath: 'memory/universal_infra_invariants.md',
    })
    expect(okRes.content).toContain('Universal Infra Invariants')
    expect(fetchSpy.mock.calls[0][0]).toContain(
      '/api/admin/harness/file?rel_path=memory%2Funiversal_infra_invariants.md'
    )

    await expect(
      adminApi.getHarnessFile({ relPath: '../etc/passwd' })
    ).rejects.toThrow('HTTP 403')
  })

  it('parses knowledge_usage on /api/admin/sessions/:id/messages', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          telemetry_synced: true,
          knowledge_usage: {
            measured: true,
            skill_calls: ['nginx-reverse-proxy-diagnostics'],
            experience_reads: [
              '/data/aiops-qwen4/knowledge_teacher/candidate_experiences/INDEX.md',
            ],
            memory_reads: [],
          },
          messages: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    )

    const detail = await adminApi.getTrajectoryDetail('ses_test_k3')
    expect(detail?.knowledge_usage?.measured).toBe(true)
    expect(detail?.knowledge_usage?.skill_calls).toEqual([
      'nginx-reverse-proxy-diagnostics',
    ])
  })
})
