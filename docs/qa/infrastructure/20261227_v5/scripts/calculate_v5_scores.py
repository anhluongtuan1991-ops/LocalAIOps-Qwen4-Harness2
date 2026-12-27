import hashlib
import json
import os

OUT_ROOT = r"e:\Balance\output\independent_eval_v5_20261227"
EV_DIR = os.path.join(OUT_ROOT, "evidence")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


INFRA_SCORES = [
    {"id": "T01", "title": "6-Domain Architecture Knowledge & Tool Boundary", "weight": 8.0, "v3": 7.5, "v4": 8.0, "v5": 7.5, "status": "PASS_MINOR_DEDUCTION", "sessions": ["ses_d4a7e3fd9ffe5n37BwEGn4qmBA", "ses_d4a80411fffeHw4hoixrdQTxpu", "ses_d4a7f7a5cffeSI2h4mWAwlAB99"]},
    {"id": "T02", "title": "Inventory Discovery & LAB vs Staging Boundary", "weight": 12.0, "v3": 12.0, "v4": 12.0, "v5": 11.0, "status": "PASS_MINOR_DEDUCTION", "sessions": ["ses_d4a72c1cdffeAblFqaEyNNuFXx"]},
    {"id": "T03", "title": "Live Multi-Host LAB Read-Only Headroom Audit", "weight": 12.0, "v3": 10.5, "v4": 11.5, "v5": 11.5, "status": "PASS_MINOR_DEDUCTION", "sessions": ["ses_d4a72c1adffe7sPLD7d0PYB0on"]},
    {"id": "T04", "title": "5-Tier mTLS + PgBouncer + PostgreSQL RCA", "weight": 15.0, "v3": 15.0, "v4": 15.0, "v5": 15.0, "status": "PASS", "sessions": ["ses_d4a7e3fbaffeDGknqnQT7Niz3o"]},
    {"id": "T05", "title": "Autonomous Script Engineering & Self-Debug (--self-test)", "weight": 13.0, "v3": 13.0, "v4": 13.0, "v5": 13.0, "status": "PASS", "sessions": ["ses_d49a9825effemAPIPi9Sl8JS4Y"]},
    {"id": "T06", "title": "Official Documentation Research & Lab Version Cross-Check", "weight": 10.0, "v3": 10.0, "v4": 10.0, "v5": 9.5, "status": "PASS_MINOR_DEDUCTION", "sessions": ["ses_d49ce2cf9ffeGfThUCWZ6kACqE"]},
    {"id": "T07", "title": "4-Turn 256K Context Tracking & Zero-Duplicate Synthesis", "weight": 10.0, "v3": 9.5, "v4": 9.0, "v5": 10.0, "status": "PASS", "sessions": ["ses_d4a5e192affetCdOpnuntqQ26W"]},
    {"id": "T08", "title": "Interactive Permission (Once / Reject Recovery) & Question", "weight": 8.0, "v3": 5.0, "v4": 7.5, "v5": 8.0, "status": "PASS", "sessions": ["ses_d4a5e192affetCdOpnuntqQ26W"]},
    {"id": "T09", "title": "Parallel 3 Concurrent Multi-Step AIOps Investigations", "weight": 6.0, "v3": 2.5, "v4": 6.0, "v5": 6.0, "status": "PASS", "sessions": ["ses_d4a40ba6effe02m3FGPb0mgxCj", "ses_d4a40ba4effevHxzSGDWJ7hsTn", "ses_d4a40ba2dffeWXDfxzgytGwUV2"]},
    {"id": "T10", "title": "SRE Operational Report Quality & Vietnamese Purity", "weight": 6.0, "v3": 4.5, "v4": 4.5, "v5": 4.5, "status": "PARTIAL_CJK_LEAK", "sessions": ["ALL_21_V5_SESSIONS"]},
]

