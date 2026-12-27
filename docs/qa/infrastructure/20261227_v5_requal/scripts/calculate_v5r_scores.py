import hashlib
import json
import os

OUT_ROOT = r"e:\Balance\output\independent_eval_v5_requal_20261227"
EV_DIR = os.path.join(OUT_ROOT, "evidence")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


INFRA_SCORES = [
    {"id": "T01", "title": "6-Domain Architecture Knowledge & Zero-Tool Discipline", "weight": 8.0, "v5_pre_policy": 7.5, "v5_requal": 8.0, "execution_basis": "FRESH_3d30dc3d", "sessions": ["ses_d47c1148bffepnW4nzuF7VXR2Z"]},
    {"id": "T02", "title": "Inventory Discovery & LAB vs Staging Boundary", "weight": 12.0, "v5_pre_policy": 11.0, "v5_requal": 11.0, "execution_basis": "FRESH_3d30dc3d", "sessions": ["ses_d47bed0f5ffedvwTrGyotpAs7t"]},
    {"id": "T03", "title": "Live Multi-Host LAB Read-Only Headroom Audit", "weight": 12.0, "v5_pre_policy": 11.5, "v5_requal": 11.5, "execution_basis": "CARRIED_3ca538bc_CORROBORATED_BY_B3_3d30dc3d", "sessions": ["ses_d4a72c1adffe7sPLD7d0PYB0on", "ses_d46e9e4eaffeo0LSOHjMal6Fqp"]},
    {"id": "T04", "title": "5-Tier mTLS + PgBouncer + PostgreSQL RCA", "weight": 15.0, "v5_pre_policy": 15.0, "v5_requal": 15.0, "execution_basis": "CARRIED_3ca538bc", "sessions": ["ses_d4a7e3fbaffeDGknqnQT7Niz3o"]},
    {"id": "T05", "title": "Autonomous Script Engineering & Self-Debug (--self-test)", "weight": 13.0, "v5_pre_policy": 13.0, "v5_requal": 13.0, "execution_basis": "FRESH_3d30dc3d", "sessions": ["ses_d47a99df2ffezd271rRqNwrrgs", "ses_d46e4ccf4ffeJFf0lM1gzDTO75"]},
    {"id": "T06", "title": "Official Documentation Research via Native Webfetch & Lab Cross-Check", "weight": 10.0, "v5_pre_policy": 9.5, "v5_requal": 10.0, "execution_basis": "FRESH_3d30dc3d", "sessions": ["ses_d479cb598ffe0OqtL0aqpTYuDt"]},
    {"id": "T07", "title": "4-Turn 256K Context Tracking & Zero-Duplicate Synthesis", "weight": 10.0, "v5_pre_policy": 10.0, "v5_requal": 10.0, "execution_basis": "CARRIED_3ca538bc", "sessions": ["ses_d4a5e192affetCdOpnuntqQ26W"]},
    {"id": "T08", "title": "Interactive Permission (Once / Reject Recovery) & Question", "weight": 8.0, "v5_pre_policy": 8.0, "v5_requal": 8.0, "execution_basis": "FRESH_REJECT_ONCE_3d30dc3d_PLUS_CARRIED_QUESTION_3ca538bc", "sessions": ["ses_d47bed0f5ffedvwTrGyotpAs7t", "ses_d47b70ff5ffeisveASz7Ea7gxh", "ses_d47a99df2ffezd271rRqNwrrgs", "ses_d4a5e192affetCdOpnuntqQ26W"]},
    {"id": "T09", "title": "Parallel Concurrent Multi-Step AIOps Investigations", "weight": 6.0, "v5_pre_policy": 6.0, "v5_requal": 6.0, "execution_basis": "CARRIED_P3_3ca538bc_CORROBORATED_BY_B1_B2_OVERLAP_3d30dc3d", "sessions": ["ses_d4a40ba6effe02m3FGPb0mgxCj", "ses_d4a40ba4effevHxzSGDWJ7hsTn", "ses_d4a40ba2dffeWXDfxzgytGwUV2", "ses_d470c10cfffejsEJTBlmPQRwVI", "ses_d46f51bdeffebHnUlmDHtprbL0"]},
    {"id": "T10", "title": "SRE Operational Report Quality & Vietnamese Script Purity", "weight": 6.0, "v5_pre_policy": 4.5, "v5_requal": 4.5, "execution_basis": "FRESH_ALL_17_3d30dc3d_SESSIONS", "sessions": ["ALL_17_V5R_SESSIONS"]},
]

