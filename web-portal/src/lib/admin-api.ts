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
  type HarnessState,
  type InventoryCredential,
  type InventoryEndpoint,
  type InventoryGroup,
  type InventorySystem,
  type TelemetrySnapshot,
  type TrajectoryRecord,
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

function assertMockWriteAllowed() {
  if (!IS_ROUND_A_MOCK) {
    throw new Error(
      'Chế độ Vòng B1 chỉ đọc (read-only): thao tác ghi Admin/Inventory chưa được mở.'
    )
  }
}

async function fetchAdminJson<T>(path: string): Promise<T | null> {
  try {
    const res = await fetch(`/api/admin${path}`)
    if (!res.ok) return null
    return (await res.json()) as T
  } catch {
    return null
  }
}

export const adminApi = {
  async getStatus(): Promise<AdminStatus> {
    if (!IS_ROUND_A_MOCK) {
      const data = await fetchAdminJson<Record<string, unknown>>('/status')
      if (data && typeof data.lock_state === 'string') {
        return {
          lock_state: data.lock_state as AdminLockState,
          holder: (data.holder as AdminStatus['holder']) ?? null,
          detail: String(data.detail ?? ''),
          updated_at: String(data.updated_at ?? new Date().toISOString()),
          is_mock: false,
        }
      }
      if (data && typeof data.status === 'string') {
        const exclusive = data.chat_live_exclusive === true
        const ocUp = data.opencode_serve_up === true
        const strataUp = data.strata_up === true
        const ppcRunning = data.ppc_running === true
        if (ppcRunning || data.status === 'busy') {
          return {
            lock_state: 'busy',
            holder: 'ppc',
            detail: 'Đang có tác vụ PPC/Inference chạy trên máy chủ',
            updated_at: new Date().toISOString(),
            is_mock: false,
          }
        }
        if (exclusive && ocUp && strataUp && data.status === 'idle') {
          return {
            lock_state: 'idle',
            holder: 'chat',
            detail:
              'Mode Chat Live độc quyền (:8443 → :4096, parallel=1; PPC & chat cũ tạm HOLD)',
            updated_at: new Date().toISOString(),
            is_mock: false,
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
        }
      }
      return {
        lock_state: 'unknown',
        holder: null,
        detail:
          'Endpoint /api/admin/status chưa khả dụng (khóa gửi chat live fail-closed)',
        updated_at: new Date().toISOString(),
        is_mock: false,
      }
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
        credentials: credData?.credentials ?? [],
      }
    }
    return {
      groups: structuredClone(store.groups),
      systems: structuredClone(store.systems),
      credentials: structuredClone(store.credentials),
    }
  },

  async createGroup(input: {
    name: string
    environment: 'Lab' | 'Staging'
    description: string
  }): Promise<InventoryGroup> {
    assertMockWriteAllowed()
    const group: InventoryGroup = {
      id: `grp_${Date.now().toString(36)}`,
      name: input.name.trim(),
      environment: input.environment,
      description: input.description.trim(),
      created_at: Date.now(),
    }
    store.groups.push(group)
    return structuredClone(group)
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
  }): Promise<InventorySystem> {
    assertMockWriteAllowed()
    const sys: InventorySystem = {
      id: `sys_${Date.now().toString(36)}`,
      group_id: input.group_id,
      display_name: input.display_name.trim(),
      hostname: input.hostname.trim(),
      os_type: input.os_type.trim(),
      notes: input.notes.trim(),
      tags: input.tags,
      enabled: true,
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
    assertMockWriteAllowed()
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
    assertMockWriteAllowed()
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

  async createCredential(input: {
    label: string
    username: string
    secret_type: 'password' | 'private_key' | 'token'
    secret_value: string
  }): Promise<InventoryCredential> {
    assertMockWriteAllowed()
    void input.secret_value
    const now = Date.now()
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
        workspace_files?: string[]
        ppc_state?: Record<string, unknown>
      }>('/harness')
      if (!data) return null
      return {
        harness_files_count: data.files?.length ?? 0,
        files: data.files ?? [],
        workspace_files: data.workspace_files ?? [],
        library_index: data.library_index ?? '',
        ppc_state: {
          mode:
            (data.ppc_state?.mode as 'SEQ' | 'AGG' | 'IDLE') ?? 'IDLE',
          active_job:
            typeof data.ppc_state?.active_job === 'string'
              ? data.ppc_state.active_job
              : null,
          selector_strategy: String(
            data.ppc_state?.selector_strategy ?? 'native-harness2'
          ),
          last_run_at: String(data.ppc_state?.last_run_at ?? ''),
          note: 'Dữ liệu chỉ đọc từ /api/admin/harness (Vòng B1).',
        },
        experiences: [],
        is_mock: false,
      }
    }
    return structuredClone(store.harness)
  },

  async listTrajectories(): Promise<TrajectoryRecord[]> {
    if (!IS_ROUND_A_MOCK) {
      const data = await fetchAdminJson<{
        sessions?: Array<{
          id?: string
          title?: string
          created_at?: number
        }>
      }>('/sessions')
      if (!data?.sessions) return []
      return data.sessions.map((s) => ({
        id: String(s.id ?? ''),
        session_id: String(s.id ?? ''),
        title: String(s.title ?? s.id ?? 'Phiên thực thi'),
        target: 'Native session (:18000)',
        status: 'completed' as const,
        created_at: s.created_at
          ? new Date(s.created_at * 1000).toISOString()
          : new Date().toISOString(),
        tokens: {
          input: null,
          cache_read: null,
          output: null,
          reasoning: null,
        },
        commands: [],
        raw_json: s as unknown as Record<string, unknown>,
      }))
    }
    return structuredClone(store.trajectories)
  },
}
