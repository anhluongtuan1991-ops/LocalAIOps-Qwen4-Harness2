import { IS_ROUND_A_MOCK } from './opencode-client'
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

export const adminApi = {
  async getStatus(): Promise<AdminStatus> {
    if (!IS_ROUND_A_MOCK) {
      try {
        const res = await fetch('/api/admin/status')
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        return (await res.json()) as AdminStatus
      } catch {
        return {
          lock_state: 'unknown',
          holder: null,
          detail: 'Chưa có /api/admin/status live (HOLD gửi chat live)',
          updated_at: new Date().toISOString(),
          is_mock: false,
        }
      }
    }
    return { ...store.status }
  },

  async setMockLockState(lockState: AdminLockState): Promise<AdminStatus> {
    store.status = {
      lock_state: lockState,
      holder: lockState === 'busy' ? 'ppc' : null,
      detail:
        lockState === 'busy'
          ? 'Đang có tác vụ PPC/Chat chạy (Mock Busy Lock)'
          : lockState === 'unknown'
            ? 'Không xác định được trạng thái khóa hạ tầng (Mock)'
            : 'Sẵn sàng tiếp nhận phiên mới (Mock Vòng A)',
      updated_at: new Date().toISOString(),
      is_mock: true,
    }
    return { ...store.status }
  },

  async getTelemetry(): Promise<TelemetrySnapshot | null> {
    if (!IS_ROUND_A_MOCK) {
      try {
        const res = await fetch('/api/admin/telemetry')
        if (!res.ok) return null
        return (await res.json()) as TelemetrySnapshot
      } catch {
        return null
      }
    }
    return { ...store.telemetry }
  },

  async listInventory(): Promise<{
    groups: InventoryGroup[]
    systems: InventorySystem[]
    credentials: InventoryCredential[]
  }> {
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
        'group_id' | 'display_name' | 'hostname' | 'os_type' | 'notes' | 'tags' | 'enabled'
      >
    >
  ): Promise<InventorySystem> {
    const idx = store.systems.findIndex((s) => s.id === id)
    if (idx === -1) throw new Error('Không tìm thấy máy chủ.')
    store.systems[idx] = { ...store.systems[idx], ...patch }
    return structuredClone(store.systems[idx])
  },

  async deleteSystem(id: string): Promise<void> {
    store.systems = store.systems.filter((s) => s.id !== id)
  },

  async upsertEndpoint(
    systemId: string,
    input: Omit<
      InventoryEndpoint,
      'id' | 'system_id' | 'last_check_status' | 'last_check_at' | 'last_check_detail'
    > & { id?: string }
  ): Promise<InventoryEndpoint> {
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
      last_check_detail: 'Chưa kiểm tra (Mock Vòng A)',
    }
    sys.endpoints.push(ep)
    return structuredClone(ep)
  },

  async deleteEndpoint(systemId: string, endpointId: string): Promise<void> {
    const sys = store.systems.find((s) => s.id === systemId)
    if (!sys) return
    sys.endpoints = sys.endpoints.filter((e) => e.id !== endpointId)
  },

  async checkEndpointMock(
    systemId: string,
    endpointId: string
  ): Promise<InventoryEndpoint> {
    const sys = store.systems.find((s) => s.id === systemId)
    const ep = sys?.endpoints.find((e) => e.id === endpointId)
    if (!ep) throw new Error('Không tìm thấy điểm kết nối.')
    ep.last_check_status = 'OK'
    ep.last_check_at = Date.now()
    ep.last_check_detail = `Kiểm tra giả lập ${ep.protocol} (${ep.address}:${ep.port}) thành công (Mock Vòng A)`
    return structuredClone(ep)
  },

  async createCredential(input: {
    label: string
    username: string
    secret_type: 'password' | 'private_key' | 'token'
    secret_value: string
  }): Promise<InventoryCredential> {
    // Tuyệt đối không lưu hoặc trả về plaintext secret trong state hiển thị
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

  async getHarnessState(): Promise<HarnessState> {
    return structuredClone(store.harness)
  },

  async listTrajectories(): Promise<TrajectoryRecord[]> {
    return structuredClone(store.trajectories)
  },
}
