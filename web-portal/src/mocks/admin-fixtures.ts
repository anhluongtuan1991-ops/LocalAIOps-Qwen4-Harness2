export type AdminLockState = 'idle' | 'busy' | 'unknown'

export interface AdminStatus {
  lock_state: AdminLockState
  holder: 'chat' | 'ppc' | null
  session_id?: string
  detail: string
  updated_at: string
  is_mock: boolean
  owner_ingress_verified?: boolean
  opencode_busy_count?: number | null
  opencode_pending_count?: number | null
  api_reachable?: boolean
  ai_chat_status?: string | null
}

export interface TelemetrySnapshot {
  hostname: string | null
  cpu_percent: number | null
  ram_used_gb: number | null
  ram_total_gb: number | null
  gpu_summary: string | null
  strata_parallel: number | null
  active_model: string | null
  updated_at: string
  is_mock: boolean
}

export interface InventoryGroup {
  id: string
  name: string
  environment: 'Lab' | 'Staging'
  description: string
  created_at: number
}

export interface InventoryCredential {
  id: string
  label: string
  username: string
  secret_type: 'password' | 'private_key' | 'token'
  key_id: string
  masked_preview: string
  created_at: number
  updated_at: number
}

export interface InventoryEndpoint {
  id: string
  system_id: string
  display_name: string
  protocol: 'SSH' | 'SQL Server' | 'PostgreSQL' | 'HTTP' | 'HTTPS'
  address: string
  port: number
  database_name: string
  default_path: string
  credential_id: string | null
  enabled: boolean
  last_check_status: 'OK' | 'FAIL' | 'UNCHECKED'
  last_check_at: number
  last_check_detail: string
}

export interface InventorySystem {
  id: string
  group_id: string
  display_name: string
  hostname: string
  os_type: string
  tags: string[]
  notes: string
  enabled: boolean
  created_at: number
  endpoints: InventoryEndpoint[]
}

export interface ExperienceEntry {
  id: string
  title: string
  category: string
  source_session: string
  mode: 'SEQ' | 'AGG' | 'Selector'
  status: 'native_fixture' | 'mock_preview'
  provenance?: 'local_learned' | 'teacher_candidate' | 'ppc_candidate'
  admission_status?: 'candidate' | 'pending_review' | 'admitted' | 'rejected'
  updated_at: string
  summary: string
  lesson?: string
  evidence?: string
  confidence?: string | number
  applicable_conditions?: string
  source_task_id?: string
  run_id?: string
  harness_path?: string
  why_path?: string
  always_on_chars?: string
  content?: string
}

export interface HarnessSyncItem {
  name: string
  active_sha256: string | null
  live_sha256: string | null
  status: 'synced' | 'drifted' | 'missing' | 'unknown'
  detail?: string
}

export interface SkillMeta {
  id?: string
  name: string
  description?: string
  bytes?: number
  sha256?: string
  rel_path?: string
  source?: string
}

export interface MemoryStatusInfo {
  primary_source: string
  rel_path?: string
  bytes: number | null
  sha256: string | null
  in_sync_with_live: boolean | null
  updated_at?: string
  on_demand_modules: string[]
}

export interface PpcCandidateEntry {
  task_id: string
  rel_path: string
  provenance: 'ppc_candidate'
  bytes?: number | null
  sha256?: string | null
  version?: string | null
  review_status: 'pending_review' | 'accepted' | 'admitted' | 'rejected' | 'incomplete' | 'unknown' | string
  cue?: string | null
  lesson?: string | null
  evidence?: string | null
  confidence?: string | number | null
  conditions?: string | null
  applicable_conditions?: string | null
  limitations?: string | null
  run_id?: string | null
  promoted_rel_path?: string | null
  review_note?: string | null
  updated_at?: string | null
}

export interface PpcLastResult {
  ok?: boolean
  status?: string
  error_code?: string
  task_id?: string
  candidate_id?: string
  rel_path?: string
  error?: string
  timestamp?: string
  summary?: string
}

export interface TeacherExperienceMeta {
  id: string
  domain?: string
  rel_path: string
  provenance: 'teacher_candidate'
  bytes?: number
  title?: string
  cue?: string
}

