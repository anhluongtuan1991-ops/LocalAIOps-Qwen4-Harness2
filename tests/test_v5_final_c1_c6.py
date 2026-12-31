import json
import tempfile
import threading
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock


class TestV5FinalC1C6(unittest.TestCase):
    def test_c1_watcher_fair_queue_fresh_and_aged_with_quantum_and_cumulative_elapsed(self) -> None:
        import runtime.web_server as ws

        rnd = uuid.uuid4().hex[:8]
        aged_sids = [f"ses_aged_{i:02d}_{rnd}" for i in range(20)]
        fresh_sids = [f"ses_fresh_{i:02d}_{rnd}" for i in range(4)]

        # 20 aged sessions (large traces, wait_cycles=4) + 4 fresh sessions (2 in portal, 2 in eval_c1)
        sessions_by_dir = {
            "portal": [{"id": s, "title": f"Aged {s}", "time": {"updated": 1000 + i}} for i, s in enumerate(aged_sids)]
            + [{"id": fresh_sids[0], "title": "Fresh P0", "time": {"updated": 9001}}, {"id": fresh_sids[1], "title": "Fresh P1", "time": {"updated": 9002}}],
            "eval_c1": [{"id": fresh_sids[2], "title": "Fresh E0", "time": {"updated": 9003}}, {"id": fresh_sids[3], "title": "Fresh E1", "time": {"updated": 9004}}],
        }
        msgs_by_sid = {}
        for s in aged_sids:
            msgs_by_sid[s] = [{"info": {"id": f"m_{s}"}, "parts": [{"type": "text", "text": "AGED " * 300}]}]
        for s in fresh_sids:
            msgs_by_sid[s] = [{"info": {"id": f"m_{s}"}, "parts": [{"type": "text", "text": "FRESH"}]}]

        class _MockOC(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def do_GET(self):
                if self.path.startswith("/session/status"):
                    b = b"{}"
                elif self.path.startswith("/session?directory="):
                    d = "eval_c1" if "eval_c1" in self.path else "portal"
                    b = json.dumps(sessions_by_dir[d]).encode("utf-8")
                elif "/message" in self.path:
                    sid = self.path.split("/session/")[1].split("/message")[0]
                    b = json.dumps(msgs_by_sid.get(sid, [])).encode("utf-8")
                else:
                    b = b"{}"
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

        oc_srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockOC)
        oc_port = oc_srv.server_address[1]
        threading.Thread(target=oc_srv.serve_forever, daemon=True).start()

        processed_order: list[str] = []

        class _MockStore:
            def needs_reflection(self, sid, msgs):
                return sid not in processed_order

            def pending_post_reflection_stage(self, sid, msgs):
                return None

            def record_from_session(self, sid, msgs, **kwargs):
                processed_order.append(sid)
                return {"ok": True, "outcome": "no_learning", "eligible": False}

            def assess_session_retrievals(self, sid, msgs, **kwargs):
                return []

        durable = {
            "sessions": {
                s: {"wait_cycles": 4, "first_queued_at": 100.0, "active_inference_seconds": 12.5, "yield_count": 1}
                for s in aged_sids
            },
            "session_scopes": {
                fresh_sids[2]: {"provenance_scope": "evaluation", "evaluation_scope": "ev_c1"},
                fresh_sids[3]: {"provenance_scope": "evaluation", "evaluation_scope": "ev_c1"},
            },
        }
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            orig_store = ws.AUTO_LEARNING_STORE
            orig_load_sc = ws._load_session_scopes
            orig_save = ws._save_durable_watcher_state
            try:
                ws.AUTO_LEARNING_STORE = _MockStore()
                ws._load_session_scopes = lambda: durable["session_scopes"]
                ws._save_durable_watcher_state = lambda d: None
                res = ws._run_watcher_cycle(
                    f"http://127.0.0.1:{oc_port}",
                    ["portal", "eval_c1"],
                    durable,
                    [],
                    slot_status_fn=lambda: {"status": "measured", "running": 0, "queued": 0},
                    max_items_per_cycle=6,
                )
                self.assertEqual(res, "quantum_yielded")
                # Quantum = 6 items: fresh sessions from BOTH scopes must be dispatched immediately without waiting for all 20 aged!
                self.assertEqual(len(processed_order), 6)
                fresh_done = [s for s in processed_order if s in fresh_sids]
                aged_done = [s for s in processed_order if s in aged_sids]
                self.assertGreaterEqual(len(fresh_done), 3)
                self.assertGreaterEqual(len(aged_done), 1)
                prog = ws.get_watcher_progress()
                self.assertEqual(prog["state"], "quantum_yielded")
                self.assertEqual(prog["remaining_sessions"], 18)
                self.assertEqual(prog["pending_count"], 18)
                self.assertLess(prog["percent"], 100.0)
                self.assertNotEqual(prog["eta_status"], "DONE")
                self.assertIn("fair_queue_fresh_count", prog)
                self.assertIn("fair_queue_aged_count", prog)
                self.assertIn("active_inference_seconds", prog)
                self.assertIn("queue_wait_seconds", prog)
                self.assertIn("yield_count", prog)
                self.assertIn("resume_count", prog)
                self.assertIn("deferred_historical_count", prog)

                # R1: 2 sessions A/B with fake clock advancing +600s inside A -> should_yield=True on quantum_expired, B not started, state!=idle/DONE
                fake_mono = [1000.0]
                ab_durable = {
                    "sessions": {},
                    "session_scopes": {},
                }
                ab_msgs = {
                    "ses_A": [{"info": {"id": "mA"}, "parts": [{"type": "text", "text": "A"}]}],
                    "ses_B": [{"info": {"id": "mB"}, "parts": [{"type": "text", "text": "B"}]}],
                }
                msgs_by_sid.update(ab_msgs)
                sessions_by_dir["portal"] = [
                    {"id": "ses_A", "title": "A", "time": {"updated": 100}},
                    {"id": "ses_B", "title": "B", "time": {"updated": 200}},
                ]
                processed_order.clear()
                yield_checks = []

                class _YieldingStore:
                    def needs_reflection(self, sid, msgs):
                        return True

                    def pending_post_reflection_stage(self, sid, msgs):
                        return None

                    def record_from_session(self, sid, msgs, should_yield=None, **kwargs):
                        processed_order.append(sid)
                        fake_mono[0] += 600.0
                        y = bool(should_yield()) if should_yield else False
                        yield_checks.append(y)
                        if y:
                            return {"ok": False, "outcome": "yielded_to_chat"}
                        return {"ok": True, "outcome": "no_learning", "eligible": False}

                    def assess_session_retrievals(self, sid, msgs, **kwargs):
                        return []

                ws.AUTO_LEARNING_STORE = _YieldingStore()
                with mock.patch.object(ws.time, "monotonic", side_effect=lambda: fake_mono[0]):
                    res_ab = ws._run_watcher_cycle(
                        f"http://127.0.0.1:{oc_port}",
                        ["portal"],
                        ab_durable,
                        [],
                        slot_status_fn=lambda: {"status": "measured", "running": 0, "queued": 0},
                        max_items_per_cycle=6,
                        cycle_time_budget_s=300.0,
                    )
                self.assertEqual(res_ab, "quantum_yielded")
                self.assertEqual(yield_checks, [True])
                self.assertEqual(len(processed_order), 1)
                first_sid = processed_order[0]
                prog_ab = ws.get_watcher_progress()
                self.assertEqual(prog_ab["state"], "quantum_yielded")
                self.assertEqual(prog_ab["remaining_sessions"], 2)
                self.assertNotEqual(prog_ab["eta_status"], "DONE")
                self.assertGreaterEqual(ab_durable["sessions"][first_sid]["active_inference_seconds"], 600.0)
                self.assertEqual(ab_durable["sessions"][first_sid]["yield_count"], 1)
            finally:
                ws.AUTO_LEARNING_STORE = orig_store
                ws._load_session_scopes = orig_load_sc
                ws._save_durable_watcher_state = orig_save
                oc_srv.shutdown()
                oc_srv.server_close()

    def test_c2_adaptive_max_tokens_and_chunk_json_repair(self) -> None:
        from runtime.auto_learning import model_reflect_session, model_verify_knowledge

        rnd = uuid.uuid4().hex[:8]
        long_txt = ("DATA_" + rnd + " ") * 40
        messages = [
            {"id": f"m1_{rnd}", "info": {"id": f"m1_{rnd}", "role": "user"}, "role": "user", "parts": [{"type": "text", "text": "Check " + long_txt}]},
            {"id": f"m2_{rnd}", "info": {"id": f"m2_{rnd}", "role": "assistant"}, "role": "assistant", "parts": [{"type": "tool", "tool": "db_read", "state": {"status": "completed", "output": long_txt}}]},
            {"id": f"m3_{rnd}", "info": {"id": f"m3_{rnd}", "role": "assistant", "time": {"completed": 1}, "finish": "stop"}, "role": "assistant", "parts": [{"type": "text", "text": "Done " + long_txt}]},
        ]
        seen_max_tokens: list[int | None] = []
        chunk_calls = [0]

        def mock_caller(msgs, max_tokens=None):
            seen_max_tokens.append(max_tokens)
            sys_t = msgs[0]["content"]
            if "Format/repair the model output" in sys_t:
                if "chunk_findings" in sys_t:
                    return {"content": json.dumps({"chunk_findings": ["repaired finding"], "cited_msg_ids": [f"m2_{rnd}"]}), "finish_reason": "stop"}
                return {"content": json.dumps({"chunk_observations": ["repaired obs"]}), "finish_reason": "stop"}
            if "chunk_findings" in sys_t:
                chunk_calls[0] += 1
                if chunk_calls[0] == 1:
                    # Simulate invalid non-JSON prose on chunk 1 (previously failed with ValueError!)
                    return {"content": "Here is my analysis without JSON", "finish_reason": "stop"}
                return {"content": json.dumps({"chunk_findings": ["ok"], "cited_msg_ids": [f"m2_{rnd}"]}), "finish_reason": "stop"}
            if "chunk_observations" in sys_t:
                return {"content": json.dumps({"chunk_observations": ["obs ok"]}), "finish_reason": "stop"}
            if "Knowledge Verification Auditor" in sys_t:
                return {"content": json.dumps({"knowledge_verified": True, "verification_reason": "ok", "verified_claims": ["c1"], "claim_verdicts": [{"claim_id": "C1", "statement": "c", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": f"m2_{rnd}", "part_id": "0", "quote": f"DATA_{rnd}"}]}], "hypotheses_or_recommendations": [], "unresolved_factual_claims": []}), "finish_reason": "stop"}
            return {
                "content": json.dumps({
                    "should_learn": True,
                    "category": "operational_experience",
                    "title": f"Title {rnd}",
                    "cue": f"Cue {rnd}",
                    "applicability_conditions": ["SQL"],
                    "generalized_lesson": f"Lesson {rnd}",
                    "claims": [{"claim_id": "C1", "statement": "c", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": f"m2_{rnd}", "part_id": "0", "quote": f"DATA_{rnd}"}]}],
                    "research_claims": [],
                    "sources": [],
                    "ephemeral_observations": [],
                    "evidence_citations": [{"msg_id": f"m2_{rnd}", "tool": "db_read", "claim": "c", "verified_by_output": True}],
                    "semantic_relation": "unique",
                    "target_id": None,
                    "relation_reason": "new",
                }),
                "finish_reason": "stop",
                "request_id": f"req_r_{rnd}",
            }

        ref = model_reflect_session(f"ses_c2_{rnd}", messages, max_chunk_chars=600, model_caller=mock_caller)
        self.assertTrue(ref["eligible"], ref)
        self.assertIn(4096, seen_max_tokens)
        self.assertIn(8192, seen_max_tokens)

        ver = model_verify_knowledge(ref, messages, max_chunk_chars=600, model_caller=mock_caller)
        self.assertTrue(ver["knowledge_verified"])

    def test_c3_cas_line_truncation_snapshot_binding(self) -> None:
        from runtime.artifact_provenance import _sha256_text, compare_artifact_read_to_disk, store_cas_blob

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            cas_dir = root / "cas"
            exp_file = (root / "EXPERIENCE.md").resolve()
            long_line = "X" * 2670
            exp_file.write_text(f"# Title\n\n{long_line}\n", encoding="utf-8")
            cas_info = store_cas_blob(cas_dir, exp_file)
            art_sha = cas_info["sha256"]

            # Simulate OpenCode read output with 2000-char line truncation
            trunc_line = long_line[:2000] + "... (line truncated to 2000 chars)"
            out_txt = f"<path>{exp_file}</path>\n<type>file</type>\n<content>\n1: # Title\n2: \n3: {trunc_line}\n\n(End of file - total 3 lines)\n</content>"
            out_sha = _sha256_text(out_txt)
            snap = {
                "artifact_id": _sha256_text(str(exp_file.resolve()))[:16],
                "artifact_revision": f"1:1:{cas_info['size']}:{art_sha[:16]}",
                "session_id": "ses_c3",
                "call_id": "call_c3",
                "filePath": str(exp_file.resolve()),
                "read_ranges": [{"start_line": 1, "end_line": 3, "total_lines": 3, "truncated": True}],
                "original_artifact_sha256": art_sha,
                "read_time_artifact_sha256": art_sha,
                "consumed_bytes_sha256": None,
                "revision_verified": True,
                "read_timestamp": "2026-12-28T00:00:00Z",
                "tool_output_sha256": out_sha,
                "artifact_size": cas_info["size"],
                "cas_blob_path": cas_info["blob_path"],
            }
            res = compare_artifact_read_to_disk(
                out_txt,
                exp_file,
                partial_read=False,
                snapshot=snap,
                session_id="ses_c3",
                call_id="call_c3",
                cas_dir=cas_dir,
            )
            self.assertNotEqual(res["provenance_note"], "snapshot_binding_failed", res)
            self.assertEqual(res["provenance_note"], "partial_read_range_verified_full_revision_unknown")
            self.assertTrue(res["range_content_match"])

            # R2: fabricated truncated suffix MUST be rejected!
            from runtime.artifact_provenance import _verify_cas_lines_match_output
            from runtime.auto_learning import render_candidate_experience_md

            cas_bp = Path(cas_info["blob_path"])
            self.assertFalse(_verify_cas_lines_match_output(cas_bp, long_line[:2000] + " fabricated truncated suffix", 3, 3))
            self.assertFalse(_verify_cas_lines_match_output(cas_bp, long_line[:2000] + "... (line truncated to 3 chars)", 3, 3))
            self.assertTrue(_verify_cas_lines_match_output(cas_bp, long_line[:2000] + "... (line truncated to 2000 chars)", 3, 3))

            # R2: Unicode >2000-char line with exact marker passes, altered fails
            uni_line = ("Kiểm_tra_tiếng_Việt_" * 150)[:2600]
            uni_file = (root / "UNI.md").resolve()
            uni_file.write_text(uni_line + "\n", encoding="utf-8")
            uni_cas = Path(store_cas_blob(cas_dir, uni_file)["blob_path"])
            self.assertTrue(_verify_cas_lines_match_output(uni_cas, uni_line[:2000] + "... (line truncated to 2000 chars)", 1, 1))
            self.assertFalse(_verify_cas_lines_match_output(uni_cas, uni_line[:2000] + "... (tampered)", 1, 1))

            # Blocker 2: Lossless Experience rendering preserves exact whitespace/tabs/long tokens without wrapping!
            exact_lesson = ("A" * 1799) + "    \t" + ("B" * 100)
            rendered = render_candidate_experience_md({
                "candidate_id": "auto_new_lossless",
                "category": "operational_experience",
                "cue": "cue",
                "generalized_lesson": exact_lesson,
                "applicability_conditions": ["Linux"],
            })
            self.assertIn(exact_lesson, rendered)

    def test_c4_verifier_prompt_distinguishes_observed_vs_inferred_reset_claims(self) -> None:
        from runtime.auto_learning import model_verify_knowledge

        captured_sys: list[str] = []

        def mock_caller(msgs, **kwargs):
            captured_sys.append(msgs[0]["content"])
            return {
                "content": json.dumps({
                    "knowledge_verified": False,
                    "verification_reason": "Unverified instance-wide negative claim from NULL counter without stats reset check.",
                    "verified_claims": [],
                    "hypotheses_or_recommendations": ["Check pg_stat_database.stats_reset"],
                    "unresolved_factual_claims": ["never vacuumed on instance"],
                }),
                "finish_reason": "stop",
                "request_id": "req_c4",
            }

        cand = {
            "category": "sql",
            "generalized_lesson": "last_vacuum NULL means never vacuumed on instance",
            "applicability_conditions": ["PostgreSQL"],
            "evidence_citations": [{"msg_id": "m1", "quote": "null"}],
            "evidence_coverage": {"full_coverage": True},
        }
        msgs = [{"id": "m1", "role": "assistant", "parts": [{"type": "text", "text": "last_vacuum is null"}]}]
        ver = model_verify_knowledge(cand, msgs, model_caller=mock_caller)
        self.assertFalse(ver["knowledge_verified"])
        self.assertIn("stats reset", captured_sys[0].lower())
        self.assertIn("directly observed", captured_sys[0].lower())

    def test_c5_c6_eval_no_portal_scratch_leak_and_shards_and_guidance(self) -> None:
        from runtime.auto_learning import AutoLearningStore, _sha256_bytes
        from runtime.knowledge_sync import merge_managed_agents_md

        rnd = uuid.uuid4().hex[:8]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            portal_scratch = root / "workspace" / "portal_live" / "scratch"
            portal_scratch.mkdir(parents=True, exist_ok=True)
            (portal_scratch / f"op_only_{rnd}.py").write_text("# OP ONLY SECRET\n", encoding="utf-8")

            st = AutoLearningStore(root, auto_admit=True)
            db = st._load()
            for i in range(15):
                cid = f"ev_{i:02d}_{rnd}"
                exp_dir = root / "harness_library" / "aiops" / "eval_harnesses" / "ev_c5" / cid
                exp_dir.mkdir(parents=True, exist_ok=True)
                exp_f = exp_dir / "EXPERIENCE.md"
                exp_f.write_text(f"# Eval {i}\n", encoding="utf-8")
                sha = _sha256_bytes(exp_f.read_bytes())
                db["candidates"][cid] = {
                    "candidate_id": cid,
                    "category": "infra",
                    "cue": f"Eval cue {i} {rnd}",
                    "applicability_conditions": ["Linux"],
                    "admission_status": "ADMITTED",
                    "lifecycle_state": "ADMITTED",
                    "stale_flag": False,
                    "provenance_scope": "evaluation",
                    "evaluation_scope": "ev_c5",
                    "admitted_path": str(exp_f),
                    "verified_artifact_sha256": sha,
                }
            st._save(db)

            agents_txt = merge_managed_agents_md("", root, auto_learning_store=st, inline_limit=10, scope="evaluation", evaluation_scope="ev_c5")
            # Must NOT leak portal_live/scratch into eval AGENTS.md!
            self.assertNotIn(f"op_only_{rnd}.py", agents_txt)
            # Must write eval-scoped catalog shard so all 15 entries are discoverable (not only newest 10)!
            shard_file = root / "harness_library" / "aiops" / "eval_harnesses" / "ev_c5" / "catalog_shards" / "infra.md"
            self.assertTrue(shard_file.is_file())
            self.assertIn(f"ev_00_{rnd}", shard_file.read_text(encoding="utf-8"))
            # C6 self-contained vs live & concise Vietnamese guidance
            self.assertIn("Phạm vi tác vụ", agents_txt)
            self.assertIn("Ngôn ngữ trả lời", agents_txt)

    def test_blocker1_stage_checkpoint_301s_final_then_verify_no_rerun(self) -> None:
        from runtime.auto_learning import AutoLearningStore

        rnd = uuid.uuid4().hex[:8]
        msgs = [
            {"id": f"m1_{rnd}", "info": {"id": f"m1_{rnd}", "role": "user"}, "role": "user", "parts": [{"type": "text", "text": "Check PG"}]},
            {"id": f"m2_{rnd}", "info": {"id": f"m2_{rnd}", "role": "assistant"}, "role": "assistant", "parts": [{"type": "tool", "tool": "db_read", "state": {"status": "completed", "output": f"PG14_OK_{rnd}"}}]},
            {"id": f"m3_{rnd}", "info": {"id": f"m3_{rnd}", "role": "assistant", "time": {"completed": 1}, "finish": "stop"}, "role": "assistant", "parts": [{"type": "text", "text": "Done"}]},
        ]
        stage_calls: list[str] = []
        clock = [0.0]

        def mock_caller(m, max_tokens=None):
            sys_t = m[0]["content"]
            if "Knowledge Verification Auditor" in sys_t:
                stage_calls.append("verify_final")
                clock[0] += 1.0
                return {"content": json.dumps({"knowledge_verified": True, "verification_reason": "ok", "verified_claims": ["c"], "claim_verdicts": [{"claim_id": "C1", "statement": "c", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": f"m2_{rnd}", "part_id": "0", "quote": f"PG14_OK_{rnd}"}]}], "hypotheses_or_recommendations": [], "unresolved_factual_claims": []}), "finish_reason": "stop", "request_id": f"req_v_{rnd}"}
            stage_calls.append("reflection_final")
            clock[0] += 301.0
            return {
                "content": json.dumps({
                    "should_learn": True,
                    "category": "operational_experience",
                    "title": f"PostgreSQL check {rnd}",
                    "cue": f"PostgreSQL 14 operational check cue and symptom matching for {rnd}",
                    "applicability_conditions": ["PostgreSQL"],
                    "generalized_lesson": f"Always verify PostgreSQL 14 stats_reset before interpreting last_vacuum NULL for {rnd}.",
                    "claims": [{"claim_id": "C1", "statement": "c", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": f"m2_{rnd}", "part_id": "0", "quote": f"PG14_OK_{rnd}"}]}],
                    "research_claims": [],
                    "sources": [],
                    "ephemeral_observations": [],
                    "evidence_citations": [{"msg_id": f"m2_{rnd}", "tool": "db_read", "claim": "c", "verified_by_output": True}],
                    "semantic_relation": "unique",
                    "target_id": None,
                    "relation_reason": "new",
                }),
                "finish_reason": "stop",
                "request_id": f"req_r_{rnd}",
            }

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            # Cycle 1: reflection_final advances clock 301s -> should_yield returns True before verify runs!
            st1 = AutoLearningStore(root, model_caller=mock_caller, auto_admit=True)
            r1 = st1.record_from_session(
                f"ses_b1_{rnd}",
                msgs,
                provenance_scope="operational",
                should_yield=lambda: clock[0] >= 300.0,
            )
            self.assertFalse(r1["ok"])
            self.assertEqual(r1["outcome"], "yielded_to_chat")
            self.assertTrue(r1["checkpoint_saved"])
            self.assertEqual(stage_calls, ["reflection_final"])

            # Cycle 2 (recreated AutoLearningStore, fresh clock): skips reflection_final and runs verify_final + admits ONCE!
            clock[0] = 0.0
            st2 = AutoLearningStore(root, model_caller=mock_caller, auto_admit=True)
            r2 = st2.record_from_session(
                f"ses_b1_{rnd}",
                msgs,
                provenance_scope="operational",
                should_yield=lambda: clock[0] >= 300.0,
            )
            self.assertTrue(r2["ok"], r2)
            self.assertEqual(r2["candidate"]["admission_status"], "ADMITTED", {k: r2["candidate"].get(k) for k in ("schema_valid", "schema_reason", "knowledge_verified", "verification_reason")})
            self.assertEqual(r2["candidate"]["admission_actor"], "auto")
            self.assertEqual(stage_calls, ["reflection_final", "verify_final"])

    def test_blocker1_intra_scope_round_robin_alternates_a_b(self) -> None:
        import runtime.web_server as ws

        durable = {
            "sessions": {
                "ses_A": {"wait_cycles": 12, "first_queued_at": 100.0},
                "ses_B": {"wait_cycles": 11, "first_queued_at": 100.0},
            }
        }
        pending = [
            ("ses_A", "A", [{"p": "x"}], "shaA", "reflection", "portal", "operational:"),
            ("ses_B", "B", [{"p": "x"}], "shaB", "reflection", "portal", "operational:"),
        ]
        orders = []
        for cyc in range(4):
            sched, _, _ = ws._build_fair_watcher_schedule(pending, durable["sessions"], 200.0 + cyc, durable=durable)
            first_sid = sched[0][0]
            orders.append([x[0] for x in sched])
            # Simulate dispatching the first item (A or B)
            disp = int(durable.get("dispatch_seq") or 0) + 1
            durable["dispatch_seq"] = disp
            durable["sessions"][first_sid]["last_dispatched_seq"] = disp
        # Must alternate [A, B], [B, A], [A, B], [B, A] instead of [A, B] every cycle!
        self.assertEqual(orders, [["ses_A", "ses_B"], ["ses_B", "ses_A"], ["ses_A", "ses_B"], ["ses_B", "ses_A"]])

    def test_ctx_opt_lossless_title_routing_stable_scratch_and_stale_exclusion(self) -> None:
        import hashlib
        from runtime.auto_learning import AutoLearningStore, _sha256_bytes
        from runtime.knowledge_sync import merge_managed_agents_md

        rnd = uuid.uuid4().hex[:8]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            op_scratch = root / "workspace" / "portal_live" / "scratch"
            op_scratch.mkdir(parents=True, exist_ok=True)
            (op_scratch / f"tool_a_{rnd}.py").write_text("# Tool A\n", encoding="utf-8")

            lib_dir = root / "harness_library" / "aiops"
            lib_dir.mkdir(parents=True, exist_ok=True)
            idx_lines = ["# Library", ""]

            st = AutoLearningStore(root, auto_admit=True)
            db = st._load()

            # Entry 1: has model-authored title + very long full cue (>300 chars)
            long_cue_1 = "Full semantic cue for PostgreSQL vacuum and stats_reset verification " + ("detail " * 40) + rnd
            e1_dir = lib_dir / "harnesses" / f"op_1_{rnd}"
            e1_dir.mkdir(parents=True, exist_ok=True)
            e1_f = e1_dir / "EXPERIENCE.md"
            e1_f.write_text("# Op 1\n", encoding="utf-8")
            e1_sha = _sha256_bytes(e1_f.read_bytes())
            db["candidates"][f"op_1_{rnd}"] = {
                "candidate_id": f"op_1_{rnd}",
                "category": "sql",
                "title": f"PostgreSQL stats_reset check {rnd}",
                "cue": long_cue_1,
                "applicability_conditions": ["PostgreSQL 14"],
                "admission_status": "ADMITTED",
                "lifecycle_state": "ADMITTED",
                "stale_flag": False,
                "provenance_scope": "operational",
                "admitted_path": str(e1_f),
                "verified_artifact_sha256": e1_sha,
            }
            idx_lines.append(f"## `harnesses/op_1_{rnd}/`\n- harness: `harnesses/op_1_{rnd}/EXPERIENCE.md` — sql v1\n- cue: {long_cue_1}\n")

            # Entry 2: NO title -> must fall back to FULL cue in AGENTS.md (no 160-char truncation!)
            long_cue_2 = "Fallback full cue without title " + ("extra " * 35) + rnd
            e2_dir = lib_dir / "harnesses" / f"op_2_{rnd}"
            e2_dir.mkdir(parents=True, exist_ok=True)
            e2_f = e2_dir / "EXPERIENCE.md"
            e2_f.write_text("# Op 2\n", encoding="utf-8")
            e2_sha = _sha256_bytes(e2_f.read_bytes())
            db["candidates"][f"op_2_{rnd}"] = {
                "candidate_id": f"op_2_{rnd}",
                "category": "infra",
                "title": "",
                "cue": long_cue_2,
                "applicability_conditions": ["Linux"],
                "admission_status": "ADMITTED",
                "lifecycle_state": "ADMITTED",
                "stale_flag": False,
                "provenance_scope": "operational",
                "admitted_path": str(e2_f),
                "verified_artifact_sha256": e2_sha,
            }
            idx_lines.append(f"## `harnesses/op_2_{rnd}/`\n- harness: `harnesses/op_2_{rnd}/EXPERIENCE.md` — infra v1\n- cue: {long_cue_2}\n")

            # Entry 3: Eval entry -> MUST NEVER leak into operational!
            e3_dir = lib_dir / "eval_harnesses" / "ev_leak" / f"ev_3_{rnd}"
            e3_dir.mkdir(parents=True, exist_ok=True)
            e3_f = e3_dir / "EXPERIENCE.md"
            e3_f.write_text("# Eval 3\n", encoding="utf-8")
            db["candidates"][f"ev_3_{rnd}"] = {
                "candidate_id": f"ev_3_{rnd}",
                "category": "infra",
                "title": f"Eval only secret {rnd}",
                "cue": f"Eval only cue {rnd}",
                "admission_status": "ADMITTED",
                "stale_flag": False,
                "provenance_scope": "evaluation",
                "evaluation_scope": "ev_leak",
                "admitted_path": str(e3_f),
                "verified_artifact_sha256": _sha256_bytes(e3_f.read_bytes()),
            }

            st._save(db)
            (lib_dir / "INDEX.md").write_text("\n".join(idx_lines), encoding="utf-8")

            ag1 = merge_managed_agents_md("# Owner\n", root, auto_learning_store=st, scope="operational")
            ag1_sha = hashlib.sha256(ag1.encode("utf-8")).hexdigest()
            # Entry 1 uses model-authored title in AGENTS.md; Entry 2 falls back to full cue; Eval 3 excluded
            self.assertIn(f"PostgreSQL stats_reset check {rnd}", ag1)
            self.assertNotIn(long_cue_1, ag1)
            self.assertIn(long_cue_2, ag1)
            self.assertNotIn(f"ev_3_{rnd}", ag1)

            # Even when <= 10 entries, catalog_shards/sql.md has FULL unmodified cue + applicability!
            sql_shard = lib_dir / "catalog_shards" / "sql.md"
            self.assertTrue(sql_shard.is_file())
            self.assertIn(long_cue_1, sql_shard.read_text(encoding="utf-8"))

            # Modifying/adding scratch/*.py updates scratch_unverified.md WITHOUT changing AGENTS.md SHA-256!
            (op_scratch / f"tool_b_{rnd}.py").write_text("# Tool B\n", encoding="utf-8")
            ag2 = merge_managed_agents_md("# Owner\n", root, auto_learning_store=st, scope="operational")
            ag2_sha = hashlib.sha256(ag2.encode("utf-8")).hexdigest()
            self.assertEqual(ag1_sha, ag2_sha)
            unv_shard = lib_dir / "catalog_shards" / "scratch_unverified.md"
            self.assertTrue(unv_shard.is_file())
            self.assertIn(f"tool_b_{rnd}.py", unv_shard.read_text(encoding="utf-8"))

            # Marking Entry 1 stale removes it from AGENTS.md and removes stale sql.md shard!
            db2 = st._load()
            db2["candidates"][f"op_1_{rnd}"]["stale_flag"] = True
            st._save(db2)
            ag3 = merge_managed_agents_md("# Owner\n", root, auto_learning_store=st, scope="operational")
            self.assertNotIn(f"op_1_{rnd}", ag3)
            self.assertFalse(sql_shard.exists())

    def test_r1_model_reflect_session_title_and_full_applicability_roundtrip(self) -> None:
        from runtime.auto_learning import AutoLearningStore
        from runtime.knowledge_sync import merge_managed_agents_md

        rnd = uuid.uuid4().hex[:8]
        title_txt = f"PgBouncer pool saturation check {rnd}"
        long_cue = f"Investigate PgBouncer waiting clients and max_client_conn saturation before restarting service {rnd} with full trace"
        conds = [f"PgBouncer-{rnd}", f"PostgreSQL-16-{rnd}", f"Ubuntu-22-{rnd}", f"Cond4-{rnd}", f"Cond5-{rnd}"]
        msgs = [
            {"id": f"u_{rnd}", "info": {"id": f"u_{rnd}", "role": "user"}, "role": "user", "parts": [{"type": "text", "text": "Check pool"}]},
            {"id": f"a_{rnd}", "info": {"id": f"a_{rnd}", "role": "assistant", "time": {"completed": 1}, "finish": "stop"}, "role": "assistant", "parts": [{"type": "tool", "tool": "ssh_read", "state": {"status": "completed", "output": f"cl_waiting=42_{rnd}"}}, {"type": "text", "text": "Checked pool"}]},
        ]

        def mock_caller(m, max_tokens=None):
            sys_t = m[0]["content"]
            if "Knowledge Verification Auditor" in sys_t:
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "Direct tool output observed",
                        "verified_claims": [f"cl_waiting=42_{rnd}"],
                        "claim_verdicts": [{"claim_id": "C1", "statement": f"cl_waiting=42_{rnd}", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": f"a_{rnd}", "part_id": "0", "quote": f"cl_waiting=42_{rnd}"}]}],
                        "hypotheses_or_recommendations": [],
                        "unresolved_factual_claims": [],
                    }),
                    "finish_reason": "stop",
                    "request_id": f"req_r1_v_{rnd}",
                }
            return {
                "content": json.dumps({
                    "should_learn": True,
                    "category": "operational_experience",
                    "title": title_txt,
                    "cue": long_cue,
                    "applicability_conditions": conds,
                    "generalized_lesson": f"Always inspect SHOW POOLS cl_waiting before restarting PgBouncer {rnd}.",
                    "claims": [{"claim_id": "C1", "statement": f"cl_waiting=42_{rnd}", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": f"a_{rnd}", "part_id": "0", "quote": f"cl_waiting=42_{rnd}"}]}],
                    "evidence_citations": [{"msg_id": f"a_{rnd}", "claim": f"cl_waiting=42_{rnd}", "verified_by_output": True}],
                    "semantic_relation": "unique",
                    "target_id": None,
                }),
                "finish_reason": "stop",
                "request_id": f"req_r1_{rnd}",
            }

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            st = AutoLearningStore(root, model_caller=mock_caller, auto_admit=True)
            res = st.record_from_session(
                f"ses_r1_{rnd}",
                msgs,
                provenance_scope="operational",
            )
            self.assertTrue(res.get("ok"), res)
            cand = res.get("candidate") or {}
            self.assertEqual(cand.get("session_title"), title_txt)
            self.assertEqual(cand.get("admission_status"), "ADMITTED")

            ag = merge_managed_agents_md("# Owner\n", root, auto_learning_store=st, scope="operational")
            self.assertIn(title_txt, ag)
            self.assertNotIn(long_cue, ag)
            shard_txt = (root / "harness_library" / "aiops" / "catalog_shards" / "operational_experience.md").read_text(encoding="utf-8")
            for c_item in conds:
                self.assertIn(c_item, shard_txt)

    def test_r2_dry_run_purity_owner_notes_preservation_rollback_and_zero_entry_cleanup(self) -> None:
        from runtime.auto_learning import AutoLearningStore, _sha256_bytes
        from runtime.knowledge_sync import materialize_knowledge

        rnd = uuid.uuid4().hex[:8]
        src_root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            base = Path(td)
            target_data = base / "data"
            target_ws = target_data / "workspace" / "portal_live"
            target_ws.mkdir(parents=True, exist_ok=True)
            (target_ws / "AGENTS.md").write_text("# Owner Header\n", encoding="utf-8")
            scratch_dir = target_ws / "scratch"
            scratch_dir.mkdir(parents=True, exist_ok=True)
            scratch_py = scratch_dir / f"check_{rnd}.py"
            scratch_py.write_text("# Unverified helper\n", encoding="utf-8")

            lib_dir = target_data / "harness_library" / "aiops"
            shards_dir = lib_dir / "catalog_shards"
            shards_dir.mkdir(parents=True, exist_ok=True)
            owner_notes = shards_dir / "owner_notes.md"
            owner_bytes = f"# Owner Custom Notes {rnd}\nDo not delete.\n".encode("utf-8")
            owner_notes.write_bytes(owner_bytes)

            st = AutoLearningStore(target_data, auto_admit=True)
            db = st._load()
            exp_dir = lib_dir / "harnesses" / f"op_r2_{rnd}"
            exp_dir.mkdir(parents=True, exist_ok=True)
            exp_f = exp_dir / "EXPERIENCE.md"
            exp_f.write_text("# Exp R2\n", encoding="utf-8")
            db["candidates"][f"op_r2_{rnd}"] = {
                "candidate_id": f"op_r2_{rnd}",
                "category": "sql",
                "title": f"SQL R2 title {rnd}",
                "cue": f"SQL R2 cue {rnd}",
                "applicability_conditions": ["PostgreSQL"],
                "admission_status": "ADMITTED",
                "stale_flag": False,
                "provenance_scope": "operational",
                "admitted_path": str(exp_f),
                "verified_artifact_sha256": _sha256_bytes(exp_f.read_bytes()),
            }
            st._save(db)
            (lib_dir / "INDEX.md").write_text(
                f"## `harnesses/op_r2_{rnd}/`\n- harness: `harnesses/op_r2_{rnd}/EXPERIENCE.md` — sql v1\n- cue: SQL R2 cue {rnd}\n",
                encoding="utf-8",
            )

            # 1) dry_run=True MUST make zero filesystem mutations in catalog_shards/
            plan = materialize_knowledge(repo_root=src_root, target_data_dir=target_data, target_workspace=target_ws, dry_run=True)
            self.assertTrue(plan["ok"])
            self.assertEqual(sorted(p.name for p in shards_dir.iterdir()), ["owner_notes.md"])
            self.assertEqual(owner_notes.read_bytes(), owner_bytes)

            # 2) Real apply writes owned shards + preserves owner_notes.md
            res1 = materialize_knowledge(repo_root=src_root, target_data_dir=target_data, target_workspace=target_ws, dry_run=False)
            self.assertTrue(res1["ok"])
            sql_shard = shards_dir / "sql.md"
            unv_shard = shards_dir / "scratch_unverified.md"
            self.assertTrue(sql_shard.is_file())
            self.assertTrue(unv_shard.is_file())
            self.assertEqual(owner_notes.read_bytes(), owner_bytes)

            # 3) Mark all entries stale & empty scratch; test rollback restores shards, then real run cleans both owned shards while keeping owner_notes.md
            db2 = st._load()
            db2["candidates"][f"op_r2_{rnd}"]["stale_flag"] = True
            st._save(db2)
            scratch_py.unlink()

            res_fail = materialize_knowledge(
                repo_root=src_root,
                target_data_dir=target_data,
                target_workspace=target_ws,
                dry_run=False,
                _inject_failure_after_ltm=True,
            )
            self.assertFalse(res_fail["ok"])
            self.assertTrue(res_fail["rolled_back"])
            self.assertTrue(sql_shard.is_file())
            self.assertTrue(unv_shard.is_file())
            self.assertEqual(owner_notes.read_bytes(), owner_bytes)

            res2 = materialize_knowledge(repo_root=src_root, target_data_dir=target_data, target_workspace=target_ws, dry_run=False)
            self.assertTrue(res2["ok"])
            self.assertFalse(sql_shard.exists())
            self.assertFalse(unv_shard.exists())
            self.assertTrue(owner_notes.is_file())
            self.assertEqual(owner_notes.read_bytes(), owner_bytes)

    def test_r2_same_name_unowned_collision_premarker_eval_noop_and_inline_limit(self) -> None:
        from runtime.auto_learning import AutoLearningStore, _sha256_bytes
        from runtime.knowledge_sync import (
            _apply_shard_plan,
            materialize_knowledge,
            merge_managed_agents_md,
            plan_managed_agents_and_shards,
        )

        rnd = uuid.uuid4().hex[:8]
        src_root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            base = Path(td)
            target_data = base / "data"
            target_ws = target_data / "workspace" / "portal_live"
            target_ws.mkdir(parents=True, exist_ok=True)
            (target_ws / "AGENTS.md").write_text("# Owner Header\n", encoding="utf-8")
            scratch_dir = target_ws / "scratch"
            scratch_dir.mkdir(parents=True, exist_ok=True)
            (scratch_dir / f"helper_{rnd}.py").write_text("# Unverified helper\n", encoding="utf-8")

            lib_dir = target_data / "harness_library" / "aiops"
            shards_dir = lib_dir / "catalog_shards"
            shards_dir.mkdir(parents=True, exist_ok=True)

            # Same-name unowned files (no marker, not in manifest)
            unowned_sql = shards_dir / "sql.md"
            unowned_sql_bytes = f"# User SQL Notes {rnd}\nDo NOT overwrite.\n".encode("utf-8")
            unowned_sql.write_bytes(unowned_sql_bytes)

            unowned_unv = shards_dir / "scratch_unverified.md"
            unowned_unv_bytes = f"# User Scratch Notes {rnd}\nKeep intact.\n".encode("utf-8")
            unowned_unv.write_bytes(unowned_unv_bytes)

            # Pre-marker generated shard matching exact legacy format -> safely migrated/cleaned
            premarker_infra = shards_dir / "infra.md"
            premarker_infra.write_text(
                "# Experience Catalog Shard — infra\n\n"
                "- `old_1` (`/tmp/old_1/EXPERIENCE.md`, sha256=0123456789ab): old cue\n",
                encoding="utf-8",
            )

            st = AutoLearningStore(target_data, auto_admit=True)
            db = st._load()
            idx_lines: list[str] = []
            for i in range(12):
                cid = f"op_sql_{i:02d}_{rnd}"
                exp_dir = lib_dir / "harnesses" / cid
                exp_dir.mkdir(parents=True, exist_ok=True)
                exp_f = exp_dir / "EXPERIENCE.md"
                exp_f.write_text(f"# Exp {i}\n", encoding="utf-8")
                db["candidates"][cid] = {
                    "candidate_id": cid,
                    "category": "sql",
                    "title": f"SQL Title {i} {rnd}",
                    "cue": f"SQL Cue {i} {rnd}",
                    "applicability_conditions": ["PostgreSQL"],
                    "admission_status": "ADMITTED",
                    "stale_flag": False,
                    "provenance_scope": "operational",
                    "admitted_path": str(exp_f),
                    "verified_artifact_sha256": _sha256_bytes(exp_f.read_bytes()),
                }
                idx_lines.append(f"## `harnesses/{cid}/`\n- harness: `harnesses/{cid}/EXPERIENCE.md` — sql v1\n- cue: SQL Cue {i} {rnd}\n")
            st._save(db)
            (lib_dir / "INDEX.md").write_text("\n".join(idx_lines), encoding="utf-8")

            # 1) merge_managed_agents_md: preserves same-name unowned sql.md & scratch_unverified.md, routes to k3_managed_* and restores inline_limit=10
            ag = merge_managed_agents_md("# Owner\n", target_data, auto_learning_store=st, scope="operational")
            self.assertIn("(hiển thị 10/12):", ag)
            self.assertEqual(unowned_sql.read_bytes(), unowned_sql_bytes)
            self.assertEqual(unowned_unv.read_bytes(), unowned_unv_bytes)
            managed_sql = shards_dir / "k3_managed_sql.md"
            managed_unv = shards_dir / "k3_managed_scratch_unverified.md"
            self.assertTrue(managed_sql.is_file())
            self.assertTrue(managed_unv.is_file())
            self.assertIn("k3_managed_sql.md", ag)
            self.assertIn("k3_managed_scratch_unverified.md", ag)
            # Pre-marker generated infra.md had 0 active infra entries -> cleaned up
            self.assertFalse(premarker_infra.exists())

            # 2) Invalid / missing evaluation_scope MUST NOT mutate operational manifest or shards
            manifest_file = shards_dir / ".managed_shards.json"
            manifest_before = manifest_file.read_bytes()
            merge_managed_agents_md("# Eval\n", target_data, auto_learning_store=st, scope="evaluation", evaluation_scope=None)
            merge_managed_agents_md("# Eval\n", target_data, auto_learning_store=st, scope="evaluation", evaluation_scope="../bad")
            self.assertEqual(manifest_file.read_bytes(), manifest_before)
            self.assertTrue(managed_sql.is_file())

            # 3) materialize_knowledge dry_run=True + rollback + real apply all preserve same-name unowned files
            plan = materialize_knowledge(repo_root=src_root, target_data_dir=target_data, target_workspace=target_ws, dry_run=True)
            self.assertTrue(plan["ok"])
            self.assertEqual(unowned_sql.read_bytes(), unowned_sql_bytes)

            res_fail = materialize_knowledge(
                repo_root=src_root,
                target_data_dir=target_data,
                target_workspace=target_ws,
                dry_run=False,
                _inject_failure_after_ltm=True,
            )
            self.assertFalse(res_fail["ok"])
            self.assertTrue(res_fail["rolled_back"])
            self.assertEqual(unowned_sql.read_bytes(), unowned_sql_bytes)
            self.assertTrue(managed_sql.is_file())

            res_ok = materialize_knowledge(repo_root=src_root, target_data_dir=target_data, target_workspace=target_ws, dry_run=False)
            self.assertTrue(res_ok["ok"])
            self.assertEqual(unowned_sql.read_bytes(), unowned_sql_bytes)
            self.assertEqual(unowned_unv.read_bytes(), unowned_unv_bytes)
            self.assertTrue(managed_sql.is_file())

            # 4) Concurrent conflict check at apply time fails closed
            _, s_plan = plan_managed_agents_and_shards("# Owner\n", target_data, auto_learning_store=st, scope="operational")
            managed_sql.write_text("# Concurrent tampering\n", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                _apply_shard_plan(s_plan)


if __name__ == "__main__":
    unittest.main()
