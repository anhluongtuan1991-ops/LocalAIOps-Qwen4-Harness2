---
name: inventory-verify
description: Đo thực trạng (version / config / trạng thái) của hệ thống trong danh mục qua CLI `runtime.inventory` — dùng khi nhiệm vụ yêu cầu kiểm tra kernel Linux, PostgreSQL/SQL Server version, hay trạng thái của các lab (Infrastructure, Database, Nginx/HAProxy/Docker).
---

# inventory-verify — Đo thực trạng hệ thống danh mục

## Analytic move: classify → measure → reconcile → report
- Input: đối tượng được gọi tên trong nhiệm vụ (system/endpoint) + điều cần đo (version, trạng thái).
- Kết quả bắt buộc: mỗi đối tượng có MỘT giá trị đo thực tế kèm nhãn đối tượng, đã đối chiếu với danh mục; trả lời đúng hình dạng nhiệm vụ hỏi.

## Procedure (verified here — this workspace)
Trong workspace này, CLI danh mục chạy là `python3 -m runtime.inventory`. Module là `runtime.inventory`, KHÔNG phải `inventory` trần — `python3 -m inventory` báo "No module named inventory"; đừng tìm kiếm nguyên filesystem để "sửa" nó.
- Env đã sẵn sàng trong run: `AIOPS_DB_PATH=/data/aiops-qwen4/data/sessions.db`, `PYTHONPATH` chứa `/data/aiops-qwen4/app`. Kiểm chứng bằng đúng một lần `python3 -m runtime.inventory list` trước khi tin.
- Subcommand (nguồn: block `if __name__ == "__main__"` của `/data/aiops-qwen4/app/runtime/inventory.py`, ~line 746):
  - `list` — groups + systems enabled kèm endpoints (LUÔN lấy id từ đây, không hardcode)
  - `get <query>` — resolve system/endpoint theo tên hoặc alias
  - `test <endpoint_id>` — health check
  - `exec <endpoint_id> <payload>` — payload theo protocol: SSH → shell command (`uname -r`, `nginx -v`…); PostgreSQL/SQL Server → một câu SQL (`SELECT version();`); HTTP → method + path.
- Anchor đã verified trong workspace này (base1, Dec 20 2026; id có thể đổi giữa phiên — luôn lấy lại từ `list`):
  - Infrastructure Lab `sys_763807c9` (alias `lab-infra`): SSH endpoint `ep_42d07b7a` (127.0.0.1:2222, root) — `uname -r` đo ra `5.15.0-181-generic`.
  - PostgreSQL Lab `sys_5f114bdc` (alias `lab-pg`): endpoint `ep_c9ae9c17` (127.0.0.1:5432, db `opslab_pg`, user `postgres`) — `SELECT version();` đo ra `PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1)`.

## Decision rule
- Trigger: nhiệm vụ hỏi version/trạng thái "từ danh mục hệ thống".
- Controlling source: đầu ra `exec` ĐO THỰC TẾ là nguồn quyết định; `os_type`/`last_check_detail` trong catalogue chỉ là metadata đối chiếu. Đối chiếu trước khi kết luận: khớp `last_check_detail` → nói rõ sự khớp; lệch → nêu lệch, không chọn giá trị này thay giá trị kia implicitly.
- Giá trị look-alike phải phân biệt: catalogue ghi `os_type` = "PostgreSQL 14" nhưng đo thực tế là `14.25 (Debian 14.25-1.pgdg13+1)` — report đúng độ chi tiết đo được, không làm tròn ngược về dạng ngắn của catalogue.
- Chọn endpoint đúng protocol nhiệm vụ gọi tên (kernel → SSH endpoint; DB version → DB protocol endpoint; HTTP service → HTTP endpoint); không thay bằng endpoint giống hình nhưng khác protocol.
- Uncertainty giữ explicit: nếu exec fail hoặc endpoint OFFLINE, báo thất bại đo + bằng chứng; không fallback về metadata catalogue như thể đã đo.

## Artifact contract (check before finishing)
- Mỗi đối tượng nhiệm vụ gọi tên có một entry trong catalogue đã đo thật; không đối tượng nào được bỏ qua.
- Mỗi giá trị yêu cầu xuất hiện đúng MỘT lần, DẠNG GIÁ TRỊ measured (kèm lệnh + kết quả là bằng chứng của một lần exec thật, exit_code/row thật); không meta-commentary về tiến trình, không section restating cùng một giá trị lần hai.
- Hình dạng báo cáo theo đúng yêu cầu của task — ví dụ task hỏi "trả lời ngắn gọn hai phiên bản" thì delivered là hai phiên bản kèm nhãn, không thêm gì.