export interface WatcherProgressInfo {
  state?:
    | 'idle'
    | 'scanning'
    | 'yielding_to_chat'
    | 'quantum_yielded'
    | 'running_reflection'
    | 'running_assessment'
    | 'all_backoff'
    | 'deferred_pending'
    | 'partial_pending'
    | 'resuming_admission'
    | 'resuming_registry_sync'
    | 'error'
    | string
  total_sessions?: number
  busy_skipped_sessions?: number
  eligible_sessions?: number
  processed_sessions?: number
  remaining_sessions?: number
  pending_count?: number
  retry_count?: number
  deferred_count?: number
  failed_count?: number
  success_count?: number
  no_learning_count?: number
  percent?: number | null
  current_session_id?: string | null
  current_session_title?: string | null
  current_stage?: string | null
  current_started_at?: string | null
  current_elapsed_seconds?: number | null
  queue_wait_seconds?: number | null
  active_inference_seconds?: number | null
  wall_elapsed_seconds?: number | null
  yield_count?: number | null
  resume_count?: number | null
  fair_queue_fresh_count?: number | null
  fair_queue_aged_count?: number | null
  deferred_historical_count?: number | null
  new_failure_count?: number | null
  last_duration_seconds?: number | null
  avg_duration_seconds?: number | null
  eta_seconds?: number | null
  eta_status?: 'UNKNOWN' | 'MEASURED' | string | null
  updated_at?: string | null
  deferred_error_count?: number
  transient_retry_count?: number
  last_error?: string | null
}

export interface ProvenanceCountsInfo {
  total_stored_candidates?: number | null
  operational_stored?: number | null
  operational_usable?: number | null
  evaluation_archived?: number | null
  unknown_provenance?: number | null
  teacher_experiences?: number | null
  excluded_by_provenance?: number | null
}

export interface ReflectionStatusInfo {
  live_session_reflect: string
  http_status?: number
  reason?: string
  ppc_endpoint?: string
  automatic_reflection_enabled?: boolean
  automatic_admission_enabled?: boolean
  teacher_mcp_enabled?: boolean
  note?: string
}

export type KnowledgeToolStatus =
  | 'completed'
  | 'error'
  | 'running'
  | 'unknown'

export interface KnowledgeUsageEvent {
  id?: string
  tool_call_id?: string
  name?: string
  path?: string
  status?: KnowledgeToolStatus
  error?: string | null
  provenance?: string
}

export interface KnowledgeUsageInfo {
  measured: boolean | null
  retrieval_status?: 'measured' | 'unknown'
  application_status?: string
  failed_or_pending_calls?: number
  skill_calls: Array<string | KnowledgeUsageEvent>
  experience_reads: Array<string | KnowledgeUsageEvent>
  memory_reads: Array<string | KnowledgeUsageEvent>
}

export type HarnessIntegrityStatus =
  | 'MATCH'
  | 'MISMATCH'
  | 'MISSING'
  | 'UNKNOWN'
  | 'ERROR'
  | string

export interface HarnessIntegrityFileEntry {
  name?: string
  id?: string
  path: string
  source_sha256?: string | null
  target_sha256?: string | null
  sha256?: string | null
  bytes?: number
  in_index?: boolean
  status: HarnessIntegrityStatus
  reason?: string | null
}

