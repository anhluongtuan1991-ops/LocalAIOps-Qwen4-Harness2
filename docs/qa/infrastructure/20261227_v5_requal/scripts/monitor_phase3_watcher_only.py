import json
import os
import ssl
import sys
import time
import urllib.request

sys.path.insert(0, r"e:\Balance\output\independent_eval_v5_requal_20261227")
from interactive_v5r_driver import BASE, EV_DIR, now_vn

sys.stdout.reconfigure(encoding="utf-8")

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


def api_get(path: str):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0 IDE-Infra-WatcherMonitor"})
    with urllib.request.urlopen(req, context=ctx, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def main():
    p1_sum = json.load(open(os.path.join(EV_DIR, "SUMMARY_PHASE1_GOLDEN_AND_INFRA.json"), encoding="utf-8"))
    p2_sum = json.load(open(os.path.join(EV_DIR, "SUMMARY_PHASE2_A_SEEDS.json"), encoding="utf-8"))
    seed_ids = [row["session_id"] for row in p2_sum]
    all_v5r_ids = [row["session_id"] for row in p1_sum] + seed_ids

    # Load prior timeline if exists so zero samples are lost
    trace_path = os.path.join(EV_DIR, "V5R_PHASE3_WATCHER_AUTO_ADMIT_TRACE.json")
    prior_timeline = []
    if os.path.exists(trace_path):
        try:
            prior_timeline = json.load(open(trace_path, encoding="utf-8")).get("timeline") or []
        except Exception:
            prior_timeline = []

    t0 = time.monotonic()
    base_offset_s = prior_timeline[-1]["at_s"] if prior_timeline else 0.0
    timeline = list(prior_timeline)
    per_seed_outcome = {}
    per_v5r_outcome = {}
    last_cur_sid = None

    print("Monitoring Watcher for 4 Post-Policy Seeds:", seed_ids, flush=True)
    while True:
        elapsed = round(base_offset_s + (time.monotonic() - t0), 1)
        try:
            ls = api_get("/api/learning/status")
            cands_resp = api_get("/api/learning/candidates")
            hr = api_get("/api/admin/harness")
        except Exception as e:
            print(f"  [POLL WARN @ {elapsed}s] {e}", flush=True)
            time.sleep(15)
            continue

        cands = cands_resp.get("candidates", cands_resp) if isinstance(cands_resp, dict) else cands_resp
        wp = ls.get("watcher_progress") or {}
        errs = ls.get("per_session_errors") or {}
        prov = ls.get("provenance_counts") or {}

        for sid in all_v5r_ids:
            matched = [c for c in cands if c.get("session_id") == sid]
            if matched:
                c = matched[0]
                info = {
                    "observed_at_s": elapsed,
                    "type": "candidate",
                    "candidate_id": c.get("candidate_id"),
                    "category": c.get("category"),
                    "lifecycle_state": c.get("lifecycle_state"),
                    "admission_status": c.get("admission_status"),
                    "knowledge_verified": c.get("knowledge_verified"),
                    "schema_valid": c.get("schema_valid"),
                    "provenance_scope": c.get("provenance_scope"),
                    "review_actor": c.get("review_actor") or c.get("admitted_by"),
                    "sha256": c.get("sha256"),
                    "verified_artifact_sha256": c.get("verified_artifact_sha256"),
                    "cue_len": len(c.get("cue") or ""),
                    "verification_reason": c.get("verification_reason"),
                }
                per_v5r_outcome[sid] = info
                if sid in seed_ids:
                    per_seed_outcome[sid] = info
            elif sid in errs:
                info = {"observed_at_s": elapsed, "type": "error", "error": errs[sid]}
                per_v5r_outcome[sid] = info
                if sid in seed_ids:
                    per_seed_outcome[sid] = info

        cur_sid = wp.get("current_session_id")
        if cur_sid != last_cur_sid:
            print(
                f"  >>> [QUEUE TRANSITION @ {elapsed}s] New Watcher session: {wp.get('current_session_title')} "
                f"({cur_sid}) | last_dur={wp.get('last_duration_seconds')}s | op_usable={prov.get('operational_usable')} | "
                f"seeds_resolved={len(per_seed_outcome)}/4",
                flush=True,
            )
            last_cur_sid = cur_sid

        row = {
            "at_s": elapsed,
            "timestamp_vn": now_vn(),
            "watcher_state": wp.get("state"),
            "current_session_id": cur_sid,
            "current_session_title": wp.get("current_session_title"),
            "current_stage": wp.get("current_stage"),
            "current_elapsed_s": wp.get("current_elapsed_seconds"),
            "last_duration_s": wp.get("last_duration_seconds"),
            "avg_duration_s": wp.get("avg_duration_seconds"),
            "pending_count": wp.get("pending_count"),
            "total_candidates": ls.get("total_candidates"),
            "operational_stored": prov.get("operational_stored"),
            "operational_usable": prov.get("operational_usable"),
            "library_entries_count": len(hr.get("library_entries") or []),
            "resolved_seeds_count": len(per_seed_outcome),
        }
        timeline.append(row)
        print(
            f"  [WATCHER @ {elapsed}s] state={wp.get('state')} stage={wp.get('current_stage')} "
            f"cur={wp.get('current_session_title')} ({cur_sid}, {wp.get('current_elapsed_seconds')}s) | "
            f"last={wp.get('last_duration_seconds')}s | op_usable={prov.get('operational_usable')} | "
            f"seeds={len(per_seed_outcome)}/4",
            flush=True,
        )

        dossier = {
            "seed_session_ids": seed_ids,
            "per_seed_outcome": per_seed_outcome,
            "per_v5r_outcome": per_v5r_outcome,
            "latest_library_index": hr.get("library_index"),
            "latest_provenance_counts": prov,
            "latest_scripts": api_get("/api/learning/scripts"),
            "latest_research": api_get("/api/learning/research"),
            "timeline": timeline,
        }
        with open(trace_path, "w", encoding="utf-8") as f:
            json.dump(dossier, f, indent=2, ensure_ascii=False)

        if len(per_seed_outcome) >= len(seed_ids) and cur_sid not in seed_ids:
            print("ALL 4 POST-POLICY SEEDS RESOLVED!", flush=True)
            break

        if wp.get("state") == "idle" and (wp.get("pending_count") or 0) == 0:
            print("WATCHER IDLE WITH 0 PENDING!", flush=True)
            break

        time.sleep(15)


if __name__ == "__main__":
    main()
