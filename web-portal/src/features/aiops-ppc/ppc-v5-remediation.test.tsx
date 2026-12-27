import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { render } from 'vitest-browser-react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { SidebarProvider } from '@/components/ui/sidebar'
import { adminApi, type LearningCandidateEntry } from '@/lib/admin-api'
import {
  getPendingNewSessionScope,
  setPendingNewSessionScope,
} from '@/lib/opencode-client'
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
      hypotheses: ['Có thể do keepalive timeout'],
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
    await expect.element(screen.getByText('auto_cit_obj_1')).toBeVisible()
    await screen.getByRole('button', { name: 'Chi tiết' }).first().click()
    await expect
      .element(screen.getByText('Citation object rendered cleanly on /ppc'))
      .toBeVisible()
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
})
