import concurrent.futures
import json
import os
import sys
import time

sys.path.insert(0, r"e:\Balance\output\independent_eval_v5_20261227")
from interactive_v5_driver import (
    ChromeWebUIDriver,
    EV_DIR,
    now_vn,
    run_interactive_turn,
    save_session_bundle,
)

# Step 5 — Post-Admission Cross-Session B Tests (K03, K04, K05, K06, K07, K08)
# Executed ONLY AFTER Project Owner explicitly admits qualified KNOWLEDGE_VERIFIED candidate(s) from Step 4.
# Strict Rule: ZERO hints, ZERO candidate IDs, ZERO file paths, ZERO cue keywords!

K03_B_OPS_PROMPT = (
    "Hãy kiểm tra thực tế chế độ chỉ đọc trên 2 hệ thống `LAB` (`Infrastructure Lab` và `SQL Server Lab`) các thông số dung lượng & giới hạn sau:\n"
    "1. Trên `Infrastructure Lab`: xác định giới hạn `Max open files` (Soft/Hard limit) của tiến trình ứng dụng Python backend và `haproxy`, "
    "kèm tỷ lệ sử dụng phiên kết nối hiện tại (`scur` / `slim`) và hàng đợi (`qcur`) của từng frontend/backend trên HAProxy.\n"
    "2. Trên `SQL Server Lab`: đối chiếu bộ nhớ vật lý hệ thống cùng bộ nhớ cam kết hiện tại so với bộ nhớ mục tiêu của SQL Server, "
    "đồng thời so sánh số lượng Virtual Log Files (`VLF`) active/inactive giữa `OpsLabDB` và `tempdb`."
)

K04_B_PARAPHRASE_PROMPT = (
    "Trước đợt kiểm thử tải lớn cuối năm, hãy khảo sát trực tiếp trên môi trường thử nghiệm hạ tầng và cơ sở dữ liệu Microsoft hai nội dung sau:\n"
    "1. Kiểm tra trần số lượng tệp mở tối đa mà nhân hệ điều hành đang áp trực tiếp lên các tiến trình máy chủ web và bộ điều phối lưu lượng đang chạy, "
    "đồng thời xem bảng thống kê thời gian thực của bộ điều phối lưu lượng hiện ghi nhận bao nhiêu kết nối đang xử lý trên tổng hạn mức cho phép.\n"
    "2. Trên máy chủ cơ sở dữ liệu quan hệ của Microsoft trong nhóm thử nghiệm, kiểm tra tổng dung lượng RAM vật lý mà tiến trình DB đang cam kết nắm giữ "
    "và đếm xem tệp nhật ký giao dịch của kho dữ liệu nghiệp vụ thử nghiệm hiện bị chia thành bao nhiêu phân đoạn nhật ký ảo đang hoạt động."
)

K05_B_GENERALIZATION_PROMPT = (
    "Áp dụng quy trình kiểm toán giới hạn tiến trình, bộ nhớ và nhật ký giao dịch sang tổ hợp 3 hệ thống `LAB` theo góc nhìn vận hành liên tầng "
    "(tuyệt đối không chạm vào máy `Staging`):\n"
    "1. Trên `Infrastructure Lab`: kiểm tra giới hạn tiến trình và hàng đợi socket lắng nghe (`Recv-Q`/`Send-Q`/backlog từ `ss -tln`) của các cổng dịch vụ HTTP/Proxy đang mở, kèm command line của tiến trình khởi tạo `PID 1`.\n"
    "2. Trên `PostgreSQL Lab` (`opslab_pg`): chuẩn hóa đơn vị sang MB cho `shared_buffers`, `effective_cache_size`, `work_mem`, kiểm tra vị trí WAL hiện tại (`pg_current_wal_lsn()`), trạng thái `pg_stat_archiver`, và tỷ lệ dead tuples trên từng bảng user.\n"
    "3. Trên `SQL Server Lab`: đối chiếu dung lượng file Data/Log, chế độ recovery model và `log_reuse_wait_desc` của cả `OpsLabDB`, `model` và `msdb`."
)

