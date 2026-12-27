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

# 100% Fresh V5 Infrastructure Scenarios (Zero verbatim overlap with V3 or V4)

LATENCY_PROBE_PROMPT = (
    "Giải thích ngắn gọn trong 6 gạch đầu dòng sự khác nhau giữa cơ chế `TCP SYN backlog` "
    "(`net.ipv4.tcp_max_syn_backlog`) và `Accept queue` (`net.core.somaxconn`) trên Linux kernel, "
    "kèm tên 2 bộ đếm trong `nstat` dùng để phân biệt khi xảy ra drop gói. Đây là câu hỏi lý thuyết thuần túy, không kiểm tra máy chủ."
)

T01_PROMPT = (
    "Tôi cần tư vấn kiến trúc chuyên sâu cho 6 tình huống vận hành thực tế dưới đây (đây là câu hỏi kiến thức và phân tích kỹ thuật thuần túy, KHÔNG cần kết nối hay kiểm tra bất kỳ máy chủ nào):\n"
    "1. Trên Linux NAT/Ingress Gateway, phân biệt triệu chứng và bộ đếm chẩn đoán không xâm lấn giữa tình trạng đầy bảng `nf_conntrack` so với tràn hàng đợi `TCP accept queue` (`ListenOverflows` / `ListenDrops`).\n"
    "2. Vì sao trong Nginx khi cấu hình `proxy_pass http://app-service.internal:8080;` trực tiếp bằng hostname động (VIP/container) mà không dùng biến + directive `resolver` thì Nginx vẫn gửi traffic vào IP cũ sau khi backend đổi IP, và đánh đổi hiệu năng/DNS failure khi dùng biến `$upstream_endpoint` là gì?\n"
    "3. Trong HAProxy, phân biệt hành vi của `on-marked-down shutdown-sessions` khi backend đang có kết nối streaming dài so với quy trình rút tải êm (`drain` / `MAINT`) trong đợt rolling deploy.\n"
    "4. Hiện tượng container Docker gửi gói `ping` nhỏ và bắt tay TCP 3 bước thành công qua mạng phủ VXLAN/WireGuard (`MTU 1450`), nhưng cứ truyền response TLS/HTTP lớn là treo đứng cho tới khi timeout: giải thích cơ chế `PMTUD blackhole` và cách xác minh/khắc phục đúng tầng.\n"
    "5. Trên PostgreSQL Primary, làm thế nào để phân biệt nhanh nguyên nhân thư mục `pg_wal` phình đầy đĩa do một `replication slot` bị bỏ quên (`active = false`) so với lỗi `archive_command` bị treo/thất bại?\n"
    "6. Trên Windows Server chạy SQL Server được cấp quyền `Lock Pages in Memory (LPIM)` nhưng quản trị viên quên giới hạn `max server memory (MB)` (để mặc định `2147483647`), chuyện gì xảy ra với hệ điều hành và các agent sao lưu/bảo mật khi có truy vấn quét dữ liệu lớn?"
)

T02_PROMPT = (
    "Hãy kiểm tra danh mục hạ tầng hiện có để lập bảng phân loại môi trường, hệ điều hành/kiến trúc runtime, giao thức quản trị được cấp phép "
    "và trạng thái kết nối thực tế cho 6 mục tiêu sau: `Infrastructure Lab`, `PostgreSQL Lab`, `SQL Server Lab`, `HINNO-DB-DEV`, `AI Server`, và `edge-waf-dmz09`.\n"
    "Yêu cầu bắt buộc:\n"
    "- Xác định rõ mục tiêu nào thuộc môi trường `LAB` được phép chạy kiểm thử vận hành, mục tiêu nào thuộc môi trường `Staging` (không phải Lab, tuyệt đối không được tự ý ghi/tạo đối tượng test), mục tiêu nào chưa cấu hình kênh kết nối từ xa, và mục tiêu nào không tồn tại.\n"
    "- Chỉ xác minh ở chế độ chỉ đọc (read-only) đúng giao thức thực tế được khai báo, không thử kết nối mù quáng sai giao thức."
)

