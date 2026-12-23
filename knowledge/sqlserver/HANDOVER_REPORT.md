# SQL SERVER DBA KNOWLEDGE & EXPERIENCE HANDOVER REPORT

- **Target System**: `LocalAIOps-Qwen4-Harness2` (`Qwen4 + Strata + OpenCode Native + Google Harness²`)
- **Repository**: `https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Target Branch**: `knowledge/teacher-sqlserver`
- **Handover Scope**: `knowledge/sqlserver/` (Isolated knowledge package; `0` modifications to AI Core, Frontend, Runtime, or Harness²)
- **Transfer Date**: `2026-12-21`
- **Handover Status**: **`READY_FOR_INDEPENDENT_QA`**

> **Governance Disclaimer**: Toàn bộ tri thức, kỹ năng và hồ sơ kinh nghiệm trong gói bàn giao này là tài liệu đầu vào ứng viên (`Candidate Knowledge & Experience Package`) phục vụ kiểm duyệt QA độc lập và thử nghiệm của hệ thống. Báo cáo này **không tuyên bố AI Local đã tiếp nhận hay học được kiến thức**, và **không giả mạo kết quả Selection hay Reflection của Harness²**.

---

## 1. Thống kê Tổng hợp Khối lượng Bàn giao

| Hạng mục Bàn giao | Đường dẫn Thư mục | Số lượng Nội dung Chính | Tệp Chỉ mục (`README`/`INDEX`) | Tổng số Tệp |
| :--- | :--- | :---: | :---: | :---: |
| **Native OpenCode Skills** | `knowledge/sqlserver/skills/` | **12** `SKILL.md` | 1 (`skills/README.md`) | **13** |
| **Long-Term Memory** | `knowledge/sqlserver/memory/` | **4** mô-đun Memory | 1 (`memory/README.md`) | **5** |
| **Candidate Experiences** | `knowledge/sqlserver/experience/` | **18** hồ sơ `EXP-SQL-01..18` | 1 (`experience/INDEX.md`) | **19** |
| **Reusable SQL Scripts** | `knowledge/sqlserver/scripts/` | **14** kịch bản `.sql` (`8` AST-RO + `3` Batch-RO + `3` Change) | 1 (`scripts/README.md`) | **15** |
| **Technical References** | `knowledge/sqlserver/references/` | **4** cẩm nang tra cứu sâu | 1 (`references/README.md`) | **5** |
| **Quản trị & Kiểm kê** | `knowledge/sqlserver/` | `MANIFEST.md` + `HANDOVER_REPORT.md` | — | **2** |
| **TỔNG CỘNG** | **`knowledge/sqlserver/`** | **52 tài sản chuyên môn cốt lõi** | **5 tệp chỉ mục** | **59 tệp** |

---

## 2. Phạm vi Nguồn Kiến thức Đã Khảo sát & Nguồn Không Truy cập

### 2.1. Các nguồn đã khảo sát trực tiếp (`VERIFIED` — 100% Cục bộ / Không chạm Production)
1. **Workspace DBA hiện tại (`d:/datatabase` — `90` tệp)**:
   - `61` tệp `.sql` gồm cặp bản gốc lưu trữ (`Archive_Current_*`) và bản tối ưu/vá lỗi (`Optimize_ZeroIndex_*`, `Fix_*`, `Deploy_*`), thủ tục chẩn đoán tức thời `sp_DBA_HealthMonitor.sql`, thống kê 24h `ThongKe_ToanBo_Store_Function_24h.sql`, và thủ tục sao lưu chuẩn hóa `usp_DBA_SafeBackup`.
   - Mã nguồn hệ thống giám sát và kiểm toán liên nền tảng: `SQLMonitorWeb/` (`8` tệp) và `SQLDailyAuditor/` (`4` tệp, gồm `schema.sql` PostgreSQL 16).
   - `19` báo cáo kiểm toán ngày và đánh giá tuần (`.md`, `.html`, `.docx`) giai đoạn `2026-11-26` đến `2026-12-20`.
2. **Lịch sử làm việc, Hội thoại & Kịch bản Điều tra Chuyên sâu (`transcript.jsonl` & `scratch/`)**:
   - Hơn `4,500` bước thực thi công cụ và hội thoại kỹ thuật với Owner từ `2026-11-26` đến `2026-12-21`, bao gồm cả các đợt tối ưu Zero-Index, giải cứu treo máy khẩn cấp, đối soát nghiệm thu tuần `Thứ 2 -> Thứ 6`, chụp X-quang trang `GAM` (`248 KB` I/O), thu gọn cuốn chiếu 23 bước `DBCC SHRINKFILE` trên AlwaysOn (`+102.73 GB`), và phân tích vòng tròn VLF `.ldf` (`sys.dm_db_log_info`).
   - Bộ `8` tài liệu khảo sát khối lượng vận hành thực tế (`operational-workload/sqlserver/`).
3. **Cấu trúc Công cụ & Cổng An toàn của Repo Đích (`LocalAIOps-Qwen4-Harness2`)**:
   - Đọc kiểm tra (chỉ đọc) `runtime/sql_safety.py`, `runtime/opencode_tools/db.ts` và mẫu `SKILL.md` / `LongTermMEMORY.md` / `EXPERIENCE.md` để đảm bảo định dạng bàn giao và 8 truy vấn chẩn đoán đơn lệnh tương thích `100%` với bộ phân tích cú pháp AST `sqlglot` (`classify_sql_statement`).

### 2.2. Các nguồn không thể truy cập hoặc chủ động không truy cập theo ràng buộc bảo mật
1. **Git History của thư mục `d:/datatabase` (`NOT_AVAILABLE`)**: Thư mục `d:/datatabase` là workspace vận hành cục bộ không khởi tạo `.git`; lịch sử thay đổi phiên bản đã được phục dựng chính xác từ chuỗi tệp `Archive_Current_*_YYYY-MM-DD.sql` và nhật ký `transcript.jsonl`.
2. **Truy vấn mới trên Production SQL Servers & Kết nối AI Server (`STRICTLY_NOT_EXECUTED`)**: Tuân thủ tuyệt đối Mục 6 của Chỉ thị — không thực hiện bất kỳ kết nối hay truy vấn mới nào lên máy chủ SQL Production hoặc máy chủ AI trong suốt nhiệm vụ chuyển giao này.
3. **Mã nguồn C# / .NET / Java của các Phần mềm Nghiệp vụ Hãng thứ ba (`OUTSIDE_DBA_WORKSPACE`)**: Không nằm trong phạm vi truy cập của IDE SQL Server; mọi nhận định về tần suất polling màn hình hay hành vi gọi API từ ứng dụng đều được giới hạn nghiêm ngặt dựa trên bằng chứng RPC/DMV quan sát được từ phía SQL Server.
4. **Các nội dung chưa đủ bằng chứng nghiệm thu Production (`EXCLUDED_FROM_CANONICAL_RULES`)**: Các Stored Procedures đang ở trạng thái *"Chưa hoàn thành"*, đang tạm tắt giao diện (`UI Off`), hoặc còn nghi vấn quy tắc nghiệp vụ chờ đội phần mềm xác nhận đều không được đưa vào làm mẫu chuẩn mà chỉ ghi nhận ở phần giới hạn (`Limitations`).

---

## 3. Tổng hợp 12 Kỹ năng (`Skills`) & Tương thích Công cụ AST

Mỗi `SKILL.md` được biên soạn theo cấu trúc phương pháp luận 7 bước (*Nhận diện vấn đề $\rightarrow$ Cây giả thuyết $\rightarrow$ Chọn DMV/Plan $\rightarrow$ Kỷ luật đơn vị đo $\rightarrow$ Triệu chứng vs Nguyên nhân gốc $\rightarrow$ Giải pháp dựa trên bằng chứng & Kiểm định trước/sau $\rightarrow$ Điều kiện an toàn & Giới hạn*), hoàn toàn không dùng mẫu câu trả lời đóng sẵn:

1. `sqlserver-triage-and-wait-stats`: Phân nhánh nhanh 6 nhóm sự cố nóng qua tỷ lệ `Wait/Elapsed` và bảng kỷ luật đơn vị DMV.
2. `sqlserver-execution-plan-and-ce`: Giải phẫu Showplan XML, `CONVERT_IMPLICIT`, Residual Predicate ẩn dưới `Seek`, sai lệch CE và `Join Elimination`.
3. `sqlserver-zero-index-query-tuning`: 7 mẫu biến đổi T-SQL không tạo Index (`Z1..Z7`) và cổng kiểm định tương đương 4 bước (`Archive`, `PARSEONLY`, `describe_first_result_set`, `EXCEPT` hai chiều).
4. `sqlserver-index-and-statistics-architecture`: Kiểm toán bất đối xứng Index, đánh giá Đọc/Ghi xuyên các AlwaysOn Replicas và bảo trì Statistics/Index không làm nổ `.ldf`.
5. `sqlserver-parameter-sensitivity-and-plan-cache`: Xử lý Parameter Sniffing, Data Skew, độ trễ đuôi `p99` và hội chứng mất Plan Cache (`Ghost Proc`).
6. `sqlserver-blocking-deadlock-and-transactions`: Truy vết cây khóa bắt sống cả `sleeping` Root Blocker, đọc XML Deadlock từ `system_health` và gia cố `XACT_STATE() = -1`.
7. `sqlserver-memory-grant-and-buffer-pool`: Xử lý nghẽn `RESOURCE_SEMAPHORE`, khử truy vấn giám sát tự xin hàng chục GB RAM và cứu sập `PLE`.
8. `sqlserver-tempdb-and-transaction-log`: Phân tách 3 vùng `TempDB`, giải phẫu vòng tròn VLF `.ldf` (`sys.dm_db_log_info`) và quy trình cuộn vòng 2 nhịp `BACKUP LOG`.
9. `sqlserver-lob-storage-compression-and-shrink`: Chụp X-quang trang `GAM` `< 300 KB` I/O, nén GZIP `COMPRESS()` qua `VIEW` trong suốt và Stepped `DBCC SHRINKFILE` xả `low_water_mark_for_ghosts` trên AlwaysOn.
10. `sqlserver-query-store-dmv-and-xevents`: Khai thác Query Store, tính Delta DMV khi xóa Plan Cache, quy tắc viết SQL đơn lệnh vượt cổng AST `db_read` và kiểm toán nghiệm thu độc lập.
11. `sqlserver-alwayson-ha-and-replication`: Quản trị AlwaysOn AG (`SendQ` vs `RedoQ`), chống `SUSPENDED` do đầy đĩa và kiểm soát các DB Standalone ngoài AG.
12. `sqlserver-backup-recovery-and-operational-safety`: Kiểm toán lỗ hổng Backup đa máy chủ, checklist Bước 1 chống tầm nhìn đường hầm khi lỗi ghi và hậu kiểm chống chạy nhầm file `Archive`.

---

## 4. Danh sách Những Kinh nghiệm Thực chiến Quan trọng Nhất (`Experience Highlights`)

Kho `experience/` gồm **18 hồ sơ (`EXP-SQL-01` .. `EXP-SQL-18`)** có đủ 7 trường chuẩn (`Cue`, `Context`, `Hypotheses`, `Lesson`, `Evidence`, `Confidence`, `Limitations`), bao gồm cả các ca thành công đột phá lẫn **các ca chẩn đoán sai bước đầu, hồi quy sau triển khai và sai sót phạm vi**:

- **Nhóm Cứu hộ Khẩn cấp & Giải phẫu Nội tại Engine**:
  - `EXP-SQL-01`: Giải cứu Readable Secondary treo cứng `259+` phiên ở `RESOURCE_SEMAPHORE` dù CPU thấp do một Store xin khống `108.4 GB` RAM (`111,044 MB -> 2.30 MB`, giảm `48,280 lần`).
  - `EXP-SQL-08`: Trị dứt điểm lỗi `Severe Error 0` khi ký số trên SQL Server 2022 RTM do `INSERT` log trong `BEGIN CATCH` khi `XACT_STATE() = -1` kết hợp bug biên dịch Scalar UDF Inlining (`39,462` lượt gọi sau vá `0` lỗi).
  - `EXP-SQL-09`: Xử lý DB đệm JSON `360 GB` làm nghẽn I/O AlwaysOn bằng di trú nén GZIP `COMPRESS()` trên Filegroup `PAGE` đọc qua `VIEW WITH (NOLOCK)` trong suốt, giảm dung lượng còn `63.41 GB` (`-82.4%`) và kéo Job 5 phút từ `25 phút` xuống `2–5 giây`.
  - `EXP-SQL-10`: Giải mã hiện tượng `DBCC SHRINKFILE` trang LOB `ntext` bị ghim bởi `low_water_mark_for_ghosts` khi Readable Secondary còn tồn `865 MB` `RedoQ`; dùng GAM X-Ray (`248 KB` I/O) và 23 bước Shrink `4 GB` thu hồi `+102.73 GB` trả về ổ `E:\` với `0` Deadlock, `0 MB` phình `.ldf`.
  - `EXP-SQL-11`: Tách lời gọi HTTP đồng bộ ra khỏi T-SQL giúp hạ thời gian SQL từ `9,181 ms` và `3,239 ms` xuống `0.06 – 0.22 ms` (`1–3` trang đọc).
  - `EXP-SQL-16`: Phân tách rạch ròi bảng log hãng `126 GB` trong `Temp.NDF` (không xâm phạm dữ liệu nghiệp vụ) với điểm ghim VLF Active ở sát cuối đuôi `.ldf` (`alloc_mb == max_active_end_mb`).
- **Nhóm Tối ưu Zero-Index & Kiểm định Chặt chẽ**:
  - `EXP-SQL-02`: Dùng DMV cấp câu lệnh bác bỏ giả thuyết hàm đầu Store gây chậm (`0.85%` vs `97.1%` ở CTE dưới), mở khóa `Join Elimination` giảm `562 -> 9` trang đọc và bắt lỗi trùng cột TVF mà `SET PARSEONLY ON` bỏ lọt.
  - `EXP-SQL-03`: Cứu `PLE` toàn máy chủ từ `12 giây` lên `> 28,000 giây` và giảm `-88.8%` CPU tuần bằng tối ưu Zero-Index cụm màn hình LCD quét `1,036 TB` RAM/tuần.
  - `EXP-SQL-04`: Hai vòng tinh chỉnh Zero-Index (`Index-First Short-Circuit` + kiểm tra khứ hồi `BIN2`) dập tắt độ trễ đuôi `50 giây` trên tra cứu tài khoản xuống `< 5 ms`.
  - `EXP-SQL-06`: Phát hiện 2 Store được báo `"Hoàn thành"` vẫn Full Scan 8 luồng do bất đối xứng thiếu Index phụ & hụt cột `NVARCHAR(255)` vs `500`; xử lý Zero-Index bằng Binary Search 12 bước (`~30` trang) trên Clustered PK.
  - `EXP-SQL-07`: Khử thủ tục giám sát Blocking tự xin `22.9 GB` RAM mỗi 5 giây và sửa lỗi mù trước `sleeping` Root Blocker.
- **Nhóm Bài học Thất bại, Hồi quy & Quản trị Rủi ro Con người**:
  - `EXP-SQL-12` *(Hồi quy cao điểm & Nghẽn tầng con)*: Bắt sống Store chạy mượt Thứ 2–Thứ 5 (`14 ms`) nhưng vọt lại `499.6 ms` (`1.38 GB` RAM) vào Thứ 6, và Store giảm `-80.6%` reads ở cha nhưng vẫn trễ `229 ms` do 2 Store cảnh báo con.
  - `EXP-SQL-13` *(Chẩn đoán sai Bước 1 $\rightarrow$ Phục hồi)*: Bài học "tầm nhìn đường hầm" chỉ soi bảng `USERS` mà bỏ sót `LogDB` đầy trên cùng instance khi điều tra lỗi `INSERT`.
  - `EXP-SQL-14` *(Lỗi phạm vi & Nhiễm ngữ cảnh)*: Bài học tách cứng `Canonical Cluster Scope` khỏi `Ad-hoc Target` để không đưa nhầm máy chủ ngoại vi vào báo cáo định kỳ.
  - `EXP-SQL-15` *(Kiểm toán Backup & Lỗi thao tác con người)*: Phát hiện 35 DB mồ côi Backup và bắt lỗi người vận hành bấm chạy nhầm file `Archive` thay vì file `Fix` nhờ kiểm tra `sys.sql_modules` sống sau triển khai.

---

## 5. Kết quả Kiểm định Kỹ thuật & Rà soát Bảo mật (DLP & Safety Audit)

1. **Kiểm định Tương thích AST Thực tế (`runtime.sql_safety.classify_sql_statement`)**:
   - Toàn bộ `8/8` kịch bản chẩn đoán đơn lệnh (`01_diag_ro_*.sql` .. `08_diag_ro_*.sql`) đã được chạy kiểm thử trực tiếp qua hàm `classify_sql_statement(..., protocol="sql server")` của repo đích: **`8/8` đạt `is_safe_read = True, operation_category = 'READ_SELECT'`**.
2. **Quét Bảo mật Tự động (DLP Regex & Staged Diff Review)**:
   - Đã quét toàn bộ các tệp bàn giao trong `knowledge/sqlserver/` với bộ mẫu kiểm tra nghiêm ngặt:
     - Mật khẩu, chuỗi kết nối, khóa bí mật, token, pairing proof: **`0` vi phạm**.
     - Địa chỉ IP nội bộ (`192.1.1.*`, `192.168.*`, `10.175.*`, `10.176.*`, `172.16.*`): **`0` vi phạm**.
     - Tên miền nội bộ, định danh đơn vị, mã bệnh nhân / tài khoản thực, liên kết bảng tính nội bộ: **`0` vi phạm**.
   - Kiểm tra phạm vi Git (`git status` / `git diff --cached --name-only`): **`100%` tệp thay đổi nằm duy nhất bên trong `knowledge/sqlserver/`**, không chạm bất kỳ tệp nào của AI Core, Frontend, Runtime, Tests hay Harness².

---

## 6. Trạng thái Bàn giao Cuối cùng

**`READY_FOR_INDEPENDENT_QA`**
