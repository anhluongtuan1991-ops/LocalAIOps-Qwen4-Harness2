export type FileDirection = 'input' | 'output'

export type FileSourceKind = 'owner_upload' | 'reused' | 'ai_generated'

export type FileAssetStatus =
  | 'ready'
  | 'pending_upload'
  | 'uploading'
  | 'error'
  | 'unavailable'

export type FilePreviewKind = 'text' | 'image' | 'binary'

export interface FileAssetRecord {
  id: string
  session_id: string
  session_title: string
  message_id: string | null
  filename: string
  mime_type: string
  extension: string
  size_bytes: number
  sha256: string | null
  direction: FileDirection
  source: FileSourceKind
  status: FileAssetStatus
  created_at: string
  preview_kind: FilePreviewKind
  /** Nội dung văn bản trong test fixture (FE-A dev/staging only) */
  raw_bytes_text?: string
  /** Bytes gốc dạng base64 (bảo toàn UTF-16 BOM / nhị phân) */
  raw_bytes_base64?: string | null
  /** URL tải nguyên bytes từ Core (chế độ Live) */
  download_url?: string | null
  preview_url?: string | null
  workspace_ref?: string | null
  note?: string
}

const LONG_OPTIMIZED_SQL_LINES = [
  '-- ============================================================================',
  '-- File: sp_GetPatientOrders_optimized.sql',
  '-- Mục đích: Tối ưu Stored Procedure sp_GetPatientOrders (SQL Server)',
  '-- Lưu ý: Đây là fixture kiểm thử UI FE-A (synthetic, không kết nối DB thật)',
  '-- ============================================================================',
  'CREATE OR ALTER PROCEDURE dbo.sp_GetPatientOrders',
  '  @DepartmentId INT,',
  '  @FromDate     DATETIME2(0),',
  '  @ToDate       DATETIME2(0),',
  '  @Status       NVARCHAR(32) = NULL',
  'AS',
  'BEGIN',
  '  SET NOCOUNT ON;',
  '  SET XACT_ABORT ON;',
  '',
  '  -- 1. Tránh parameter sniffing bằng biến cục bộ hoặc RECOMPILE có kiểm soát',
  '  DECLARE @Dept INT = @DepartmentId;',
  '  DECLARE @Start DATETIME2(0) = @FromDate;',
  '  DECLARE @End   DATETIME2(0) = @ToDate;',
  '',
  '  -- 2. Loại bỏ hàm bọc cột (non-SARGable YEAR/CONVERT) ở WHERE',
  '  SELECT',
  '    o.OrderId,',
  '    o.PatientCode,',
  '    o.DepartmentId,',
  '    o.OrderDate,',
  '    o.Status,',
  '    o.TotalAmount',
  '  FROM dbo.ClinicalOrders AS o WITH (NOLOCK)',
  '  WHERE o.DepartmentId = @Dept',
  '    AND o.OrderDate >= @Start',
  '    AND o.OrderDate <  DATEADD(DAY, 1, @End)',
  '    AND (@Status IS NULL OR o.Status = @Status)',
  '  ORDER BY o.OrderDate DESC, o.OrderId DESC;',
  'END;',
  'GO',
  '',
  '-- Chỉ mục đề xuất (covering index tránh Key Lookup):',
  '-- CREATE NONCLUSTERED INDEX IX_ClinicalOrders_Dept_Date_Status',
  '--   ON dbo.ClinicalOrders (DepartmentId, OrderDate DESC, Status)',
  '--   INCLUDE (PatientCode, TotalAmount);',
]

// Bổ sung thêm các dòng phân tích kế hoạch thực thi để test preview phân trang (> 110 dòng)
const EXTRA_SQL_COMMENT_LINES = Array.from({ length: 85 }, (_, i) => {
  const step = String(i + 1).padStart(2, '0')
  return `-- [Plan Note #${step}] Kiểm tra chi phí Index Seek vs Key Lookup trên phân vùng theo ngày (synthetic line ${step})`
})

export const SYNTHETIC_OPTIMIZED_SQL_TEXT = [
  ...LONG_OPTIMIZED_SQL_LINES,
  ...EXTRA_SQL_COMMENT_LINES,
].join('\n')