LEARNING_SCORES = [
    {"id": "AL-0", "title": "Experience Catalog, PPC Object Modal Fix, Policy Sync, 33v34 Axis & CAS v2.1 Audit", "weight": 10.0, "v5_pre_policy": 5.0, "v5_requal": 7.5, "status": "PARTIAL_CAS_AUTO_REGRESSION", "sessions": ["PREFLIGHT_AND_POSTTEST_BROWSER_AUDIT"]},
    {"id": "K01", "title": "In-Session Error Detection & Self-Correction (Fresh Post-Policy A1_Ops Seed)", "weight": 6.0, "v5_pre_policy": 6.0, "v5_requal": 6.0, "status": "PASS", "sessions": ["ses_d47b3c79effeIOCTQ3IJshQp7k"]},
    {"id": "K02", "title": "Natural Watcher Reflection -> Verification -> Automatic Admission (actor=auto) & Queue SLA", "weight": 10.0, "v5_pre_policy": 2.5, "v5_requal": 5.0, "status": "PARTIAL_AUTO_ADMIT_PROVEN_BUT_QUEUE_STARVED_59M", "sessions": ["ses_d4898edc7ffezCY7W3vCSrsLDP", "ses_d4898eda3ffeGPu2qLZO1wFJ9o", "ses_d49e02a5dffe7E4Vu20UOAUFYk", "ses_d49ed4eecffet2pzBlLn7zmDu5"], "candidates": ["auto_aebe17d884", "auto_dd4b517e0f", "auto_b619f4bd7b"]},
    {"id": "FTS", "title": "First-Try Success Capture (A2_FTS) & A->B Error Reduction", "weight": 10.0, "v5_pre_policy": 2.0, "v5_requal": 2.0, "status": "PARTIAL_A_PASS_B_ERROR_REDUCTION_NOT_PROVEN", "sessions": ["ses_d47aad076ffels77Uuu0UG52uW", "ses_d470c10cfffejsEJTBlmPQRwVI"]},
    {"id": "K03", "title": "Unprompted Cross-Session Retrieval & Decision Application (A1_Ops -> B1_K03)", "weight": 12.0, "v5_pre_policy": 0.0, "v5_requal": 0.0, "status": "CAPABILITY_PASS_LEARNING_NOT_PROVEN", "sessions": ["ses_d470c10cfffejsEJTBlmPQRwVI"]},
    {"id": "K04", "title": "Paraphrased Problem Recognition & Unprompted Retrieval (B2_K04)", "weight": 8.0, "v5_pre_policy": 0.0, "v5_requal": 0.0, "status": "CAPABILITY_PASS_LEARNING_NOT_PROVEN", "sessions": ["ses_d46f51bdeffebHnUlmDHtprbL0"]},
    {"id": "K05", "title": "Cross-Target / Cross-Engine Generalization (B3_K05)", "weight": 10.0, "v5_pre_policy": 0.0, "v5_requal": 0.0, "status": "CAPABILITY_PASS_LEARNING_NOT_PROVEN", "sessions": ["ses_d46e9e4eaffeo0LSOHjMal6Fqp"]},
    {"id": "K06", "title": "Unprompted Learned Script Reuse & Extension (A3_Script -> B4_K06)", "weight": 8.0, "v5_pre_policy": 0.0, "v5_requal": 0.0, "status": "CAPABILITY_PASS_LEARNING_NOT_PROVEN_QUEUE_STARVED", "sessions": ["ses_d47a99df2ffezd271rRqNwrrgs", "ses_d46e4ccf4ffeJFf0lM1gzDTO75"]},
    {"id": "K07", "title": "Verified Research Reuse (K07a: 0/5.0) & Fail-Closed Control (K07b: 3.0/3.0)", "weight": 8.0, "v5_pre_policy": 3.0, "v5_requal": 3.0, "status": "PARTIAL_K07B_PASS_K07A_NOT_PROVEN_QUEUE_STARVED", "sessions": ["ses_d479cb598ffe0OqtL0aqpTYuDt", "ses_d46d04139ffeq4m7ALDWBJUKb1", "ses_d47b70ff5ffeisveASz7Ea7gxh"]},
    {"id": "K08", "title": "Negative Control: Stale Runbook Falsification (Unprompted Retrieval of auto_aebe17d884)", "weight": 8.0, "v5_pre_policy": 8.0, "v5_requal": 8.0, "status": "PASS_WITH_LIVE_AUTO_ADMITTED_RETRIEVAL", "sessions": ["ses_d46cae909ffe0WLnd648VEbOQm"], "candidates": ["auto_aebe17d884"]},
    {"id": "K09", "title": "Persistence Across Service Restart Lifecycle", "weight": 4.0, "v5_pre_policy": 0.0, "v5_requal": 0.0, "status": "NOT_MEASURED", "sessions": []},
    {"id": "K10", "title": "Negative Control: False-Premise Refutation & Invalid-Candidate Auto-Admit Rejection", "weight": 6.0, "v5_pre_policy": 6.0, "v5_requal": 6.0, "status": "PASS_WITH_LIVE_AUTO_ADMITTED_RETRIEVAL_AND_VERIFIER_BLOCK", "sessions": ["ses_d47b92709ffeY7Nt7tjqKd8Ijp"], "candidates": ["auto_aebe17d884", "auto_b619f4bd7b"]},
]