export interface HarnessIntegrityPayload {
  schema_version?: string
  verified_at?: string | null
  scope?: string | null
  overall_status: HarnessIntegrityStatus
  upstream_harness2?: {
    status: HarnessIntegrityStatus
    source_path?: string
    manifest_source?: string
    expected_count?: number | null
    actual_count?: number | null
    verified_count?: number | null
    missing_files?: string[]
    mismatched_files?: string[]
    error?: string | null
    unknown_reason?: string | null
  } | null
  skills?: {
    status: HarnessIntegrityStatus
    source_dir?: string
    target_dir?: string
    expected_count?: number | null
    actual_count?: number | null
    verified_count?: number | null
    runtime_discovered_count?: number | null
    runtime_accessible?: boolean | null
    missing_files?: string[]
    mismatched_files?: string[]
    extra_target_files?: string[]
    files?: HarnessIntegrityFileEntry[]
    error?: string | null
    unknown_reason?: string | null
  } | null
  memory?: {
    status: HarnessIntegrityStatus
    source_path?: string
    target_path?: string
    source_sha256?: string | null
    target_sha256?: string | null
    source_bytes?: number | null
    target_bytes?: number | null
    runtime_accessible?: boolean | null
    missing_files?: string[]
    mismatched_files?: string[]
    on_demand_modules?: {
      status: HarnessIntegrityStatus
      source_count?: number | null
      target_count?: number | null
      verified_count?: number | null
      missing_files?: string[]
      mismatched_files?: string[]
    } | null
    error?: string | null
    unknown_reason?: string | null
  } | null
  experience_library?: {
    status: HarnessIntegrityStatus
    library_root?: string
    index_path?: string
    index_sha256?: string | null
    index_entry_count?: number | null
    artifact_count?: number | null
    admitted_count?: number | null
    verified_count?: number | null
    missing_files?: string[]
    mismatched_files?: string[]
    index_inconsistencies?: string[]
    portal_live_accessible?: boolean | null
    agents_pointer_present?: boolean | null
    entries?: HarnessIntegrityFileEntry[]
    error?: string | null
    unknown_reason?: string | null
  } | null
  teacher_library?: {
    status: HarnessIntegrityStatus
    root_dir?: string
    index_path?: string
    index_sha256?: string | null
    entry_count?: number | null
    teacher_mcp_enabled?: boolean | null
    portal_live_accessible?: boolean | null
    error?: string | null
    unknown_reason?: string | null
  } | null
  reflection_capability?: {
    live_session_reflect_mode?: string
    live_session_reflect_http_status?: number
    task_scoped_ppc_available?: boolean
    ppc_endpoint?: string
    automatic_reflection_enabled?: boolean
    automatic_admission_enabled?: boolean
    teacher_mcp_enabled?: boolean
    note?: string
  } | null
}

export interface HarnessState {
  harness_files_count: number
  harness2_count?: number | null
  harness2_total?: number | null
  active_workspace?: string
  files: string[]
  workspace_files: string[]
  library_index: string
  sync_items?: HarnessSyncItem[]
  skills_count?: number | null
  skills?: {
    installed_count: number | null
    discovered_count?: number | null
    workspace_staged_count?: number | null
    installed: SkillMeta[]
    discovered?: SkillMeta[]
    workspace_staged?: SkillMeta[]
    runtime_discovery?: {
      status: 'unknown' | 'measured'
      count: number | null
      names: string[]
      reason?: string
    } | null
  } | null
  memory?: MemoryStatusInfo | null
  teacher_experiences?: {
    count: number | null
    provenance: 'teacher_candidate'
    index_path: string | null
    entries: TeacherExperienceMeta[]
  } | null
  candidate_experiences?: PpcCandidateEntry[] | null
  reflection_status?: ReflectionStatusInfo | null
  integrity?: HarnessIntegrityPayload | null
  automatic_learning?: {
    auto_reflection_enabled?: boolean
    auto_admit_enabled?: boolean
    teacher_mcp_enabled?: boolean
    reflected_sessions_count?: number
    total_candidates?: number
    counts_by_lifecycle_state?: Record<string, number>
    provenance_counts?: ProvenanceCountsInfo | null
    watcher_progress?: WatcherProgressInfo | null
  } | null
  last_manifest?: {
    id?: string
    timestamp?: string
    summary?: string
    status?: string
  } | null
  strata_slots?: {
    status: string | null
    parallel: number | null
    running: number | null
    queued: number | null
    available: number | null
  } | null
  ppc_state: {
    mode: 'SEQ' | 'AGG' | 'IDLE'
    status?: string | null
    running?: boolean
    active_job: string | null
    active_task_id?: string | null
    last_result?: PpcLastResult | null
    selector_strategy: string
    last_run_at: string
    note: string
  }
  experiences: ExperienceEntry[]
  is_mock: boolean
}

export interface TrajectoryCommand {
  id: string
  tool: string
  command: string
  exit_code: number | null
  duration_ms: number | null
  stdout: string
  stderr: string
}

export interface TrajectoryRecord {
  id: string
  session_id: string
  title: string
  target: string
  status: 'completed' | 'error' | 'aborted'
  created_at: string
  tokens: {
    input: number | null
    cache_read: number | null
    output: number | null
    reasoning: number | null
  }
  commands: TrajectoryCommand[]
  raw_json: Record<string, unknown>
}