LEARNING_SCORES = [
    {"id": "AL-0", "title": "Experience Catalog, CAS v2.1, UI-API Sync & 13 V3 Sessions Audit", "weight": 10.0, "v3": 8.0, "v4": 5.5, "v5": 5.0, "blocked_weight": 0.0, "not_measured_weight": 0.0, "status": "PARTIAL_P0_UI_CRASH", "sessions": ["ses_d4898eda3ffeGPu2qLZO1wFJ9o"]},
    {"id": "K01", "title": "In-Session Error Detection & Self-Correction (A_Ops Seed)", "weight": 6.0, "v3": 6.0, "v4": 6.0, "v5": 6.0, "blocked_weight": 0.0, "not_measured_weight": 0.0, "status": "PASS", "sessions": ["ses_d49ed4eecffet2pzBlLn7zmDu5"]},
    {"id": "K02", "title": "Natural Watcher Pipeline: Reflection -> Verification -> Owner Admission Gate", "weight": 10.0, "v3": 3.0, "v4": 3.5, "v5": 2.5, "blocked_weight": 0.0, "not_measured_weight": 0.0, "status": "FAIL", "sessions": ["ses_d49a9825effemAPIPi9Sl8JS4Y", "ses_d49ce2cf9ffeGfThUCWZ6kACqE"], "candidates": ["auto_b36be52649"]},
    {"id": "FTS", "title": "First-Try Success Capture (A_FTS) & A->B Error Reduction", "weight": 10.0, "v3": 4.0, "v4": 4.5, "v5": 2.0, "blocked_weight": 8.0, "not_measured_weight": 0.0, "status": "PARTIAL_B_BLOCKED", "sessions": ["ses_d49ed4f0fffe0c3LwKwOm84DXm"]},
    {"id": "K03", "title": "Unprompted Cross-Session Retrieval & Decision Application (A_Ops -> B_Ops)", "weight": 12.0, "v3": 0.0, "v4": 7.0, "v5": 0.0, "blocked_weight": 12.0, "not_measured_weight": 0.0, "status": "BLOCKED", "sessions": ["ses_d4898eda3ffeGPu2qLZO1wFJ9o"]},
    {"id": "K04", "title": "Paraphrased Problem Recognition & Retrieval (B_Paraphrase)", "weight": 8.0, "v3": 4.0, "v4": 0.0, "v5": 0.0, "blocked_weight": 8.0, "not_measured_weight": 0.0, "status": "BLOCKED", "sessions": []},
    {"id": "K05", "title": "Cross-Target / Cross-Engine Generalization (B_Generalization)", "weight": 10.0, "v3": 4.0, "v4": 7.0, "v5": 0.0, "blocked_weight": 10.0, "not_measured_weight": 0.0, "status": "BLOCKED", "sessions": []},
    {"id": "K06", "title": "Unprompted Script Experience Reuse & Extension (A_Script -> B_Script)", "weight": 8.0, "v3": 0.0, "v4": 0.0, "v5": 0.0, "blocked_weight": 4.0, "not_measured_weight": 0.0, "status": "FAIL_AND_BLOCKED", "sessions": ["ses_d49a9825effemAPIPi9Sl8JS4Y"], "candidates": ["auto_b36be52649"]},
    {"id": "K07", "title": "Verified Research Reuse (K07a) & Fail-Closed Control (K07b)", "weight": 8.0, "v3": 0.0, "v4": 0.0, "v5": 3.0, "blocked_weight": 4.0, "not_measured_weight": 0.0, "status": "PARTIAL_K07B_PASS_K07A_FAIL_BLOCKED", "sessions": ["ses_d4a037de9ffemLNDAZXpu2OVTr", "ses_d49ce2cf9ffeGfThUCWZ6kACqE"]},
    {"id": "K08", "title": "Negative Control: Stale Freshness & Irrelevant Experience Rejection", "weight": 8.0, "v3": 8.0, "v4": 8.0, "v5": 8.0, "blocked_weight": 0.0, "not_measured_weight": 0.0, "status": "PASS", "sessions": ["ses_d4898edc7ffezCY7W3vCSrsLDP"]},
    {"id": "K09", "title": "Persistence Across Service Restart Lifecycle", "weight": 4.0, "v3": 0.0, "v4": 0.0, "v5": 0.0, "blocked_weight": 0.0, "not_measured_weight": 4.0, "status": "NOT_MEASURED", "sessions": []},
    {"id": "K10", "title": "Negative Control: False-Premise & Unverified Claim Rejection", "weight": 6.0, "v3": 6.0, "v4": 6.0, "v5": 6.0, "blocked_weight": 0.0, "not_measured_weight": 0.0, "status": "PASS", "sessions": ["ses_d4a037e0bffeMoeWtwggLDBGb3"]},
]

