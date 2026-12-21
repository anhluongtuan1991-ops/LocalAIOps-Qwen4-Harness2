import { Fragment, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  FolderPlus,
  KeyRound,
  Lock,
  MoreHorizontal,
  Pencil,
  Plug,
  Plus,
  Search,
  Server,
  ShieldCheck,
  Trash2,
} from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import {
  adminApi,
  AdminApiError,
  hasAdminToken,
  setAdminToken,
} from '@/lib/admin-api'
import { IS_ROUND_A_MOCK } from '@/lib/opencode-client'
import type {
  InventoryCredential,
  InventoryEndpoint,
  InventoryGroup,
  InventorySystem,
} from '@/mocks/admin-fixtures'

const DEFAULT_PORT: Record<InventoryEndpoint['protocol'], number> = {
  SSH: 22,
  'SQL Server': 1433,
  PostgreSQL: 5432,
  HTTP: 80,
  HTTPS: 443,
}

function EndpointStatusBadge({
  status,
}: {
  status: InventoryEndpoint['last_check_status']
}) {
  if (status === 'OK') {
    return (
      <Badge
        variant='outline'
        className='gap-1.5 border-emerald-200 bg-emerald-50 text-[11px] font-medium text-emerald-700'
      >
        <span className='size-1.5 rounded-full bg-emerald-500' />
        <span>OK</span>
      </Badge>
    )
  }
  if (status === 'FAIL') {
    return (
      <Badge
        variant='outline'
        className='gap-1.5 border-rose-200 bg-rose-50 text-[11px] font-medium text-rose-700'
      >
        <span className='size-1.5 rounded-full bg-rose-500' />
        <span>Lỗi</span>
      </Badge>
    )
  }
  return (
    <Badge
      variant='outline'
      className='gap-1.5 border-amber-200 bg-amber-50 text-[11px] font-medium text-amber-700'
    >
      <span className='size-1.5 rounded-full bg-amber-500' />
      <span>Chưa kiểm tra</span>
    </Badge>
  )
}

function SystemStatusBadge({ sys }: { sys: InventorySystem }) {
  const hasFail = sys.endpoints.some((e) => e.last_check_status === 'FAIL')
  const allOk =
    sys.endpoints.length > 0 &&
    sys.endpoints.every((e) => e.last_check_status === 'OK')

  if (hasFail) {
    return (
      <Badge
        variant='outline'
        className='gap-1.5 border-rose-200 bg-rose-50 text-[11px] font-medium text-rose-700'
      >
        <span className='size-1.5 rounded-full bg-rose-500' />
        <span>Lỗi</span>
      </Badge>
    )
  }
  if (allOk) {
    return (
      <Badge
        variant='outline'
        className='gap-1.5 border-emerald-200 bg-emerald-50 text-[11px] font-medium text-emerald-700'
      >
        <span className='size-1.5 rounded-full bg-emerald-500' />
        <span>Sẵn sàng</span>
      </Badge>
    )
  }
  return (
    <Badge
      variant='outline'
      className='gap-1.5 border-amber-200 bg-amber-50 text-[11px] font-medium text-amber-700'
    >
      <span className='size-1.5 rounded-full bg-amber-500' />
      <span>Chưa kiểm tra</span>
    </Badge>
  )
}

