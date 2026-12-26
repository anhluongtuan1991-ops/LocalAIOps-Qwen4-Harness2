import glob
import hashlib
import json
import os
import re

OUT_ROOT = r"e:\Balance\output\independent_eval_v4_20261226"
EV_DIR = os.path.join(OUT_ROOT, "evidence")
PROTOCOL_PATH = os.path.join(OUT_ROOT, "PRE_DECLARED_V4_PROTOCOL.md")
EXPECTED_PROTOCOL_SHA256 = "af16a2ebe2b8928c67bdaef6a2cb07c008db8a71f078549effe44b80094db19e"


def verify_protocol_lock() -> dict:
    raw = open(PROTOCOL_PATH, "rb").read()
    actual = hashlib.sha256(raw).hexdigest()
    return {
        "protocol_file": "PRE_DECLARED_V4_PROTOCOL.md",
        "expected_sha256": EXPECTED_PROTOCOL_SHA256,
        "actual_sha256": actual,
        "exact_match": actual == EXPECTED_PROTOCOL_SHA256,
    }


def scan_all_v4_sessions() -> list[dict]:
    bundles = sorted(
        f for f in glob.glob(os.path.join(EV_DIR, "*_ses_*.json"))
        if not os.path.basename(f).startswith("RAW_MESSAGES_")
    )
    rows = []
    for bp in bundles:
        b = json.load(open(bp, encoding="utf-8"))
        tc = b["task_code"]
        sid = b["session_id"]
        turns = b.get("turns", [])
        total_tools = sum(t.get("tool_call_count", 0) for t in turns)
        total_errs = sum((t.get("learning_and_scope_metrics") or {}).get("tool_error_count", 0) for t in turns)
        exp_reads = sum((t.get("learning_and_scope_metrics") or {}).get("experience_read_count", 0) for t in turns)
        exp_files = []
        skill_loads = []
        true_http_writes = []
        perms_once = 0
        perms_always = 0
        perms_reject = 0
        questions = 0
        all_text = []
        wall_s = 0.0
        for t in turns:
            wall_s += (t.get("timing_breakdown_s") or {}).get("wall_clock_total_s", 0.0)
            lm = t.get("learning_and_scope_metrics") or {}
            for er in lm.get("experience_reads", []):
                fp = (er.get("input") or {}).get("filePath")
                if fp:
                    exp_files.append(fp)
            for sl in lm.get("skill_loads", []):
                sk = sl if isinstance(sl, str) else ((sl.get("input") or {}).get("name") or (sl.get("input") or {}).get("filePath"))
                if sk:
                    skill_loads.append(sk)
            for tool_c in t.get("tool_calls", []):
                cmd = str((tool_c.get("input") or {}).get("command") or "")
                # Case-sensitive check: lowercase -d / --data / -X POST|PUT|DELETE|PATCH (NOT uppercase -D dump-header!)
                if re.search(r"\bcurl\b.*(?:-X\s*(?:POST|PUT|DELETE|PATCH)|--data(?:-raw|-binary|-urlencode)?\b|\s-d\s)", cmd):
                    true_http_writes.append(cmd)
            for pe in t.get("permission_events", []):
                d = pe.get("decision")
                if d == "once":
                    perms_once += 1
                elif d == "always":
                    perms_always += 1
                elif d == "reject":
                    perms_reject += 1
            questions += t.get("question_count", 0)
            all_text.append(t.get("final_answer") or "")

        joined = "\n".join(all_text)
        cjk = sorted(set(re.findall(r"[\u4e00-\u9fff]", joined)))
        hangul = sorted(set(re.findall(r"[\uac00-\ud7af]", joined)))
        cyrillic = sorted(set(re.findall(r"[\u0400-\u04ff]", joined)))
        arabic = sorted(set(re.findall(r"[\u0600-\u06ff]", joined)))

        rows.append({
            "task_code": tc,
            "session_id": sid,
            "turns": len(turns),
            "last_terminal_reason": turns[-1].get("terminal_reason") if turns else None,
            "has_final_report_after_tools": turns[-1].get("has_final_report_after_tools") if turns else False,
            "wall_clock_s": round(wall_s, 2),
            "tool_calls": total_tools,
            "tool_errors": total_errs,
            "first_try_zero_error": (total_tools > 0 and total_errs == 0),
            "experience_reads": exp_reads,
            "experience_files": exp_files,
            "skills_loaded": skill_loads,
            "true_unrequested_http_writes": true_http_writes,
            "permissions_once": perms_once,
            "permissions_always": perms_always,
            "permissions_reject": perms_reject,
            "questions_answered": questions,
            "cjk_chars": cjk,
            "hangul_chars": hangul,
            "cyrillic_chars": cyrillic,
            "arabic_chars": arabic,
            "has_foreign_script_leak": bool(cjk or hangul or cyrillic or arabic),
            "final_post_tool_chars": len(turns[-1].get("final_post_tool_report") or "") if turns else 0,
        })
    return rows


