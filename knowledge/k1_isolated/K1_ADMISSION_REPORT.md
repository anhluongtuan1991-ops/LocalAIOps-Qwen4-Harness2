# Báo cáo Task K1 — Native Knowledge Admission (`READY_FOR_INDEPENDENT_QA`)

## 1. Nguồn bàn giao & Cô lập
- **Nhánh làm việc cô lập:** `knowledge/k1-native-admission` (tạo từ `main` `220d626ebba803bd172d0a7586e0a9ee20c050ae`).
- **Teacher Infrastructure:** `knowledge/teacher-infrastructure` @ `98429fbaeb0991f3e3815b72d98cb7b902309dc3` (`42` files, bảo toàn nguyên bản tại `knowledge/infrastructure/`).
- **Teacher SQL Server:** `knowledge/teacher-sqlserver` @ `b93a6fdcdf644945b58267a0b5139d805f5933a6` (`59` files, bảo toàn nguyên bản tại `knowledge/sqlserver/`).
- **Bất biến:** `39/39` file `harness2/` nguyên vẹn; `Parallel=1`, `Quadro P5000 OFF`, không đổi Model/Context/Reasoning/Steps, không bật Learning/PPC/MCP, **không chạy chiến dịch inference đối chứng khi chưa được Owner phê duyệt**.
- **Bằng chứng Portal Live không thay đổi ([portal_live_unchanged_proof.log](portal_live_unchanged_proof.log)):**
  - `portal_live/AGENTS.md`: `1fa1c8cc88463703da68e29344dce07b3b83774d341f3caf285c7297acb0114f` (unchanged)
  - `portal_live/LongTermMEMORY.md`: `1e4705b29f50e40a055ff8244ccb063f3f58e521652ee8e1f52e85397267e27f` (unchanged)
  - `portal_live/opencode.json`: `2190d19bcd014a09a6055198bc92a23751143e9dc44cfcbca15c3437d317722c` (unchanged)
  - `harness_active/LongTermMEMORY.md`: `649aec539726e976eae239fa158b2115d70a7225e46fde37371661046eee799a` (unchanged)
  - `portal_live/.opencode/skills`: `0` files (unchanged).

---

## 2. Xử lý 5 Admission Gates từ Independent QA (`#7904184443`)
Toàn bộ xử lý được thực hiện trên bản staged tại `knowledge/k1_isolated/` (bản gốc Teacher được giữ nguyên):
1. **QA Gate #1 (`safe_scanner_blocklist_and_dlp.py`, `http11_chunked_gzip_inspector.py`, `flock_safe_cron_wrapper.sh`):**
   - `safe_scanner_blocklist_and_dlp.py`: mở rộng nhận diện header theo fragment (`token`, `secret`, `auth`, `cookie`, `session`, `key`, `password`, `credential`) và query param theo **allowlist** (`SAFE_QUERY_PARAM_ALLOWLIST`); kiểm chứng redacts custom `X-Custom-Access-Token` & unknown `?custom_sid=...` (`test_qa_gate_dlp_redacts_custom_headers_and_unlisted_query_params` PASS).
   - `http11_chunked_gzip_inspector.py`: giới hạn `max_wire_bytes = 2 MiB` và streaming `zlib.decompressobj` với `max_decompressed_bytes = 4 MiB`; kiểm chứng chặn payload 5 MiB (`test_qa_gate_http_gzip_decompression_cap` PASS).
   - `flock_safe_cron_wrapper.sh`: phân loại rõ là `ADMIN_EXEC_WRAPPER_NOT_READONLY` trong `SCRIPT_CLASSIFICATION.json`.
2. **QA Gate #2 (`03_diag_ro_...24h.sql`, `05_diag_ro_...sql`, `02_diag_ro_...sql`):**
   - `03_diag_ro_...24h.sql`: gắn nhãn rõ `CACHED_CUMULATIVE_ESTIMATED` (tính từ `cached_time`, không phải cửa sổ 24h thật).
   - `05_diag_ro_...sql`: cập nhật header quyền `VIEW SERVER STATE / VIEW SERVER PERFORMANCE STATE` (SQL 2019/2022).
   - `02_diag_ro_...sql`: gắn cờ `SENSITIVE_TEXT_WARNING` (trả `login_name`, `host_name`, `sql_text` — phải sanitize trước khi đưa vào báo cáo/knowledge).
3. **QA Gate #3 (`07_diag_ro_...sql` & `09..14`):**
   - Tái lập độc lập bằng `sqlglot==30.41.0` (`runtime/sql_safety.py`) trên HEAD: `01..06, 08` = `READ_SELECT` (`is_safe_read=True`), `07` bị chặn cross-DB `msdb` (`DIAG_RO_REQUIRES_MSDB_SCOPE_BLOCKED_DEFAULT` — giữ nguyên fail-closed, không mở rộng quyền), `09..11` = batch/admin (không qua `db_read`), `12..14` = `CHANGE_TEMPLATE_ASK_ONLY`.
4. **QA Gate #4 (Memory Normalization):**
   - Không ghép 44 KB vào always-on: tách `memory/always_on_compact_LTM.md` (`< 2 KB`) + 4 file `universal_*.md` + `scoped_enterprise_ha_patterns.md` (gắn `SCOPE NOTICE`: `Zero-Index` chỉ áp dụng theo phạm vi môi trường doanh nghiệp được Owner duyệt; các số liệu ca cũ là `HISTORICAL_NON_CURRENT_STATE`).
5. **QA Gate #5 (34 Candidate Experiences):**
   - Tách riêng tại `knowledge/k1_isolated/candidate_experiences/` với nhãn `provenance: teacher_candidate (NOT local_ai_learned)`; không ghi đè `/data/aiops-qwen4/harness_library/` và không giả tạo `Library.add`/`Selection`/`Reflection`.

---

## 3. Cấu trúc 5 Arm Đối chứng & Kiểm tra Tương thích Native
- `knowledge/k1_isolated/arms/arm0_baseline/` — Không nạp Skills/Memory/Experience Teacher
- `knowledge/k1_isolated/arms/arm1_skills_only/` — `22/22` `.opencode/skills/<name>/SKILL.md` + `scripts/` + `references/`
- `knowledge/k1_isolated/arms/arm2_memory_only/` — Normalized `memory/`
- `knowledge/k1_isolated/arms/arm3_experience_only/` — `candidate_experiences/INDEX.md` + 34 `EXP-*.md`
- `knowledge/k1_isolated/arms/arm4_full/` — Skills + Memory + Experience
- **Kết quả kiểm thử tự động:** `tests/test_k1_native_admission.py` (`5/5` PASS, `0.190s`) + `test_all_scripts.py` (`7/7` PASS, `0.058s`).

---

## 4. Kế hoạch Kiểm thử K2 & K3 (Chờ Owner phê duyệt)
- **K2 (Unseen 5-Arm Evaluation, tuần tự `Parallel=1`):** Independent QA cung cấp bộ tình huống Unseen (Infra + SQL Server); chạy lần lượt trên `arm0`..`arm4` trong workspace cô lập `/data/aiops-qwen4/k1_eval/`, ghi nhận `opencode-local.db` traces (`skill` calls, `read` `memory/` & `candidate_experiences/`), token cost, tool errors và độ chính xác nghiệp vụ.
- **K3 (Controlled Portal Live Admission):** Sau khi K2 đạt ngưỡng QA & Owner phê duyệt, đồng bộ các thành phần đã được kiểm chứng vào `harness_active/` → `portal_live/` (Single Source of Truth), chạy smoke test xác nhận trên `:8443`.
