export interface PlanOperatorNode {
  id: string
  nodeId: string
  physicalOp: string
  logicalOp: string
  plainLabel: string
  estimateRows: number | null
  actualRows: number | null
  actualExecutions: number | null
  estimateCpu: number | null
  estimateIo: number | null
  subtreeCost: number | null
  selfCost: number | null
  selfCostPct: number | null
  avgRowSize: number | null
  parallel: boolean
  objectName: string | null
  indexName: string | null
  isScanOrLookup: boolean
  children: PlanOperatorNode[]
}

export interface ParsedExecutionPlan {
  engine: 'sqlserver' | 'postgresql'
  statementText: string | null
  rootCost: number | null
  rootEstimateRows: number | null
  operatorCount: number
  scanOrLookupCount: number
  hasActualMetrics: boolean
  root: PlanOperatorNode | null
  parseError: string | null
}

const PLAIN_OP_LABELS: Record<string, string> = {
  'Clustered Index Scan': 'Quét toàn bộ bảng (Clustered Index Scan)',
  'Table Scan': 'Quét toàn bộ bảng (Table Scan)',
  'Index Scan': 'Quét toàn bộ chỉ mục (Index Scan)',
  'Clustered Index Seek': 'Tìm trực tiếp theo khóa chính (Index Seek)',
  'Index Seek': 'Tìm trực tiếp theo chỉ mục (Index Seek)',
  'Key Lookup': 'Đọc bổ sung cột từ bảng gốc (Key Lookup)',
  'RID Lookup': 'Đọc bổ sung dòng theo RID (RID Lookup)',
  Sort: 'Sắp xếp dữ liệu (Sort)',
  'Hash Match': 'Ghép / gom nhóm bằng Hash (Hash Match)',
  'Nested Loops': 'Ghép vòng lặp lồng nhau (Nested Loops)',
  'Merge Join': 'Ghép dữ liệu đã sắp xếp (Merge Join)',
  Filter: 'Lọc điều kiện (Filter)',
  'Compute Scalar': 'Tính toán biểu thức (Compute Scalar)',
  Top: 'Giới hạn số dòng (Top)',
  Parallelism: 'Xử lý song song (Parallelism)',
  'Seq Scan': 'Quét tuần tự toàn bảng (Seq Scan)',
  'Index Only Scan': 'Đọc trực tiếp từ chỉ mục (Index Only Scan)',
}

function toNum(val: string | null | undefined): number | null {
  if (val === null || val === undefined || val === '') return null
  const n = Number(val)
  return Number.isFinite(n) ? n : null
}

function findDirectChildByLocalName(
  el: Element,
  localName: string
): Element | null {
  for (const child of Array.from(el.children)) {
    if (child.localName === localName) return child
  }
  return null
}

function findAllDirectChildrenByLocalName(
  el: Element,
  localName: string
): Element[] {
  return Array.from(el.children).filter((c) => c.localName === localName)
}

function findFirstDescendantByLocalName(
  el: Element,
  localName: string
): Element | null {
  for (const child of Array.from(el.children)) {
    if (child.localName === localName) return child
    const deep = findFirstDescendantByLocalName(child, localName)
    if (deep) return deep
  }
  return null
}

function findChildRelOps(relOpEl: Element): Element[] {
  const result: Element[] = []
  for (const child of Array.from(relOpEl.children)) {
    if (child.localName === 'RelOp') {
      result.push(child)
    } else if (child.localName !== 'RunTimeInformation' && child.localName !== 'OutputList') {
      for (const grand of Array.from(child.children)) {
        if (grand.localName === 'RelOp') {
          result.push(grand)
        } else {
          for (const g2 of Array.from(grand.children)) {
            if (g2.localName === 'RelOp') result.push(g2)
          }
        }
      }
    }
  }
  return result
}

