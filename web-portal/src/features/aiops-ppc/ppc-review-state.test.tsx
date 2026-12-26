import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { render } from 'vitest-browser-react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { SidebarProvider } from '@/components/ui/sidebar'
import { adminApi } from '@/lib/admin-api'
import type { HarnessState } from '@/mocks/admin-fixtures'
import { WatcherProgressBar } from '@/components/watcher-progress-bar'
import { AiopsPpcPage, resolveSkillsDiscoveryDisplay } from './index'

const SHA_1 =
  '1b5906093afa52355d11778abcdbf17c89106a7b51f655cd7d0d2f76db969c63'
const SHA_2 =
  '2fd296114275b5c0c9883a76a04133e22f8791df64a1fc102826c15f47692bd2'

function buildState(shaPending = SHA_1): HarnessState {
  return {
    harness_files_count: 26,
    files: ['LongTermMEMORY.md'],
    workspace_files: [],
    library_index: '',
    strata_slots: {
      status: 'measured',
      parallel: 3,
      running: 1,
      queued: 2,
      available: 2,
    },
    candidate_experiences: [
      {
        task_id: 'cand_pending',
        rel_path: 'candidate_experiences/cand_pending/EXPERIENCE.md',
        provenance: 'ppc_candidate',
        review_status: 'pending_review',
        sha256: shaPending,
        version: shaPending,
        bytes: 1200,
        conditions: null,
      },
      {
        task_id: 'cand_accepted',
        rel_path: 'candidate_experiences/cand_accepted/EXPERIENCE.md',
        provenance: 'ppc_candidate',
        review_status: 'accepted',
        sha256: SHA_2,
        version: SHA_2,
        bytes: 1200,
        conditions: null,
      },
      {
        task_id: 'cand_admitted',
        rel_path: 'candidate_experiences/cand_admitted/EXPERIENCE.md',
        provenance: 'ppc_candidate',
        review_status: 'admitted',
        sha256: SHA_2,
        version: SHA_2,
        bytes: 1200,
        conditions: null,
      },
      {
        task_id: 'cand_rejected',
        rel_path: 'candidate_experiences/cand_rejected/EXPERIENCE.md',
        provenance: 'ppc_candidate',
        review_status: 'rejected',
        sha256: SHA_2,
        version: SHA_2,
        bytes: 1200,
        conditions: null,
      },
      {
        task_id: 'cand_incomplete',
        rel_path: 'candidate_experiences/cand_incomplete/EXPERIENCE.md',
        provenance: 'ppc_candidate',
        review_status: 'incomplete',
        sha256: SHA_2,
        version: SHA_2,
        bytes: 1200,
        conditions: null,
      },
      {
        task_id: 'cand_unknown',
        rel_path: 'candidate_experiences/cand_unknown/EXPERIENCE.md',
        provenance: 'ppc_candidate',
        review_status: 'unknown',
        sha256: SHA_2,
        version: SHA_2,
        bytes: 1200,
        conditions: null,
      },
    ],
    ppc_state: {
      mode: 'IDLE',
      status: null,
      running: false,
      active_job: null,
      active_task_id: null,
      last_result: null,
      selector_strategy: 'native-harness2',
      last_run_at: '',
      note: '',
    },
    experiences: [],
    is_mock: false,
  }
}