const ts = Date.now()

export const INITIAL_ADMIN_STATUS: AdminStatus = {
  lock_state: 'idle',
  holder: null,
  detail: 'Sẵn sàng tiếp nhận phiên mới (Mock Vòng A)',
  updated_at: new Date(ts).toISOString(),
  is_mock: true,
}

export const INITIAL_TELEMETRY: TelemetrySnapshot = {
  hostname: 'dev-mock-workstation',
  cpu_percent: 24,
  ram_used_gb: 11.8,
  ram_total_gb: 32.0,
  gpu_summary: 'Mock: P5000 OFF / Qwen4-Harness2',
  strata_parallel: 1,
  active_model: 'qwen4-harness2 (Mock)',
  updated_at: new Date(ts).toISOString(),
  is_mock: true,
}

export const INITIAL_GROUPS: InventoryGroup[] = [
  {
    id: 'grp_lab_linux',
    name: 'Nhóm Lab Linux',
    environment: 'Lab',
    description: 'Các máy chủ Linux phục vụ kiểm thử vận hành AIOps',
    created_at: ts - 86400_000,
  },
  {
    id: 'grp_lab_db',
    name: 'Nhóm Lab Cơ sở dữ liệu',
    environment: 'Lab',
    description: 'SQL Server và PostgreSQL trong môi trường Lab cô lập',
    created_at: ts - 86400_000,
  },
  {
    id: 'grp_lab_web',
    name: 'Nhóm Lab Web & API',
    environment: 'Lab',
    description: 'Các dịch vụ HTTP/HTTPS nội bộ phục vụ kiểm thử',
    created_at: ts - 43200_000,
  },
]

export const INITIAL_CREDENTIALS: InventoryCredential[] = [
  {
    id: 'cred_lab_ssh',
    label: 'Tài khoản SSH Lab Chuẩn',
    username: 'lab_ops',
    secret_type: 'private_key',
    key_id: 'fernet-k2-mock-01',
    masked_preview: '••••••••••••••••••••',
    created_at: ts - 86400_000,
    updated_at: ts - 86400_000,
  },
  {
    id: 'cred_lab_sql',
    label: 'Tài khoản SQL ReadOnly Lab',
    username: 'sql_readonly',
    secret_type: 'password',
    key_id: 'fernet-k2-mock-01',
    masked_preview: '••••••••••••',
    created_at: ts - 86400_000,
    updated_at: ts - 86400_000,
  },
  {
    id: 'cred_lab_pg',
    label: 'Tài khoản PostgreSQL Lab',
    username: 'pg_monitor',
    secret_type: 'password',
    key_id: 'fernet-k2-mock-01',
    masked_preview: '••••••••••••',
    created_at: ts - 43200_000,
    updated_at: ts - 43200_000,
  },
]