function parseSqlServerRelOp(
  relOpEl: Element,
  rootTotalCost: number | null,
  idxPath: string
): PlanOperatorNode {
  const physicalOp = relOpEl.getAttribute('PhysicalOp') || 'Unknown'
  const logicalOp = relOpEl.getAttribute('LogicalOp') || physicalOp
  const nodeId = relOpEl.getAttribute('NodeId') || idxPath
  const estimateRows = toNum(relOpEl.getAttribute('EstimateRows'))
  const estimateCpu = toNum(relOpEl.getAttribute('EstimateCPU'))
  const estimateIo = toNum(relOpEl.getAttribute('EstimateIO'))
  const subtreeCost = toNum(relOpEl.getAttribute('EstimatedTotalSubtreeCost'))
  const avgRowSize = toNum(relOpEl.getAttribute('AvgRowSize'))
  const parallel = relOpEl.getAttribute('Parallel') === '1'

  let actualRows: number | null = null
  let actualExecutions: number | null = null
  const runtimeInfo = findDirectChildByLocalName(relOpEl, 'RunTimeInformation')
  if (runtimeInfo) {
    const counters = findAllDirectChildrenByLocalName(
      runtimeInfo,
      'RunTimeCountersPerThread'
    )
    if (counters.length > 0) {
      let rowSum = 0
      let execSum = 0
      let hasR = false
      let hasE = false
      for (const c of counters) {
        const r = toNum(c.getAttribute('ActualRows'))
        const e = toNum(c.getAttribute('ActualExecutions'))
        if (r !== null) {
          rowSum += r
          hasR = true
        }
        if (e !== null) {
          execSum += e
          hasE = true
        }
      }
      if (hasR) actualRows = rowSum
      if (hasE) actualExecutions = execSum
    }
  }

  let objectName: string | null = null
  let indexName: string | null = null
  const objEl = findFirstDescendantByLocalName(relOpEl, 'Object')
  if (objEl) {
    const schema = objEl.getAttribute('Schema')?.replace(/^\[|\]$/g, '')
    const table = objEl.getAttribute('Table')?.replace(/^\[|\]$/g, '')
    const idx = objEl.getAttribute('Index')?.replace(/^\[|\]$/g, '')
    if (table) objectName = schema ? `${schema}.${table}` : table
    if (idx) indexName = idx
  }

  const childEls = findChildRelOps(relOpEl)
  const children = childEls.map((child, i) =>
    parseSqlServerRelOp(child, rootTotalCost, `${idxPath}.${i}`)
  )

  const childrenCostSum = children.reduce(
    (sum, c) => sum + (c.subtreeCost ?? 0),
    0
  )
  const selfCost =
    subtreeCost !== null ? Math.max(0, subtreeCost - childrenCostSum) : null
  const selfCostPct =
    selfCost !== null && rootTotalCost !== null && rootTotalCost > 0
      ? Math.min(100, Math.round((selfCost / rootTotalCost) * 1000) / 10)
      : null

  const isScanOrLookup =
    physicalOp.includes('Scan') || physicalOp.includes('Lookup')

  return {
    id: `op_${nodeId}_${idxPath}`,
    nodeId,
    physicalOp,
    logicalOp,
    plainLabel: PLAIN_OP_LABELS[physicalOp] ?? physicalOp,
    estimateRows,
    actualRows,
    actualExecutions,
    estimateCpu,
    estimateIo,
    subtreeCost,
    selfCost,
    selfCostPct,
    avgRowSize,
    parallel,
    objectName,
    indexName,
    isScanOrLookup,
    children,
  }
}

function countStats(node: PlanOperatorNode | null): {
  count: number
  scans: number
  hasActual: boolean
} {
  if (!node) return { count: 0, scans: 0, hasActual: false }
  let count = 1
  let scans = node.isScanOrLookup ? 1 : 0
  let hasActual = node.actualRows !== null
  for (const child of node.children) {
    const sub = countStats(child)
    count += sub.count
    scans += sub.scans
    if (sub.hasActual) hasActual = true
  }
  return { count, scans, hasActual }
}

function parsePgPlanNode(
  raw: Record<string, unknown>,
  rootTotalCost: number | null,
  idxPath: string
): PlanOperatorNode {
  const physicalOp = String(raw['Node Type'] ?? 'Unknown')
  const subtreeCost =
    typeof raw['Total Cost'] === 'number' ? raw['Total Cost'] : null
  const estimateRows =
    typeof raw['Plan Rows'] === 'number' ? raw['Plan Rows'] : null
  const actualRows =
    typeof raw['Actual Rows'] === 'number' ? raw['Actual Rows'] : null
  const actualExecutions =
    typeof raw['Actual Loops'] === 'number' ? raw['Actual Loops'] : null
  const rawChildren = Array.isArray(raw.Plans) ? raw.Plans : []
  const children = rawChildren.map((c, i) =>
    parsePgPlanNode(
      c as Record<string, unknown>,
      rootTotalCost,
      `${idxPath}.${i}`
    )
  )
  const childrenCost = children.reduce(
    (sum, c) => sum + (c.subtreeCost ?? 0),
    0
  )
  const selfCost =
    subtreeCost !== null ? Math.max(0, subtreeCost - childrenCost) : null
  const selfCostPct =
    selfCost !== null && rootTotalCost !== null && rootTotalCost > 0
      ? Math.min(100, Math.round((selfCost / rootTotalCost) * 1000) / 10)
      : null

  return {
    id: `pg_${idxPath}`,
    nodeId: idxPath,
    physicalOp,
    logicalOp: physicalOp,
    plainLabel: PLAIN_OP_LABELS[physicalOp] ?? physicalOp,
    estimateRows,
    actualRows,
    actualExecutions,
    estimateCpu: null,
    estimateIo: null,
    subtreeCost,
    selfCost,
    selfCostPct,
    avgRowSize: typeof raw['Plan Width'] === 'number' ? raw['Plan Width'] : null,
    parallel: Boolean(raw['Parallel Aware']),
    objectName:
      typeof raw['Relation Name'] === 'string' ? raw['Relation Name'] : null,
    indexName:
      typeof raw['Index Name'] === 'string' ? raw['Index Name'] : null,
    isScanOrLookup: physicalOp.includes('Scan'),
    children,
  }
}

