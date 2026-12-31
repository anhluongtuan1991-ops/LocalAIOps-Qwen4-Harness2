import hashlib
import json
import tempfile
import unittest
import uuid
from pathlib import Path


def _make_multi_chunk_trace(n_msgs: int = 8, payload_chars: int = 600) -> list[dict]:
    msgs: list[dict] = []
    for i in range(n_msgs):
        role = "user" if i % 2 == 0 else "assistant"
        info = {"id": f"m_{i:02d}", "role": role}
        if role == "assistant" and i == n_msgs - 1:
            info["time"] = {"completed": 1}
            info["finish"] = "stop"
        parts = [{"type": "text", "text": f"msg_{i}_" + ("x" * payload_chars)}]
        if role == "assistant":
            parts.insert(
                0,
                {
                    "id": f"p_{i:02d}",
                    "type": "tool",
                    "tool": "db_read",
                    "state": {
                        "status": "completed",
                        "callID": f"call_{i:02d}",
                        "input": {"endpoint_id": "ep_1", "sql": f"SELECT {i}"},
                        "output": f"ok_{i}_" + ("y" * payload_chars),
                    },
                },
            )
        msgs.append({"id": f"m_{i:02d}", "info": info, "role": role, "parts": parts})
    return msgs


class TestV5CoreCycleClosure(unittest.TestCase):
    def test_p0_correction_feedback_checkpoint_and_split_persistence(self) -> None:
        from runtime.auto_learning import (
            StrataCallTimeoutError,
            WatcherYieldRequested,
            model_reflect_session,
        )

        rnd = uuid.uuid4().hex[:8]
        msgs = _make_multi_chunk_trace(n_msgs=8, payload_chars=700)
        seen_inputs: list[tuple[str, str]] = []
        clock = [0.0]

        def should_yield() -> bool:
            return clock[0] >= 300.0

        def fake_caller(m, max_tokens=None):
            sys_t = m[0]["content"]
            usr_t = m[1]["content"]
            in_sha = hashlib.sha256(usr_t.encode("utf-8")).hexdigest()[:12]
            seen_inputs.append((sys_t[:40], in_sha))
            clock[0] += 301.0
            if "trace_chunk" in usr_t and len(usr_t) > 3200:
                raise StrataCallTimeoutError("simulated_chunk_timeout")
            if "existing_catalog" in usr_t or "should_learn" in sys_t:
                return {
                    "content": json.dumps({
                        "should_learn": True,
                        "category": "operational_experience",
                        "title": f"Title {rnd}",
                        "cue": f"Cue {rnd}",
                        "applicability_conditions": ["PostgreSQL"],
                        "generalized_lesson": f"Lesson {rnd}",
                        "claims": [{"claim_id": "C1", "statement": "ok_1", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
"evidence_citations": [{"msg_id": "m_01", "claim": "ok_1", "verified_by_output": True}],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }),
                    "finish_reason": "stop",
                    "request_id": f"req_f_{rnd}",
                }
            return {
                "content": json.dumps({"chunk_findings": [f"finding_{in_sha}"], "cited_msg_ids": ["m_01"]}),
                "finish_reason": "stop",
                "request_id": f"req_c_{rnd}",
            }

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            ckpt = Path(td) / "repair.json"
            fb = {"verification_reason": "Unsupported claim", "unsupported_claims": ["bad claim"]}
            # Run up to 12 yield cycles; must progress through split + chunks and finish (NOT loop on same hash!)
            res = None
            for _ in range(12):
                clock[0] = 0.0
                try:
                    res = model_reflect_session(
                        f"ses_{rnd}",
                        msgs,
                        correction_feedback=fb,
                        max_chunk_chars=2400,
                        model_caller=fake_caller,
                        should_yield=should_yield,
                        checkpoint_path=ckpt,
                    )
                    break
                except WatcherYieldRequested:
                    continue
            self.assertIsNotNone(res, f"Did not complete after 12 cycles; seen_inputs={seen_inputs}")
            self.assertTrue(res.get("eligible"), res)
            # Must NOT repeat the same timed-out oversized chunk hash across cycles!
            hashes = [h for _, h in seen_inputs]
            self.assertEqual(len(hashes), len(set(hashes)), f"Repeated identical input hash across cycles: {hashes}")

    def test_p0_stage_ctx_sha_reflects_stale_flag_and_candidate_id(self) -> None:
        from runtime.auto_learning import _compute_effective_catalog_sha

        cands = [
            {
                "candidate_id": "auto_1",
                "category": "sql",
                "session_title": "T1",
                "cue": "Cue 1",
                "applicability_conditions": ["PostgreSQL"],
                "generalized_lesson": "Lesson 1",
                "admission_status": "ADMITTED",
                "stale_flag": False,
                "verified_artifact_sha256": "abc123",
            }
        ]
        sha_active = _compute_effective_catalog_sha(cands)
        cands[0]["stale_flag"] = True
        sha_stale = _compute_effective_catalog_sha(cands)
        self.assertNotEqual(sha_active, sha_stale)

    def test_p0_scheduler_prescan_does_not_age_unrun_or_bypass_assessment(self) -> None:
        import runtime.web_server as ws

        sess_meta: dict = {}
        now_ts = 1000.0
        msgs = _make_multi_chunk_trace(n_msgs=2, payload_chars=20)
        pending = [("ses_a", "Title A", msgs, "sha_a", "reflection", "/tmp", "operational:")]
        # 2 prescans without any dispatch must keep ses_a fresh (not aged just from prescans!)
        _, fresh1, aged1 = ws._build_fair_watcher_schedule(pending, sess_meta, now_ts)
        _, fresh2, aged2 = ws._build_fair_watcher_schedule(pending, sess_meta, now_ts + 5.0)
        self.assertEqual((fresh1, aged1), (1, 0))
        self.assertEqual((fresh2, aged2), (1, 0))

    def test_p0_durable_admission_and_per_candidate_registry_error(self) -> None:
        from runtime.auto_learning import AutoLearningStore

        rnd = uuid.uuid4().hex[:8]
        msgs = _make_multi_chunk_trace(n_msgs=2, payload_chars=30)

        def ok_caller(m, max_tokens=None):
            sys_t = m[0]["content"]
            if "Knowledge Verification Auditor" in sys_t:
                if "inspecting a chunk" in sys_t:
                    return {"content": json.dumps({"chunk_observations": ["obs1"]}), "finish_reason": "stop", "request_id": f"vc_{rnd}"}
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "Verified",
                        "verified_claims": ["ok_1"],
"claim_verdicts": [{"claim_id": "C1", "statement": "ok_1", "status": "supported", "reason": "Verified", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
                        "hypotheses_or_recommendations": [],
                        "unresolved_factual_claims": [],
                    }),
                    "finish_reason": "stop",
                    "request_id": f"v_{rnd}",
                }
            return {
                "content": json.dumps({
                    "should_learn": True,
                    "category": "operational_experience",
                    "title": f"Title {rnd}",
                    "cue": f"Cue {rnd}",
                    "applicability_conditions": ["PostgreSQL"],
                    "generalized_lesson": f"Lesson {rnd}",
                    "claims": [{"claim_id": "C1", "statement": "ok_1", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
"evidence_citations": [{"msg_id": "m_01", "claim": "ok_1", "verified_by_output": True}],
                    "semantic_relation": "unique",
                    "target_id": None,
                }),
                "finish_reason": "stop",
                "request_id": f"r_{rnd}",
            }

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            (root / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
            (root / "workspace" / "portal_live" / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")
            st = AutoLearningStore(root, model_caller=ok_caller, auto_admit=True)
            # Simulate crash inside review_candidate on first attempt
            orig_review = st.review_candidate

            def crash_once(*args, **kwargs):
                raise RuntimeError("simulated_crash_before_admit")

            st.review_candidate = crash_once  # type: ignore[method-assign]
            with self.assertRaises(RuntimeError):
                st.record_from_session(f"ses_crash_{rnd}", msgs, provenance_scope="operational")

            # Pending stage MUST already be durably recorded as 'admission' even on hard crash!
            self.assertEqual(st.pending_post_reflection_stage(f"ses_crash_{rnd}", msgs), "admission")
            st.review_candidate = orig_review  # type: ignore[method-assign]
            resumed = st.resume_pending_stage(f"ses_crash_{rnd}")
            self.assertTrue(resumed.get("ok"), resumed)
            self.assertEqual(resumed.get("outcome"), "admitted")
            self.assertIsNone(st.pending_post_reflection_stage(f"ses_crash_{rnd}", msgs))

            # Per-candidate registry_sync_error isolation: Session A error must NOT leak to Session B
            st.last_registry_sync_error = "stale_error_from_session_A"
            res_b = st.record_from_session(f"ses_clean_{rnd}", msgs, provenance_scope="operational")
            self.assertTrue(res_b.get("ok"), res_b)
            self.assertEqual(res_b.get("outcome"), "admitted")
            self.assertIsNone(res_b.get("registry_sync_error"))

    def test_p0_28_tool_parts_yield_json_repair_and_assessment_scheduler(self) -> None:
        from runtime.auto_learning import AutoLearningStore, WatcherYieldRequested

        rnd = uuid.uuid4().hex[:8]
        msgs = _make_multi_chunk_trace(n_msgs=56, payload_chars=220)  # 28 tool parts
        tool_count = sum(1 for m in msgs for p in m["parts"] if p["type"] == "tool")
        self.assertEqual(tool_count, 28)

        clock = [0.0]
        bad_json_once = [True]

        def should_yield() -> bool:
            return clock[0] >= 300.0

        def fake_caller(m, max_tokens=None):
            sys_t = m[0]["content"]
            usr_t = m[1]["content"]
            clock[0] += 301.0
            if "Knowledge Verification Auditor" in sys_t:
                if "inspecting a chunk" in sys_t:
                    return {"content": json.dumps({"chunk_observations": ["obs1"]}), "finish_reason": "stop", "request_id": f"vc_{rnd}"}
                if "chunk_observations" in sys_t:
                    return {"content": json.dumps({"chunk_observations": ["obs_ok"]}), "finish_reason": "stop", "request_id": f"vc_{rnd}"}
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "Verified across 28 tools",
                        "verified_claims": ["ok_1"],
"claim_verdicts": [{"claim_id": "C1", "statement": "ok_1", "status": "supported", "reason": "Verified", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
                        "hypotheses_or_recommendations": [],
                        "unresolved_factual_claims": [],
                    }),
                    "finish_reason": "stop",
                    "request_id": f"vf_{rnd}",
                }
            if "Format/repair" in sys_t or "Repair the malformed JSON" in sys_t:
                return {
                    "content": json.dumps({
                        "should_learn": True,
                        "category": "operational_experience",
                        "title": f"Title28 {rnd}",
                        "cue": f"Cue28 {rnd}",
                        "applicability_conditions": ["PostgreSQL"],
                        "generalized_lesson": f"Lesson28 {rnd}",
                        "claims": [{"claim_id": "C1", "statement": "ok_1", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
"evidence_citations": [{"msg_id": "m_01", "claim": "ok_1", "verified_by_output": True}],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }),
                    "finish_reason": "stop",
                    "request_id": f"rep_{rnd}",
                }
            if "existing_catalog" in usr_t or "should_learn" in sys_t:
                if bad_json_once[0]:
                    bad_json_once[0] = False
                    return {"content": "{not valid json", "finish_reason": "stop", "request_id": f"bad_{rnd}"}
                return {
                    "content": json.dumps({
                        "should_learn": True,
                        "category": "operational_experience",
                        "title": f"Title28 {rnd}",
                        "cue": f"Cue28 {rnd}",
                        "applicability_conditions": ["PostgreSQL"],
                        "generalized_lesson": f"Lesson28 {rnd}",
                        "claims": [{"claim_id": "C1", "statement": "ok_1", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
"evidence_citations": [{"msg_id": "m_01", "claim": "ok_1", "verified_by_output": True}],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }),
                    "finish_reason": "stop",
                    "request_id": f"rf_{rnd}",
                }
            return {"content": json.dumps({"chunk_findings": [f"f_{rnd}"], "cited_msg_ids": ["m_01"]}), "finish_reason": "stop", "request_id": f"rc_{rnd}"}

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            (root / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
            (root / "workspace" / "portal_live" / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")
            st = AutoLearningStore(root, max_chunk_chars=5000, model_caller=fake_caller, auto_admit=True)
            res = None
            cycles = 0
            for _ in range(30):
                cycles += 1
                clock[0] = 0.0
                res = st.record_from_session(f"ses_28_{rnd}", msgs, provenance_scope="operational", should_yield=should_yield)
                if res.get("outcome") != "yielded_to_chat":
                    break
            self.assertIsNotNone(res)
            self.assertTrue(res.get("ok"), res)
            self.assertEqual(res.get("outcome"), "admitted")
            self.assertGreater(cycles, 2)
            cov = (res.get("candidate") or {}).get("evidence_coverage") or {}
            self.assertTrue(cov.get("full_coverage"), cov)

    def test_p1_cas_snapshot_restore_invalidates_cached_assessment_and_scope_isolation(self) -> None:
        from runtime.auto_learning import AutoLearningStore, _sha256_bytes
        import runtime.web_server as ws

        rnd = uuid.uuid4().hex[:8]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            exp_file = root / "harness_library" / "aiops" / "eval_harnesses" / f"ev_{rnd}" / f"cand_{rnd}" / "EXPERIENCE.md"
            exp_file.parent.mkdir(parents=True, exist_ok=True)
            exp_txt = f"# Lesson {rnd}\nUse pg_is_in_recovery()\n"
            exp_file.write_text(exp_txt, encoding="utf-8")

            msgs = [
                {"id": "m1", "info": {"id": "m1", "role": "user"}, "role": "user", "parts": [{"type": "text", "text": "Check PG"}]},
                {
                    "id": "m2",
                    "info": {"id": "m2", "role": "assistant", "time": {"completed": 1}, "finish": "stop"},
                    "role": "assistant",
                    "parts": [
                        {
                            "id": "p_read",
                            "type": "tool",
                            "tool": "read",
                            "state": {
                                "status": "completed",
                                "callID": f"call_r_{rnd}",
                                "input": {"filePath": str(exp_file)},
                                "output": exp_txt,
                            },
                        },
                        {"id": "p_txt", "type": "text", "text": "Checked with pg_is_in_recovery()."},
                    ],
                },
            ]

            calls = [0]

            def app_caller(m, max_tokens=None):
                calls[0] += 1
                return {
                    "content": json.dumps({
                        "application_status": "APPLIED",
                        "demonstrated_benefit": True,
                        "assessment_reason": "Used lesson",
                        "cited_evidence": [{"msg_id": "m2", "part_id": "p_read", "tool": "read", "explanation": "Read exp"}],
                    }),
                    "finish_reason": "stop",
                    "request_id": f"app_{calls[0]}",
                }

            st = AutoLearningStore(root, model_caller=app_caller)
            # 1) Without read snapshot -> needs_assessment True, runs assessment
            self.assertTrue(st.needs_assessment(f"ses_app_{rnd}", msgs))
            r1 = st.assess_session_retrievals(f"ses_app_{rnd}", msgs)
            self.assertEqual(len(r1), 1)
            self.assertEqual(calls[0], 1)
            # 2) Same state -> cached, needs_assessment False
            self.assertFalse(st.needs_assessment(f"ses_app_{rnd}", msgs))
            st.assess_session_retrievals(f"ses_app_{rnd}", msgs)
            self.assertEqual(calls[0], 1)
            # 3) Modify file on disk -> current_disk_sha256 changes -> invalidates cached verdict!
            exp_file.write_text(exp_txt + "\n# modified\n", encoding="utf-8")
            self.assertTrue(st.needs_assessment(f"ses_app_{rnd}", msgs))
            r2 = st.assess_session_retrievals(f"ses_app_{rnd}", msgs)
            self.assertEqual(calls[0], 2)
            self.assertNotEqual(r2[0].get("current_disk_sha256"), r1[0].get("current_disk_sha256"))

            # 4) Validate evaluation_scope resolution fails closed on unknown/invalid
            self.assertEqual(ws._resolve_session_scope({}, "missing_sid"), ("unknown", None))

    def test_r1_invocation_level_resume_after_persistent_malformed_json_and_yield(self) -> None:
        from runtime.auto_learning import WatcherYieldRequested, model_reflect_session

        rnd = uuid.uuid4().hex[:8]
        msgs = _make_multi_chunk_trace(n_msgs=2, payload_chars=40)
        clock = [0.0]
        calls: list[tuple[str, str]] = []

        def should_yield() -> bool:
            return clock[0] >= 300.0

        def deterministic_caller(m, max_tokens=None):
            sys_t = m[0]["content"]
            usr_t = m[1]["content"]
            h = hashlib.sha256(usr_t.encode("utf-8")).hexdigest()[:12]
            is_repair = ("Repair" in sys_t or "Format/repair" in sys_t)
            calls.append(("repair" if is_repair else "original", h))
            clock[0] += 301.0
            if is_repair:
                return {
                    "content": json.dumps({
                        "should_learn": True,
                        "category": "operational_experience",
                        "title": f"Repaired {rnd}",
                        "cue": f"Cue {rnd}",
                        "applicability_conditions": ["PostgreSQL"],
                        "generalized_lesson": f"Lesson {rnd}",
                        "claims": [{"claim_id": "C1", "statement": "ok_1", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
"evidence_citations": [{"msg_id": "m_01", "claim": "ok_1", "verified_by_output": True}],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }),
                    "finish_reason": "stop",
                    "request_id": f"rep_{rnd}",
                }
            # Original ALWAYS returns malformed JSON (never flips to valid on retry!)
            return {"content": "{broken_json", "finish_reason": "stop", "request_id": f"orig_{rnd}"}

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            ckpt = Path(td) / "inv_ckpt.json"
            res = None
            for _ in range(4):
                clock[0] = 0.0
                try:
                    res = model_reflect_session(
                        f"ses_r1_{rnd}",
                        msgs,
                        model_caller=deterministic_caller,
                        should_yield=should_yield,
                        checkpoint_path=ckpt,
                    )
                    break
                except WatcherYieldRequested:
                    continue
            self.assertIsNotNone(res, f"Stuck in loop without invoking repair: calls={calls}")
            self.assertTrue(res.get("eligible"), res)
            orig_calls = [c for c in calls if c[0] == "original"]
            rep_calls = [c for c in calls if c[0] == "repair"]
            self.assertEqual(len(orig_calls), 1, f"Original called more than once across yield: {calls}")
            self.assertEqual(len(rep_calls), 1, f"Repair not invoked on resume: {calls}")

    def test_r2_consolidation_rejects_non_shrinking_output(self) -> None:
        from runtime.auto_learning import _consolidate_list_via_model

        def bloated_caller(m, max_tokens=None):
            return {"content": json.dumps({"summary_items": ["x" * 250]}), "finish_reason": "stop"}

        res = _consolidate_list_via_model(bloated_caller, label="prior_chunk_findings", items=["a", "b"], stage_prefix="test_noshrink")
        self.assertIsNone(res, "Consolidation MUST return None when output is not smaller than input")

    def test_r3_pointer_refresh_failure_keeps_registry_sync_pending_and_eval_resumes(self) -> None:
        from runtime.auto_learning import AutoLearningStore
        import runtime.knowledge_sync as ks

        rnd = uuid.uuid4().hex[:8]
        msgs = _make_multi_chunk_trace(n_msgs=2, payload_chars=30)

        def ok_caller(m, max_tokens=None):
            sys_t = m[0]["content"]
            if "Knowledge Verification Auditor" in sys_t:
                if "inspecting a chunk" in sys_t:
                    return {"content": json.dumps({"chunk_observations": ["obs1"]}), "finish_reason": "stop", "request_id": f"vc_{rnd}"}
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "OK",
                        "verified_claims": ["ok_1"],
"claim_verdicts": [{"claim_id": "C1", "statement": "ok_1", "status": "supported", "reason": "Verified", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
                        "hypotheses_or_recommendations": [],
                        "unresolved_factual_claims": [],
                    }),
                    "finish_reason": "stop",
                    "request_id": f"v_{rnd}",
                }
            return {
                "content": json.dumps({
                    "should_learn": True,
                    "category": "operational_experience",
                    "title": f"R3 Title {rnd}",
                    "cue": f"R3 Cue {rnd}",
                    "applicability_conditions": ["PostgreSQL"],
                    "generalized_lesson": f"R3 Lesson {rnd}",
                    "claims": [{"claim_id": "C1", "statement": "ok_1", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
"evidence_citations": [{"msg_id": "m_01", "claim": "ok_1", "verified_by_output": True}],
                    "semantic_relation": "unique",
                    "target_id": None,
                }),
                "finish_reason": "stop",
                "request_id": f"r_{rnd}",
            }

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            eval_ws = root / "workspace" / "eval_scopes" / f"ev_r3_{rnd}"
            eval_ws.mkdir(parents=True, exist_ok=True)
            (eval_ws / "AGENTS.md").write_text("# Eval\n", encoding="utf-8")
            st = AutoLearningStore(root, model_caller=ok_caller, auto_admit=True)
            orig_refresh = ks.refresh_portal_agents_pointers

            def fail_refresh(*args, **kwargs):
                return {"ok": False, "error": "simulated_pointer_refresh_failure"}

            ks.refresh_portal_agents_pointers = fail_refresh  # type: ignore[assignment]
            try:
                res = st.record_from_session(
                    f"ses_r3_{rnd}",
                    msgs,
                    provenance_scope="evaluation",
                    evaluation_scope=f"ev_r3_{rnd}",
                )
            finally:
                ks.refresh_portal_agents_pointers = orig_refresh  # type: ignore[assignment]

            self.assertFalse(res.get("ok"), f"Must not report ok=True when pointer refresh fails: {res}")
            self.assertTrue(res.get("registry_sync_pending"))
            self.assertEqual(st.pending_post_reflection_stage(f"ses_r3_{rnd}", msgs), "registry_sync")

            resumed = st.resume_pending_stage(f"ses_r3_{rnd}")
            self.assertTrue(resumed.get("ok"), resumed)
            self.assertIsNone(st.pending_post_reflection_stage(f"ses_r3_{rnd}", msgs))
            self.assertIn(f"R3 Title {rnd}", (eval_ws / "AGENTS.md").read_text(encoding="utf-8"))

    def test_r4_get_collector_does_not_return_stale_applied_when_disk_or_cas_changes(self) -> None:
        from http.server import BaseHTTPRequestHandler, HTTPServer
        import threading
        from runtime.auto_learning import AutoLearningStore, collect_opencode_retrieval_evidence

        rnd = uuid.uuid4().hex[:8]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            exp_file = root / "harness_library" / "aiops" / "harnesses" / f"c_{rnd}" / "EXPERIENCE.md"
            exp_file.parent.mkdir(parents=True, exist_ok=True)
            exp_txt = f"# Lesson {rnd}\nOriginal\n"
            exp_file.write_text(exp_txt, encoding="utf-8")

            msgs = [
                {"id": "m1", "info": {"id": "m1", "role": "user"}, "role": "user", "parts": [{"type": "text", "text": "Check"}]},
                {
                    "id": "m2",
                    "info": {"id": "m2", "role": "assistant", "time": {"completed": 1}, "finish": "stop"},
                    "role": "assistant",
                    "parts": [
                        {"id": "p_r", "type": "tool", "tool": "read", "state": {"status": "completed", "callID": f"c_{rnd}", "input": {"filePath": str(exp_file)}, "output": exp_txt}},
                        {"id": "p_t", "type": "text", "text": "Done"},
                    ],
                },
            ]

            def app_caller(m, max_tokens=None):
                return {
                    "content": json.dumps({
                        "application_status": "APPLIED",
                        "demonstrated_benefit": True,
                        "assessment_reason": "Used",
                        "cited_evidence": [{"msg_id": "m2", "part_id": "p_t", "tool": "none", "explanation": "Applied in answer"}],
                    }),
                    "finish_reason": "stop",
                    "request_id": f"a_{rnd}",
                }

            st = AutoLearningStore(root, model_caller=app_caller)
            st.assess_session_retrievals(f"ses_r4_{rnd}", msgs)

            class FakeOC(BaseHTTPRequestHandler):
                def log_message(self, *args):
                    pass

                def do_GET(self):
                    if self.path.startswith("/session?"):
                        body = json.dumps([{"id": f"ses_r4_{rnd}", "title": "t"}]).encode()
                    else:
                        body = json.dumps(msgs).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

            srv = HTTPServer(("127.0.0.1", 0), FakeOC)
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                oc_url = f"http://127.0.0.1:{srv.server_address[1]}"
                ev1 = collect_opencode_retrieval_evidence(oc_url, str(root), store=st)
                self.assertEqual(ev1[0]["application_status"], "APPLIED")

                # Mutate disk file -> GET collector MUST NOT return stale APPLIED!
                exp_file.write_text(exp_txt + "\nChanged\n", encoding="utf-8")
                ev2 = collect_opencode_retrieval_evidence(oc_url, str(root), store=st)
                self.assertEqual(ev2[0]["application_status"], "UNKNOWN", f"Stale APPLIED returned on GET: {ev2[0]}")
                self.assertEqual((ev2[0].get("historical_assessment") or {}).get("application_status"), "APPLIED")
            finally:
                srv.shutdown()
                srv.server_close()

    def test_a_verifier_and_assessment_invocation_resume_and_consolidation_slices(self) -> None:
        from runtime.auto_learning import (
            WatcherYieldRequested,
            assess_knowledge_application,
            model_verify_knowledge,
        )

        rnd = uuid.uuid4().hex[:8]
        msgs = _make_multi_chunk_trace(n_msgs=2, payload_chars=40)
        cand = {
            "category": "operational_experience",
            "generalized_lesson": f"Lesson {rnd}",
            "applicability_conditions": ["PostgreSQL"],
            "claims": [{"claim_id": "C1", "statement": "ok_1", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
"evidence_citations": [{"msg_id": "m_01", "claim": "ok_1", "verified_by_output": True}],
        }

        # 1) Verifier persistent malformed JSON + yield -> resumes repair WITHOUT re-calling original
        clock = [0.0]
        v_calls: list[str] = []

        def v_caller(m, max_tokens=None):
            sys_t = m[0]["content"]
            is_rep = ("Repair" in sys_t)
            v_calls.append("repair" if is_rep else "original")
            clock[0] += 301.0
            if is_rep:
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "OK",
                        "verified_claims": ["ok_1"],
"claim_verdicts": [{"claim_id": "C1", "statement": "ok_1", "status": "supported", "reason": "Verified", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
                        "hypotheses_or_recommendations": [],
                        "unresolved_factual_claims": [],
                    }),
                    "finish_reason": "stop",
                    "request_id": f"vr_{rnd}",
                }
            return {"content": "{broken_verify", "finish_reason": "stop", "request_id": f"vo_{rnd}"}

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            ckpt = Path(td) / "v.json"
            v_res = None
            for _ in range(4):
                clock[0] = 0.0
                try:
                    v_res = model_verify_knowledge(cand, msgs, model_caller=v_caller, should_yield=lambda: clock[0] >= 300.0, checkpoint_path=ckpt)
                    break
                except WatcherYieldRequested:
                    continue
            self.assertIsNotNone(v_res)
            self.assertTrue(v_res["knowledge_verified"])
            self.assertEqual(v_calls, ["original", "repair"])

            # 2) Assessment persistent malformed JSON + yield -> resumes repair WITHOUT re-calling original
            a_calls: list[str] = []

            def a_caller(m, max_tokens=None):
                sys_t = m[0]["content"]
                is_rep = ("Repair" in sys_t)
                a_calls.append("repair" if is_rep else "original")
                clock[0] += 301.0
                if is_rep:
                    return {
                        "content": json.dumps({
                            "application_status": "NOT_APPLIED",
                            "demonstrated_benefit": False,
                            "assessment_reason": "Repaired",
                            "cited_evidence": [],
                        }),
                        "finish_reason": "stop",
                        "request_id": f"ar_{rnd}",
                    }
                return {"content": "{broken_assess", "finish_reason": "stop", "request_id": f"ao_{rnd}"}

            a_ckpt = Path(td) / "a.json"
            a_res = None
            for _ in range(4):
                clock[0] = 0.0
                try:
                    a_res = assess_knowledge_application(
                        f"ses_a_{rnd}",
                        msgs,
                        retrieved_path="/tmp/EXPERIENCE.md",
                        retrieved_content="# Exp\n",
                        model_caller=a_caller,
                        should_yield=lambda: clock[0] >= 300.0,
                        checkpoint_path=a_ckpt,
                    )
                    break
                except WatcherYieldRequested:
                    continue
            self.assertIsNotNone(a_res)
            self.assertEqual(a_res["application_status"], "NOT_APPLIED")
            self.assertEqual(a_calls, ["original", "repair"])

    def test_b_catalog_change_during_yield_triggers_model_dedup_reevaluation_before_publish(self) -> None:
        from runtime.auto_learning import AutoLearningStore

        rnd = uuid.uuid4().hex[:8]
        msgs_a = _make_multi_chunk_trace(n_msgs=2, payload_chars=30)
        msgs_b = _make_multi_chunk_trace(n_msgs=2, payload_chars=35)
        clock = [0.0]

        def dedup_aware_caller(m, max_tokens=None):
            sys_t = m[0]["content"]
            usr_t = m[1]["content"]
            clock[0] += 301.0
            if "Knowledge Verification Auditor" in sys_t:
                if "inspecting a chunk" in sys_t:
                    return {"content": json.dumps({"chunk_observations": ["obs1"]}), "finish_reason": "stop", "request_id": f"vc_{rnd}"}
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "OK",
                        "verified_claims": ["ok_1"],
"claim_verdicts": [{"claim_id": "C1", "statement": "ok_1", "status": "supported", "reason": "Verified", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
                        "hypotheses_or_recommendations": [],
                        "unresolved_factual_claims": [],
                    }),
                    "finish_reason": "stop",
                    "request_id": f"v_{rnd}",
                }
            # Re-evaluation or reflection sees existing lesson in catalog -> returns duplicate!
            cat_list = (json.loads(usr_t).get("existing_catalog") or [])
            cat_has_lesson = f"Shared Lesson {rnd}" in usr_t
            first_cid = cat_list[0].get("candidate_id") if cat_list else None
            return {
                "content": json.dumps({
                    "should_learn": True,
                    "category": "operational_experience",
                    "title": f"Shared Title {rnd}",
                    "cue": f"Shared Cue {rnd}",
                    "applicability_conditions": ["PostgreSQL"],
                    "generalized_lesson": f"Shared Lesson {rnd}",
                    "claims": [{"claim_id": "C1", "statement": "ok_1", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
"evidence_citations": [{"msg_id": "m_01", "claim": "ok_1", "verified_by_output": True}],
                    "semantic_relation": "duplicate" if cat_has_lesson else "unique",
                    "target_id": first_cid if cat_has_lesson else None,
                    "relation_reason": "Already admitted" if cat_has_lesson else "New",
                }),
                "finish_reason": "stop",
                "request_id": f"r_{rnd}",
            }

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            (root / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
            (root / "workspace" / "portal_live" / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")
            st = AutoLearningStore(root, model_caller=dedup_aware_caller, auto_admit=True)
            # 1) A reflects unique and yields before verification
            clock[0] = 0.0
            r_a1 = st.record_from_session(f"ses_ba_{rnd}", msgs_a, provenance_scope="operational", should_yield=lambda: clock[0] >= 300.0)
            self.assertEqual(r_a1["outcome"], "yielded_to_chat")
            # 2) B runs to completion and admits the same lesson
            r_b = st.record_from_session(f"ses_bb_{rnd}", msgs_b, provenance_scope="operational")
            self.assertEqual(r_b["outcome"], "admitted")
            # 3) A resumes -> must re-evaluate against updated catalog and NOT admit duplicate!
            clock[0] = -1000.0
            r_a2 = st.record_from_session(f"ses_ba_{rnd}", msgs_a, provenance_scope="operational", should_yield=lambda: clock[0] >= 300.0)
            self.assertNotEqual(r_a2.get("outcome"), "admitted", f"Duplicate candidate was wrongly auto-admitted: {r_a2}")
            self.assertEqual((r_a2.get("candidate") or {}).get("dedup_status"), "duplicate")

    def test_c_crash_between_registry_and_pointer_refresh_preserves_registry_sync_pending(self) -> None:
        from runtime.auto_learning import AutoLearningStore
        import runtime.knowledge_sync as ks

        rnd = uuid.uuid4().hex[:8]
        msgs = _make_multi_chunk_trace(n_msgs=2, payload_chars=30)

        def ok_caller(m, max_tokens=None):
            sys_t = m[0]["content"]
            if "Knowledge Verification Auditor" in sys_t:
                if "inspecting a chunk" in sys_t:
                    return {"content": json.dumps({"chunk_observations": ["obs1"]}), "finish_reason": "stop", "request_id": f"vc_{rnd}"}
                return {"content": json.dumps({"knowledge_verified": True, "verification_reason": "OK", "verified_claims": ["ok_1"],
"claim_verdicts": [{"claim_id": "C1", "statement": "ok_1", "status": "supported", "reason": "Verified", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}], "hypotheses_or_recommendations": [], "unresolved_factual_claims": []}), "finish_reason": "stop", "request_id": f"vc_{rnd}"}
            return {
                "content": json.dumps({
                    "should_learn": True,
                    "category": "operational_experience",
                    "title": f"Crash Title {rnd}",
                    "cue": f"Crash Cue {rnd}",
                    "applicability_conditions": ["PostgreSQL"],
                    "generalized_lesson": f"Crash Lesson {rnd}",
                    "claims": [{"claim_id": "C1", "statement": "ok_1", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
"evidence_citations": [{"msg_id": "m_01", "claim": "ok_1", "verified_by_output": True}],
                    "semantic_relation": "unique",
                    "target_id": None,
                }),
                "finish_reason": "stop",
                "request_id": f"rc_{rnd}",
            }

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            eval_ws = root / "workspace" / "eval_scopes" / f"ev_c_{rnd}"
            eval_ws.mkdir(parents=True, exist_ok=True)
            (eval_ws / "AGENTS.md").write_text("# Eval\n", encoding="utf-8")
            st1 = AutoLearningStore(root, model_caller=ok_caller, auto_admit=True)
            orig_refresh = ks.refresh_portal_agents_pointers

            def crash_refresh(*args, **kwargs):
                raise SystemExit("simulated_kill_after_registry_sync")

            ks.refresh_portal_agents_pointers = crash_refresh  # type: ignore[assignment]
            try:
                with self.assertRaises(SystemExit):
                    st1.record_from_session(f"ses_c_{rnd}", msgs, provenance_scope="evaluation", evaluation_scope=f"ev_c_{rnd}")
            finally:
                ks.refresh_portal_agents_pointers = orig_refresh  # type: ignore[assignment]

            # Reopen fresh AutoLearningStore -> pending_post_reflection_stage MUST still be 'registry_sync'!
            st2 = AutoLearningStore(root, model_caller=ok_caller, auto_admit=True)
            self.assertEqual(st2.pending_post_reflection_stage(f"ses_c_{rnd}", msgs), "registry_sync")
            resumed = st2.resume_pending_stage(f"ses_c_{rnd}")
            self.assertTrue(resumed.get("ok"), resumed)
            self.assertIsNone(st2.pending_post_reflection_stage(f"ses_c_{rnd}", msgs))
            self.assertIn(f"Crash Title {rnd}", (eval_ws / "AGENTS.md").read_text(encoding="utf-8"))

    def test_d_scheduler_respects_backoff_and_deferred_on_pending_admission_or_registry_sync(self) -> None:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading
        from runtime import web_server
        from runtime.auto_learning import AutoLearningStore

        rnd = uuid.uuid4().hex[:8]
        msgs = _make_multi_chunk_trace(n_msgs=2, payload_chars=30)

        class FakeOC(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path.startswith("/session?"):
                    body = json.dumps([{"id": f"ses_d_{rnd}", "title": "D", "time": {"updated": 100}}]).encode()
                elif self.path.startswith("/session/status"):
                    body = b"{}"
                else:
                    body = json.dumps(msgs).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeOC)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
                root = Path(td)
                (root / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
                (root / "workspace" / "portal_live" / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")

                def ok_caller(m, max_tokens=None):
                    sys_t = m[0]["content"]
                    if "Knowledge Verification Auditor" in sys_t:
                        if "inspecting a chunk" in sys_t:
                            return {"content": json.dumps({"chunk_observations": ["obs1"]}), "finish_reason": "stop", "request_id": f"vc_{rnd}"}
                        return {"content": json.dumps({"knowledge_verified": True, "verification_reason": "OK", "verified_claims": ["ok_1"],
"claim_verdicts": [{"claim_id": "C1", "statement": "ok_1", "status": "supported", "reason": "Verified", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}], "hypotheses_or_recommendations": [], "unresolved_factual_claims": []}), "finish_reason": "stop", "request_id": f"vd_{rnd}"}
                    return {
                        "content": json.dumps({
                            "should_learn": True,
                            "category": "operational_experience",
                            "title": f"D Title {rnd}",
                            "cue": f"D Cue {rnd}",
                            "applicability_conditions": ["PostgreSQL"],
                            "generalized_lesson": f"D Lesson {rnd}",
                            "claims": [{"claim_id": "C1", "statement": "ok_1", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
"evidence_citations": [{"msg_id": "m_01", "claim": "ok_1", "verified_by_output": True}],
                            "semantic_relation": "unique",
                            "target_id": None,
                        }),
                        "finish_reason": "stop",
                        "request_id": f"rd_{rnd}",
                    }

                st = AutoLearningStore(root, model_caller=ok_caller, auto_admit=True)
                # Force registry_sync_pending on ses_d
                st.record_from_session(f"ses_d_{rnd}", msgs, provenance_scope="operational")
                db = st._load()
                db["reflected_sessions"][f"ses_d_{rnd}"]["registry_sync_pending"] = True
                st._save(db)

                calls = [0]

                def fail_resume(sid):
                    calls[0] += 1
                    raise TimeoutError("transient_timeout_during_resume")

                st.resume_pending_stage = fail_resume  # type: ignore[method-assign]

                orig_data_dir = web_server.DEFAULT_DATA_DIR
                orig_store = web_server.AUTO_LEARNING_STORE
                web_server.DEFAULT_DATA_DIR = root
                web_server.AUTO_LEARNING_STORE = st
                web_server.LEARNING_PER_SESSION_ERRORS.clear()
                web_server.LEARNING_FAILED_SESSION_REVS.clear()
                try:
                    web_server._persist_session_scope(f"ses_d_{rnd}", "operational", None)
                    durable = web_server._load_durable_watcher_state()
                    durations: list[float] = []
                    idle_slots = lambda: {"status": "measured", "running": 0, "queued": 0}
                    oc_url = f"http://127.0.0.1:{srv.server_address[1]}"

                    # Cycle 1: fails -> transient_backoff (next_retry_at in future)
                    web_server._run_watcher_cycle(oc_url, "portal_live", durable, durations, max_transient_retries=1, slot_status_fn=idle_slots)
                    self.assertEqual(calls[0], 1)
                    self.assertEqual(durable["sessions"][f"ses_d_{rnd}"]["status"], "transient_backoff")

                    # Cycle 2 (before next_retry_at expires): MUST NOT spin-loop fail_resume!
                    web_server._run_watcher_cycle(oc_url, "portal_live", durable, durations, max_transient_retries=1, slot_status_fn=idle_slots)
                    self.assertEqual(calls[0], 1, "Watcher bypassed transient_backoff for pending registry_sync")
                finally:
                    web_server.DEFAULT_DATA_DIR = orig_data_dir
                    web_server.AUTO_LEARNING_STORE = orig_store
        finally:
            srv.shutdown()
            srv.server_close()

    def test_r3_catalog_cas_interleaving_b_admits_during_a_dedup_prevents_duplicate(self) -> None:
        """P0 R3: B admits a duplicate lesson INSIDE A's dedup_reevaluate call; CAS under lock forces A re-eval against [C, B]."""
        from runtime.auto_learning import AutoLearningStore
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            msgs_a = _make_multi_chunk_trace(n_msgs=2, payload_chars=25)
            msgs_b = _make_multi_chunk_trace(n_msgs=2, payload_chars=30)
            msgs_c = _make_multi_chunk_trace(n_msgs=2, payload_chars=35)
            msgs_c[0]["parts"][0]["text"] = "Check Nginx upstream keepalive"

            interleaved_done = [False]
            dedup_catalogs_seen: list[list[str]] = []
            should_yield_flag = [False]

            def caller(messages, **kwargs):
                sys_p = str(messages[0].get("content") or "")
                usr_p = str(messages[1].get("content") or "")
                if "Verification" in sys_p:
                    if "inspecting a chunk" in sys_p:
                        return {"content": json.dumps({"chunk_observations": ["obs1"]}), "finish_reason": "stop", "request_id": "vc"}
                    return {
                        "content": json.dumps({
                            "knowledge_verified": True,
                            "verification_reason": "verified",
                            "unsupported_claims": [],
                            "verified_claims": ["ok_1"],
"claim_verdicts": [{"claim_id": "C1", "statement": "ok_1", "status": "supported", "reason": "Verified", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
                            "hypotheses_or_recommendations": [],
                        }),
                        "finish_reason": "stop",
                        "request_id": "v",
                    }
                if "Deduplication Auditor" in sys_p:
                    u = json.loads(usr_p)
                    cat = u.get("existing_catalog") or []
                    cat_ids = [c.get("candidate_id") for c in cat]
                    dedup_catalogs_seen.append(cat_ids)
                    # Scheduling interleaving: during A's first dedup_reevaluate (which only sees [C]),
                    # B runs a full record_from_session and admits a duplicate lesson!
                    if not interleaved_done[0] and len(cat_ids) == 1:
                        interleaved_done[0] = True
                        rb = store.record_from_session("ses_b", msgs_b, provenance_scope="operational")
                        self.assertTrue(rb["ok"] and rb["outcome"] == "admitted")
                    b_match = [c["candidate_id"] for c in cat if "replication" in str(c.get("generalized_lesson") or "").lower()]
                    if b_match:
                        return {
                            "content": json.dumps({
                                "semantic_relation": "duplicate",
                                "target_id": b_match[0],
                                "relation_reason": "Matches B replication lesson",
                            }),
                            "finish_reason": "stop",
                            "request_id": "dedup_dup",
                        }
                    return {
                        "content": json.dumps({
                            "semantic_relation": "unique",
                            "target_id": None,
                            "relation_reason": "Unique against [C]",
                        }),
                        "finish_reason": "stop",
                        "request_id": "dedup_uniq",
                    }
                # Reflection
                should_yield_flag[0] = True
                if "Check Nginx upstream keepalive" in usr_p:
                    lesson = "Verify Nginx upstream keepalive pool settings."
                    title = "Nginx Keepalive"
                else:
                    lesson = "Verify PostgreSQL replication lag using pg_stat_replication."
                    title = "PostgreSQL Replication Lag"
                return {
                    "content": json.dumps({
                        "should_learn": True,
                        "category": "operational_experience",
                        "title": title,
                        "cue": title,
                        "applicability_conditions": ["PostgreSQL" if "PostgreSQL" in lesson else "Nginx"],
                        "generalized_lesson": lesson,
                        "claims": [{"claim_id": "C1", "statement": "ok_1", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m_01", "part_id": "p_01", "quote": "ok_1"}]}],
"evidence_citations": [{"msg_id": "m_01", "claim": "ok_1", "verified_by_output": True}],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }),
                    "finish_reason": "stop",
                    "request_id": "refl",
                }

            store = AutoLearningStore(root, model_caller=caller, auto_admit=True)
            # 1. A reflects then yields during verification (before publication)
            res_a1 = store.record_from_session(
                "ses_a",
                msgs_a,
                provenance_scope="operational",
                should_yield=lambda: should_yield_flag[0],
            )
            self.assertEqual(res_a1["outcome"], "yielded_to_chat")

            # 2. C admits an unrelated lesson
            should_yield_flag[0] = False
            res_c = store.record_from_session("ses_c", msgs_c, provenance_scope="operational")
            self.assertEqual(res_c["outcome"], "admitted")

            # 3. A resumes; inside A's dedup_reevaluate([C]), B runs and admits!
            should_yield_flag[0] = False
            res_a2 = store.record_from_session("ses_a", msgs_a, provenance_scope="operational", should_yield=lambda: False)
            self.assertTrue(interleaved_done[0])
            self.assertEqual(len(dedup_catalogs_seen), 2, "Expected 2 dedup_reevaluate calls: [C] then [C, B]")
            self.assertEqual(res_a2["outcome"], "candidate_recorded")
            self.assertEqual(res_a2["candidate"]["dedup_status"], "duplicate")

            # Proof: only 1 replication lesson admitted (B), C admitted, A is not admitted, history preserved
            st = store._load()
            admitted_repl = [
                c for c in st["candidates"].values()
                if c.get("admission_status") == "ADMITTED" and "replication" in str(c.get("generalized_lesson") or "").lower()
            ]
            self.assertEqual(len(admitted_repl), 1)
            self.assertEqual(len(st["candidates"]), 3)

            # Invalid supersede target in review_candidate is blocked under lock
            res_bad_sup = store.review_candidate(
                res_a2["candidate"]["candidate_id"],
                action="admit",
                expected_sha256=res_a2["candidate"]["sha256"],
                admission_actor="manual",
            )
            self.assertTrue(res_bad_sup["ok"])  # manual admit of duplicate allowed; verify invalid supersede blocked:
            st_sup = store._load()
            cid_a = res_a2["candidate"]["candidate_id"]
            st_sup["candidates"][cid_a]["admission_status"] = "CANDIDATE_PENDING_REVIEW"
            st_sup["candidates"][cid_a]["dedup_status"] = "supersedes"
            st_sup["candidates"][cid_a]["supersedes"] = "non_existent_target"
            st_sup["candidates"][cid_a]["semantic_relation"] = {"relation": "supersedes", "target_id": "non_existent_target"}
            store._save(st_sup)
            r_sup_fail = store.review_candidate(cid_a, action="admit", expected_sha256=res_a2["candidate"]["sha256"], admission_actor="manual")
            self.assertFalse(r_sup_fail["ok"])
            self.assertEqual(r_sup_fail["error_code"], "INVALID_SUPERSEDE_TARGET")

    def test_r1_r2_nested_consolidation_timeout_resumes_child_slices_without_retrying_parent(self) -> None:
        """P0 R1/R2: Parent part timeout (301s) enters nested slice with stable identity hash; resume continues child slices directly."""
        import copy
        import runtime.auto_learning as al
        items = ["x" * 200, "y" * 200]
        ckpt_state: dict = {}
        saves = [0]

        def save_ckpt() -> None:
            saves[0] += 1

        part_calls: list[str] = []
        slice_calls: list[str] = []
        yield_after_first_slice = [True]

        def caller(messages, **kwargs):
            usr_p = str(messages[1].get("content") or "")
            u = json.loads(usr_p)
            if "items" in u:
                part_calls.append(usr_p)
                raise al.StrataCallTimeoutError("parent_part_timeout_301s")
            slice_calls.append(usr_p)
            return {
                "content": json.dumps({"summary_items": ["s"]}),
                "finish_reason": "stop",
                "request_id": f"sl_{len(slice_calls)}",
            }

        def should_yield() -> bool:
            if yield_after_first_slice[0] and len(slice_calls) >= 1:
                yield_after_first_slice[0] = False
                return True
            return False

        # Cycle 1: splits [x*200, y*200] -> [x*200] times out -> enters _summarize_text_slices -> slice 1 succeeds -> yields!
        with self.assertRaises(al.WatcherYieldRequested):
            al._consolidate_list_via_model(
                caller,
                label="prior_notes",
                items=items,
                stage_prefix="reflect_notes",
                should_yield=should_yield,
                checkpoint_state=ckpt_state,
                save_ckpt_fn=save_ckpt,
            )
        self.assertEqual(len(part_calls), 1, "Only [x*200] parent part should have timed out once")
        self.assertEqual(len(slice_calls), 1)
        keys_after_c1 = len(ckpt_state.get("consolidation") or {})
        self.assertEqual(keys_after_c1, 2)

        # Cycle 2 (simulating restart from persisted ckpt_state): MUST resume child slice directly, NOT retry [x*200] parent!
        part_calls_before_c2 = len(part_calls)
        res = al._consolidate_list_via_model(
            caller,
            label="prior_notes",
            items=items,
            stage_prefix="reflect_notes",
            should_yield=lambda: False,
            checkpoint_state=copy.deepcopy(ckpt_state),
            save_ckpt_fn=save_ckpt,
        )
        self.assertIsInstance(res, list)
        self.assertEqual(len(res), 2)
        # Only [y*200] (1 new parent call) should have been called in Cycle 2; [x*200] was NEVER retried!
        self.assertEqual(len(part_calls) - part_calls_before_c2, 1)
        self.assertEqual(len(slice_calls), 4)


if __name__ == "__main__":
    unittest.main()
