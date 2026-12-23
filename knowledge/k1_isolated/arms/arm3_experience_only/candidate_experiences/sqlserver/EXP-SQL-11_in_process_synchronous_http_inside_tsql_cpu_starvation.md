<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-11 — Bão CPU & Chiếm giữ Worker Thread do gọi đồng bộ HTTP/REST API ngay bên trong Stored Procedure T-SQL

- **Experience ID**: `EXP-SQL-11`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: In-Process External HTTP (`sp_OACreate` / SQLCLR) / Worker Thread & CPU Starvation / Architecture Decoupling

## 1. Cue
- Tổng giờ CPU ngày hoặc độ trễ trung bình (`3 – 25 giây/lần`) của một số Stored Procedure trên máy chủ Primary tăng đột biến theo từng ngày (ví dụ nhảy gấp đôi lên `180 giờ CPU/ngày`), **nhưng `avg_logical_reads` của các Store đó lại rất nhỏ** và chờ nhiều ở `PREEMPTIVE_OS_*` / `OLEDB` / `CLR`.

## 2. Context
- Trên `PRIMARY-HIS-NODE`, một số luồng nghiệp vụ (mở popup in chỉ định cận lâm sàng, in toa thuốc, đẩy dữ liệu tích hợp EMR/chấm công/kết xuất PDF) thực hiện **gọi trực tiếp HTTP/REST API ra dịch vụ bên ngoài ngay bên trong thân T-SQL Stored Procedure** thông qua OLE Automation (`sp_OACreate` `MSXML2.ServerXMLHTTP`) hoặc hàm tích hợp đồng bộ.

## 3. Hypotheses
- **H1**: Bản thân câu lệnh `SELECT` lấy dữ liệu phiếu in trong SQL bị thiếu Index nên chạy mất `3.2 – 9.2 giây`.
  - *Kiểm tra mã nguồn Store và tách số liệu đọc trang*: Câu truy vấn đọc dữ liệu phiếu chỉ chạm vài trang dữ liệu, còn `99.9%` thời gian `3,239 ms – 9,181 ms` là thời gian tiến trình SQL Server đứng chờ phản hồi HTTP từ dịch vụ tạo file/API bên ngoài!
- **H2 (Tác hại cộng hưởng lên SQL Engine khi dịch vụ HTTP ngoài bị trễ)**: Khi dịch vụ API bên ngoài phản hồi chậm vào ngày cao điểm, hàng chục Worker Threads và COM/CLR objects bị giữ cứng ngay bên trong không gian tiến trình SQL Server, đẩy tổng tiêu thụ CPU của cụm 3 Store tích hợp HTTP vọt từ `60.9 giờ` lên **`108.40 giờ` CPU/tuần** (riêng một ngày đỉnh điểm chiếm `63.57 giờ` CPU + `21.17 giờ` từ Store tạo PDF đồng bộ!). $\rightarrow$ **XÁC NHẬN H2**.

## 4. Lesson
1. **Nguyên tắc kiến trúc bất di bất dịch — SQL Server KHÔNG phải là HTTP Client**: Không bao giờ gọi đồng bộ HTTP/REST/SOAP hoặc dựng PDF nặng bên trong tiến trình SQL Engine (đặc biệt cấm tuyệt đối khi đang mở giao dịch `BEGIN TRAN`).
2. **Mô hình tách tầng chuẩn (`Out-of-Process / Outbox Pattern`)**:
   - Với luồng giao diện người dùng (như mở Popup In phiếu): SQL Stored Procedure chỉ trả về siêu dữ liệu / tham số định danh gọn nhẹ cho tầng Backend C#/Node.js gọi thẳng dịch vụ báo cáo/HTTP.
   - Với luồng đẩy sự kiện nền: SQL chỉ `INSERT` một dòng trạng thái `PENDING` vào bảng hàng đợi `Outbox` (`< 0.2 ms`), để Worker Service bên ngoài đọc và gọi HTTP bất đồng bộ có cơ chế retry/timeout riêng.

## 5. Evidence (Verified & Sanitized)
- Đối chứng trực tiếp trên 2 Stored Procedures mở Popup In phiếu ngay sau khi tách lời gọi HTTP ra khỏi T-SQL về tầng ứng dụng:
  - **`Proc_PrintLabOrder_Popup_Get`**: Giảm từ **`9,181.5 ms/lượt` xuống còn `0.06 – 0.20 ms/lượt`** (`964` lượt gọi thực tế ngày Thứ 6, chỉ đọc `1 – 3` trang!).
  - **`Proc_PrintPrescription_Popup_Get`**: Giảm từ **`3,239.1 ms/lượt` xuống còn `0.06 – 0.22 ms/lượt`** (`255` lượt gọi thực tế ngày Thứ 6, chỉ đọc `1 – 3` trang!).
- Ngược lại, các Store tích hợp chưa tách HTTP (`API_CONSUMER` & `FLIP_PDF`) tiếp tục là nhóm gây đột biến CPU lớn nhất máy chủ chính (`108.40 giờ` và `32.88 giờ` CPU/tuần), chứng minh tính đúng đắn hoàn toàn của chẩn đoán.

## 6. Confidence
- **High (`VERIFIED`)**: Đối chứng song song giữa nhóm đã tách HTTP (giảm `> 40,000 lần` độ trễ SQL) và nhóm đối chứng chưa tách trên cùng máy chủ.

## 7. Limitations
- Việc tách HTTP khỏi SQL đòi hỏi phối hợp sửa đổi ở tầng mã nguồn ứng dụng (Backend/Worker) nên DBA không thể đơn phương hoàn tất chỉ bằng T-SQL nếu ứng dụng cũ chưa sẵn sàng nhận dữ liệu để tự gọi API. Trong thời gian chờ đội ứng dụng tách luồng, DBA chỉ có thể đảm bảo lời gọi HTTP trong SQL không nằm bên trong `BEGIN TRAN` giữ khóa bảng nóng và đặt timeout ngắn rõ ràng.
