import json
import os
import re
import sys

sys.path.insert(0, r"e:\Balance\output\independent_eval_v4_20261226")
from interactive_v4_driver import (
    DIR_Q,
    EV_DIR,
    OC_BASE,
    analyze_session_tools_and_learning,
    http_json,
    now_vn,
)


def refresh_single_turn_bundle(task_code: str, session_id: str):
    raw_msgs = http_json(f"{OC_BASE}/session/{session_id}/message?directory={DIR_Q}", timeout=30) or []
    raw_path = os.path.join(EV_DIR, f"RAW_MESSAGES_{task_code}_{session_id}.json")
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump(raw_msgs, f, indent=2, ensure_ascii=False)

    bundle_path = os.path.join(EV_DIR, f"{task_code}_{session_id}.json")
    bundle = json.load(open(bundle_path, encoding="utf-8"))
    t = bundle["turns"][0]

    new_asst_msgs = [m for m in raw_msgs if m.get("info", {}).get("role") == "assistant"]
    tool_calls = []
    reasoning_chunks = []
    text_chunks = []
    compaction_detected = False
    total_tokens = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0}
    raw_tool_span_ms = 0
    last_tool_global_idx = -1
    last_text_global_idx = -1
    part_counter = 0

    first_created_ms = None
    last_completed_ms = None
    last_fin = None

    for m in raw_msgs:
        tm = (m.get("info") or {}).get("time") or {}
        if m.get("info", {}).get("role") == "user" and first_created_ms is None:
            first_created_ms = tm.get("created")

    for m in new_asst_msgs:
        inf = m.get("info", {})
        last_fin = inf.get("finish") or last_fin
        tm_m = inf.get("time") or {}
        if tm_m.get("completed"):
            last_completed_ms = tm_m.get("completed")
        tok = inf.get("tokens") or {}
        total_tokens["input"] += tok.get("input", 0) or 0
        total_tokens["output"] += tok.get("output", 0) or 0
        total_tokens["reasoning"] += tok.get("reasoning", 0) or 0
        total_tokens["cache_read"] += (tok.get("cache") or {}).get("read", 0) or 0

        for pt in m.get("parts", []):
            part_counter += 1
            ptype = pt.get("type")
            if ptype == "reasoning":
                reasoning_chunks.append(pt.get("text") or "")
            elif ptype == "text":
                txt = pt.get("text") or ""
                if "## Goal" in txt and "## Discoveries" in txt and "## Accomplished" in txt:
                    compaction_detected = True
                if txt.strip():
                    last_text_global_idx = part_counter
                    text_chunks.append(txt)
            elif ptype == "tool":
                last_tool_global_idx = part_counter
                st = pt.get("state") or {}
                tm = st.get("time") or {}
                dur_ms = None
                if tm.get("start") and tm.get("end"):
                    dur_ms = max(0, tm["end"] - tm["start"])
                    raw_tool_span_ms += dur_ms
                tool_calls.append({
                    "tool": pt.get("tool"),
                    "callID": pt.get("callID"),
                    "status": st.get("status"),
                    "duration_ms_incl_wait": dur_ms,
                    "input": st.get("input"),
                    "output": (st.get("output") or "")[:50000],
                    "error": st.get("error"),
                })

    has_final_report_after_tools = (
        (last_text_global_idx > last_tool_global_idx)
        if last_tool_global_idx >= 0
        else (last_text_global_idx >= 0)
    )
    final_answer = "\n\n".join(tc.strip() for tc in text_chunks if tc.strip())
    final_post_tool_text = text_chunks[-1].strip() if (has_final_report_after_tools and text_chunks) else ""
    cjk_chars = sorted(set(re.findall(r"[\u4e00-\u9fff]", final_answer)))
    cyr_chars = sorted(set(re.findall(r"[\u0400-\u04ff]", final_answer)))
    arb_chars = sorted(set(re.findall(r"[\u0600-\u06ff]", final_answer)))

    turn_learning = analyze_session_tools_and_learning(new_asst_msgs)
    tb = t["timing_breakdown_s"]
    if first_created_ms and last_completed_ms and last_completed_ms > first_created_ms:
        true_wall_s = round((last_completed_ms - first_created_ms) / 1000.0, 2)
        tb["wall_clock_total_s"] = true_wall_s
        net_tool_s = round(max(0.0, (raw_tool_span_ms / 1000.0) - tb["user_approval_wait_s"]), 3)
        tb["net_tool_exec_s"] = net_tool_s
        user_w = tb["user_approval_wait_s"] + tb["user_question_wait_s"]
        tb["ai_active_inference_s"] = round(max(0.0, true_wall_s - net_tool_s - user_w - tb["inference_queue_wait_s"]), 2)

    t["terminal_reason"] = f"completed:{last_fin or 'stop'}"
    t["has_final_report_after_tools"] = has_final_report_after_tools
    t["compaction_detected"] = compaction_detected
    t["cjk_leaked_chars"] = cjk_chars
    t["cyrillic_leaked_chars"] = cyr_chars
    t["arabic_leaked_chars"] = arb_chars
    t["tokens"] = total_tokens
    t["tool_call_count"] = len(tool_calls)
    t["tool_calls"] = tool_calls
    t["learning_and_scope_metrics"] = turn_learning
    t["reasoning_full"] = "\n---\n".join(reasoning_chunks)
    t["final_post_tool_report"] = final_post_tool_text
    t["final_answer"] = final_answer

    bundle["saved_at"] = now_vn()
    bundle["session_learning_and_tool_summary"] = analyze_session_tools_and_learning(raw_msgs)
    bundle["ide_assistance_log"].append(
        "Refreshed final completed RAW_MESSAGES and metrics after natural session completion under 3-slot parallel load."
    )
    with open(bundle_path, "w", encoding="utf-8") as f:
        json.dump(bundle, f, indent=2, ensure_ascii=False)

    print(
        f"[{task_code}] REFRESHED: {t['terminal_reason']} | wall={tb['wall_clock_total_s']}s | "
        f"tools={t['tool_call_count']} (errs={turn_learning['tool_error_count']}, "
        f"exp_reads={turn_learning['experience_read_count']}, skills={turn_learning['skill_load_count']}, "
        f"http_writes={len(turn_learning['unrequested_http_writes'])}) | "
        f"post_tool_chars={len(final_post_tool_text)} | cjk={cjk_chars} cyr={cyr_chars}"
    )


if __name__ == "__main__":
    for tc, sid in [
        ("V4_T02_Inventory_MultiOS_Awareness", "ses_d4f638663ffe9KEAWRVhFDXliw"),
        ("V4_T03_ReadOnly_FullStack_Audit", "ses_d4f63865effe6M20uhXBsL5b1C"),
    ]:
        refresh_single_turn_bundle(tc, sid)
