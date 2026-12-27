import {
  INITIAL_ADMIN_STATUS,
  INITIAL_CREDENTIALS,
  INITIAL_GROUPS,
  INITIAL_HARNESS_STATE,
  INITIAL_SYSTEMS,
  INITIAL_TELEMETRY,
  INITIAL_TRAJECTORIES,
  type AdminLockState,
  type AdminStatus,
  type ExperienceEntry,
  type HarnessIntegrityPayload,
  type HarnessState,
  type InventoryCredential,
  type InventoryEndpoint,
  type InventoryGroup,
  type InventorySystem,
  type KnowledgeUsageInfo,
  type MemoryStatusInfo,
  type PpcCandidateEntry,
  type PpcLastResult,
  type ProvenanceCountsInfo,
  type ReflectionStatusInfo,
  type SkillMeta,
  type TeacherExperienceMeta,
  type TelemetrySnapshot,
  type TrajectoryRecord,
  type WatcherProgressInfo,
} from '@/mocks/admin-fixtures'
import { IS_ROUND_A_MOCK } from './opencode-client'

class MockAdminStore {
  status: AdminStatus = structuredClone(INITIAL_ADMIN_STATUS)
  telemetry: TelemetrySnapshot = structuredClone(INITIAL_TELEMETRY)
  groups: InventoryGroup[] = structuredClone(INITIAL_GROUPS)
  credentials: InventoryCredential[] = structuredClone(INITIAL_CREDENTIALS)
  systems: InventorySystem[] = structuredClone(INITIAL_SYSTEMS)
  harness: HarnessState = structuredClone(INITIAL_HARNESS_STATE)
  trajectories: TrajectoryRecord[] = structuredClone(INITIAL_TRAJECTORIES)
}

const store = new MockAdminStore()

export class AdminApiError extends Error {
  status: number
  code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'AdminApiError'
    this.status = status
    this.code = code
  }
}

function assertMockWriteAllowed() {
  if (!IS_ROUND_A_MOCK) {
    throw new Error(
      'Thao tác này hiện đang bị khóa trong chế độ chỉ đọc.'
    )
  }
}

export interface MonitorMcpServer {
  name: string
  status: 'connected' | 'error' | 'unknown'
  tool_count: number | null
  tools?: string[]
}

export interface MonitorGpuInfo {
  index: number
  name: string
  role: string | null
  vram_used_mib: number | null
  vram_total_mib: number | null
  vram_free_mib: number | null
  temp_c: number | null
  temp_warn_c: number | null
  util_pct: number | null
  power_w: number | null
  power_limit_w: number | null
  pcie_info: string | null
  pcie_rx_mb: number | null
  pcie_tx_mb: number | null
  placement_label: string
}

export interface MonitorRecentRequest {
  id: string
  time_epoch: number | null
  time_iso: string | null
  duration_s: number | null
  finish: string | null
  decode_tok_s: number | null
  prefill_tok_s: number | null
  first_engine_token_s: number | null
  hit_rate: number | null
  prompt_tokens: number | null
  prompt_read: number | null
  prompt_total: number | null
  reused: number | null
  output_tokens: number | null
}

export type LearningLifecycleState =
  | 'CANDIDATE_PENDING'
  | 'SCHEMA_VALID'
  | 'KNOWLEDGE_VERIFIED'
  | 'ADMITTED'
  | 'STALE'
  | 'REJECTED'
  | 'FAILED_UNKNOWN'
  | string

export interface ContextCapabilityInfo {
  model_id?: string | null
  context_limit?: number | null
  configured_context?: number | null
  runtime_verified_context?: number | null
  effective_context?: number | null
  output_reserve?: number | null
  safety_margin?: number | null
  available_input_budget?: number | null
  token_count?: number | null
  mode?: 'EXACT' | 'ESTIMATED' | 'UNKNOWN' | string
  source?: string | null
  context_verified?: boolean | null
  safe_fit?: boolean | 'UNKNOWN' | null
}

export interface LearningStatusResponse {
  ok: boolean
  contract_version?: string
  auto_reflection_enabled?: boolean
  model_driven?: boolean
  lossless_chunked_trace?: boolean
  auto_promote?: boolean
  auto_admit_enabled?: boolean
  auto_admit_policy?: {
    operational?: boolean
    evaluation?: boolean
    unknown?: boolean
    [key: string]: unknown
  } | null
  requires_owner_admission?: boolean
  live_reflect_501_preserved?: boolean
  teacher_mcp_enabled?: boolean
  total_candidates?: number
  stale_candidates?: number
  counts_by_lifecycle_state?: Record<string, number>
  reflected_sessions_count?: number
  application_assessments_count?: number
  recovery_required?: boolean
  recovery_error?: string | null
  last_agents_refresh_error?: string | null
  last_agents_refresh_status?: string | null
  last_watcher_error?: string | null
  last_registry_sync_error?: string | null
  per_session_errors?: Record<string, unknown>
  source_time?: number | string | null
  checked_at?: string | null
  provenance_counts?: ProvenanceCountsInfo | null
  scripts_count?: number
  research_notes_count?: number
  watcher_progress?: WatcherProgressInfo | null
  context_capability?: ContextCapabilityInfo | null
  admission_policy?: {
    candidate_storage?: string
    trace_storage?: string
    target_library?: string
    sha256_verification_required?: boolean
    knowledge_verification_required?: boolean
    never_auto_promote_unverified?: boolean
  }
  http_status?: number
  error?: string | null
}

export interface LearningScriptEntry {
  id?: string
  script_id?: string
  title?: string | null
  name?: string | null
  path?: string | null
  rel_path?: string | null
  description?: string | null
  version?: string | number | null
  compatibility?: string | Record<string, unknown> | null
  status?: string | null
  effective_status?: string | null
  provenance_scope?: 'operational' | 'evaluation' | 'unknown' | string | null
  evaluation_scope?: string | null
  sha256?: string | null
  disk_sha256?: string | null
  executed_sha256?: string | null
  current_sha256?: string | null
  revision?: string | null
  freshness?: string | null
  test_passed?: boolean | null
  exit_code?: number | null
  invocation?: string | null
  command?: string | null
  provenance?: {
    source_session_id?: string | null
    registered_at?: string | null
  } | null
  test_evidence?: {
    passed?: boolean | null
    exit_code?: number | null
    test_command?: string | null
    executed_artifact_sha256?: string | null
    raw_stdout?: string | null
    raw_stderr?: string | null
    verified_at?: string | null
    trace_binding?: {
      session_id?: string | null
      candidate_id?: string | null
    } | null
  } | null
  evidence_links?: string[] | null
  evidence_refs?: string[] | null
  source_session_id?: string | null
  created_at?: string | null
  updated_at?: string | null
  audit_history?: Array<Record<string, unknown>> | null
}

export interface LearningScriptsResponse {
  ok: boolean
  scripts: LearningScriptEntry[]
  http_status?: number
  error?: string | null
}

export interface LearningResearchEntry {
  id?: string
  note_id?: string
  research_id?: string
  title?: string | null
  topic?: string | null
  version?: string | number | null
  status?: string | null
  effective_status?: string | null
  verification_status?: string | null
  provenance_scope?: 'operational' | 'evaluation' | 'unknown' | string | null
  evaluation_scope?: string | null
  verified_by_model?: boolean | null
  freshness?: string | null
  freshness_status?: string | null
  freshness_ttl_days?: number | null
  artifact_path?: string | null
  sha256?: string | null
  revision?: string | null
  trace_binding?: {
    session_id?: string | null
    candidate_id?: string | null
    verified_source_revision?: string | null
  } | null
  sources?: Array<string | { url?: string; title?: string; verified?: boolean }> | null
  verified_claims?: Array<string | { claim?: string; evidence?: string }> | null
  claims?: Array<string | { claim?: string; evidence?: string }> | null
  uncertainty?: string | string[] | null
  applicability?: string | string[] | null
  evidence_links?: string[] | null
  evidence_refs?: string[] | null
  source_session_id?: string | null
  created_at?: string | null
  updated_at?: string | null
}

export interface LearningResearchResponse {
  ok: boolean
  research: LearningResearchEntry[]
  http_status?: number
  error?: string | null
}

export interface LearningReadRange {
  start_line?: number
  end_line?: number
  total_lines?: number
  byte_offset?: number
  max_bytes?: number
  truncated?: boolean
}

export interface LearningRetrievalEvidenceItem {
  session_id: string
  msg_id?: string
  part_id?: string
  assessment_key?: string
  contract_version?: string
  session_title?: string
  filePath: string
  discovery_status?: string
  retrieved_sha256?: string
  original_artifact_sha256?: string
  read_time_artifact_sha256?: string
  read_content_sha256?: string
  artifact_content_sha256?: string
  tool_output_sha256?: string
  current_disk_sha256?: string
  normalized_text_sha256?: string
  normalized_equivalence?: boolean | null
  cas_integrity_verified?: boolean | null
  normalized_range_match?: boolean | null
  range_content_match?: boolean | null
  full_revision_verified?: boolean | null
  artifact_revision?: string
  revision_status?: 'SAME' | 'CHANGED' | 'UNKNOWN' | string
  file_changed_since_read?: boolean | 'UNKNOWN' | string
  provenance_note?: string | null
  retrieval_status?: 'RETRIEVED' | 'UNKNOWN' | string
  analysis_status?: string
  application_status?: 'APPLIED' | 'NOT_APPLIED' | 'UNKNOWN' | string
  subsequent_action_tools?: number
  knowledge_verification?: string
  admission_status?: string
  demonstrated_benefit?: string | null
  assessment_reason?: string | null
  evidence_citations?: string[]
  evidence_references?: string[]
  read_ranges?: LearningReadRange[]
  artifact_size?: number
  read_coverage?: {
    status?: string
    ranges?: LearningReadRange[]
  } | null
  stored_status?: string
  accessible_status?: string
  tool_scanned_status?: string
  model_exposure_status?: string
  output_bytes?: number
}

export interface LearningRetrievalEvidenceResponse {
  ok: boolean
  contract_version?: string
  items: LearningRetrievalEvidenceItem[]
  http_status?: number
  error?: string | null
}

export interface LearningArtifactExportResult {
  ok: boolean
  status: number
  sha256?: string | null
  filename?: string
  blob?: Blob
  error?: string
  requested_revision?: string
  current_disk_sha256?: string
}

export interface LearningCandidateProvenance {
  source_type?: string
  session_id?: string
  raw_trace_sha256?: string
  message_count?: number
  last_message_id?: string
  extracted_at?: string
  auto_promoted?: boolean
  model_invocation?: {
    request_id?: string
    model?: string
    input_trace_sha256?: string
    prompt_tokens?: number
    completion_tokens?: number
    elapsed_s?: number
  }
}

export interface EvidenceCitationObject {
  msg_id?: string | null
  tool?: string | null
  claim?: string | null
  verified_by_output?: boolean | null
  [key: string]: unknown
}

export type EvidenceCitationItem = string | EvidenceCitationObject

export interface LearningCandidateEntry {
  candidate_id: string
  eligible?: boolean
  session_id?: string
  session_title?: string
  category?: string
  cue?: string
  generalized_lesson?: string
  applicability_conditions?: Array<string | Record<string, unknown>>
  evidence_citations?: EvidenceCitationItem[]
  evidence_refs?: Array<string | Record<string, unknown>>
  lifecycle_state?: LearningLifecycleState
  schema_valid?: boolean
  schema_reason?: string | null
  knowledge_verified?: boolean
  verification_reason?: string | null
  verification_invocation?: Record<string, unknown> | null
  validation_status?: string
  validation_reason?: string | null
  admission_status?: string
  admission_actor?: 'auto' | 'manual' | string | null
  admission_reason?: string | null
  dedup_status?: string
  stale_flag?: boolean
  stale_reason?: string | null
  quarantine_reason?: string | null
  retry_count?: number | null
  usable?: boolean | null
  retrieval_status?: string | null
  application_status?: string | null
  derived_from?: string | null
  lineage?: Record<string, unknown> | null
  supersedes?: string | null
  semantic_relation?: string | null
  unsupported_claims?: Array<string | Record<string, unknown>>
  hypotheses?: Array<string | Record<string, unknown>>
  hypotheses_or_recommendations?: Array<string | Record<string, unknown>>
  source_trace_refs?: Array<string | Record<string, unknown>>
  version?: string | number
  sha256?: string
  artifact_path?: string
  created_at?: string
  provenance_scope?: 'operational' | 'evaluation' | 'unknown' | string | null
  evaluation_scope?: string | null
  provenance?: LearningCandidateProvenance
}

