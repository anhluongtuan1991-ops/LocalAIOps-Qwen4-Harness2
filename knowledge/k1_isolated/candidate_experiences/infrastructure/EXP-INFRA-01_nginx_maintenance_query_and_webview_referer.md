<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-01 — Trang Bảo Trì Nginx Chặn Nhầm URL Có `?query` Và Làm Vỡ Tài Nguyên Phụ Thuộc Trên Mobile/WebView

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt; không phải kết quả tự sinh từ Selection/Reflection của Harness²)*
- **Domain**: `Nginx Reverse Proxy`, `HTTP URI/Query Semantics`, `Browser Referrer-Policy`, `Client IP Trust`

## Cue
Khi cấu hình Nginx mở ngoại lệ (bypass trang bảo trì, IP restriction hoặc custom routing) cho một đường dẫn deep-link cụ thể có tham số truy vấn (`?token=...&signature=...`), nhưng người dùng mở link từ mạng di động/Internet hoặc trình duyệt nhúng (Safari, Zalo WebView) vẫn bị rơi vào trang bảo trì hoặc chỉ tải được khung HTML trắng rồi báo lỗi cú pháp JavaScript.

## Context
Cổng Reverse Proxy biên đang bật chế độ bảo trì đối với Internet (`error_page 503 =200 @maintenance`), chỉ cho phép mạng nội bộ và mở ngoại lệ công khai cho đường dẫn xem kết quả có chữ ký số `https://imaging.example.org/ris/his/viewer?serviceID=<id>&name=<tok>&expire=<ts>&signature=<hmac>`. Từ mạng nội bộ mở bình thường, nhưng người dùng ngoài Internet bị chặn hoặc trắng trang.

## Hypotheses
1. **H1 (Chặn tại Firewall/WAF phía trước Nginx)**: Gói tin từ Internet bị rớt trước khi chạm tới vhost Nginx.
2. **H2 (Sai biến `$request_uri` khi ghép với neo `(/|$)`)**: Rule `if ($request_uri ~* "^/ris/his/viewer(/|$)")` giả định sau `viewer` là `/` hoặc cuối chuỗi `$`, trong khi `$request_uri` chứa nguyên phần `?serviceID=...` nên ký tự kế tiếp là `?`.
3. **H3 (Đứt tài nguyên `.js`/API tầng 2 do chính sách cắt `Referer`)**: Sau khi tải HTML gốc, trình duyệt gọi tiếp `/ris/his/assets/app.js` và `/api/study-meta`. Khi trình duyệt di động áp `strict-origin-when-cross-origin`, header `Referer` bị cắt mất phần path chỉ còn `https://imaging.example.org/`, làm điều kiện bypass dựa trên `$http_referer` thất bại.
4. **H4 (Hỏng trình thông dịch JS và nhiễm cache do `error_page 503 =200`)**: Trả nội dung HTML bảo trì kèm mã `200 OK` cho tệp `.js` khiến trình duyệt cố parse HTML như JavaScript (`Unexpected token '<'`) và lưu đệm phản hồi lỗi nếu thiếu `Cache-Control: no-store`.
5. **H5 (Lỗ hổng giả mạo `X-Forwarded-For`)**: Kiểm tra regex trực tiếp trên `$http_x_forwarded_for` mà không cấu hình `set_real_ip_from` cho phép client bên ngoài tự chèn header để vượt bảo trì.

## Lesson
- Luôn dùng biến `$uri` (đã tách bỏ `?args` và chuẩn hóa đường dẫn) thay vì `$request_uri` khi so khớp tiền tố/đường dẫn URL trong khối `map` + `geo` ở cấp `http {}` (tránh chuỗi `if` lồng nhau trong `location {}`).
- Không bao giờ mở ngoại lệ chỉ cho URL HTML gốc hoặc chỉ dựa vào đường dẫn trong `$http_referer` cho một ứng dụng SPA: phải mở đồng bộ đường dẫn bundle tĩnh liên quan hoặc cấp cookie phiên phạm vi hẹp/ngắn hạn (`HttpOnly; Secure; SameSite=Lax`) ngay tại entrypoint hợp lệ để các XHR/asset phụ thuộc đi qua ổn định trên mọi WebView.
- Chỉ áp dụng `error_page 503 =200` kèm `Cache-Control: no-store, no-cache, must-revalidate` cho request điều hướng HTML; các route `.js/.css` và `/api/*` khi bảo trì phải trả đúng mã `503` chuẩn. Luôn giải mã IP thật bằng `set_real_ip_from <trusted_cidr>; real_ip_recursive on;`.

## Evidence
- Trong `access.log` của Nginx, request `GET /ris/his/viewer?serviceID=...` từ IP di động xuất hiện với mã `200` và số byte phản hồi khớp chính xác kích thước tệp `maintenance.html` (bác bỏ H1, xác nhận Nginx tự chặn).
- Thử nghiệm ma trận `curl` chứng minh: thêm `/` trước `?` giúp HTML gốc qua được H2, nhưng các request `.js` kế tiếp với `Referer: https://imaging.example.org/` (chỉ còn origin) lập tức nhận thân HTML bảo trì với mã `200` (xác nhận H3 và H4). Sau khi chuyển sang `geo` + `map` trên `$uri`, tách mã `503` cho API/JS và khóa `set_real_ip_from`, cả 5 kịch bản kiểm chứng (deep-link có `?query`, tài nguyên `.js`, chặn trang chủ `/`, trả `503` cho API không phiên, và chặn giả mạo `X-Forwarded-For`) đều đạt `100%`.

## Confidence
`HIGH` — Đã kiểm chứng trực tiếp trên cấu hình vhost thực tế, đối chiếu byte-size trong `access.log` và tái lập qua bộ kiểm thử ma trận 5 trường hợp.

## Limitations
- Áp dụng cho Nginx / OpenResty / Nginx Proxy Manager (`1.18+`).
- Nếu ứng dụng Viewer tải thêm tài nguyên từ một tên miền thứ hai khác hoàn toàn (ví dụ `imaging-cdn.example.org`), cookie cùng domain sẽ không tự gửi sang nếu không đặt phạm vi domain phù hợp hoặc cấu hình rule đồng bộ trên cả vhost tài nguyên đó.
