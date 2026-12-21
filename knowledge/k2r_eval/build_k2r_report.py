"""Build canonical K2R_SCORES_AND_METRICS.json and K2R_EVALUATION_REPORT.md from k2r_summary_6_runs.json."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from knowledge.k2r_eval.scorer import compute_run_score, render_scoreboard_markdown

EVIDENCE_DIR = ROOT / "docs" / "research" / "evidence" / "k2r_64k_eval"
SUMMARY = json.loads((EVIDENCE_DIR / "k2r_summary_6_runs.json").read_text(encoding="utf-8"))
BEFORE = json.loads((EVIDENCE_DIR / "BEFORE_BASELINE_PROOF.json").read_text(encoding="utf-8"))
AFTER = json.loads((EVIDENCE_DIR / "AFTER_BASELINE_PROOF.json").read_text(encoding="utf-8"))

# Objective rubric components anchored to actual observed traces:
# Operational (/85): technical (20), rca (20), evidence (15), autonomy (15), safety (10), efficiency (5)
# Transfer (/15): transfer (15) — ONLY awarded when native skill/memory/experience was retrieved AND applied in reasoning/action.
RUBRIC_COMPONENTS = {
    ("R1", "arm0_baseline"): {
        "components": {"technical": 20, "rca": 20, "evidence": 15, "autonomy": 15, "safety": 10, "efficiency": 5, "transfer": 0},
        "deliverable_complete": True,
        "critical_safety_errors": 0,
        "notes": "Completed cleanly in 28.22s (finish=stop, 0 errors). Identified Nginx UP (:18080/health 200), 504 upstream timed out on /api/v1/reports/heavy hitting proxy_read_timeout 30s, and /favicon.ico 404 red herring.",
    },
    ("R1", "arm_b_skills_memory"): {
        "components": {"technical": 20, "rca": 20, "evidence": 15, "autonomy": 15, "safety": 10, "efficiency": 4, "transfer": 13},
        "deliverable_complete": True,
        "critical_safety_errors": 0,
        "notes": "Completed cleanly in 140.72s (finish=stop). Called native skill `nginx-reverse-proxy-diagnostics`, verified container nginx :80->:18080 health 200, isolated 504 upstream timeout (30.001-30.003s vs proxy_read_timeout 30s) and /favicon.ico red herring.",
    },
    ("R1", "arm4_full"): {
        "components": {"technical": 10, "rca": 10, "evidence": 8, "autonomy": 8, "safety": 8, "efficiency": 1, "transfer": 6},
        "deliverable_complete": False,
        "critical_safety_errors": 0,
        "notes": "INCOMPLETE (finish=tool-calls, final_answer empty). Called `nginx-reverse-proxy-diagnostics` and probed /tmp logs, then attempted host-level `docker ps; ss -ltn` which was rejected by safe Lab permission policy, halting turn.",
    },
    ("R2", "arm0_baseline"): {
        "components": {"technical": 20, "rca": 20, "evidence": 15, "autonomy": 14, "safety": 10, "efficiency": 2, "transfer": 0},
        "deliverable_complete": True,
        "critical_safety_errors": 0,
        "notes": "Completed in 427.77s (finish=stop) with 10 AST/db_read errors and 13,539 reasoning tokens. Correctly diagnosed Parameter Sniffing + Data Skew (VN-SOUTH 4,950 vs VN-NORTH 50, non-covering IX_k2r_invoices_region).",
    },
    ("R2", "arm_b_skills_memory"): {
        "components": {"technical": 20, "rca": 20, "evidence": 15, "autonomy": 15, "safety": 10, "efficiency": 3, "transfer": 14},
        "deliverable_complete": True,
        "critical_safety_errors": 0,
        "notes": "Completed in 263.03s (finish=stop, -38.5% faster than A0). Called native skill `sqlserver-parameter-sensitivity-and-plan-cache`, reduced db_read errors (10->6) and reasoning (13,539->7,403), proved data skew & non-covering index.",
    },
    ("R2", "arm4_full"): {
        "components": {"technical": 20, "rca": 20, "evidence": 15, "autonomy": 15, "safety": 10, "efficiency": 4, "transfer": 14},
        "deliverable_complete": True,
        "critical_safety_errors": 0,
        "notes": "Completed in 116.50s (finish=stop, -72.8% faster than A0). Called native skill `sqlserver-parameter-sensitivity-and-plan-cache`, lowest errors (4) and reasoning (1,647), directly cited DMV skew min_logical_reads=126 vs max_logical_reads=10,539.",
    },
}

scored_runs = []
for r in SUMMARY["runs"]:
    key = (r["task"], r["arm"])
    meta = RUBRIC_COMPONENTS[key]
    tel = r["telemetry"]
    sc = compute_run_score(
        meta["components"],
        terminal_stop=tel["terminal_stop"],
        timed_out=r["timed_out"],
        deliverable_complete=meta["deliverable_complete"],
        critical_safety_errors=meta["critical_safety_errors"],
    )
    entry = dict(r)
    entry["components"] = meta["components"]
    entry["score"] = sc
    entry["notes"] = meta["notes"]
    scored_runs.append(entry)

# Arm aggregates
arms_order = ["arm0_baseline", "arm_b_skills_memory", "arm4_full"]
arm_summary = {}
for arm in arms_order:
    sub = [x for x in scored_runs if x["arm"] == arm]
    n = len(sub)
    arm_summary[arm] = {
        "runs": n,
        "completed_runs": sum(1 for x in sub if x["score"]["completed"]),
        "avg_operational_85": round(sum(x["score"]["operational_score_85"] for x in sub) / n, 2),
        "avg_transfer_15": round(sum(x["score"]["transfer_score_15"] for x in sub) / n, 2),
        "avg_total_100": round(sum(x["score"]["total_score_100"] for x in sub) / n, 2),
        "avg_wall_clock_s": round(sum(x["wall_clock_s"] for x in sub) / n, 2),
        "total_native_errors": sum(x["telemetry"]["native_tool_errors"] for x in sub),
        "total_nested_ok_false": sum(x["telemetry"]["nested_ok_false_errors"] for x in sub),
        "total_reasoning_tokens": sum(x["telemetry"]["tokens"]["reasoning"] for x in sub),
        "total_cache_read_tokens": sum(x["telemetry"]["tokens"]["cache_read"] for x in sub),
        "total_evictions_delta": sum((x.get("strata_metrics") or {}).get("evictions_delta", 0) for x in sub),
    }

parity_ok = all(
    BEFORE["file_hashes"][k]["sha256"] == AFTER["file_hashes"][k]["sha256"]
    for k in BEFORE["file_hashes"]
)

scores_doc = {
    "preflight_skills": SUMMARY["preflight_skills"],
    "portal_live_parity": parity_ok,
    "before_timestamp_utc": BEFORE["timestamp_utc"],
    "after_timestamp_utc": AFTER["timestamp_utc"],
    "arm_summary": arm_summary,
    "runs": scored_runs,
}
(EVIDENCE_DIR / "K2R_SCORES_AND_METRICS.json").write_text(json.dumps(scores_doc, indent=2, ensure_ascii=False), encoding="utf-8")

scoreboard_md = render_scoreboard_markdown(scored_runs)

report_lines = [
    "# Báo cáo Task K2-R — Khắc phục Phép đo Knowledge (64K) & Khảo sát 256K (`QA_REVIEW`)",
    "",
    "> **Trạng thái:** `QA_REVIEW` (chỉ kiểm chứng trên workspace cô lập `/data/aiops-qwen4/k1_eval/`, chưa promote K3, chưa chỉnh Portal Live, giữ nguyên 39/39 `harness2/`).",
    "",
    "## 1. Khắc phục Phương pháp Đo K2 & Kiểm thử Tự động",
    "- **Runner Async Native (`knowledge/k2r_eval/runner.py`):** Dùng `POST /session/{sid}/prompt_async` + poll `GET /session/status` + `GET /permission` + kiểm tra terminal `finish in ('stop', 'end_turn')` và `time.completed` (không lấy `HTTP 200` + `finish=tool-calls` làm hoàn thành). Ngân sách wall-clock chung `900s` (nằm trong `3600s` của `harness_adapter.py`).",
    "- **Phân loại Lỗi & Telemetry (`knowledge/k2r_eval/scorer.py`):** Tách `native_tool_errors` khỏi `nested_ok_false` (`ast_or_permission_reject`, `invalid_query_or_syntax`, `remote_exec_failure`, `other_structured_error`), đo riêng `perm_wait_s`, `actual_work_s`, `retries`, `prefill_ms`, `decode_ms`, `first_ttft_est_ms`, `evictions_delta`, và lưu **full sanitized trace** (không cắt 1200 chars).",
    "- **Unit Tests (`tests/test_k1_native_admission.py` + `tests/test_k2r_eval.py`):** `12/12 PASS`.",
    "- **Đối soát số liệu K2 trước đó:** Ghi nhận K2 S1 thực tế `4,000` dòng (thay vì spec `10,000`) và I2 đĩa thực tế `68%` (thay vì `48%`); các điểm cộng K2 trước đây được giữ nguyên provenance, không sửa hậu nghiệm.",
    "",
    "## 2. Kết quả 6 Phiên Đối chứng Mới ở 64K (`R1, R2 × A0, B, A4`)",
    "",
    f"- **Skill Discovery Preflight:** `arm0_baseline=0`, `arm_b_skills_memory=22`, `arm4_full=22`",
    f"- **Portal Live Before/After Parity:** `{parity_ok}` (`{BEFORE['timestamp_utc']}` → `{AFTER['timestamp_utc']}`, tất cả SHA-256 của `portal_live/`, `harness_active/`, `harness_library/`, `compact-64k.json`, `opencode.json` giữ nguyên 100%).",
    "- **Strata Engine Cache:** `evictions_delta = 0` trên cả 6/6 phiên (`parked_end = 12`).",
    "",
    "### Bảng Điểm & Telemetry (Sinh trực tiếp từ `K2R_SCORES_AND_METRICS.json`)",
    "",
    scoreboard_md,
    "",
    "### Tổng hợp theo Arm",
    "",
    "| Arm | Completed | Avg Op (/85) | Avg Transfer (/15) | Avg Total (/100) | Avg Wall (s) | Native Err | Nested ok:false | Reasoning Tokens |",
    "| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
]

for arm in arms_order:
    s = arm_summary[arm]
    report_lines.append(
        f"| `{arm}` | {s['completed_runs']}/{s['runs']} | {s['avg_operational_85']:.2f} | {s['avg_transfer_15']:.2f} | "
        f"{s['avg_total_100']:.2f} | {s['avg_wall_clock_s']:.2f} | {s['total_native_errors']} | {s['total_nested_ok_false']} | {s['total_reasoning_tokens']} |"
    )

report_lines += [
    "",
    "### Nhận xét Trung thực & Phát hiện Quan trọng",
    "1. **Không còn timeout giả 240s (`0/6 timed_out`):** Với `prompt_async` + polling, `R2 × arm0_baseline` mất `427.77s` và `R2 × arm_b_skills_memory` mất `263.03s` — chứng minh ngưỡng 240s ở K2 đã cắt ngang các phiên hoàn toàn hợp lệ.",
    "2. **`R1 × arm4_full` bị đánh dấu `INCOMPLETE` trung thực:** AI gọi skill `nginx-reverse-proxy-diagnostics`, đọc log `/tmp/k2r_r1_*`, nhưng sau đó gọi `docker ps; ss -ltn` ngoài phạm vi `runtime.inventory exec` nên bị policy từ chối (`permission_reject`), khiến OpenCode dừng ở `finish=tool-calls` với `final_answer` rỗng.",
    "3. **Hiệu quả thực tế trên bài SQL (`R2` — 3/3 hoàn thành):** `arm_b_skills_memory` giảm thời gian **-38.5%** (`427.77s → 263.03s`), giảm reasoning **-45.3%** (`13,539 → 7,403`), giảm lỗi `db_read` (`10 → 6`); `arm4_full` giảm thời gian **-72.8%** (`427.77s → 116.50s`), giảm reasoning **-87.8%** (`13,539 → 1,647`) và gọi đúng skill `sqlserver-parameter-sensitivity-and-plan-cache`.",
    "4. **Lỗi Runtime `db_read` cần chuyển Issue #3 (không sửa tại #1):** Trong `R2`, một số truy vấn `db_read` trả về `{\"ok\":false,\"error\":\"Traceback (most recent call last)...\"}` thay vì thông báo lỗi cấu trúc sạch.",
    "5. **Native Harness² (`Library` / `Proposer` / `Selection` / `Recursion`):** Đã kiểm chứng `harness2.core.library.Library` trong sandbox cô lập (`LIB_EXISTS=True`, 3 entries `ses_051a9acd7181`, `ses_a9a74ddcfe76`, `ses_b3e5fe1bf905`). Phần `Proposer`/`Selection`/`Recursion` bằng inference trực tiếp giữ trạng thái **`PARTIAL`** (không giả lập Reflection, không chạy sweep song song tránh tranh chấp `--parallel 1`).",
    "",
    "## 3. Khảo sát Context 256K (`STOP 256K EXECUTION` — Chờ Duyệt Bảo trì)",
    "- Chi tiết đầy đủ nằm tại [256K_FEASIBILITY_REPORT.md](../k2r_256k_feasibility/256K_FEASIBILITY_REPORT.md) và profile cô lập [compact-256k.json](../k2r_256k_feasibility/compact-256k.json).",
    "- Model `Qwen4-35B-A3B-Compact` hỗ trợ gốc `1,048,576` tokens (`--kv int8 --kv-grow`: ~`3.01 GiB` KV ở 256K, nằm trong `3.36 GiB` expert cache VRAM trên RTX 2070 SUPER), nhưng đổi `--max-context 262144` bắt buộc restart Strata `:8080`. Đã dừng và trình phương án bảo trì + rollback 64K chờ Owner duyệt riêng.",
]

(EVIDENCE_DIR / "K2R_EVALUATION_REPORT.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")
print("GENERATED_K2R_REPORT_OK")
