import { AtSign, Check, FolderTree, Server } from 'lucide-react'
import { Button } from '@/components/ui/button'
import type { InventoryGroup, InventorySystem } from '@/mocks/admin-fixtures'

export interface SelectedTarget {
  id: string
  kind: 'system' | 'group'
  displayName: string
  label: string
  searchText: string
}

export function buildTargetOptions(
  groups: InventoryGroup[],
  systems: InventorySystem[]
): SelectedTarget[] {
  const sysOpts: SelectedTarget[] = systems
    .filter((s) => s.enabled)
    .map((s) => ({
      id: s.id,
      kind: 'system',
      displayName: s.display_name,
      label: `${s.display_name} (${s.hostname})`,
      searchText: `${s.display_name} ${s.hostname} ${s.id}`.toLowerCase(),
    }))
  const groupOpts: SelectedTarget[] = groups.map((g) => ({
    id: g.id,
    kind: 'group',
    displayName: g.name,
    label: `${g.name} (Nhóm ${g.environment})`,
    searchText: `${g.name} ${g.environment} ${g.id}`.toLowerCase(),
  }))
  return [...sysOpts, ...groupOpts]
}

interface TargetPickerProps {
  onShortcutClick: () => void
  disabled?: boolean
}

export function TargetPicker({ onShortcutClick, disabled }: TargetPickerProps) {
  return (
    <Button
      type='button'
      variant='ghost'
      size='sm'
      disabled={disabled}
      className='h-7 gap-1 px-2 text-xs text-slate-600 hover:bg-slate-100 hover:text-slate-900'
      aria-label='Chèn @ chọn máy chủ hoặc nhóm mục tiêu'
      onClick={onShortcutClick}
    >
      <AtSign className='size-3.5' />
      <span>Mục tiêu</span>
    </Button>
  )
}

interface InlineMentionPopoverProps {
  open: boolean
  query: string
  options: SelectedTarget[]
  selected: SelectedTarget[]
  activeIndex: number
  onHoverIndex: (idx: number) => void
  onSelect: (opt: SelectedTarget) => void
}

export function InlineMentionPopover({
  open,
  query,
  options,
  selected,
  activeIndex,
  onHoverIndex,
  onSelect,
}: InlineMentionPopoverProps) {
  if (!open) return null

  return (
    <div
      role='listbox'
      aria-label='Danh sách máy chủ và nhóm mục tiêu'
      className='absolute bottom-full left-0 z-50 mb-1.5 w-80 max-w-[calc(100vw-2rem)] overflow-hidden rounded-lg border border-slate-200 bg-white shadow-lg'
    >
      <div className='flex items-center justify-between border-b border-slate-100 bg-slate-50/80 px-3 py-1.5 text-[11px] font-medium text-slate-500'>
        <span>Máy chủ & Nhóm mục tiêu</span>
        {query && (
          <span className='font-mono text-slate-700'>@{query}</span>
        )}
      </div>

      <div className='max-h-56 overflow-y-auto p-1'>
        {options.length === 0 ? (
          <div className='px-3 py-4 text-center text-xs text-slate-500'>
            Không tìm thấy mục tiêu phù hợp.
          </div>
        ) : (
          options.map((opt, idx) => {
            const isSelected = selected.some(
              (s) => s.id === opt.id && s.kind === opt.kind
            )
            const isActive = idx === activeIndex
            return (
              <button
                key={`${opt.kind}:${opt.id}`}
                type='button'
                role='option'
                aria-selected={isActive}
                onMouseDown={(e) => {
                  e.preventDefault()
                  onSelect(opt)
                }}
                onMouseEnter={() => onHoverIndex(idx)}
                className={`flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-start text-xs transition-colors ${
                  isActive
                    ? 'bg-slate-100 text-slate-900'
                    : 'text-slate-700 hover:bg-slate-50'
                }`}
              >
                {opt.kind === 'group' ? (
                  <FolderTree className='size-3.5 shrink-0 text-sky-600' />
                ) : (
                  <Server className='size-3.5 shrink-0 text-slate-400' />
                )}
                <span className='flex-1 truncate'>{opt.label}</span>
                {isSelected && (
                  <Check className='size-3.5 shrink-0 text-emerald-600' />
                )}
              </button>
            )
          })
        )}
      </div>
    </div>
  )
}
