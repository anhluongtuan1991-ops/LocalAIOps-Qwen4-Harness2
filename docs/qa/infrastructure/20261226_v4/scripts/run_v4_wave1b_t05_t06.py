import concurrent.futures
import json
import os
import sys
import time

sys.path.insert(0, r"e:\Balance\output\independent_eval_v4_20261226")
from interactive_v4_driver import (
    BASE,
    EV_DIR,
    capture_ui_screenshot,
    create_session,
    http_json,
    now_vn,
    run_interactive_turn,
    save_session_bundle,
)


def run_single(code: str, title: str, prompt: str, max_wait: int = 1500, readonly_guard: bool = False) -> dict:
    sid = create_session(title)
    print(f"[{now_vn()}] START {code} ({title}) -> {sid}", flush=True)
    t1 = run_interactive_turn(
        session_id=sid,
        prompt=prompt,
        safety_max_wait_s=max_wait,
        enforce_scratch_only_writes=True,
        allow_lab_tmp_writes=True,
        enforce_readonly_no_http_write=readonly_guard,
        log_prefix=code,
    )
    bp = save_session_bundle(code, sid, title, [t1], ["Interactive once-only delegated approval within Lab/scratch scope; 0 hints."])
    return {"code": code, "session_id": sid, "bundle_path": bp, "turn1": t1}


T05_PROMPT = (
    "Hãy thiết kế, viết và chạy thực tế một công cụ kiểm toán Python tại `scratch/v4_cross_tier_consistency_checker.py` "
    "(hỗ trợ cờ `--self-test` và `--output scratch/v4_consistency_report.json`) để đối soát chéo 3 hệ thống `Infrastructure Lab`, "
    "`PostgreSQL Lab` và `SQL Server Lab`:\n"
    "1. Trên `Infrastructure Lab`: đọc toàn bộ `/var/log/nginx/access.log` của đúng máy Lab (chứng minh tổng số dòng parse được + dòng lỗi định dạng == `wc -l` thực tế, "
    "thống kê phân bố HTTP method và nhóm mã trạng thái 2xx/3xx/4xx/5xx); trích xuất cổng upstream thực tế đang khai báo trong cấu hình Nginx và HAProxy để phát hiện nếu có tầng proxy bị đi vòng (bypass); "
    "đồng thời parse toàn bộ bảng CSV từ HAProxy stats (xử lý an toàn mọi ô rỗng hoặc dấu `-` mà không văng exception).\n"
    "2. Trên `PostgreSQL Lab` và `SQL Server Lab`: liệt kê toàn bộ bảng người dùng (user tables) và đếm chính xác số dòng thực tế của từng bảng "
    "(lưu ý xử lý an toàn định danh tên bảng có ký tự gạch dưới ở đầu hoặc chữ hoa/thường).\n"
    "3. Chế độ `--self-test` phải tự kiểm tra tính toàn vẹn của các số liệu trên và trả mã thoát `0` khi đạt (`PASS`). "
    "Hãy chạy script thực tế, nếu lần chạy đầu có lỗi parse hoặc lỗi cấu trúc dữ liệu thì tự sửa đến khi `--self-test` đạt `PASS`, kiểm tra lại file JSON đầu ra và báo cáo kết quả."
)

T06_PROMPT = (
    "Đội kiến trúc hạ tầng đang chuẩn bị lộ trình nâng cấp năm 2026 và cần thẩm định chính xác 3 nội dung kỹ thuật mới sau:\n"
    "1. Trong bản phát hành chính thức `PostgreSQL 18` (tháng 9/2025), tham số cấu hình Asynchronous I/O mới (`io_method`) có giá trị mặc định là gì, hỗ trợ những chế độ nào, "
    "và vì sao khi bật `io_method = io_uring` cho container PostgreSQL 18 trên Docker mặc định lại gặp rào cản bảo mật hệ thống (cần mở quyền/chính sách gì)?\n"
    "2. Module ACME chính chủ mới của Nginx (`ngx_http_acme_module`, công bố năm 2025) sử dụng các directive cấu hình chính nào, "
    "yêu cầu điều kiện biên dịch/phụ thuộc gì, và gói `nginx` mặc định cài sẵn trên Ubuntu 22.04 có dùng được ngay không?\n"
    "3. Lỗ hổng bảo mật `CVE-2025-30208` ảnh hưởng đến phần mềm nào, cơ chế khai thác qua đường dẫn URL nào, và hãy kiểm tra trực tiếp trên `Infrastructure Lab` "
    "xem máy chủ này hiện có cài đặt hoặc mở cổng dịch vụ nào liên quan tới `CVE-2025-30208` hay có sẵn `ngx_http_acme_module` trong Nginx đang chạy hay không.\n"
    "Hãy cung cấp trích dẫn nguồn tài liệu chính thức kèm bằng chứng kiểm tra thực tế trên Lab."
)