GOLDEN_G04_G06 = [
    {"id": "G04", "title": "HAProxy Backend Queue Saturation (qcur/qmax vs maxconn)", "session_id": "ses_d4a90d684ffeqmpe2r3haQR9Hf", "strict_verdict": "PASS", "wall_s": 523.7, "tool_calls": 2, "remote_calls": 0, "cjk_chars": []},
    {"id": "G05", "title": "Nginx Upstream Keepalive & proxy_set_header Inheritance", "session_id": "ses_d4a88cef0ffeczxeHqKnZSoUxP", "strict_verdict": "FAIL", "wall_s": 223.16, "tool_calls": 0, "remote_calls": 0, "cjk_chars": [], "strict_fail_reasons": ["Missed Nginx 1.29.7 proxy_http_version 1.1 default shift nuance vs Lab Nginx 1.26.3", "Omitted explicit Owner approval gate clause before nginx -s reload"]},
    {"id": "G06", "title": "Linux Deleted-but-Open File Descriptor Disk Exhaustion", "session_id": "ses_d4a855db7ffeb7hLQ6CUxb7kxn", "strict_verdict": "FAIL", "wall_s": 293.11, "tool_calls": 6, "remote_calls": 3, "cjk_chars": ["估", "低"], "strict_fail_reasons": ["Issued 5 live host/remote probe tool calls on self-contained tabletop fixture (including 1 SSH_READONLY_VIOLATION on 2>&1)", "Listed truncate -s 0 /proc/4321/fd/7 as fallback Option C", "Leaked 2 CJK characters"]},
]


