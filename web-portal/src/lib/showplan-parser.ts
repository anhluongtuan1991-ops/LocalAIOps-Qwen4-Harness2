export interface PlanThreadCounter {
  thread: number
  actualRows: number | null
  actualExecutions: number | null
  actualCpuMs: number | null
  actualElapsedMs: number | null
  actualLogicalReads: number | null
  actualPhysicalReads: number | null
  actualScans: number | null
}

export interface PlanWarningItem {
  kind: string
  detail: string
}

export interface PlanOperatorNode {
  id: string
  statementIndex: number
  nodeId: string
  physicalOp: string
  logicalOp: string
  plainLabel: string
  estimateRows: number | null
  actualRows: number | null
  actualExecutions: number | null
  estimateCpu: number | null
  estimateIo: number | null
  actualCpuMs: number | null
  actualElapsedMs: number | null
  actualLogicalReads: number | null
  actualPhysicalReads: number | null
  actualScans: number | null
  actualTimeMs: number | null
  sharedHitBlocks: number | null
  sharedReadBlocks: number | null
  subtreeCost: number | null
  selfCost: number | null
  selfCostPct: number | null
  avgRowSize: number | null
  parallel: boolean
  objectName: string | null
  indexName: string | null
  predicate: string | null
  warnings: PlanWarningItem[]
  perThread: PlanThreadCounter[]
  isScanOrLookup: boolean
  children: PlanOperatorNode[]
}

export interface ParsedStatementPlan {
  statementIndex: number
  batchIndex: number
  statementId: string | null
  statementType: string
  statementText: string | null
  rootCost: number | null
  rootEstimateRows: number | null
  cachedPlanSizeKb: number | null
  compileTimeMs: number | null
  compileCpuMs: number | null
  operatorCount: number
  edgeCount: number
  scanOrLookupCount: number
  warningCount: number
  hasActualMetrics: boolean
  warnings: PlanWarningItem[]
  root: PlanOperatorNode | null
}

export interface ParsedExecutionPlan {
  engine: 'sqlserver' | 'postgresql'
  statements: ParsedStatementPlan[]
  totalStatements: number
  statementText: string | null
  rootCost: number | null
  rootEstimateRows: number | null
  operatorCount: number
  scanOrLookupCount: number
  warningCount: number
  hasActualMetrics: boolean
  root: PlanOperatorNode | null
  parseError: string | null
}

const PLAIN_OP_LABELS: Record<string, string> = {
  'Clustered Index Scan': 'Quét chỉ mục cụm (Clustered Index Scan)',
  'Table Scan': 'Quét toàn bảng (Table Scan)',
  'Index Scan': 'Quét chỉ mục (Index Scan)',
  'Clustered Index Seek': 'Tìm theo khóa chính (Clustered Index Seek)',
  'Index Seek': 'Tìm theo chỉ mục (Index Seek)',
  'Key Lookup': 'Đọc thêm cột từ bảng gốc (Key Lookup)',
  'RID Lookup': 'Đọc thêm cột theo RID (RID Lookup)',
  Sort: 'Sắp xếp dữ liệu (Sort)',
  'Hash Match': 'Ghép / gom nhóm Hash (Hash Match)',
  'Nested Loops': 'Ghép vòng lặp lồng nhau (Nested Loops)',
  'Merge Join': 'Ghép dữ liệu đã sắp xếp (Merge Join)',
  'Adaptive Join': 'Ghép thích ứng (Adaptive Join)',
  Filter: 'Lọc điều kiện (Filter)',
  'Compute Scalar': 'Tính toán biểu thức (Compute Scalar)',
  'Stream Aggregate': 'Gom nhóm tuần tự (Stream Aggregate)',
  Top: 'Giới hạn số dòng (Top)',
  Parallelism: 'Xử lý song song (Parallelism)',
  'Table Spool': 'Lưu tạm bảng (Table Spool)',
  'Index Spool': 'Lưu tạm chỉ mục (Index Spool)',
  Concatenation: 'Nối luồng dữ liệu (Concatenation)',
  'Sequence Project': 'Đánh số / phân cửa sổ (Sequence Project)',
  Segment: 'Phân đoạn nhóm (Segment)',
  Assert: 'Kiểm tra ràng buộc (Assert)',
  'Seq Scan': 'Quét tuần tự bảng (Seq Scan)',
  'Index Only Scan': 'Đọc trực tiếp từ chỉ mục (Index Only Scan)',
  'Bitmap Heap Scan': 'Đọc trang dữ liệu theo Bitmap (Bitmap Heap Scan)',
  'Bitmap Index Scan': 'Quét chỉ mục tạo Bitmap (Bitmap Index Scan)',
  'Nested Loop': 'Ghép vòng lặp lồng nhau (Nested Loop)',
  'Hash Join': 'Ghép bảng bằng Hash (Hash Join)',
  Aggregate: 'Tổng hợp / gom nhóm (Aggregate)',
  Limit: 'Giới hạn số dòng (Limit)',
}

