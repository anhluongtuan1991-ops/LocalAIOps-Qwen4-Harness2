import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle,
  ArrowLeftRight,
  ArrowRight,
  Cpu,
  Database,
  GitCompare,
  Maximize2,
  Minimize2,
  RotateCcw,
  Search,
  ZoomIn,
  ZoomOut,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  parseExecutionPlan,
  type ParsedStatementPlan,
  type PlanOperatorNode,
} from '@/lib/showplan-parser'

type HighlightMode = 'warnings' | 'self_cost' | 'logical_reads' | 'elapsed'

function formatCost(val: number | null): string {
  if (val === null) return 'Không có dữ liệu'
  return val < 0.01 ? val.toFixed(4) : val.toFixed(2)
}

function formatNum(val: number | null, suffix = ''): string {
  if (val === null) return 'Không có dữ liệu'
  return `${val.toLocaleString('vi-VN')}${suffix}`
}

interface PositionedNode {
  node: PlanOperatorNode
  x: number
  y: number
  depth: number
  parentX: number | null
  parentY: number | null
}

const NODE_W = 224
const NODE_H = 104
const H_GAP = 56
const V_GAP = 24

/**
 * Sắp xếp cây toán tử theo luồng dữ liệu từ trái sang phải:
 * Các toán tử đọc dữ liệu (lá) nằm bên trái -> dữ liệu chảy sang phải tới toán tử gốc.
 */
function layoutFlowTree(root: PlanOperatorNode): {
  nodes: PositionedNode[]
  width: number
  height: number
} {
  let maxDepth = 0
  function measureDepth(n: PlanOperatorNode, d: number) {
    if (d > maxDepth) maxDepth = d
    for (const c of n.children) measureDepth(c, d + 1)
  }
  measureDepth(root, 0)

  let leafRow = 0
  const placed: PositionedNode[] = []

  function place(
    n: PlanOperatorNode,
    depth: number
  ): { x: number; y: number } {
    const col = maxDepth - depth
    const x = 24 + col * (NODE_W + H_GAP)
    let y = 0
    if (n.children.length === 0) {
      y = 24 + leafRow * (NODE_H + V_GAP)
      leafRow += 1
      placed.push({ node: n, x, y, depth, parentX: null, parentY: null })
      return { x, y }
    }

    const childCoords = n.children.map((c) => place(c, depth + 1))
    const minY = Math.min(...childCoords.map((p) => p.y))
    const maxY = Math.max(...childCoords.map((p) => p.y))
    y = Math.round((minY + maxY) / 2)

    placed.push({ node: n, x, y, depth, parentX: null, parentY: null })
    for (const child of n.children) {
      const target = placed.find((p) => p.node.id === child.id)
      if (target) {
        target.parentX = x
        target.parentY = y
      }
    }
    return { x, y }
  }

  place(root, 0)

  const width = Math.max(480, 24 + (maxDepth + 1) * (NODE_W + H_GAP))
  const maxY = Math.max(...placed.map((p) => p.y), 24)
  const height = Math.max(220, maxY + NODE_H + 32)

  return { nodes: placed, width, height }
}

function getHighlightTone(
  node: PlanOperatorNode,
  mode: HighlightMode,
  aiCitedNodeIds?: Set<string>
): { border: string; badge?: string } {
  if (aiCitedNodeIds?.has(node.nodeId)) {
    return {
      border: 'border-indigo-400 bg-indigo-50/60',
      badge: 'AI dẫn chứng',
    }
  }
  if (node.warnings.length > 0) {
    return {
      border: 'border-amber-300 bg-amber-50/60',
      badge: `${node.warnings.length} cảnh báo gốc`,
    }
  }
  if (mode === 'self_cost' && (node.selfCostPct ?? 0) >= 30) {
    return { border: 'border-sky-300 bg-sky-50/50' }
  }
  if (
    mode === 'logical_reads' &&
    node.actualLogicalReads !== null &&
    node.actualLogicalReads > 0
  ) {
    return { border: 'border-sky-300 bg-sky-50/50' }
  }
  if (
    mode === 'elapsed' &&
    node.actualElapsedMs !== null &&
    node.actualElapsedMs > 0
  ) {
    return { border: 'border-sky-300 bg-sky-50/50' }
  }
  return { border: 'border-slate-200 bg-white' }
}

function flattenNodes(root: PlanOperatorNode | null): PlanOperatorNode[] {
  if (!root) return []
  const list: PlanOperatorNode[] = []
  function walk(n: PlanOperatorNode) {
    list.push(n)
    for (const c of n.children) walk(c)
  }
  walk(root)
  return list
}

