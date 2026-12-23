<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-03 — Giải cứu máy chủ sập Buffer Pool (`PLE = 12 giây`) do cụm màn hình LCD gọi số quét `1,036 TB` RAM/tuần gây văng đĩa dây chuyền

- **Experience ID**: `EXP-SQL-03`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: Buffer Pool Churn / `PLE` Collapse / High-Frequency Polling Optimization

## 1. Cue
- Nhiều phân hệ khác nhau (kể cả thủ tục đăng nhập SSO nhẹ và tiến trình đồng bộ nền) trên cùng một máy chủ SQL Server đột nhiên chịu hàng trăm nghìn lượt **đọc đĩa vật lý (`physical_reads` / `PAGEIOLATCH_SH`) kéo dài `10 – 50 giây`**, đi kèm chỉ số **`Page Life Expectancy (PLE)` tụt xuống mức báo động đỏ `12 – 49 giây`**.

## 2. Context
- Trên node `REPLICA-REPORT-NODE` (vừa phục vụ hàng chục màn hình tivi LCD gọi số sảnh khám bệnh QMS, vừa nhận lưu lượng đăng nhập ứng dụng di động qua VIP phụ), người dùng phàn nàn đăng nhập lúc được lúc treo `40–50 giây`.

## 3. Hypotheses
- **H1**: Hệ thống lưu trữ ổ cứng/SAN bị suy giảm phần cứng. $\rightarrow$ *Kiểm tra tổng băng thông đọc: ổ đĩa đang phải gánh lượng đọc khổng lồ liên tục do trang dữ liệu không trụ nổi trong RAM quá 15 giây (`PLE = 12–49s`), không phải lỗi hỏng đĩa.*
- **H2**: Chính thủ tục đăng nhập là nguyên nhân duy nhất làm sập RAM. $\rightarrow$ *Kiểm tra tổng `total_logical_reads` toàn máy chủ trong 5 ngày: thủ phạm số 1 rút cạn Buffer Pool là **cụm 5 Stored Procedures màn hình LCD gọi số phòng khám & tiếp nhận** được tivi tự động gọi lặp mỗi vài giây, quét tổng cộng **`1,036 TB` bộ nhớ và đốt `533.8 giờ` CPU trong 5 ngày**, liên tục đẩy bảng danh mục bệnh nhân (`1.79 GB`) khỏi RAM!* $\rightarrow$ **XÁC NHẬN H2**.

## 4. Lesson
1. **Hiệu ứng nạn nhân chéo qua Buffer Pool (`Collateral Disk Thrashing`)**: Khi `PLE` tụt xuống `< 60 giây`, một truy vấn ở phân hệ A dù chỉ quét bảng `1.8 GB` vốn dĩ nằm gọn trong RAM (`< 0.5s` đọc RAM) sẽ bị biến thành `176,000+` lượt đọc đĩa vật lý ngẫu nhiên (`40 – 50 giây`!). Muốn chữa dứt điểm `PAGEIOLATCH` toàn máy, phải diệt nhóm đối tượng đứng đầu **`execution_count * avg_logical_reads`**.
2. **Tối ưu Zero-Index cho màn hình LCD tần suất cao**: Các màn hình gọi số chỉ cần dữ liệu tiếp nhận **của ngày hiện tại** tại đúng khu vực/phòng khám đang hiển thị. Thay vì quét bảng lịch sử nhiều triệu dòng rồi ghép chuỗi `FOR XML PATH` lặp trên từng dòng, cô lập ngay tập phiếu tiếp nhận trong ngày `[StartOfToday, StartOfTomorrow)` bằng vị từ SARGable vào bảng tạm `#TodayQueue` có khóa chính gọn nhẹ rồi mới tổng hợp trạng thái gọi số.

## 5. Evidence (Verified & Sanitized)
- **Trước tối ưu**: Cụm 5 Store QMS/Dashboard chạy `1.9 giây – 10.9 giây/lần`, tiêu thụ `1,036 TB` Logical Reads và `517.5 – 533.8 giờ` CPU/tuần; `PLE` máy chủ chạm đáy `12 – 49 giây`.
- **Sau tối ưu Zero-Index (kiểm chứng đối soát khớp `100%` từng mã màn hình LCD và theo dõi trọn tuần kế tiếp)**:
  - Thời gian chạy các Store LCD giảm từ `1.9s – 10.9s` xuống **`5.69 ms – 47.9 ms`** (`physical_reads = 0`, giảm `96% – 99.9%` Logical Reads).
  - Kết hợp tối ưu luồng đồng bộ trên cùng máy chủ, tổng CPU tuần của `REPLICA-REPORT-NODE` giảm **`-88.8%` (`517.5 giờ` xuống `58.2 giờ`, các ngày ổn định chỉ còn `2.2 – 7.8 giờ/ngày`)** và **`PLE` tăng vọt từ `32 giây` lên `28,279 – 35,957 giây` (`> 8 – 10 giờ`)**!

## 6. Confidence
- **High (`VERIFIED`)**: Xác nhận qua đối chiếu dữ liệu trước/sau ở cả cấp từng Store lẫn chỉ số vĩ mô `PLE` và tổng giờ CPU tuần của toàn máy chủ.

## 7. Limitations
- Khi chặn cứng biên ngày trong ngày `[StartOfToday, StartOfTomorrow)` cho màn hình LCD sảnh chờ, phải xác nhận rõ với nghiệp vụ xem có ca khám cấp cứu/ca trực đêm nào bắt đầu lúc `23:50` hôm trước vắt qua `00:10` hôm sau cần hiển thị hay không để lùi biên an toàn nếu cần.