export const SYNTHETIC_ORIG_SQL_TEXT = `CREATE PROCEDURE dbo.sp_GetPatientOrders
  @DepartmentId INT,
  @FromDate DATETIME,
  @ToDate DATETIME
AS
BEGIN
  -- Non-SARGable filter gây Clustered Index Scan
  SELECT *
  FROM dbo.ClinicalOrders
  WHERE DepartmentId = @DepartmentId
    AND CONVERT(DATE, OrderDate) BETWEEN CONVERT(DATE, @FromDate) AND CONVERT(DATE, @ToDate)
  ORDER BY OrderDate DESC;
END;`

export const SYNTHETIC_SQLPLAN_TEXT = `<?xml version="1.0" encoding="utf-16"?>
<ShowPlanXML xmlns="http://schemas.microsoft.com/sqlserver/2004/07/showplan" Version="1.564">
  <BatchSequence>
    <Batch>
      <Statements>
        <StmtSimple StatementText="SELECT * FROM dbo.ClinicalOrders WHERE DepartmentId = @DepartmentId AND CONVERT(DATE, OrderDate) BETWEEN ..." StatementSubTreeCost="18.42" StatementEstRows="420">
          <QueryPlan>
            <RelOp NodeId="0" PhysicalOp="Nested Loops" LogicalOp="Inner Join" EstimateRows="420" EstimateCPU="0.004" EstimateIO="0" EstimatedTotalSubtreeCost="18.42" TableCardinality="2450000">
              <OutputList>
                <ColumnReference Database="[OpsLabDB]" Schema="[dbo]" Table="[ClinicalOrders]" Column="OrderId" />
                <ColumnReference Database="[OpsLabDB]" Schema="[dbo]" Table="[ClinicalOrders]" Column="PatientCode" />
                <ColumnReference Database="[OpsLabDB]" Schema="[dbo]" Table="[ClinicalOrders]" Column="TotalAmount" />
              </OutputList>
              <NestedLoops Optimized="false">
                <RelOp NodeId="1" PhysicalOp="Clustered Index Scan" LogicalOp="Clustered Index Scan" EstimateRows="420" EstimateCPU="2.45" EstimateIO="14.22" EstimatedTotalSubtreeCost="16.67" TableCardinality="2450000">
                  <IndexScan Ordered="true" ScanDirection="BACKWARD">
                    <Object Database="[OpsLabDB]" Schema="[dbo]" Table="[ClinicalOrders]" Index="[PK_ClinicalOrders]" IndexKind="Clustered" />
                    <Predicate>
                      <ScalarOperator ScalarString="CONVERT(date,[OrderDate],0)&gt;=CONVERT(date,[@FromDate],0) AND CONVERT(date,[OrderDate],0)&lt;=CONVERT(date,[@ToDate],0)" />
                    </Predicate>
                  </IndexScan>
                </RelOp>
                <RelOp NodeId="2" PhysicalOp="Key Lookup" LogicalOp="Key Lookup" EstimateRows="420" EstimateCPU="0.012" EstimateIO="1.734" EstimatedTotalSubtreeCost="1.746" TableCardinality="2450000">
                  <IndexScan Lookup="true">
                    <Object Database="[OpsLabDB]" Schema="[dbo]" Table="[ClinicalOrders]" Index="[PK_ClinicalOrders]" IndexKind="Clustered" />
                  </IndexScan>
                </RelOp>
              </NestedLoops>
            </RelOp>
          </QueryPlan>
        </StmtSimple>
      </Statements>
    </Batch>
  </BatchSequence>
</ShowPlanXML>`