export function ExecutionPlanViewer({
  rawText,
  title,
  aiCitedNodeIds,
}: {
  rawText: string
  title?: string
  aiCitedNodeIds?: string[]
}) {
  const plan = useMemo(() => parseExecutionPlan(rawText), [rawText])
  const [stmtIdx, setStmtIdx] = useState(0)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [viewMode, setViewMode] = useState<'flow' | 'tree'>('flow')
  const [highlightMode, setHighlightMode] =
    useState<HighlightMode>('warnings')
  const [searchQuery, setSearchQuery] = useState('')
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const [showMinimap, setShowMinimap] = useState(true)
  const dragRef = useRef<{
    active: boolean
    startX: number
    startY: number
    origX: number
    origY: number
  }>({ active: false, startX: 0, startY: 0, origX: 0, origY: 0 })
  const canvasBoxRef = useRef<HTMLDivElement | null>(null)

  const activeStmt: ParsedStatementPlan | null =
    plan.statements[stmtIdx] ?? plan.statements[0] ?? null

  const allNodes = useMemo(
    () => flattenNodes(activeStmt?.root ?? null),
    [activeStmt]
  )

  const citedSet = useMemo(
    () => (aiCitedNodeIds ? new Set(aiCitedNodeIds) : undefined),
    [aiCitedNodeIds]
  )

  useEffect(() => {
    setStmtIdx(0)
    setPan({ x: 0, y: 0 })
    setZoom(1)
  }, [rawText])

  useEffect(() => {
    if (activeStmt?.root) {
      setSelectedId(activeStmt.root.id)
    } else {
      setSelectedId(null)
    }
  }, [activeStmt])

  const selectedNode = useMemo(
    () => allNodes.find((n) => n.id === selectedId) ?? activeStmt?.root ?? null,
    [allNodes, selectedId, activeStmt]
  )

  const flowLayout = useMemo(() => {
    if (!activeStmt?.root) return null
    return layoutFlowTree(activeStmt.root)
  }, [activeStmt])

  const matchedIds = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    if (!q) return new Set<string>()
    return new Set(
      allNodes
        .filter(
          (n) =>
            n.nodeId.toLowerCase().includes(q) ||
            n.physicalOp.toLowerCase().includes(q) ||
            n.plainLabel.toLowerCase().includes(q) ||
            (n.objectName?.toLowerCase().includes(q) ?? false) ||
            (n.indexName?.toLowerCase().includes(q) ?? false)
        )
        .map((n) => n.id)
    )
  }, [allNodes, searchQuery])

  const handleFitView = () => {
    if (!flowLayout || !canvasBoxRef.current) {
      setZoom(1)
      setPan({ x: 0, y: 0 })
      return
    }
    const rect = canvasBoxRef.current.getBoundingClientRect()
    const scaleX = (rect.width - 24) / flowLayout.width
    const scaleY = (rect.height - 24) / flowLayout.height
    const fit = Math.max(0.45, Math.min(1, Math.min(scaleX, scaleY)))
    setZoom(Number(fit.toFixed(2)))
    setPan({ x: 0, y: 0 })
  }

  if (plan.parseError || !activeStmt) {
    return (
      <div className='rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900'>
        <div className='flex items-center gap-2 font-medium'>
          <AlertTriangle className='size-4 text-amber-600' />
          <span>Không thể hiển thị sơ đồ Execution Plan</span>
        </div>
        <p className='mt-1 text-amber-800'>
          {plan.parseError || 'Tệp không chứa thông tin toán tử hợp lệ.'}
        </p>
        <p className='mt-1 text-amber-700'>
          Bạn vẫn có thể xem Raw XML/JSON hoặc tải nguyên tệp gốc để kiểm tra.
        </p>
      </div>
    )
  }

  const metricLabel =
    plan.engine === 'postgresql'
      ? 'PostgreSQL JSON'
      : activeStmt.hasActualMetrics
        ? 'SQL Server Actual Plan'
        : 'SQL Server Estimated Plan'

  return (
    <div className='space-y-3'>
      {/* Statement picker khi có nhiều câu lệnh */}
      {plan.statements.length > 1 && (
        <div className='flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs'>
          <span className='font-medium text-slate-700'>
            Câu lệnh ({plan.statements.length}):
          </span>
          <Select
            value={String(activeStmt.statementIndex)}
            onValueChange={(v) => setStmtIdx(Number(v))}
          >
            <SelectTrigger className='h-7 min-w-[240px] flex-1 border-slate-200 bg-white text-xs'>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {plan.statements.map((st) => (
                <SelectItem
                  key={st.statementIndex}
                  value={String(st.statementIndex)}
                >
                  #{st.statementIndex + 1} · {st.statementType} · Cost{' '}
                  {formatCost(st.rootCost)}
                  {st.statementText
                    ? ` — ${st.statementText.slice(0, 48)}`
                    : ''}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      )}

      {/* Tóm tắt tổng quan */}
      <div className='grid grid-cols-2 gap-2 sm:grid-cols-4'>
        <div className='rounded-lg border border-slate-200 bg-white p-2.5'>
          <div className='text-[11px] text-slate-500'>Nguồn & Loại Plan</div>
          <div className='mt-0.5 text-xs font-semibold text-slate-900'>
            {metricLabel}
          </div>
        </div>
        <div className='rounded-lg border border-slate-200 bg-white p-2.5'>
          <div className='text-[11px] text-slate-500'>
            Chi phí ước lượng (Subtree)
          </div>
          <div className='mt-0.5 font-mono text-xs font-semibold text-slate-900'>
            {formatCost(activeStmt.rootCost)}
          </div>
        </div>
        <div className='rounded-lg border border-slate-200 bg-white p-2.5'>
          <div className='text-[11px] text-slate-500'>Ước lượng dòng gốc</div>
          <div className='mt-0.5 font-mono text-xs font-semibold text-slate-900'>
            {formatNum(activeStmt.rootEstimateRows)}
          </div>
        </div>
        <div className='rounded-lg border border-slate-200 bg-white p-2.5'>
          <div className='text-[11px] text-slate-500'>
            Toán tử / Cảnh báo gốc
          </div>
          <div className='mt-0.5 font-mono text-xs font-semibold text-slate-900'>
            {activeStmt.operatorCount} nút ·{' '}
            <span
              className={
                activeStmt.warningCount > 0
                  ? 'text-amber-700'
                  : 'text-slate-600'
              }
            >
              {activeStmt.warningCount} cảnh báo
            </span>
          </div>
        </div>
      </div>

      {activeStmt.statementText && (
        <div className='rounded-lg border border-slate-200 bg-slate-50 px-3 py-2'>
          <div className='mb-1 text-[11px] font-medium text-slate-500'>
            {title ? `Truy vấn trong ${title}` : 'Câu lệnh SQL'}
          </div>
          <pre className='max-h-20 overflow-x-auto font-mono text-[11px] whitespace-pre-wrap text-slate-800'>
            {activeStmt.statementText}
          </pre>
        </div>
      )}

      {/* Thanh công cụ Flow: tìm kiếm, highlight metric, zoom/fit, minimap, chế độ xem */}
      <div className='flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-2.5 py-2 text-xs'>
        <div className='flex flex-wrap items-center gap-1.5'>
          <div className='relative w-44'>
            <Search className='pointer-events-none absolute top-1/2 left-2 size-3.5 -translate-y-1/2 text-slate-400' />
            <Input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder='Tìm NodeId, bảng, lệnh...'
              className='h-7 bg-white pl-7 text-xs'
            />
          </div>
          <Select
            value={highlightMode}
            onValueChange={(v) => setHighlightMode(v as HighlightMode)}
          >
            <SelectTrigger className='h-7 w-44 bg-white text-xs'>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value='warnings'>Tô màu: Cảnh báo gốc</SelectItem>
              <SelectItem value='self_cost'>Tô màu: Self Cost ≥ 30%</SelectItem>
              <SelectItem value='logical_reads'>
                Tô màu: Logical Reads
              </SelectItem>
              <SelectItem value='elapsed'>Tô màu: Elapsed ms</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div className='flex flex-wrap items-center gap-1'>
          <div className='mr-1 flex items-center rounded border border-slate-200 bg-white p-0.5'>
            <button
              type='button'
              onClick={() => setViewMode('flow')}
              className={`rounded px-2 py-0.5 text-[11px] ${
                viewMode === 'flow'
                  ? 'bg-slate-900 text-white'
                  : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              Sơ đồ luồng
            </button>
            <button
              type='button'
              onClick={() => setViewMode('tree')}
              className={`rounded px-2 py-0.5 text-[11px] ${
                viewMode === 'tree'
                  ? 'bg-slate-900 text-white'
                  : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              Danh sách cây
            </button>
          </div>

          {viewMode === 'flow' && (
            <>
              <Button
                type='button'
                size='icon'
                variant='outline'
                className='size-7 bg-white'
                aria-label='Thu nhỏ sơ đồ'
                onClick={() =>
                  setZoom((z) => Math.max(0.4, Number((z - 0.15).toFixed(2))))
                }
              >
                <ZoomOut className='size-3.5' />
              </Button>
              <span className='w-10 text-center font-mono text-[11px] text-slate-600'>
                {Math.round(zoom * 100)}%
              </span>
              <Button
                type='button'
                size='icon'
                variant='outline'
                className='size-7 bg-white'
                aria-label='Phóng to sơ đồ'
                onClick={() =>
                  setZoom((z) => Math.min(1.6, Number((z + 0.15).toFixed(2))))
                }
              >
                <ZoomIn className='size-3.5' />
              </Button>
              <Button
                type='button'
                size='sm'
                variant='outline'
                className='h-7 bg-white px-2 text-[11px]'
                onClick={handleFitView}
              >
                Vừa khung
              </Button>
              <Button
                type='button'
                size='icon'
                variant='outline'
                className='size-7 bg-white'
                aria-label='Đặt lại góc nhìn'
                onClick={() => {
                  setZoom(1)
                  setPan({ x: 0, y: 0 })
                }}
              >
                <RotateCcw className='size-3.5' />
              </Button>
              <Button
                type='button'
                size='icon'
                variant='outline'
                className='size-7 bg-white'
                aria-label='Bật/tắt minimap'
                onClick={() => setShowMinimap((v) => !v)}
              >
                {showMinimap ? (
                  <Minimize2 className='size-3.5' />
                ) : (
                  <Maximize2 className='size-3.5' />
                )}
              </Button>
            </>
          )}
        </div>
      </div>

      {!activeStmt.root ? (
        <div className='rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600'>
          Câu lệnh này không kèm cây toán tử `&lt;QueryPlan&gt;` (ví dụ câu lệnh
          khai báo biến hoặc điều khiển luồng).
        </div>
      ) : (
        <div className='grid grid-cols-1 gap-3 lg:grid-cols-[1.55fr_1fr]'>
          {/* Canvas sơ đồ luồng hoặc cây */}
          <div className='min-w-0 rounded-lg border border-slate-200 bg-white p-2.5'>
            <div className='mb-2 flex flex-wrap items-center justify-between gap-2 text-[11px] font-medium text-slate-600'>
              <span>
                Luồng dữ liệu (trái → phải · bấm hoặc kéo để xem chi tiết)
              </span>
              {!activeStmt.hasActualMetrics && (
                <Badge
                  variant='outline'
                  className='border-slate-200 bg-slate-50 text-[10px] text-slate-600'
                >
                  Estimated Plan (chưa có Actual Runtime)
                </Badge>
              )}
            </div>

            {viewMode === 'flow' && flowLayout ? (
              <div
                ref={canvasBoxRef}
                onMouseDown={(e) => {
                  if ((e.target as HTMLElement).closest('button')) return
                  dragRef.current = {
                    active: true,
                    startX: e.clientX,
                    startY: e.clientY,
                    origX: pan.x,
                    origY: pan.y,
                  }
                }}
                onMouseMove={(e) => {
                  if (!dragRef.current.active) return
                  setPan({
                    x: dragRef.current.origX + (e.clientX - dragRef.current.startX),
                    y: dragRef.current.origY + (e.clientY - dragRef.current.startY),
                  })
                }}
                onMouseUp={() => {
                  dragRef.current.active = false
                }}
                onMouseLeave={() => {
                  dragRef.current.active = false
                }}
                className='relative h-[380px] w-full cursor-grab overflow-auto rounded-md border border-slate-100 bg-slate-50/70 active:cursor-grabbing'
              >
                <div
                  style={{
                    width: `${flowLayout.width}px`,
                    height: `${flowLayout.height}px`,
                    transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
                    transformOrigin: 'top left',
                  }}
                  className='relative'
                >
                  {/* Đường nối dữ liệu SVG */}
                  <svg
                    width={flowLayout.width}
                    height={flowLayout.height}
                    className='pointer-events-none absolute inset-0'
                  >
                    <defs>
                      <marker
                        id='plan-arrow'
                        markerWidth='8'
                        markerHeight='8'
                        refX='7'
                        refY='4'
                        orient='auto'
                      >
                        <path d='M0,0 L8,4 L0,8 Z' fill='#94a3b8' />
                      </marker>
                    </defs>
                    {flowLayout.nodes
                      .filter(
                        (item) =>
                          item.parentX !== null && item.parentY !== null
                      )
                      .map((item) => {
                        const x1 = item.x + NODE_W
                        const y1 = item.y + NODE_H / 2
                        const x2 = (item.parentX ?? 0) - 4
                        const y2 = (item.parentY ?? 0) + NODE_H / 2
                        const midX = (x1 + x2) / 2
                        const rowVal =
                          item.node.actualRows ?? item.node.estimateRows
                        return (
                          <g key={`edge_${item.node.id}`}>
                            <path
                              d={`M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`}
                              fill='none'
                              stroke='#cbd5e1'
                              strokeWidth='2'
                              markerEnd='url(#plan-arrow)'
                            />
                            {rowVal !== null && (
                              <text
                                x={midX}
                                y={(y1 + y2) / 2 - 5}
                                textAnchor='middle'
                                className='fill-slate-500 font-mono text-[10px]'
                              >
                                {rowVal.toLocaleString('vi-VN')} dòng
                              </text>
                            )}
                          </g>
                        )
                      })}
                  </svg>

                  {/* Các nút toán tử */}
                  {flowLayout.nodes.map(({ node, x, y }) => {
                    const isSelected = selectedNode?.id === node.id
                    const isMatched = matchedIds.has(node.id)
                    const tone = getHighlightTone(node, highlightMode, citedSet)
                    return (
                      <button
                        key={node.id}
                        type='button'
                        onClick={() => setSelectedId(node.id)}
                        style={{
                          left: `${x}px`,
                          top: `${y}px`,
                          width: `${NODE_W}px`,
                          height: `${NODE_H}px`,
                        }}
                        className={`absolute flex flex-col justify-between rounded-lg border p-2 text-start shadow-xs transition-colors ${
                          isSelected
                            ? 'border-slate-900 bg-slate-100 ring-1 ring-slate-900'
                            : isMatched
                              ? 'border-indigo-500 bg-indigo-50 ring-1 ring-indigo-400'
                              : tone.border
                        }`}
                      >
                        <div className='flex items-start justify-between gap-1'>
                          <span className='line-clamp-2 text-[11px] leading-tight font-semibold text-slate-900'>
                            {node.plainLabel}
                          </span>
                          <span className='shrink-0 rounded bg-slate-100 px-1 font-mono text-[10px] text-slate-600'>
                            #{node.nodeId}
                          </span>
                        </div>

                        <div className='space-y-0.5 text-[10px] text-slate-600'>
                          <div className='flex items-center justify-between font-mono'>
                            <span>
                              {node.actualRows !== null
                                ? `Thực: ${node.actualRows.toLocaleString('vi-VN')}`
                                : `Ước: ${formatNum(node.estimateRows)}`}
                            </span>
                            <span>
                              Self:{' '}
                              {node.selfCostPct !== null
                                ? `${node.selfCostPct}%`
                                : '—'}
                            </span>
                          </div>
                          {node.objectName && (
                            <div className='truncate font-mono text-[10px] text-slate-500'>
                              {node.objectName}
                            </div>
                          )}
                        </div>
                      </button>
                    )
                  })}
                </div>

                {/* Minimap */}
                {showMinimap && flowLayout.nodes.length > 0 && (
                  <div className='pointer-events-none sticky right-2 bottom-2 float-right m-2 rounded border border-slate-200 bg-white/95 p-1.5 shadow-xs'>
                    <div className='mb-0.5 text-[9px] font-medium text-slate-400'>
                      Minimap ({flowLayout.nodes.length} nút)
                    </div>
                    <svg
                      width='120'
                      height='64'
                      viewBox={`0 0 ${flowLayout.width} ${flowLayout.height}`}
                      className='block bg-slate-50'
                    >
                      {flowLayout.nodes.map((item) => (
                        <rect
                          key={`mini_${item.node.id}`}
                          x={item.x}
                          y={item.y}
                          width={NODE_W}
                          height={NODE_H}
                          rx='12'
                          fill={
                            selectedNode?.id === item.node.id
                              ? '#0f172a'
                              : item.node.warnings.length > 0
                                ? '#d97706'
                                : '#94a3b8'
                          }
                        />
                      ))}
                    </svg>
                  </div>
                )}
              </div>
            ) : (
              <div className='max-h-[380px] space-y-1.5 overflow-y-auto pr-1'>
                {allNodes.map((node) => {
                  const isSelected = selectedNode?.id === node.id
                  const tone = getHighlightTone(node, highlightMode, citedSet)
                  return (
                    <button
                      key={node.id}
                      type='button'
                      onClick={() => setSelectedId(node.id)}
                      className={`w-full rounded-lg border px-3 py-2 text-start text-xs ${
                        isSelected
                          ? 'border-slate-900 bg-slate-100'
                          : tone.border
                      }`}
                    >
                      <div className='flex items-center justify-between gap-2'>
                        <span className='font-medium text-slate-900'>
                          #{node.nodeId} · {node.plainLabel}
                        </span>
                        <Badge variant='outline' className='font-mono text-[10px]'>
                          Cost {formatCost(node.subtreeCost)}
                        </Badge>
                      </div>
                      {node.objectName && (
                        <div className='mt-0.5 truncate font-mono text-[11px] text-slate-500'>
                          {node.objectName}
                          {node.indexName ? ` (${node.indexName})` : ''}
                        </div>
                      )}
                    </button>
                  )
                })}
              </div>
            )}
          </div>

          {/* Inspector chi tiết toán tử */}
          <div className='rounded-lg border border-slate-200 bg-white p-3'>
            <div className='mb-2 flex items-center justify-between gap-1.5 text-xs font-medium text-slate-700'>
              <span className='flex items-center gap-1.5'>
                <Database className='size-3.5 text-slate-500' />
                <span>Chi tiết toán tử</span>
              </span>
              {selectedNode && (
                <Badge variant='outline' className='font-mono text-[10px]'>
                  Stmt #{selectedNode.statementIndex + 1} · Node #{selectedNode.nodeId}
                </Badge>
              )}
            </div>

            {selectedNode ? (
              <div className='space-y-2 text-xs'>
                <div className='rounded bg-slate-50 px-2 py-1.5 font-medium text-slate-900'>
                  {selectedNode.plainLabel}
                </div>

                {selectedNode.warnings.length > 0 && (
                  <div className='rounded border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-900'>
                    <div className='font-semibold'>Cảnh báo gốc từ Engine:</div>
                    <ul className='mt-1 list-disc pl-4'>
                      {selectedNode.warnings.map((w, i) => (
                        <li key={i}>
                          <span className='font-mono'>{w.kind}</span>: {w.detail}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className='flex items-center justify-between gap-2 border-b border-slate-100 pb-1'>
                  <span className='text-slate-500'>PhysicalOp / LogicalOp</span>
                  <span className='font-mono text-slate-900'>
                    {selectedNode.physicalOp} / {selectedNode.logicalOp}
                  </span>
                </div>
                <div className='flex items-center justify-between gap-2 border-b border-slate-100 pb-1'>
                  <span className='text-slate-500'>
                    Self Cost (Ước lượng)
                  </span>
                  <span className='font-mono text-slate-900'>
                    {formatCost(selectedNode.selfCost)} (
                    {selectedNode.selfCostPct ?? 0}%)
                  </span>
                </div>
                <div className='flex items-center justify-between gap-2 border-b border-slate-100 pb-1'>
                  <span className='text-slate-500'>Estimate Rows</span>
                  <span className='font-mono text-slate-900'>
                    {formatNum(selectedNode.estimateRows)}
                  </span>
                </div>
                <div className='flex items-center justify-between gap-2 border-b border-slate-100 pb-1'>
                  <span className='text-slate-500'>Actual Rows / Exec</span>
                  <span className='font-mono text-slate-900'>
                    {formatNum(selectedNode.actualRows)} /{' '}
                    {formatNum(selectedNode.actualExecutions)}
                  </span>
                </div>
                <div className='flex items-center justify-between gap-2 border-b border-slate-100 pb-1'>
                  <span className='text-slate-500'>
                    Actual Elapsed / CPU
                  </span>
                  <span className='font-mono text-slate-900'>
                    {formatNum(selectedNode.actualElapsedMs, ' ms')} /{' '}
                    {formatNum(selectedNode.actualCpuMs, ' ms')}
                  </span>
                </div>
                <div className='flex items-center justify-between gap-2 border-b border-slate-100 pb-1'>
                  <span className='text-slate-500'>
                    Logical / Physical Reads
                  </span>
                  <span className='font-mono text-slate-900'>
                    {formatNum(selectedNode.actualLogicalReads)} /{' '}
                    {formatNum(selectedNode.actualPhysicalReads)}
                  </span>
                </div>
                <div className='flex items-center justify-between gap-2 border-b border-slate-100 pb-1'>
                  <span className='text-slate-500'>Object</span>
                  <span className='truncate font-mono text-slate-900'>
                    {selectedNode.objectName ?? 'Không có dữ liệu'}
                  </span>
                </div>
                <div className='flex items-center justify-between gap-2'>
                  <span className='text-slate-500'>Index</span>
                  <span className='truncate font-mono text-slate-900'>
                    {selectedNode.indexName ?? 'Không có dữ liệu'}
                  </span>
                </div>

                {selectedNode.predicate && (
                  <div className='rounded border border-slate-100 bg-slate-50 p-2'>
                    <div className='text-[10px] font-medium text-slate-500'>
                      Predicate / Điều kiện lọc:
                    </div>
                    <div className='mt-0.5 font-mono text-[10px] break-all text-slate-700'>
                      {selectedNode.predicate}
                    </div>
                  </div>
                )}

                {selectedNode.perThread.length > 1 && (
                  <div className='rounded border border-slate-100 bg-slate-50 p-2 text-[10px]'>
                    <div className='mb-1 font-medium text-slate-600'>
                      Theo luồng song song ({selectedNode.perThread.length}{' '}
                      threads):
                    </div>
                    <div className='max-h-24 space-y-0.5 overflow-y-auto font-mono'>
                      {selectedNode.perThread.map((t) => (
                        <div key={t.thread} className='flex justify-between'>
                          <span>T{t.thread}</span>
                          <span>
                            rows={formatNum(t.actualRows)} · reads=
                            {formatNum(t.actualLogicalReads)}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className='text-xs text-slate-500'>
                Chọn một toán tử để xem chi tiết.
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export interface PlanCandidateOption {
  id: string
  label: string
  rawText: string
}

export function ExecutionPlanCompareView({
  beforeXml,
  afterXml,
  beforeLabel = 'Plan A (Trước)',
  afterLabel = 'Plan B (Sau)',
  availablePlans,
}: {
  beforeXml: string
  afterXml: string
  beforeLabel?: string
  afterLabel?: string
  availablePlans?: PlanCandidateOption[]
}) {
  const [planAId, setPlanAId] = useState<string>(availablePlans?.[0]?.id ?? 'a')
  const [planBId, setPlanBId] = useState<string>(availablePlans?.[1]?.id ?? 'b')
  const [swapped, setSwapped] = useState(false)
  const [compareLayout, setCompareLayout] = useState<'stacked' | 'side-by-side'>(
    'stacked'
  )

  const resolvedA = useMemo(() => {
    if (availablePlans && availablePlans.length > 0) {
      const found = availablePlans.find((p) => p.id === planAId)
      if (found) return found
    }
    return { id: 'a', label: beforeLabel, rawText: beforeXml }
  }, [availablePlans, planAId, beforeLabel, beforeXml])

  const resolvedB = useMemo(() => {
    if (availablePlans && availablePlans.length > 0) {
      const found = availablePlans.find((p) => p.id === planBId)
      if (found) return found
    }
    return { id: 'b', label: afterLabel, rawText: afterXml }
  }, [availablePlans, planBId, afterLabel, afterXml])

  const leftPlan = swapped ? resolvedB : resolvedA
  const rightPlan = swapped ? resolvedA : resolvedB

  const before = useMemo(
    () => parseExecutionPlan(leftPlan.rawText),
    [leftPlan.rawText]
  )
  const after = useMemo(
    () => parseExecutionPlan(rightPlan.rawText),
    [rightPlan.rawText]
  )

  const costDeltaPct =
    before.rootCost !== null &&
    after.rootCost !== null &&
    before.rootCost > 0
      ? Math.round(((after.rootCost - before.rootCost) / before.rootCost) * 1000) /
        10
      : null

  const bothHaveActual = before.hasActualMetrics && after.hasActualMetrics

  return (
    <div className='space-y-4'>
      {/* Chọn 2 plan bất kỳ & đảo chiều A/B */}
      <div className='flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 text-xs'>
        <div className='flex flex-wrap items-center gap-2'>
          {availablePlans && availablePlans.length > 1 ? (
            <>
              <Select value={planAId} onValueChange={setPlanAId}>
                <SelectTrigger className='h-7 w-48 bg-white text-xs'>
                  <SelectValue placeholder='Chọn Plan A' />
                </SelectTrigger>
                <SelectContent>
                  {availablePlans.map((p) => (
                    <SelectItem key={p.id} value={p.id}>
                      {p.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Button
                type='button'
                size='sm'
                variant='outline'
                className='h-7 gap-1 bg-white px-2 text-xs'
                onClick={() => {
                  const prevA = planAId
                  setPlanAId(planBId)
                  setPlanBId(prevA)
                }}
              >
                <ArrowLeftRight className='size-3.5' />
                <span>Đảo A ↔ B</span>
              </Button>
              <Select value={planBId} onValueChange={setPlanBId}>
                <SelectTrigger className='h-7 w-48 bg-white text-xs'>
                  <SelectValue placeholder='Chọn Plan B' />
                </SelectTrigger>
                <SelectContent>
                  {availablePlans.map((p) => (
                    <SelectItem key={p.id} value={p.id}>
                      {p.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </>
          ) : (
            <Button
              type='button'
              size='sm'
              variant='outline'
              className='h-7 gap-1 bg-white px-2 text-xs'
              onClick={() => setSwapped((s) => !s)}
            >
              <ArrowLeftRight className='size-3.5' />
              <span>Đảo A ↔ B</span>
            </Button>
          )}
        </div>

        <div className='hidden items-center rounded border border-slate-200 bg-white p-0.5 xl:flex'>
          <button
            type='button'
            onClick={() => setCompareLayout('stacked')}
            className={`rounded px-2 py-0.5 text-[11px] ${
              compareLayout === 'stacked'
                ? 'bg-slate-900 text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            Xếp dọc
          </button>
          <button
            type='button'
            onClick={() => setCompareLayout('side-by-side')}
            className={`rounded px-2 py-0.5 text-[11px] ${
              compareLayout === 'side-by-side'
                ? 'bg-slate-900 text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            Cạnh nhau
          </button>
        </div>
      </div>

      {/* Thanh tổng hợp Estimated vs Actual */}
      <div className='space-y-1.5 rounded-lg border border-slate-200 bg-slate-50/70 p-3'>
        <div className='flex flex-wrap items-center justify-between gap-2'>
          <div className='flex items-center gap-2 text-xs font-semibold text-slate-900'>
            <GitCompare className='size-4 text-sky-600' />
            <span>So sánh Execution Plan Before / After</span>
          </div>
          <Badge
            variant='outline'
            className={
              bothHaveActual
                ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                : 'border-amber-200 bg-amber-50 text-[10px] text-amber-800'
            }
          >
            {bothHaveActual
              ? 'Có dữ liệu Actual Runtime'
              : 'Chỉ có Estimated Cost (chưa có Actual Runtime)'}
          </Badge>
        </div>

        <div className='flex flex-wrap items-center gap-3 text-xs'>
          <div className='flex items-center gap-1.5'>
            <span className='text-slate-500'>Estimated Subtree Cost:</span>
            <span className='font-mono font-semibold text-slate-800'>
              {formatCost(before.rootCost)}
            </span>
            <ArrowRight className='size-3 text-slate-400' />
            <span className='font-mono font-semibold text-slate-900'>
              {formatCost(after.rootCost)}
            </span>
            {costDeltaPct !== null && (
              <Badge
                variant='outline'
                className={
                  costDeltaPct <= 0
                    ? 'border-emerald-200 bg-emerald-50 font-mono text-[10px] text-emerald-700'
                    : 'border-amber-200 bg-amber-50 font-mono text-[10px] text-amber-700'
                }
              >
                {costDeltaPct > 0 ? `+${costDeltaPct}%` : `${costDeltaPct}%`}
              </Badge>
            )}
          </div>
          <div className='flex items-center gap-1.5'>
            <Cpu className='size-3.5 text-slate-400' />
            <span className='text-slate-500'>Số câu lệnh / Toán tử:</span>
            <span className='font-mono font-semibold text-slate-800'>
              {before.totalStatements}/{before.operatorCount}
            </span>
            <ArrowRight className='size-3 text-slate-400' />
            <span className='font-mono font-semibold text-slate-900'>
              {after.totalStatements}/{after.operatorCount}
            </span>
          </div>
        </div>

        {!bothHaveActual && (
          <p className='text-[11px] text-slate-500'>
            Lưu ý: Estimated Subtree Cost là ước lượng của optimizer, không
            đánh đồng với tốc độ thực thi thực tế khi chưa có Actual Runtime /
            STATISTICS IO &amp; TIME.
          </p>
        )}
      </div>

      {/* 2 Plan độc lập (không ép ghép NodeId) */}
      <div
        className={`grid grid-cols-1 gap-3 ${
          compareLayout === 'side-by-side' ? 'xl:grid-cols-2' : ''
        }`}
      >
        <div className='min-w-0 space-y-2 overflow-hidden rounded-lg border border-slate-200 bg-white p-3'>
          <div className='flex flex-wrap items-center justify-between gap-2'>
            <span className='min-w-0 truncate text-xs font-semibold text-slate-900'>
              {leftPlan.label}
            </span>
            <Badge
              variant='outline'
              className='shrink-0 border-slate-200 bg-slate-50 font-mono text-[10px] text-slate-700'
            >
              Cost {formatCost(before.rootCost)}
            </Badge>
          </div>
          <ExecutionPlanViewer rawText={leftPlan.rawText} title={leftPlan.label} />
        </div>

        <div className='min-w-0 space-y-2 overflow-hidden rounded-lg border border-slate-200 bg-white p-3'>
          <div className='flex flex-wrap items-center justify-between gap-2'>
            <span className='min-w-0 truncate text-xs font-semibold text-slate-900'>
              {rightPlan.label}
            </span>
            <Badge
              variant='outline'
              className='shrink-0 border-slate-200 bg-slate-50 font-mono text-[10px] text-slate-700'
            >
              Cost {formatCost(after.rootCost)}
            </Badge>
          </div>
          <ExecutionPlanViewer
            rawText={rightPlan.rawText}
            title={rightPlan.label}
          />
        </div>
      </div>
    </div>
  )
}
