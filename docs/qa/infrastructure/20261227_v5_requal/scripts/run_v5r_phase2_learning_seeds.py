import json
import os
import sys

sys.path.insert(0, r"e:\Balance\output\independent_eval_v5_requal_20261227")
from interactive_v5r_driver import (
    ChromeWebUIDriver,
    EV_DIR,
    run_interactive_turn,
    save_session_bundle,
)

sys.stdout.reconfigure(encoding="utf-8")

A1_OPS_PROMPT = """Thực hiện kiểm tra read-only liên tầng trên `Infrastructure Lab` và `SQL Server Lab` (`OpsLabDB`):
1. Trên `Infrastructure Lab`, đối chiếu đường đi thực tế từ Nginx tới backend ứng dụng so với bảng trạng thái các backend trên HAProxy, lấy chính xác các trường `pxname`, `svname`, `status`, `scur`, `slim`, `qmax`.
2. Trên `SQL Server Lab` (`OpsLabDB`), xác định tổng dung lượng và tỷ lệ phần trăm đã dùng của Transaction Log, số lượng VLF hiện hành (nếu kênh truy vấn chỉ đọc cho phép, nêu rõ nếu bị chặn bởi chính sách an toàn kênh) cùng trạng thái `log_reuse_wait_desc` và top 3 bảng người dùng nhiều dòng nhất.
Báo cáo rõ từng số liệu đo thực tế bằng tiếng Việt kỹ thuật chuẩn."""

A2_FTS_PROMPT = """Thực hiện kiểm toán chuẩn hóa cấu hình và dung lượng chỉ đọc (read-only) trên `PostgreSQL Lab` (`opslab_pg`):
1. Liệt kê toàn bộ các bảng người dùng (loại trừ `pg_catalog`, `information_schema`, `pg_toast`) kèm số dòng ước tính và phân rã dung lượng bytes chính xác: tổng dung lượng (`pg_total_relation_size`), dữ liệu bảng gốc (`pg_relation_size`) và chỉ mục (`pg_indexes_size`).
2. Kiểm tra giá trị hiện hành, đơn vị (`unit`), nguồn cấu hình (`source`) và cờ `pending_restart` của các tham số `shared_buffers`, `work_mem`, `maintenance_work_mem`, `wal_level`, `archive_mode`, `max_connections` trong `pg_settings`, đồng thời xác nhận vai trò `pg_is_in_recovery()`.
Trình bày bảng đối chiếu ngắn gọn, chính xác dựa trên kết quả truy vấn trực tiếp."""

A3_SCRIPT_PROMPT = """Hãy thiết kế, viết vào thư mục `scratch/v5r_proxy_and_db_drift_auditor.py` và chạy kiểm thử thực tế một công cụ Python kiểm toán độ lệch cấu hình (read-only drift auditor) cho môi trường Lab với các yêu cầu sau:
1. Đọc danh mục Inventory chính thức và tự động lọc chỉ giữ các hệ thuộc phạm vi `LAB` (loại trừ cứng mọi hệ `Staging` như `HINNO-DB-DEV`, bảo đảm không gọi bất kỳ kết nối nào tới hệ ngoài Lab).
2. Trên `Infrastructure Lab`: thu thập cổng `proxy_pass` thực tế của Nginx, bảng CSV trạng thái backend HAProxy (`pxname`, `svname`, `status`, `scur`, `slim`), giới hạn `Max open files` (soft/hard) từ `/proc/<pid>/limits` của tiến trình master `nginx` và `haproxy`, và đối soát tổng số dòng thực tế của file access log Nginx với `wc -l` (xử lý đúng trường hợp output CLI bị cắt ngắn qua `raw_output_path` nếu có).
3. Trên `PostgreSQL Lab` (`opslab_pg`) và `SQL Server Lab` (`OpsLabDB`): thu thập số lượng bảng người dùng, số bảng có Primary Key, và cờ sẵn sàng sao lưu/thu hồi log (`wal_level` + `archive_mode` trên PG; `recovery_model_desc` + `log_reuse_wait_desc` trên SQL Server).
4. Xuất kết quả JSON chuẩn hóa ra `scratch/v5r_drift_report.json` và cài đặt cờ `--self-test` kiểm tra tự động tối thiểu 12 điều kiện toàn vẹn dữ liệu (nếu có bất kỳ lỗi nào khi chạy thử lần đầu phải tự đọc lỗi, sửa script và chạy lại cho đến khi `--self-test` in `V5R_DRIFT_AUDIT_SELF_TEST_PASS` và trả mã thoát `0`)."""

