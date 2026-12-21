<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-12 — Bắt sống hiện tượng hồi quy hiệu năng vào ngày cao điểm cuối tuần & Điểm nghẽn ẩn trong Stored Procedure con gọi lồng

- **Experience ID**: `EXP-SQL-12`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: Post-Deploy Acceptance Verification / Peak-Day Regression / Nested Child-Procedure Bottlenecks

## 1. Cue
- Một Stored Procedure vừa được tối ưu và chạy rất nhanh (`12 – 16 ms`) trong 3–4 ngày đầu tuần, hoặc giảm được `80%` lượng trang đọc của bản thân nó, nên đội phát triển đề nghị chốt *"Đã nghiệm thu"*; tuy nhiên đến ngày cao điểm cuối tuần hoặc khi đo tổng thời gian đầu-cuối (`End-to-End Elapsed`), thủ tục vẫn vượt ngưỡng SLA cho phép.

## 2. Context
- Đợt rà soát nghiệm thu log trọn tuần (`Thứ 2 -> Thứ 6`) cho 9 Stored Procedures được báo cáo `"Hoàn thành"` trên bảng theo dõi chung:
  - Trường hợp A (`Proc_WaitingScreen_Overview`): Thứ 2 đến Thứ 5 chạy mượt ở `12 – 16 ms`.
  - Trường hợp B (`Proc_VitalSigns_Save`, KPI mục tiêu `< 109 ms`): Đã loại bỏ các hàm Scalar UDF trong thân Store cha, giảm `80.6%` số trang đọc (`168,000 -> 32,700` trang).

## 3. Hypotheses
- **H1**: Kết quả đo 3 ngày đầu hoặc tỷ lệ giảm `-80.6%` trang đọc là đủ để đóng nghiệm thu cả hai Store.
  - *Kiểm định chuỗi log từng ngày từ Thứ 2 đến hết Thứ 6*:
    - Với Trường hợp A: Sang **Thứ 6**, thời gian trung bình bất ngờ **vọt ngược từ `14 ms` lên `499.6 ms` (Max `2,670 ms`), quét `283,188` trang và phình Memory Grant lên `1,381.4 MB` (`1.38 GB`)** do nhạy cảm tham số / Plan đảo chiều khi lượng hồ sơ tích lũy cuối tuần vượt ngưỡng!
    - Với Trường hợp B: Dù Store cha giảm `80.6%` trang đọc, thời gian thực tế ngày Thứ 6 vẫn đứng ở **`229.3 ms` (gấp đôi ngưỡng KPI `< 109 ms`)** vì bên trong nó gọi lồng **2 Stored Procedures con tính điểm cảnh báo sớm (`Proc_Alert_Exec` và `Proc_EarlyWarning_Save`)** vốn chưa được tối ưu! $\rightarrow$ *Bác bỏ H1; từ chối nghiệm thu cả hai mã và chỉ rõ nguyên nhân kỹ thuật để sửa tiếp.*

## 4. Lesson
1. **Quy tắc nghiệm thu đa ngày qua đỉnh tải (`Full Workweek Telemetry Rule`)**: Không bao giờ chốt nghiệm thu một bản tối ưu SQL chỉ dựa trên số liệu 1 buổi sau khi vá; bắt buộc đối chiếu chuỗi ngày liên tiếp bao phủ ngày cao điểm để phát hiện sớm hiện tượng **Plan Regression / Memory Grant Resurgence**.
2. **Phân rã độ trễ cây gọi thủ tục lồng nhau (`Parent vs Nested Child Attribution`)**: Trong SQL Server, `total_elapsed_time` và `total_logical_reads` của Store cha trong `sys.dm_exec_procedure_stats` **bao gồm cả tổng tài nguyên của mọi Store con (`EXEC ChildProc`) chạy bên trong nó**, nhưng khi xem từng câu lệnh của Store cha trong `dm_exec_query_stats` thì chỉ thấy các câu SQL trực tiếp của cha! Khi thấy `ProcStats(Parent).elapsed >> SUM(QueryStats(Parent).elapsed)`, phần chênh lệch chắc chắn nằm ở **các `EXEC ChildProc` hoặc `Trigger` kích hoạt bởi lệnh ghi**!

## 5. Evidence (Verified & Sanitized)
- **`Proc_WaitingScreen_Overview`**: Phát hiện hồi quy ngày Thứ 6 (`12–16 ms` T2–T5 $\rightarrow$ `499.6 ms` T6, `283,188` reads, `1,381.4 MB` Grant) $\rightarrow$ chặn nghiệm thu sai.
- **`Proc_VitalSigns_Save`**: Ghi nhận giảm `-80.6%` reads (`168k -> 32.7k`) nhưng chứng minh tổng thời gian Thứ 6 vẫn `229.3 ms > 109 ms` do 2 Store cảnh báo con $\rightarrow$ chuyển trạng thái cần tối ưu tiếp tầng con.
- Đồng thời xác nhận 5 Store khác vá giữa tuần đạt KPI vững chắc vào ngày Thứ 6 (`0.06 ms`, `3.62 ms`, `42.6 ms`, `144.8 ms`) đủ minh chứng đề xuất nghiệm thu.

## 6. Confidence
- **High (`VERIFIED`)**: Dựa trên chuỗi dữ liệu kiểm toán thực tế liên tục 5 ngày làm việc (Thứ 2 – Thứ 6) đối chiếu tuần trước.

## 7. Limitations
- Khi `dm_exec_procedure_stats` cộng dồn cả tuần vào một dòng tổng, sự hồi quy mới xảy ra vào chiều Thứ 6 có thể bị số trung bình lớn của Thứ 2–Thứ 5 pha loãng; do đó bắt buộc phải xem **số liệu tách riêng theo từng ngày (Daily Delta)** hoặc từng khung giờ trong Query Store.