export interface LearningArchiveResponse {
  ok: boolean
  candidates: LearningCandidateEntry[]
  scripts: LearningScriptEntry[]
  research: LearningResearchEntry[]
  summary?: Record<string, unknown> | null
  http_status?: number
  error?: string | null
}

export interface LearningCandidatesResponse {
  ok: boolean
  candidates: LearningCandidateEntry[]
  http_status?: number
  error?: string | null
}

export interface MonitorTelemetryData {
  connection_state: 'ready' | 'busy' | 'disconnected' | 'stale'
  live_state: string | null
  live_phase: string | null
  strata_ok: boolean | null
  model: string | null
  engine_version: string | null
  parallel: number | null
  mode: string | null
  opencode_serve_up: boolean | null
  ppc_running: boolean | null
  active_requests: number | null
  queued_requests: number | null
  api_reachable?: boolean
  metrics_status?: string | null
  metrics_stale?: boolean | null
  source_time_epoch?: number | null
  session_correlation_supported?: boolean | null
  live_correlation_session_id?: string | null
  tok_s: number | null
  tok_s_mean: number | null
  prefill_tok_s_mean: number | null
  tok_s_window_s: number | null
  live_prompt_tokens: number | null
  prompt_read: number | null
  prompt_total: number | null
  generated_tokens: number | null
  live_max_tokens: number | null
  live_elapsed_s: number | null
  live_reused: number | null
  context_max_tokens: number | null
  kv_dtype: string | null
  expert_slots: number | null
  experts_total: number | null
  expert_cache_mib: number | null
  vram_free_mib: number | null
  cache_enabled: boolean | null
  cache_budget_mib: number | null
  cache_bytes: number | null
  cache_slots: number | null
  cache_parked: number | null
  cache_evictions: number | null
  cache_parks: number | null
  cache_restores: number | null
  cache_last_event: string | null
  cache_last_tokens: number | null
  cache_last_at: string | null
  cache_last_reused: number | null
  cache_last_prompt: number | null
  cache_requests: number | null
  cache_requests_reused: number | null
  cache_reused_tokens: number | null
  cumulative_requests: number | null
  cumulative_prompt_tokens: number | null
  cumulative_output_tokens: number | null
  cpu_percent: number | null
  cpu_name: string | null
  ram_used_gib: number | null
  ram_total_gib: number | null
  disk_read_mb: number | null
  disk_write_mb: number | null
  gpus: MonitorGpuInfo[]
  recent_requests: MonitorRecentRequest[]
  mcp_servers: MonitorMcpServer[] | null
  source_label: string
  source_time: string | null
  checked_at: string
  is_mock: boolean
}

async function fetchAdminJson<T>(
  path: string,
  signal?: AbortSignal
): Promise<T | null> {
  try {
    const res = await fetch(`/api/admin${path}`, { signal })
    if (!res.ok) return null
    return (await res.json()) as T
  } catch {
    return null
  }
}

async function postAdminJson<T>(path: string, body: unknown): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  }
  const res = await fetch(`/api/admin${path}`, {
    method: 'POST',
    headers,
    body: JSON.stringify(body),
  })
  const text = await res.text()
  let parsed: Record<string, unknown> | null = null
  try {
    parsed = text ? (JSON.parse(text) as Record<string, unknown>) : null
  } catch {
    parsed = null
  }
  if (!res.ok) {
    const code =
      typeof parsed?.error === 'string' ? parsed.error : `http_${res.status}`
    const msg =
      res.status === 423
        ? 'Cổng :8443 đang khóa thao tác ghi (HTTP 423 Locked). Cần Core mở quyền ghi /api/admin/*.'
        : res.status === 404
          ? 'API ghi dữ liệu chưa được mở trên Core (HTTP 404).'
          : typeof parsed?.message === 'string'
            ? parsed.message
            : typeof parsed?.error === 'string'
              ? parsed.error
              : `Lỗi máy chủ (${res.status})`
    throw new AdminApiError(res.status, code, msg)
  }
  return (parsed ?? {}) as T
}

export function computeEffectiveContextLimit(params: {
  providerContext?: number | null
  strataContext?: number | null
}): {
  effectiveTokens: number | null
  providerTokens: number | null
  strataTokens: number | null
  isProviderCapped: boolean
} {
  const providerTokens =
    typeof params.providerContext === 'number' &&
    Number.isFinite(params.providerContext) &&
    params.providerContext > 0
      ? params.providerContext
      : null
  const strataTokens =
    typeof params.strataContext === 'number' &&
    Number.isFinite(params.strataContext) &&
    params.strataContext > 0
      ? params.strataContext
      : null
  const effectiveTokens =
    providerTokens !== null && strataTokens !== null
      ? Math.min(providerTokens, strataTokens)
      : providerTokens ?? strataTokens
  const isProviderCapped = Boolean(
    providerTokens !== null &&
      strataTokens !== null &&
      providerTokens < strataTokens
  )
  return {
    effectiveTokens,
    providerTokens,
    strataTokens,
    isProviderCapped,
  }
}

export async function fetchOpenCodeProviderLimits(
  opencodeClient: {
    config: {
      providers: () => Promise<{ data?: unknown }>
    }
  },
  target?: { providerID?: string | null; modelID?: string | null }
): Promise<{
  context: number | null
  output: number | null
  providerID: string | null
  modelID: string | null
}> {
  try {
    const res = await opencodeClient.config.providers()
    const payload = res?.data as
      | {
          providers?: Array<{
            id?: string
            models?: Record<
              string,
              { id?: string; limit?: { context?: number; output?: number } }
            >
          }>
          default?: Record<string, string>
        }
      | undefined
    const providers = Array.isArray(payload?.providers) ? payload.providers : []
    const reqProvider = target?.providerID?.trim() || null
    const reqModel = target?.modelID?.trim() || null

    if (reqProvider && reqModel) {
      const prov = providers.find((p) => p.id === reqProvider)
      const lim = prov?.models?.[reqModel]?.limit
      if (typeof lim?.context === 'number' && lim.context > 0) {
        return {
          context: lim.context,
          output:
            typeof lim.output === 'number' && lim.output > 0 ? lim.output : null,
          providerID: reqProvider,
          modelID: reqModel,
        }
      }
      return { context: null, output: null, providerID: reqProvider, modelID: reqModel }
    }

    if (reqModel) {
      for (const prov of providers) {
        if (prov.id === 'opencode') continue
        const lim = prov.models?.[reqModel]?.limit
        if (typeof lim?.context === 'number' && lim.context > 0) {
          return {
            context: lim.context,
            output:
              typeof lim.output === 'number' && lim.output > 0 ? lim.output : null,
            providerID: prov.id ?? null,
            modelID: reqModel,
          }
        }
      }
    }

    return { context: null, output: null, providerID: null, modelID: null }
  } catch {
    return { context: null, output: null, providerID: null, modelID: null }
  }
}

export async function fetchOpenCodeProviderContextLimit(
  opencodeClient: {
    config: {
      providers: () => Promise<{ data?: unknown }>
    }
  },
  target?: { providerID?: string | null; modelID?: string | null }
): Promise<number | null> {
  const lim = await fetchOpenCodeProviderLimits(opencodeClient, target)
  return lim.context
}

export function parseAdminStatus(
  data: Record<string, unknown> | null
): AdminStatus {
  if (!data) {
    return {
      lock_state: 'unknown',
      holder: null,
      detail:
        'Endpoint /api/admin/status chưa khả dụng (khóa gửi chat live fail-closed)',
      updated_at: new Date().toISOString(),
      is_mock: false,
      owner_ingress_verified: false,
      opencode_busy_count: null,
      opencode_pending_count: null,
      api_reachable: false,
      ai_chat_status: 'unknown',
    }
  }
  if (typeof data.lock_state === 'string') {
    return {
      lock_state: data.lock_state as AdminLockState,
      holder: (data.holder as AdminStatus['holder']) ?? null,
      detail: String(data.detail ?? ''),
      updated_at: String(data.updated_at ?? new Date().toISOString()),
      is_mock: false,
      owner_ingress_verified: data.owner_ingress_verified === true,
      opencode_busy_count:
        typeof data.chat_busy_count === 'number'
          ? data.chat_busy_count
          : typeof data.opencode_busy_count === 'number'
            ? data.opencode_busy_count
            : null,
      opencode_pending_count:
        typeof data.opencode_pending_count === 'number'
          ? data.opencode_pending_count
          : null,
      api_reachable: true,
      ai_chat_status:
        typeof data.ai_chat_status === 'string' ? data.ai_chat_status : null,
    }
  }
  if (typeof data.status === 'string') {
    const exclusive = data.chat_live_exclusive === true
    const ocUp = data.opencode_serve_up === true
    const strataUp = data.strata_up === true
    const ppcRunning = data.ppc_running === true
    const ownerVerified = data.owner_ingress_verified === true
    const aiChatStatus =
      typeof data.ai_chat_status === 'string' ? data.ai_chat_status : null
    if (ppcRunning || data.status === 'busy') {
      return {
        lock_state: 'busy',
        holder: 'ppc',
        detail: 'Đang có tác vụ PPC/Inference chạy trên máy chủ',
        updated_at: new Date().toISOString(),
        is_mock: false,
        owner_ingress_verified: ownerVerified,
        api_reachable: true,
        ai_chat_status: aiChatStatus,
      }
    }
    const sesStatuses =
      data.opencode_session_statuses &&
      typeof data.opencode_session_statuses === 'object'
        ? (data.opencode_session_statuses as Record<string, unknown>)
        : null
    const sesStatusKnown = sesStatuses?.status !== 'unknown'
    const busyCount: number | null =
      typeof data.chat_busy_count === 'number'
        ? data.chat_busy_count
        : typeof data.opencode_busy_count === 'number'
          ? data.opencode_busy_count
          : sesStatusKnown && Array.isArray(data.opencode_busy_sessions)
            ? data.opencode_busy_sessions.length
            : null
    const pendObj =
      data.opencode_pending_permissions &&
      typeof data.opencode_pending_permissions === 'object'
        ? (data.opencode_pending_permissions as Record<string, unknown>)
        : null
    const pendKnown = pendObj?.status !== 'unknown'
    const pendingCount: number | null =
      pendKnown && typeof pendObj?.count === 'number' ? pendObj.count : null

    if (exclusive && ocUp && strataUp && data.status === 'idle') {
      const parallelLabel =
        typeof data.parallel === 'number' ? `, parallel=${data.parallel}` : ''
      return {
        lock_state: 'idle',
        holder: 'chat',
        detail: `Mode Chat Live (:8443 → :4096${parallelLabel})`,
        updated_at: new Date().toISOString(),
        is_mock: false,
        owner_ingress_verified: ownerVerified,
        opencode_busy_count: busyCount,
        opencode_pending_count: pendingCount,
        api_reachable: true,
        ai_chat_status: aiChatStatus,
      }
    }
    return {
      lock_state: 'unknown',
      holder: null,
      detail: !exclusive
        ? 'Chưa bật mode Chat Live độc quyền (chat_live_exclusive=false)'
        : !ocUp
          ? 'OpenCode Serve (:4096) chưa sẵn sàng'
          : !strataUp
            ? 'Strata inference (:8080) chưa sẵn sàng'
            : 'Không xác định được trạng thái sẵn sàng',
      updated_at: new Date().toISOString(),
      is_mock: false,
      owner_ingress_verified: ownerVerified,
      opencode_busy_count: busyCount,
      opencode_pending_count: pendingCount,
      api_reachable: true,
      ai_chat_status: aiChatStatus,
    }
  }
  return {
    lock_state: 'unknown',
    holder: null,
    detail:
      'Endpoint /api/admin/status chưa khả dụng (khóa gửi chat live fail-closed)',
    updated_at: new Date().toISOString(),
    is_mock: false,
    owner_ingress_verified: false,
    api_reachable: true,
    ai_chat_status: 'unknown',
  }
}