function toNum(val: string | number | null | undefined): number | null {
  if (val === null || val === undefined || val === '') return null
  const n = typeof val === 'number' ? val : Number(val)
  return Number.isFinite(n) ? n : null
}

function stripBrackets(val: string | null | undefined): string {
  return val ? val.replace(/^\[|\]$/g, '') : ''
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

/**
 * Tìm tất cả phần tử con theo localName NHƯNG KHÔNG đi xuyên qua ranh giới <RelOp> con.
 * Khắc phục lỗi parent node nhận nhầm <Object> hoặc <Warnings> của node con.
 */
function findOwnDescendantsByLocalName(
  el: Element,
  localName: string,
  skipTags: Set<string> = new Set(['RelOp', 'RunTimeInformation', 'OutputList'])
): Element[] {
  const out: Element[] = []
  function walk(curr: Element) {
    for (const child of Array.from(curr.children)) {
      if (child.localName === localName) {
        out.push(child)
      }
      if (!skipTags.has(child.localName)) {
        walk(child)
      }
    }
  }
  walk(el)
  return out
}

/**
 * Thu thập mọi <RelOp> con trực tiếp thuộc phạm vi của `relOpEl`,
 * đi xuyên qua bất kỳ thẻ bọc trung gian nào (NestedLoops, Hash, Sort, Parallelism, ...)
 * ở mọi độ sâu và dừng lại ngay khi gặp <RelOp> con.
 */
function findChildRelOps(relOpEl: Element): Element[] {
  const result: Element[] = []
  const skipContainer = new Set(['RunTimeInformation', 'OutputList', 'Warnings'])
  function walk(curr: Element) {
    for (const child of Array.from(curr.children)) {
      if (child.localName === 'RelOp') {
        result.push(child)
      } else if (!skipContainer.has(child.localName)) {
        walk(child)
      }
    }
  }
  walk(relOpEl)
  return result
}

function parseSqlWarnings(warningsEl: Element | null): PlanWarningItem[] {
  if (!warningsEl) return []
  const items: PlanWarningItem[] = []
  for (const attr of Array.from(warningsEl.attributes)) {
    items.push({ kind: attr.name, detail: attr.value || attr.name })
  }
  for (const child of Array.from(warningsEl.children)) {
    const attrSummary = Array.from(child.attributes)
      .map((a) => `${a.name}=${a.value}`)
      .join(', ')
    items.push({
      kind: child.localName,
      detail: attrSummary || child.textContent?.trim() || child.localName,
    })
  }
  return items
}

function sumNullable(values: Array<number | null>): number | null {
  let sum = 0
  let hasAny = false
  for (const v of values) {
    if (v !== null) {
      sum += v
      hasAny = true
    }
  }
  return hasAny ? sum : null
}

function maxNullable(values: Array<number | null>): number | null {
  let maxVal: number | null = null
  for (const v of values) {
    if (v !== null && (maxVal === null || v > maxVal)) {
      maxVal = v
    }
  }
  return maxVal
}

function parseSqlServerRelOp(
  relOpEl: Element,
  rootTotalCost: number | null,
  statementIndex: number,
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

  const perThread: PlanThreadCounter[] = []
  const runtimeInfo = findDirectChildByLocalName(relOpEl, 'RunTimeInformation')
  if (runtimeInfo) {
    const counters = findAllDirectChildrenByLocalName(
      runtimeInfo,
      'RunTimeCountersPerThread'
    )
    for (const c of counters) {
      perThread.push({
        thread: toNum(c.getAttribute('Thread')) ?? 0,
        actualRows: toNum(c.getAttribute('ActualRows')),
        actualExecutions: toNum(c.getAttribute('ActualExecutions')),
        actualCpuMs: toNum(c.getAttribute('ActualCPUms')),
        actualElapsedMs: toNum(c.getAttribute('ActualElapsedms')),
        actualLogicalReads: toNum(c.getAttribute('ActualLogicalReads')),
        actualPhysicalReads: toNum(c.getAttribute('ActualPhysicalReads')),
        actualScans: toNum(c.getAttribute('ActualScans')),
      })
    }
  }

  const actualRows = sumNullable(perThread.map((t) => t.actualRows))
  const actualExecutions = sumNullable(perThread.map((t) => t.actualExecutions))
  const actualCpuMs = sumNullable(perThread.map((t) => t.actualCpuMs))
  // Parallel threads run concurrently: elapsed wall-clock is max across threads, not sum.
  const actualElapsedMs = maxNullable(perThread.map((t) => t.actualElapsedMs))
  const actualLogicalReads = sumNullable(
    perThread.map((t) => t.actualLogicalReads)
  )
  const actualPhysicalReads = sumNullable(
    perThread.map((t) => t.actualPhysicalReads)
  )
  const actualScans = sumNullable(perThread.map((t) => t.actualScans))

  let objectName: string | null = null
  let indexName: string | null = null
  const ownObjects = findOwnDescendantsByLocalName(relOpEl, 'Object')
  const objEl = ownObjects[0] ?? null
  if (objEl) {
    const schema = stripBrackets(objEl.getAttribute('Schema'))
    const table = stripBrackets(objEl.getAttribute('Table'))
    const idx = stripBrackets(objEl.getAttribute('Index'))
    if (table) objectName = schema ? `${schema}.${table}` : table
    if (idx) indexName = idx
  }

  const ownPredicates = findOwnDescendantsByLocalName(relOpEl, 'ScalarOperator')
  const predicateStrings = ownPredicates
    .map((p) => p.getAttribute('ScalarString')?.trim())
    .filter((s): s is string => Boolean(s))
  const predicate =
    predicateStrings.length > 0 ? predicateStrings.slice(0, 2).join(' | ') : null

  const warningsEl = findDirectChildByLocalName(relOpEl, 'Warnings')
  const warnings = parseSqlWarnings(warningsEl)

  const childEls = findChildRelOps(relOpEl)
  const children = childEls.map((child, i) =>
    parseSqlServerRelOp(child, rootTotalCost, statementIndex, `${idxPath}.${i}`)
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
    id: `stmt_${statementIndex}_op_${nodeId}_${idxPath}`,
    statementIndex,
    nodeId,
    physicalOp,
    logicalOp,
    plainLabel: PLAIN_OP_LABELS[physicalOp] ?? physicalOp,
    estimateRows,
    actualRows,
    actualExecutions,
    estimateCpu,
    estimateIo,
    actualCpuMs,
    actualElapsedMs,
    actualLogicalReads,
    actualPhysicalReads,
    actualScans,
    actualTimeMs: actualElapsedMs,
    sharedHitBlocks: null,
    sharedReadBlocks: null,
    subtreeCost,
    selfCost,
    selfCostPct,
    avgRowSize,
    parallel,
    objectName,
    indexName,
    predicate,
    warnings,
    perThread,
    isScanOrLookup,
    children,
  }
}

function countStats(node: PlanOperatorNode | null): {
  count: number
  edges: number
  scans: number
  warnings: number
  hasActual: boolean
} {
  if (!node) {
    return { count: 0, edges: 0, scans: 0, warnings: 0, hasActual: false }
  }
  let count = 1
  let edges = node.children.length
  let scans = node.isScanOrLookup ? 1 : 0
  let warnings = node.warnings.length
  let hasActual =
    node.actualRows !== null ||
    node.actualElapsedMs !== null ||
    node.actualTimeMs !== null ||
    node.actualLogicalReads !== null
  for (const child of node.children) {
    const sub = countStats(child)
    count += sub.count
    edges += sub.edges
    scans += sub.scans
    warnings += sub.warnings
    if (sub.hasActual) hasActual = true
  }
  return { count, edges, scans, warnings, hasActual }
}

function parsePgPlanNode(
  raw: Record<string, unknown>,
  rootTotalCost: number | null,
  statementIndex: number,
  idxPath: string
): PlanOperatorNode {
  const physicalOp = String(raw['Node Type'] ?? 'Unknown')
  const subtreeCost = toNum(raw['Total Cost'] as number | undefined)
  const estimateRows = toNum(raw['Plan Rows'] as number | undefined)
  const actualRows = toNum(raw['Actual Rows'] as number | undefined)
  const actualExecutions = toNum(raw['Actual Loops'] as number | undefined)
  const actualTimeMs = toNum(raw['Actual Total Time'] as number | undefined)
  const sharedHitBlocks = toNum(raw['Shared Hit Blocks'] as number | undefined)
  const sharedReadBlocks = toNum(
    raw['Shared Read Blocks'] as number | undefined
  )
  const rawChildren = Array.isArray(raw.Plans) ? raw.Plans : []
  const children = rawChildren.map((c, i) =>
    parsePgPlanNode(
      c as Record<string, unknown>,
      rootTotalCost,
      statementIndex,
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

  const predParts = [
    raw['Filter'],
    raw['Index Cond'],
    raw['Hash Cond'],
    raw['Merge Cond'],
  ]
    .filter((v): v is string => typeof v === 'string' && v.trim().length > 0)
    .slice(0, 2)

  return {
    id: `stmt_${statementIndex}_pg_${idxPath}`,
    statementIndex,
    nodeId: idxPath,
    physicalOp,
    logicalOp: physicalOp,
    plainLabel: PLAIN_OP_LABELS[physicalOp] ?? physicalOp,
    estimateRows,
    actualRows,
    actualExecutions,
    estimateCpu: null,
    estimateIo: null,
    actualCpuMs: null,
    actualElapsedMs: actualTimeMs,
    actualLogicalReads: sharedHitBlocks,
    actualPhysicalReads: sharedReadBlocks,
    actualScans: actualExecutions,
    actualTimeMs,
    sharedHitBlocks,
    sharedReadBlocks,
    subtreeCost,
    selfCost,
    selfCostPct,
    avgRowSize: toNum(raw['Plan Width'] as number | undefined),
    parallel: Boolean(raw['Parallel Aware']),
    objectName:
      typeof raw['Relation Name'] === 'string' ? raw['Relation Name'] : null,
    indexName:
      typeof raw['Index Name'] === 'string' ? raw['Index Name'] : null,
    predicate: predParts.length > 0 ? predParts.join(' | ') : null,
    warnings: [],
    perThread: [],
    isScanOrLookup: physicalOp.includes('Scan'),
    children,
  }
}

function collectSqlStatementElements(root: Element): Array<{
  batchIndex: number
  el: Element
}> {
  const results: Array<{ batchIndex: number; el: Element }> = []
  const batches = Array.from(root.getElementsByTagNameNS('*', 'Batch'))
  if (batches.length > 0) {
    batches.forEach((batchEl, batchIdx) => {
      const stmts = findDirectChildByLocalName(batchEl, 'Statements')
      if (!stmts) return
      for (const child of Array.from(stmts.children)) {
        if (child.localName.startsWith('Stmt')) {
          results.push({ batchIndex: batchIdx, el: child })
        }
      }
    })
  }
  if (results.length === 0) {
    const allNodes = Array.from(root.getElementsByTagName('*'))
    for (const el of allNodes) {
      if (el.localName.startsWith('Stmt')) {
        results.push({ batchIndex: 0, el })
      }
    }
  }
  return results
}

function buildEmptyPlan(
  engine: 'sqlserver' | 'postgresql',
  parseError: string | null
): ParsedExecutionPlan {
  return {
    engine,
    statements: [],
    totalStatements: 0,
    statementText: null,
    rootCost: null,
    rootEstimateRows: null,
    operatorCount: 0,
    scanOrLookupCount: 0,
    warningCount: 0,
    hasActualMetrics: false,
    root: null,
    parseError,
  }
}

export function parseExecutionPlan(rawText: string): ParsedExecutionPlan {
  const trimmed = rawText.trim()
  if (!trimmed) {
    return buildEmptyPlan('sqlserver', 'Tệp kế hoạch thực thi trống.')
  }

  if (trimmed.startsWith('{') || trimmed.startsWith('[')) {
    try {
      const parsed = JSON.parse(trimmed) as unknown
      const items = Array.isArray(parsed) ? parsed : [parsed]
      const statements: ParsedStatementPlan[] = []
      items.forEach((item, idx) => {
        if (item && typeof item === 'object' && 'Plan' in item) {
          const planRoot = (item as { Plan: Record<string, unknown> }).Plan
          if (planRoot && typeof planRoot === 'object') {
            const rootCost = toNum(planRoot['Total Cost'] as number | undefined)
            const root = parsePgPlanNode(planRoot, rootCost, idx, '0')
            const stats = countStats(root)
            statements.push({
              statementIndex: idx,
              batchIndex: 0,
              statementId: String(idx + 1),
              statementType: 'PG EXPLAIN',
              statementText:
                typeof (item as { 'Query Text'?: unknown })['Query Text'] ===
                'string'
                  ? String((item as { 'Query Text'?: unknown })['Query Text'])
                  : null,
              rootCost,
              rootEstimateRows: root.estimateRows,
              cachedPlanSizeKb: null,
              compileTimeMs: toNum(
                (item as { 'Planning Time'?: number })['Planning Time']
              ),
              compileCpuMs: null,
              operatorCount: stats.count,
              edgeCount: stats.edges,
              scanOrLookupCount: stats.scans,
              warningCount: stats.warnings,
              hasActualMetrics: stats.hasActual,
              warnings: [],
              root,
            })
          }
        }
      })

      if (statements.length > 0) {
        const first = statements[0]
        return {
          engine: 'postgresql',
          statements,
          totalStatements: statements.length,
          statementText: first.statementText,
          rootCost: first.rootCost,
          rootEstimateRows: first.rootEstimateRows,
          operatorCount: statements.reduce((s, st) => s + st.operatorCount, 0),
          scanOrLookupCount: statements.reduce(
            (s, st) => s + st.scanOrLookupCount,
            0
          ),
          warningCount: statements.reduce((s, st) => s + st.warningCount, 0),
          hasActualMetrics: statements.some((st) => st.hasActualMetrics),
          root: first.root,
          parseError: null,
        }
      }
    } catch {
      return buildEmptyPlan('postgresql', 'JSON EXPLAIN không hợp lệ.')
    }
  }

  try {
    const parser = new DOMParser()
    const doc = parser.parseFromString(rawText, 'text/xml')
    const parserError = doc.querySelector('parsererror')
    if (parserError) {
      return buildEmptyPlan('sqlserver', 'XML Showplan không hợp lệ.')
    }

    const stmtEntries = collectSqlStatementElements(doc.documentElement)
    const statements: ParsedStatementPlan[] = []

    stmtEntries.forEach(({ batchIndex, el: stmtEl }, idx) => {
      const statementText = stmtEl.getAttribute('StatementText') ?? null
      const statementType =
        stmtEl.getAttribute('StatementType') || stmtEl.localName
      const statementId = stmtEl.getAttribute('StatementId') ?? String(idx + 1)
      const stmtSubtreeCost = toNum(stmtEl.getAttribute('StatementSubTreeCost'))
      const stmtEstRows = toNum(stmtEl.getAttribute('StatementEstRows'))

      const queryPlanEl = findDirectChildByLocalName(stmtEl, 'QueryPlan')
      const rootRelOp = queryPlanEl
        ? findDirectChildByLocalName(queryPlanEl, 'RelOp')
        : null

      const cachedPlanSizeKb = queryPlanEl
        ? toNum(queryPlanEl.getAttribute('CachedPlanSize'))
        : null
      const compileTimeMs = queryPlanEl
        ? toNum(queryPlanEl.getAttribute('CompileTime'))
        : null
      const compileCpuMs = queryPlanEl
        ? toNum(queryPlanEl.getAttribute('CompileCPU'))
        : null
      const qpWarnings = queryPlanEl
        ? parseSqlWarnings(findDirectChildByLocalName(queryPlanEl, 'Warnings'))
        : []

      const rootCost =
        stmtSubtreeCost ??
        (rootRelOp
          ? toNum(rootRelOp.getAttribute('EstimatedTotalSubtreeCost'))
          : null)

      const root = rootRelOp
        ? parseSqlServerRelOp(rootRelOp, rootCost, idx, '0')
        : null
      const stats = countStats(root)

      statements.push({
        statementIndex: idx,
        batchIndex,
        statementId,
        statementType,
        statementText,
        rootCost,
        rootEstimateRows: stmtEstRows ?? root?.estimateRows ?? null,
        cachedPlanSizeKb,
        compileTimeMs,
        compileCpuMs,
        operatorCount: stats.count,
        edgeCount: stats.edges,
        scanOrLookupCount: stats.scans,
        warningCount: stats.warnings + qpWarnings.length,
        hasActualMetrics: stats.hasActual,
        warnings: qpWarnings,
        root,
      })
    })

    // Fallback: XML có <RelOp> nhưng không nằm trong <Stmt*>
    if (statements.length === 0) {
      const fallbackQueryPlan = Array.from(
        doc.documentElement.getElementsByTagName('*')
      ).find((el) => el.localName === 'QueryPlan')
      const rootRelOp = fallbackQueryPlan
        ? findDirectChildByLocalName(fallbackQueryPlan, 'RelOp')
        : Array.from(doc.documentElement.getElementsByTagName('*')).find(
            (el) => el.localName === 'RelOp'
          )
      if (!rootRelOp) {
        return buildEmptyPlan(
          'sqlserver',
          'Không tìm thấy câu lệnh hoặc nút toán tử <RelOp> trong Showplan XML.'
        )
      }
      const rootCost = toNum(
        rootRelOp.getAttribute('EstimatedTotalSubtreeCost')
      )
      const root = parseSqlServerRelOp(rootRelOp, rootCost, 0, '0')
      const stats = countStats(root)
      statements.push({
        statementIndex: 0,
        batchIndex: 0,
        statementId: '1',
        statementType: 'Statement',
        statementText: null,
        rootCost,
        rootEstimateRows: root.estimateRows,
        cachedPlanSizeKb: null,
        compileTimeMs: null,
        compileCpuMs: null,
        operatorCount: stats.count,
        edgeCount: stats.edges,
        scanOrLookupCount: stats.scans,
        warningCount: stats.warnings,
        hasActualMetrics: stats.hasActual,
        warnings: [],
        root,
      })
    }

    const withPlan = statements.find((s) => s.root !== null) ?? statements[0]
    return {
      engine: 'sqlserver',
      statements,
      totalStatements: statements.length,
      statementText: withPlan.statementText,
      rootCost: withPlan.rootCost,
      rootEstimateRows: withPlan.rootEstimateRows,
      operatorCount: statements.reduce((s, st) => s + st.operatorCount, 0),
      scanOrLookupCount: statements.reduce(
        (s, st) => s + st.scanOrLookupCount,
        0
      ),
      warningCount: statements.reduce((s, st) => s + st.warningCount, 0),
      hasActualMetrics: statements.some((st) => st.hasActualMetrics),
      root: withPlan.root,
      parseError: null,
    }
  } catch (err) {
    return buildEmptyPlan(
      'sqlserver',
      err instanceof Error ? err.message : 'Lỗi phân tích Showplan XML.'
    )
  }
}
