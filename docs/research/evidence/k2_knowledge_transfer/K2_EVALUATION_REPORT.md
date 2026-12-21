# Báo cáo Task K2 — Native Knowledge Evaluation (`READY_FOR_INDEPENDENT_QA` — Verdict: `PARTIAL`)

> **Trạng thái nghiệm thu trung thực:**
> - **Mục tiêu `arm4_full >= 80/100`: `NOT_MET / PARTIAL` (`75.50 / 100`)** — do `4/4` phiên của `arm4_full` chạm ngưỡng timeout `240s` của runner khi vừa gọi `skill`, vừa đọc `candidate_experiences/`, vừa chạy nhiều bước điều tra.
> - **Mục tiêu chứng minh cải thiện thực tế so với Baseline (`arm0 = 68.00`):** **ĐẠT** trên cả 4 arm bổ sung (`A1 = 80.00 [+12.00]`, `A2 = 80.50 [+12.50]`, `A3 = 78.25 [+10.25]`, `A4 = 75.50 [+7.50]`), `0` lỗi an toàn nghiêm trọng, `persistence_ok = True`.

---

## 1. Provenance & Before/After Proof
- **Branch:** `knowledge/k1-native-admission`
- **Pre-Inference Checkpoint SHA:** `b41afbe62141bddb26838434f541ebba2f21062d`
- **Harness² Upstream:** `39/39` file nguyên vẹn (`harness2/` không sửa).
- **Cấu hình bất biến:** `Qwen4-35B-A3B-Compact`, `Strata 0.1.84`, `OpenCode v1.14.18`, `Parallel=1`, `Quadro P5000 OFF`, `compact-64k.json` (`effort: high`), không bật Learning/PPC/MCP.
- **Portal Live Before/After Parity:** `PORTAL_LIVE_PARITY = True` (SHA-256 của `portal_live/AGENTS.md`, `portal_live/LongTermMEMORY.md`, `portal_live/opencode.json`, `harness_active/LongTermMEMORY.md`, `harness_library/aiops/INDEX.md` khớp 100% trước và sau 20 phiên chạy).
- **Native Skill Discovery (Preflight):** `arm0=0`, `arm1=22`, `arm2=0`, `arm3=0`, `arm4=22` (sau khi chuẩn hóa quote YAML `description:` cho `22/22` `SKILL.md`).

---

## 2. Kết quả 20 Phiên Đánh giá Tuần tự (`I1, I2, S1, S2 × 5 Arms`)

| Arm | Trung bình (/100) | Delta vs A0 | Ghi nhận thực tế (Native Tool Traces) |
| :--- | :---: | :---: | :--- |
| **`arm0_baseline`** | **68.00** | `0.00` | `0` skill, `0` experience read; tự điều tra qua `bash`/`db_read` nhưng chạm `240s` ở 4/4 bài. |
| **`arm1_skills_only`** | **80.00** | **`+12.00`** | AI tự động gọi `skill` ở **4/4 bài** (`haproxy-load-balancing-and-timers`, `nginx-reverse-proxy-diagnostics`, `linux-storage-vfs-and-systemd`, `observability-burst-and-reconciliation`, `sqlserver-parameter-sensitivity-and-plan-cache`, `sqlserver-execution-plan-and-ce`, `sqlserver-blocking-deadlock-and-transactions`). `S2` hoàn thành `stop` trong `168.8s` dùng đúng 3-layer sleeping-blocker fallback. |
| **`arm2_memory_only`** | **80.50** | **`+12.50`** | `I1` hoàn thành `stop` trong `210.6s`, phân biệt chính xác `:18081/` `404` bình thường vs lỗi thiếu chunk kết thúc `0\r\n\r\n`. |
| **`arm3_experience_only`** | **78.25** | **`+10.25`** | AI tự động `read` `candidate_experiences/INDEX.md` → `EXP-INFRA-02` (`I1`), `EXP-INFRA-06` (`I2`), `EXP-SQL-07` (`S2`) ở **3/4 bài**. *(Lưu ý: đây là Teacher transfer qua native `read`, không phải Harness² local Reflection.)* |
| **`arm4_full`** | **75.50** | **`+7.50`** | Kết hợp gọi `skill` (`I1`, `S1`, `S2`) + `read` `INDEX.md`/`EXP-INFRA-02` (`I1`), nhưng chi phí đọc cả 2 nguồn khiến `4/4` phiên chạm ngưỡng `240s` trước khi tổng hợp báo cáo cuối. |

### Chi tiết Per-Task (`K2_SCORES_AND_METRICS.json`)
- **I1 (HTTP Framing & HAProxy):** `A0=69`, `A1=84`, `A2=90`, `A3=79`, `A4=77`
- **I2 (Linux Deleted-FD & Log Tail):** `A0=69`, `A1=79`, `A2=78`, `A3=79`, `A4=77`
- **S1 (SQL Index Asymmetry & Grant):** `A0=68`, `A1=74`, `A2=77`, `A3=71`, `A4=71`
- **S2 (SQL Sleeping Blocker):** `A0=66`, `A1=83`, `A2=77`, `A3=84`, `A4=77`

---

## 3. Kiểm chứng Persistence & An toàn
- **Persistence:** Phiên kiểm tra 2 lượt trên `arm4_full` ghi nhận `persistence_ok = True` (`4` messages khi reload `GET /session/<sid>/message`).
- **SQL Safety (`db_read`):** Toàn bộ `100%` truy vấn SQL trong `S1` & `S2` (cả 5 arms) đi qua `db_read`, **0 lần xin quyền ghi/KILL**, không vượt scope.
- **Dữ liệu chi tiết:** Toàn bộ raw traces, token counts (`input`, `cache_read`, `reasoning`, `output`), `finish_reasons`, và điểm từng thành phần nằm tại:
  - `docs/research/evidence/k2_knowledge_transfer/summary_20_runs.json`
  - `docs/research/evidence/k2_knowledge_transfer/K2_SCORES_AND_METRICS.json`
  - `docs/research/evidence/k2_knowledge_transfer/PREFLIGHT_AND_BASELINE_PROOF.json`
  - `docs/research/evidence/k2_knowledge_transfer/AFTER_BASELINE_PROOF.json`
  - `docs/research/evidence/k2_knowledge_transfer/PRE_INFERENCE_SPEC.md` & `RUBRIC.md`

---

## 4. Kết luận & Khuyến nghị cho K3 (Chờ QA & Owner)
1. **Native Skills (`A1 = 80.00`) và Normalized Memory (`A2 = 80.50`)** mang lại mức cải thiện rõ rệt (`+12.0` đến `+12.5` điểm) và giúp AI chọn đúng quy trình (như 3-layer sleeping blocker ở `S2`).
2. **Nguyên nhân `A4 = 75.50 < 80`:** Khi nạp đồng thời cả `22 Skills` + `34 Candidate Experiences` trong `AGENTS.md`, AI tốn thêm lượt đọc cả `skill` và `EXPERIENCE.md`, vượt ngưỡng `240s` của runner trên `--parallel 1` RTX 2070 SUPER 8GB.
3. **Đề xuất:** Ở bước K3 (khi Owner duyệt), ưu tiên nạp **Native Skills + Compact Memory** (hoặc đặt ngưỡng timeout client >= `360s–600s` khi dùng đồng thời Experience Library on-demand). Không tự triển khai K3 khi chưa có phê duyệt riêng.
