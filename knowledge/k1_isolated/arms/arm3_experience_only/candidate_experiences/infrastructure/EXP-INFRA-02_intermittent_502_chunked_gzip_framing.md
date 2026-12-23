<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-02 — Lỗi `502 Bad Gateway` Ngắt Quãng Dù Probe `HEAD /health` Vẫn `200 OK`: Đứt Khung HTTP/1.1 Chunked Gzip Từ Một Node Upstream

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt; không phải kết quả tự sinh từ Selection/Reflection của Harness²)*
- **Domain**: `HAProxy`, `Nginx`, `HTTP/1.1 Transfer-Encoding: chunked`, `gzip`, `Raw TCP Socket Diagnostics`

## Cue
Khi người dùng phản ánh trắng trang hoặc lỗi `502 Bad Gateway` ngắt quãng (`1%–5%` lưu lượng) trên các API trả JSON cấu hình lớn, trong khi mọi công cụ kiểm tra sức khỏe tự động (`HEAD /`, `GET /health`, `curl -I`) đều báo `200 OK` 100% và thời gian phản hồi của các dòng lỗi `502` rất ngắn (`< 150ms`).

## Context
Cổng thông tin SPA gọi endpoint khởi tạo cấu hình lớn (`/AbpUserConfiguration/GetAll`) đi qua chuỗi `Nginx -> HAProxy -> Pool nhiều node ứng dụng`. Biểu đồ tổng hợp chỉ thấy tỷ lệ `502` nhỏ rải rác, các lần thử `curl -I` thủ công vào VIP cân bằng tải đều trả `200 OK`, nhưng trình duyệt người dùng thỉnh thoảng trắng trang kèm lỗi `ERR_INCOMPLETE_CHUNKED_ENCODING` / `502`.

## Hypotheses
1. **H1 (Nghẽn xử lý hoặc timeout CSDL ở backend)**: Sẽ sinh mã `504 Gateway Timeout` với thời gian chờ `Tr` chạm ngưỡng `timeout server` (`30s–60s`), không thể nổ lỗi ở `< 100ms`.
2. **H2 (Lỗi cục bộ trên một node cụ thể trong pool đóng kết nối sớm hoặc gửi khung HTTP sai chuẩn)**: Log HAProxy sẽ tập trung lỗi vào một `server_name` với cờ kết thúc `SH--` (server đóng TCP đột ngột khi đang truyền header/data) hoặc `PH--` (HAProxy chặn phản hồi vi phạm cú pháp HTTP).
3. **H3 (Lỗi chỉ kích hoạt khi đồng thời có `Accept-Encoding: gzip` và payload đủ lớn để phân mảnh `Transfer-Encoding: chunked`)**: Các lệnh `HEAD` hoặc `/health` trả body rỗng/nhỏ không nén nên hoàn toàn đi vòng qua nhánh code nén chunked bị lỗi trên node đó.

## Lesson
- Khi thấy `502` có tổng thời gian `Ta < 150ms`, **tuyệt đối không đi tăng timeout hay tìm slow query DB**. Bước đầu tiên phải là nhóm số lượng `502` theo từng `(backend, server)` và mã trạng thái kết thúc `%tsc` trên log HAProxy để tách lỗi phần tử đơn lẻ khỏi lỗi toàn cụm.
- Dùng lệnh chỉ đọc `show errors` qua HAProxy Unix stats socket (`level operator`) để đọc trực tiếp byte offset và lý do bộ phân tích HTTP của HAProxy từ chối gói tin từ backend.
- Không bao giờ dùng `curl -I` (`HEAD`) để chứng minh một node backend không bị lỗi truyền tải! Phải kiểm tra bằng request `GET` thật có kèm `Accept-Encoding: gzip` ở mức raw TCP socket để xác minh mọi khối `<hex_size>\r\n<data>\r\n` được đóng đúng bằng chunk kết thúc `0\r\n\r\n` và không gửi kèm trái phép header `Content-Length` (theo RFC 9112 Section 7.1).

## Evidence
- Phân rã log HAProxy chỉ ra `>90%` lỗi `502` dồn vào một node backend duy nhất với cờ `SH--`/`PH--` và `Ta < 90ms` (bác bỏ H1).
- `show errors` trên HAProxy stats socket ghi nhận lỗi khung phản hồi ở offset `>32 KB`. Kịch bản Python kết nối raw TCP socket gửi `GET ... Accept-Encoding: gzip` trực tiếp vào cổng node nghi vấn chứng minh luồng byte bị đóng `EOF` trước khi xuất khối kết thúc `0\r\n\r\n`. Sau khi cô lập/khắc phục worker lỗi, bật缓冲 `proxy_buffering on` phù hợp và nâng cấp healthcheck L7 có kiểm tra đọc thân phản hồi, chuỗi 200 lượt kiểm định raw chunk đạt `100%` hợp lệ và bộ đếm `show errors` đứng yên ở `0` lỗi mới.

## Confidence
`HIGH` — Đã xác minh trực tiếp qua log HAProxy, bộ đệm `show errors` và trình phân tích khung hex mức byte (`http11_chunked_gzip_inspector.py`).

## Limitations
- Áp dụng cho kết nối upstream chạy `HTTP/1.1` (HAProxy `2.x+`, Nginx `1.18+`). Với upstream chạy thuần `HTTP/2` (`h2c`/`h2`), cơ chế đóng khung dùng binary `DATA` frames thay cho `Transfer-Encoding: chunked`.
- Truy vấn `show errors` yêu cầu quyền đọc trên Unix socket của HAProxy (nên cấu hình socket riêng ở quyền `level operator` thay vì cấp `level admin` cho script chẩn đoán).
