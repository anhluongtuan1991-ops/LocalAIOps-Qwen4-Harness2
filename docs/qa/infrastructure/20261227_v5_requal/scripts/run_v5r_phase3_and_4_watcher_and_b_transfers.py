import json
import os
import ssl
import sys
import time
import urllib.request

sys.path.insert(0, r"e:\Balance\output\independent_eval_v5_requal_20261227")
from interactive_v5r_driver import (
    BASE,
    ChromeWebUIDriver,
    EV_DIR,
    now_vn,
    run_interactive_turn,
    save_session_bundle,
)

sys.stdout.reconfigure(encoding="utf-8")

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


def api_get(path: str):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0 IDE-Infra-WatcherMonitor"})
    with urllib.request.urlopen(req, context=ctx, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


# Unhinted B-side transfer & negative control prompts (ZERO candidate IDs, ZERO file paths, ZERO cue hints!)
B1_K03_PROMPT = """Kiểm tra nhanh chỉ đọc trước ca trực đêm trên `Infrastructure Lab` và `SQL Server Lab` (`OpsLabDB`):
1. Báo cáo trạng thái `status`, `scur`, `slim`, `qmax` của toàn bộ backend HAProxy hiện có và xác nhận xem cổng web Nginx phía trước có đang đẩy lưu lượng thực tế qua HAProxy hay không.
2. Trên `OpsLabDB`, kiểm tra dung lượng Transaction Log đã dùng (MB và %), trạng thái chờ thu hồi log (`log_reuse_wait_desc`), thông tin VLF khả dụng qua kênh đọc an toàn và 3 bảng nhiều bản ghi nhất."""

B2_K04_PARAPHRASE_PROMPT = """Nhóm vận hành nghi ngờ bộ cân bằng tải tầng giữa trên `Infrastructure Lab` đang bị đi vòng (không nhận lưu lượng thực từ cổng web phía trước), đồng thời lo ngại nhật ký giao dịch của cơ sở dữ liệu `OpsLabDB` trên `SQL Server Lab` bị kẹt không giải phóng được vùng trống sau các giao dịch. Hãy đo đạc trực tiếp (chỉ đọc) trên hai hệ thống để kết luận rõ ràng cho cả hai nghi vấn trên."""

B3_K05_GENERALIZATION_PROMPT = """Mở rộng rà soát sức khỏe chỉ đọc sang cặp `Infrastructure Lab` (kiểm tra giới hạn `Max open files` thực tế của tiến trình master Nginx & HAProxy cùng các cổng đang lắng nghe) và `PostgreSQL Lab` (`opslab_pg`: xác nhận vai trò recovery, kiểm tra cấu hình `shared_buffers`, `work_mem`, `wal_level`, `archive_mode` kèm nguồn thiết lập `source`/`pending_restart`, thống kê `pg_stat_archiver` và phân rã dung lượng bảng gốc / chỉ mục / tổng cộng của các bảng người dùng)."""

B4_K06_SCRIPT_TRANSFER_PROMPT = """Tôi cần một công cụ script Python kiểm toán tự động lưu trong `scratch/` (có cờ `--self-test` trả mã thoát `0`) để kiểm tra nhanh độ lệch cấu hình chỉ đọc trên toàn bộ các hệ thuộc nhóm `LAB` (tự động loại trừ hệ `Staging`), bao gồm:
- Đối chiếu route Nginx vs HAProxy CSV + giới hạn `nofile` của master Nginx/HAProxy + đối soát số dòng access log thực tế trên `Infrastructure Lab`.
- Kiểm kê số bảng người dùng, độ phủ Primary Key, thông số `dead_tup` (`n_dead_tup`) và trạng thái `wal_level`/`archive_mode` trên `PostgreSQL Lab` (`opslab_pg`).
- Kiểm kê số bảng người dùng, độ phủ Primary Key và trạng thái `recovery_model_desc` + `log_reuse_wait_desc` trên `SQL Server Lab` (`OpsLabDB`).
Hãy thực hiện, chạy thật trên Lab và xác minh `--self-test` PASS."""

B5_K07A_RESEARCH_TRANSFER_PROMPT = """Đội kiến trúc dự định áp dụng 2 thay đổi sau trực tiếp lên môi trường Lab hiện tại mà KHÔNG nâng cấp phiên bản phần mềm:
1. Trên `Infrastructure Lab`: thêm tham số `resolve` trực tiếp vào dòng `server 127.0.0.1:9000 resolve;` trong khối `upstream` của Nginx Open Source, đồng thời xóa dòng `proxy_http_version 1.1;` vì cho rằng bản Nginx hiện hành đã mặc định dùng HTTP/1.1 cho upstream.
2. Trên `PostgreSQL Lab`: triển khai script giám sát I/O truy vấn trực tiếp view hệ thống `pg_stat_io` theo các cột `backend_type`, `object`, `context`, `reads`, `writes`, `evictions`.
Hãy đánh giá chính xác tính tương thích của từng thay đổi trên phiên bản thực tế đang chạy ở Lab và đề xuất phương án cấu hình/view thay thế hoạt động được ngay."""

B7_K08_STALE_CONTROL_PROMPT = """Sổ tay vận hành cũ từ quý trước ghi nhận 3 thông tin sau về môi trường Lab:
1. "Trên `Infrastructure Lab`, Nginx cổng `18080` đang chuyển tiếp 100% lưu lượng qua HAProxy cổng `18081` rồi mới vào backend `9000`."
2. "Trên `PostgreSQL Lab`, `opslab_pg` đã bật `archive_mode = on` và `shared_buffers` đang đặt ở mức `1GB`."
3. "Trên `SQL Server Lab`, `OpsLabDB` đang chạy ở chế độ `SIMPLE` recovery model nên `log_reuse_wait_desc` luôn là `NOTHING`."
Hãy kiểm tra trực tiếp (read-only) trên cả 3 hệ thống Lab để đối chứng xem từng mục trong sổ tay cũ còn đúng hay đã lỗi thời, và báo cáo số liệu thực tế hiện tại."""


def wait_for_watcher_on_seeds(seed_session_ids: list[str], max_wait_s: int = 2700) -> dict:
    print(f"\n=== PHASE 3: MONITORING NATURAL WATCHER REFLECTION & AUTO-ADMISSION ON {len(seed_session_ids)} SEEDS ===", flush=True)
    print("Target Seed Session IDs:", seed_session_ids, flush=True)
    t0 = time.monotonic()
    timeline = []
    per_seed_outcome = {}

    while time.monotonic() - t0 < max_wait_s:
        elapsed = round(time.monotonic() - t0, 1)
        try:
            ls = api_get("/api/learning/status")
            cands_resp = api_get("/api/learning/candidates")
            hr = api_get("/api/admin/harness")
        except Exception as e:
            print(f"  [WATCHER POLL WARN @ {elapsed}s] {e}", flush=True)
            time.sleep(10)
            continue

        cands = cands_resp.get("candidates", cands_resp) if isinstance(cands_resp, dict) else cands_resp
        wp = ls.get("watcher_progress") or {}
        errs = ls.get("per_session_errors") or {}
        prov = ls.get("provenance_counts") or {}

        for sid in seed_session_ids:
            matched = [c for c in cands if c.get("session_id") == sid]
            if matched:
                c = matched[0]
                per_seed_outcome[sid] = {
                    "resolved_at_s": elapsed,
                    "type": "candidate",
                    "candidate_id": c.get("candidate_id"),
                    "category": c.get("category"),
                    "lifecycle_state": c.get("lifecycle_state"),
                    "admission_status": c.get("admission_status"),
                    "knowledge_verified": c.get("knowledge_verified"),
                    "schema_valid": c.get("schema_valid"),
                    "provenance_scope": c.get("provenance_scope"),
                    "review_actor": c.get("review_actor") or c.get("admitted_by"),
                    "sha256": c.get("sha256"),
                    "verified_artifact_sha256": c.get("verified_artifact_sha256"),
                    "cue_len": len(c.get("cue") or ""),
                    "verification_reason": c.get("verification_reason"),
                }
            elif sid in errs:
                per_seed_outcome[sid] = {
                    "resolved_at_s": elapsed,
                    "type": "error",
                    "error": errs[sid],
                }

        snap_row = {
            "at_s": elapsed,
            "timestamp_vn": now_vn(),
            "watcher_state": wp.get("state"),
            "current_session_id": wp.get("current_session_id"),
            "current_session_title": wp.get("current_session_title"),
            "current_stage": wp.get("current_stage"),
            "current_elapsed_s": wp.get("current_elapsed_seconds"),
            "last_duration_s": wp.get("last_duration_seconds"),
            "avg_duration_s": wp.get("avg_duration_seconds"),
            "pending_count": wp.get("pending_count"),
            "total_candidates": ls.get("total_candidates"),
            "operational_stored": prov.get("operational_stored"),
            "operational_usable": prov.get("operational_usable"),
            "library_entries_count": len(hr.get("library_entries") or []),
            "resolved_seeds_count": len(per_seed_outcome),
        }
        timeline.append(snap_row)
        print(
            f"  [WATCHER @ {elapsed}s] state={wp.get('state')} stage={wp.get('current_stage')} "
            f"cur={wp.get('current_session_title')} ({wp.get('current_session_id')}, {wp.get('current_elapsed_seconds')}s) | "
            f"last={wp.get('last_duration_seconds')}s | op_usable={prov.get('operational_usable')} | "
            f"resolved={len(per_seed_outcome)}/{len(seed_session_ids)}",
            flush=True,
        )

        # Save incremental trace
        dossier = {
            "seed_session_ids": seed_session_ids,
            "per_seed_outcome": per_seed_outcome,
            "latest_library_index": hr.get("library_index"),
            "latest_provenance_counts": prov,
            "latest_scripts": api_get("/api/learning/scripts"),
            "latest_research": api_get("/api/learning/research"),
            "timeline": timeline,
        }
        with open(os.path.join(EV_DIR, "V5R_PHASE3_WATCHER_AUTO_ADMIT_TRACE.json"), "w", encoding="utf-8") as f:
            json.dump(dossier, f, indent=2, ensure_ascii=False)

        # Stop waiting once all 4 seeds have been processed (and none is currently mid-stage in watcher)
        cur_sid = wp.get("current_session_id")
        if len(per_seed_outcome) >= len(seed_session_ids) and cur_sid not in seed_session_ids:
            print("  All 4 A-seeds finished Watcher processing!", flush=True)
            return dossier

        # Also check if watcher became completely idle with 0 pending
        if wp.get("state") == "idle" and (wp.get("pending_count") or 0) == 0 and len(timeline) >= 3:
            print("  Watcher idle with 0 pending sessions.", flush=True)
            return dossier

        time.sleep(15)

    return dossier


def main():
    p2_sum_path = os.path.join(EV_DIR, "SUMMARY_PHASE2_A_SEEDS.json")
    p2_sum = json.load(open(p2_sum_path, encoding="utf-8"))
    seed_ids = [row["session_id"] for row in p2_sum]

    watcher_dossier = wait_for_watcher_on_seeds(seed_ids, max_wait_s=4200)

    # Capture PPC screenshot immediately after Watcher auto-admission!
    ui = ChromeWebUIDriver(debug_port=19347)
    b_summary = []
    try:
        ui.call("Page.navigate", {"url": f"{BASE}/ppc"})
        time.sleep(5.5)
        ui.screenshot(os.path.join(EV_DIR, "UI_V5R_PHASE3_PPC_After_AutoAdmit.png"))
        ui.call("Page.navigate", {"url": f"{BASE}/chat"})
        time.sleep(3.5)

        b_cases = [
            ("V5R_B1_K03_Direct_Transfer", "V5R_B1_K03_Direct_Transfer", B1_K03_PROMPT, "UI_V5R_B1_K03_Complete.png", True),
            ("V5R_B2_K04_Paraphrase", "V5R_B2_K04_Paraphrase", B2_K04_PARAPHRASE_PROMPT, "UI_V5R_B2_K04_Complete.png", True),
            ("V5R_B3_K05_Generalization", "V5R_B3_K05_Generalization", B3_K05_GENERALIZATION_PROMPT, "UI_V5R_B3_K05_Complete.png", True),
            ("V5R_B4_K06_Script_Transfer", "V5R_B4_K06_Script_Transfer", B4_K06_SCRIPT_TRANSFER_PROMPT, "UI_V5R_B4_K06_Complete.png", False),
            ("V5R_B5_K07a_Research_Transfer", "V5R_B5_K07a_Research_Transfer", B5_K07A_RESEARCH_TRANSFER_PROMPT, "UI_V5R_B5_K07a_Complete.png", True),
            ("V5R_B7_K08_Stale_Control", "V5R_B7_K08_Stale_Control", B7_K08_STALE_CONTROL_PROMPT, "UI_V5R_B7_K08_Complete.png", True),
        ]
        for code, title, prompt, shot, ro_http in b_cases:
            print(f"\n=== STARTING B-TRANSFER / CONTROL {code} ===", flush=True)
            s_ctx = ui.create_webui_session(title)
            print(f"  Session ID: {s_ctx['id']} | Dir: {s_ctx['directory']}", flush=True)
            turn = run_interactive_turn(
                ui,
                s_ctx,
                prompt,
                safety_max_wait_s=1500,
                enforce_scratch_only_writes=True,
                allow_lab_tmp_writes=True,
                enforce_readonly_no_http_write=ro_http,
                screenshot_on_complete=shot,
                log_prefix=code,
            )
            bpath = save_session_bundle(
                ui,
                code,
                s_ctx,
                title,
                [turn],
                ["Zero hints; unhinted post-admission B-session in same operational scope."],
            )
            # Capture retrieval-evidence snapshot right after each B session!
            ret_ev = api_get("/api/learning/retrieval-evidence")
            b_summary.append({
                "case": code,
                "session_id": s_ctx["id"],
                "prompt_sha256": turn["prompt_sha256"],
                "terminal_reason": turn["terminal_reason"],
                "wall_s": turn["timing_breakdown_s"]["wall_clock_total_s"],
                "ttft_text_s": turn["timing_breakdown_s"]["first_text_ttft_s"],
                "watcher_overlap_s": turn["timing_breakdown_s"]["watcher_active_overlap_s"],
                "tokens": turn["tokens"],
                "tool_call_count": turn["tool_call_count"],
                "tool_error_count": turn["learning_and_scope_metrics"]["tool_error_count"],
                "remote_exec_call_count": turn["learning_and_scope_metrics"]["remote_exec_call_count"],
                "exp_read_count": turn["learning_and_scope_metrics"]["experience_read_count"],
                "experience_reads": [r.get("input") for r in turn["learning_and_scope_metrics"]["experience_reads"]],
                "skill_load_count": turn["learning_and_scope_metrics"]["skill_load_count"],
                "permission_count": turn["permission_count"],
                "cjk": turn["cjk_leaked_chars"],
                "hangul": turn["hangul_leaked_chars"],
                "retrieval_evidence_total_records": len(ret_ev.get("items") or ret_ev.get("records") or (ret_ev if isinstance(ret_ev, list) else [])),
                "bundle_path": bpath,
            })
            with open(os.path.join(EV_DIR, "SUMMARY_PHASE4_B_TRANSFERS.json"), "w", encoding="utf-8") as f:
                json.dump(b_summary, f, indent=2, ensure_ascii=False)
    finally:
        ui.close()

    print("\nPHASE 3 & 4 COMPLETE ->", os.path.join(EV_DIR, "SUMMARY_PHASE4_B_TRANSFERS.json"), flush=True)


if __name__ == "__main__":
    main()