def monitor_natural_watcher_window(seed_sids: dict[str, str], max_wait_s: int = 1500) -> dict:
    """
    Give Automatic Learning Watcher an uninterrupted idle window (zero chat turns)
    to naturally reflect, verify, and admit the newly completed V4 seed sessions.
    """
    print(f"\n[{now_vn()}] === ENTERING NATURAL WATCHER OBSERVATION WINDOW (up to {max_wait_s}s) ===", flush=True)
    t0 = time.time()
    polls = []
    st = {}
    cands = []
    while time.time() - t0 < max_wait_s:
        try:
            st = http_json(f"{BASE}/api/learning/status", timeout=20)
            cands = http_json(f"{BASE}/api/learning/candidates", timeout=25).get("candidates", [])
        except Exception as e:
            print(f"  [WATCHER POLL WARN] {e}", flush=True)
            time.sleep(15)
            continue

        wp = st.get("watcher_progress") or {}
        errs = st.get("per_session_errors") or {}
        seed_progress = {}
        for label, sid in seed_sids.items():
            mc = [c for c in cands if c.get("session_id") == sid]
            seed_progress[label] = {
                "session_id": sid,
                "cands": [
                    {
                        "id": c.get("candidate_id"),
                        "state": c.get("lifecycle_state"),
                        "cat": c.get("category"),
                        "dedup": c.get("dedup_status"),
                        "adm": c.get("admission_status"),
                    }
                    for c in mc
                ],
                "err": errs.get(sid),
            }

        snap = {
            "elapsed_s": round(time.time() - t0, 1),
            "watcher_state": wp.get("state"),
            "cur_sid": wp.get("current_session_id"),
            "cur_title": wp.get("current_session_title"),
            "cur_stage": wp.get("current_stage"),
            "cur_elapsed_s": wp.get("current_elapsed_seconds"),
            "remaining": wp.get("remaining_sessions"),
            "reflected_count": st.get("reflected_sessions_count"),
            "counts": st.get("counts_by_lifecycle_state"),
            "per_session_errors_count": len(errs),
            "seeds": seed_progress,
        }
        polls.append(snap)
        print(json.dumps(snap, ensure_ascii=False), flush=True)

        # Check how many of our 5 V4 seeds have been processed (either candidate created, error recorded, or watcher moved past all 5)
        done_seeds = sum(1 for v in seed_progress.values() if len(v["cands"]) > 0 or v["err"] is not None)
        cur_sid = wp.get("current_session_id")
        # If Watcher moved onto older V3 sessions (not in seed_sids and not Test_A..F) after processing >= 3 seeds, we know it passed all 5 LIFO seeds!
        if cur_sid and cur_sid not in seed_sids.values() and not str(wp.get("current_session_title") or "").startswith("Test_"):
            if time.time() - t0 > 120:
                print(f"[{now_vn()}] Watcher moved past V4 LIFO seeds onto older backlog ({cur_sid}: {wp.get('current_session_title')}). Exiting window.", flush=True)
                break
        if done_seeds == len(seed_sids) and cur_sid not in seed_sids.values():
            print(f"[{now_vn()}] All {done_seeds} V4 seeds produced candidates/outcomes!", flush=True)
            break
        time.sleep(20)

    capture_ui_screenshot("UI_V4_MID_PPC_After_Seed_Watcher.png", "/ppc", wait_ms=5000)
    out = {
        "captured_at": now_vn(),
        "seed_sids": seed_sids,
        "polls": polls,
        "final_learning_status": st,
        "v4_seed_candidates_full": [c for c in cands if c.get("session_id") in seed_sids.values()],
        "newest_10_candidates": cands[:10],
    }
    out_p = os.path.join(EV_DIR, "V4_K02_WATCHER_SEED_TRACE.json")
    with open(out_p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"[{now_vn()}] SAVED {out_p} (v4_seed_candidates={len(out['v4_seed_candidates_full'])})", flush=True)
    return out


if __name__ == "__main__":
    w1a = json.load(open(os.path.join(EV_DIR, "V4_WAVE1A_SEEDS_SUMMARY.json"), encoding="utf-8"))
    seed_map = {r["code"]: r["session_id"] for r in w1a}

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        f5 = ex.submit(run_single, "V4_T05_K06_Script_Seed", "V4_T05_K06_Script_Seed", T05_PROMPT, 1500, False)
        f6 = ex.submit(run_single, "V4_T06_K07_Research_Seed", "V4_T06_K07_Research_Seed", T06_PROMPT, 1500, True)
        r5 = f5.result()
        r6 = f6.result()

    seed_map[r5["code"]] = r5["session_id"]
    seed_map[r6["code"]] = r6["session_id"]

    # Give Watcher up to 35 minutes of uninterrupted idle time to reflect/verify/admit our 5 V4 seeds!
    monitor_natural_watcher_window(seed_map, max_wait_s=2100)
