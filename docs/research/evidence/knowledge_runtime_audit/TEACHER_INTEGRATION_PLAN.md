# Kế hoạch Tiếp nhận Kiến thức từ Hai Teacher Branches (`8748c28`)

## 1. Trạng thái hiện tại của hai nhánh Teacher (Verified Read-Only)
Kiểm tra trực tiếp bằng `git fetch` và `git diff --stat` tại thời điểm kiểm toán:
- `origin/knowledge/teacher-infrastructure`: đang trỏ tại `8748c28ad667ce89b0943abddec4baf17216bb1e` (`diff vs main = EMPTY`).
- `origin/knowledge/teacher-sqlserver`: đang trỏ tại `8748c28ad667ce89b0943abddec4baf17216bb1e` (`diff vs main = EMPTY`).

**Kết luận:** Cả hai nhánh mới được khởi tạo ở mốc baseline `8748c28`, **chưa có gói tri thức thực tế** được push lên. Do đó mọi thao tác tích hợp nội dung cụ thể hiện ở trạng thái **`BLOCKED (Chờ Teacher push knowledge package)`**.

## 2. Phương thức tiếp nhận chuẩn (Không xây Engine mới)
Khi hai nhánh Teacher có dữ liệu, phân loại và chuyển đổi đúng theo 3 tầng native của OpenCode `v1.14.18` + Harness²:

1. **Runbook / Quy trình / Checklist chuyên sâu → Native OpenCode Skills (`.opencode/skills/<name>/SKILL.md`):**
   - Lưu nguồn gốc tại `harness_active/skills/<domain>-<topic>/SKILL.md` và đồng bộ sang `/data/aiops-qwen4/workspace/portal_live/.opencode/skills/<domain>-<topic>/SKILL.md`.
   - OpenCode `src/skill/index.ts:23` tự động discover pattern `{skill,skills}/**/SKILL.md` và nạp on-demand qua `tool/skill.ts`, không tốn token prefix khi chưa dùng.
   - Ràng buộc an toàn: mọi skill chỉ chứa kỹ thuật chẩn đoán, lệnh kiểm tra, quy tắc an toàn; **tuyệt đối không** chứa IP nội bộ nhạy cảm, mật khẩu, hoặc bỏ qua cổng `db_read` / `exec-rw` ASK.

2. **Facts hạ tầng bất biến & Ràng buộc cốt lõi → `LongTermMEMORY.md` (Always-On có kiểm soát dung lượng):**
   - Chỉ giữ các sự thật ngắn gọn, không chứa secret, gộp 2 mục mới từ `portal_live/LongTermMEMORY.md` về `harness_active/LongTermMEMORY.md` để lập lại **Single Source of Truth**.
   - Dùng `build_opencode_agents_md()` (`runtime/harness_adapter.py:83-111`) tái tạo `portal_live/AGENTS.md` để chấm dứt drift.

3. **Bài học sự cố có bằng chứng thực nghiệm (`cue` + `lesson` + `evidence`) → Harness² Experience Library:**
   - Lưu vào `/data/aiops-qwen4/harness_library/aiops/` thông qua chuẩn `harness2.core.library.Library` (`INDEX.md` + `harnesses/<id>/EXPERIENCE.md`), giữ `cue` rõ ràng để AI dùng `read` tra cứu trên `:4096`.

## 3. Kế hoạch kiểm thử (Khi Owner phê duyệt triển khai)
1. **Kiểm tra trùng lặp & đỏ context:** Đo tổng byte/token của `AGENTS.md` trước/sau sync; đảm bảo không vượt ngưỡng gọn nhẹ của prefix `64K`.
2. **Kiểm chứng Native `skill`:** Mở phiên mới trên `:4096` với prompt thuộc domain `infrastructure` / `sqlserver`, xác nhận `opencode-local.db` ghi nhận `tool='skill'`, `status='completed'`.
3. **Kiểm chứng Experience `read`:** Gửi tác vụ khớp `cue` trong `INDEX.md`, xác nhận `opencode-local.db` ghi nhận `tool='read'` tới `INDEX.md` và `EXPERIENCE.md`.
4. **Kiểm chứng Parity:** Đối chiếu `sha256sum` giữa `harness_active/` và `portal_live/` khớp 100%.
