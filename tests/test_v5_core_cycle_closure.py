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
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "Verified",
                        "verified_claims": ["ok_1"],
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
                    "evidence_citations": [{"msg_id": "m_01", "claim": "ok_1", "verified_by_output": True}],
                    "semantic_relation": "unique",
                    "target_id": None,
                }),
                "finish_reason": "stop",
                "request_id": f"r_{rnd}",
            }

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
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
                if "chunk_observations" in sys_t:
                    return {"content": json.dumps({"chunk_observations": ["obs_ok"]}), "finish_reason": "stop", "request_id": f"vc_{rnd}"}
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "Verified across 28 tools",
                        "verified_claims": ["ok_1"],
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


if __name__ == "__main__":
    unittest.main()
