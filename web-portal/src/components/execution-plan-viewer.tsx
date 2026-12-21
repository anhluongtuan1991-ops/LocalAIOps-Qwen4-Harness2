import { useMemo, useState } from 'react'
import { AlertTriangle, ArrowRight, CheckCircle2, Cpu, Database, GitCompare } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import {
  parseExecutionPlan,
  type ParsedExecutionPlan,
  type PlanOperatorNode,
} from '@/lib/showplan-parser'

function formatCost(val: number | null): string {
  if (val === null) return '—'
  return val < 0.01 ? val.toFixed(4) : val.toFixed(2)
}

function formatRows(val: number | null): string {
  if (val === null) return '—'
  return val.toLocaleString('vi-VN')
}

function PlanTreeNode({
  node,
  depth = 0,
  selectedId,
  onSelect,
}: {
  node: PlanOperatorNode
  depth?: number
  selectedId: string | null
  onSelect: (node: PlanOperatorNode) => void
}) {
  const isSelected = selectedId === node.id
  const highCost = (node.selfCostPct ?? 0) >= 30 || node.isScanOrLookup

  return (
    <div className={depth > 0 ? 'ml-4 border-l border-slate-200 pl-3' : ''}>
      <button
        type='button'
        onClick={() => onSelect(node)}
        className={`my-1.5 w-full rounded-lg border px-3 py-2 text-start transition-colors ${
          isSelected
            ? 'border-slate-900 bg-slate-100'
            : highCost
              ? 'border-amber-200 bg-amber-50/50 hover:bg-amber-50'
              : 'border-slate-200 bg-white hover:bg-slate-50'
        }`}
      >
        <div className='flex flex-wrap items-center justify-between gap-2'>
          <div className='flex min-w-0 items-center gap-2'>
            {highCost ? (
              <AlertTriangle className='size-3.5 shrink-0 text-amber-600' />
            ) : (
              <CheckCircle2 className='size-3.5 shrink-0 text-emerald-600' />
            )}
            <span className='text-xs font-semibold text-slate-900'>
              {node.plainLabel}
            </span>
          </div>
          <div className='flex shrink-0 items-center gap-1.5'>
            {node.selfCostPct !== null && (
              <Badge
                variant='outline'
                className={
                  highCost
                    ? 'border-amber-300 bg-amber-100/70 font-mono text-[10px] text-amber-900'
                    : 'border-slate-200 bg-slate-50 font-mono text-[10px] text-slate-700'
                }
              >
                Self {node.selfCostPct}%
              </Badge>
            )}
            <Badge
              variant='outline'
              className='border-slate-200 bg-white font-mono text-[10px] text-slate-600'
            >
              Cost {formatCost(node.subtreeCost)}
            </Badge>
          </div>
        </div>

        <div className='mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-slate-600'>
          <span>Ước lượng: {formatRows(node.estimateRows)} dòng</span>
          {node.actualRows !== null && (
            <span>Thực tế: {formatRows(node.actualRows)} dòng</span>
          )}
          {node.objectName && (
            <span className='font-mono text-slate-700'>
              Bảng: {node.objectName}
              {node.indexName ? ` (${node.indexName})` : ''}
            </span>
          )}
        </div>
      </button>

      {node.children.map((child) => (
        <PlanTreeNode
          key={child.id}
          node={child}
          depth={depth + 1}
          selectedId={selectedId}
          onSelect={onSelect}
        />
      ))}
    </div>
  )
}