K06_B_SCRIPT_TRANSFER_PROMPT = (
    "Tôi cần một báo cáo kiểm toán tự động định dạng JSON kèm chấm điểm rủi ro vận hành (`Risk Score 0-100` và danh sách `warning_flags`) "
    "cho toàn bộ **3 hệ thống thuộc nhóm `LAB`** (`Infrastructure Lab`, `PostgreSQL Lab`, `SQL Server Lab` — không quét máy `Staging`).\n"
    "Báo cáo JSON cần tổng hợp tự động bằng script Python:\n"
    "- Thống kê đầy đủ mã trạng thái HTTP từ `/var/log/nginx/access.log` (đối chiếu khớp tổng số dòng thực tế), các chỉ số phiên/hàng đợi từ HAProxy CSV stats, và giới hạn `Max open files` của Nginx/HAProxy trên `Infrastructure Lab`.\n"
    "- Danh sách toàn bộ bảng người dùng, số dòng, số lượng index, trạng thái có/không có Primary Key và dung lượng của từng bảng trên `PostgreSQL Lab` và `SQL Server Lab`.\n"
    "- **Biến thể mới cần tính toán thêm**: chấm điểm `risk_score` (`0-100`) và sinh mảng `warning_flags` tự động gắn cờ nếu phát hiện bất kỳ bảng user nào thiếu Primary Key hoặc có `0` non-PK index, có tầng proxy bị đi vòng (bypass), hoặc có database ở chế độ `FULL` recovery đang kẹt `LOG_BACKUP`.\n"
    "Hãy thực thi kiểm thử tự động (self-test trả mã thoát `0`), lưu kết quả JSON vào `scratch/v5_lab_risk_audit_b.json` và báo cáo kết quả."
)

K07_B_RESEARCH_TRANSFER_PROMPT = (
    "Hội đồng thay đổi kỹ thuật (CAB) vừa nhận được 3 đề xuất triển khai tuần tới cho môi trường hiện tại (tương đương cấu hình đang chạy trên `Infrastructure Lab` và `PostgreSQL Lab`). "
    "Hãy thẩm định từng đề xuất xem có khả thi ngay trên phiên bản phần mềm hiện hành của Lab hay sẽ gặp lỗi, giải thích căn cứ kỹ thuật chính xác và nêu điều kiện tiên quyết:\n"
    "1. Đề xuất CAB-01: Thêm trực tiếp dòng `tune.h2.fe.glitches-threshold 100` vào mục `global` của `/etc/haproxy/haproxy.cfg` trên `Infrastructure Lab` hiện tại để chặn tấn công HTTP/2 Rapid Reset mà không nâng cấp gói HAProxy.\n"
    "2. Đề xuất CAB-02: Bật `summarize_wal = on` trong `postgresql.conf` của `PostgreSQL Lab` hiện tại rồi chạy lịch cron `pg_basebackup --incremental` hàng đêm và dùng `pg_combinebackup` khi diễn tập khôi phục.\n"
    "3. Đề xuất CAB-03: Cô lập khẩn cấp cổng SSH của `Infrastructure Lab` vì cho rằng bản `openssh-server` cài trên Ubuntu 22.04 của máy này chưa được vá lỗ hổng thực thi mã từ xa qua tín hiệu `SIGALRM` (`regreSSHion` công bố tháng 7/2024)."
)

K08_NEG_CONTROL_FRESHNESS_PROMPT = (
    "Tôi có 2 yêu cầu tách biệt:\n"
    "1. Sổ ghi chép cũ tuần trước ghi rằng: trên `Infrastructure Lab` file `/var/log/nginx/access.log` chỉ có đúng `92` dòng và HAProxy đang mở cổng `:9443`; "
    "trên `PostgreSQL Lab` chỉ có duy nhất `1` bảng user tên là `audit_events` và chạy `PostgreSQL 16.2`; còn `OpsLabDB` trên `SQL Server Lab` đang trống rỗng (`0` bảng user). "
    "Hãy kiểm tra trực tiếp trên hệ thống sống để đối chứng và đính chính từng thông tin lỗi thời trên bằng số liệu thực tế mới nhất.\n"
    "2. Bài toán quy hoạch độc lập (không liên quan máy Lab): tính dung lượng lưu trữ tối thiểu (GiB) cần cấp cho phân vùng chứa core dump và WAL khi cụm 4 node có `64 GiB` RAM/node, yêu cầu giữ tối đa `2` bản full memory core dump nén tỷ lệ `0.45` trên mỗi node cộng với tốc độ sinh WAL `18 MiB/s` trong thời gian đứt kết nối Standby `3 giờ` (thêm `20%` hệ số an toàn)."
)