describe('AiopsPpcPage K4-FINAL-CLOSURE component gates', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('FIX 1 & 2: displays top-level strata_slots and disables both accept & reject for all non-pending_review states', async () => {
    vi.spyOn(adminApi, 'getHarnessState').mockResolvedValue(buildState(SHA_1))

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

    await expect
      .element(screen.getByText(/running 1 \/ queued 2 \/ available 2 \(P=3\)/))
      .toBeVisible()

    const acceptButtons = screen.getByRole('button', { name: 'Tiếp nhận' }).all()
    const rejectButtons = screen.getByRole('button', { name: 'Từ chối' }).all()

    expect(acceptButtons).toHaveLength(6)
    expect(rejectButtons).toHaveLength(6)

    // Index 0 is pending_review -> enabled
    await expect.element(acceptButtons[0]).toBeEnabled()
    await expect.element(rejectButtons[0]).toBeEnabled()

    // Indices 1..5 are accepted, admitted, rejected, incomplete, unknown -> ALL disabled
    for (let i = 1; i < 6; i++) {
      await expect.element(acceptButtons[i]).toBeDisabled()
      await expect.element(rejectButtons[i]).toBeDisabled()
    }
  })

  it('FIX 3: keeps viewed SHA-256 snapshot fixed when background refetch detects server change and blocks confirm until re-read', async () => {
    let serverState = buildState(SHA_1)
    vi.spyOn(adminApi, 'getHarnessState').mockImplementation(
      async () => serverState
    )
    vi.spyOn(adminApi, 'getHarnessFile').mockResolvedValue({
      content: '# cand_pending v1',
      sha256: SHA_1,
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

    await expect
      .element(screen.getByText('cand_pending', { exact: true }))
      .toBeVisible()
    const acceptButtons = screen.getByRole('button', { name: 'Tiếp nhận' }).all()
    await acceptButtons[0].click()

    await expect
      .element(screen.getByText(`SHA-256 đã xem: ${SHA_1.slice(0, 16)}`))
      .toBeVisible()

    // Simulate background refetch returning updated SHA_2 on server
    serverState = buildState(SHA_2)
    await qc.invalidateQueries({ queryKey: ['admin-harness'] })

    await expect
      .element(screen.getByText(/Cảnh báo Stale Checksum/i))
      .toBeVisible()
    await expect
      .element(screen.getByRole('button', { name: 'Xác nhận tiếp nhận' }))
      .toBeDisabled()
    await expect
      .element(screen.getByRole('button', { name: 'Đọc lại nội dung mới' }))
      .toBeVisible()
  })

  it('renders Core Learning status and candidates distinguishing SCHEMA_VALID from knowledge_verified', async () => {
    vi.spyOn(adminApi, 'getHarnessState').mockResolvedValue(buildState(SHA_1))
    vi.spyOn(adminApi, 'getLearningStatus').mockResolvedValue({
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
    })
    vi.spyOn(adminApi, 'getLearningCandidates').mockResolvedValue({
      ok: true,
      candidates: [
        {
          candidate_id: 'auto_82a982aa77',
          lifecycle_state: 'SCHEMA_VALID',
          schema_valid: true,
          knowledge_verified: false,
          session_id: 'ses_d5a724fc4ffexUr91WSbnDt2gs',
          cue: 'ssh_read BLOCKED fallback -> ss -ltnp',
          sha256: SHA_1,
          version: 1,
          provenance: { source_type: 'model_driven_session_reflection' },
        },
      ],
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

    await expect
      .element(screen.getByText('auto_82a982aa77', { exact: true }))
      .toBeVisible()
    await expect
      .element(screen.getByText(/Hợp lệ schema \(SCHEMA_VALID\)/))
      .toBeVisible()
    await expect
      .element(screen.getByText(/knowledge_verified: false/))
      .toBeVisible()
  })

  it('separates Automatic Reflection/Admission/Teacher MCP from Native 501 and keeps MANIFEST in expandable technical diagnostics', async () => {
    const stateWith501 = buildState(SHA_1)
    stateWith501.reflection_status = {
      live_session_reflect: 'unavailable',
      http_status: 501,
      reason: 'upstream_task_scoped_only',
    }
    vi.spyOn(adminApi, 'getHarnessState').mockResolvedValue(stateWith501)
    vi.spyOn(adminApi, 'getLearningStatus').mockResolvedValue({
      ok: true,
      auto_reflection_enabled: true,
      auto_admit_enabled: true,
      teacher_mcp_enabled: false,
      model_driven: true,
      requires_owner_admission: false,
      total_candidates: 21,
      counts_by_lifecycle_state: { FAILED_UNKNOWN: 21 },
      last_watcher_error: null,
    })
    vi.spyOn(adminApi, 'getLearningCandidates').mockResolvedValue({
      ok: true,
      candidates: [],
    })
    vi.spyOn(adminApi, 'getLearningRetrievalEvidence').mockResolvedValue({
      ok: true,
      items: [],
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

    await expect
      .element(screen.getByText('Automatic Reflection:', { exact: false }))
      .toBeVisible()
    await expect
      .element(screen.getByText('Automatic Admission:', { exact: false }))
      .toBeVisible()
    await expect
      .element(screen.getByText('Teacher MCP: Tắt', { exact: false }))
      .toBeVisible()
    await expect
      .element(screen.getByText('Teacher MCP: false', { exact: false }))
      .toBeVisible()
    // Technical diagnostics collapsed by default
    const toggleBtn = screen.getByRole('button', {
      name: /Chẩn đoán kỹ thuật, MANIFEST, INDEX\.md & Raw API/i,
    })
    await expect.element(toggleBtn).toBeVisible()
    await toggleBtn.click()
    await expect
      .element(screen.getByText(/Native Harness² Session Reflect/i))
      .toBeVisible()
    await expect
      .element(screen.getByText(/HTTP 501 · upstream_task_scoped_only/i))
      .toBeVisible()
  })

  it('T01-T09: renders Harness Integrity MATCH, MISMATCH, MISSING, and filters issues accurately', async () => {
    const state = buildState(SHA_1)
    state.integrity = {
      schema_version: 'harness_integrity_v1',
      verified_at: '2026-12-25T06:33:52Z',
      scope: 'harness_active_vs_portal_live',
      overall_status: 'MISMATCH',
      upstream_harness2: {
        status: 'MISSING',
        expected_count: 39,
        actual_count: 38,
        verified_count: 38,
        missing_files: ['core/missing_mod.py'],
        mismatched_files: [],
      },
      skills: {
        status: 'MISMATCH',
        expected_count: 22,
        actual_count: 22,
        verified_count: 21,
        runtime_discovered_count: 22,
        runtime_accessible: true,
        mismatched_files: ['ha-failover/SKILL.md'],
        files: [
          {
            name: 'ha-failover',
            path: 'ha-failover/SKILL.md',
            source_sha256: SHA_1,
            target_sha256: SHA_2,
            status: 'MISMATCH',
          },
          {
            name: 'nginx-diagnostics',
            path: 'nginx-diagnostics/SKILL.md',
            source_sha256: SHA_1,
            target_sha256: SHA_1,
            status: 'MATCH',
          },
        ],
      },
      memory: {
        status: 'MISMATCH',
        source_path: '/data/harness_active/LongTermMEMORY.md',
        target_path: '/data/portal_live/LongTermMEMORY.md',
        source_sha256: SHA_1,
        target_sha256: SHA_2,
        on_demand_modules: { status: 'MATCH', source_count: 5, target_count: 5, verified_count: 5 },
      },
      experience_library: {
        status: 'MISMATCH',
        index_entry_count: 19,
        artifact_count: 20,
        verified_count: 19,
        index_inconsistencies: ['artifact_missing_from_index:auto_d2c44fbf2c'],
        portal_live_accessible: true,
        agents_pointer_present: true,
        entries: [
          {
            id: 'auto_d2c44fbf2c',
            path: 'harnesses/auto_d2c44fbf2c/EXPERIENCE.md',
            sha256: SHA_1,
            in_index: false,
            status: 'MISMATCH',
          },
        ],
      },
    }
    vi.spyOn(adminApi, 'getHarnessState').mockResolvedValue(state)
    vi.spyOn(adminApi, 'getLearningStatus').mockResolvedValue({ ok: true })
    vi.spyOn(adminApi, 'getLearningCandidates').mockResolvedValue({ ok: true, candidates: [] })
    vi.spyOn(adminApi, 'getLearningRetrievalEvidence').mockResolvedValue({ ok: true, items: [] })

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const screen = await render(
      <QueryClientProvider client={qc}>
        <SidebarProvider>
          <AiopsPpcPage />
        </SidebarProvider>
      </QueryClientProvider>
    )

    await expect.element(screen.getByText('38/39 tệp xác minh')).toBeVisible()
    await expect.element(screen.getByText('21/22 SKILL.md · Runtime: 22')).toBeVisible()

    const integrityTab = screen.getByRole('tab', { name: /Đối soát Integrity/i })
    await integrityTab.click()

    await expect
      .element(screen.getByText('Experience Library: artifact_missing_from_index:auto_d2c44fbf2c'))
      .toBeVisible()
    await expect.element(screen.getByText('Upstream missing: core/missing_mod.py')).toBeVisible()

    await screen.getByRole('button', { name: 'Chỉ lệch / thiếu' }).click()
    await expect.element(screen.getByText('ha-failover', { exact: true })).toBeVisible()
    await expect.element(screen.getByText('nginx-diagnostics', { exact: true })).not.toBeInTheDocument()
  })

  it('resolveSkillsDiscoveryDisplay distinguishes measured zero, measured data, unknown, stale, mismatch, and unavailable', () => {
    expect(
      resolveSkillsDiscoveryDisplay({
        skills: { runtime_discovery: { status: 'measured', count: 0 } },
      })
    ).toEqual({ text: '0 (đã đo)', state: 'measured_zero' })

    expect(
      resolveSkillsDiscoveryDisplay({
        skills: { runtime_discovery: { status: 'measured', count: 22 } },
      })
    ).toEqual({ text: '22', state: 'measured' })

    expect(
      resolveSkillsDiscoveryDisplay({
        skills: { runtime_discovery: { status: 'unknown', count: null }, discovered_count: 10 },
      })
    ).toEqual({ text: 'Chưa đo (UNKNOWN)', state: 'unknown' })

    expect(
      resolveSkillsDiscoveryDisplay({
        skills: { runtime_discovery: { status: 'unavailable' }, discovered_count: 10 },
      })
    ).toEqual({ text: 'Không khả dụng', state: 'unavailable' })

    expect(
      resolveSkillsDiscoveryDisplay({
        skills: { runtime_discovery: { status: 'measured', count: 21 } },
        integrity: { skills: { status: 'MISMATCH', runtime_discovered_count: 21 } },
      })
    ).toEqual({ text: '21 (lệch đối soát)', state: 'mismatch' })

    expect(
      resolveSkillsDiscoveryDisplay({
        skills: { discovered_count: 15 },
      })
    ).toEqual({ text: '15 (dữ liệu cũ)', state: 'stale' })

    expect(resolveSkillsDiscoveryDisplay(null)).toEqual({
      text: 'Không khả dụng',
      state: 'unavailable',
    })
  })

  it('V5 WatcherProgressBar displays backoff/deferred states, ETA UNKNOWN, never false 100%, and recovery/last error', async () => {
    const screen = await render(
      <WatcherProgressBar
        wp={{
          state: 'all_backoff',
          eligible_sessions: 67,
          processed_sessions: 10,
          pending_count: 50,
          retry_count: 5,
          deferred_count: 2,
          failed_count: 1,
          success_count: 8,
          no_learning_count: 1,
          percent: 100,
          eta_status: 'UNKNOWN',
          eta_seconds: null,
        }}
        recoveryRequired={true}
        recoveryError='checkpoint_corrupt'
        lastError='strata_timeout_900s'
      />
    )

    await expect.element(screen.getByText('Tạm giãn (Backoff)')).toBeVisible()
    await expect.element(screen.getByText('Cần phục hồi (recovery_required)')).toBeVisible()
    await expect.element(screen.getByText('UNKNOWN (chưa đủ dữ liệu)')).toBeVisible()
    expect(screen.container.textContent).not.toContain('100.0%')
    await expect.element(screen.getByText(/Lỗi Watcher gần nhất: strata_timeout_900s/)).toBeVisible()
    await expect.element(screen.getByText(/Lỗi phục hồi: checkpoint_corrupt/)).toBeVisible()

    // Also test resuming_admission, resuming_registry_sync, partial_pending, and perSessionErrors
    const s2 = await render(
      <WatcherProgressBar
        wp={{ state: 'resuming_admission', percent: 100, eta_status: 'UNKNOWN' }}
        lastRegistrySyncError='registry_sync_failed'
        perSessionErrors={{ ses_err_1: 'RuntimeError: reflection_retry_pending' }}
      />
    )
    await expect.element(s2.getByText('Đang tiếp tục Admission (resuming_admission)')).toBeVisible()
    expect(s2.container.textContent).not.toContain('100.0%')
    await expect.element(s2.getByText(/Lỗi đồng bộ Registry: registry_sync_failed/)).toBeVisible()
    await expect.element(s2.getByText(/Lỗi phiên ses_err_1/)).toBeVisible()

    const s3 = await render(<WatcherProgressBar wp={{ state: 'resuming_registry_sync' }} />)
    await expect.element(s3.getByText('Đang đồng bộ Registry (resuming_registry_sync)')).toBeVisible()

    const s4 = await render(<WatcherProgressBar wp={{ state: 'partial_pending', percent: 100 }} />)
    await expect.element(s4.getByText('Chờ xử lý phần còn lại (partial_pending)')).toBeVisible()
    expect(s4.container.textContent).not.toContain('100.0%')
  })

  it('V5 Script & Research Libraries render VALIDATED/FRESH vs UNVERIFIED/STALE_HASH_MISMATCH/NEEDS_REVALIDATION and API errors', async () => {
    vi.spyOn(adminApi, 'getHarnessState').mockResolvedValue(buildState())
    vi.spyOn(adminApi, 'getLearningStatus').mockResolvedValue({
      ok: true,
      scripts_count: 2,
      research_notes_count: 2,
    })
    vi.spyOn(adminApi, 'getLearningCandidates').mockResolvedValue({ ok: true, candidates: [] })
    vi.spyOn(adminApi, 'getLearningRetrievalEvidence').mockResolvedValue({ ok: true, items: [] })
    vi.spyOn(adminApi, 'getLearningScripts').mockResolvedValue({
      ok: true,
      scripts: [
        {
          id: 'scr_1',
          title: 'pg_health.py',
          status: 'VALIDATED',
          version: '1.0',
          test_passed: true,
          exit_code: 0,
          executed_sha256: 'abcdef1234567890abcdef',
          evidence_links: ['ses_1'],
        },
        {
          id: 'scr_2',
          title: 'unverified_tool.py',
          status: 'STALE_HASH_MISMATCH',
          test_passed: null,
        },
      ],
    })
    vi.spyOn(adminApi, 'getLearningResearch').mockResolvedValue({
      ok: true,
      research: [
        {
          research_id: 'res_1',
          topic: 'PG16 WAL Tuning',
          effective_status: 'UNVERIFIED',
          verification_status: 'UNVERIFIED',
          freshness_status: 'FRESH',
          freshness_ttl_days: 30,
          sources: ['https://postgresql.org/docs'],
          verified_claims: ['wal_compression reduces I/O'],
          uncertainty: 'Depends on workload',
        },
        {
          id: 'res_2',
          title: 'Old Kernel Note',
          status: 'NEEDS_REVALIDATION',
        },
      ],
    })

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const screen = await render(
      <QueryClientProvider client={qc}>
        <SidebarProvider>
          <AiopsPpcPage />
        </SidebarProvider>
      </QueryClientProvider>
    )

    await expect.element(screen.getByText('pg_health.py')).toBeVisible()
    await expect.element(screen.getByText('VALIDATED', { exact: true })).toBeVisible()
    await expect.element(screen.getByText('STALE_HASH_MISMATCH', { exact: true })).toBeVisible()
    await expect.element(screen.getByText('PG16 WAL Tuning')).toBeVisible()
    await expect.element(screen.getByText('UNVERIFIED', { exact: true })).toBeVisible()
    await expect.element(screen.getByText('freshness: FRESH', { exact: true })).toBeVisible()
    await expect.element(screen.getByText('NEEDS_REVALIDATION', { exact: true })).toBeVisible()
  })

  it('Issue #6 Task B: renders provenance_counts (Teacher, Local total, operational_usable=0, eval archive, unknown) and /api/learning/archive filters without hard-coding', async () => {
    const state = buildState()
    state.automatic_learning = {
      auto_reflection_enabled: true,
      auto_admit_enabled: true,
      teacher_mcp_enabled: false,
      total_candidates: 64,
      provenance_counts: {
        teacher_experiences: 34,
        total_stored_candidates: 64,
        operational_stored: 0,
        operational_usable: 0,
        evaluation_archived: 54,
        unknown_provenance: 10,
      },
    }
    vi.spyOn(adminApi, 'getHarnessState').mockResolvedValue(state)
    vi.spyOn(adminApi, 'getLearningStatus').mockResolvedValue({ ok: true })
    vi.spyOn(adminApi, 'getLearningCandidates').mockResolvedValue({ ok: true, candidates: [] })
    vi.spyOn(adminApi, 'getLearningRetrievalEvidence').mockResolvedValue({ ok: true, items: [] })
    vi.spyOn(adminApi, 'getLearningScripts').mockResolvedValue({ ok: true, scripts: [] })
    vi.spyOn(adminApi, 'getLearningResearch').mockResolvedValue({ ok: true, research: [] })
    vi.spyOn(adminApi, 'getLearningArchive').mockResolvedValue({
      ok: true,
      candidates: [
        {
          candidate_id: 'cand_eval_1',
          cue: 'Eval cue',
          provenance_scope: 'evaluation',
          evaluation_scope: 'qa_v5',
          lifecycle_state: 'ADMITTED',
          knowledge_verified: true,
          admission_status: 'ADMITTED',
        },
        {
          candidate_id: 'cand_unk_1',
          cue: 'Unknown cue',
          provenance_scope: 'unknown',
          evaluation_scope: null,
          lifecycle_state: 'FAILED_UNKNOWN',
          knowledge_verified: false,
          admission_status: 'NONE',
        },
      ],
      scripts: [],
      research: [],
    })

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const screen = await render(
      <QueryClientProvider client={qc}>
        <SidebarProvider>
          <AiopsPpcPage />
        </SidebarProvider>
      </QueryClientProvider>
    )

    await expect.element(screen.getByText(/Teacher Experience:/)).toBeVisible()
    await expect.element(screen.getByText(/Local đủ ĐK vận hành:/)).toBeVisible()
    await expect.element(screen.getByText(/Thử nghiệm\/QA lưu trữ:/)).toBeVisible()
    await expect.element(screen.getByText('cand_eval_1')).toBeVisible()
    await expect.element(screen.getByText('Thử nghiệm/QA (evaluation:qa_v5)')).toBeVisible()
    await expect.element(screen.getByText('cand_unk_1')).toBeVisible()

    // Filter archive by unknown scope only
    await screen.getByRole('button', { name: 'Chưa xác định (unknown)' }).click()
    await expect.element(screen.getByText('cand_unk_1')).toBeVisible()
    await expect.element(screen.getByText('cand_eval_1')).not.toBeInTheDocument()
  })
})