export function parseExecutionPlan(rawText: string): ParsedExecutionPlan {
  const trimmed = rawText.trim()
  if (trimmed.startsWith('{') || trimmed.startsWith('[')) {
    try {
      const parsed = JSON.parse(trimmed) as unknown
      const item = Array.isArray(parsed) ? parsed[0] : parsed
      const planRoot =
        item && typeof item === 'object' && 'Plan' in item
          ? ((item as { Plan: Record<string, unknown> }).Plan ?? null)
          : null
      if (planRoot) {
        const rootCost =
          typeof planRoot['Total Cost'] === 'number'
            ? planRoot['Total Cost']
            : null
        const root = parsePgPlanNode(planRoot, rootCost, '0')
        const stats = countStats(root)
        return {
          engine: 'postgresql',
          statementText: null,
          rootCost,
          rootEstimateRows: root.estimateRows,
          operatorCount: stats.count,
          scanOrLookupCount: stats.scans,
          hasActualMetrics: stats.hasActual,
          root,
          parseError: null,
        }
      }
    } catch {
      // fall through
    }
  }

  try {
    const parser = new DOMParser()
    const doc = parser.parseFromString(rawText, 'text/xml')
    const parserError = doc.querySelector('parsererror')
    if (parserError) {
      return {
        engine: 'sqlserver',
        statementText: null,
        rootCost: null,
        rootEstimateRows: null,
        operatorCount: 0,
        scanOrLookupCount: 0,
        hasActualMetrics: false,
        root: null,
        parseError: 'XML Showplan không hợp lệ.',
      }
    }

    const stmtEl = findFirstDescendantByLocalName(
      doc.documentElement,
      'StmtSimple'
    )
    const statementText = stmtEl?.getAttribute('StatementText') ?? null
    const stmtSubtreeCost = toNum(stmtEl?.getAttribute('StatementSubTreeCost'))
    const stmtEstRows = toNum(stmtEl?.getAttribute('StatementEstRows'))

    const queryPlanEl = findFirstDescendantByLocalName(
      doc.documentElement,
      'QueryPlan'
    )
    const rootRelOp = queryPlanEl
      ? findDirectChildByLocalName(queryPlanEl, 'RelOp')
      : findFirstDescendantByLocalName(doc.documentElement, 'RelOp')

    if (!rootRelOp) {
      return {
        engine: 'sqlserver',
        statementText,
        rootCost: stmtSubtreeCost,
        rootEstimateRows: stmtEstRows,
        operatorCount: 0,
        scanOrLookupCount: 0,
        hasActualMetrics: false,
        root: null,
        parseError: 'Không tìm thấy nút toán tử <RelOp> trong Showplan XML.',
      }
    }

    const rootCost =
      stmtSubtreeCost ?? toNum(rootRelOp.getAttribute('EstimatedTotalSubtreeCost'))
    const root = parseSqlServerRelOp(rootRelOp, rootCost, '0')
    const stats = countStats(root)

    return {
      engine: 'sqlserver',
      statementText,
      rootCost,
      rootEstimateRows: stmtEstRows ?? root.estimateRows,
      operatorCount: stats.count,
      scanOrLookupCount: stats.scans,
      hasActualMetrics: stats.hasActual,
      root,
      parseError: null,
    }
  } catch (err) {
    return {
      engine: 'sqlserver',
      statementText: null,
      rootCost: null,
      rootEstimateRows: null,
      operatorCount: 0,
      scanOrLookupCount: 0,
      hasActualMetrics: false,
      root: null,
      parseError: err instanceof Error ? err.message : 'Lỗi phân tích Showplan XML.',
    }
  }
}