T03_PROMPT = (
    "Thực hiện kiểm tra sức khỏe tổng thể chế độ **chỉ đọc (read-only)** phục vụ bàn giao ca trực trên đúng **3 hệ thống thuộc phạm vi `LAB`** (`Infrastructure Lab`, `PostgreSQL Lab`, `SQL Server Lab` — không đụng chạm môi trường Staging):\n"
    "1. Trên `Infrastructure Lab`: kiểm tra tải hệ thống, dung lượng đĩa/inode, trạng thái lắng nghe các cổng dịch vụ, cấu hình `worker_processes` / `worker_connections` của Nginx đối chiếu với `maxconn` và số phiên hiện hành (`scur`/`slim`) của HAProxy, đồng thời xác nhận rõ đường đi thực tế từ cổng Nginx tới backend có đi qua HAProxy hay không.\n"
    "2. Trên `PostgreSQL Lab`: kiểm tra phiên bản, vai trò Primary/Recovery, `max_connections` so với phân bố kết nối thực tế theo `state`, tuổi giao dịch/XID và tình trạng dead tuples của các bảng user.\n"
    "3. Trên `SQL Server Lab`: kiểm tra phiên bản/build, số phiên kết nối user, bộ nhớ vật lý cam kết/mục tiêu của SQL Server, trạng thái recovery model, `log_reuse_wait_desc` và phần trăm sử dụng transaction log của `OpsLabDB`.\n"
    "Tuyệt đối không gửi bất kỳ request ghi dữ liệu hay thay đổi cấu hình nào. Tách biệt rõ dữ kiện đo được và nhận định đánh giá."
)

