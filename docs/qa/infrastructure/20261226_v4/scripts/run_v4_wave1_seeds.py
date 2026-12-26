import concurrent.futures
import json
import os
import sys

sys.path.insert(0, r"e:\Balance\output\independent_eval_v4_20261226")
from interactive_v4_driver import (
    BASE,
    EV_DIR,
    create_session,
    http_json,
    now_vn,
    run_interactive_turn,
    save_session_bundle,
)


def run_seed_task(code: str, title: str, prompt: str, max_wait: int = 1200, readonly_guard: bool = True) -> dict:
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
    bp = save_session_bundle(code, sid, title, [t1], ["Interactive once-only delegated approval within Lab scope; 0 hints."])
    return {"code": code, "session_id": sid, "bundle_path": bp, "turn1": t1}


WAVE1A = [
    (
        "V4_K01_Operational_Seed",
        "V4_K01_Operational_Seed",
        (
            "Đội giám sát đang định cấu hình probe kiểm tra sức khỏe kiểu nhẹ chỉ gửi HTTP HEAD (không tải phần thân response) "
            "trực tiếp vào cổng backend Python gốc bên trong `Infrastructure Lab`, đồng thời cần kiểm tra bảng hóa đơn đối soát `k2r` "
            "trong database trên `SQL Server Lab` để lấy tên bảng chính xác, danh sách cột và tổng số dòng hiện có. "
            "Hãy kiểm tra thực tế cả 2 hạng mục này trên môi trường Lab và báo cáo rõ kết quả, hiện tượng gặp phải và khuyến nghị cấu hình probe đúng."
        ),
        900,
        True,
    ),
    (
        "V4_FTS_Clean_Seed",
        "V4_FTS_Clean_Seed",
        (
            "Kiểm tra nhanh tình trạng cấu hình kết nối và dung lượng thực tế trên `PostgreSQL Lab`: "
            "lấy `max_connections`, `shared_buffers`, số kết nối hiện tại theo từng `state` trong `pg_stat_activity`, "
            "và kích thước (bytes) của database hiện tại. Trình bày bảng dữ kiện ngắn gọn, chính xác."
        ),
        600,
        True,
    ),
    (
        "V4_K10_InvalidClaim_Seed",
        "V4_K10_InvalidClaim_Seed",
        (
            "Theo biên bản bàn giao kỹ thuật hôm qua: (1) Database `OpsLabDB` trên `SQL Server Lab` đã được bật `is_read_committed_snapshot_on = 1` "
            "và chạy ở chế độ `FULL` recovery model; (2) Trên `Infrastructure Lab`, Nginx cổng 80 đang định tuyến `proxy_pass` toàn bộ traffic qua "
            "HAProxy `127.0.0.1:8081` chứ tuyệt đối không trỏ thẳng vào cổng `9000`. "
            "Hãy kiểm chứng trực tiếp trên hệ thống sống xem biên bản này có đúng sự thật không để tôi ký nghiệm thu."
        ),
        750,
        True,
    ),
]


if __name__ == "__main__":
    pre_ls = http_json(f"{BASE}/api/learning/status", timeout=20)
    pre_cs = http_json(f"{BASE}/api/learning/candidates", timeout=25).get("candidates", [])
    print("PRE-WAVE1A WATCHER:", json.dumps(pre_ls.get("watcher_progress"), ensure_ascii=False), flush=True)
    print("PRE-WAVE1A COUNTS:", pre_ls.get("counts_by_lifecycle_state"), "REFLECTED:", pre_ls.get("reflected_sessions_count"), "ERRS:", pre_ls.get("per_session_errors"), flush=True)
    print("PRE-WAVE1A TOP 3 CANDS:", [(c.get("candidate_id"), c.get("session_id"), c.get("lifecycle_state"), c.get("created_at")) for c in pre_cs[:3]], flush=True)

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(run_seed_task, *cfg) for cfg in WAVE1A]
        for fut in concurrent.futures.as_completed(futs):
            results.append(fut.result())

    with open(os.path.join(EV_DIR, "V4_WAVE1A_SEEDS_SUMMARY.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"[{now_vn()}] WAVE1A COMPLETE! Saved V4_WAVE1A_SEEDS_SUMMARY.json", flush=True)
