<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-12 — Bài Học Thất Bại Khi Ép Xả Cache Trình Duyệt Từ Xa Bằng `Clear-Site-Data` Trên iOS/WAN Và Chiến Lược Cache TTL Chuẩn Cho SPA

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt — **ghi nhận trung thực phương án khắc phục từng thất bại/gây tác dụng ngược phải Rollback**)*
- **Domain**: `Nginx HTTP Caching`, `iOS Safari / WebView Cache`, `Clear-Site-Data Header Pitfall`, `SPA Asset Lifecycle`

## Cue
Khi sau một đợt cập nhật ứng dụng SPA hoặc điều chỉnh proxy, một số thiết bị người dùng (đặc biệt trên iOS Safari / trình duyệt di động) vẫn bị treo cứng ở màn hình sau đăng nhập do lưu giữ bản cache cũ của `index.html` / JS bundle, và quản trị viên cân nhắc giải pháp "ép xóa sạch cache trình duyệt từ xa từ phía máy chủ Nginx" bằng header `Clear-Site-Data: "cache"`.

## Context
Ứng dụng bệnh án điện tử SPA (`~8 MB` tổng dung lượng các gói `.js`, `.css`, font có mã hash theo bản dựng) gặp hiện tượng một số máy khách (bao gồm thiết bị iOS và kết nối từ IP mạng di động/cáp quang bên ngoài) bị treo sau khi đăng nhập do cache cũ trên trình duyệt xung đột. Để tránh việc hướng dẫn từng người dùng xóa dữ liệu Safari thủ công trên iOS, giải pháp gắn header `Clear-Site-Data: "cache"` có điều kiện từ máy chủ Reverse Proxy đã được thử nghiệm.

## Hypotheses
1. **H1 (Giả thuyết ban đầu — Đã thất bại trong thực tế)**: Gửi `Clear-Site-Data: "cache"` trên phản hồi từ Nginx sẽ giúp trình duyệt của người dùng tự động dọn sạch bộ nhớ đệm cũ một lần rồi vào trang mượt mà.
2. **H2 (Nguyên nhân gây tác dụng ngược trên mạng thực tế)**:
   - Theo đặc tả W3C, khi trình duyệt nhận `Clear-Site-Data: "cache"`, nó phải **khóa và quét xóa toàn bộ ổ đĩa HTTP cache của origin đó trước khi hoàn tất xử lý phản hồi**, đồng thời buộc mọi lần mở lại phải kéo mới toàn bộ `~8 MB` bundle JS qua mạng WAN!
   - Trên Safari/iOS hoặc khi điều kiện gắn header kích hoạt lặp lại ở bước redirect đăng nhập, trình duyệt rơi vào trạng thái xóa đi tải lại nặng nề khiến chính IP của Owner từ bên ngoài vẫn không vào được hoặc treo lâu `10–20 giây`!
3. **H3 (Chiến lược phân tầng TTL bền vững không cần `Clear-Site-Data`)**: Tách biệt hoàn toàn chính sách cache giữa **tệp HTML điều phối** và **tài nguyên tĩnh có mã hash**.

## Lesson
- **Ghi nhớ bài học thất bại**: **Không sử dụng `Clear-Site-Data: "cache"` trên Reverse Proxy sản xuất cho ứng dụng SPA nặng (`5–15 MB` JS)!** Ngay khi kiểm chứng từ IP người dùng thật thấy phản tác dụng, phải **rollback gỡ bỏ ngay lập tức** về trạng thái sạch (`verify_rollback_clean`).
- **Công thức Cache 2 Tầng Chuẩn Mực Cho SPA**:
  1. **Tệp khung HTML (`index.html`, `/`, và JSON cấu hình runtime như `appconfig.json`)**: Bắt buộc đặt `Cache-Control: no-store, no-cache, must-revalidate` (`0 giây`). Tệp này chỉ nặng vài KB nên tải lại tốn `< 20ms`, đảm bảo mỗi khi Dev phát hành bản mới (đổi mã hash tệp `.js`), mọi điện thoại iOS/Android đều biết tên tệp `.js` mới ngay lập tức!
  2. **Tệp `.js`, `.css`, font có gắn mã băm phiên bản trong tên tệp (`main.<hash>.js`)**: Không cần đặt tới `1 năm` (`31.536.000s` — quá dài nếu chẳng may trong quy trình build có 1 tệp phụ quên gắn hash!), mà đặt mức cân bằng tối ưu **`7 ngày` (`max-age=604800`)** (kèm nén `gzip`/`brotli` tĩnh): đủ để suốt cả tuần làm việc điện thoại không phải tải lại `8 MB` qua 4G mỗi lần đăng nhập, trong khi nếu có tệp sót hash thì rủi ro cũng tự hết hạn ngắn hạn và không bao giờ tốn kém như không có cache.

## Evidence
- Kiểm chứng trực tiếp từ IP thực tế của Owner ngoài Internet: khi bật cơ chế ép xả cache từ xa, truy cập vẫn bị kẹt/lỗi; ngay sau khi rollback bỏ hoàn toàn cơ chế xóa cache từ máy chủ và áp dụng chính sách `0s (no-store)` cho HTML/runtime-config + `7 ngày` cho hashed `.js/.css` đồng bộ trên cả tầng biên và tầng nội bộ, phiên đăng nhập từ IP của Owner vào thẳng màn hình chính ổn định.

## Confidence
`HIGH` — Bài học thực chứng trực tiếp từ một phương án không hiệu quả đã được phát hiện, rollback an toàn và thay thế bằng kiến trúc cache chuẩn xác.

## Limitations
- Với những thiết bị iOS đã lỡ lưu `index.html` cũ với `max-age` dài *trước khi* máy chủ chuyển sang `no-store`, trình duyệt sẽ không hỏi lại máy chủ cho tới khi hết hạn bản cache HTML cũ đó hoặc người dùng kéo làm mới trang (`Pull-to-Refresh` / xóa dữ liệu riêng trang web đó trong *Cài đặt -> Safari -> Nâng cao -> Dữ liệu trang web*). Không có header HTTP nào từ máy chủ có thể tác động tới một trình duyệt thậm chí chưa gửi request lên máy chủ!