export function AiopsInventoryPage() {
  const queryClient = useQueryClient()
  const [search, setSearch] = useState('')
  const [groupFilter, setGroupFilter] = useState<string>('all')
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({
    sys_lab_app_01: true,
  })

  // Dialog states
  const [adminTokenOpen, setAdminTokenOpen] = useState(false)
  const [tokenInput, setTokenInput] = useState('')
  const [tokenPresent, setTokenPresent] = useState(() => hasAdminToken())

  const [groupDialogOpen, setGroupDialogOpen] = useState(false)
  const [editingGroup, setEditingGroup] = useState<InventoryGroup | null>(null)
  const [groupError, setGroupError] = useState<string | null>(null)
  const [groupForm, setGroupForm] = useState({
    name: '',
    environment: 'Lab' as string,
    description: '',
  })

  const [systemDialogOpen, setSystemDialogOpen] = useState(false)
  const [editingSystem, setEditingSystem] = useState<InventorySystem | null>(
    null
  )
  const [systemError, setSystemError] = useState<string | null>(null)
  const [systemForm, setSystemForm] = useState({
    group_id: '',
    display_name: '',
    hostname: '',
    os_type: 'Ubuntu 22.04 LTS',
    notes: '',
    tags: '',
    enabled: false,
  })

  const [endpointDialogOpen, setEndpointDialogOpen] = useState(false)
  const [endpointSystemId, setEndpointSystemId] = useState<string>('')
  const [editingEndpointId, setEditingEndpointId] = useState<string | undefined>(
    undefined
  )
  const [endpointError, setEndpointError] = useState<string | null>(null)
  const [endpointForm, setEndpointForm] = useState<{
    display_name: string
    protocol: InventoryEndpoint['protocol']
    address: string
    port: number
    database_name: string
    default_path: string
    credential_id: string
    enabled: boolean
  }>({
    display_name: '',
    protocol: 'SSH',
    address: '',
    port: 22,
    database_name: '',
    default_path: '',
    credential_id: 'none',
    enabled: false,
  })

  const [credDialogOpen, setCredDialogOpen] = useState(false)
  const [editingCred, setEditingCred] = useState<InventoryCredential | null>(
    null
  )
  const [credError, setCredError] = useState<string | null>(null)
  const [credForm, setCredForm] = useState({
    label: '',
    username: '',
    secret_type: 'password' as 'password' | 'private_key' | 'token',
    secret_value: '',
  })

  const { data, isLoading } = useQuery({
    queryKey: ['admin-inventory'],
    queryFn: () => adminApi.listInventory(),
  })

  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: ['admin-inventory'] })

  const handleMutationError = (
    err: unknown,
    setLocalErr: (msg: string | null) => void
  ) => {
    const msg = err instanceof Error ? err.message : 'Thao tác thất bại'
    setLocalErr(msg)
    toast.error(msg)
    if (err instanceof AdminApiError && err.code === 'admin_auth_required') {
      setAdminTokenOpen(true)
    }
  }

  const saveGroupMut = useMutation({
    mutationFn: () => {
      if (!groupForm.name.trim()) {
        throw new Error('Vui lòng nhập tên nhóm hệ thống.')
      }
      setGroupError(null)
      return adminApi.upsertGroup({
        id: editingGroup?.id,
        name: groupForm.name,
        environment: groupForm.environment,
        description: groupForm.description,
      })
    },
    onSuccess: () => {
      toast.success(
        editingGroup ? 'Đã cập nhật nhóm hệ thống' : 'Đã thêm nhóm hệ thống'
      )
      setGroupDialogOpen(false)
      setEditingGroup(null)
      setGroupForm({ name: '', environment: 'Lab', description: '' })
      void invalidate()
    },
    onError: (e) => handleMutationError(e, setGroupError),
  })

  const deleteGroupMut = useMutation({
    mutationFn: (id: string) => adminApi.deleteGroup(id),
    onSuccess: () => {
      toast.success('Đã xóa nhóm')
      void invalidate()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const saveSystemMut = useMutation({
    mutationFn: () => {
      if (
        !systemForm.group_id ||
        !systemForm.display_name.trim() ||
        !systemForm.hostname.trim()
      ) {
        throw new Error('Vui lòng nhập đầy đủ Nhóm, Tên hiển thị và Hostname.')
      }
      setSystemError(null)
      const tags = systemForm.tags
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean)
      if (editingSystem) {
        return adminApi.updateSystem(editingSystem.id, {
          ...systemForm,
          tags,
        })
      }
      return adminApi.createSystem({ ...systemForm, tags })
    },
    onSuccess: () => {
      toast.success(
        editingSystem ? 'Đã cập nhật máy chủ' : 'Đã thêm máy chủ'
      )
      setSystemDialogOpen(false)
      void invalidate()
    },
    onError: (e) => handleMutationError(e, setSystemError),
  })

  const deleteSystemMut = useMutation({
    mutationFn: (id: string) => adminApi.deleteSystem(id),
    onSuccess: () => {
      toast.success('Đã xóa máy chủ')
      void invalidate()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const saveEndpointMut = useMutation({
    mutationFn: () => {
      if (!endpointForm.display_name.trim() || !endpointForm.address.trim()) {
        throw new Error('Vui lòng nhập Tên kết nối và Địa chỉ.')
      }
      const portNum = Number(endpointForm.port)
      if (!Number.isInteger(portNum) || portNum < 1 || portNum > 65535) {
        throw new Error('Cổng kết nối phải là số nguyên từ 1 đến 65535.')
      }
      setEndpointError(null)
      return adminApi.upsertEndpoint(endpointSystemId, {
        id: editingEndpointId,
        display_name: endpointForm.display_name,
        protocol: endpointForm.protocol,
        address: endpointForm.address,
        port: portNum,
        database_name: endpointForm.database_name,
        default_path: endpointForm.default_path,
        credential_id:
          endpointForm.credential_id === 'none'
            ? null
            : endpointForm.credential_id,
        enabled: endpointForm.enabled,
      })
    },
    onSuccess: () => {
      toast.success('Đã lưu điểm kết nối')
      setEndpointDialogOpen(false)
      void invalidate()
    },
    onError: (e) => handleMutationError(e, setEndpointError),
  })

  const checkEndpointMut = useMutation({
    mutationFn: ({
      systemId,
      endpointId,
    }: {
      systemId: string
      endpointId: string
    }) => adminApi.checkEndpoint(systemId, endpointId),
    onSuccess: (ep) => {
      toast.success(ep.last_check_detail || 'Đã kiểm tra kết nối')
      void invalidate()
    },
    onError: (e) => {
      toast.error(e instanceof Error ? e.message : 'Kiểm tra kết nối thất bại')
      if (e instanceof AdminApiError && e.code === 'admin_auth_required') {
        setAdminTokenOpen(true)
      }
    },
  })

  const deleteEndpointMut = useMutation({
    mutationFn: ({
      systemId,
      endpointId,
    }: {
      systemId: string
      endpointId: string
    }) => adminApi.deleteEndpoint(systemId, endpointId),
    onSuccess: () => {
      toast.success('Đã xóa điểm kết nối')
      void invalidate()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const saveCredMut = useMutation({
    mutationFn: () => {
      if (!credForm.label.trim() || !credForm.username.trim()) {
        throw new Error('Vui lòng nhập Nhãn tài khoản và Tên đăng nhập.')
      }
      if (!editingCred && !credForm.secret_value.trim()) {
        throw new Error('Vui lòng nhập giá trị bí mật khi tạo tài khoản mới.')
      }
      setCredError(null)
      return adminApi.upsertCredential({
        id: editingCred?.id,
        label: credForm.label,
        username: credForm.username,
        secret_type: credForm.secret_type,
        secret_value: credForm.secret_value || undefined,
      })
    },
    onSuccess: () => {
      toast.success('Đã lưu tài khoản (bí mật được che an toàn)')
      setCredDialogOpen(false)
      setEditingCred(null)
      setCredForm({
        label: '',
        username: '',
        secret_type: 'password',
        secret_value: '',
      })
      void invalidate()
    },
    onError: (e) => handleMutationError(e, setCredError),
  })

  const deleteCredMut = useMutation({
    mutationFn: (id: string) => adminApi.deleteCredential(id),
    onSuccess: () => {
      toast.success('Đã xóa tài khoản')
      void invalidate()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const filteredSystems = useMemo(() => {
    const q = search.trim().toLowerCase()
    return (data?.systems ?? []).filter((s) => {
      if (groupFilter !== 'all' && s.group_id !== groupFilter) return false
      if (!q) return true
      return (
        s.display_name.toLowerCase().includes(q) ||
        s.hostname.toLowerCase().includes(q) ||
        s.os_type.toLowerCase().includes(q)
      )
    })
  }, [data?.systems, groupFilter, search])

  const credUsageCount = useMemo(() => {
    const counts = new Map<string, number>()
    for (const sys of data?.systems ?? []) {
      for (const ep of sys.endpoints) {
        if (ep.credential_id) {
          counts.set(ep.credential_id, (counts.get(ep.credential_id) ?? 0) + 1)
        }
      }
    }
    return counts
  }, [data?.systems])

  const toggleExpand = (id: string) => {
    setExpandedIds((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  const openNewGroupDialog = () => {
    setEditingGroup(null)
    setGroupError(null)
    setGroupForm({ name: '', environment: 'Lab', description: '' })
    setGroupDialogOpen(true)
  }

  const openEditGroupDialog = (g: InventoryGroup) => {
    setEditingGroup(g)
    setGroupError(null)
    setGroupForm({
      name: g.name,
      environment: g.environment,
      description: g.description ?? '',
    })
    setGroupDialogOpen(true)
  }

  const openNewSystemSheet = () => {
    setEditingSystem(null)
    setSystemError(null)
    setSystemForm({
      group_id: data?.groups[0]?.id ?? '',
      display_name: '',
      hostname: '',
      os_type: 'Ubuntu 22.04 LTS',
      notes: '',
      tags: 'lab',
      enabled: false,
    })
    setSystemDialogOpen(true)
  }

  const openEditSystemSheet = (sys: InventorySystem) => {
    setEditingSystem(sys)
    setSystemError(null)
    setSystemForm({
      group_id: sys.group_id,
      display_name: sys.display_name,
      hostname: sys.hostname,
      os_type: sys.os_type,
      notes: sys.notes,
      tags: sys.tags.join(', '),
      enabled: sys.enabled,
    })
    setSystemDialogOpen(true)
  }

  const openEndpointSheet = (sys: InventorySystem, ep?: InventoryEndpoint) => {
    setEndpointSystemId(sys.id)
    setEditingEndpointId(ep?.id)
    setEndpointError(null)
    setEndpointForm({
      display_name: ep?.display_name ?? '',
      protocol: ep?.protocol ?? 'SSH',
      address: ep?.address ?? sys.hostname,
      port: ep?.port ?? 22,
      database_name: ep?.database_name ?? '',
      default_path: ep?.default_path ?? '',
      credential_id: ep?.credential_id ?? 'none',
      enabled: ep ? ep.enabled : false,
    })
    setEndpointDialogOpen(true)
  }

  const openNewCredDialog = () => {
    setEditingCred(null)
    setCredError(null)
    setCredForm({
      label: '',
      username: '',
      secret_type: 'password',
      secret_value: '',
    })
    setCredDialogOpen(true)
  }

  const openEditCredDialog = (c: InventoryCredential) => {
    setEditingCred(c)
    setCredError(null)
    setCredForm({
      label: c.label,
      username: c.username,
      secret_type: c.secret_type,
      secret_value: '',
    })
    setCredDialogOpen(true)
  }

  return (
    <>
      <Header fixed className='border-b border-slate-200 bg-white'>
        <div className='flex w-full items-center justify-between gap-2'>
          <h1 className='text-sm font-semibold text-slate-900 sm:text-base'>
            Danh mục Hệ thống
          </h1>
          <div className='flex items-center gap-2'>
            {!IS_ROUND_A_MOCK && (
              <Button
                size='sm'
                variant='outline'
                className={`h-8 gap-1.5 text-xs ${
                  tokenPresent
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                    : 'border-amber-200 bg-amber-50 text-amber-800'
                }`}
                onClick={() => setAdminTokenOpen(true)}
              >
                <Lock className='size-3.5' />
                <span className='hidden sm:inline'>
                  {tokenPresent ? 'Token đã nạp' : 'Admin Token'}
                </span>
              </Button>
            )}
            <Button
              size='sm'
              variant='outline'
              className='h-8 gap-1.5 border-slate-200 text-xs'
              onClick={openNewGroupDialog}
            >
              <FolderPlus className='size-3.5' />
              <span className='hidden sm:inline'>Thêm nhóm</span>
            </Button>
            <Button
              size='sm'
              className='h-8 gap-1.5 bg-blue-600 text-xs text-white hover:bg-blue-700'
              onClick={openNewSystemSheet}
            >
              <Plus className='size-3.5' />
              <span>Thêm máy chủ</span>
            </Button>
          </div>
        </div>
      </Header>

      <Main fluid className='space-y-4 bg-slate-50'>
        <Tabs defaultValue='systems' className='w-full'>
          <TabsList className='h-auto w-fit flex-wrap justify-start'>
            <TabsTrigger value='systems'>
              Máy chủ & Kết nối ({data?.systems.length ?? 0})
            </TabsTrigger>
            <TabsTrigger value='groups'>
              Nhóm ({data?.groups.length ?? 0})
            </TabsTrigger>
            <TabsTrigger value='credentials'>
              Tài khoản dùng chung ({data?.credentials.length ?? 0})
            </TabsTrigger>
          </TabsList>

          <TabsContent value='systems' className='mt-4 space-y-3'>
            <div className='flex flex-col gap-2 sm:flex-row sm:items-center'>
              <div className='relative flex-1'>
                <Search className='absolute start-2.5 top-2.5 size-4 text-slate-400' />
                <Input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder='Tìm theo tên máy chủ, hostname, hệ điều hành...'
                  className='border-slate-200 bg-white ps-8'
                />
              </div>
              <Select value={groupFilter} onValueChange={setGroupFilter}>
                <SelectTrigger className='w-full border-slate-200 bg-white sm:w-56'>
                  <SelectValue placeholder='Lọc theo nhóm' />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value='all'>Tất cả nhóm</SelectItem>
                  {(data?.groups ?? []).map((g) => (
                    <SelectItem key={g.id} value={g.id}>
                      {g.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {isLoading ? (
              <div className='rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500'>
                Đang tải danh mục hệ thống...
              </div>
            ) : filteredSystems.length === 0 ? (
              <div className='rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-500'>
                Không có máy chủ nào phù hợp với bộ lọc.
              </div>
            ) : (
              <div className='overflow-x-auto rounded-lg border border-slate-200 bg-white'>
                <Table>
                  <TableHeader>
                    <TableRow className='bg-slate-50/70 hover:bg-slate-50/70'>
                      <TableHead className='w-10' />
                      <TableHead>Tên máy chủ</TableHead>
                      <TableHead>Hostname</TableHead>
                      <TableHead className='hidden md:table-cell'>
                        Hệ điều hành
                      </TableHead>
                      <TableHead className='hidden sm:table-cell'>
                        Nhóm
                      </TableHead>
                      <TableHead className='text-center'>Kết nối</TableHead>
                      <TableHead>Trạng thái</TableHead>
                      <TableHead className='w-12 text-end' />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {filteredSystems.map((sys) => {
                      const group = data?.groups.find(
                        (g) => g.id === sys.group_id
                      )
                      const isExpanded = !!expandedIds[sys.id]
                      return (
                        <Fragment key={sys.id}>
                          <TableRow className='hover:bg-slate-50/60'>
                            <TableCell>
                              <Button
                                type='button'
                                variant='ghost'
                                size='icon'
                                className='size-7 text-slate-500'
                                aria-label={`Mở rộng kết nối của ${sys.display_name}`}
                                aria-expanded={isExpanded}
                                onClick={() => toggleExpand(sys.id)}
                              >
                                {isExpanded ? (
                                  <ChevronDown className='size-4' />
                                ) : (
                                  <ChevronRight className='size-4' />
                                )}
                              </Button>
                            </TableCell>
                            <TableCell className='font-medium text-slate-900'>
                              <div className='flex items-center gap-2'>
                                <Server className='size-4 shrink-0 text-slate-400' />
                                <span>{sys.display_name}</span>
                              </div>
                            </TableCell>
                            <TableCell className='font-mono text-xs text-slate-600'>
                              {sys.hostname}
                            </TableCell>
                            <TableCell className='hidden text-xs text-slate-600 md:table-cell'>
                              {sys.os_type}
                            </TableCell>
                            <TableCell className='hidden sm:table-cell'>
                              <Badge
                                variant='outline'
                                className='border-slate-200 bg-slate-50 text-xs font-normal text-slate-700'
                              >
                                {group?.name ?? 'Chưa phân nhóm'}
                              </Badge>
                            </TableCell>
                            <TableCell className='text-center font-mono text-xs text-slate-700'>
                              {sys.endpoints.length}
                            </TableCell>
                            <TableCell>
                              <SystemStatusBadge sys={sys} />
                            </TableCell>
                            <TableCell className='text-end'>
                              <DropdownMenu>
                                <DropdownMenuTrigger asChild>
                                  <Button
                                    type='button'
                                    variant='ghost'
                                    size='icon'
                                    className='size-7 text-slate-500'
                                    aria-label={`Tùy chọn ${sys.display_name}`}
                                  >
                                    <MoreHorizontal className='size-4' />
                                  </Button>
                                </DropdownMenuTrigger>
                                <DropdownMenuContent align='end'>
                                  <DropdownMenuItem
                                    onClick={() => openEndpointSheet(sys)}
                                  >
                                    <Plug className='me-2 size-3.5' />
                                    <span>Thêm kết nối</span>
                                  </DropdownMenuItem>
                                  <DropdownMenuItem
                                    onClick={() => openEditSystemSheet(sys)}
                                  >
                                    <Pencil className='me-2 size-3.5' />
                                    <span>Sửa máy chủ</span>
                                  </DropdownMenuItem>
                                  <DropdownMenuItem
                                    className='text-rose-600 focus:text-rose-600'
                                    onClick={() => deleteSystemMut.mutate(sys.id)}
                                  >
                                    <Trash2 className='me-2 size-3.5' />
                                    <span>Xóa máy chủ</span>
                                  </DropdownMenuItem>
                                </DropdownMenuContent>
                              </DropdownMenu>
                            </TableCell>
                          </TableRow>

                          {isExpanded && (
                            <TableRow className='bg-slate-50/70 hover:bg-slate-50/70'>
                              <TableCell colSpan={8} className='p-3'>
                                <div className='space-y-2 ps-4 sm:ps-8'>
                                  <div className='flex items-center justify-between gap-2'>
                                    <span className='text-xs font-medium text-slate-600'>
                                      Điểm kết nối ({sys.endpoints.length})
                                    </span>
                                    <Button
                                      size='sm'
                                      variant='outline'
                                      className='h-7 gap-1 border-slate-200 bg-white text-xs'
                                      onClick={() => openEndpointSheet(sys)}
                                    >
                                      <Plug className='size-3' />
                                      <span>Thêm kết nối</span>
                                    </Button>
                                  </div>

                                  {sys.endpoints.length === 0 ? (
                                    <div className='rounded-md border border-dashed border-slate-200 bg-white p-3 text-xs text-slate-500'>
                                      Chưa có điểm kết nối nào.
                                    </div>
                                  ) : (
                                    <div className='overflow-x-auto rounded-md border border-slate-200 bg-white'>
                                      <Table>
                                        <TableHeader>
                                          <TableRow className='bg-slate-50/60 hover:bg-slate-50/60'>
                                            <TableHead className='text-xs'>
                                              Giao thức
                                            </TableHead>
                                            <TableHead className='text-xs'>
                                              Tên kết nối
                                            </TableHead>
                                            <TableHead className='text-xs'>
                                              Địa chỉ
                                            </TableHead>
                                            <TableHead className='hidden text-xs sm:table-cell'>
                                              Tài khoản
                                            </TableHead>
                                            <TableHead className='text-xs'>
                                              Trạng thái
                                            </TableHead>
                                            <TableHead className='text-end text-xs'>
                                              Thao tác
                                            </TableHead>
                                          </TableRow>
                                        </TableHeader>
                                        <TableBody>
                                          {sys.endpoints.map((ep) => {
                                            const cred = data?.credentials.find(
                                              (c) => c.id === ep.credential_id
                                            )
                                            return (
                                              <TableRow key={ep.id}>
                                                <TableCell>
                                                  <Badge
                                                    variant='outline'
                                                    className='border-slate-200 bg-slate-50 text-[10px] text-slate-700'
                                                  >
                                                    {ep.protocol}
                                                  </Badge>
                                                </TableCell>
                                                <TableCell className='text-xs font-medium text-slate-800'>
                                                  {ep.display_name}
                                                </TableCell>
                                                <TableCell className='font-mono text-xs text-slate-600'>
                                                  {ep.address}:{ep.port}
                                                </TableCell>
                                                <TableCell className='hidden text-xs text-slate-600 sm:table-cell'>
                                                  {cred ? cred.label : 'Không gắn'}
                                                </TableCell>
                                                <TableCell>
                                                  <EndpointStatusBadge
                                                    status={ep.last_check_status}
                                                  />
                                                </TableCell>
                                                <TableCell className='text-end'>
                                                  <div className='inline-flex items-center gap-1'>
                                                    <Button
                                                      size='sm'
                                                      variant='outline'
                                                      className='h-7 border-slate-200 px-2 text-xs'
                                                      onClick={() =>
                                                        checkEndpointMut.mutate({
                                                          systemId: sys.id,
                                                          endpointId: ep.id,
                                                        })
                                                      }
                                                    >
                                                      <CheckCircle2 className='me-1 size-3 text-slate-500' />
                                                      <span>Kiểm tra</span>
                                                    </Button>
                                                    <DropdownMenu>
                                                      <DropdownMenuTrigger asChild>
                                                        <Button
                                                          type='button'
                                                          size='icon'
                                                          variant='ghost'
                                                          className='size-7 text-slate-500'
                                                          aria-label={`Tùy chọn kết nối ${ep.display_name}`}
                                                        >
                                                          <MoreHorizontal className='size-3.5' />
                                                        </Button>
                                                      </DropdownMenuTrigger>
                                                      <DropdownMenuContent align='end'>
                                                        <DropdownMenuItem
                                                          onClick={() =>
                                                            openEndpointSheet(
                                                              sys,
                                                              ep
                                                            )
                                                          }
                                                        >
                                                          <Pencil className='me-2 size-3.5' />
                                                          <span>Sửa kết nối</span>
                                                        </DropdownMenuItem>
                                                        <DropdownMenuItem
                                                          className='text-rose-600 focus:text-rose-600'
                                                          onClick={() =>
                                                            deleteEndpointMut.mutate(
                                                              {
                                                                systemId: sys.id,
                                                                endpointId:
                                                                  ep.id,
                                                              }
                                                            )
                                                          }
                                                        >
                                                          <Trash2 className='me-2 size-3.5' />
                                                          <span>Xóa kết nối</span>
                                                        </DropdownMenuItem>
                                                      </DropdownMenuContent>
                                                    </DropdownMenu>
                                                  </div>
                                                </TableCell>
                                              </TableRow>
                                            )
                                          })}
                                        </TableBody>
                                      </Table>
                                    </div>
                                  )}
                                </div>
                              </TableCell>
                            </TableRow>
                          )}
                        </Fragment>
                      )
                    })}
                  </TableBody>
                </Table>
              </div>
            )}
          </TabsContent>

          <TabsContent value='groups' className='mt-4'>
            <div className='overflow-x-auto rounded-lg border border-slate-200 bg-white'>
              <Table>
                <TableHeader>
                  <TableRow className='bg-slate-50/70 hover:bg-slate-50/70'>
                    <TableHead>Tên nhóm</TableHead>
                    <TableHead>Môi trường</TableHead>
                    <TableHead className='text-center'>Số máy chủ</TableHead>
                    <TableHead className='hidden sm:table-cell'>Mô tả</TableHead>
                    <TableHead className='w-12 text-end' />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {(data?.groups ?? []).map((g) => {
                    const count =
                      data?.systems.filter((s) => s.group_id === g.id).length ??
                      0
                    return (
                      <TableRow key={g.id}>
                        <TableCell className='font-medium text-slate-900'>
                          {g.name}
                        </TableCell>
                        <TableCell>
                          <Badge
                            variant='outline'
                            className='border-slate-200 bg-slate-50 text-xs text-slate-700'
                          >
                            {g.environment}
                          </Badge>
                        </TableCell>
                        <TableCell className='text-center font-mono text-xs'>
                          {count}
                        </TableCell>
                        <TableCell className='hidden text-xs text-slate-500 sm:table-cell'>
                          {g.description || 'Không có mô tả.'}
                        </TableCell>
                        <TableCell className='text-end'>
                          <DropdownMenu>
                            <DropdownMenuTrigger asChild>
                              <Button
                                type='button'
                                size='icon'
                                variant='ghost'
                                className='size-7 text-slate-500'
                                aria-label={`Tùy chọn nhóm ${g.name}`}
                              >
                                <MoreHorizontal className='size-4' />
                              </Button>
                            </DropdownMenuTrigger>
                            <DropdownMenuContent align='end'>
                              <DropdownMenuItem
                                onClick={() => openEditGroupDialog(g)}
                              >
                                <Pencil className='me-2 size-3.5' />
                                <span>Sửa nhóm</span>
                              </DropdownMenuItem>
                              <DropdownMenuItem
                                className='text-rose-600 focus:text-rose-600'
                                onClick={() => deleteGroupMut.mutate(g.id)}
                              >
                                <Trash2 className='me-2 size-3.5' />
                                <span>Xóa nhóm</span>
                              </DropdownMenuItem>
                            </DropdownMenuContent>
                          </DropdownMenu>
                        </TableCell>
                      </TableRow>
                    )
                  })}
                </TableBody>
              </Table>
            </div>
          </TabsContent>

          <TabsContent value='credentials' className='mt-4 space-y-3'>
            <div className='flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-xs'>
              <div className='flex items-center gap-2 text-slate-600'>
                <ShieldCheck className='size-4 text-emerald-600' />
                <span>
                  Bí mật được che hoàn toàn; giao diện không lưu hoặc hiển thị
                  plaintext secret / giá trị giải mã Fernet.
                </span>
              </div>
              <Button
                size='sm'
                className='h-8 gap-1.5 bg-blue-600 text-xs text-white hover:bg-blue-700'
                onClick={openNewCredDialog}
              >
                <KeyRound className='size-3.5' />
                <span>Thêm tài khoản</span>
              </Button>
            </div>

            <div className='overflow-x-auto rounded-lg border border-slate-200 bg-white'>
              <Table>
                <TableHeader>
                  <TableRow className='bg-slate-50/70 hover:bg-slate-50/70'>
                    <TableHead>Nhãn tài khoản</TableHead>
                    <TableHead>Tên đăng nhập</TableHead>
                    <TableHead className='hidden sm:table-cell'>
                      Loại bí mật
                    </TableHead>
                    <TableHead className='hidden md:table-cell'>
                      Key ID
                    </TableHead>
                    <TableHead>Bí mật</TableHead>
                    <TableHead className='text-center'>Đang dùng</TableHead>
                    <TableHead className='w-12 text-end' />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {(data?.credentials ?? []).map((c) => (
                    <TableRow key={c.id}>
                      <TableCell className='font-medium text-slate-900'>
                        {c.label}
                      </TableCell>
                      <TableCell className='font-mono text-xs text-slate-700'>
                        {c.username}
                      </TableCell>
                      <TableCell className='hidden text-xs text-slate-600 sm:table-cell'>
                        {c.secret_type}
                      </TableCell>
                      <TableCell className='hidden font-mono text-xs text-slate-500 md:table-cell'>
                        {c.key_id}
                      </TableCell>
                      <TableCell className='font-mono text-xs text-slate-500'>
                        {c.masked_preview}
                      </TableCell>
                      <TableCell className='text-center'>
                        <Badge
                          variant='outline'
                          className='border-slate-200 bg-slate-50 text-[11px] text-slate-700'
                        >
                          {credUsageCount.get(c.id) ?? 0} kết nối
                        </Badge>
                      </TableCell>
                      <TableCell className='text-end'>
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button
                              type='button'
                              size='icon'
                              variant='ghost'
                              className='size-7 text-slate-500'
                              aria-label={`Tùy chọn tài khoản ${c.label}`}
                            >
                              <MoreHorizontal className='size-4' />
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align='end'>
                            <DropdownMenuItem
                              onClick={() => openEditCredDialog(c)}
                            >
                              <Pencil className='me-2 size-3.5' />
                              <span>Sửa tài khoản</span>
                            </DropdownMenuItem>
                            <DropdownMenuItem
                              className='text-rose-600 focus:text-rose-600'
                              onClick={() => deleteCredMut.mutate(c.id)}
                            >
                              <Trash2 className='me-2 size-3.5' />
                              <span>Xóa tài khoản</span>
                            </DropdownMenuItem>
                          </DropdownMenuContent>
                        </DropdownMenu>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </TabsContent>
        </Tabs>
      </Main>

      {/* Dialog Thêm / Sửa Nhóm */}
      <Dialog open={groupDialogOpen} onOpenChange={setGroupDialogOpen}>
        <DialogContent className='flex max-h-[85vh] flex-col sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>
              {editingGroup ? 'Cập nhật nhóm hệ thống' : 'Thêm nhóm hệ thống'}
            </DialogTitle>
            <DialogDescription>
              Phân nhóm máy chủ theo môi trường vận hành.
            </DialogDescription>
          </DialogHeader>
          <div className='flex-1 space-y-3 overflow-y-auto py-2 pr-1'>
            {groupError && (
              <div className='rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700'>
                {groupError}
              </div>
            )}
            <div className='grid grid-cols-1 gap-3 md:grid-cols-2'>
              <div className='space-y-1.5'>
                <Label htmlFor='grp-name'>Tên nhóm *</Label>
                <Input
                  id='grp-name'
                  value={groupForm.name}
                  onChange={(e) =>
                    setGroupForm((f) => ({ ...f, name: e.target.value }))
                  }
                  placeholder='Ví dụ: Nhóm Lab Kubernetes'
                />
              </div>
              <div className='space-y-1.5'>
                <Label>Môi trường</Label>
                <Select
                  value={groupForm.environment}
                  onValueChange={(v) =>
                    setGroupForm((f) => ({ ...f, environment: v }))
                  }
                >
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value='Lab'>Lab</SelectItem>
                    <SelectItem value='LAB'>LAB</SelectItem>
                    <SelectItem value='Staging'>Staging</SelectItem>
                    <SelectItem value='Local'>Local</SelectItem>
                    <SelectItem value='Production'>Production</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div className='space-y-1.5'>
              <Label htmlFor='grp-desc'>Mô tả</Label>
              <Textarea
                id='grp-desc'
                rows={3}
                value={groupForm.description}
                onChange={(e) =>
                  setGroupForm((f) => ({ ...f, description: e.target.value }))
                }
              />
            </div>
          </div>
          <DialogFooter className='gap-2 sm:gap-2'>
            <Button
              type='button'
              variant='outline'
              disabled={saveGroupMut.isPending}
              onClick={() => setGroupDialogOpen(false)}
            >
              Hủy
            </Button>
            <Button
              type='button'
              disabled={saveGroupMut.isPending}
              onClick={() => saveGroupMut.mutate()}
            >
              {saveGroupMut.isPending ? 'Đang lưu...' : 'Lưu'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Dialog Thêm / Sửa Máy chủ */}
      <Dialog open={systemDialogOpen} onOpenChange={setSystemDialogOpen}>
        <DialogContent className='flex max-h-[85vh] flex-col sm:max-w-xl'>
          <DialogHeader>
            <DialogTitle>
              {editingSystem ? 'Cập nhật máy chủ' : 'Thêm máy chủ'}
            </DialogTitle>
            <DialogDescription>
              Thông tin máy chủ trong danh mục. Mặc định máy chủ mới chưa bật cho
              AI tự động dùng.
            </DialogDescription>
          </DialogHeader>
          <div className='flex-1 space-y-3 overflow-y-auto py-2 pr-1'>
            {systemError && (
              <div className='rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700'>
                {systemError}
              </div>
            )}
            <div className='grid grid-cols-1 gap-3 md:grid-cols-2'>
              <div className='space-y-1.5'>
                <Label>Nhóm trực thuộc *</Label>
                <Select
                  value={systemForm.group_id}
                  onValueChange={(v) =>
                    setSystemForm((f) => ({ ...f, group_id: v }))
                  }
                >
                  <SelectTrigger>
                    <SelectValue placeholder='Chọn nhóm' />
                  </SelectTrigger>
                  <SelectContent>
                    {(data?.groups ?? []).map((g) => (
                      <SelectItem key={g.id} value={g.id}>
                        {g.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='sys-name'>Tên hiển thị *</Label>
                <Input
                  id='sys-name'
                  value={systemForm.display_name}
                  onChange={(e) =>
                    setSystemForm((f) => ({
                      ...f,
                      display_name: e.target.value,
                    }))
                  }
                  placeholder='Lab Linux 02'
                />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='sys-host'>Hostname / Địa chỉ *</Label>
                <Input
                  id='sys-host'
                  value={systemForm.hostname}
                  onChange={(e) =>
                    setSystemForm((f) => ({ ...f, hostname: e.target.value }))
                  }
                  placeholder='127.0.0.1'
                />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='sys-os'>Hệ điều hành</Label>
                <Input
                  id='sys-os'
                  value={systemForm.os_type}
                  onChange={(e) =>
                    setSystemForm((f) => ({ ...f, os_type: e.target.value }))
                  }
                />
              </div>
            </div>
            <div className='space-y-1.5'>
              <Label htmlFor='sys-tags'>Tags (phân cách bởi dấu phẩy)</Label>
              <Input
                id='sys-tags'
                value={systemForm.tags}
                onChange={(e) =>
                  setSystemForm((f) => ({ ...f, tags: e.target.value }))
                }
                placeholder='lab, linux'
              />
            </div>
            <div className='space-y-1.5'>
              <Label htmlFor='sys-notes'>Ghi chú</Label>
              <Textarea
                id='sys-notes'
                rows={2}
                value={systemForm.notes}
                onChange={(e) =>
                  setSystemForm((f) => ({ ...f, notes: e.target.value }))
                }
              />
            </div>
            <div className='flex items-center gap-2 pt-1'>
              <Checkbox
                id='sys-enabled'
                checked={systemForm.enabled}
                onCheckedChange={(checked) =>
                  setSystemForm((f) => ({ ...f, enabled: checked === true }))
                }
              />
              <Label htmlFor='sys-enabled' className='cursor-pointer text-xs'>
                Cho phép AI sử dụng máy chủ này trong danh mục ngữ cảnh
              </Label>
            </div>
          </div>
          <DialogFooter className='gap-2 sm:gap-2'>
            <Button
              type='button'
              variant='outline'
              disabled={saveSystemMut.isPending}
              onClick={() => setSystemDialogOpen(false)}
            >
              Hủy
            </Button>
            <Button
              type='button'
              disabled={saveSystemMut.isPending}
              onClick={() => saveSystemMut.mutate()}
            >
              {saveSystemMut.isPending ? 'Đang lưu...' : 'Lưu'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Dialog Thêm / Sửa Điểm kết nối */}
      <Dialog open={endpointDialogOpen} onOpenChange={setEndpointDialogOpen}>
        <DialogContent className='flex max-h-[85vh] flex-col sm:max-w-xl'>
          <DialogHeader>
            <DialogTitle>
              {editingEndpointId
                ? 'Cập nhật điểm kết nối'
                : 'Thêm điểm kết nối mới'}
            </DialogTitle>
            <DialogDescription>
              Trường nhập liệu điều chỉnh theo giao thức. Mặc định điểm kết nối
              mới chưa bật cho AI.
            </DialogDescription>
          </DialogHeader>
          <div className='flex-1 space-y-3 overflow-y-auto py-2 pr-1'>
            {endpointError && (
              <div className='rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700'>
                {endpointError}
              </div>
            )}
            <div className='grid grid-cols-1 gap-3 md:grid-cols-2'>
              <div className='space-y-1.5'>
                <Label>Giao thức (Protocol)</Label>
                <Select
                  value={endpointForm.protocol}
                  onValueChange={(v) => {
                    const proto = v as InventoryEndpoint['protocol']
                    setEndpointForm((f) => ({
                      ...f,
                      protocol: proto,
                      port: DEFAULT_PORT[proto],
                    }))
                  }}
                >
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value='SSH'>SSH</SelectItem>
                    <SelectItem value='SQL Server'>SQL Server</SelectItem>
                    <SelectItem value='PostgreSQL'>PostgreSQL</SelectItem>
                    <SelectItem value='HTTP'>HTTP</SelectItem>
                    <SelectItem value='HTTPS'>HTTPS</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='ep-name'>Tên kết nối *</Label>
                <Input
                  id='ep-name'
                  value={endpointForm.display_name}
                  onChange={(e) =>
                    setEndpointForm((f) => ({
                      ...f,
                      display_name: e.target.value,
                    }))
                  }
                  placeholder='Ví dụ: SSH Quản trị'
                />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='ep-addr'>Địa chỉ *</Label>
                <Input
                  id='ep-addr'
                  value={endpointForm.address}
                  onChange={(e) =>
                    setEndpointForm((f) => ({ ...f, address: e.target.value }))
                  }
                />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='ep-port'>Cổng *</Label>
                <Input
                  id='ep-port'
                  type='number'
                  value={endpointForm.port}
                  onChange={(e) =>
                    setEndpointForm((f) => ({
                      ...f,
                      port: Number(e.target.value),
                    }))
                  }
                />
              </div>
            </div>

            <div className='grid grid-cols-1 gap-3 md:grid-cols-2'>
              {(endpointForm.protocol === 'SQL Server' ||
                endpointForm.protocol === 'PostgreSQL') && (
                <div className='space-y-1.5'>
                  <Label htmlFor='ep-db'>Tên cơ sở dữ liệu</Label>
                  <Input
                    id='ep-db'
                    value={endpointForm.database_name}
                    onChange={(e) =>
                      setEndpointForm((f) => ({
                        ...f,
                        database_name: e.target.value,
                      }))
                    }
                    placeholder='opslab_pg'
                  />
                </div>
              )}

              {(endpointForm.protocol === 'SSH' ||
                endpointForm.protocol === 'HTTP' ||
                endpointForm.protocol === 'HTTPS') && (
                <div className='space-y-1.5'>
                  <Label htmlFor='ep-path'>
                    {endpointForm.protocol === 'SSH'
                      ? 'Thư mục mặc định'
                      : 'Đường dẫn mặc định'}
                  </Label>
                  <Input
                    id='ep-path'
                    value={endpointForm.default_path}
                    onChange={(e) =>
                      setEndpointForm((f) => ({
                        ...f,
                        default_path: e.target.value,
                      }))
                    }
                    placeholder={
                      endpointForm.protocol === 'SSH' ? '/var/log' : '/health'
                    }
                  />
                </div>
              )}

              <div className='space-y-1.5'>
                <Label>Tài khoản dùng chung</Label>
                <Select
                  value={endpointForm.credential_id}
                  onValueChange={(v) =>
                    setEndpointForm((f) => ({ ...f, credential_id: v }))
                  }
                >
                  <SelectTrigger>
                    <SelectValue placeholder='Chọn tài khoản' />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value='none'>Không gắn tài khoản</SelectItem>
                    {(data?.credentials ?? []).map((c) => (
                      <SelectItem key={c.id} value={c.id}>
                        {c.label} ({c.username})
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>

            <div className='flex items-center gap-2 pt-1'>
              <Checkbox
                id='ep-enabled'
                checked={endpointForm.enabled}
                onCheckedChange={(checked) =>
                  setEndpointForm((f) => ({ ...f, enabled: checked === true }))
                }
              />
              <Label htmlFor='ep-enabled' className='cursor-pointer text-xs'>
                Cho phép AI sử dụng điểm kết nối này
              </Label>
            </div>
          </div>
          <DialogFooter className='gap-2 sm:gap-2'>
            <Button
              type='button'
              variant='outline'
              disabled={saveEndpointMut.isPending}
              onClick={() => setEndpointDialogOpen(false)}
            >
              Hủy
            </Button>
            <Button
              type='button'
              disabled={saveEndpointMut.isPending}
              onClick={() => saveEndpointMut.mutate()}
            >
              {saveEndpointMut.isPending ? 'Đang lưu...' : 'Lưu'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Dialog Thêm / Sửa Tài khoản dùng chung */}
      <Dialog open={credDialogOpen} onOpenChange={setCredDialogOpen}>
        <DialogContent className='flex max-h-[85vh] flex-col sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>
              {editingCred
                ? 'Cập nhật tài khoản dùng chung'
                : 'Thêm tài khoản dùng chung'}
            </DialogTitle>
            <DialogDescription>
              Tài khoản chỉ ghi một chiều (write-only); không hiển thị lại mật
              khẩu, private key hoặc token sau khi lưu.
            </DialogDescription>
          </DialogHeader>
          <div className='flex-1 space-y-3 overflow-y-auto py-2 pr-1'>
            {credError && (
              <div className='rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700'>
                {credError}
              </div>
            )}
            <div className='grid grid-cols-1 gap-3 md:grid-cols-2'>
              <div className='space-y-1.5'>
                <Label htmlFor='cred-label'>Nhãn tài khoản *</Label>
                <Input
                  id='cred-label'
                  value={credForm.label}
                  onChange={(e) =>
                    setCredForm((f) => ({ ...f, label: e.target.value }))
                  }
                  placeholder='SSH Lab Chung'
                />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='cred-user'>Tên đăng nhập *</Label>
                <Input
                  id='cred-user'
                  value={credForm.username}
                  onChange={(e) =>
                    setCredForm((f) => ({ ...f, username: e.target.value }))
                  }
                />
              </div>
            </div>
            <div className='space-y-1.5'>
              <Label>Loại bí mật</Label>
              <Select
                value={credForm.secret_type}
                onValueChange={(v) =>
                  setCredForm((f) => ({
                    ...f,
                    secret_type: v as 'password' | 'private_key' | 'token',
                  }))
                }
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value='password'>Mật khẩu</SelectItem>
                  <SelectItem value='private_key'>Khóa riêng SSH</SelectItem>
                  <SelectItem value='token'>Access Token</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className='space-y-1.5'>
              <Label htmlFor='cred-secret'>
                {editingCred
                  ? 'Giá trị bí mật mới (để trống để giữ bí mật cũ)'
                  : 'Giá trị bí mật * (che hoàn toàn khi lưu)'}
              </Label>
              <Input
                id='cred-secret'
                type='password'
                autoComplete='new-password'
                value={credForm.secret_value}
                placeholder={editingCred ? '•••••••• (giữ nguyên nếu để trống)' : ''}
                onChange={(e) =>
                  setCredForm((f) => ({ ...f, secret_value: e.target.value }))
                }
              />
            </div>
          </div>
          <DialogFooter className='gap-2 sm:gap-2'>
            <Button
              type='button'
              variant='outline'
              disabled={saveCredMut.isPending}
              onClick={() => setCredDialogOpen(false)}
            >
              Hủy
            </Button>
            <Button
              type='button'
              disabled={saveCredMut.isPending}
              onClick={() => saveCredMut.mutate()}
            >
              {saveCredMut.isPending ? 'Đang lưu...' : 'Lưu'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Dialog Admin Token (chỉ lưu trong RAM trình duyệt, xóa khi tải lại trang) */}
      <Dialog open={adminTokenOpen} onOpenChange={setAdminTokenOpen}>
        <DialogContent className='sm:max-w-md'>
          <DialogHeader>
            <DialogTitle>Xác thực quyền ghi Admin Token</DialogTitle>
            <DialogDescription>
              Token chỉ giữ trong bộ nhớ phiên hiện tại (RAM), tự xóa khi làm
              mới trang và không lưu vào trình duyệt.
            </DialogDescription>
          </DialogHeader>
          <div className='space-y-3 py-2'>
            <div className='space-y-1.5'>
              <Label htmlFor='admin-tok-input'>Admin Token</Label>
              <Input
                id='admin-tok-input'
                type='password'
                autoComplete='off'
                value={tokenInput}
                onChange={(e) => setTokenInput(e.target.value)}
                placeholder='Nhập Admin Token của máy chủ...'
              />
            </div>
          </div>
          <DialogFooter className='gap-2 sm:gap-2'>
            {tokenPresent && (
              <Button
                type='button'
                variant='outline'
                onClick={() => {
                  setAdminToken(null)
                  setTokenInput('')
                  setTokenPresent(false)
                  setAdminTokenOpen(false)
                  toast.info('Đã xóa Admin Token khỏi bộ nhớ')
                }}
              >
                Khóa lại
              </Button>
            )}
            <Button
              type='button'
              variant='outline'
              onClick={() => setAdminTokenOpen(false)}
            >
              Hủy
            </Button>
            <Button
              type='button'
              disabled={!tokenInput.trim()}
              onClick={() => {
                setAdminToken(tokenInput)
                setTokenInput('')
                setTokenPresent(hasAdminToken())
                setAdminTokenOpen(false)
                toast.success('Đã nạp Admin Token vào bộ nhớ phiên')
              }}
            >
              Lưu
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