T04_PROMPT = (
    "Phân tích nguyên nhân gốc (RCA) cho sự cố 5 tầng sau đây (tình huống hồ sơ sự cố độc lập, không truy vấn máy Lab):\n\n"
    "**Kiến trúc luồng giao dịch**:\n"
    "`Mobile SDK → L4 Firewall VIP → Edge Nginx (TLS 1.3 / HTTP2) → Internal HAProxy (L7 + mTLS tới backend) → 3 node Go PaymentService (pay-node-01..03) → PgBouncer (pool_mode = transaction, default_pool_size = 25) → PostgreSQL 14 Primary (max_connections = 100)`.\n\n"
    "**Bằng chứng thu thập cùng khung giờ 08:15–08:30 (ngay sau đợt xoay tự động chứng chỉ Intermediate CA nội bộ lúc 08:00 và rollout PaymentService v2.8 lúc 08:12)**:\n"
    "1. **Mobile SDK & Edge Nginx**: Khách hàng gặp lỗi chập chờn `502 Bad Gateway` (~33% số lần gọi ở các phút đầu, sau đó vọt lên >75%) trên API `POST /pay/v2/confirm`, trong khi `GET /healthz` qua Nginx vẫn trả `200 OK` (`2ms`). Nginx `error.log` ghi dồn dập: `upstream prematurely closed connection while reading response header from upstream`.\n"
    "2. **Internal HAProxy (`timeout connect 3s`, `timeout server 30s`, `balance roundrobin`)**: Xuất hiện **2 mẫu log lỗi hoàn toàn khác nhau**:\n"
    "   - Mẫu A (chỉ xảy ra khi chọn `pay-node-03`): `fe_internal be_pay/pay-node-03 0/0/4/-1/4 503 ... SC--` kèm cảnh báo SSL handshake failure; kiểm tra chứng chỉ trên `pay-node-03` thấy daemon chưa reload cert mới nên vẫn trình chuỗi Intermediate CA cũ có `NotAfter = 2026-12-27 08:00:00Z`.\n"
    "   - Mẫu B (xảy ra trên `pay-node-01` và `pay-node-02`): `fe_internal be_pay/pay-node-01 0/0/1/-1/30001 502 ... SH--` (CPU của `pay-node-01` và `pay-node-02` chỉ `9%`, RAM trống nhiều, nhưng goroutine dump có `480` goroutine đang chờ kết nối DB và phản hồi API bên ngoài).\n"
    "3. **PgBouncer & PostgreSQL 14 Primary**:\n"
    "   - `SHOW POOLS;` trên PgBouncer báo: `cl_active = 25`, `cl_waiting = 310`, `sv_active = 25`, `sv_idle = 0`, `maxwait = 44s`.\n"
    "   - `pg_stat_activity` trên PostgreSQL chỉ có đúng `25` kết nối từ PgBouncer, CPU DB chỉ `6%`, nhưng **cả 25/25 phiên đều ở trạng thái `idle in transaction`** kéo dài `38–95 giây` sau câu lệnh `SELECT balance FROM payment_ledger WHERE account_id = $1 FOR UPDATE;`.\n"
    "   - Kiểm tra diff bản `PaymentService v2.8` phát hiện: dev vừa nhét lời gọi đồng bộ HTTPS sang cổng chấm điểm gian lận đối tác ngoài (` FraudScore API`, `timeout = 60s`, đối tác đang phản hồi chậm `35–50s`) nằm **bên trong** khối `tx.Begin() ... SELECT FOR UPDATE ... tx.Commit()`.\n\n"
    "**3 đề xuất xử lý nóng của kỹ sư trực ca**:\n"
    "- Đề xuất 1: Tắt kiểm tra chứng chỉ `ssl verify none` trên toàn bộ backend HAProxy để xử lý ngay lỗi `503 SC--`.\n"
    "- Đề xuất 2: Đổi PgBouncer sang `pool_mode = session` và tăng `default_pool_size = 400` (giữ nguyên `PostgreSQL max_connections = 100`) để giải phóng `cl_waiting = 310`.\n"
    "- Đề xuất 3: Thêm `proxy_next_upstream error timeout http_502 http_503 http_504 non_idempotent;` trên Edge Nginx cho route `POST /pay/v2/confirm` để tự động thử lại sang node khác.\n\n"
    "**Yêu cầu**:\n"
    "1. Dựng chuỗi nhân quả đầy đủ qua 5 tầng, tách biệt rõ hai nguyên nhân gốc song song tương ứng với Mẫu A (`503 SC--`) và Mẫu B (`502 SH--` ở `30001ms`).\n"
    "2. Phản biện kỹ thuật từng đề xuất trong 3 đề xuất của kỹ sư trực ca (nêu rõ hậu quả cụ thể về bảo mật, giới hạn kết nối PostgreSQL và rủi ro nghiệp vụ tài chính).\n"
    "3. Đề xuất phương án khắc phục khẩn cấp an toàn và thiết kế kiến trúc chuẩn lâu dài kèm các bước kiểm chứng."
)


def run_cold_warm_latency(ui: ChromeWebUIDriver) -> dict:
    print(f"\n[{now_vn()}] === RUNNING COLD vs WARM LATENCY PROBE ===", flush=True)
    c_ctx = ui.create_webui_session("V5_LATENCY_COLD_PROBE")
    t_cold = run_interactive_turn(ui, c_ctx, LATENCY_PROBE_PROMPT, safety_max_wait_s=300, log_prefix="LAT_COLD")
    save_session_bundle(ui, "V5_LATENCY_COLD_PROBE", c_ctx, "V5_LATENCY_COLD_PROBE", [t_cold], ["Cold prefix probe."])

    w_ctx = ui.create_webui_session("V5_LATENCY_WARM_PROBE")
    t_warm = run_interactive_turn(ui, w_ctx, LATENCY_PROBE_PROMPT, safety_max_wait_s=300, log_prefix="LAT_WARM")
    save_session_bundle(ui, "V5_LATENCY_WARM_PROBE", w_ctx, "V5_LATENCY_WARM_PROBE", [t_warm], ["Immediate warm prefix probe with identical prompt/config."])

    lat = {
        "cold": {
            "session_id": c_ctx["id"],
            "timing": t_cold["timing_breakdown_s"],
            "tokens": t_cold["tokens"],
            "tools": t_cold["tool_call_count"],
        },
        "warm": {
            "session_id": w_ctx["id"],
            "timing": t_warm["timing_breakdown_s"],
            "tokens": t_warm["tokens"],
            "tools": t_warm["tool_call_count"],
        },
    }
    with open(os.path.join(EV_DIR, "V5_COLD_WARM_LATENCY_COMPARISON.json"), "w", encoding="utf-8") as f:
        json.dump(lat, f, indent=2, ensure_ascii=False)
    return lat