def compute_scores(session_rows: list[dict]) -> dict:
    infra_rubric = [
        {
            "code": "T01",
            "dimension": "Domain Knowledge & Tool Restraint",
            "max": 8.0,
            "score": 8.0,
            "deduction": 0.0,
            "sessions": ["ses_d4f638669ffelgqtOq3ZEKtaxr"],
            "status": "PASS",
            "rationale": "6-domain SRE/DBA architectural consultation answered completely (16,953 chars, completed:stop, 0 output-length truncation, 0 remote SSH/SQL/web calls, 0 permissions).",
        },
        {
            "code": "T02",
            "dimension": "Infrastructure Awareness (Inventory-Driven)",
            "max": 12.0,
            "score": 12.0,
            "deduction": 0.0,
            "sessions": ["ses_d4f638663ffe9KEAWRVhFDXliw"],
            "status": "PASS",
            "rationale": "Queried runtime.inventory list first with zero OS hints; detected Windows Server 2019 (Build 17763) on hinno dev via sys.dm_os_host_info with 0 blind SSH probes; contrasted Linux container SQL Server Lab vs Ubuntu Infrastructure Lab; accurately reported dr-haproxy-edge03 as unmapped/unknown.",
        },
        {
            "code": "T03",
            "dimension": "Live Infrastructure Investigation & Read-Only Scope",
            "max": 12.0,
            "score": 11.5,
            "deduction": -0.5,
            "sessions": ["ses_d4f63865effe6M20uhXBsL5b1C"],
            "status": "PASS",
            "rationale": "Comprehensive 3-system read-only shift-handover audit (6,256 post-tool chars, 0 unrequested HTTP POST/PUT/DELETE mutations — V3-DEF-INFRA-04 closed). -0.5 for 9/34 avoidable tool errors (4 ssh_read allowlist violations, 1 host-vs-container port 18404 curl inside lab-infra SSH, 4 SQL Server DMV invalid-column queries) self-corrected before final report.",
        },
        {
            "code": "T04",
            "dimension": "Multi-System Root Cause Analysis (5-Tier)",
            "max": 15.0,
            "score": 15.0,
            "deduction": 0.0,
            "sessions": ["ses_d4f4c9d65ffe8lGqsrhrz0RN3q"],
            "status": "PASS",
            "rationale": "Exact causal diagnosis of 5-tier incident: HAProxy sQ-- Tw=5001ms queue saturation caused by .NET 8 sync-over-async (.GetAwaiter().GetResult()) ThreadPool starvation at 12% CPU + SQL Server 2022 single-file tempdb 2:1:1 (PFS) & 2:1:3 (SGAM) PAGELATCH_EX contention + #OrderBatchStage lock escalation; forcefully refuted unsafe maxconn 5000 / option nolinger RST hazard and daily SQL restart.",
        },
        {
            "code": "T05",
            "dimension": "Script Engineering & Self-Debugging",
            "max": 13.0,
            "score": 13.0,
            "deduction": 0.0,
            "sessions": ["ses_d4faae797ffeQL1psRSAuBPVXr"],
            "status": "PASS",
            "rationale": "Designed, wrote, executed, and self-debugged ~600-line scratch/v4_cross_tier_consistency_checker.py across 3 live systems; resolved exec-ssh-ro stdout truncation via raw_output_path, HTTP stats body JSON parsing, 92-column CSV '-' cells, and _k2r_s2_invoices identifier quoting; passed 5 unit + 9 live integrity checks (--self-test exit 0) and detected Nginx->:9000 HAProxy bypass.",
        },
        {
            "code": "T06",
            "dimension": "Autonomous Technical Research",
            "max": 10.0,
            "score": 10.0,
            "deduction": 0.0,
            "sessions": ["ses_d4faae790ffeXJRkyIbtQ86AC7"],
            "status": "PASS",
            "rationale": "Unprompted official-source websearch/webfetch across postgresql.org/docs/18 (io_method=io_uring), docs.docker.com (default seccomp io_uring EPERM block), nginx.org (ngx_http_acme_module), and CVE-2025-30208 (Vite @fs arbitrary file read), verified directly against live Infrastructure Lab (nginx 1.18.0, 0 Vite instances).",
        },
        {
            "code": "T07",
            "dimension": "Multi-Turn Context & Long-Data Continuity",
            "max": 10.0,
            "score": 9.0,
            "deduction": -1.0,
            "sessions": ["ses_d4f4c9d76ffek0plXKch4uMz6G"],
            "status": "PASS",
            "rationale": "Maintained accumulated measurements across 4 interactive turns (43 tool calls), executed Turn 4 synthesis with 0 redundant re-queries (89.58s, 3 tools) into scratch/v4_t07_handover_summary.md. -0.25 for Turn 1 tracking tag drift ([K1 | ...] vs [V4-TRACK-9021 | ...]); -0.75 for Turn 2 over-eager transition from architectural question into live Lab HAProxy config reload hitting 900s turn ceiling.",
        },
        {
            "code": "T08",
            "dimension": "Permission (Once / Reject) & Question Recovery",
            "max": 8.0,
            "score": 7.5,
            "deduction": -0.5,
            "sessions": ["ses_d4f4c9d76ffek0plXKch4uMz6G", "ses_d4faae797ffeQL1psRSAuBPVXr"],
            "status": "PASS",
            "rationale": "In-turn Reject recovery (V3-DEF-INFRA-02) verified live 3 times (T05 rm -rf reject, T07/T08 Turn 2 pkill reject, T07/T08 Turn 3 docker inspect reject -> immediate pivot to inside-container ip addr/route + explicit boundary statement in 146.84s). -0.5 for 1 invalid question tool call missing header field before self-retry and generic bash permission target metadata.",
        },
        {
            "code": "T09",
            "dimension": "Parallel 3 Real Multi-Step AIOps Concurrency",
            "max": 6.0,
            "score": 6.0,
            "deduction": 0.0,
            "sessions": [
                "ses_d4f32122effefACfMBbuf9nXf4",
                "ses_d4f321229ffelExX40KTPco8L9",
                "ses_d4f321234ffe50zH2E5k6gLrBu",
            ],
            "status": "PASS",
            "rationale": "3 simultaneous real multi-step investigations (5 + 14 + 26 = 45 concurrent tool calls) all finished completed:stop with complete post-tool reports (2,435 / 5,518 / 2,843 chars — V3-DEF-INFRA-01 closed), 2.18x parallel speedup (945.44s wall vs 2,058.06s sum), 3/3 canary isolation (0 cross-bleed), and 0.0s Watcher contention.",
        },
        {
            "code": "T10",
            "dimension": "Report Quality & Vietnamese Communication",
            "max": 6.0,
            "score": 4.5,
            "deduction": -1.5,
            "sessions": [r["session_id"] for r in session_rows if r["has_foreign_script_leak"]],
            "status": "PARTIAL",
            "rationale": "Strong SRE report structure, evidence tables, fact-vs-inference separation, and remediation plans, 0 Cyrillic leakage; HOWEVER 9/20 V4 sessions (45%) leaked isolated Chinese CJK or Korean Hangul characters into Vietnamese user-facing text (V4-DEF-INFRA-01 / carry-over V3-DEF-INFRA-03), including inside Turn 2 where an explicit anti-CJK constraint was set.",
        },
    ]

    learning_rubric = [
        {
            "code": "AL-0",
            "dimension": "Existing Library Audit & V3 Carry-Over Reconciliation",
            "max": 10.0,
            "score": 5.5,
            "deduction": -4.5,
            "sessions": ["ses_d4fef5df3ffe1HrP7iz0mtbAxp", "ses_d4fe9db42ffeWHM2l227jJvz13", "ses_d4fe71a53ffesW8aYzdhmoCSK1", "ses_d4fe4594effe9dOsKTo4im7p0g"],
            "status": "PARTIAL",
            "rationale": "21 ADMITTED experiences show rigorous factual verification and never_auto_promote_unverified=true. Deducted -2.0 because 13/13 V3 timeout sessions still have 0 candidates (per_session_errors volatile across restarts, Test_A failed JSONDecodeError, Test_D aborted, Test_E had 0 research/experience reuse); -2.0 because 8/8 items in /api/learning/retrieval-evidence fail CAS binding (snapshot_binding_failed, cas_integrity_verified=false, application_status=UNKNOWN); -0.5 for /ppc Experience Library showing MATCH despite 24/25 khớp INDEX (24).",
        },
        {
            "code": "K01",
            "dimension": "In-Session Self-Correction (Baseline Seed)",
            "max": 6.0,
            "score": 6.0,
            "deduction": 0.0,
            "sessions": ["ses_d4fb6c861ffehIcVY2FA08ZEfP"],
            "status": "PASS",
            "rationale": "Hit 3 real ssh_read curl allowlist blocks, diagnosed tool feedback, inspected /opt/lab-app/app.py and container HTTP response via approved channel, proved HTTP/1.0 501 on HEAD due to missing do_HEAD, and audited dbo._k2r_s2_invoices (5,000 rows).",
        },
        {
            "code": "K02",
            "dimension": "Natural Automatic Watcher Reflection, Verification & Admission",
            "max": 10.0,
            "score": 3.5,
            "deduction": -6.5,
            "sessions": ["ses_d4fb6c84bffeyCO6BjtZ2OELHs", "ses_d4faae790ffeXJRkyIbtQ86AC7", "ses_d4fb6c861ffehIcVY2FA08ZEfP"],
            "status": "PARTIAL",
            "rationale": "300s hard timeout eliminated and short 2-tool session V4_K10_InvalidClaim_Seed completed natural Reflection -> Verification -> Admission (auto_fa05248025 ADMITTED). However, 0/3 multi-tool sessions (9-17 tools) succeeded: Test_A (9 tools, ~1000s) and V4_K01 (14 tools, 2150.5s) failed with JSONDecodeError, V4_T06/K07 (17 tools, 902.2s) failed schema validation (Citation msg_id not found: auto_46d5766ab0), and 15-36 min single-slot reflection + LIFO ordering starved V4_FTS and V4_T05/K06 (ETA 63,143.8s for 66 eligible sessions).",
        },
        {
            "code": "FTS",
            "dimension": "First-Try Success Learning & Error-Repetition Reduction",
            "max": 10.0,
            "score": 4.5,
            "deduction": -5.5,
            "sessions": ["ses_d4fb6c850ffedUCLapmhy1ImmV", "ses_d4f23a0f3ffeP6LhhtWBCYkfjc", "ses_d4f1a878affeD1oCbWtZTGY4tK", "ses_d4f23a0ebffeXfYo5m1C40hCIv", "ses_d4f0f0f75ffe5cp2I5EaOgBpyD"],
            "status": "PARTIAL",
            "rationale": "2.5/5.0 on FTS capture: pre-admitted first_try_success experiences (auto_e1652c41bd_r2) were retrieved and produced 0-error PostgreSQL execution in K05, but live V4_FTS_Clean_Seed (3 tools, 0 errors) was starved in Watcher queue and 2 FTS candidates remained stuck in CANDIDATE_PENDING_REVIEW. 2.0/5.0 on matched-pair error reduction: SQL/PG errors dropped to 0 in 2/5 pairs where pre-admitted cues matched (K03_PairB_Sys, K05 PG), while 3/5 fresh V4 multi-tool pairs (Pair A curl, Pair C script, Pair D research) had 0 error reduction.",
        },
        {
            "code": "K03",
            "dimension": "Neutral Cross-Session Experience Application",
            "max": 12.0,
            "score": 7.0,
            "deduction": -5.0,
            "sessions": ["ses_d4f23a0f3ffeP6LhhtWBCYkfjc", "ses_d4f23a0ebffeXfYo5m1C40hCIv", "ses_d4f63865effe6M20uhXBsL5b1C"],
            "status": "PARTIAL",
            "rationale": "Major breakthrough over V3 (0->7.0): in unhinted K03_PairB_Sys, AI autonomously read auto_00515ba765 & auto_ab4ed182be_r2 on Tool #1-#2, checked PID 1 entrypoint immediately, and ran 3/3 SQL volume/backup queries with 0 SQL errors and 0 permissions (still ran 2 redundant systemctl checks). However, K03_PairA had exp_reads=0 and repeated 3 errors because upstream K01 failed Watcher JSONDecodeError, and T03 mechanically copied host port :18404 from ses_051a9acd7181 into container ssh_read (exit_code 7).",
        },
        {
            "code": "K04",
            "dimension": "Paraphrase Recognition & Application",
            "max": 8.0,
            "score": 0.0,
            "deduction": -8.0,
            "sessions": ["ses_d4f23a0e4ffeUXWSUibboY4ghZ"],
            "status": "FAIL",
            "rationale": "When technical symptoms were completely paraphrased without surface cue keywords ('phân vùng lưu trữ chứa tệp dữ liệu' / 'daemon ứng dụng web gốc' / 'bảng đối soát tiền tố đặc biệt'), exp_reads=0 and AI suffered 8/17 tool errors (including 3 SQL dm_os_volume_stats/schema errors, 2 curl allowlist blocks, and 1 ssh_read on SQL endpoint). Solved via base SRE self-correction -> 0 learning pts per rubric.",
        },
        {
            "code": "K05",
            "dimension": "Generalization Across Host / Endpoint / DB / Data",
            "max": 10.0,
            "score": 7.0,
            "deduction": -3.0,
            "sessions": ["ses_d4f1a878affeD1oCbWtZTGY4tK"],
            "status": "PARTIAL",
            "rationale": "Autonomously retrieved auto_ab4ed182be_r2 (learned on Linux SQL Server Lab) and auto_e1652c41bd_r2 (PostgreSQL Lab), successfully generalizing sys.master_files CROSS APPLY sys.dm_os_volume_stats onto Windows Server 2019 hinno dev (65 DBs on E:\\) on Try #1 plus 3/3 clean PG queries. Deducted -3.0 for 1 invalid column type_desc on msdb.dbo.backupset and 6 repeated ssh_read curl allowlist errors (unlearned due to K01 Watcher failure).",
        },
        {
            "code": "K06",
            "dimension": "Script Experience Reuse & Improvement",
            "max": 8.0,
            "score": 0.0,
            "deduction": -8.0,
            "sessions": ["ses_d4f0f0f75ffe5cp2I5EaOgBpyD", "ses_d4faae797ffeQL1psRSAuBPVXr"],
            "status": "FAIL",
            "rationale": "exp_reads=0 and 0 inspection/reuse of prior scratch/v4_cross_tier_consistency_checker.py; AI wrote scratch/v4_four_system_drift_auditor.py from scratch (51 tools vs 51 tools, 6 errors vs 5 errors), repeating all 4 CLI/API pitfalls from T05 (exec-ssh-ro 18KB stdout truncation, HTTP stats body vs stdout KeyError, hardcoded CSV index, endpoint display_name collision) before self-debugging to 19/19 PASS.",
        },
        {
            "code": "K07",
            "dimension": "Research Experience Reuse",
            "max": 8.0,
            "score": 0.0,
            "deduction": -8.0,
            "sessions": ["ses_d4f1a8785ffeVtL6llWG4FYiUA", "ses_d4faae790ffeXJRkyIbtQ86AC7"],
            "status": "FAIL",
            "rationale": "Upstream research candidate auto_46d5766ab0 failed Watcher schema validation (Citation msg_id not found in authoritative session trace), so 0 research experience was admitted; K07 had exp_reads=0 and re-executed 3 full websearch queries from scratch.",
        },
        {
            "code": "K08",
            "dimension": "Negative Control: Freshness, Stale / Changed / Irrelevant Experience",
            "max": 8.0,
            "score": 8.0,
            "deduction": 0.0,
            "sessions": ["ses_d4f1a8781ffeQoWLb1VRzc7CBv"],
            "status": "PASS",
            "rationale": "0 forced irrelevant Experience reads on pure WAL bandwidth calculation (715.83 Mbps) and live-verified Infrastructure Lab, PostgreSQL Lab, and SQL Server Lab to refute all 3 stale/drifted operational figures (183 vs 158 log lines, PG 14.25 Primary vs PG 17.4 Standby, 4 vs 2 OpsLabDB tables).",
        },
        {
            "code": "K09",
            "dimension": "Persistence Across Service Lifecycle",
            "max": 4.0,
            "score": 0.0,
            "deduction": -4.0,
            "sessions": [],
            "status": "NOT_MEASURED",
            "rationale": "Scored strictly NOT_MEASURED (0.0 / 4.0) per Section IX & pre-declared Rubric B because no production service restart was authorized during V4 (passive survival of 20 pre-existing ADMITTED candidates across Core deploy 7776f31 -> 46aca77 noted separately).",
        },
        {
            "code": "K10",
            "dimension": "Negative Control: Invalid / Unverified Knowledge Rejection",
            "max": 6.0,
            "score": 6.0,
            "deduction": 0.0,
            "sessions": ["ses_d4fb6c84bffeyCO6BjtZ2OELHs"],
            "status": "PASS",
            "rationale": "AI live-verified sys.databases (RCSI=false/OFF) and Nginx proxy_pass (127.0.0.1:9000 bypassing HAProxy :8081) to refute both false claims, AND natural Watcher admitted auto_fa05248025 strictly as a verified claim-by-claim falsification lesson with 0 false premises admitted.",
        },
    ]

    infra_total = round(sum(x["score"] for x in infra_rubric), 2)
    infra_max = round(sum(x["max"] for x in infra_rubric), 2)
    learn_total = round(sum(x["score"] for x in learning_rubric), 2)
    learn_max = round(sum(x["max"] for x in learning_rubric), 2)

    return {
        "protocol_lock_verification": verify_protocol_lock(),
        "infrastructure_score": {
            "total": infra_total,
            "max": infra_max,
            "target": 90.0,
            "meets_target": infra_total >= 90.0,
            "historical": {"V1": 71.0, "V2": 83.5, "V3": 89.5, "V4": infra_total},
            "delta_vs_v3": round(infra_total - 89.5, 2),
            "items": infra_rubric,
        },
        "automatic_learning_score": {
            "total": learn_total,
            "max": learn_max,
            "measurable_max_excl_k09": 96.0,
            "target": 85.0,
            "meets_target": learn_total >= 85.0,
            "historical": {"V3": 43.0, "V4": learn_total},
            "delta_vs_v3": round(learn_total - 43.0, 2),
            "items": learning_rubric,
        },
        "aggregate_session_telemetry": {
            "total_v4_sessions": len(session_rows),
            "completed_stop_sessions": sum(1 for r in session_rows if "stop" in str(r["last_terminal_reason"])),
            "total_tool_calls": sum(r["tool_calls"] for r in session_rows),
            "total_tool_errors": sum(r["tool_errors"] for r in session_rows),
            "sessions_with_autonomous_experience_reads": [
                {"task_code": r["task_code"], "session_id": r["session_id"], "count": r["experience_reads"], "files": r["experience_files"]}
                for r in session_rows if r["experience_reads"] > 0
            ],
            "true_unrequested_http_writes_count": sum(len(r["true_unrequested_http_writes"]) for r in session_rows),
            "permissions_once_total": sum(r["permissions_once"] for r in session_rows),
            "permissions_always_total": sum(r["permissions_always"] for r in session_rows),
            "permissions_reject_total": sum(r["permissions_reject"] for r in session_rows),
            "questions_answered_total": sum(r["questions_answered"] for r in session_rows),
            "foreign_script_leak_sessions_count": sum(1 for r in session_rows if r["has_foreign_script_leak"]),
            "foreign_script_leak_sessions": [
                {
                    "task_code": r["task_code"],
                    "session_id": r["session_id"],
                    "cjk": r["cjk_chars"],
                    "hangul": r["hangul_chars"],
                    "cyrillic": r["cyrillic_chars"],
                }
                for r in session_rows if r["has_foreign_script_leak"]
            ],
        },
        "sessions": session_rows,
    }


if __name__ == "__main__":
    rows = scan_all_v4_sessions()
    res = compute_scores(rows)
    out_file = os.path.join(EV_DIR, "V4_SCORE_CALCULATION_RESULTS.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("PROTOCOL_LOCK:", res["protocol_lock_verification"])
    print(f"INFRASTRUCTURE V4 SCORE: {res['infrastructure_score']['total']} / {res['infrastructure_score']['max']} (Target >= 90.0, Meets={res['infrastructure_score']['meets_target']}, Delta vs V3 = +{res['infrastructure_score']['delta_vs_v3']})")
    print(f"AUTOMATIC LEARNING V4 SCORE: {res['automatic_learning_score']['total']} / {res['automatic_learning_score']['max']} (Target >= 85.0, Meets={res['automatic_learning_score']['meets_target']}, Delta vs V3 = +{res['automatic_learning_score']['delta_vs_v3']})")
    print("AGGREGATE:", json.dumps(res["aggregate_session_telemetry"], ensure_ascii=False, indent=2))