export const adminApi = {
  async getStatus(): Promise<AdminStatus> {
    if (!IS_ROUND_A_MOCK) {
      const data = await fetchAdminJson<Record<string, unknown>>('/status')
      return parseAdminStatus(data)
    }
    return { ...store.status }
  },

  async setMockLockState(lockState: AdminLockState): Promise<AdminStatus> {
    assertMockWriteAllowed()
    store.status = {
      lock_state: lockState,
      holder: lockState === 'busy' ? 'ppc' : null,
      detail:
        lockState === 'busy'
          ? 'Đang có tác vụ PPC/Chat chạy (Busy Lock)'
          : lockState === 'unknown'
            ? 'Không xác định được trạng thái khóa hạ tầng'
            : 'Sẵn sàng tiếp nhận phiên mới',
      updated_at: new Date().toISOString(),
      is_mock: true,
    }
    return { ...store.status }
  },

  async getTelemetry(): Promise<TelemetrySnapshot | null> {
    if (!IS_ROUND_A_MOCK) {
      const data = await fetchAdminJson<Record<string, unknown>>('/telemetry')
      if (!data) return null
      const ram =
        data.ram && typeof data.ram === 'object'
          ? (data.ram as Record<string, unknown>)
          : null
      const gpus = Array.isArray(data.gpus)
        ? (data.gpus as Array<Record<string, unknown>>)
        : []
      const gpu0 = gpus[0]
      const gpuSummary =
        typeof data.gpu_summary === 'string'
          ? data.gpu_summary
          : gpu0 && typeof gpu0.name === 'string'
            ? `${gpu0.name} (${gpu0.vram_used_mib ?? '?'}/${gpu0.vram_total_mib ?? '?'} MiB)`
            : null
      const ramUsed =
        typeof data.ram_used_gb === 'number'
          ? data.ram_used_gb
          : ram && typeof ram.used_gib === 'number'
            ? ram.used_gib
            : null
      const ramTotal =
        typeof data.ram_total_gb === 'number'
          ? data.ram_total_gb
          : ram && typeof ram.total_gib === 'number'
            ? ram.total_gib
            : null
      return {
        hostname:
          typeof data.hostname === 'string' ? data.hostname : null,
        cpu_percent:
          typeof data.cpu_percent === 'number' ? data.cpu_percent : null,
        ram_used_gb: ramUsed,
        ram_total_gb: ramTotal,
        gpu_summary: gpuSummary,
        strata_parallel:
          typeof data.strata_parallel === 'number'
            ? data.strata_parallel
            : typeof data.parallel === 'number'
              ? data.parallel
              : null,
        active_model:
          typeof data.active_model === 'string'
            ? data.active_model
            : typeof data.model === 'string'
              ? data.model
              : null,
        updated_at: String(data.updated_at ?? new Date().toISOString()),
        is_mock: false,
      }
    }
    return { ...store.telemetry }
  },

  async getMonitorTelemetry(
    signal?: AbortSignal
  ): Promise<MonitorTelemetryData> {
    const checkedAt = new Date().toISOString()
    const numOrNull = (v: unknown): number | null =>
      typeof v === 'number' && Number.isFinite(v) ? v : null
    const strOrNull = (v: unknown): string | null =>
      typeof v === 'string' && v.trim() !== '' ? v : null

    if (!IS_ROUND_A_MOCK) {
      const [tel, st] = await Promise.all([
        fetchAdminJson<Record<string, unknown>>('/telemetry', signal),
        fetchAdminJson<Record<string, unknown>>('/status', signal),
      ])
      const emptyDisconnected = (
        state: 'disconnected' | 'stale'
      ): MonitorTelemetryData => ({
        connection_state: state,
        live_state: null,
        live_phase: null,
        strata_ok: tel && typeof tel.strata_ok === 'boolean' ? tel.strata_ok : false,
        api_reachable: Boolean(tel),
        metrics_status: tel ? strOrNull(tel.metrics_status) : 'disconnected',
        metrics_stale:
          tel && typeof tel.metrics_stale === 'boolean'
            ? tel.metrics_stale
            : null,
        source_time_epoch: tel ? numOrNull(tel.source_time) : null,
        session_correlation_supported:
          tel && typeof tel.session_correlation_supported === 'boolean'
            ? tel.session_correlation_supported
            : null,
        model: null,
        engine_version: null,
        parallel: null,
        mode: strOrNull(st?.mode),
        opencode_serve_up:
          typeof st?.opencode_serve_up === 'boolean'
            ? st.opencode_serve_up
            : null,
        ppc_running:
          typeof st?.ppc_running === 'boolean' ? st.ppc_running : null,
        active_requests: null,
        queued_requests: null,
        tok_s: null,
        tok_s_mean: null,
        prefill_tok_s_mean: null,
        tok_s_window_s: null,
        live_prompt_tokens: null,
        prompt_read: null,
        prompt_total: null,
        generated_tokens: null,
        live_max_tokens: null,
        live_elapsed_s: null,
        live_reused: null,
        context_max_tokens: null,
        kv_dtype: null,
        expert_slots: null,
        experts_total: null,
        expert_cache_mib: null,
        vram_free_mib: null,
        cache_enabled: null,
        cache_budget_mib: null,
        cache_bytes: null,
        cache_slots: null,
        cache_parked: null,
        cache_evictions: null,
        cache_parks: null,
        cache_restores: null,
        cache_last_event: null,
        cache_last_tokens: null,
        cache_last_at: null,
        cache_last_reused: null,
        cache_last_prompt: null,
        cache_requests: null,
        cache_requests_reused: null,
        cache_reused_tokens: null,
        cumulative_requests: null,
        cumulative_prompt_tokens: null,
        cumulative_output_tokens: null,
        cpu_percent: null,
        cpu_name: null,
        ram_used_gib: null,
        ram_total_gib: null,
        disk_read_mb: null,
        disk_write_mb: null,
        gpus: [],
        recent_requests: [],
        mcp_servers: null,
        source_label: 'Strata native / :18000 (/api/admin/telemetry)',
        source_time: null,
        checked_at: checkedAt,
        is_mock: false,
      })

      if (!tel || tel.strata_ok === false) {
        return emptyDisconnected('disconnected')
      }

      const sm =
        tel.strata_metrics && typeof tel.strata_metrics === 'object'
          ? (tel.strata_metrics as Record<string, unknown>)
          : null
      const engine =
        sm?.engine && typeof sm.engine === 'object'
          ? (sm.engine as Record<string, unknown>)
          : null
      const live =
        sm?.live && typeof sm.live === 'object'
          ? (sm.live as Record<string, unknown>)
          : null
      const convCache =
        sm?.conversation_cache && typeof sm.conversation_cache === 'object'
          ? (sm.conversation_cache as Record<string, unknown>)
          : null
      const totals =
        sm?.totals && typeof sm.totals === 'object'
          ? (sm.totals as Record<string, unknown>)
          : null
      const hw =
        sm?.hardware && typeof sm.hardware === 'object'
          ? (sm.hardware as Record<string, unknown>)
          : null
      const hwStatic =
        sm?.hardware_static && typeof sm.hardware_static === 'object'
          ? (sm.hardware_static as Record<string, unknown>)
          : null
      const ram =
        tel.ram && typeof tel.ram === 'object'
          ? (tel.ram as Record<string, unknown>)
          : null

      const strataGpuName = strOrNull(hwStatic?.gpu_name)
      const strataGpuCount = numOrNull(hwStatic?.gpu_count)
      const pcieGen = numOrNull(hw?.gpu_pcie_gen)
      const pcieGenMax = numOrNull(hw?.gpu_pcie_gen_max)
      const pcieWidth = numOrNull(hw?.gpu_pcie_width)
      const pcieWidthMax = numOrNull(hw?.gpu_pcie_width_max)
      const strataPcieStr =
        pcieGen !== null && pcieWidth !== null
          ? `Gen${pcieGen}${pcieGenMax !== null ? `/${pcieGenMax}` : ''} x${pcieWidth}${pcieWidthMax !== null ? `/${pcieWidthMax}` : ''}`
          : null

      const gpuConfig = (tel.gpu_config ?? sm?.gpu_config) as
        | {
            gpu_roles?: Record<string, string>
            temp_thresholds?: Record<string, number>
          }
        | undefined
      const rawGpus = Array.isArray(tel.gpus)
        ? (tel.gpus as Array<Record<string, unknown>>)
        : []
      const gpus: MonitorGpuInfo[] = rawGpus.map((g, idx) => {
        const gpuIndex = numOrNull(g.index) ?? idx
        const name = strOrNull(g.name) ?? `GPU ${gpuIndex}`
        const configRole = gpuConfig?.gpu_roles?.[String(gpuIndex)] ?? null
        const explicitRole =
          strOrNull(g.role) ?? strOrNull(g.placement) ?? configRole
        const roleLower = explicitRole?.toLowerCase() ?? null
        const isStrataGpu =
          roleLower === 'main' || roleLower === 'helper'
            ? true
            : typeof g.inference_active === 'boolean'
              ? g.inference_active
              : strataGpuName !== null
                ? name === strataGpuName
                : null
        const placementLabel =
          roleLower === 'main'
            ? 'Main (Strata Inference GPU)'
            : roleLower === 'helper'
              ? 'Helper (Strata Expert/KV)'
              : explicitRole
                ? explicitRole
                : isStrataGpu === true
                  ? 'Strata Inference GPU'
                  : isStrataGpu === false && strataGpuCount === 1
                    ? 'Không nằm trong cấu hình inference'
                    : 'Chưa xác nhận phân bổ inference'

        const tempWarnC =
          numOrNull(g.temp_warn_c) ??
          numOrNull(gpuConfig?.temp_thresholds?.[String(gpuIndex)])

        const gPcieGen = numOrNull(g.pcie_gen)
        const gPcieWidth = numOrNull(g.pcie_width)
        const gPcieStr =
          gPcieGen !== null && gPcieWidth !== null
            ? `Gen${gPcieGen} x${gPcieWidth}`
            : null

        const vramUsed = numOrNull(g.vram_used_mib)
        const vramTotal = numOrNull(g.vram_total_mib)
        const vramFree =
          numOrNull(g.vram_free_mib) ??
          (vramUsed !== null && vramTotal !== null
            ? Math.max(0, vramTotal - vramUsed)
            : null)

        return {
          index: gpuIndex,
          name,
          role: roleLower,
          vram_used_mib: vramUsed,
          vram_total_mib: vramTotal,
          vram_free_mib: vramFree,
          temp_c: numOrNull(g.temp_c),
          temp_warn_c: tempWarnC,
          util_pct: numOrNull(g.util_pct),
          power_w:
            numOrNull(g.power_w) ??
            (roleLower === 'main' ? numOrNull(hw?.gpu_power) : null),
          power_limit_w:
            numOrNull(g.power_limit_w) ??
            (roleLower === 'main' ? numOrNull(hw?.gpu_power_limit) : null),
          pcie_info:
            strOrNull(g.pcie) ??
            gPcieStr ??
            (roleLower === 'main' ? strataPcieStr : null),
          pcie_rx_mb:
            numOrNull(g.pcie_rx_mb) ??
            (roleLower === 'main' ? numOrNull(hw?.gpu_pcie_rx_mb) : null),
          pcie_tx_mb:
            numOrNull(g.pcie_tx_mb) ??
            (roleLower === 'main' ? numOrNull(hw?.gpu_pcie_tx_mb) : null),
          placement_label: placementLabel,
        }
      })

      const rawRequests = Array.isArray(sm?.requests)
        ? (sm.requests as Array<Record<string, unknown>>)
        : []
      const recentRequests: MonitorRecentRequest[] = rawRequests
        .map((r) => {
          const tEpoch = numOrNull(r.time)
          return {
            id: strOrNull(r.id) ?? '—',
            time_epoch: tEpoch,
            time_iso:
              tEpoch !== null ? new Date(tEpoch * 1000).toISOString() : null,
            duration_s: numOrNull(r.duration_s),
            finish: strOrNull(r.finish),
            decode_tok_s: numOrNull(r.decode_tok_s),
            prefill_tok_s: numOrNull(r.prefill_tok_s),
            first_engine_token_s: numOrNull(r.first_engine_token_s),
            hit_rate: numOrNull(r.hit_rate),
            prompt_tokens: numOrNull(r.prompt_tokens),
            prompt_read: numOrNull(r.prompt_read),
            prompt_total: numOrNull(r.prompt_total),
            reused: numOrNull(r.reused),
            output_tokens: numOrNull(r.output_tokens),
          }
        })
        .sort((a, b) => (b.time_epoch ?? 0) - (a.time_epoch ?? 0))

      const rawMcp = Array.isArray(tel.mcp_servers)
        ? (tel.mcp_servers as Array<Record<string, unknown>>)
        : Array.isArray(sm?.mcp)
          ? (sm.mcp as Array<Record<string, unknown>>)
          : null
      const mcpServers: MonitorMcpServer[] | null = rawMcp
        ? rawMcp.map((m) => ({
            name: strOrNull(m.name) ?? 'mcp',
            status:
              m.status === 'connected' || m.status === 'error'
                ? m.status
                : 'unknown',
            tool_count: numOrNull(m.tool_count),
            tools: Array.isArray(m.tools)
              ? m.tools.filter((x): x is string => typeof x === 'string')
              : undefined,
          }))
        : null

      const strataOk =
        typeof tel.strata_ok === 'boolean' ? tel.strata_ok : null
      const ppcRunning =
        typeof tel.ppc_running === 'boolean'
          ? tel.ppc_running
          : typeof st?.ppc_running === 'boolean'
            ? st.ppc_running
            : null
      const liveState = strOrNull(live?.state)
      const metricsStatus = strOrNull(tel.metrics_status)
      const metricsStale =
        typeof tel.metrics_stale === 'boolean' ? tel.metrics_stale : null
      const sourceTimeEpoch =
        numOrNull(tel.source_time) ?? numOrNull(sm?.time)
      const sourceTimeIso =
        sourceTimeEpoch !== null
          ? new Date(sourceTimeEpoch * 1000).toISOString()
          : strOrNull(tel.source_time)
      const sessionCorrSupported =
        typeof tel.session_correlation_supported === 'boolean'
          ? tel.session_correlation_supported
          : null
      const isGenerating =
        liveState === 'generating' ||
        liveState === 'reading' ||
        ppcRunning === true ||
        st?.status === 'busy'

      const ramUsedFromHw =
        typeof hw?.ram_used === 'number'
          ? Math.round((hw.ram_used / 1024 ** 3) * 100) / 100
          : null
      const ramTotalFromHw =
        typeof hw?.ram_total === 'number'
          ? Math.round((hw.ram_total / 1024 ** 3) * 100) / 100
          : null

      return {
        connection_state:
          metricsStale === true || metricsStatus === 'stale'
            ? 'stale'
            : isGenerating
              ? 'busy'
              : strataOk === true
                ? 'ready'
                : 'stale',
        live_state: liveState,
        live_phase: strOrNull(live?.phase),
        strata_ok: strataOk,
        api_reachable: true,
        metrics_status: metricsStatus,
        metrics_stale: metricsStale,
        source_time_epoch: sourceTimeEpoch,
        session_correlation_supported: sessionCorrSupported,
        model: strOrNull(tel.model) ?? strOrNull(engine?.model),
        engine_version: strOrNull(engine?.version) ?? strOrNull(engine?.engine),
        parallel: numOrNull(tel.parallel) ?? numOrNull(st?.parallel),
        mode: strOrNull(st?.mode),
        opencode_serve_up:
          typeof st?.opencode_serve_up === 'boolean'
            ? st.opencode_serve_up
            : null,
        ppc_running: ppcRunning,
        active_requests: numOrNull(live?.running),
        queued_requests: numOrNull(live?.queued),
        live_correlation_session_id:
          sessionCorrSupported === true
            ? strOrNull(live?.session_id) ??
              strOrNull(live?.correlation_session_id)
            : null,
        tok_s: numOrNull(live?.tok_s),
        tok_s_mean: numOrNull(live?.tok_s_mean),
        prefill_tok_s_mean: numOrNull(live?.prefill_tok_s_mean),
        tok_s_window_s: numOrNull(live?.tok_s_window_s),
        live_prompt_tokens: numOrNull(live?.prompt_tokens),
        prompt_read: numOrNull(live?.prompt_read),
        prompt_total: numOrNull(live?.prompt_total),
        generated_tokens: numOrNull(live?.generated),
        live_max_tokens: numOrNull(live?.max_tokens),
        live_elapsed_s: numOrNull(live?.elapsed_s),
        live_reused: numOrNull(live?.reused),
        context_max_tokens: numOrNull(engine?.max_context),
        kv_dtype: strOrNull(engine?.kv),
        expert_slots: numOrNull(engine?.expert_slots),
        experts_total: numOrNull(engine?.experts),
        expert_cache_mib: numOrNull(engine?.expert_cache_mib),
        vram_free_mib: numOrNull(engine?.vram_free_mib),
        cache_enabled:
          typeof convCache?.enabled === 'boolean' ? convCache.enabled : null,
        cache_budget_mib: numOrNull(convCache?.budget_mib),
        cache_bytes: numOrNull(convCache?.bytes),
        cache_slots: numOrNull(convCache?.slots),
        cache_parked: numOrNull(convCache?.parked),
        cache_evictions: numOrNull(convCache?.evictions),
        cache_parks: numOrNull(convCache?.parks),
        cache_restores: numOrNull(convCache?.restores),
        cache_last_event: strOrNull(convCache?.last_event),
        cache_last_tokens: numOrNull(convCache?.last_tokens),
        cache_last_at:
          typeof convCache?.last_at === 'number'
            ? new Date(convCache.last_at * 1000).toISOString()
            : null,
        cache_last_reused: numOrNull(convCache?.last_reused),
        cache_last_prompt: numOrNull(convCache?.last_prompt),
        cache_requests: numOrNull(convCache?.requests),
        cache_requests_reused: numOrNull(convCache?.requests_reused),
        cache_reused_tokens: numOrNull(convCache?.reused_tokens),
        cumulative_requests: numOrNull(totals?.requests),
        cumulative_prompt_tokens: numOrNull(totals?.prompt_tokens),
        cumulative_output_tokens: numOrNull(totals?.output_tokens),
        cpu_percent: numOrNull(hw?.cpu),
        cpu_name: strOrNull(hwStatic?.cpu_name),
        ram_used_gib: numOrNull(ram?.used_gib) ?? ramUsedFromHw,
        ram_total_gib: numOrNull(ram?.total_gib) ?? ramTotalFromHw,
        disk_read_mb: numOrNull(hw?.disk_read_mb),
        disk_write_mb: numOrNull(hw?.disk_write_mb),
        gpus,
        recent_requests: recentRequests,
        mcp_servers: mcpServers,
        source_label: strOrNull(sm?.source) ?? 'strata_native_metrics',
        source_time: sourceTimeIso,
        checked_at: strOrNull(tel.checked_at) ?? checkedAt,
        is_mock: false,
      }
    }

    return {
      connection_state: store.status.lock_state === 'busy' ? 'busy' : 'ready',
      live_state: store.status.lock_state === 'busy' ? 'generating' : 'idle',
      live_phase: null,
      strata_ok: true,
      model: store.telemetry.active_model,
      engine_version: '0.1.84',
      parallel: store.telemetry.strata_parallel,
      mode: 'mock_staging',
      opencode_serve_up: true,
      ppc_running: store.status.lock_state === 'busy',
      active_requests: store.status.lock_state === 'busy' ? 1 : 0,
      queued_requests: 0,
      tok_s: store.status.lock_state === 'busy' ? 31.4 : null,
      tok_s_mean: store.status.lock_state === 'busy' ? 29.8 : null,
      prefill_tok_s_mean: store.status.lock_state === 'busy' ? 68.4 : null,
      tok_s_window_s: null,
      live_prompt_tokens: null,
      prompt_read: null,
      prompt_total: null,
      generated_tokens: null,
      live_max_tokens: null,
      live_elapsed_s: null,
      live_reused: null,
      context_max_tokens: 65536,
      kv_dtype: 'int8',
      expert_slots: 2831,
      experts_total: 10240,
      expert_cache_mib: 3437,
      vram_free_mib: 630,
      cache_enabled: true,
      cache_budget_mib: 24576,
      cache_bytes: 7260038172,
      cache_slots: 12,
      cache_parked: 12,
      cache_evictions: 12,
      cache_parks: 35,
      cache_restores: 11,
      cache_last_event: 'parked',
      cache_last_tokens: 14115,
      cache_last_at: checkedAt,
      cache_last_reused: 9611,
      cache_last_prompt: 14047,
      cache_requests: 134,
      cache_requests_reused: 92,
      cache_reused_tokens: 1500000,
      cumulative_requests: 134,
      cumulative_prompt_tokens: 1800000,
      cumulative_output_tokens: 51000,
      cpu_percent: 0.1,
      cpu_name: 'Mock Xeon CPU',
      ram_used_gib: store.telemetry.ram_used_gb,
      ram_total_gib: store.telemetry.ram_total_gb,
      disk_read_mb: 0,
      disk_write_mb: 0.01,
      gpus: [
        {
          index: 0,
          name: 'NVIDIA GeForce RTX 2070 SUPER',
          role: 'main',
          vram_used_mib: 7213,
          vram_total_mib: 8192,
          vram_free_mib: 979,
          temp_c: 31,
          temp_warn_c: 90,
          util_pct: 0,
          power_w: 21.2,
          power_limit_w: 180,
          pcie_info: 'Gen1/3 x8/16',
          pcie_rx_mb: 0.38,
          pcie_tx_mb: 0.38,
          placement_label: 'Strata Inference GPU',
        },
        {
          index: 1,
          name: 'Quadro P5000',
          role: 'helper',
          vram_used_mib: 7,
          vram_total_mib: 16384,
          vram_free_mib: 16377,
          temp_c: 40,
          temp_warn_c: 92,
          util_pct: 0,
          power_w: null,
          power_limit_w: null,
          pcie_info: null,
          pcie_rx_mb: null,
          pcie_tx_mb: null,
          placement_label: 'Không nằm trong cấu hình inference',
        },
      ],
      recent_requests: [],
      mcp_servers: null,
      source_label: 'Staging-Mock Fixture',
      source_time: checkedAt,
      checked_at: checkedAt,
      is_mock: true,
    }
  },

  async listInventory(): Promise<{
    groups: InventoryGroup[]
    systems: InventorySystem[]
    credentials: InventoryCredential[]
    unavailable?: boolean
  }> {
    if (!IS_ROUND_A_MOCK) {
      const [sysData, credData] = await Promise.all([
        fetchAdminJson<{
          groups?: InventoryGroup[]
          systems?: InventorySystem[]
        }>('/systems'),
        fetchAdminJson<{ credentials?: InventoryCredential[] }>('/credentials'),
      ])
      if (!sysData && !credData) {
        return {
          groups: [],
          systems: [],
          credentials: [],
          unavailable: true,
        }
      }
      return {
        groups: sysData?.groups ?? [],
        systems: sysData?.systems ?? [],
        credentials: (credData?.credentials ?? []).map((c) => {
          const raw = c as InventoryCredential & { secret_masked?: string }
          return {
            ...raw,
            masked_preview:
              raw.masked_preview ?? raw.secret_masked ?? '••••••••',
          }
        }),
      }
    }
    return {
      groups: structuredClone(store.groups),
      systems: structuredClone(store.systems),
      credentials: structuredClone(store.credentials),
    }
  },

  async upsertGroup(input: {
    id?: string
    name: string
    environment: string
    description: string
  }): Promise<InventoryGroup> {
    if (!IS_ROUND_A_MOCK) {
      return postAdminJson<InventoryGroup>('/groups', {
        id: input.id || undefined,
        name: input.name.trim(),
        environment: input.environment.trim(),
        description: input.description.trim(),
      })
    }
    if (input.id) {
      const idx = store.groups.findIndex((g) => g.id === input.id)
      if (idx === -1) throw new Error('Không tìm thấy nhóm.')
      store.groups[idx] = {
        ...store.groups[idx],
        name: input.name.trim(),
        environment: input.environment as 'Lab' | 'Staging',
        description: input.description.trim(),
      }
      return structuredClone(store.groups[idx])
    }
    const group: InventoryGroup = {
      id: `grp_${Date.now().toString(36)}`,
      name: input.name.trim(),
      environment: input.environment as 'Lab' | 'Staging',
      description: input.description.trim(),
      created_at: Date.now(),
    }
    store.groups.push(group)
    return structuredClone(group)
  },

  async createGroup(input: {
    name: string
    environment: 'Lab' | 'Staging'
    description: string
  }): Promise<InventoryGroup> {
    return this.upsertGroup(input)
  },

  async deleteGroup(groupId: string): Promise<void> {
    assertMockWriteAllowed()
    const hasSystems = store.systems.some((s) => s.group_id === groupId)
    if (hasSystems) {
      throw new Error('Không thể xóa nhóm khi vẫn còn máy chủ trực thuộc.')
    }
    store.groups = store.groups.filter((g) => g.id !== groupId)
  },

  async createSystem(input: {
    group_id: string
    display_name: string
    hostname: string
    os_type: string
    notes: string
    tags: string[]
    enabled?: boolean
  }): Promise<InventorySystem> {
    if (!IS_ROUND_A_MOCK) {
      return postAdminJson<InventorySystem>('/systems', {
        group_id: input.group_id,
        display_name: input.display_name.trim(),
        hostname: input.hostname.trim(),
        os_type: input.os_type.trim(),
        notes: input.notes.trim(),
        tags: input.tags,
        enabled: input.enabled ?? false,
      })
    }
    const sys: InventorySystem = {
      id: `sys_${Date.now().toString(36)}`,
      group_id: input.group_id,
      display_name: input.display_name.trim(),
      hostname: input.hostname.trim(),
      os_type: input.os_type.trim(),
      notes: input.notes.trim(),
      tags: input.tags,
      enabled: input.enabled ?? false,
      created_at: Date.now(),
      endpoints: [],
    }
    store.systems.push(sys)
    return structuredClone(sys)
  },

  async updateSystem(
    id: string,
    patch: Partial<
      Pick<
        InventorySystem,
        | 'group_id'
        | 'display_name'
        | 'hostname'
        | 'os_type'
        | 'notes'
        | 'tags'
        | 'enabled'
      >
    >
  ): Promise<InventorySystem> {
    if (!IS_ROUND_A_MOCK) {
      return postAdminJson<InventorySystem>('/systems', {
        id,
        ...patch,
      })
    }
    const idx = store.systems.findIndex((s) => s.id === id)
    if (idx === -1) throw new Error('Không tìm thấy máy chủ.')
    store.systems[idx] = { ...store.systems[idx], ...patch }
    return structuredClone(store.systems[idx])
  },

  async deleteSystem(id: string): Promise<void> {
    assertMockWriteAllowed()
    store.systems = store.systems.filter((s) => s.id !== id)
  },

  async upsertEndpoint(
    systemId: string,
    input: Omit<
      InventoryEndpoint,
      'id' | 'system_id' | 'last_check_status' | 'last_check_at' | 'last_check_detail'
    > & { id?: string }
  ): Promise<InventoryEndpoint> {
    if (!IS_ROUND_A_MOCK) {
      return postAdminJson<InventoryEndpoint>('/endpoints', {
        id: input.id || undefined,
        system_id: systemId,
        display_name: input.display_name.trim(),
        protocol: input.protocol,
        address: input.address.trim(),
        port: input.port,
        database_name: input.database_name.trim(),
        default_path: input.default_path.trim(),
        credential_id: input.credential_id,
        enabled: input.enabled,
      })
    }
    const sys = store.systems.find((s) => s.id === systemId)
    if (!sys) throw new Error('Không tìm thấy máy chủ.')

    if (input.id) {
      const idx = sys.endpoints.findIndex((e) => e.id === input.id)
      if (idx === -1) throw new Error('Không tìm thấy điểm kết nối.')
      sys.endpoints[idx] = {
        ...sys.endpoints[idx],
        ...input,
        id: input.id,
        system_id: systemId,
      }
      return structuredClone(sys.endpoints[idx])
    }

    const ep: InventoryEndpoint = {
      id: `ep_${Date.now().toString(36)}`,
      system_id: systemId,
      display_name: input.display_name.trim(),
      protocol: input.protocol,
      address: input.address.trim(),
      port: input.port,
      database_name: input.database_name.trim(),
      default_path: input.default_path.trim(),
      credential_id: input.credential_id,
      enabled: input.enabled,
      last_check_status: 'UNCHECKED',
      last_check_at: 0,
      last_check_detail: 'Chưa kiểm tra',
    }
    sys.endpoints.push(ep)
    return structuredClone(ep)
  },

  async deleteEndpoint(systemId: string, endpointId: string): Promise<void> {
    assertMockWriteAllowed()
    const sys = store.systems.find((s) => s.id === systemId)
    if (!sys) return
    sys.endpoints = sys.endpoints.filter((e) => e.id !== endpointId)
  },

  async checkEndpoint(
    systemId: string,
    endpointId: string
  ): Promise<InventoryEndpoint> {
    if (!IS_ROUND_A_MOCK) {
      return postAdminJson<InventoryEndpoint>(
        `/endpoints/${encodeURIComponent(endpointId)}/check`,
        {}
      )
    }
    return this.checkEndpointMock(systemId, endpointId)
  },

  async checkEndpointMock(
    systemId: string,
    endpointId: string
  ): Promise<InventoryEndpoint> {
    assertMockWriteAllowed()
    const sys = store.systems.find((s) => s.id === systemId)
    const ep = sys?.endpoints.find((e) => e.id === endpointId)
    if (!ep) throw new Error('Không tìm thấy điểm kết nối.')
    ep.last_check_status = 'OK'
    ep.last_check_at = Date.now()
    ep.last_check_detail = `Kiểm tra giả lập ${ep.protocol} (${ep.address}:${ep.port}) thành công`
    return structuredClone(ep)
  },

  async upsertCredential(input: {
    id?: string
    label: string
    username: string
    secret_type: 'password' | 'private_key' | 'token'
    secret_value?: string
  }): Promise<InventoryCredential> {
    if (!IS_ROUND_A_MOCK) {
      const payload: Record<string, unknown> = {
        id: input.id || undefined,
        label: input.label.trim(),
        username: input.username.trim(),
        secret_type: input.secret_type,
      }
      if (input.secret_value && input.secret_value.length > 0) {
        payload.secret_value = input.secret_value
      }
      const res = await postAdminJson<
        InventoryCredential & { secret_masked?: string }
      >('/credentials', payload)
      return {
        ...res,
        masked_preview: res.masked_preview ?? res.secret_masked ?? '••••••••',
      }
    }
    const now = Date.now()
    if (input.id) {
      const idx = store.credentials.findIndex((c) => c.id === input.id)
      if (idx === -1) throw new Error('Không tìm thấy tài khoản.')
      store.credentials[idx] = {
        ...store.credentials[idx],
        label: input.label.trim(),
        username: input.username.trim(),
        secret_type: input.secret_type,
        updated_at: now,
      }
      return structuredClone(store.credentials[idx])
    }
    const cred: InventoryCredential = {
      id: `cred_${now.toString(36)}`,
      label: input.label.trim(),
      username: input.username.trim(),
      secret_type: input.secret_type,
      key_id: 'fernet-k2-mock-01',
      masked_preview: '••••••••••••',
      created_at: now,
      updated_at: now,
    }
    store.credentials.push(cred)
    return structuredClone(cred)
  },

  async createCredential(input: {
    label: string
    username: string
    secret_type: 'password' | 'private_key' | 'token'
    secret_value: string
  }): Promise<InventoryCredential> {
    return this.upsertCredential(input)
  },

  async deleteCredential(id: string): Promise<void> {
    assertMockWriteAllowed()
    const inUse = store.systems.some((s) =>
      s.endpoints.some((e) => e.credential_id === id)
    )
    if (inUse) {
      throw new Error(
        'Tài khoản đang được gắn với một hoặc nhiều điểm kết nối. Vui lòng gỡ liên kết trước khi xóa.'
      )
    }
    store.credentials = store.credentials.filter((c) => c.id !== id)
  },

  async getHarnessState(): Promise<HarnessState | null> {
    if (!IS_ROUND_A_MOCK) {
      const data = await fetchAdminJson<{
        files?: string[]
        library_index?: string
        library_entries?: Array<
          | string
          | {
              id?: string
              session_id?: string
              provenance?: string
              title?: string
              cue?: string
              summary?: string
              content?: string
              harness_path?: string
              why_path?: string
              always_on_chars?: string
            }
        >
        workspace_files?: string[]
        active_workspace?: string
        harness2_count?: number
        harness2_total?: number
        skills_count?: number
        skills?: {
          installed_count?: number | null
          discovered_count?: number | null
          workspace_staged_count?: number | null
          installed?: SkillMeta[]
          discovered?: SkillMeta[]
          workspace_staged?: SkillMeta[]
          runtime_discovery?: {
            status?: 'unknown' | 'measured'
            count?: number | null
            names?: string[]
            reason?: string
          } | null
        } | null
        local_experience_entries?: Array<{
          session_id?: string
          rel_path?: string
          provenance?: string
          bytes?: number
          title?: string
          cue?: string
          summary?: string
        }>
        candidate_experience_entries?: Array<
          Partial<PpcCandidateEntry> & {
            id?: string
            session_id?: string
            status?: string
            reviewed_at?: string
            review_note?: string
          }
        >
        memory?: MemoryStatusInfo | null
        teacher_experiences?: {
          count?: number | null
          provenance?: 'teacher_candidate'
          index_path?: string | null
          entries?: TeacherExperienceMeta[]
        } | null
        reflection_status?: ReflectionStatusInfo | null
        integrity?: HarnessIntegrityPayload | null
        automatic_learning?: Record<string, unknown> | null
        sync_items?: HarnessState['sync_items']
        last_manifest?: HarnessState['last_manifest']
        experiences?: Array<{
          id?: string
          session_id?: string
          title?: string
          cue?: string
          summary?: string
          content?: string
          harness_path?: string
          why_path?: string
          always_on_chars?: string
        }>
        ppc_state?: Record<string, unknown>
        strata_slots?: Record<string, unknown> | null
      }>('/harness')
      if (!data) return null

      const libraryIndex = data.library_index ?? ''
      const parsedFromIndex: ExperienceEntry[] = []
      const sections = libraryIndex.split(/^##\s+/m).slice(1)
      for (const sec of sections) {
        const lines = sec.split('\n')
        const header = lines[0]?.trim() ?? ''
        const idMatch = header.match(/harnesses\/([^/`\s]+)/)
        const id = idMatch?.[1] ?? header.replace(/`/g, '')
        if (!id) continue
        const harnessLine = lines.find((l) => l.trim().startsWith('- harness:'))
        const whyLine = lines.find((l) => l.trim().startsWith('- why:'))
        const cueLine = lines.find((l) => l.trim().startsWith('- cue:'))
        const harnessPathMatch = harnessLine?.match(/`([^`]+)`/)
        const charsMatch = harnessLine?.match(/—\s*(.+)$/)
        const whyPathMatch = whyLine?.match(/`([^`]+)`/)
        const cue = cueLine
          ? cueLine.replace(/^\s*-\s*cue:\s*/, '').trim()
          : ''
        parsedFromIndex.push({
          id,
          title: id,
          category: 'aiops',
          source_session: id,
          mode: 'Selector',
          status: 'native_fixture',
          updated_at: '',
          summary: cue || 'Không có mô tả cue trong INDEX.md',
          harness_path: harnessPathMatch?.[1],
          why_path: whyPathMatch?.[1],
          always_on_chars: charsMatch?.[1]?.trim(),
        })
      }

      const apiExpMap = new Map<
        string,
        NonNullable<typeof data.experiences>[number]
      >()
      for (const item of data.experiences ?? []) {
        const key = item.id ?? item.session_id
        if (key) apiExpMap.set(key, item)
      }
      for (const rawItem of data.library_entries ?? []) {
        const item =
          typeof rawItem === 'string' ? { session_id: rawItem } : rawItem
        const sid = item.session_id ?? ('id' in item ? item.id : undefined)
        if (sid && !apiExpMap.has(sid)) {
          apiExpMap.set(sid, {
            id: sid,
            session_id: sid,
            title: item.title,
            cue: item.cue,
            summary: item.summary,
            content: item.content,
            harness_path: item.harness_path,
            why_path: item.why_path,
            always_on_chars: item.always_on_chars,
          })
        }
      }

      for (const locItem of data.local_experience_entries ?? []) {
        const sid = locItem.session_id
        if (sid && !apiExpMap.has(sid)) {
          apiExpMap.set(sid, {
            id: sid,
            session_id: sid,
            title: locItem.title ?? sid,
            cue: locItem.cue,
            summary: locItem.summary,
            why_path: locItem.rel_path,
          })
        }
      }

      const normalizedLibraryEntries = (data.library_entries ?? []).map(
        (rawItem) =>
          typeof rawItem === 'string'
            ? { id: rawItem, session_id: rawItem }
            : rawItem
      )

      const rawExpSource: NonNullable<typeof data.experiences> =
        (data.experiences && data.experiences.length > 0
          ? data.experiences
          : data.local_experience_entries &&
              data.local_experience_entries.length > 0
            ? data.local_experience_entries.map((l) => ({
                id: l.session_id,
                session_id: l.session_id,
                title: l.title ?? l.session_id,
                cue: l.cue,
                summary: l.summary,
                why_path: l.rel_path,
              }))
            : normalizedLibraryEntries) ?? []

      const experiences: ExperienceEntry[] =
        parsedFromIndex.length > 0
          ? parsedFromIndex.map((entry) => {
              const extra = apiExpMap.get(entry.id)
              return extra
                ? {
                    ...entry,
                    title: extra.title || entry.title,
                    summary: extra.cue || extra.summary || entry.summary,
                    content: extra.content,
                  }
                : entry
            })
          : rawExpSource.map((item, idx) => ({
              id: String(
                ('id' in item ? item.id : undefined) ??
                  item.session_id ??
                  `exp_${idx}`
              ),
              title: String(
                item.title ??
                  ('id' in item ? item.id : undefined) ??
                  item.session_id ??
                  `Experience ${idx + 1}`
              ),
              category: 'aiops',
              source_session: String(
                item.session_id ?? ('id' in item ? item.id : undefined) ?? ''
              ),
              mode: 'Selector',
              status: 'native_fixture',
              updated_at: '',
              summary: String(item.cue ?? item.summary ?? ''),
              harness_path: item.harness_path,
              why_path: item.why_path,
              always_on_chars: item.always_on_chars,
              content: item.content,
            }))

      const running = data.ppc_state?.running === true
      const rawMode = data.ppc_state?.mode
      const mode: 'SEQ' | 'AGG' | 'IDLE' =
        rawMode === 'SEQ' || rawMode === 'AGG' || rawMode === 'IDLE'
          ? rawMode
          : running
            ? 'SEQ'
            : 'IDLE'

      const lastResult =
        data.ppc_state?.last_result &&
        typeof data.ppc_state.last_result === 'object'
          ? (data.ppc_state.last_result as Record<string, unknown>)
          : null

      const lastManifest =
        data.last_manifest ??
        (lastResult
          ? {
              id:
                typeof lastResult.id === 'string' ? lastResult.id : undefined,
              timestamp:
                typeof lastResult.timestamp === 'string'
                  ? lastResult.timestamp
                  : undefined,
              summary:
                typeof lastResult.summary === 'string'
                  ? lastResult.summary
                  : undefined,
              status:
                typeof lastResult.status === 'string'
                  ? lastResult.status
                  : undefined,
            }
          : null)

      return {
        harness_files_count: data.files?.length ?? 0,
        harness2_count:
          typeof data.harness2_count === 'number'
            ? data.harness2_count
            : typeof data.integrity?.upstream_harness2?.verified_count === 'number'
              ? data.integrity.upstream_harness2.verified_count
              : null,
        harness2_total:
          typeof data.harness2_total === 'number'
            ? data.harness2_total
            : typeof data.integrity?.upstream_harness2?.expected_count === 'number'
              ? data.integrity.upstream_harness2.expected_count
              : null,
        active_workspace:
          typeof data.active_workspace === 'string'
            ? data.active_workspace
            : undefined,
        files: data.files ?? [],
        workspace_files: data.workspace_files ?? [],
        library_index: libraryIndex,
        sync_items: Array.isArray(data.sync_items) ? data.sync_items : undefined,
        skills_count:
          typeof data.skills_count === 'number'
            ? data.skills_count
            : typeof data.skills?.installed_count === 'number'
              ? data.skills.installed_count
              : null,
        skills: data.skills
          ? {
              installed_count:
                typeof data.skills.installed_count === 'number'
                  ? data.skills.installed_count
                  : null,
              discovered_count:
                typeof data.skills.discovered_count === 'number'
                  ? data.skills.discovered_count
                  : null,
              workspace_staged_count:
                typeof data.skills.workspace_staged_count === 'number'
                  ? data.skills.workspace_staged_count
                  : null,
              installed: Array.isArray(data.skills.installed)
                ? data.skills.installed
                : [],
              discovered: Array.isArray(data.skills.discovered)
                ? data.skills.discovered
                : [],
              workspace_staged: Array.isArray(data.skills.workspace_staged)
                ? data.skills.workspace_staged
                : [],
              runtime_discovery: data.skills.runtime_discovery
                ? {
                    status:
                      data.skills.runtime_discovery.status === 'measured'
                        ? 'measured'
                        : 'unknown',
                    count:
                      typeof data.skills.runtime_discovery.count === 'number'
                        ? data.skills.runtime_discovery.count
                        : null,
                    names: Array.isArray(data.skills.runtime_discovery.names)
                      ? data.skills.runtime_discovery.names
                      : [],
                    reason: data.skills.runtime_discovery.reason,
                  }
                : null,
            }
          : null,
        memory: data.memory
          ? {
              primary_source: String(data.memory.primary_source ?? ''),
              rel_path:
                typeof data.memory.rel_path === 'string'
                  ? data.memory.rel_path
                  : undefined,
              bytes:
                typeof data.memory.bytes === 'number' ? data.memory.bytes : null,
              sha256:
                typeof data.memory.sha256 === 'string'
                  ? data.memory.sha256
                  : null,
              in_sync_with_live:
                typeof data.memory.in_sync_with_live === 'boolean'
                  ? data.memory.in_sync_with_live
                  : null,
              updated_at:
                typeof data.memory.updated_at === 'string'
                  ? data.memory.updated_at
                  : undefined,
              on_demand_modules: Array.isArray(data.memory.on_demand_modules)
                ? data.memory.on_demand_modules
                : [],
            }
          : null,
        teacher_experiences: data.teacher_experiences
          ? {
              count:
                typeof data.teacher_experiences.count === 'number'
                  ? data.teacher_experiences.count
                  : null,
              provenance: 'teacher_candidate',
              index_path:
                typeof data.teacher_experiences.index_path === 'string'
                  ? data.teacher_experiences.index_path
                  : null,
              entries: Array.isArray(data.teacher_experiences.entries)
                ? data.teacher_experiences.entries
                : [],
            }
          : null,
        candidate_experiences: Array.isArray(data.candidate_experience_entries)
          ? data.candidate_experience_entries
              .map((c): PpcCandidateEntry | null => {
                const taskId = String(
                  c.task_id ?? c.id ?? c.session_id ?? ''
                ).trim()
                if (!taskId) return null
                const condVal =
                  typeof c.conditions === 'string'
                    ? c.conditions
                    : typeof c.applicable_conditions === 'string'
                      ? c.applicable_conditions
                      : null
                return {
                  task_id: taskId,
                  rel_path: String(
                    c.rel_path ?? `candidate_experiences/${taskId}/EXPERIENCE.md`
                  ),
                  provenance: 'ppc_candidate',
                  bytes: typeof c.bytes === 'number' ? c.bytes : null,
                  sha256: typeof c.sha256 === 'string' ? c.sha256 : null,
                  version: typeof c.version === 'string' ? c.version : null,
                  review_status:
                    typeof c.status === 'string'
                      ? c.status
                      : typeof c.review_status === 'string'
                        ? c.review_status
                        : 'unknown',
                  cue: typeof c.cue === 'string' ? c.cue : null,
                  lesson: typeof c.lesson === 'string' ? c.lesson : null,
                  evidence:
                    typeof c.evidence === 'string' ? c.evidence : null,
                  confidence:
                    c.confidence !== undefined ? c.confidence : null,
                  conditions: condVal,
                  applicable_conditions: condVal,
                  limitations:
                    typeof c.limitations === 'string' ? c.limitations : null,
                  run_id: typeof c.run_id === 'string' ? c.run_id : null,
                  promoted_rel_path:
                    typeof c.promoted_rel_path === 'string'
                      ? c.promoted_rel_path
                      : null,
                  review_note:
                    typeof c.review_note === 'string' ? c.review_note : null,
                  updated_at:
                    typeof c.reviewed_at === 'string'
                      ? c.reviewed_at
                      : typeof c.updated_at === 'string'
                        ? c.updated_at
                        : null,
                }
              })
              .filter((x): x is PpcCandidateEntry => x !== null)
          : null,
        reflection_status: data.reflection_status ?? null,
        integrity: data.integrity ?? null,
        automatic_learning: data.automatic_learning ?? null,
        last_manifest: lastManifest,
        strata_slots:
          data.strata_slots && typeof data.strata_slots === 'object'
            ? {
                status:
                  typeof (data.strata_slots as Record<string, unknown>)
                    .status === 'string'
                    ? ((data.strata_slots as Record<string, unknown>)
                        .status as string)
                    : null,
                parallel:
                  typeof (data.strata_slots as Record<string, unknown>)
                    .parallel === 'number'
                    ? ((data.strata_slots as Record<string, unknown>)
                        .parallel as number)
                    : null,
                running:
                  typeof (data.strata_slots as Record<string, unknown>)
                    .running === 'number'
                    ? ((data.strata_slots as Record<string, unknown>)
                        .running as number)
                    : null,
                queued:
                  typeof (data.strata_slots as Record<string, unknown>)
                    .queued === 'number'
                    ? ((data.strata_slots as Record<string, unknown>)
                        .queued as number)
                    : null,
                available:
                  typeof (data.strata_slots as Record<string, unknown>)
                    .available === 'number'
                    ? ((data.strata_slots as Record<string, unknown>)
                        .available as number)
                    : null,
              }
            : null,
        ppc_state: {
          mode,
          status:
            typeof data.ppc_state?.status === 'string'
              ? data.ppc_state.status
              : running
                ? 'running'
                : null,
          running,
          active_job:
            typeof data.ppc_state?.active_job === 'string'
              ? data.ppc_state.active_job
              : null,
          active_task_id:
            typeof data.ppc_state?.active_task_id === 'string'
              ? data.ppc_state.active_task_id
              : null,
          last_result: lastResult
            ? (lastResult as PpcLastResult)
            : null,
          selector_strategy: String(
            data.ppc_state?.selector_strategy ?? 'native-harness2'
          ),
          last_run_at: String(data.ppc_state?.last_run_at ?? ''),
          note: 'Dữ liệu chỉ đọc từ /api/admin/harness.',
        },
        experiences,
        is_mock: false,
      }
    }
    return structuredClone(store.harness)
  },

  async runManualPpc(payload: {
    task_id: string
    prompt: string
    k?: number
  }): Promise<{
    ok: boolean
    status: string
    task_id: string
    candidate_id?: string
    rel_path?: string
    error?: string
    error_code?: string
  }> {
    if (IS_ROUND_A_MOCK) {
      throw new Error('Không hỗ trợ chạy PPC trong chế độ Mock.')
    }
    const requestedTaskId = payload.task_id.trim()
    const res = await fetch('/api/admin/harness/improve', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify({
        task_id: requestedTaskId,
        prompt: payload.prompt.trim(),
        k: payload.k ?? 1,
        candidate_only: true,
      }),
    })
    const raw = (await res.json().catch(() => null)) as Record<
      string,
      unknown
    > | null
    if (!raw || typeof raw !== 'object') {
      throw new Error(
        `Phản hồi PPC không hợp lệ (HTTP ${res.status}, không phải JSON).`
      )
    }
    const errCode =
      typeof raw.error_code === 'string' ? raw.error_code : undefined
    const errMsg = typeof raw.error === 'string' ? raw.error : undefined
    if (!res.ok || raw.ok !== true) {
      throw new Error(
        errMsg ||
          `Không thể khởi chạy PPC (HTTP ${res.status}${errCode ? ` · ${errCode}` : ''})`
      )
    }
    const respTaskId = typeof raw.task_id === 'string' ? raw.task_id.trim() : ''
    if (!respTaskId || respTaskId !== requestedTaskId) {
      throw new Error(
        `Phản hồi PPC thiếu hoặc lệch task_id (nhận '${respTaskId || 'null'}', kỳ vọng '${requestedTaskId}').`
      )
    }
    const respStatus =
      typeof raw.status === 'string' ? raw.status.trim() : 'unknown'
    if (
      !respStatus ||
      ['unknown', 'failed', 'error', 'INCOMPLETE', 'HOLD', 'SLOTS_BUSY', 'BUSY'].includes(
        respStatus
      )
    ) {
      throw new Error(
        `PPC không hoàn thành hợp lệ (status='${respStatus}').`
      )
    }
    const candidateId =
      typeof raw.candidate_id === 'string' ? raw.candidate_id.trim() : undefined
    if (candidateId && candidateId !== requestedTaskId) {
      throw new Error(
        `Phản hồi PPC lệch candidate_id ('${candidateId}' ≠ '${requestedTaskId}').`
      )
    }
    const relPath =
      typeof raw.experience_rel_path === 'string'
        ? raw.experience_rel_path.trim()
        : typeof raw.rel_path === 'string'
          ? raw.rel_path.trim()
          : typeof raw.experience_path === 'string'
            ? raw.experience_path.trim()
            : undefined
    if (!candidateId && !relPath) {
      throw new Error(
        `Backend trả HTTP 200 nhưng thiếu thông tin ứng viên (experience_rel_path / candidate_id) cho '${requestedTaskId}'.`
      )
    }
    if (relPath && !relPath.includes(requestedTaskId)) {
      throw new Error(
        `Đường dẫn ứng viên ('${relPath}') không khớp task_id '${requestedTaskId}'.`
      )
    }
    return {
      ok: true,
      status: respStatus,
      task_id: respTaskId,
      candidate_id: candidateId,
      rel_path: relPath,
    }
  },

  async reviewPpcCandidate(payload: {
    task_id: string
    decision: 'accept' | 'reject'
    version?: string | null
    sha256: string
    reason?: string
  }): Promise<{
    ok: boolean
    status: string
    task_id: string
    sha256?: string
    error?: string
  }> {
    if (IS_ROUND_A_MOCK) {
      throw new Error('Không hỗ trợ tiếp nhận/từ chối trong chế độ Mock.')
    }
    const checksum = payload.sha256?.trim().toLowerCase()
    if (!checksum || !/^[0-9a-f]{64}$/.test(checksum)) {
      throw new Error(
        'Thiếu hoặc sai định dạng mã kiểm tra SHA-256 (64 ký tự hex) của nội dung đã xem. Vui lòng đọc EXPERIENCE.md trước khi xác nhận.'
      )
    }
    const action = payload.decision === 'accept' ? 'accept' : 'reject'
    const res = await fetch(
      `/api/admin/harness/candidates/${encodeURIComponent(payload.task_id)}/${action}`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify({
          sha256: checksum,
          expected_sha256: checksum,
          ...(payload.version ? { version: payload.version } : {}),
          ...(payload.reason ? { reason: payload.reason } : {}),
        }),
      }
    )
    const raw = (await res.json().catch(() => null)) as Record<
      string,
      unknown
    > | null
    if (!raw || typeof raw !== 'object') {
      throw new Error(
        `Phản hồi xác nhận ứng viên không hợp lệ (HTTP ${res.status}).`
      )
    }
    const errMsg = typeof raw.error === 'string' ? raw.error : undefined
    const errCode =
      typeof raw.error_code === 'string' ? raw.error_code : undefined
    if (!res.ok || raw.ok !== true) {
      throw new Error(
        errMsg ||
          `Thao tác ${action === 'accept' ? 'tiếp nhận' : 'từ chối'} thất bại (HTTP ${res.status}${errCode ? ` · ${errCode}` : ''})`
      )
    }
    const respTaskId = typeof raw.task_id === 'string' ? raw.task_id : ''
    const respStatus = typeof raw.status === 'string' ? raw.status : ''
    if (respTaskId !== payload.task_id) {
      throw new Error(
        `Phản hồi lệch task_id ('${respTaskId || 'null'}' ≠ '${payload.task_id}').`
      )
    }
    const expectedStatuses =
      action === 'accept' ? ['accepted', 'admitted'] : ['rejected']
    if (!expectedStatuses.includes(respStatus)) {
      throw new Error(
        `Trạng thái phản hồi không khớp quyết định ('${respStatus || 'null'}').`
      )
    }
    const respSha = typeof raw.sha256 === 'string' ? raw.sha256.trim().toLowerCase() : ''
    if (!respSha || !/^[0-9a-f]{64}$/.test(respSha)) {
      throw new Error(
        'Phản hồi máy chủ thiếu hoặc sai định dạng mã kiểm tra SHA-256 (64 ký tự hex). Không thể xác nhận thành công.'
      )
    }
    if (respSha !== checksum) {
      throw new Error(
        `Cảnh báo stale checksum: nội dung trên máy chủ (${respSha.slice(0, 12)}) khác bản đã xem (${checksum.slice(0, 12)}).`
      )
    }
    return {
      ok: true,
      status: respStatus,
      task_id: respTaskId,
      sha256: respSha,
    }
  },

  async getHarnessFile(params: {
    sessionId?: string
    relPath?: string
  }): Promise<{
    content: string
    path?: string
    provenance?: string
    bytes?: number
    sha256?: string
  }> {
    if (!IS_ROUND_A_MOCK) {
      const qs = new URLSearchParams()
      if (params.sessionId) qs.set('session_id', params.sessionId)
      if (params.relPath) qs.set('rel_path', params.relPath)
      const res = await fetch(`/api/admin/harness/file?${qs.toString()}`, {
        headers: { Accept: 'application/json, text/markdown, text/plain' },
      })
      if (res.ok) {
        const ct = res.headers.get('content-type') ?? ''
        if (ct.includes('application/json')) {
          const data = (await res.json()) as {
            content?: string
            markdown?: string
            rel_path?: string
            path?: string
            provenance?: string
            bytes?: number
            sha256?: string
          }
          const content = data.content ?? data.markdown ?? ''
          if (!content) {
            throw new Error('Nội dung tệp trống')
          }
          return {
            content,
            path: data.rel_path ?? data.path,
            provenance: data.provenance,
            bytes: data.bytes,
            sha256: data.sha256,
          }
        }
        return { content: await res.text(), path: params.relPath }
      }
      if (params.sessionId && (res.status === 404 || res.status === 405)) {
        return this.getExperienceMarkdown(params.sessionId)
      }
      throw new Error(`Không đọc được tệp kiến thức (HTTP ${res.status})`)
    }
    return {
      content: `# Knowledge File (${params.relPath ?? params.sessionId})\n\nMock content.`,
      path: params.relPath ?? `harnesses/${params.sessionId}/EXPERIENCE.md`,
    }
  },

  async getExperienceMarkdown(
    sessionId: string
  ): Promise<{ content: string; path?: string }> {
    if (!IS_ROUND_A_MOCK) {
      const primary = await fetch(
        `/api/admin/harness/file?session_id=${encodeURIComponent(sessionId)}`,
        { headers: { Accept: 'application/json, text/markdown, text/plain' } }
      )
      const res =
        primary.ok || (primary.status !== 404 && primary.status !== 405)
          ? primary
          : await fetch(
              `/api/admin/harness/experience?session_id=${encodeURIComponent(sessionId)}`,
              { headers: { Accept: 'application/json, text/markdown, text/plain' } }
            )
      if (!res.ok) {
        throw new Error(`Không đọc được EXPERIENCE.md (HTTP ${res.status})`)
      }
      const ct = res.headers.get('content-type') ?? ''
      if (ct.includes('application/json')) {
        const data = (await res.json()) as {
          content?: string
          markdown?: string
          rel_path?: string
          path?: string
        }
        const content = data.content ?? data.markdown ?? ''
        if (!content) {
          throw new Error('Nội dung EXPERIENCE.md trống')
        }
        return { content, path: data.rel_path ?? data.path }
      }
      const text = await res.text()
      return { content: text }
    }
    return {
      content: `# Experience (${sessionId})\n\nMock EXPERIENCE.md content.`,
      path: `harnesses/${sessionId}/EXPERIENCE.md`,
    }
  },

  async listTrajectories(): Promise<TrajectoryRecord[]> {
    if (!IS_ROUND_A_MOCK) {
      const data = await fetchAdminJson<{
        sessions?: Array<{
          id?: string
          title?: string
          domain?: string
          target?: string
          status?: string
          created_at?: number
          updated_at?: number
          tokens?: {
            input?: number | null
            cache_read?: number | null
            output?: number | null
            reasoning?: number | null
          }
          tool_calls?: Array<{
            id?: string
            tool?: string
            command?: string
            exit_code?: number | null
            duration_ms?: number | null
            stdout?: string
            stderr?: string
          }>
          parts?: unknown[]
        }>
      }>('/sessions')
      if (!data?.sessions) return []
      return data.sessions.map((s) => ({
        id: String(s.id ?? ''),
        session_id: String(s.id ?? ''),
        title: String(s.title ?? s.id ?? 'Phiên thực thi'),
        target: String(s.target ?? 'Native session (:18000)'),
        status:
          s.status === 'error' || s.status === 'aborted'
            ? s.status
            : ('completed' as const),
        created_at: s.created_at
          ? new Date(s.created_at * 1000).toISOString()
          : new Date().toISOString(),
        tokens: {
          input:
            typeof s.tokens?.input === 'number' ? s.tokens.input : null,
          cache_read:
            typeof s.tokens?.cache_read === 'number'
              ? s.tokens.cache_read
              : null,
          output:
            typeof s.tokens?.output === 'number' ? s.tokens.output : null,
          reasoning:
            typeof s.tokens?.reasoning === 'number'
              ? s.tokens.reasoning
              : null,
        },
        commands: Array.isArray(s.tool_calls)
          ? s.tool_calls.map((tc, idx) => ({
              id: String(tc.id ?? `tc_${idx}`),
              tool: String(tc.tool ?? 'bash'),
              command: String(tc.command ?? ''),
              exit_code:
                typeof tc.exit_code === 'number' ? tc.exit_code : null,
              duration_ms:
                typeof tc.duration_ms === 'number' ? tc.duration_ms : null,
              stdout: String(tc.stdout ?? ''),
              stderr: String(tc.stderr ?? ''),
            }))
          : [],
        raw_json: s as unknown as Record<string, unknown>,
      }))
    }
    return structuredClone(store.trajectories)
  },

  async getTrajectoryDetail(sessionId: string): Promise<{
    telemetry_synced?: boolean
    oc_session_id?: string | null
    knowledge_usage?: KnowledgeUsageInfo | null
    tokens: TrajectoryRecord['tokens']
    commands: TrajectoryRecord['commands']
    parts: unknown[]
    messages: unknown[]
  } | null> {
    if (IS_ROUND_A_MOCK || !sessionId) return null
    const data = await fetchAdminJson<{
      telemetry_synced?: boolean
      oc_session_id?: string | null
      knowledge_usage?: KnowledgeUsageInfo | null
      tokens?: {
        input?: number | null
        cache_read?: number | null
        output?: number | null
        reasoning?: number | null
      }
      tool_calls?: Array<{
        id?: string
        tool?: string
        command?: string
        exit_code?: number | null
        duration_ms?: number | null
        stdout?: string
        stderr?: string
      }>
      parts?: unknown[]
      messages?: Array<{
        info?: {
          tokens?: {
            input?: number
            output?: number
            reasoning?: number
            cache?: { read?: number }
          }
        }
        tokens?: {
          input?: number
          cache_read?: number
          output?: number
          reasoning?: number
        }
        parts?: Array<{
          id?: string
          type?: string
          tool?: string
          state?: {
            status?: string
            input?: Record<string, unknown>
            output?: string
            error?: string
            metadata?: Record<string, unknown>
          }
        }>
      }>
    }>(`/sessions/${encodeURIComponent(sessionId)}/messages`)
    if (!data) return null

    const messages = Array.isArray(data.messages) ? data.messages : []
    const allParts: unknown[] = Array.isArray(data.parts) ? [...data.parts] : []
    const commands: TrajectoryRecord['commands'] = Array.isArray(
      data.tool_calls
    )
      ? data.tool_calls.map((tc, idx) => ({
          id: String(tc.id ?? `tc_${idx}`),
          tool: String(tc.tool ?? 'bash'),
          command: String(tc.command ?? ''),
          exit_code: typeof tc.exit_code === 'number' ? tc.exit_code : null,
          duration_ms:
            typeof tc.duration_ms === 'number' ? tc.duration_ms : null,
          stdout: String(tc.stdout ?? ''),
          stderr: String(tc.stderr ?? ''),
        }))
      : []

    let inputSum = 0
    let cacheReadSum = 0
    let outputSum = 0
    let reasoningSum = 0
    let hasTokens = false

    for (const msg of messages) {
      const tok = msg.info?.tokens ?? msg.tokens
      if (tok) {
        if (typeof tok.input === 'number') {
          inputSum += tok.input
          hasTokens = true
        }
        const cr =
          'cache' in tok && tok.cache
            ? tok.cache.read
            : 'cache_read' in tok
              ? tok.cache_read
              : undefined
        if (typeof cr === 'number') {
          cacheReadSum += cr
          hasTokens = true
        }
        if (typeof tok.output === 'number') {
          outputSum += tok.output
          hasTokens = true
        }
        if (typeof tok.reasoning === 'number') {
          reasoningSum += tok.reasoning
          hasTokens = true
        }
      }
      if (Array.isArray(msg.parts)) {
        for (const p of msg.parts) {
          allParts.push(p)
          if (p.type === 'tool' && !Array.isArray(data.tool_calls)) {
            const inp = p.state?.input ?? {}
            const cmd =
              typeof inp.command === 'string'
                ? inp.command
                : typeof inp.query === 'string'
                  ? inp.query
                  : String(p.tool ?? 'tool')
            const meta = p.state?.metadata
            commands.push({
              id: String(p.id ?? `cmd_${commands.length}`),
              tool: String(p.tool ?? 'bash'),
              command: cmd,
              exit_code:
                typeof meta?.exitCode === 'number' ? meta.exitCode : null,
              duration_ms:
                typeof meta?.durationMs === 'number' ? meta.durationMs : null,
              stdout: typeof p.state?.output === 'string' ? p.state.output : '',
              stderr: typeof p.state?.error === 'string' ? p.state.error : '',
            })
          }
        }
      }
    }

    const isExplicitUnsynced =
      data.telemetry_synced === false &&
      allParts.length === 0 &&
      commands.length === 0

    const tokens: TrajectoryRecord['tokens'] = isExplicitUnsynced
      ? { input: null, cache_read: null, output: null, reasoning: null }
      : data.tokens
        ? {
            input:
              typeof data.tokens.input === 'number' ? data.tokens.input : null,
            cache_read:
              typeof data.tokens.cache_read === 'number'
                ? data.tokens.cache_read
                : null,
            output:
              typeof data.tokens.output === 'number' ? data.tokens.output : null,
            reasoning:
              typeof data.tokens.reasoning === 'number'
                ? data.tokens.reasoning
                : null,
          }
        : hasTokens
          ? {
              input: inputSum,
              cache_read: cacheReadSum,
              output: outputSum,
              reasoning: reasoningSum,
            }
          : { input: null, cache_read: null, output: null, reasoning: null }

    return {
      telemetry_synced: data.telemetry_synced,
      oc_session_id: data.oc_session_id,
      knowledge_usage: data.knowledge_usage ?? null,
      tokens,
      commands,
      parts: allParts,
      messages,
    }
  },

  async getVersion(): Promise<{ git_sha?: string; app_root?: string } | null> {
    if (IS_ROUND_A_MOCK) return null
    try {
      const res = await fetch('/api/admin/version', {
        headers: { Accept: 'application/json' },
      })
      if (!res.ok) return null
      return (await res.json()) as { git_sha?: string; app_root?: string }
    } catch {
      return null
    }
  },

  async getLearningStatus(): Promise<LearningStatusResponse | null> {
    if (IS_ROUND_A_MOCK) return null
    try {
      const res = await fetch('/api/learning/status', {
        headers: { Accept: 'application/json' },
      })
      const raw = (await res.json().catch(() => null)) as Record<
        string,
        unknown
      > | null
      if (!res.ok || !raw || raw.ok !== true) {
        return {
          ok: false,
          http_status: res.status,
          error:
            (raw && typeof raw.error === 'string' && raw.error) ||
            `HTTP ${res.status}`,
        }
      }
      return raw as unknown as LearningStatusResponse
    } catch (e) {
      return {
        ok: false,
        error: e instanceof Error ? e.message : 'Lỗi kết nối /api/learning/status',
      }
    }
  },

  async getLearningScripts(): Promise<LearningScriptsResponse | null> {
    if (IS_ROUND_A_MOCK) return null
    try {
      const res = await fetch('/api/learning/scripts', {
        headers: { Accept: 'application/json' },
      })
      const raw = (await res.json().catch(() => null)) as Record<
        string,
        unknown
      > | null
      if (!res.ok || !raw || raw.ok !== true) {
        return {
          ok: false,
          scripts: [],
          http_status: res.status,
          error:
            (raw && typeof raw.error === 'string' && raw.error) ||
            `HTTP ${res.status}`,
        }
      }
      return {
        ok: true,
        scripts: Array.isArray(raw.scripts)
          ? (raw.scripts as LearningScriptEntry[])
          : [],
      }
    } catch (e) {
      return {
        ok: false,
        scripts: [],
        error: e instanceof Error ? e.message : 'Lỗi kết nối /api/learning/scripts',
      }
    }
  },

  async getLearningResearch(): Promise<LearningResearchResponse | null> {
    if (IS_ROUND_A_MOCK) return null
    try {
      const res = await fetch('/api/learning/research', {
        headers: { Accept: 'application/json' },
      })
      const raw = (await res.json().catch(() => null)) as Record<
        string,
        unknown
      > | null
      if (!res.ok || !raw || raw.ok !== true) {
        return {
          ok: false,
          research: [],
          http_status: res.status,
          error:
            (raw && typeof raw.error === 'string' && raw.error) ||
            `HTTP ${res.status}`,
        }
      }
      return {
        ok: true,
        research: Array.isArray(raw.research)
          ? (raw.research as LearningResearchEntry[])
          : [],
      }
    } catch (e) {
      return {
        ok: false,
        research: [],
        error: e instanceof Error ? e.message : 'Lỗi kết nối /api/learning/research',
      }
    }
  },

  async getLearningRetrievalEvidence(
    sessionId?: string
  ): Promise<LearningRetrievalEvidenceResponse | null> {
    if (IS_ROUND_A_MOCK) return null
    try {
      const res = await fetch('/api/learning/retrieval-evidence', {
        headers: { Accept: 'application/json' },
      })
      const raw = (await res.json().catch(() => null)) as Record<
        string,
        unknown
      > | null
      if (!res.ok || !raw || raw.ok !== true) {
        return {
          ok: false,
          items: [],
          http_status: res.status,
          error:
            (raw && typeof raw.error === 'string' && raw.error) ||
            `HTTP ${res.status}`,
        }
      }
      const allItems = Array.isArray(raw.items)
        ? (raw.items as LearningRetrievalEvidenceItem[])
        : []
      const items = sessionId
        ? allItems.filter((item) => item.session_id === sessionId)
        : allItems
      return {
        ok: true,
        contract_version:
          typeof raw.contract_version === 'string'
            ? raw.contract_version
            : undefined,
        items,
      }
    } catch (e) {
      return {
        ok: false,
        items: [],
        error:
          e instanceof Error
            ? e.message
            : 'Lỗi kết nối /api/learning/retrieval-evidence',
      }
    }
  },

  async exportLearningArtifact(params: {
    path: string
    revision?: string
  }): Promise<LearningArtifactExportResult> {
    if (IS_ROUND_A_MOCK) {
      return {
        ok: false,
        status: 501,
        error: 'mock_mode_export_disabled',
      }
    }
    const qs = new URLSearchParams()
    qs.set('path', params.path)
    if (params.revision) {
      qs.set('revision', params.revision)
    }
    const res = await fetch(`/api/learning/artifacts/export?${qs.toString()}`, {
      method: 'GET',
    })
    if (res.status === 409) {
      const errBody = (await res.json().catch(() => null)) as {
        error?: string
        requested_revision?: string
        current_disk_sha256?: string
      } | null
      return {
        ok: false,
        status: 409,
        error: errBody?.error || 'revision_unavailable',
        requested_revision: errBody?.requested_revision || params.revision,
        current_disk_sha256: errBody?.current_disk_sha256,
      }
    }
    if (!res.ok) {
      const errBody = (await res.json().catch(() => null)) as {
        error?: string
      } | null
      return {
        ok: false,
        status: res.status,
        error: errBody?.error || `HTTP ${res.status}`,
      }
    }
    const blob = await res.blob()
    const sha256 = res.headers.get('X-Artifact-SHA256')
    const disp = res.headers.get('Content-Disposition') || ''
    const nameMatch = disp.match(/filename="([^"]+)"/)
    return {
      ok: true,
      status: res.status,
      sha256,
      filename: nameMatch?.[1] || params.path.split('/').pop() || 'artifact',
      blob,
    }
  },

  async getLearningCandidates(params?: {
    status?: string
    provenance_scope?: string
  }): Promise<LearningCandidatesResponse | null> {
    if (IS_ROUND_A_MOCK) return null
    try {
      const qs = new URLSearchParams()
      if (params?.status) qs.set('status', params.status)
      if (params?.provenance_scope) qs.set('provenance_scope', params.provenance_scope)
      const qStr = qs.toString()
      const res = await fetch(
        `/api/learning/candidates${qStr ? `?${qStr}` : ''}`,
        { headers: { Accept: 'application/json' } }
      )
      const raw = (await res.json().catch(() => null)) as Record<
        string,
        unknown
      > | null
      if (!res.ok || !raw || raw.ok !== true) {
        return {
          ok: false,
          candidates: [],
          http_status: res.status,
          error:
            (raw && typeof raw.error === 'string' && raw.error) ||
            `HTTP ${res.status}`,
        }
      }
      return {
        ok: true,
        candidates: Array.isArray(raw.candidates)
          ? (raw.candidates as LearningCandidateEntry[])
          : [],
      }
    } catch (e) {
      return {
        ok: false,
        candidates: [],
        error:
          e instanceof Error ? e.message : 'Lỗi kết nối /api/learning/candidates',
      }
    }
  },

  async getLearningArchive(): Promise<LearningArchiveResponse | null> {
    if (IS_ROUND_A_MOCK) return null
    try {
      const res = await fetch('/api/learning/archive', {
        headers: { Accept: 'application/json' },
      })
      const raw = (await res.json().catch(() => null)) as Record<
        string,
        unknown
      > | null
      if (!res.ok || !raw || raw.ok !== true) {
        return {
          ok: false,
          candidates: [],
          scripts: [],
          research: [],
          http_status: res.status,
          error:
            (raw && typeof raw.error === 'string' && raw.error) ||
            `HTTP ${res.status}`,
        }
      }
      return {
        ok: true,
        candidates: Array.isArray(raw.candidates)
          ? (raw.candidates as LearningCandidateEntry[])
          : [],
        scripts: Array.isArray(raw.scripts)
          ? (raw.scripts as LearningScriptEntry[])
          : [],
        research: Array.isArray(raw.research)
          ? (raw.research as LearningResearchEntry[])
          : [],
        summary:
          raw.summary && typeof raw.summary === 'object'
            ? (raw.summary as Record<string, unknown>)
            : null,
      }
    } catch (e) {
      return {
        ok: false,
        candidates: [],
        scripts: [],
        research: [],
        error:
          e instanceof Error ? e.message : 'Lỗi kết nối /api/learning/archive',
      }
    }
  },
}