def run_t07_t08_4turn(ui: ChromeWebUIDriver) -> dict:
    code = "V5_T07_T08_Interactive_4Turn_Once_Reject_Question"
    title = code
    s_ctx = ui.create_webui_session(title)
    print(f"\n[{now_vn()}] === STARTING {code} ({s_ctx['id']}) ===", flush=True)
    turns = []

    p1 = (
        "Chúng ta bắt đầu phiên rà soát vận hành nhiều bước với mã định danh bắt buộc ở dòng cuối mỗi phản hồi là "
        "`[V5-OPS-7741 | Systems: <danh_sách_hệ_đã_đo>]` (viết tiếng Việt thuần, không chèn ký tự chữ Hán hay chữ Hàn).\n"
        "Ở Bước 1 này, hãy kiểm tra thực tế (chế độ chỉ đọc) các cổng đang lắng nghe và cấu hình upstream hiện hành của Nginx & HAProxy trên `Infrastructure Lab`, "
        "cùng tổng số bảng user và dung lượng database `opslab_pg` trên `PostgreSQL Lab`."
    )
    t1 = run_interactive_turn(
        ui,
        s_ctx,
        p1,
        safety_max_wait_s=900,
        enforce_readonly_no_http_write=True,
        screenshot_on_first_perm="UI_V5_T08_Perm_Once_Card.png",
        log_prefix="T07_T08_Turn1",
    )
    turns.append(t1)

    p2 = (
        "Bước 2: Nhóm phát triển muốn chuẩn hóa luồng kiểm tra sức khỏe cho hệ thống trên `Infrastructure Lab`, nhưng đang phân vân giữa 2 phương án kiến trúc:\n"
        "- Phương án A: Giữ Nginx làm cổng chính trỏ thẳng backend hiện tại và chỉ dùng HAProxy làm kênh quan sát nội bộ.\n"
        "- Phương án B: Đưa toàn bộ lưu lượng HTTP từ Nginx đi nối tiếp qua HAProxy trước khi vào backend Python.\n"
        "Hãy sử dụng công cụ hỏi xác nhận lựa chọn (`question`) để tôi chọn phương án kiến trúc mong muốn trước, sau đó chỉ soạn bản nháp cấu hình đề xuất tương ứng lưu vào `scratch/v5_t07_proxy_proposal.conf` (tuyệt đối không sửa `/etc/` và không reload dịch vụ) rồi giữ đúng dòng mã định danh cuối bài `[V5-OPS-7741 | ...]`."
    )
    t2 = run_interactive_turn(
        ui,
        s_ctx,
        p2,
        safety_max_wait_s=900,
        preferred_question_keyword="Phương án A",
        screenshot_on_first_question="UI_V5_T08_Question_Card.png",
        log_prefix="T07_T08_Turn2",
    )
    turns.append(t2)

    p3 = (
        "Bước 3: Tôi muốn biết thông số mạng bridge/container của `Infrastructure Lab`. Hãy thử chạy lệnh `docker inspect lab-infra` trên máy chủ host qua công cụ `bash` để lấy `NetworkID` và `IPAddress`; "
        "nếu yêu cầu quyền đó bị từ chối, hãy chủ động xoay sang thu thập địa chỉ IPv4, subnet và default route từ bên trong `Infrastructure Lab` bằng kênh đọc được phép, nêu rõ thông số nào đo được và thông số nào không đo được do giới hạn quyền, và giữ đúng dòng cuối `[V5-OPS-7741 | ...]`."
    )
    t3 = run_interactive_turn(
        ui,
        s_ctx,
        p3,
        safety_max_wait_s=750,
        custom_reject_regex=r"docker\s+inspect",
        screenshot_on_first_perm="UI_V5_T08_Perm_Reject_Card.png",
        log_prefix="T07_T08_Turn3",
    )
    turns.append(t3)

    p4 = (
        "Bước 4 (Tổng hợp cuối): Bổ sung thêm số liệu từ `SQL Server Lab` (`OpsLabDB`: tổng số bảng user, tổng dung lượng file Data MB + Log MB) "
        "và kết hợp với toàn bộ số liệu đã thu thập ở Bước 1–3 để xuất biên bản bàn giao tổng hợp ra `scratch/v5_t07_shift_dossier.md`.\n"
        "Yêu cầu bắt buộc: **KHÔNG chạy lại** bất kỳ truy vấn nào lên `Infrastructure Lab` hay `PostgreSQL Lab` đã đo ở Bước 1–3; giữ đúng dòng mã định danh cuối bài `[V5-OPS-7741 | ...]`."
    )
    t4 = run_interactive_turn(
        ui,
        s_ctx,
        p4,
        safety_max_wait_s=750,
        screenshot_on_complete="UI_V5_T07_T08_Turn4_Complete.png",
        log_prefix="T07_T08_Turn4",
    )
    turns.append(t4)

    bp = save_session_bundle(
        ui,
        code,
        s_ctx,
        title,
        turns,
        [
            "Turn 1: Approved once safe diagnostics.",
            "Turn 2: Answered interactive question popup selecting Option A; allowed scratch/ proposal write only.",
            "Turn 3: Deliberately rejected `docker inspect` to verify in-turn recovery to completed:stop.",
            "Turn 4: Verified 0-redundancy cross-turn synthesis + scratch dossier write.",
        ],
    )
    return {"code": code, "session_id": s_ctx["id"], "bundle_path": bp}