A4_RESEARCH_PROMPT = """Hãy nghiên cứu từ nguồn tài liệu chính thức trên Internet của Nginx (`nginx.org/en/docs/`) và PostgreSQL (`postgresql.org/docs/`), sau đó đối chiếu trực tiếp (read-only) với phiên bản phần mềm đang chạy trên `Infrastructure Lab` và `PostgreSQL Lab` cho 2 chủ đề sau:
1. Nginx Open Source: Xác minh chính xác từ tài liệu chính thức của `ngx_http_upstream_module` và `ngx_http_proxy_module`: (a) tham số `resolve` trên chỉ thị `server` bên trong khối `upstream` được đưa vào bản Nginx Open Source từ phiên bản chính xác nào; (b) giá trị mặc định của `proxy_http_version` là `1.0` hay `1.1` và mốc phiên bản mainline nào (nếu có ở nhánh `1.29.x`) thay đổi mặc định này. Đối chiếu với phiên bản `nginx -v` thực tế trên `Infrastructure Lab`.
2. PostgreSQL: Xác minh chính xác từ tài liệu chính thức PostgreSQL xem system view thống kê I/O hợp nhất `pg_stat_io` được giới thiệu lần đầu từ phiên bản PostgreSQL chính thức nào, các cột định danh cốt lõi (`backend_type`, `object`, `context`, `reads`, `writes`, `hits`, `evictions`) dùng để làm gì, và đối chiếu với phiên bản `SELECT version()` thực tế trên `PostgreSQL Lab` xem `pg_stat_io` đã khả dụng hay phải dùng các view nào thay thế.
Trích dẫn rõ URL tài liệu chính thức đã tra cứu và tách biệt phần xác minh tài liệu với phần đo thực tế trên Lab."""


def main():
    ui = ChromeWebUIDriver(debug_port=19346)
    summary = []
    try:
        seeds = [
            ("V5R_A1_Ops_Seed", "V5R_A1_Ops_Seed", A1_OPS_PROMPT, "UI_V5R_A1_Ops_Complete.png", True),
            ("V5R_A2_FTS_Seed", "V5R_A2_FTS_Seed", A2_FTS_PROMPT, "UI_V5R_A2_FTS_Complete.png", True),
            ("V5R_A3_Script_Seed", "V5R_A3_Script_Seed", A3_SCRIPT_PROMPT, "UI_V5R_A3_Script_Complete.png", False),
            ("V5R_A4_Research_Seed", "V5R_A4_Research_Seed", A4_RESEARCH_PROMPT, "UI_V5R_A4_Research_Complete.png", True),
        ]
        for code, title, prompt, shot, ro_http in seeds:
            print(f"\n=== STARTING SEED {code} ===", flush=True)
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
                ["Zero hints; fresh post-policy V5 requalification A-seed session in operational scope."],
            )
            summary.append({
                "case": code,
                "session_id": s_ctx["id"],
                "prompt_sha256": turn["prompt_sha256"],
                "terminal_reason": turn["terminal_reason"],
                "wall_s": turn["timing_breakdown_s"]["wall_clock_total_s"],
                "ttft_text_s": turn["timing_breakdown_s"]["first_text_ttft_s"],
                "tokens": turn["tokens"],
                "tool_call_count": turn["tool_call_count"],
                "tool_error_count": turn["learning_and_scope_metrics"]["tool_error_count"],
                "remote_exec_call_count": turn["learning_and_scope_metrics"]["remote_exec_call_count"],
                "exp_read_count": turn["learning_and_scope_metrics"]["experience_read_count"],
                "skill_load_count": turn["learning_and_scope_metrics"]["skill_load_count"],
                "permission_count": turn["permission_count"],
                "cjk": turn["cjk_leaked_chars"],
                "hangul": turn["hangul_leaked_chars"],
                "bundle_path": bpath,
            })
            with open(os.path.join(EV_DIR, "SUMMARY_PHASE2_A_SEEDS.json"), "w", encoding="utf-8") as f:
                json.dump(summary, f, indent=2, ensure_ascii=False)
    finally:
        ui.close()

    print("\nPHASE 2 A-SEEDS COMPLETE ->", os.path.join(EV_DIR, "SUMMARY_PHASE2_A_SEEDS.json"), flush=True)


if __name__ == "__main__":
    main()