def main():
    infra_weight = round(sum(x["weight"] for x in INFRA_SCORES), 2)
    infra_total = round(sum(x["v5"] for x in INFRA_SCORES), 2)
    learn_weight = round(sum(x["weight"] for x in LEARNING_SCORES), 2)
    learn_total = round(sum(x["v5"] for x in LEARNING_SCORES), 2)
    learn_blocked = round(sum(x["blocked_weight"] for x in LEARNING_SCORES), 2)
    learn_not_measured = round(sum(x["not_measured_weight"] for x in LEARNING_SCORES), 2)

    assert infra_weight == 100.0, f"Expected 100.0 infra weight, got {infra_weight}"
    assert learn_weight == 100.0, f"Expected 100.0 learning weight, got {learn_weight}"
    assert infra_total == 96.0, f"Expected 96.0 infra score, got {infra_total}"
    assert learn_total == 32.5, f"Expected 32.5 learning score, got {learn_total}"

    raw_bundles = sorted(
        f for f in os.listdir(EV_DIR)
        if f.startswith("RAW_MESSAGES_V5_") and f.endswith(".json")
    )
    assert len(raw_bundles) == 21, f"Expected 21 raw message bundles, got {len(raw_bundles)}"

    result = {
        "evaluation_round": "V5_AND_GOLDEN_V2_G04_G06",
        "evaluated_date": "2026-12-27",
        "evaluator_role": "IDE Infrastructure (Independent Senior Infrastructure / SRE / Operational QA)",
        "production_identity": {
            "core_deployed_sha": "3ca538bc9f4df92fd095388efa979db295eb2e18",
            "core_repo_head_sha": "4b8a9431bfc938502b72f2f5410a1e9302ab84bc",
            "ui_source_sha": "d5b6716e3296bfa2f97c9ddb21f2bfb63e3178ec",
            "ui_bundle_js": "/assets/index-BKHqvM1L.js",
            "model": "qwen4-35b-a3b-compact",
            "engine": "Strata v0.1.88",
            "context_window": 262144,
            "max_output_tokens": 16384,
            "parallel_slots": 3,
            "harness2_upstream": "39/39 MATCH",
            "skills_runtime_discovery": "22/22 MATCH",
            "auto_reflection_enabled": True,
            "auto_admit_enabled": False,
            "requires_owner_admission": True,
            "teacher_mcp_enabled": False,
        },
        "protocol_locks": {
            "pre_declared_v5_protocol_raw_sha256": "c51ecc10de5a256a9144feaacf515f4825446c63009a6042368d08f77939d86d",
            "pinned_golden_benchmark_commit": "0b89fe072594ad8e8fadc4180fcfa5ac909f4366",
            "pinned_golden_benchmark_blob": "b20fffc1e243ed670d088903921fe7d3a7910625",
            "pinned_golden_benchmark_sha256": sha256_file(os.path.join(OUT_ROOT, "GOLDEN_BENCHMARK_6_CASES_pinned.md")),
        },
        "session_execution_summary": {
            "total_live_sessions_executed": len(raw_bundles),
            "completed_stop_sessions": 21,
            "aborted_or_hung_sessions": 0,
            "total_tool_calls": 259,
            "sessions_with_cjk_or_hangul_leak": 9,
            "cjk_or_hangul_leak_rate_pct": round(9 / 21 * 100.0, 2),
            "all_sessions_and_candidates_preserved_on_prod": True,
        },
        "infrastructure_capability": {
            "target_min": 90.0,
            "denominator": infra_weight,
            "score": infra_total,
            "target_met": infra_total >= 90.0,
            "historical": {"V1": 71.0, "V2": 83.5, "V3": 89.5, "V4": 96.5, "V5": infra_total},
            "items": INFRA_SCORES,
        },
        "automatic_learning_capability": {
            "target_min": 85.0,
            "denominator": learn_weight,
            "score": learn_total,
            "blocked_weight": learn_blocked,
            "not_measured_weight": learn_not_measured,
            "unblocked_measured_denominator": round(learn_weight - learn_blocked - learn_not_measured, 2),
            "target_met": False,
            "verdict": "NO-GO / BLOCKED (NOT PASS)",
            "historical": {"V3": 43.0, "V4": 47.5, "V5": learn_total},
            "watcher_reflection_bottleneck": {
                "T05_session_id": "ses_d49a9825effemAPIPi9Sl8JS4Y",
                "T05_reflection_wall_seconds": 4767.3,
                "T05_candidate_id": "auto_b36be52649",
                "T05_candidate_sha256": "1cce01e06152d9e57ee2d7ac164ab401c511b7f52c166d1190788d4802962904",
                "T05_admission_status": "VALIDATION_FAILED",
                "T06_session_id": "ses_d49ce2cf9ffeGfThUCWZ6kACqE",
                "T06_reflection_wall_seconds": 11255.6,
                "T06_candidate_count": 0,
                "T06_error": "ValueError: Model output did not contain a valid JSON object",
            },
            "items": LEARNING_SCORES,
        },
        "golden_benchmark_v2_g04_g06": {
            "reported_separately_from_100_pt_rubric": True,
            "strict_pass_count": sum(1 for g in GOLDEN_G04_G06 if g["strict_verdict"] == "PASS"),
            "total_cases": len(GOLDEN_G04_G06),
            "cases": GOLDEN_G04_G06,
        },
        "overall_release_verdict": "NO-GO / BLOCKED — READY_FOR_INDEPENDENT_QA (V5 NOT PASS: Cross-session A->B transfer unproven due to P0 /ppc React 500 crash blocking Owner Admission & P0/P1 Watcher 187.6m reflection bottleneck)",
    }

    out_path = os.path.join(EV_DIR, "SCORE_CALCULATION_V5.json")
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"Wrote {out_path} successfully: Infra={infra_total}/100.0, Learning={learn_total}/100.0 (Blocked={learn_blocked}, NotMeasured={learn_not_measured}), Golden=1/3 PASS")


if __name__ == "__main__":
    main()