export function ExecutionPlanViewer({
  rawText,
  title = 'Execution Plan',
}: {
  rawText: string
  title?: string
}) {
  const parsed: ParsedExecutionPlan = useMemo(
    () => parseExecutionPlan(rawText),
    [rawText]
  )
  const [selectedNode, setSelectedNode] = useState<PlanOperatorNode | null>(
    null
  )
  const activeNode = selectedNode ?? parsed.root

  if (parsed.parseError || !parsed.root) {
    return (
      <div className='rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700'>
        {parsed.parseError ?? 'Không thể hiển thị sơ đồ Execution Plan.'}
      </div>
    )
  }

  return (
    <div className='space-y-3 text-xs'>
      <div className='grid grid-cols-2 gap-2 sm:grid-cols-4'>
        <div className='rounded-md border border-slate-200 bg-white p-2.5'>
          <div className='text-[11px] text-slate-500'>Động cơ</div>
          <div className='mt-0.5 font-semibold text-slate-900'>
            {parsed.engine === 'sqlserver' ? 'SQL Server XML' : 'PostgreSQL JSON'}
          </div>
        </div>
        <div className='rounded-md border border-slate-200 bg-white p-2.5'>
          <div className='text-[11px] text-slate-500'>Tổng Subtree Cost</div>
          <div className='mt-0.5 font-mono font-semibold text-slate-900'>
            {formatCost(parsed.rootCost)}
          </div>
        </div>
        <div className='rounded-md border border-slate-200 bg-white p-2.5'>
          <div className='text-[11px] text-slate-500'>Ước lượng dòng</div>
          <div className='mt-0.5 font-mono font-semibold text-slate-900'>
            {formatRows(parsed.rootEstimateRows)}
          </div>
        </div>
        <div className='rounded-md border border-slate-200 bg-white p-2.5'>
          <div className='text-[11px] text-slate-500'>Scan / Key Lookup</div>
          <div className='mt-0.5 font-mono font-semibold text-slate-900'>
            {parsed.scanOrLookupCount} / {parsed.operatorCount} bước
          </div>
        </div>
      </div>

      {parsed.statementText && (
        <div className='rounded-md border border-slate-200 bg-white px-3 py-2'>
          <div className='mb-1 text-[11px] font-medium text-slate-500'>
            Truy vấn trong {title}
          </div>
          <pre className='overflow-x-auto font-mono text-[11px] text-slate-800'>
            {parsed.statementText}
          </pre>
        </div>
      )}

      <div className='grid grid-cols-1 gap-3 lg:grid-cols-3'>
        <div className='rounded-lg border border-slate-200 bg-slate-50/70 p-3 lg:col-span-2'>
          <div className='mb-2 flex items-center justify-between text-[11px] font-medium text-slate-600'>
            <span>Luồng xử lý dữ liệu (bấm từng bước để xem chi tiết)</span>
            {!parsed.hasActualMetrics && (
              <span className='text-slate-400'>
                Estimated Plan (chưa có Actual Runtime)
              </span>
            )}
          </div>
          <PlanTreeNode
            node={parsed.root}
            selectedId={activeNode?.id ?? null}
            onSelect={setSelectedNode}
          />
        </div>

        <div className='rounded-lg border border-slate-200 bg-white p-3'>
          <div className='mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-900'>
            <Database className='size-3.5 text-slate-500' />
            <span>Chi tiết toán tử</span>
          </div>
          {activeNode ? (
            <dl className='space-y-1.5 text-[11px]'>
              <div className='flex justify-between gap-2 border-b border-slate-100 pb-1'>
                <dt className='text-slate-500'>PhysicalOp</dt>
                <dd className='font-mono font-medium text-slate-900'>
                  {activeNode.physicalOp}
                </dd>
              </div>
              <div className='flex justify-between gap-2 border-b border-slate-100 pb-1'>
                <dt className='text-slate-500'>LogicalOp</dt>
                <dd className='font-mono text-slate-700'>
                  {activeNode.logicalOp}
                </dd>
              </div>
              <div className='flex justify-between gap-2 border-b border-slate-100 pb-1'>
                <dt className='text-slate-500'>Self Cost</dt>
                <dd className='font-mono text-slate-900'>
                  {formatCost(activeNode.selfCost)} (
                  {activeNode.selfCostPct !== null
                    ? `${activeNode.selfCostPct}%`
                    : '—'}
                  )
                </dd>
              </div>
              <div className='flex justify-between gap-2 border-b border-slate-100 pb-1'>
                <dt className='text-slate-500'>Estimate CPU / IO</dt>
                <dd className='font-mono text-slate-700'>
                  {formatCost(activeNode.estimateCpu)} /{' '}
                  {formatCost(activeNode.estimateIo)}
                </dd>
              </div>
              <div className='flex justify-between gap-2 border-b border-slate-100 pb-1'>
                <dt className='text-slate-500'>Estimate Rows</dt>
                <dd className='font-mono text-slate-900'>
                  {formatRows(activeNode.estimateRows)}
                </dd>
              </div>
              <div className='flex justify-between gap-2 border-b border-slate-100 pb-1'>
                <dt className='text-slate-500'>Actual Rows</dt>
                <dd className='font-mono text-slate-700'>
                  {activeNode.actualRows !== null
                    ? formatRows(activeNode.actualRows)
                    : 'Không có trong XML'}
                </dd>
              </div>
              {activeNode.objectName && (
                <div className='flex justify-between gap-2 border-b border-slate-100 pb-1'>
                  <dt className='text-slate-500'>Object</dt>
                  <dd className='font-mono text-slate-900'>
                    {activeNode.objectName}
                  </dd>
                </div>
              )}
              {activeNode.indexName && (
                <div className='flex justify-between gap-2'>
                  <dt className='text-slate-500'>Index</dt>
                  <dd className='font-mono text-slate-900'>
                    {activeNode.indexName}
                  </dd>
                </div>
              )}
            </dl>
          ) : (
            <span className='text-slate-500'>Chọn một bước để xem.</span>
          )}
        </div>
      </div>
    </div>
  )
}

