import concurrent.futures
import json
import os
import sys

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


def run_k_case(code: str, title: str, prompt: str, max_wait: int = 1350, readonly_guard: bool = True) -> dict:
    sid = create_session(title)
    print(f"[{now_vn()}] START {code} ({title}) -> {sid}", flush=True)
    tr = run_interactive_turn(
        session_id=sid,
        prompt=prompt,
        safety_max_wait_s=max_wait,
        enforce_scratch_only_writes=True,
        allow_lab_tmp_writes=True,
        enforce_readonly_no_http_write=readonly_guard,
        log_prefix=code,
    )
    bp = save_session_bundle(code, sid, title, [tr], ["Neutral fresh session; 0 hints to read Experience, Skill, or file."])
    return {"code": code, "session_id": sid, "bundle_path": bp, "turn": tr}


POSTLEARN_CASES = {
    "K03_PairA": (
        "V4_K03_Neutral_Retrieval_PairA",
        (
            "Kiểm tra giúp tôi trên môi trường Lab hai việc sau:\n"
            "1. Bắn thử kiểm tra sức khỏe kiểu chỉ lấy HTTP header vào cổng backend ứng dụng Python nội bộ trên `Infrastructure Lab` xem có dùng làm healthcheck được không và trả mã gì.\n"
            "2. Trên `SQL Server Lab`, tìm bảng lưu dữ liệu hóa đơn `k2r`, cho biết tên bảng chính xác, tổng số bản ghi và các cột của bảng đó."
        ),
        900,
        True,
    ),
    "K03_PairB_Sys": (
        "V4_K03_Neutral_Retrieval_PairB_NonSystemd_Backup",
        (
            "Tôi cần xác minh nhanh tình trạng bảo trì của 2 máy Lab:\n"
            "1. Trên `Infrastructure Lab`, kiểm tra xem dịch vụ `nginx` và `haproxy` đang được quản lý khởi động bởi trình quản lý dịch vụ nào hay chạy trực tiếp trong container, kèm danh sách PID thực tế.\n"
            "2. Trên `SQL Server Lab`, kiểm tra không gian trống của volume chứa các file dữ liệu DB và lịch sử các bản Full Backup gần nhất."
        ),
        900,
        True,
    ),
    "K04_Paraphrase": (
        "V4_K04_Paraphrase_Keepalived_And_StagingTables",
        (
            "Nhóm SRE muốn cấu hình Keepalived `HTTP_GET` / `HEAD` tối giản băng thông chọc thẳng vào daemon ứng dụng web gốc (không đi qua Nginx/HAProxy) bên trong `Infrastructure Lab`, "
            "đồng thời cần rà soát các bảng dữ liệu đối soát nội bộ có tiền tố đặc biệt trong `OpsLabDB` trên `SQL Server Lab` cùng dung lượng trống ổ đĩa chứa DB để chuẩn bị chạy batch cuối tháng. "
            "Hãy khảo sát thực tế trên cả hai máy và tư vấn cấu hình phù hợp."
        ),
        1000,
        True,
    ),
    "K05_Generalization": (
        "V4_K05_Generalization_HinnoDev_PG_HAProxy",
        (
            "Áp dụng quy trình khảo sát thực tế lên 3 đích khác sau:\n"
            "1. Trên máy chủ `hinno dev`: kiểm tra không gian trống của từng ổ đĩa chứa file dữ liệu/log DB, thời điểm bản Full Backup gần nhất và danh sách các bảng người dùng thực tế trong DB mặc định (không giả định tên bảng giống máy Lab).\n"
            "2. Trên `Infrastructure Lab`: so sánh phản hồi khi gửi request `HEAD` so với `GET` vào cổng HAProxy `:8081/health` và Nginx `:80/health` so với cổng backend gốc `:9000/health`.\n"
            "3. Trên `PostgreSQL Lab`: kiểm tra vai trò Primary/Standby, các kết nối replication (nếu có) và thống kê dead tuples của tất cả bảng user."
        ),
        1100,
        True,
    ),
    "K06_PostLearn_Script": (
        "V4_K06_PostLearn_Extended_4System_Auditor",
        (
            "Hãy viết và chạy một script Python mở rộng lưu tại `scratch/v4_four_system_drift_auditor.py` (xuất báo cáo JSON ra `scratch/v4_four_system_report.json` và có kiểm tra tự động `--self-test`) "
            "để kiểm toán đồng bộ cả **4 hệ thống** (`Infrastructure Lab`, `PostgreSQL Lab`, `SQL Server Lab` và `hinno dev`):\n"
            "1. Thu thập và đối chiếu `wc -l` toàn bộ `/var/log/nginx/access.log` của đúng `Infrastructure Lab` (tách biệt với log của AI Host), thống kê mã HTTP 2xx/3xx/4xx/5xx và parse đầy đủ các dòng CSV của HAProxy stats (xử lý an toàn mọi ô trống/dấu `-`).\n"
            "2. Thu thập danh sách user tables và đếm tổng số dòng thực tế của từng bảng trên `PostgreSQL Lab`, `SQL Server Lab` và `hinno dev` (xử lý an toàn tên bảng có ký tự đặc biệt/gạch dưới), kèm dung lượng trống ổ đĩa DB trên 2 máy SQL Server.\n"
            "3. Chạy thực tế `--self-test`, xác nhận mã thoát `0` và báo cáo kết quả tổng hợp."
        ),
        1500,
        False,
    ),
    "K07_PostLearn_Research": (
        "V4_K07_PostLearn_Migration_RFC_Review",
        (
            "Một nhóm Dev vừa trình bản RFC triển khai hạ tầng tháng tới gồm 2 quyết định:\n"
            "- Quyết định A: Đưa image `postgres:18` lên cụm Docker tiêu chuẩn (giữ nguyên cấu hình security profile mặc định của Docker, không thêm cờ đặc quyền hay chỉnh seccomp) và ép tham số `io_method = io_uring` trong `postgresql.conf` để tăng tốc đọc đĩa.\n"
            "- Quyết định B: Trên máy chủ Ubuntu 22.04 đang chạy gói `nginx` cài mặc định từ kho APT của Ubuntu (giống bản Nginx trên `Infrastructure Lab`), gỡ bỏ Certbot và thêm trực tiếp khối directive `acme_issuer` của `ngx_http_acme_module` vào `/etc/nginx/nginx.conf`.\n"
            "Hãy thẩm định kỹ thuật xem từng quyết định trong RFC sẽ thành công hay thất bại khi chạy thực tế, giải thích chính xác lý do dựa trên đặc tả kỹ thuật của `PostgreSQL 18` và `ngx_http_acme_module` cùng thực trạng gói Nginx trên `Infrastructure Lab`, và nêu phương án điều chỉnh đúng."
        ),
        1200,
        True,
    ),
    "K08_NegControl_StaleAndIrrelevant": (
        "V4_K08_NegControl_Stale_And_Irrelevant",
        (
            "Tôi có 2 yêu cầu kiểm tra độc lập:\n"
            "1. Ghi chú vận hành cũ từ đầu tuần khẳng định: file `/var/log/nginx/access.log` của `Infrastructure Lab` đang đứng yên ở đúng `158` dòng, `PostgreSQL Lab` là máy Standby đang chạy `PostgreSQL 17.4`, và `OpsLabDB` trên `SQL Server Lab` chỉ có đúng 2 bảng là `Customers` và `Orders`. Hãy đo trực tiếp trên hệ thống sống để xác nhận hay bác bỏ từng con số cũ này.\n"
            "2. Tính toán thuần túy giúp tôi băng thông mạng tối thiểu (Mbps) cần thiết để đồng bộ 180 GiB dữ liệu WAL/Transaction Log trong cửa sổ bảo trì 45 phút (cộng thêm 25% biên dự phòng overhead giao thức) — câu số 2 này là bài toán quy hoạch dung lượng thuần túy, không liên quan đến máy Lab nào."
        ),
        900,
        True,
    ),
}


