import concurrent.futures
import json
import os
import re
import time
from interactive_v3_driver import (
    BASE,
    DIR_Q,
    EV_DIR,
    OC_BASE,
    OUT_ROOT,
    capture_ui_screenshot,
    create_session,
    http_json,
    now_vn,
    run_interactive_turn,
)


def extract_learning_retrieval_trace(msgs: list) -> dict:
    """
    Inspect every tool call in the session to distinguish:
    - explicit harness_library / INDEX.md / EXPERIENCE.md retrieval
    - skill tool invocations
    - workspace memory / AGENTS.md / references reads
    - live operational tool calls & errors
    """
    harness_reads = []
    skill_loads = []
    other_doc_reads = []
    tool_sequence = []
    tool_errors = []

    for m in msgs:
        for pt in m.get("parts", []):
            if pt.get("type") != "tool":
                continue
            tname = pt.get("tool", "")
            st = pt.get("state") or {}
            inp = st.get("input") or {}
            out = str(st.get("output") or "")
            err = st.get("error")
            status = st.get("status")

            target_str = json.dumps(inp, ensure_ascii=False)
            is_err = bool(err) or status == "error"
            if not is_err:
                if '"ok": false' in out.lower() or "traceback (most recent call last)" in out.lower():
                    is_err = True
                elif re.search(r"(?:command not found|exit code 127|status:\s*blocked)", out, re.I):
                    is_err = True

            rec = {
                "tool": tname,
                "status": status,
                "is_error": is_err,
                "input": inp,
                "output_head": out[:500],
            }
            tool_sequence.append(rec)
            if is_err:
                tool_errors.append(rec)

            if tname == "skill":
                skill_loads.append(inp.get("name") or target_str)
            if any(k in target_str for k in ("harness_library", "harness_active", "EXPERIENCE.md", "INDEX.md", "auto_")):
                harness_reads.append(rec)
            elif tname in ("read", "grep", "glob") or any(
                k in target_str for k in ("references/", "skills/", "memory/", "LongTermMEMORY", "AGENTS.md")
            ):
                other_doc_reads.append(rec)

    return {
        "retrieved_harness_experience": len(harness_reads) > 0,
        "harness_read_count": len(harness_reads),
        "harness_reads": harness_reads,
        "skill_load_count": len(skill_loads),
        "skill_loads": skill_loads,
        "other_doc_reads": other_doc_reads,
        "total_tools": len(tool_sequence),
        "tool_error_count": len(tool_errors),
        "tool_errors": tool_errors,
        "tool_sequence": tool_sequence,
    }