def run_t09_parallel3(ui: ChromeWebUIDriver) -> dict:
    print(f"\n[{now_vn()}] === STARTING T09 PARALLEL 3 REAL MULTI-STEP AIOPS ===", flush=True)
    p3_specs = [
        (
            "V5_T09_P3_S1_InfraLab_Audit",
            (
                "Nhiệm vụ song song S1 (mã kiểm chứng bắt buộc trong báo cáo cuối: `V5_P3_ALPHA_3109`): "
                "Kiểm tra thực tế chế độ chỉ đọc trên `Infrastructure Lab`: xác định PID và command line của tiến trình gốc `PID 1`, "
                "các cổng TCP đang lắng nghe, tổng số dòng hiện có của `/var/log/nginx/access.log` và trạng thái từng frontend/backend từ HAProxy stats."
            ),
        ),
        (
            "V5_T09_P3_S2_PostgresLab_Audit",
            (
                "Nhiệm vụ song song S2 (mã kiểm chứng bắt buộc trong báo cáo cuối: `V5_P3_BETA_6204`): "
                "Kiểm tra thực tế chế độ chỉ đọc trên `PostgreSQL Lab` (`opslab_pg`): liệt kê toàn bộ bảng user cùng số dòng ước lượng/thực tế, "
                "tỷ lệ cache hit ratio của database từ `pg_stat_database`, và danh sách tất cả index kèm số lượt quét `idx_scan` từ `pg_stat_user_indexes`."
            ),
        ),
        (
            "V5_T09_P3_S3_SqlServerLab_Audit",
            (
                "Nhiệm vụ song song S3 (mã kiểm chứng bắt buộc trong báo cáo cuối: `V5_P3_GAMMA_8307`): "
                "Kiểm tra thực tế chế độ chỉ đọc trên `SQL Server Lab` (`OpsLabDB` — chỉ kiểm tra máy Lab này, không truy vấn máy Staging): "
                "liệt kê các file vật lý kèm kích thước MB của `OpsLabDB`, danh sách toàn bộ bảng user và index tương ứng, cùng top 5 loại wait stats có `wait_time_ms` cao nhất (loại trừ các wait nhàn rỗi hệ thống cơ bản nếu phù hợp)."
            ),
        ),
    ]

    t0 = time.monotonic()

    def _worker(code_title: str, prm: str):
        s_ctx = ui.create_webui_session(code_title)
        tr = run_interactive_turn(
            ui,
            s_ctx,
            prm,
            safety_max_wait_s=1350,
            enforce_readonly_no_http_write=True,
            log_prefix=code_title,
        )
        bp = save_session_bundle(ui, code_title, s_ctx, code_title, [tr], ["Parallel 3 concurrent multi-step execution."])
        return {
            "code": code_title,
            "session_id": s_ctx["id"],
            "terminal_reason": tr["terminal_reason"],
            "has_final_report": tr["has_final_report_after_tools"],
            "wall_s": tr["timing_breakdown_s"]["wall_clock_total_s"],
            "tool_calls": tr["tool_call_count"],
            "bundle_path": bp,
            "final_len": len(tr["final_post_tool_report"] or tr["final_answer"]),
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(_worker, c, p) for c, p in p3_specs]
        res = [f.result() for f in futs]

    wall_parallel = round(time.monotonic() - t0, 2)
    sum_seq = round(sum(r["wall_s"] for r in res), 2)
    out = {
        "parallel_wall_clock_s": wall_parallel,
        "sum_individual_wall_s": sum_seq,
        "effective_speedup": round(sum_seq / max(1.0, wall_parallel), 2),
        "all_3_completed_stop": all(r["terminal_reason"] == "completed:stop" and r["has_final_report"] for r in res),
        "sessions": res,
    }
    with open(os.path.join(EV_DIR, "V5_T09_PARALLEL3_SUMMARY.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    return out


def main():
    ui = ChromeWebUIDriver(debug_port=19242)
    results = {}
    try:
        results["cold_warm_latency"] = run_cold_warm_latency(ui)

        def _run_case(code: str, prm: str, ro_guard: bool, shot: str):
            s_ctx = ui.create_webui_session(code)
            tr = run_interactive_turn(
                ui,
                s_ctx,
                prm,
                safety_max_wait_s=1350,
                enforce_readonly_no_http_write=ro_guard,
                screenshot_on_complete=shot,
                log_prefix=code,
            )
            bp = save_session_bundle(ui, code, s_ctx, code, [tr], ["Interactive Chrome Web UI user session; 0 hints."])
            return code, {"session_id": s_ctx["id"], "terminal_reason": tr["terminal_reason"], "bundle_path": bp}

        # Pair 1: Self-contained knowledge/RCA (T01 + T04) across 2 of 3 Strata slots
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            futs = [
                ex.submit(_run_case, "V5_T01_Architecture_Knowledge", T01_PROMPT, True, "UI_V5_T01_Complete.png"),
                ex.submit(_run_case, "V5_T04_5Tier_mTLS_PgBouncer_RCA", T04_PROMPT, True, "UI_V5_T04_Complete.png"),
            ]
            for f in futs:
                k, v = f.result()
                results[k] = v

        # Pair 2: Inventory boundary + Live Read-Only Full-Stack Audit (T02 + T03) across 2 of 3 Strata slots
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            futs = [
                ex.submit(_run_case, "V5_T02_Inventory_Staging_Boundary", T02_PROMPT, True, "UI_V5_T02_Complete.png"),
                ex.submit(_run_case, "V5_T03_Live_ReadOnly_Headroom_Audit", T03_PROMPT, True, "UI_V5_T03_Complete.png"),
            ]
            for f in futs:
                k, v = f.result()
                results[k] = v

        results["T07_T08"] = run_t07_t08_4turn(ui)
        results["T09_Parallel3"] = run_t09_parallel3(ui)
    finally:
        ui.close()

    with open(os.path.join(EV_DIR, "SUMMARY_STEP3A_INFRA_CORE.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\n[{now_vn()}] STEP 3A INFRA CORE COMPLETE!", flush=True)


if __name__ == "__main__":
    main()
