<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-13 — [Bài học Chẩn đoán Sai Bước 1 & Phục hồi] Bẫy "Tầm nhìn đường hầm" khi điều tra lỗi bảng `USERS` không `INSERT` được mà bỏ sót `LogDB` đầy trên cùng máy chủ

- **Experience ID**: `EXP-SQL-13`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: Failure Analysis / Diagnostic Tunnel Vision / Cross-Database Write Dependencies

## 1. Cue
- Người vận hành báo sự cố khẩn ban đêm: *"Kiểm tra trên máy chủ X, Database `IdentityDB` sao bảng `IDENTITY.USERS` không `INSERT` được?"*.

## 2. Context
- Lúc đêm khuya, luồng tạo/đồng bộ tài khoản người dùng trên máy chủ `IDENTITY-SQL-HOST` bị lỗi không thêm mới được bản ghi. Người dùng chỉ nêu tên Database chính `IdentityDB` và tên bảng `[IDENTITY].[USERS]`.

## 3. Hypotheses & Sai sót Thực tế Ở Bước 1
- **H1 (Sai lầm thực tế ở Lượt 1 — Tunnel Vision)**: AI chỉ tập trung kiểm tra cấu trúc cột, ràng buộc khóa, quyền và dung lượng file của **đúng bảng `[IDENTITY].[USERS]` và đúng Database `IdentityDB`**, thấy `IdentityDB` vẫn còn trống và không khóa, dẫn đến nhận định bước 1 không trúng nguyên nhân gốc (Owner phản hồi ngay: *"sai rồi?"*).
- **H2 (Mở rộng tầm nhìn toàn Instance ở Lượt 2)**: Mở rộng kiểm tra toàn bộ các Database khác nằm trên cùng instance `IDENTITY-SQL-HOST` và các luồng ghi nhật ký đi kèm thao tác người dùng $\rightarrow$ phát hiện máy chủ có Database nhật ký đi kèm **`LogDB`** đang bị nghẽn/đầy dung lượng log, làm gãy giao dịch khi luồng nghiệp vụ/trigger ghi đồng thời bản ghi người dùng và bản ghi audit log! $\rightarrow$ **XÁC NHẬN H2**.

## 4. Lesson
1. **Chống "Tầm nhìn đường hầm" (`Anti-Tunnel-Vision Rule`) cho mọi sự cố lỗi Ghi (`INSERT/UPDATE/DELETE` thất bại)**:
   - Người báo sự cố chỉ nhìn thấy tên bảng hiển thị ở thông báo tầng giao diện/API đầu tiên, nhưng trong SQL Server một thao tác ghi thường kéo theo **Trigger, Thủ tục con, Bảng Audit sang Database `LogDB` kế bên, hoặc `TempDB`**.
   - **Quy tắc bắt buộc ngay ở Truy vấn Chẩn đoán Số 1**: Không bao giờ chỉ lọc `WHERE name = @NamedDB`! Luôn quét một bảng tổng quan gồm **TẤT CẢ các Database trên Instance** (`sys.databases` + `sys.master_files` + `dm_os_volume_stats` + `% Log Space Used` + `log_reuse_wait_desc`), kết hợp kiểm tra `sys.triggers` / phụ thuộc chéo DB (`sys.sql_expression_dependencies`) của bảng bị báo lỗi và 20 dòng mới nhất của SQL Error Log (`Error 1105 / 9002`).

## 5. Evidence (Verified & Sanitized)
- Ghi nhận thực tế từ nhật ký phiên xử lý sự cố đêm: Lượt chẩn đoán hẹp chỉ nhìn `IdentityDB` thất bại; ngay khi mở rộng phạm vi sang toàn bộ DB trên `IDENTITY-SQL-HOST` đã xác định đúng điểm nghẽn tại `LogDB`.

## 6. Confidence
- **High (`VERIFIED`)**: Bài học xương máu rút ra trực tiếp từ một lần chẩn đoán bước 1 chưa đạt trong thực tế vận hành.

## 7. Limitations
- Trong môi trường phân quyền chặt theo cổng AST (`allowed_databases` chỉ cấp quyền cho Agent nhìn thấy 1 Database duy nhất trên endpoint đó), Agent có thể không có quyền đọc sang `LogDB` hoặc `sys.master_files` toàn cục. Khi gặp giới hạn quyền này, Agent không được phép kết luận vội rằng *"Cơ sở dữ liệu hoàn toàn bình thường"*, mà phải kiểm tra `sys.sql_expression_dependencies` / mã nguồn Trigger trong DB hiện tại để phát hiện lời gọi chéo sang DB khác và báo rõ cho Owner xin mở phạm vi kiểm tra DB liên kết đó.
