import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  CheckCircle2,
  FolderPlus,
  KeyRound,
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
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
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
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { adminApi } from '@/lib/admin-api'
import type {
  InventoryEndpoint,
  InventorySystem,
} from '@/mocks/admin-fixtures'

const DEFAULT_PORT: Record<InventoryEndpoint['protocol'], number> = {
  SSH: 22,
  'SQL Server': 1433,
  PostgreSQL: 5432,
  HTTP: 80,
  HTTPS: 443,
}

export function AiopsInventoryPage() {
  const queryClient = useQueryClient()
  const [search, setSearch] = useState('')
  const [groupFilter, setGroupFilter] = useState<string>('all')

  // Sheet states (chỉ mở khi cần, không hiện form thường trực)
  const [groupSheetOpen, setGroupSheetOpen] = useState(false)
  const [groupForm, setGroupForm] = useState({
    name: '',
    environment: 'Lab' as 'Lab' | 'Staging',
    description: '',
  })

  const [systemSheetOpen, setSystemSheetOpen] = useState(false)
  const [editingSystem, setEditingSystem] = useState<InventorySystem | null>(
    null
  )
  const [systemForm, setSystemForm] = useState({
    group_id: '',
    display_name: '',
    hostname: '',
    os_type: 'Ubuntu 22.04 LTS',
    notes: '',
    tags: '',
  })

  const [endpointSheetOpen, setEndpointSheetOpen] = useState(false)
  const [endpointSystemId, setEndpointSystemId] = useState<string>('')
  const [editingEndpointId, setEditingEndpointId] = useState<string | undefined>(
    undefined
  )
  const [endpointForm, setEndpointForm] = useState<{
    display_name: string
    protocol: InventoryEndpoint['protocol']
    address: string
    port: number
    database_name: string
    default_path: string
    credential_id: string
  }>({
    display_name: '',
    protocol: 'SSH',
    address: '',
    port: 22,
    database_name: '',
    default_path: '',
    credential_id: 'none',
  })

  const [credSheetOpen, setCredSheetOpen] = useState(false)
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

  const createGroupMut = useMutation({
    mutationFn: () => adminApi.createGroup(groupForm),
    onSuccess: () => {
      toast.success('Đã thêm nhóm hệ thống (Mock)')
      setGroupSheetOpen(false)
      setGroupForm({ name: '', environment: 'Lab', description: '' })
      void invalidate()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const deleteGroupMut = useMutation({
    mutationFn: (id: string) => adminApi.deleteGroup(id),
    onSuccess: () => {
      toast.success('Đã xóa nhóm (Mock)')
      void invalidate()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const saveSystemMut = useMutation({
    mutationFn: () => {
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
        editingSystem ? 'Đã cập nhật máy chủ (Mock)' : 'Đã thêm máy chủ (Mock)'
      )
      setSystemSheetOpen(false)
      void invalidate()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const deleteSystemMut = useMutation({
    mutationFn: (id: string) => adminApi.deleteSystem(id),
    onSuccess: () => {
      toast.success('Đã xóa máy chủ (Mock)')
      void invalidate()
    },
  })

  const saveEndpointMut = useMutation({
    mutationFn: () =>
      adminApi.upsertEndpoint(endpointSystemId, {
        id: editingEndpointId,
        display_name: endpointForm.display_name,
        protocol: endpointForm.protocol,
        address: endpointForm.address,
        port: Number(endpointForm.port) || DEFAULT_PORT[endpointForm.protocol],
        database_name: endpointForm.database_name,
        default_path: endpointForm.default_path,
        credential_id:
          endpointForm.credential_id === 'none'
            ? null
            : endpointForm.credential_id,
        enabled: true,
      }),
    onSuccess: () => {
      toast.success('Đã lưu điểm kết nối (Mock)')
      setEndpointSheetOpen(false)
      void invalidate()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const checkEndpointMut = useMutation({
    mutationFn: ({
      systemId,
      endpointId,
    }: {
      systemId: string
      endpointId: string
    }) => adminApi.checkEndpointMock(systemId, endpointId),
    onSuccess: (ep) => {
      toast.success(ep.last_check_detail)
      void invalidate()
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
      toast.success('Đã xóa điểm kết nối (Mock)')
      void invalidate()
    },
  })

  const createCredMut = useMutation({
    mutationFn: () => adminApi.createCredential(credForm),
    onSuccess: () => {
      toast.success('Đã tạo tài khoản mã hóa giả lập (không lưu plaintext)')
      setCredSheetOpen(false)
      setCredForm({
        label: '',
        username: '',
        secret_type: 'password',
        secret_value: '',
      })
      void invalidate()
    },
  })

  const deleteCredMut = useMutation({
    mutationFn: (id: string) => adminApi.deleteCredential(id),
    onSuccess: () => {
      toast.success('Đã xóa tài khoản (Mock)')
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

  const openNewSystemSheet = () => {
    setEditingSystem(null)
    setSystemForm({
      group_id: data?.groups[0]?.id ?? '',
      display_name: '',
      hostname: '',
      os_type: 'Ubuntu 22.04 LTS',
      notes: '',
      tags: 'lab',
    })
    setSystemSheetOpen(true)
  }

  const openEditSystemSheet = (sys: InventorySystem) => {
    setEditingSystem(sys)
    setSystemForm({
      group_id: sys.group_id,
      display_name: sys.display_name,
      hostname: sys.hostname,
      os_type: sys.os_type,
      notes: sys.notes,
      tags: sys.tags.join(', '),
    })
    setSystemSheetOpen(true)
  }

  const openEndpointSheet = (sys: InventorySystem, ep?: InventoryEndpoint) => {
    setEndpointSystemId(sys.id)
    setEditingEndpointId(ep?.id)
    setEndpointForm({
      display_name: ep?.display_name ?? '',
      protocol: ep?.protocol ?? 'SSH',
      address: ep?.address ?? sys.hostname,
      port: ep?.port ?? 22,
      database_name: ep?.database_name ?? '',
      default_path: ep?.default_path ?? '',
      credential_id: ep?.credential_id ?? 'none',
    })
    setEndpointSheetOpen(true)
  }

  return (
    <>
      <Header fixed>
        <div className='flex w-full items-center justify-between gap-2'>
          <div className='flex items-center gap-2'>
            <h1 className='text-sm font-semibold sm:text-base'>
              Danh mục Hệ thống
            </h1>
            <Badge variant='secondary' className='text-xs'>
              Mock Vòng A
            </Badge>
          </div>
          <div className='flex items-center gap-2'>
            <Button
              size='sm'
              variant='outline'
              className='h-8 gap-1.5 text-xs'
              onClick={() => setGroupSheetOpen(true)}
            >
              <FolderPlus className='size-3.5' />
              <span className='hidden sm:inline'>Thêm nhóm</span>
            </Button>
            <Button
              size='sm'
              className='h-8 gap-1.5 text-xs'
              onClick={openNewSystemSheet}
            >
              <Plus className='size-3.5' />
              <span>Thêm máy chủ</span>
            </Button>
          </div>
        </div>
      </Header>

      <Main fluid className='space-y-4'>
        <Tabs defaultValue='systems' className='w-full'>
          <TabsList className='h-auto w-full flex-wrap justify-start'>
            <TabsTrigger value='systems'>
              Máy chủ & Kết nối ({data?.systems.length ?? 0})
            </TabsTrigger>
            <TabsTrigger value='groups'>
              Nhóm ({data?.groups.length ?? 0})
            </TabsTrigger>
            <TabsTrigger value='credentials'>
              Tài khoản tái sử dụng ({data?.credentials.length ?? 0})
            </TabsTrigger>
          </TabsList>

          <TabsContent value='systems' className='mt-4 space-y-4'>
            <div className='flex flex-col gap-2 sm:flex-row sm:items-center'>
              <div className='relative flex-1'>
                <Search className='absolute start-2.5 top-2.5 size-4 text-muted-foreground' />
                <Input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder='Tìm theo tên máy chủ, hostname, hệ điều hành...'
                  className='ps-8'
                />
              </div>
              <Select value={groupFilter} onValueChange={setGroupFilter}>
                <SelectTrigger className='w-full sm:w-56'>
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
              <div className='rounded-lg border p-6 text-sm text-muted-foreground'>
                Đang tải danh mục hệ thống...
              </div>
            ) : filteredSystems.length === 0 ? (
              <div className='rounded-lg border p-6 text-center text-sm text-muted-foreground'>
                Không có máy chủ nào phù hợp với bộ lọc.
              </div>
            ) : (
              <div className='grid grid-cols-1 gap-4 xl:grid-cols-2'>
                {filteredSystems.map((sys) => {
                  const group = data?.groups.find((g) => g.id === sys.group_id)
                  return (
                    <Card key={sys.id}>
                      <CardHeader className='pb-3'>
                        <div className='flex flex-wrap items-start justify-between gap-2'>
                          <div className='min-w-0'>
                            <CardTitle className='flex items-center gap-2 text-base'>
                              <Server className='size-4 shrink-0 text-muted-foreground' />
                              <span className='truncate'>
                                {sys.display_name}
                              </span>
                            </CardTitle>
                            <CardDescription className='mt-1 font-mono text-xs'>
                              {sys.hostname} · {sys.os_type}
                            </CardDescription>
                          </div>
                          <div className='flex items-center gap-1'>
                            <Badge variant='outline' className='text-xs'>
                              {group?.name ?? 'Chưa phân nhóm'}
                            </Badge>
                            <Button
                              size='icon'
                              variant='ghost'
                              className='size-7'
                              aria-label={`Sửa ${sys.display_name}`}
                              onClick={() => openEditSystemSheet(sys)}
                            >
                              <Pencil className='size-3.5' />
                            </Button>
                            <Button
                              size='icon'
                              variant='ghost'
                              className='size-7'
                              aria-label={`Xóa ${sys.display_name}`}
                              onClick={() => deleteSystemMut.mutate(sys.id)}
                            >
                              <Trash2 className='size-3.5 text-destructive' />
                            </Button>
                          </div>
                        </div>
                        {sys.notes && (
                          <p className='mt-1 text-xs text-muted-foreground'>
                            {sys.notes}
                          </p>
                        )}
                      </CardHeader>
                      <CardContent className='space-y-2'>
                        <div className='flex items-center justify-between'>
                          <span className='text-xs font-medium text-muted-foreground'>
                            Điểm kết nối ({sys.endpoints.length})
                          </span>
                          <Button
                            size='sm'
                            variant='outline'
                            className='h-7 gap-1 text-xs'
                            onClick={() => openEndpointSheet(sys)}
                          >
                            <Plug className='size-3' />
                            <span>Thêm kết nối</span>
                          </Button>
                        </div>

                        {sys.endpoints.length === 0 ? (
                          <div className='rounded border border-dashed p-3 text-xs text-muted-foreground'>
                            Chưa có điểm kết nối nào.
                          </div>
                        ) : (
                          <div className='space-y-2'>
                            {sys.endpoints.map((ep) => {
                              const cred = data?.credentials.find(
                                (c) => c.id === ep.credential_id
                              )
                              return (
                                <div
                                  key={ep.id}
                                  className='flex flex-wrap items-center justify-between gap-2 rounded-md border bg-muted/20 p-2.5 text-xs'
                                >
                                  <div className='min-w-0 space-y-0.5'>
                                    <div className='flex flex-wrap items-center gap-1.5'>
                                      <Badge
                                        variant='secondary'
                                        className='text-[10px]'
                                      >
                                        {ep.protocol}
                                      </Badge>
                                      <span className='font-medium'>
                                        {ep.display_name}
                                      </span>
                                      <span className='font-mono text-muted-foreground'>
                                        {ep.address}:{ep.port}
                                      </span>
                                    </div>
                                    <div className='flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground'>
                                      <span>
                                        Tài khoản:{' '}
                                        {cred ? cred.label : 'Không gắn'}
                                      </span>
                                      <span>·</span>
                                      <span>
                                        Kiểm tra: {ep.last_check_status}
                                      </span>
                                    </div>
                                  </div>
                                  <div className='flex items-center gap-1'>
                                    <Button
                                      size='sm'
                                      variant='outline'
                                      className='h-7 px-2 text-xs'
                                      onClick={() =>
                                        checkEndpointMut.mutate({
                                          systemId: sys.id,
                                          endpointId: ep.id,
                                        })
                                      }
                                    >
                                      <CheckCircle2 className='me-1 size-3' />
                                      <span>Thử (Mock)</span>
                                    </Button>
                                    <Button
                                      size='icon'
                                      variant='ghost'
                                      className='size-7'
                                      aria-label={`Sửa kết nối ${ep.display_name}`}
                                      onClick={() => openEndpointSheet(sys, ep)}
                                    >
                                      <Pencil className='size-3' />
                                    </Button>
                                    <Button
                                      size='icon'
                                      variant='ghost'
                                      className='size-7'
                                      aria-label={`Xóa kết nối ${ep.display_name}`}
                                      onClick={() =>
                                        deleteEndpointMut.mutate({
                                          systemId: sys.id,
                                          endpointId: ep.id,
                                        })
                                      }
                                    >
                                      <Trash2 className='size-3 text-destructive' />
                                    </Button>
                                  </div>
                                </div>
                              )
                            })}
                          </div>
                        )}
                      </CardContent>
                    </Card>
                  )
                })}
              </div>
            )}
          </TabsContent>

          <TabsContent value='groups' className='mt-4'>
            <div className='grid grid-cols-1 gap-3 md:grid-cols-3'>
              {(data?.groups ?? []).map((g) => {
                const count =
                  data?.systems.filter((s) => s.group_id === g.id).length ?? 0
                return (
                  <Card key={g.id}>
                    <CardHeader className='pb-2'>
                      <div className='flex items-start justify-between gap-2'>
                        <div>
                          <CardTitle className='text-sm'>{g.name}</CardTitle>
                          <CardDescription className='text-xs'>
                            Môi trường: {g.environment} · {count} máy chủ
                          </CardDescription>
                        </div>
                        <Button
                          size='icon'
                          variant='ghost'
                          className='size-7'
                          aria-label={`Xóa nhóm ${g.name}`}
                          onClick={() => deleteGroupMut.mutate(g.id)}
                        >
                          <Trash2 className='size-3.5 text-destructive' />
                        </Button>
                      </div>
                    </CardHeader>
                    <CardContent className='text-xs text-muted-foreground'>
                      {g.description || 'Không có mô tả.'}
                    </CardContent>
                  </Card>
                )
              })}
            </div>
          </TabsContent>

          <TabsContent value='credentials' className='mt-4 space-y-3'>
            <div className='flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-muted/20 px-3 py-2.5 text-xs'>
              <div className='flex items-center gap-2 text-muted-foreground'>
                <ShieldCheck className='size-4 text-emerald-600' />
                <span>
                  Bí mật được che hoàn toàn; giao diện không bao giờ lưu hoặc
                  hiển thị plaintext secret / giá trị giải mã Fernet.
                </span>
              </div>
              <Button
                size='sm'
                className='h-8 gap-1.5 text-xs'
                onClick={() => setCredSheetOpen(true)}
              >
                <KeyRound className='size-3.5' />
                <span>Thêm tài khoản</span>
              </Button>
            </div>

            <div className='grid grid-cols-1 gap-3 md:grid-cols-3'>
              {(data?.credentials ?? []).map((c) => (
                <Card key={c.id}>
                  <CardHeader className='pb-2'>
                    <div className='flex items-start justify-between gap-2'>
                      <div>
                        <CardTitle className='text-sm'>{c.label}</CardTitle>
                        <CardDescription className='font-mono text-xs'>
                          {c.username} · {c.secret_type}
                        </CardDescription>
                      </div>
                      <Button
                        size='icon'
                        variant='ghost'
                        className='size-7'
                        aria-label={`Xóa tài khoản ${c.label}`}
                        onClick={() => deleteCredMut.mutate(c.id)}
                      >
                        <Trash2 className='size-3.5 text-destructive' />
                      </Button>
                    </div>
                  </CardHeader>
                  <CardContent className='space-y-1 text-xs'>
                    <div className='flex justify-between'>
                      <span className='text-muted-foreground'>Key ID:</span>
                      <span className='font-mono'>{c.key_id}</span>
                    </div>
                    <div className='flex justify-between'>
                      <span className='text-muted-foreground'>Bí mật:</span>
                      <span className='font-mono'>{c.masked_preview}</span>
                    </div>
                    <div className='flex justify-between'>
                      <span className='text-muted-foreground'>
                        Đang tái sử dụng:
                      </span>
                      <Badge variant='outline' className='text-[10px]'>
                        {credUsageCount.get(c.id) ?? 0} kết nối
                      </Badge>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          </TabsContent>
        </Tabs>
      </Main>

      {/* Sheet Thêm Nhóm */}
      <Sheet open={groupSheetOpen} onOpenChange={setGroupSheetOpen}>
        <SheetContent>
          <SheetHeader>
            <SheetTitle>Thêm nhóm hệ thống (Mock)</SheetTitle>
            <SheetDescription>
              Phân nhóm máy chủ theo môi trường vận hành Lab.
            </SheetDescription>
          </SheetHeader>
          <div className='space-y-3 py-4'>
            <div className='space-y-1.5'>
              <Label htmlFor='grp-name'>Tên nhóm</Label>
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
                  setGroupForm((f) => ({
                    ...f,
                    environment: v as 'Lab' | 'Staging',
                  }))
                }
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value='Lab'>Lab</SelectItem>
                  <SelectItem value='Staging'>Staging</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className='space-y-1.5'>
              <Label htmlFor='grp-desc'>Mô tả</Label>
              <Textarea
                id='grp-desc'
                value={groupForm.description}
                onChange={(e) =>
                  setGroupForm((f) => ({ ...f, description: e.target.value }))
                }
              />
            </div>
          </div>
          <SheetFooter>
            <Button
              disabled={!groupForm.name.trim()}
              onClick={() => createGroupMut.mutate()}
            >
              Lưu nhóm
            </Button>
          </SheetFooter>
        </SheetContent>
      </Sheet>

      {/* Sheet Thêm / Sửa Máy chủ */}
      <Sheet open={systemSheetOpen} onOpenChange={setSystemSheetOpen}>
        <SheetContent>
          <SheetHeader>
            <SheetTitle>
              {editingSystem ? 'Cập nhật máy chủ (Mock)' : 'Thêm máy chủ (Mock)'}
            </SheetTitle>
            <SheetDescription>
              Thông tin máy chủ trong danh mục kiểm thử Vòng A.
            </SheetDescription>
          </SheetHeader>
          <div className='space-y-3 py-4'>
            <div className='space-y-1.5'>
              <Label>Nhóm trực thuộc</Label>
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
              <Label htmlFor='sys-name'>Tên hiển thị</Label>
              <Input
                id='sys-name'
                value={systemForm.display_name}
                onChange={(e) =>
                  setSystemForm((f) => ({ ...f, display_name: e.target.value }))
                }
                placeholder='Lab Linux 02'
              />
            </div>
            <div className='space-y-1.5'>
              <Label htmlFor='sys-host'>Hostname / Địa chỉ</Label>
              <Input
                id='sys-host'
                value={systemForm.hostname}
                onChange={(e) =>
                  setSystemForm((f) => ({ ...f, hostname: e.target.value }))
                }
                placeholder='lab-app-02.internal'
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
            <div className='space-y-1.5'>
              <Label htmlFor='sys-notes'>Ghi chú</Label>
              <Textarea
                id='sys-notes'
                value={systemForm.notes}
                onChange={(e) =>
                  setSystemForm((f) => ({ ...f, notes: e.target.value }))
                }
              />
            </div>
          </div>
          <SheetFooter>
            <Button
              disabled={
                !systemForm.display_name.trim() ||
                !systemForm.hostname.trim() ||
                !systemForm.group_id
              }
              onClick={() => saveSystemMut.mutate()}
            >
              Lưu máy chủ
            </Button>
          </SheetFooter>
        </SheetContent>
      </Sheet>

      {/* Sheet Form động theo loại Protocol cho Điểm kết nối */}
      <Sheet open={endpointSheetOpen} onOpenChange={setEndpointSheetOpen}>
        <SheetContent>
          <SheetHeader>
            <SheetTitle>
              {editingEndpointId
                ? 'Cập nhật điểm kết nối'
                : 'Thêm điểm kết nối mới'}
            </SheetTitle>
            <SheetDescription>
              Trường nhập liệu tự động điều chỉnh theo giao thức đã chọn.
            </SheetDescription>
          </SheetHeader>
          <div className='space-y-3 py-4'>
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
              <Label htmlFor='ep-name'>Tên kết nối</Label>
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
            <div className='grid grid-cols-3 gap-2'>
              <div className='col-span-2 space-y-1.5'>
                <Label htmlFor='ep-addr'>Địa chỉ</Label>
                <Input
                  id='ep-addr'
                  value={endpointForm.address}
                  onChange={(e) =>
                    setEndpointForm((f) => ({ ...f, address: e.target.value }))
                  }
                />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='ep-port'>Cổng</Label>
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
                  placeholder='aiops_lab'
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
              <Label>Tài khoản tái sử dụng</Label>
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
          <SheetFooter>
            <Button
              disabled={
                !endpointForm.display_name.trim() || !endpointForm.address.trim()
              }
              onClick={() => saveEndpointMut.mutate()}
            >
              Lưu điểm kết nối
            </Button>
          </SheetFooter>
        </SheetContent>
      </Sheet>

      {/* Sheet Thêm Tài khoản */}
      <Sheet open={credSheetOpen} onOpenChange={setCredSheetOpen}>
        <SheetContent>
          <SheetHeader>
            <SheetTitle>Thêm tài khoản tái sử dụng (Mock)</SheetTitle>
            <SheetDescription>
              Giá trị bí mật chỉ dùng để mô phỏng mã hóa, không lưu plaintext.
            </SheetDescription>
          </SheetHeader>
          <div className='space-y-3 py-4'>
            <div className='space-y-1.5'>
              <Label htmlFor='cred-label'>Nhãn tài khoản</Label>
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
              <Label htmlFor='cred-user'>Tên đăng nhập</Label>
              <Input
                id='cred-user'
                value={credForm.username}
                onChange={(e) =>
                  setCredForm((f) => ({ ...f, username: e.target.value }))
                }
              />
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
              <Label htmlFor='cred-secret'>Giá trị bí mật (che khi lưu)</Label>
              <Input
                id='cred-secret'
                type='password'
                value={credForm.secret_value}
                onChange={(e) =>
                  setCredForm((f) => ({ ...f, secret_value: e.target.value }))
                }
              />
            </div>
          </div>
          <SheetFooter>
            <Button
              disabled={!credForm.label.trim() || !credForm.username.trim()}
              onClick={() => createCredMut.mutate()}
            >
              Lưu tài khoản
            </Button>
          </SheetFooter>
        </SheetContent>
      </Sheet>
    </>
  )
}