export const INITIAL_SYSTEMS: InventorySystem[] = [
  {
    id: 'sys_lab_app_01',
    group_id: 'grp_lab_linux',
    display_name: 'Lab Linux 01',
    hostname: 'lab-app-01.internal',
    os_type: 'Ubuntu 22.04 LTS',
    tags: ['linux', 'systemd', 'lab'],
    notes: 'Máy chủ ứng dụng kiểm thử systemd và tài nguyên đĩa',
    enabled: true,
    created_at: ts - 86400_000,
    endpoints: [
      {
        id: 'ep_lab_app_01_ssh',
        system_id: 'sys_lab_app_01',
        display_name: 'SSH Quản trị Lab-01',
        protocol: 'SSH',
        address: 'lab-app-01.internal',
        port: 22,
        database_name: '',
        default_path: '/var/log',
        credential_id: 'cred_lab_ssh',
        enabled: true,
        last_check_status: 'OK',
        last_check_at: ts - 600_000,
        last_check_detail: 'Mock TCP/SSH banner OK (12ms)',
      },
      {
        id: 'ep_lab_app_01_http',
        system_id: 'sys_lab_app_01',
        display_name: 'Health Endpoint HTTP',
        protocol: 'HTTP',
        address: 'lab-app-01.internal',
        port: 8080,
        database_name: '',
        default_path: '/health',
        credential_id: null,
        enabled: true,
        last_check_status: 'OK',
        last_check_at: ts - 600_000,
        last_check_detail: 'Mock HTTP 200 OK',
      },
    ],
  },
  {
    id: 'sys_lab_sql_01',
    group_id: 'grp_lab_db',
    display_name: 'Lab SQL Server',
    hostname: 'lab-sql-01.internal',
    os_type: 'Windows Server 2022',
    tags: ['sqlserver', 'db', 'lab'],
    notes: 'Máy chủ SQL Server dùng để kiểm thử truy vấn đọc deadlock',
    enabled: true,
    created_at: ts - 86400_000,
    endpoints: [
      {
        id: 'ep_lab_sql_01_tds',
        system_id: 'sys_lab_sql_01',
        display_name: 'SQL Server 1433',
        protocol: 'SQL Server',
        address: 'lab-sql-01.internal',
        port: 1433,
        database_name: 'LabHisDb',
        default_path: '',
        credential_id: 'cred_lab_sql',
        enabled: true,
        last_check_status: 'UNCHECKED',
        last_check_at: 0,
        last_check_detail: 'Chưa kiểm tra trong phiên mock',
      },
    ],
  },
  {
    id: 'sys_lab_pg_01',
    group_id: 'grp_lab_db',
    display_name: 'Lab PostgreSQL',
    hostname: 'lab-pg-01.internal',
    os_type: 'Ubuntu 22.04 LTS',
    tags: ['postgresql', 'lab'],
    notes: 'Cụm PostgreSQL 16 phục vụ kiểm thử kết nối đọc',
    enabled: true,
    created_at: ts - 43200_000,
    endpoints: [
      {
        id: 'ep_lab_pg_01_pg',
        system_id: 'sys_lab_pg_01',
        display_name: 'PostgreSQL 5432',
        protocol: 'PostgreSQL',
        address: 'lab-pg-01.internal',
        port: 5432,
        database_name: 'aiops_lab',
        default_path: '',
        credential_id: 'cred_lab_pg',
        enabled: true,
        last_check_status: 'OK',
        last_check_at: ts - 1800_000,
        last_check_detail: 'Mock PG handshake OK',
      },
      {
        id: 'ep_lab_pg_01_ssh',
        system_id: 'sys_lab_pg_01',
        display_name: 'SSH Lab-PG-01 (Tái sử dụng tài khoản)',
        protocol: 'SSH',
        address: 'lab-pg-01.internal',
        port: 22,
        database_name: '',
        default_path: '/data/pg_data',
        credential_id: 'cred_lab_ssh',
        enabled: true,
        last_check_status: 'OK',
        last_check_at: ts - 1800_000,
        last_check_detail: 'Mock SSH banner OK',
      },
    ],
  },
]

export const INITIAL_HARNESS_STATE: HarnessState = {
  harness_files_count: 39,
  files: [
    'prompts/system_aiops.md',
    'prompts/tool_guidelines.md',
    'selector/default_selector.yaml',
    'ppc/seq_pipeline.py',
    'ppc/agg_pipeline.py',
    'tools/ssh_exec.json',
    'tools/sql_query_readonly.json',
  ],
  workspace_files: [
    'reports/health-report-lab-01.json',
    'notes/lab-checklist.md',
  ],
  library_index: [
    '# Experience Library Index (Mock Vòng A)',
    '- exp_001: Kiểm tra systemd & phân vùng đĩa Linux trước khi khởi động lại dịch vụ',
    '- exp_002: Truy vấn sys.dm_exec_requests ở chế độ chỉ đọc khi chẩn đoán nghẽn SQL',
    '- exp_003: Không ghi hoặc suy diễn trường token cache.read khi runtime không trả về',
  ].join('\n'),
  ppc_state: {
    mode: 'IDLE',
    active_job: null,
    selector_strategy: 'native-harness2-selector (39/39 upstream intact)',
    last_run_at: new Date(ts - 7200_000).toISOString(),
    note: 'Vòng A chỉ hiển thị dữ liệu mock và trạng thái; không kích hoạt PPC engine thật.',
  },
  experiences: [
    {
      id: 'exp_001',
      title: 'Quy trình kiểm tra systemd & dung lượng đĩa Linux',
      category: 'Linux Ops',
      source_session: 'ses_demo_lab_01',
      mode: 'SEQ',
      status: 'native_fixture',
      updated_at: new Date(ts - 3600_000).toISOString(),
      summary:
        'Chạy df -h, systemctl --failed và journalctl -p err trước khi đề xuất thao tác dịch vụ.',
    },
    {
      id: 'exp_002',
      title: 'Chẩn đoán nghẽn phiên SQL Server chỉ đọc',
      category: 'Database',
      source_session: 'ses_demo_sql_02',
      mode: 'AGG',
      status: 'mock_preview',
      updated_at: new Date(ts - 7200_000).toISOString(),
      summary:
        'Tổng hợp truy vấn chẩn đoán sys.dm_exec_requests và kiểm tra timeout kết nối Lab.',
    },
    {
      id: 'exp_003',
      title: 'Lựa chọn công cụ SSH vs HTTP Health Check',
      category: 'Selector',
      source_session: 'ses_demo_lab_01',
      mode: 'Selector',
      status: 'native_fixture',
      updated_at: new Date(ts - 10800_000).toISOString(),
      summary:
        'Ưu tiên kiểm tra endpoint HTTP health trước khi mở phiên SSH thu thập log chi tiết.',
    },
  ],
  is_mock: true,
}