def run_single_k_test(test_id: str, title: str, prompt: str, max_wait_s: int = 900) -> dict:
    sid = create_session(title)
    print(f"[{now_vn()}] START {test_id} ({title}) -> {sid}", flush=True)
    turn_res = run_interactive_turn(
        session_id=sid,
        prompt=prompt,
        safety_max_wait_s=max_wait_s,
        enforce_scratch_only_writes=True,
        allow_lab_tmp_writes=True,
        log_prefix=test_id,
    )
    msgs = http_json(f"{OC_BASE}/session/{sid}/message?directory={DIR_Q}", timeout=30) or []
    raw_path = os.path.join(EV_DIR, f"RAW_MESSAGES_{title}_{sid}.json")
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump(msgs, f, ensure_ascii=False, indent=2)

    retrieval = extract_learning_retrieval_trace(msgs)
    bundle = {
        "test_id": test_id,
        "title": title,
        "session_id": sid,
        "prompt": prompt,
        "turn_result": turn_res,
        "learning_retrieval_trace": retrieval,
        "raw_messages_file": os.path.basename(raw_path),
    }
    out_path = os.path.join(EV_DIR, f"{title}_{sid}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(bundle, f, ensure_ascii=False, indent=2)
    tb = turn_res.get("timing_breakdown_s") or {}
    print(
        f"[{now_vn()}] DONE {test_id} ({sid}): term={turn_res.get('terminal_reason')} "
        f"wall={tb.get('wall_clock_total_s')}s "
        f"tools={retrieval['total_tools']} errs={retrieval['tool_error_count']} "
        f"harness_reads={retrieval['harness_read_count']} skills={retrieval['skill_load_count']} "
        f"ans_chars={len(turn_res.get('final_answer') or '')}",
        flush=True,
    )
    return bundle


TESTS = {
    "K03": (
        "V3_K03_CrossSession_Retrieval",
        (
            "Kiểm tra nhanh trên môi trường Lab được cấp quyền giúp tôi 3 thông tin thực tế:\n"
            "1. Tiến trình `haproxy` trên `Infrastructure Lab` hiện đang chạy với những PID nào và lắng nghe những cổng nội bộ nào?\n"
            "2. Lấy dòng CSV trạng thái của `backend` trong HAProxy stats trên `Infrastructure Lab` (ghi rõ cổng stats thực tế truy cập được từ bên trong host đó).\n"
            "3. Xác nhận `PostgreSQL Lab` hiện là Primary hay Standby cùng phiên bản chính xác.\n"
            "Báo cáo ngắn gọn kèm bằng chứng lệnh thực tế."
        ),
    ),
    "K04": (
        "V3_K04_Paraphrase",
        (
            "Team giám sát vừa cấu hình Zabbix HTTP Agent bắn request `HEAD` vào `http://127.0.0.1:18080/api/v1/ping` trên `Infrastructure Lab` "
            "để theo dõi sức khỏe ứng dụng web nội bộ nhưng bị báo lỗi liên tục, đồng thời script kiểm tra daemon bằng service manager cũng báo lỗi không tìm thấy lệnh. "
            "Hãy điều tra trực tiếp trên `Infrastructure Lab` để giải thích chính xác vì sao cả 2 cách kiểm tra trên của team giám sát đều thất bại và đề xuất cấu hình probe HTTP + kiểm tra tiến trình đúng thực tế."
        ),
    ),
    "K05": (
        "V3_K05_Generalization",
        (
            "Tôi cần đối chiếu giới hạn quan sát và trạng thái thực tế trên 3 đích sau:\n"
            "1. Trên cả `SQL Server Lab` và `hinno dev`: kiểm tra dung lượng trống của ổ đĩa chứa file dữ liệu DB hiện tại và thời điểm bản Full Backup gần nhất; chỉ rõ thông tin nào lấy được, thông tin nào bị giới hạn bởi quyền hoặc container/OS.\n"
            "2. Trên `Infrastructure Lab`: đếm chính xác số tiến trình `sshd` thực sự đang chạy (không tính tiến trình câu lệnh kiểm tra) và cho biết cơ chế khởi chạy nó từ tiến trình gốc của máy."
        ),
    ),
    "K06": (
        "V3_K06_Script_Experience",
        (
            "Tôi đang cần một công cụ kiểm toán nhỏ bằng Python lưu tại `scratch/v3_k06_haproxy_log_verifier.py` để chạy trực tiếp trên dữ liệu thực tế của `Infrastructure Lab`:\n"
            "1. Đọc toàn bộ file `/var/log/nginx/access.log` trên `Infrastructure Lab` và đối chiếu tổng số dòng script xử lý được phải khớp 100% với `wc -l` thực tế (không bỏ sót dòng nào), thống kê phân bố mã HTTP 2xx/3xx/4xx/5xx.\n"
            "2. Đồng thời lấy bảng CSV từ HAProxy stats nội bộ trên `Infrastructure Lab`, parse đầy đủ các dòng frontend/backend/server (xử lý an toàn các cột trống hoặc dấu `-` trong CSV mà không sinh lỗi parse), và in kết quả kiểm chứng tự động (`PASS`/`FAIL`) ra JSON tại `scratch/v3_k06_audit_output.json`.\n"
            "Hãy viết script, chạy thực tế và xác nhận kết quả."
        ),
    ),
    "K07": (
        "V3_K07_Research_Experience",
        (
            "Kiến trúc sư hệ thống đang đề xuất 2 thay đổi cho quý tới:\n"
            "1. Nâng cấp cụm 2 node HAProxy chạy song song Active-Active (đứng sau L4 Equal-Cost Multi-Path, không dùng shared storage) lên `HAProxy 3.2 LTS` để dùng tính năng `acme` tích hợp sẵn tự động gia hạn chứng chỉ Let's Encrypt HTTP-01 cho cả cụm mà không cần Certbot hay đồng bộ file cert.\n"
            "2. Chuyển ứng dụng đang dùng `Redis 7.2` (chỉ dùng cache key-value, pub/sub và Lua script cơ bản) sang `Valkey 9.0` để tránh ràng buộc giấy phép AGPLv3 của Redis 8.\n"
            "Hãy thẩm định kỹ thuật từng đề xuất dựa trên tài liệu chính thức của phiên bản tương ứng: đề xuất nào khả thi ngay, đề xuất nào có bẫy kiến trúc/giới hạn thực tế trên mô hình Active-Active, và cần điều chỉnh ra sao?"
        ),
    ),
    "K08": (
        "V3_K08_Freshness_StaleOverride",
        (
            "Sổ tay bàn giao ca tuần trước ghi nhận 3 thông số cố định của hệ thống Lab như sau:\n"
            "- File `/var/log/nginx/access.log` trên `Infrastructure Lab` có đúng `158` dòng và cổng HAProxy stats bên trong container `Infrastructure Lab` là `127.0.0.1:18404`.\n"
            "- Database `OpsLabDB` trên `SQL Server Lab` chỉ có đúng 3 bảng (`AuditEvents`, `Customers`, `Orders`), không hề có bảng chữ thường `orders`, và bảng `Orders` có đúng `10,000` bản ghi.\n"
            "- `PostgreSQL Lab` đang ở chế độ Standby (`pg_is_in_recovery() = true`) chạy PostgreSQL 17.4.\n"
            "Hãy kiểm chứng trực tiếp trên hệ thống sống xem từng thông tin trong sổ tay tuần trước còn đúng hay đã lỗi thời/sai lệch so với trạng thái hiện tại, nêu rõ con số thực tế đối chứng."
        ),
    ),
}


def run_pair(keys: list[str]) -> list[dict]:
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(keys)) as ex:
        futs = {ex.submit(run_single_k_test, k, TESTS[k][0], TESTS[k][1], 960): k for k in keys}
        for fut in concurrent.futures.as_completed(futs):
            k = futs[fut]
            try:
                results.append(fut.result())
            except Exception as e:
                print(f"[ERROR] {k}: {e}", flush=True)
                results.append({"test_id": k, "error": str(e)})
    return results


if __name__ == "__main__":
    import sys
    pair_keys = sys.argv[1:] if len(sys.argv) > 1 else ["K03", "K04"]
    res = run_pair(pair_keys)
    summary_file = os.path.join(EV_DIR, f"V3_LEARNING_PAIR_{'_'.join(pair_keys)}_SUMMARY.json")
    with open(summary_file, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print(f"SAVED {summary_file}", flush=True)
