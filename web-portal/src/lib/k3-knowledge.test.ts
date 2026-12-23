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
})