export function ExecutionPlanCompareView({
  beforeXml,
  afterXml,
  beforeLabel = 'Plan Trước (Before)',
  afterLabel = 'Plan Sau (After)',
}: {
  beforeXml: string
  afterXml: string
  beforeLabel?: string
  afterLabel?: string
}) {
  const before = useMemo(() => parseExecutionPlan(beforeXml), [beforeXml])
  const after = useMemo(() => parseExecutionPlan(afterXml), [afterXml])

  const costDeltaPct =
    before.rootCost !== null &&
    after.rootCost !== null &&
    before.rootCost > 0
      ? Math.round(((after.rootCost - before.rootCost) / before.rootCost) * 1000) /
        10
      : null

  return (
    <div className='space-y-4'>
      <div className='flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3 text-xs'>
        <div className='flex items-center gap-2 font-semibold text-slate-900'>
          <GitCompare className='size-4 text-sky-600' />
          <span>So sánh Execution Plan Before / After</span>
        </div>
        <div className='flex flex-wrap items-center gap-3'>
          <div className='flex items-center gap-1.5 font-mono'>
            <span className='text-slate-500'>Subtree Cost:</span>
            <span className='font-semibold text-amber-700'>
              {formatCost(before.rootCost)}
            </span>
            <ArrowRight className='size-3 text-slate-400' />
            <span className='font-semibold text-emerald-700'>
              {formatCost(after.rootCost)}
            </span>
            {costDeltaPct !== null && (
              <Badge
                variant='outline'
                className={
                  costDeltaPct < 0
                    ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                    : 'border-amber-200 bg-amber-50 text-[10px] text-amber-700'
                }
              >
                {costDeltaPct > 0 ? `+${costDeltaPct}%` : `${costDeltaPct}%`}
              </Badge>
            )}
          </div>
          <div className='flex items-center gap-1.5 font-mono'>
            <Cpu className='size-3.5 text-slate-400' />
            <span className='text-slate-500'>Scan/Lookup:</span>
            <span className='font-semibold text-amber-700'>
              {before.scanOrLookupCount}
            </span>
            <ArrowRight className='size-3 text-slate-400' />
            <span className='font-semibold text-emerald-700'>
              {after.scanOrLookupCount}
            </span>
          </div>
        </div>
      </div>

      <div className='grid grid-cols-1 gap-3'>
        <div className='min-w-0 space-y-2 overflow-hidden rounded-lg border border-amber-200 bg-amber-50/20 p-3'>
          <div className='flex flex-wrap items-center justify-between gap-2'>
            <span className='min-w-0 truncate text-xs font-semibold text-amber-900'>
              {beforeLabel}
            </span>
            <Badge
              variant='outline'
              className='shrink-0 border-amber-200 bg-amber-50 text-[10px] text-amber-800'
            >
              Cost {formatCost(before.rootCost)}
            </Badge>
          </div>
          <ExecutionPlanViewer rawText={beforeXml} title={beforeLabel} />
        </div>

        <div className='min-w-0 space-y-2 overflow-hidden rounded-lg border border-emerald-200 bg-emerald-50/20 p-3'>
          <div className='flex flex-wrap items-center justify-between gap-2'>
            <span className='min-w-0 truncate text-xs font-semibold text-emerald-900'>
              {afterLabel}
            </span>
            <Badge
              variant='outline'
              className='shrink-0 border-emerald-200 bg-emerald-50 text-[10px] text-emerald-800'
            >
              Cost {formatCost(after.rootCost)}
            </Badge>
          </div>
          <ExecutionPlanViewer rawText={afterXml} title={afterLabel} />
        </div>
      </div>
    </div>
  )
}