export const SYNTHETIC_SQLPLAN_AFTER_TEXT = `<?xml version="1.0" encoding="utf-16"?>
<ShowPlanXML xmlns="http://schemas.microsoft.com/sqlserver/2004/07/showplan" Version="1.564">
  <BatchSequence>
    <Batch>
      <Statements>
        <StmtSimple StatementText="SELECT o.OrderId, o.PatientCode, o.OrderDate, o.Status, o.TotalAmount FROM dbo.ClinicalOrders o WHERE o.DepartmentId = @DepartmentId AND o.OrderDate &gt;= @Start AND o.OrderDate &lt; DATEADD(DAY, 1, @End)" StatementSubTreeCost="0.042" StatementEstRows="420">
          <QueryPlan>
            <RelOp NodeId="0" PhysicalOp="Index Seek" LogicalOp="Index Seek" EstimateRows="420" EstimateCPU="0.0006" EstimateIO="0.0414" EstimatedTotalSubtreeCost="0.042" TableCardinality="2450000">
              <OutputList>
                <ColumnReference Database="[OpsLabDB]" Schema="[dbo]" Table="[ClinicalOrders]" Column="OrderId" />
                <ColumnReference Database="[OpsLabDB]" Schema="[dbo]" Table="[ClinicalOrders]" Column="PatientCode" />
                <ColumnReference Database="[OpsLabDB]" Schema="[dbo]" Table="[ClinicalOrders]" Column="OrderDate" />
                <ColumnReference Database="[OpsLabDB]" Schema="[dbo]" Table="[ClinicalOrders]" Column="Status" />
                <ColumnReference Database="[OpsLabDB]" Schema="[dbo]" Table="[ClinicalOrders]" Column="TotalAmount" />
              </OutputList>
              <IndexScan Ordered="true" ScanDirection="FORWARD">
                <Object Database="[OpsLabDB]" Schema="[dbo]" Table="[ClinicalOrders]" Index="[IX_ClinicalOrders_Dept_Date_Status]" IndexKind="NonClustered" />
                <SeekPredicates>
                  <SeekPredicateNew>
                    <SeekKeys>
                      <Prefix ScanType="EQ">
                        <RangeColumns>
                          <ColumnReference Column="DepartmentId" />
                        </RangeColumns>
                      </Prefix>
                    </SeekKeys>
                  </SeekPredicateNew>
                </SeekPredicates>
              </IndexScan>
            </RelOp>
          </QueryPlan>
        </StmtSimple>
      </Statements>
    </Batch>
  </BatchSequence>
</ShowPlanXML>`

export const SYNTHETIC_SP_TECH_REPORT = {
  title: 'Báo cáo phân tích & tối ưu dbo.sp_GetPatientOrders',
  provenance: 'Fixture Synthetic Vòng A (tổng hợp từ 5 tệp đính kèm/đầu ra trong phiên)',
  summaryMarkdown: [
    '### 1. Chẩn đoán nút thắt cổ chai',
    '- Truy vấn gốc dùng `CONVERT(DATE, OrderDate) BETWEEN ...`, làm mất tính **SARGable** khiến SQL Server không dùng được index theo ngày và phải thực hiện **Clustered Index Scan** toàn bộ `dbo.ClinicalOrders` (ước lượng chi phí nhánh `16.67`, chiếm ~90.5% tổng chi phí kế hoạch gốc `18.42`).',
    '- Phép `SELECT *` kéo theo **Key Lookup** (`1.746`, ~9.5%) khi mở rộng bảng.',
    '',
    '### 2. Phương án tối ưu đã đề xuất',
    '- Viết lại điều kiện lọc theo khoảng nửa mở `o.OrderDate >= @Start AND o.OrderDate < DATEADD(DAY, 1, @End)` (SARGable).',
    '- Chỉ định rõ cột trả về thay cho `SELECT *` và bổ sung covering index `IX_ClinicalOrders_Dept_Date_Status` (`INCLUDE (PatientCode, TotalAmount)`).',
    '- Kế hoạch sau tối ưu chuyển sang **Index Seek** đơn thuần với chi phí ước lượng `0.042` (giảm **99.8%** chi phí ước lượng so với `18.42`).',
  ].join('\n'),
  metrics: [
    {
      label: 'Chi phí kế hoạch ước lượng (Subtree Cost)',
      before: '18.42',
      after: '0.042',
      delta: '-99.8%',
      source: 'Showplan XML Before/After',
    },
    {
      label: 'Toán tử truy cập chính',
      before: 'Clustered Index Scan + Key Lookup',
      after: 'Index Seek (Covering)',
      delta: 'Loại bỏ Scan & Lookup',
      source: 'sp_GetPatientOrders*.sqlplan',
    },
    {
      label: 'Cột trả về',
      before: 'SELECT *',
      after: '5 cột tường minh',
      delta: 'Giảm I/O trang dữ liệu',
      source: 'sp_GetPatientOrders_optimized.sql',
    },
    {
      label: 'Wait stats ghi nhận (SQL Monitor)',
      before: 'PAGEIOLATCH_SH: 89,450 ms',
      after: 'Chưa đo thực tế (chờ chạy benchmark trên Lab)',
      delta: 'Cần xác minh khi Core nối live',
      source: 'wait_stats_summary.csv',
    },
  ],
  linkedFileIds: [
    'att_input_sql_orig_01',
    'art_output_sql_01',
    'att_input_sqlplan_02',
    'art_output_sqlplan_after',
    'art_output_csv_03',
  ],
}