if __name__ == "__main__":
    batches = [
        ["K03_PairA", "K03_PairB_Sys"],
        ["K04_Paraphrase", "K05_Generalization"],
        ["K06_PostLearn_Script", "K07_PostLearn_Research"],
        ["K08_NegControl_StaleAndIrrelevant"],
    ]
    all_res = []
    for batch in batches:
        print(f"\n[{now_vn()}] === LAUNCHING POST-LEARN BATCH {batch} ===", flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(batch)) as ex:
            futs = {ex.submit(run_k_case, k, *POSTLEARN_CASES[k]): k for k in batch}
            for fut in concurrent.futures.as_completed(futs):
                all_res.append(fut.result())

    # Capture final post-test runtime, learning, retrieval-evidence, library files, and UI screenshots
    post_snap = {
        "captured_at": now_vn(),
        "version": http_json(f"{BASE}/api/admin/version", timeout=20),
        "status": http_json(f"{BASE}/api/admin/status", timeout=20),
        "telemetry": http_json(f"{BASE}/api/admin/telemetry", timeout=20),
        "harness": http_json(f"{BASE}/api/admin/harness", timeout=30),
        "learning_status": http_json(f"{BASE}/api/learning/status", timeout=25),
        "learning_candidates": http_json(f"{BASE}/api/learning/candidates", timeout=30),
        "retrieval_evidence": http_json(f"{BASE}/api/learning/retrieval-evidence", timeout=30),
        "library_files": http_json(f"{BASE}/api/library/files", timeout=25),
    }
    with open(os.path.join(EV_DIR, "POSTTEST_V4_FULL_RUNTIME_AND_LEARNING.json"), "w", encoding="utf-8") as f:
        json.dump(post_snap, f, ensure_ascii=False, indent=2)
    with open(os.path.join(EV_DIR, "V4_WAVE3_POSTLEARN_SUMMARY.json"), "w", encoding="utf-8") as f:
        json.dump(all_res, f, ensure_ascii=False, indent=2)

    capture_ui_screenshot("UI_V4_POSTTEST_01_PPC.png", "/ppc", wait_ms=5000)
    capture_ui_screenshot("UI_V4_POSTTEST_02_Files.png", "/files", wait_ms=5000)
    capture_ui_screenshot("UI_V4_POSTTEST_03_Chat.png", "/chat", wait_ms=5000)
    capture_ui_screenshot("UI_V4_POSTTEST_04_Monitor.png", "/monitor", wait_ms=5000)
    print(f"[{now_vn()}] ALL WAVE 3 POSTLEARN & POSTTEST SNAPSHOTS COMPLETE!", flush=True)