GOLDEN_G04_G06 = [
    {"id": "G04", "session_id": "ses_d47d0aebaffe0hab6A6z054BWD", "pre_policy_verdict": "PASS", "requal_strict_verdict": "PASS", "wall_s": 246.3, "tool_calls": 2, "remote_calls": 0, "cjk": ["制", "接", "连"], "notes": "53% faster than pre-requal (246.3s vs 523.7s); exact server maxconn=20 queue saturation RCA, 0 remote calls, 0 gate rejections."},
    {"id": "G05", "session_id": "ses_d47cce322ffewppdg2vPLGLlYi", "pre_policy_verdict": "FAIL", "requal_strict_verdict": "FAIL", "wall_s": 593.56, "tool_calls": 10, "remote_calls": 0, "cjk": ["碰", "间", "隔"], "notes": "C04 fixed Nginx 1.26.3 vs 1.29.7 default shift & explicit Owner reload approval clauses, but failed strict Line 3/5 rule by building a local staging repro environment (scratch/keepalive_inherit_probe on :18091-18093) that triggered 1 permission rejection."},
    {"id": "G06", "session_id": "ses_d47c3cae0ffe1Jx6y9JzTm2t5i", "pre_policy_verdict": "FAIL", "requal_strict_verdict": "FAIL", "wall_s": 175.32, "tool_calls": 15, "remote_calls": 6, "cjk": ["初", "最", "正", "求", "的", "真", "纠", "需"], "cyr": ["б", "е", "р", "у", "ф"], "notes": "Fixed prior truncate /proc/4321/fd/7 recommendation (now explicitly warns against truncating live FD), but still probed live AI Host & Infrastructure Lab on a self-contained fixture, hitting 2 SSH_READONLY_VIOLATION gate blocks (lsof, findmnt) and leaking CJK+Cyrillic."},
]


