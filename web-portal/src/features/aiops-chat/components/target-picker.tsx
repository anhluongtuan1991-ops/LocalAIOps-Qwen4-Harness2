import { useMemo, useState } from 'react'
import { AtSign, Check, Server, X } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from '@/components/ui/command'
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from '@/components/ui/popover'
import type { InventoryGroup, InventorySystem } from '@/mocks/admin-fixtures'

export interface SelectedTarget {
  id: string
  label: string
  kind: 'system' | 'group'
}

interface TargetPickerProps {
  groups: InventoryGroup[]
  systems: InventorySystem[]
  selected: SelectedTarget[]
  onChange: (next: SelectedTarget[]) => void
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function TargetPicker({
  groups,
  systems,
  selected,
  onChange,
  open,
  onOpenChange,
}: TargetPickerProps) {
  const [search, setSearch] = useState('')

  const options = useMemo<SelectedTarget[]>(() => {
    const groupOpts: SelectedTarget[] = groups.map((g) => ({
      id: g.id,
      label: `${g.name} (Nhóm ${g.environment})`,
      kind: 'group',
    }))
    const sysOpts: SelectedTarget[] = systems
      .filter((s) => s.enabled)
      .map((s) => ({
        id: s.id,
        label: `${s.display_name} (${s.hostname})`,
        kind: 'system',
      }))
    return [...sysOpts, ...groupOpts]
  }, [groups, systems])

  const toggle = (opt: SelectedTarget) => {
    const exists = selected.some((s) => s.id === opt.id)
    if (exists) {
      onChange(selected.filter((s) => s.id !== opt.id))
    } else {
      onChange([...selected, opt])
    }
  }

  return (
    <div className='flex flex-wrap items-center gap-1.5'>
      <Popover open={open} onOpenChange={onOpenChange}>
        <PopoverTrigger asChild>
          <Button
            type='button'
            variant='ghost'
            size='sm'
            className='h-7 gap-1 px-2 text-xs text-slate-600 hover:bg-slate-100 hover:text-slate-900'
            aria-label='Chọn máy chủ hoặc nhóm mục tiêu'
          >
            <AtSign className='size-3.5' />
            <span>Mục tiêu</span>
          </Button>
        </PopoverTrigger>
        <PopoverContent className='w-80 p-0' align='start'>
          <Command>
            <CommandInput
              placeholder='Tìm máy chủ hoặc nhóm (@)...'
              value={search}
              onValueChange={setSearch}
            />
            <CommandList>
              <CommandEmpty>Không tìm thấy mục tiêu phù hợp.</CommandEmpty>
              <CommandGroup heading='Máy chủ & Nhóm (Mock Lab)'>
                {options.map((opt) => {
                  const isSelected = selected.some((s) => s.id === opt.id)
                  return (
                    <CommandItem
                      key={opt.id}
                      value={opt.label}
                      onSelect={() => toggle(opt)}
                    >
                      <Server className='me-2 size-3.5 text-muted-foreground' />
                      <span className='flex-1 truncate text-xs'>
                        {opt.label}
                      </span>
                      {isSelected && <Check className='size-3.5 text-primary' />}
                    </CommandItem>
                  )
                })}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>

      {selected.map((target) => (
        <Badge
          key={target.id}
          variant='outline'
          className='gap-1 border-slate-200 bg-slate-100 py-0.5 text-xs font-normal text-slate-700'
        >
          <span className='max-w-[200px] truncate'>{target.label}</span>
          <button
            type='button'
            className='rounded-xs hover:bg-muted-foreground/20'
            aria-label={`Bỏ chọn ${target.label}`}
            onClick={() =>
              onChange(selected.filter((item) => item.id !== target.id))
            }
          >
            <X className='size-3' />
          </button>
        </Badge>
      ))}
    </div>
  )
}