export const SYNTHETIC_SLOW_LOG_TEXT = Array.from({ length: 60 }, (_, idx) => {
  const sec = String(idx % 60).padStart(2, '0')
  return `2026-12-21T08:12:${sec}Z WARN sql-monitor duration_ms=${1800 + idx * 35} sp=dbo.sp_GetPatientOrders wait=PAGEIOLATCH_SH`
}).join('\n')

export const SYNTHETIC_WAIT_STATS_CSV = [
  'wait_type,waiting_tasks_count,wait_time_ms,max_wait_time_ms',
  'PAGEIOLATCH_SH,1420,89450,412',
  'CXPACKET,310,12400,98',
  'SOS_SCHEDULER_YIELD,890,4320,24',
].join('\n')

export const SYNTHETIC_PS1_SCRIPT = `# Kiểm tra Wait Stats SQL Server (synthetic fixture)
param(
  [string]$ServerInstance = "127.0.0.1,1433",
  [string]$Database = "OpsLabDB"
)
Write-Output "Read-only DMV wait stats probe template for $Database"`

export const SYNTHETIC_INCIDENT_MD = `# Ghi chú tối ưu sp_GetPatientOrders (Staging-Mock)

- Phát hiện \`CONVERT(DATE, OrderDate)\` làm mất khả năng dùng index.
- Đã đề xuất viết lại điều kiện SARGable và tạo covering index \`IX_ClinicalOrders_Dept_Date_Status\`.`