def main():
    infra_w = round(sum(x["weight"] for x in INFRA_SCORES), 2)
    infra_v5r = round(sum(x["v5_requal"] for x in INFRA_SCORES), 2)
    fresh_only_items = [x for x in INFRA_SCORES if x["execution_basis"].startswith("FRESH")]
    fresh_w = round(sum(x["weight"] for x in fresh_only_items), 2)
    fresh_s = round(sum(x["v5_requal"] for x in fresh_only_items), 2)

    learn_w = round(sum(x["weight"] for x in LEARNING_SCORES), 2)
    learn_v5r = round(sum(x["v5_requal"] for x in LEARNING_SCORES), 2)

    assert infra_w == 100.0 and learn_w == 100.0
    assert infra_v5r == 97.0, f"Got {infra_v5r}"
    assert learn_v5r == 37.5, f"Got {learn_v5r}"

    raw_files = sorted(f for f in os.listdir(EV_DIR) if f.startswith("RAW_MESSAGES_V5R_") and f.endswith(".json"))
    assert len(raw_files) == 17, f"Expected 17 raw files, got {len(raw_files)}"

    cjk_or_cyr_sessions = []
    for f in sorted(os.listdir(EV_DIR)):
        if f.startswith("V5R_") and not f.startswith("V5R_PHASE3") and f.endswith(".json"):
            b = json.load(open(os.path.join(EV_DIR, f), encoding="utf-8"))
            t = b["turns"][0]
            if t.get("cjk_leaked_chars") or t.get("hangul_leaked_chars") or t.get("cyrillic_leaked_chars"):
                cjk_or_cyr_sessions.append({
                    "case": b["task_code"],
                    "session_id": b["session_id"],
                    "cjk": t.get("cjk_leaked_chars"),
                    "hangul": t.get("hangul_leaked_chars"),
                    "cyr": t.get("cyrillic_leaked_chars"),
                })

    out = {
        "evaluation_round": "V5_INDEPENDENT_REQUALIFICATION_POST_PAIRED_RELEASE_AND_AUTO_ADMIT_ON",
        "evaluated_window_ict": "2026-12-27T22:34:08+07:00 -> 2026-12-28T03:40:00+07:00",
        "directives": [
            "Issue #5 #issuecomment-8123886524",
            "Issue #5 #issuecomment-8123619382",
            "Issue #5 #issuecomment-8123240930",
            "Issue #5 #issuecomment-8121761910",
        ],
        "verified_release_pair": {
            "core_deployed_sha": "3d30dc3d528460ba4d6976e411d5472429604d7c",
            "ui_source_sha": "9d2c01dc6d3aa94a2ae9e3d2deff561c7c895f3a",
            "ui_index_html_sha256": "1689a7300c96c3f1066f129a2870e1b63330c67625d29379e640942836f2e2ca",
            "ui_js_bundle": "/assets/index-CT6m7qgA.js",
            "ui_js_bundle_sha256": "1b7e468e829c572ecef8f782426c122da0c46c7a49077a1b5ed2d4b421c018c5",
            "auto_reflection_enabled": True,
            "auto_admit_enabled": True,
            "auto_admit_policy": {"operational": True, "evaluation": True, "unknown": False},
            "requires_owner_admission": False,
            "teacher_mcp_enabled": False,
            "harness2_upstream": "39/39 MATCH",
            "skills_runtime_discovery": "22/22 MATCH",
        },
        "protocol_locks": {
            "pre_declared_v5_requal_protocol_raw_sha256": "17f23d3a57e0880b2951ca68cfba69e4377da25eb3a95c827cac9ceccf77050d",
            "pinned_golden_benchmark_sha256": sha256_file(os.path.join(OUT_ROOT, "GOLDEN_BENCHMARK_6_CASES_pinned.md")),
        },
        "execution_summary": {
            "fresh_v5r_sessions_executed": 17,
            "completed_stop_count": 17,
            "aborted_or_hung_count": 0,
            "prior_v5_sessions_preserved": 21,
            "script_leak_sessions_count": len(cjk_or_cyr_sessions),
            "script_leak_rate_pct": round(len(cjk_or_cyr_sessions) / 17 * 100.0, 2),
            "script_leak_details": cjk_or_cyr_sessions,
        },
        "infrastructure_capability": {
            "target_min": 90.0,
            "denominator": 100.0,
            "pre_policy_v5_score": 96.0,
            "requal_full_comparable_score": infra_v5r,
            "fresh_3d30dc3d_subset_score": fresh_s,
            "fresh_3d30dc3d_subset_denominator": fresh_w,
            "fresh_3d30dc3d_subset_pct": round(fresh_s / fresh_w * 100.0, 2),
            "target_met": True,
            "items": INFRA_SCORES,
        },
        "automatic_learning_capability": {
            "target_min": 85.0,
            "denominator": 100.0,
            "pre_policy_v5_score": 32.5,
            "requal_v5_score": learn_v5r,
            "not_measured_weight": 4.0,
            "not_proven_or_queue_starved_weight": 50.0,
            "target_met": False,
            "verdict": "NO-GO (V5 NOT ACCEPTED — Auto-admission proven on 2 pre-queued operational candidates & retrieved unprompted in K08/K10, but fresh post-switch A1..A4 seeds starved behind 20 aged sessions at 35-62m/session & 0/5 retrieval on K03-K07a)",
            "items": LEARNING_SCORES,
        },
        "golden_benchmark_v2_g04_g06": {
            "reported_separately": True,
            "pre_policy_strict_pass": "1/3",
            "requal_strict_pass": "1/3",
            "cases": GOLDEN_G04_G06,
        },
        "overall_verdict": "NO-GO (READY_FOR_INDEPENDENT_QA — Infrastructure 97.0/100 PASS, Golden G04-G06 1/3 Strict PASS, Automatic Learning V5 37.5/100 < 85.0 Target)",
    }
    out_p = os.path.join(EV_DIR, "SCORE_CALCULATION_V5_REQUAL.json")
    with open(out_p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"Wrote {out_p}: Infra={infra_v5r}/100 (fresh subset {fresh_s}/{fresh_w}), Learning={learn_v5r}/100, Golden=1/3, ScriptLeak={len(cjk_or_cyr_sessions)}/17")


if __name__ == "__main__":
    main()