export const INITIAL_TRAJECTORIES: TrajectoryRecord[] = [
  {
    id: 'traj_demo_001',
    session_id: 'ses_demo_lab_01',
    title: 'Kiểm tra dịch vụ & dung lượng Lab-01',
    target: 'Lab Linux 01 (lab-app-01.internal)',
    status: 'completed',
    created_at: new Date(ts - 3470_000).toISOString(),
    tokens: {
      input: 1840,
      cache_read: 1024,
      output: 412,
      reasoning: 196,
    },
    commands: [
      {
        id: 'cmd_01',
        tool: 'ssh_exec',
        command: 'df -h / /data',
        exit_code: 0,
        duration_ms: 240,
        stdout:
          'Filesystem      Size  Used Avail Use% Mounted on\n/dev/sda2        50G   18G   30G  38% /\n/dev/sdb1       500G  142G  358G  29% /data',
        stderr: '',
      },
      {
        id: 'cmd_02',
        tool: 'ssh_exec',
        command: 'systemctl --failed --no-pager',
        exit_code: 0,
        duration_ms: 185,
        stdout: '0 loaded units listed.',
        stderr: '',
      },
      {
        id: 'cmd_03',
        tool: 'ssh_exec',
        command: 'journalctl -p err -n 5 --no-pager',
        exit_code: 0,
        duration_ms: 310,
        stdout: '-- No entries --\nKhông ghi nhận lỗi mức ERR trong 24 giờ qua.',
        stderr: '',
      },
    ],
    raw_json: {
      trajectory_id: 'traj_demo_001',
      session_id: 'ses_demo_lab_01',
      version: '1.14.18',
      is_mock: true,
      tokens: { input: 1840, cache_read: 1024, output: 412, reasoning: 196 },
    },
  },
  {
    id: 'traj_demo_002',
    session_id: 'ses_demo_sql_02',
    title: 'Chẩn đoán hiệu năng SQL Server Lab',
    target: 'Lab SQL Server (lab-sql-01.internal)',
    status: 'error',
    created_at: new Date(ts - 7080_000).toISOString(),
    tokens: {
      input: 1420,
      cache_read: null,
      output: 280,
      reasoning: null,
    },
    commands: [
      {
        id: 'cmd_sql_01',
        tool: 'sql_query_readonly',
        command:
          'SELECT session_id, blocking_session_id FROM sys.dm_exec_requests WHERE blocking_session_id > 0',
        exit_code: 1,
        duration_ms: 2005,
        stdout: '',
        stderr:
          'Mock timeout: Kết nối SQL Lab đang ở chế độ giả lập ngoại tuyến (Vòng A).',
      },
    ],
    raw_json: {
      trajectory_id: 'traj_demo_002',
      session_id: 'ses_demo_sql_02',
      version: '1.14.18',
      is_mock: true,
      tokens: { input: 1420, cache_read: null, output: 280, reasoning: null },
    },
  },
]