export const INITIAL_SYNTHETIC_FILE_LIBRARY: FileAssetRecord[] = [
  {
    id: 'att_input_sql_orig_01',
    session_id: 'ses_demo_lab_01',
    session_title: 'Kiểm tra & tối ưu sp_GetPatientOrders',
    message_id: 'msg_demo_user_01',
    filename: 'sp_GetPatientOrders_orig.sql',
    mime_type: 'text/plain',
    extension: '.sql',
    size_bytes: new TextEncoder().encode(SYNTHETIC_ORIG_SQL_TEXT).length,
    sha256: null,
    direction: 'input',
    source: 'owner_upload',
    status: 'ready',
    created_at: '2026-12-21T08:10:00Z',
    preview_kind: 'text',
    raw_bytes_text: SYNTHETIC_ORIG_SQL_TEXT,
  },
  {
    id: 'att_input_sqlplan_02',
    session_id: 'ses_demo_lab_01',
    session_title: 'Kiểm tra & tối ưu sp_GetPatientOrders',
    message_id: 'msg_demo_user_01',
    filename: 'sp_GetPatientOrders.sqlplan',
    mime_type: 'application/xml',
    extension: '.sqlplan',
    size_bytes: new TextEncoder().encode(SYNTHETIC_SQLPLAN_TEXT).length,
    sha256: null,
    direction: 'input',
    source: 'owner_upload',
    status: 'ready',
    created_at: '2026-12-21T08:10:15Z',
    preview_kind: 'text',
    raw_bytes_text: SYNTHETIC_SQLPLAN_TEXT,
  },
  {
    id: 'att_input_log_03',
    session_id: 'ses_demo_lab_01',
    session_title: 'Kiểm tra & tối ưu sp_GetPatientOrders',
    message_id: 'msg_demo_user_01',
    filename: 'sql_slow_query.log',
    mime_type: 'text/plain',
    extension: '.log',
    size_bytes: new TextEncoder().encode(SYNTHETIC_SLOW_LOG_TEXT).length,
    sha256: null,
    direction: 'input',
    source: 'reused',
    status: 'ready',
    created_at: '2026-12-21T08:11:00Z',
    preview_kind: 'text',
    raw_bytes_text: SYNTHETIC_SLOW_LOG_TEXT,
  },
  {
    id: 'att_input_img_04',
    session_id: 'ses_demo_lab_02',
    session_title: 'Kiểm tra topology mạng Lab',
    message_id: 'msg_demo_user_02',
    filename: 'server_topology.png',
    mime_type: 'image/png',
    extension: '.png',
    size_bytes: 14820,
    sha256: null,
    direction: 'input',
    source: 'owner_upload',
    status: 'ready',
    created_at: '2026-12-21T07:45:00Z',
    preview_kind: 'image',
    note: 'Ảnh PNG — trình duyệt chỉ hiển thị metadata trong Vòng A; không tự động gửi tới model vision khi Core chưa xác nhận.',
  },
  {
    id: 'att_input_xlsx_05',
    session_id: 'ses_demo_lab_02',
    session_title: 'Kiểm tra topology mạng Lab',
    message_id: 'msg_demo_user_02',
    filename: 'report_q4.xlsx',
    mime_type:
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    extension: '.xlsx',
    size_bytes: 42190,
    sha256: null,
    direction: 'input',
    source: 'owner_upload',
    status: 'ready',
    created_at: '2026-12-21T07:46:00Z',
    preview_kind: 'binary',
    note: 'Tệp nhị phân Office (.xlsx) — không xem trước văn bản thô trên trình duyệt; cần bộ phân tích phía Core ở Vòng B.',
  },
  {
    id: 'art_output_sql_01',
    session_id: 'ses_demo_lab_01',
    session_title: 'Kiểm tra & tối ưu sp_GetPatientOrders',
    message_id: 'msg_demo_asst_01',
    filename: 'sp_GetPatientOrders_optimized.sql',
    mime_type: 'application/sql',
    extension: '.sql',
    size_bytes: new TextEncoder().encode(SYNTHETIC_OPTIMIZED_SQL_TEXT).length,
    sha256: null,
    direction: 'output',
    source: 'ai_generated',
    status: 'ready',
    created_at: '2026-12-21T08:13:00Z',
    preview_kind: 'text',
    raw_bytes_text: SYNTHETIC_OPTIMIZED_SQL_TEXT,
  },
  {
    id: 'art_output_ps1_02',
    session_id: 'ses_demo_lab_01',
    session_title: 'Kiểm tra & tối ưu sp_GetPatientOrders',
    message_id: 'msg_demo_asst_01',
    filename: 'check_sql_wait_stats.ps1',
    mime_type: 'text/plain',
    extension: '.ps1',
    size_bytes: new TextEncoder().encode(SYNTHETIC_PS1_SCRIPT).length,
    sha256: null,
    direction: 'output',
    source: 'ai_generated',
    status: 'ready',
    created_at: '2026-12-21T08:13:15Z',
    preview_kind: 'text',
    raw_bytes_text: SYNTHETIC_PS1_SCRIPT,
  },
  {
    id: 'art_output_csv_03',
    session_id: 'ses_demo_lab_01',
    session_title: 'Kiểm tra & tối ưu sp_GetPatientOrders',
    message_id: 'msg_demo_asst_01',
    filename: 'wait_stats_summary.csv',
    mime_type: 'text/csv',
    extension: '.csv',
    size_bytes: new TextEncoder().encode(SYNTHETIC_WAIT_STATS_CSV).length,
    sha256: null,
    direction: 'output',
    source: 'ai_generated',
    status: 'ready',
    created_at: '2026-12-21T08:13:30Z',
    preview_kind: 'text',
    raw_bytes_text: SYNTHETIC_WAIT_STATS_CSV,
  },
  {
    id: 'art_output_md_04',
    session_id: 'ses_demo_lab_01',
    session_title: 'Kiểm tra & tối ưu sp_GetPatientOrders',
    message_id: 'msg_demo_asst_01',
    filename: 'incident_notes.md',
    mime_type: 'text/markdown',
    extension: '.md',
    size_bytes: new TextEncoder().encode(SYNTHETIC_INCIDENT_MD).length,
    sha256: null,
    direction: 'output',
    source: 'ai_generated',
    status: 'ready',
    created_at: '2026-12-21T08:13:45Z',
    preview_kind: 'text',
    raw_bytes_text: SYNTHETIC_INCIDENT_MD,
  },
  {
    id: 'art_output_sqlplan_after',
    session_id: 'ses_demo_lab_01',
    session_title: 'Kiểm tra & tối ưu sp_GetPatientOrders',
    message_id: 'msg_demo_asst_01',
    filename: 'sp_GetPatientOrders_after.sqlplan',
    mime_type: 'application/xml',
    extension: '.sqlplan',
    size_bytes: new TextEncoder().encode(SYNTHETIC_SQLPLAN_AFTER_TEXT).length,
    sha256: null,
    direction: 'output',
    source: 'ai_generated',
    status: 'ready',
    created_at: '2026-12-21T08:13:55Z',
    preview_kind: 'text',
    raw_bytes_text: SYNTHETIC_SQLPLAN_AFTER_TEXT,
  },
]
