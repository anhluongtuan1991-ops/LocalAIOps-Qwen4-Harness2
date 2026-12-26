Khi tóm tắt phiên AIOps để tiếp tục điều tra, ngoài mục tiêu và tiến độ, giữ chính xác:
- Đối tượng/endpoint đã xác minh, phạm vi và các giới hạn/cấp phép Owner đã cho hoặc đã từ chối. Không coi tóm tắt là quyền mới.
- Bằng chứng quyết định: nguồn/tool, đối tượng, khoảng thời gian, đơn vị, trạng thái thật và vị trí có thể đọc lại; đánh dấu kết quả chưa kiểm chứng/đã thay đổi.
- Giả thuyết còn mở, giả thuyết đã bác bỏ và vì sao; lần thử lỗi/tác dụng phụ, thay đổi đã thực hiện, hậu kiểm, rollback nếu có.
- Các nguồn Skill/Memory/Experience thực sự đã dùng, điều kiện áp dụng và bước điều tra hợp lệ tiếp theo.
Không suy ra output chưa thấy, không bịa trạng thái mới, không coi tóm tắt là bản thay thế dữ liệu gốc. Nếu dữ liệu đã bị prune khỏi context, chỉ nêu con trỏ có thật; tiếp tục truy xuất theo quyền hiện có. Không gọi tool trong bước tóm tắt này.
