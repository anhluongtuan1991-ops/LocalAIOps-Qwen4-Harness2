<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-18 — Xử lý lỗi tràn `STRING_AGG 8000 bytes` và bẫy số âm Delta 24h khi xây dựng bộ thu thập kiểm toán DMV SQL Server sang PostgreSQL

- **Experience ID**: `EXP-SQL-18`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: Cross-Platform Telemetry Collection / DMV Volatility & Delta Math / T-SQL `STRING_AGG` Overflow

## 1. Cue
- Xây dựng hệ thống thu thập tự động hằng đêm (`00:00`) quét thống kê hiệu năng của hàng nghìn Stored Procedures/Functions từ nhiều máy chủ SQL Server đẩy về kho lịch sử độc lập (PostgreSQL), hoặc truy vấn gom danh sách cột/index/wait bằng `STRING_AGG` bị gãy lỗi **`STRING_AGG aggregation result exceeded the limit of 8000 bytes`**.

## 2. Context
- Để khắc phục việc SQL Server xóa Plan Cache làm mất lịch sử hiệu năng, đội vận hành xây dựng dịch vụ giám sát Web thời gian thực kết hợp bộ kiểm toán đêm chạy lúc `00:00:00` thu thập số liệu của gần `2,000` đối tượng trên 5 máy chủ SQL Server lưu vào bảng `daily_store_audit` trên PostgreSQL 16.

## 3. Hypotheses & Sự cố Phát sinh Thực tế
- **Vấn đề 1 (Lỗi runtime `STRING_AGG 8000 bytes`)**: Khi gom danh sách cột `INCLUDE` của các Index rộng hoặc danh sách đối tượng bằng `STRING_AGG(c.name, ', ')`, cột `sys.columns.name` có kiểu `SYSNAME` (`NVARCHAR(128)` — không phải `MAX`). T-SQL giữ kiểu trả về của `STRING_AGG` giới hạn ở `NVARCHAR(4000)` (`8,000 bytes`), nên ngay khi gặp một bảng/nhóm có tổng chuỗi vượt `4,000` ký tự Unicode, toàn bộ truy vấn thu thập bị nổ lỗi `Error 9829`!
- **Vấn đề 2 (Sai số Delta 24h khi Plan Cache bị làm mới giữa ngày)**: Nếu một Store hôm qua có `total_exec = 100,000` (nằm trong cache 5 ngày), nhưng trưa nay vừa được tối ưu `ALTER PROCEDURE` (hoặc bị đẩy khỏi RAM khi `PLE` thấp) nên đến `00:00` đêm nay chỉ còn `total_exec = 15,000`, phép trừ ngây thơ `Today - Yesterday` sẽ ra **`-85,000` lượt gọi**! Ngược lại, nếu một Plan nằm lì trong cache suốt 7 ngày không đổi `cached_time`, nếu không trừ số tích lũy của đêm hôm trước mà lấy thẳng `total_exec` thì một Store chạy hôm Thứ 2 sẽ bị cộng trùng lặp vào cả Thứ 3, Thứ 4, Thứ 5, Thứ 6!

## 4. Lesson
1. **Quy tắc bắt buộc khi dùng `STRING_AGG` trong T-SQL**: Luôn ép kiểu biểu thức đầu vào sang `NVARCHAR(MAX)` **bên trong** hàm `STRING_AGG`: `STRING_AGG(CAST(c.name AS NVARCHAR(MAX)), N', ')` — đảm bảo không bao giờ gãy lỗi `8000 bytes` trên bất kỳ schema lớn nào.
2. **Công thức tính `Daily Delta` chính xác trên DMV bay hơi**:
   - Lưu lại cả giá trị tích lũy thô (`raw_total_exec`, `raw_total_cpu_us`, `raw_total_elapsed_us`, `raw_total_reads`) lẫn mốc **`cached_time`** tại mỗi lần chụp `00:00`.
   - Khi tính số liệu thực chạy của ngày `T` từ hai bản chụp `T-1` và `T`:
     - Nếu `T.cached_time <= (T-1).snapshot_time` **VÀ** `T.raw_total_exec >= (T-1).raw_total_exec` (cùng một vòng đời Plan chưa bị xóa cache): **`Delta(T) = T.raw_total_* - (T-1).raw_total_*`**.
     - Nếu `T.cached_time > (T-1).snapshot_time` **HOẶC** `T.raw_total_exec < (T-1).raw_total_exec` (Plan đã được biên dịch lại trong ngày `T`, ví dụ sau khi áp bản vá tối ưu!): **`Delta(T) = T.raw_total_*`** (và nếu cần độ chính xác cao hơn ở máy có `PLE` quá thấp hay bị evict cache nhiều lần trong ngày, kết hợp đọc thêm từ `sys.query_store_runtime_stats` vốn không bị mất khi xóa Plan Cache).
3. **Đơn giản hóa kiến trúc lịch chạy & Bảo vệ ổ Root Linux**: Chạy đúng 1 mốc chuẩn `00:00:00` qua `systemd timer` với tài khoản SQL chỉ đọc riêng biệt, lưu thông tin kết nối trong tệp môi trường bảo mật phía server và đặt toàn bộ mã nguồn/dữ liệu trên phân vùng dữ liệu chuyên dụng (không bao giờ đặt trên ổ Root OS dung lượng nhỏ).

## 5. Evidence (Verified & Sanitized)
- Sau khi sửa `CAST(... AS NVARCHAR(MAX))` và chuẩn hóa thuật toán Delta `00:00:00`: bộ thu thập quét trọn 5 máy chủ SQL Server (`~1,874` đối tượng/đêm) hoàn tất chỉ trong **`14 – 17 giây`** với `0` lỗi suốt các tuần vận hành liên tiếp, cung cấp số liệu đối chiếu từng ngày `Thứ 2 -> Thứ 6` chính xác cho toàn bộ các đợt nghiệm thu tối ưu Store.

## 6. Confidence
- **High (`VERIFIED`)**: Đã vận hành thực tế liên tục qua nhiều kỳ kiểm toán ngày và tuần.

## 7. Limitations
- Bản chụp DMV mỗi `24 giờ` một lần vẫn có thể bỏ sót phần số liệu *trước thời điểm recompile trong cùng ngày đó* (ví dụ từ `00:00` đến `14:00` chạy bản cũ tốn 10 giờ CPU, lúc `14:00` chạy `ALTER PROCEDURE` xóa thống kê cũ trong `dm_exec_procedure_stats`, thì lúc `00:00` đêm chỉ ghi nhận phần từ `14:00` đến `24:00` của bản mới). Để không mất nửa ngày đầu khi có đợt deploy giữa ngày, cần chụp nhanh 1 snapshot trước khi chạy `ALTER PROCEDURE` hoặc bật Query Store làm nguồn đối chiếu bổ sung.