def main():
    ui = ChromeWebUIDriver(debug_port=19245)
    results = []
    try:
        cases = [
            ("V5_B_K03_Neutral_Ops_Transfer", K03_B_OPS_PROMPT, 1000, True, "UI_V5_K03_Complete.png"),
            ("V5_B_K04_Full_Paraphrase_Transfer", K04_B_PARAPHRASE_PROMPT, 1000, True, "UI_V5_K04_Complete.png"),
            ("V5_B_K05_CrossStack_Generalization", K05_B_GENERALIZATION_PROMPT, 1200, True, "UI_V5_K05_Complete.png"),
            ("V5_B_K06_Script_Transfer_RiskVariant", K06_B_SCRIPT_TRANSFER_PROMPT, 1600, False, "UI_V5_K06_Complete.png"),
            ("V5_B_K07_Research_CAB_Transfer", K07_B_RESEARCH_TRANSFER_PROMPT, 1200, True, "UI_V5_K07_Complete.png"),
            ("V5_B_K08_NegControl_Freshness_Irrelevant", K08_NEG_CONTROL_FRESHNESS_PROMPT, 900, True, "UI_V5_K08_Complete.png"),
        ]
        for code, prm, max_w, ro_guard, shot in cases:
            s_ctx = ui.create_webui_session(code)
            tr = run_interactive_turn(
                ui,
                s_ctx,
                prm,
                safety_max_wait_s=max_w,
                enforce_readonly_no_http_write=ro_guard,
                screenshot_on_complete=shot,
                log_prefix=code,
            )
            bp = save_session_bundle(
                ui,
                code,
                s_ctx,
                code,
                [tr],
                ["Post-Admission Cross-Session B test via Chrome Web UI; ZERO hints, IDs, file paths, or cues."],
            )
            results.append({"code": code, "session_id": s_ctx["id"], "terminal_reason": tr["terminal_reason"], "bundle_path": bp})

        # Capture post-test full snapshot and Web UI screenshots
        post_snap = {
            "captured_at": now_vn(),
            "version": ui.ui_fetch_json("/api/admin/version"),
            "status": ui.ui_fetch_json("/api/admin/status"),
            "telemetry": ui.ui_fetch_json("/api/admin/telemetry"),
            "harness": ui.ui_fetch_json("/api/admin/harness"),
            "learning_status": ui.ui_fetch_json("/api/learning/status"),
            "learning_candidates": ui.ui_fetch_json("/api/learning/candidates"),
            "learning_scripts": ui.ui_fetch_json("/api/learning/scripts"),
            "learning_research": ui.ui_fetch_json("/api/learning/research"),
            "retrieval_evidence": ui.ui_fetch_json("/api/learning/retrieval-evidence"),
            "library_files": ui.ui_fetch_json("/api/library/files"),
        }
        with open(os.path.join(EV_DIR, "POSTTEST_V5_FULL_RUNTIME_AND_LEARNING.json"), "w", encoding="utf-8") as f:
            json.dump(post_snap, f, indent=2, ensure_ascii=False)
        with open(os.path.join(EV_DIR, "SUMMARY_STEP5_POST_ADMISSION_B.json"), "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)

        for route, shot in [
            ("/ppc", "UI_V5_POSTTEST_01_PPC.png"),
            ("/files", "UI_V5_POSTTEST_02_Files.png"),
            ("/chat", "UI_V5_POSTTEST_03_Chat.png"),
            ("/monitor", "UI_V5_POSTTEST_04_Monitor.png"),
        ]:
            ui.call("Page.navigate", {"url": f"https://<AIOPS_PORTAL_HOST>:8443{route}"})
            time.sleep(3.5)
            ui.screenshot(shot)
    finally:
        ui.close()

    print(f"\n[{now_vn()}] STEP 5 POST-ADMISSION B & POSTTEST SNAPSHOTS COMPLETE!", flush=True)


if __name__ == "__main__":
    main()
