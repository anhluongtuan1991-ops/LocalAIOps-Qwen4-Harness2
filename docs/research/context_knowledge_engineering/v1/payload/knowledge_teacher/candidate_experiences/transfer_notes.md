# Hai chú giải chuyển giao theo cơ chế
PROVENANCE: research_annotation; không phải case Teacher mới, không phải local_ai_learned; không tự admission. Đọc case nguyên bản để kiểm tra chi tiết. Hai giả thuyết tổng quát dưới đây là đề xuất từ nghiên cứu, chưa tái hiện trên Qwen4/runtime.

## EXP-INFRA-12 — Hệ quả của biện pháp chữa triệu chứng tại client
Nguồn: [case gốc](./infrastructure/EXP-INFRA-12_remote_clear_site_data_cache_backfire_and_rollback.md). IDE ghi lại việc buộc xóa cache từ proxy không giải quyết treo iOS/WAN, phải rollback và đổi cache policy; không có raw trace trong đợt nghiên cứu này để xác minh nguyên nhân trình duyệt cụ thể.

**Cơ chế tái sử dụng:** một biện pháp vô hiệu hóa cache có thể tăng chi phí tải, khiến lỗi trầm trọng hơn; lớp HTML/manifest điều phối và assets bất biến có vòng đời khác nhau. Trong hệ thống dùng CDN/service worker, phải xem toàn bộ chuỗi cache, redirect, release consistency và request có thật. Không tự khẳng định trình duyệt khóa hoặc dọn toàn bộ HTTP cache theo một cách nhất định; phụ thuộc hỗ trợ browser và cách triển khai.

**Cách AI vận dụng:** khi người dùng chỉ thấy treo/trắng sau deploy, phân biệt release mismatch, cache, response HTML sai content-type, backend auth và network bằng dữ kiện mới. Chỉ kiểm tra hop phù hợp, đánh giá hiệu quả theo cohort/client/thời gian. TTL 0/7 ngày và kích thước bundle là thông tin lịch sử, không phải chính sách chung. Có thể chọn revalidation, fingerprint/immutable assets, release giữ assets cũ hoặc phương án khác tùy điều kiện; thay đổi phải theo quyền. Nếu thử không cải thiện, ghi lại tác dụng phụ và kiểm chứng rollback.

## EXP-SQL-13 — Tầm nhìn đường hầm và phụ thuộc giao dịch
Nguồn: [case gốc](./sqlserver/EXP-SQL-13_misdiagnosis_tunnel_vision_on_cross_db_insert_failure.md). IDE ghi lại điều tra ban đầu chỉ nhìn DB ghi chính không phát hiện DB log đi kèm bị đầy. Đây là kết quả Teacher báo cáo, không phải dữ kiện phiên hiện tại.

**Cơ chế tái sử dụng:** thao tác nghiệp vụ có thể chạm nhiều đối tượng qua trigger, procedure, synonym, dynamic SQL, audit, linked server, TempDB hoặc resource chung. Tên đối tượng xuất hiện tại UI không xác định biên nhân quả của giao dịch.

**Cách AI vận dụng:** từ full error, thời gian, statement/procedure và metadata được cấp quyền, xây giả thuyết phụ thuộc. Kiểm tra lỗi/resource tại các thành phần liên quan trong scope; metadata không hiện dependency động không đủ để loại trừ. Nếu chứng cứ đòi hỏi nhìn rộng hơn, lấy phạm vi Owner đã cấp hoặc xin thêm đúng quyền cần thiết; không quét/đọc tất cả DB mặc định. Nếu bị chặn, nêu rõ phần chưa loại trừ. Chỉ kết luận nguyên nhân DB phụ khi có bằng chứng mới liên kết đúng giao dịch, không chỉ thấy tình trạng "đầy" ở một DB khác.
