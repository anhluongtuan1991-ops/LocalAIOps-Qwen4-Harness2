import json
import tempfile
import unittest
from pathlib import Path

from runtime import auto_learning as al


def _make_trace_msgs() -> list[dict]:
    return [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "Check OpsLabDB log space."}]},
        {
            "info": {"id": "m2", "role": "assistant", "finish": "stop"},
            "parts": [
                {
                    "id": "p2",
                    "type": "tool",
                    "tool": "db_read",
                    "state": {
                        "status": "completed",
                        "input": {"sql": "SELECT DB_NAME() AS db, total_log_size_in_bytes FROM sys.dm_db_log_space_usage WHERE database_id = DB_ID()"},
                        "output": '{"ok": true, "rows": [{"db": "OpsLabDB", "total_log_size_in_bytes": 209707008}]}',
                    },
                },
                {"id": "p3", "type": "text", "text": "Observed total_log_size_in_bytes=209707008 for OpsLabDB."},
            ],
        },
    ]


class EvidenceGroundedReflectionTests(unittest.TestCase):
    def test_claim_binding_negative_controls_and_focused_self_correction(self) -> None:
        msgs = _make_trace_msgs()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            lib_root = root / "lib"

            # 1. Negative control: verifier claims "supported" with wrong part_id -> rejected
            def caller_bad_part(messages, stage="x", max_tokens=2048):
                if "chunk_observations" in messages[0]["content"]:
                    return {"content": json.dumps({"chunk_observations": ["observed"]}), "request_id": "req_vc1"}
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "claimed ok",
                        "verified_claims": ["C1"],
                        "unresolved_factual_claims": [],
                        "hypotheses_or_recommendations": [],
                        "claim_verdicts": [{"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": "m2", "part_id": "NON_EXISTENT_PART"}]}],
                    }),
                    "request_id": "req_v_bad",
                }

            ver_bad = al.model_verify_knowledge(
                {"candidate_id": "c1", "version": 1, "category": "operational_experience", "cue": "log", "generalized_lesson": "l", "applicability_conditions": ["sql"], "evidence_citations": [{"msg_id": "m2", "tool": "db_read", "claim": "c", "verified_by_output": True}], "claims": [{"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008", "evidence_refs": [{"msg_id": "m2", "part_id": "p2"}]}]},
                msgs,
                model_caller=caller_bad_part,
            )
            self.assertFalse(ver_bad["knowledge_verified"])
            self.assertTrue(any("lacks valid msg_id+part_id+quote binding" in x for x in ver_bad["unsupported_claims"]))

            # 2. Negative control: missing verifier verdict for C2 -> rejected
            def caller_missing_c2(messages, stage="x", max_tokens=2048):
                if "chunk_observations" in messages[0]["content"]:
                    return {"content": json.dumps({"chunk_observations": ["observed"]}), "request_id": "req_vc2"}
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "partial",
                        "verified_claims": ["C1"],
                        "unresolved_factual_claims": [],
                        "hypotheses_or_recommendations": [],
                        "claim_verdicts": [{"claim_id": "C1", "statement": "s1", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": "m2", "part_id": "p2"}]}],
                    }),
                    "request_id": "req_v_miss",
                }

            ver_miss = al.model_verify_knowledge(
                {"candidate_id": "c2", "version": 1, "category": "operational_experience", "cue": "log", "generalized_lesson": "l", "applicability_conditions": ["sql"], "evidence_citations": [{"msg_id": "m2", "tool": "db_read", "claim": "c", "verified_by_output": True}], "claims": [{"claim_id": "C1", "statement": "s1", "evidence_refs": [{"msg_id": "m2", "part_id": "p2"}]}, {"claim_id": "C2", "statement": "s2", "evidence_refs": [{"msg_id": "m2", "part_id": "p2"}]}]},
                msgs,
                model_caller=caller_missing_c2,
            )
            self.assertFalse(ver_miss["knowledge_verified"])
            self.assertTrue(any("Missing verifier verdict for claim C2" in x for x in ver_miss["unsupported_claims"]))

            # 3. Focused self-correction: receives draft_candidate + supported_claims + unsupported_claims -> preserves C1, demotes C2 -> re-verify PASS -> admitted
            seen_repair_feedback = {}

            def caller_repair_flow(messages, stage="x", max_tokens=2048):
                sys_txt = messages[0]["content"]
                user_obj = json.loads(messages[-1]["content"])
                if "chunk_findings" in sys_txt:
                    return {"content": json.dumps({"chunk_findings": ["observed 209707008"], "cited_msg_ids": ["m2"]}), "request_id": "req_rc"}
                if "chunk_observations" in sys_txt:
                    return {"content": json.dumps({"chunk_observations": ["observed 209707008"]}), "request_id": "req_vc"}
                if "Knowledge Verification Auditor" in sys_txt:
                    cand_txt = json.dumps(user_obj.get("candidate") or {})
                    if "internal validator allowlist" in cand_txt:
                        return {
                            "content": json.dumps({
                                "knowledge_verified": False,
                                "verification_reason": "C2 unsupported",
                                "verified_claims": ["C1: total_log_size_in_bytes=209707008 observed"],
                                "unresolved_factual_claims": ["C2: DB_ID is in internal validator allowlist"],
                                "hypotheses_or_recommendations": [],
                                "claim_verdicts": [
                                    {"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008 observed", "status": "supported", "reason": "in p2", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "209707008"}]},
                                    {"claim_id": "C2", "statement": "DB_ID is in internal validator allowlist", "status": "unsupported", "reason": "not in trace", "evidence_refs": []},
                                ],
                            }),
                            "request_id": "req_v1",
                        }
                    return {
                        "content": json.dumps({
                            "knowledge_verified": True,
                            "verification_reason": "All claims grounded in m2/p2",
                            "verified_claims": ["C1: total_log_size_in_bytes=209707008 observed"],
                            "unresolved_factual_claims": [],
                            "hypotheses_or_recommendations": ["Validator internals were not inspected"],
                            "claim_verdicts": [
                                {"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008 observed", "status": "supported", "reason": "in p2", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "209707008"}]},
                            ],
                        }),
                        "request_id": "req_v2",
                    }
                if user_obj.get("correction_feedback"):
                    seen_repair_feedback.update(user_obj.get("correction_feedback") or {})
                    return {
                        "content": json.dumps({
                            "should_learn": True,
                            "category": "operational_experience",
                            "title": "Log space check",
                            "cue": "sql server log space sys.dm_db_log_space_usage",
                            "applicability_conditions": ["SQL Server with db_read"],
                            "generalized_lesson": "Query sys.dm_db_log_space_usage WHERE database_id = DB_ID() for single-DB log bytes.",
                            "claims": [{"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008 observed", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "209707008"}]}],
                            "hypotheses_or_recommendations": ["Validator internals were not inspected"],
                            "evidence_citations": [{"msg_id": "m2", "tool": "db_read", "claim": "log bytes", "verified_by_output": True}],
                            "semantic_relation": "unique",
                            "target_id": None,
                            "relation_reason": "new",
                        }),
                        "request_id": "req_r2",
                    }
                return {
                    "content": json.dumps({
                        "should_learn": True,
                        "category": "operational_experience",
                        "title": "Log space check",
                        "cue": "sql server log space sys.dm_db_log_space_usage",
                        "applicability_conditions": ["SQL Server with db_read"],
                        "generalized_lesson": "Query sys.dm_db_log_space_usage WHERE database_id = DB_ID().",
                        "claims": [
                            {"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008 observed", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "209707008"}]},
                            {"claim_id": "C2", "statement": "DB_ID is in internal validator allowlist", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "ok"}]},
                        ],
                        "evidence_citations": [{"msg_id": "m2", "tool": "db_read", "claim": "log bytes", "verified_by_output": True}],
                        "semantic_relation": "unique",
                        "target_id": None,
                        "relation_reason": "new",
                    }),
                    "request_id": "req_r1",
                }

            store = al.AutoLearningStore(root / "al", library_root=lib_root, model_caller=caller_repair_flow, auto_admit=True)
            store.auto_admit_policy["evaluation"] = True
            res = store.record_from_session("ses_v53_test", msgs, provenance_scope="evaluation", evaluation_scope="eval-v53")
            self.assertEqual(res["outcome"], "admitted")
            self.assertTrue(res["candidate"]["knowledge_verified"])
            self.assertIn("draft_candidate", seen_repair_feedback)
            self.assertIn("supported_claims", seen_repair_feedback)
            self.assertIn("claim_verdicts", seen_repair_feedback)
            self.assertIn("claim_verdicts", res["candidate"])
            self.assertIn("verification_identity", res["candidate"])

            # 4. Legacy v5.2 stage checkpoint isolation: old v5.2 stage_ctx_sha must NOT match v5.4
            ckpt_file = root / "al" / "checkpoints" / f"ses_legacy_{al._sha256_bytes(json.dumps(msgs, sort_keys=True, ensure_ascii=False).encode('utf-8'))[:12]}.stages.json"
            ckpt_file.parent.mkdir(parents=True, exist_ok=True)
            ckpt_file.write_text(json.dumps({"stage_ctx_sha": "legacy_v52_sha", "initial_verify": {"ver_res": {"knowledge_verified": False}}}), encoding="utf-8")
            res_leg = store.record_from_session("ses_legacy", msgs, provenance_scope="evaluation", evaluation_scope="eval-v53")
            self.assertEqual(res_leg["outcome"], "admitted")

    def test_qa_five_negative_probes_canonical_payload_and_cache_invalidation(self) -> None:
        """All 5 QA probes on model_verify_knowledge must fail closed; canonical payload includes claims; changed claim invalidates cache."""
        msgs = _make_trace_msgs()
        cand = {
            "candidate_id": "c_qa",
            "version": 1,
            "category": "operational_experience",
            "session_title": "Log Bytes",
            "cue": "log bytes",
            "generalized_lesson": "Use sys.dm_db_log_space_usage",
            "applicability_conditions": ["SQL Server"],
            "claims": [{"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "209707008"}]}],
            "evidence_citations": [{"msg_id": "m2", "tool": "db_read", "claim": "total_log_size_in_bytes=209707008", "verified_by_output": True}],
        }
        seen_payloads: list[dict] = []

        def _make_probe_caller(resp_obj: dict):
            def _call(messages, stage="x", max_tokens=2048):
                if "chunk_observations" in messages[0]["content"]:
                    return {"content": json.dumps({"chunk_observations": ["obs"]}), "request_id": "req_vc"}
                seen_payloads.append(json.loads(messages[-1]["content"]))
                return {"content": json.dumps(resp_obj), "request_id": "req_p"}
            return _call

        # Probe 1: {"knowledge_verified": true, "verification_reason": "OK"}
        v1 = al.model_verify_knowledge(cand, msgs, model_caller=_make_probe_caller({"knowledge_verified": True, "verification_reason": "OK"}))
        self.assertFalse(v1["knowledge_verified"])
        # Confirm verifier actually received candidate.claims, title, and cue
        self.assertEqual(seen_payloads[-1]["candidate"]["claims"], cand["claims"])
        self.assertEqual(seen_payloads[-1]["candidate"]["cue"], "log bytes")
        self.assertEqual(seen_payloads[-1]["candidate"]["title"], "Log Bytes")

        # Probe 2: claim_verdicts=[] + empty lists
        v2 = al.model_verify_knowledge(cand, msgs, model_caller=_make_probe_caller({
            "knowledge_verified": True, "verification_reason": "OK",
            "claim_verdicts": [], "verified_claims": [], "unresolved_factual_claims": [], "hypotheses_or_recommendations": [],
        }))
        self.assertFalse(v2["knowledge_verified"])

        # Probe 3: C1 verdict statement differs + missing part_id & quote
        v3 = al.model_verify_knowledge(cand, msgs, model_caller=_make_probe_caller({
            "knowledge_verified": True, "verification_reason": "OK",
            "claim_verdicts": [{"claim_id": "C1", "statement": "DIFFERENT_STATEMENT", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": "m2"}]}],
        }))
        self.assertFalse(v3["knowledge_verified"])

        # Probe 4: C1 status="maybe", refs=[] -> rejected by strict schema validator
        with self.assertRaises(ValueError):
            al.model_verify_knowledge(cand, msgs, model_caller=_make_probe_caller({
                "knowledge_verified": True, "verification_reason": "OK",
                "claim_verdicts": [{"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008", "status": "maybe", "reason": "ok", "evidence_refs": []}],
            }))

        # Probe 6: quote mismatch (part exists, quote not in part)
        v6 = al.model_verify_knowledge(cand, msgs, model_caller=_make_probe_caller({
            "knowledge_verified": True, "verification_reason": "OK",
            "claim_verdicts": [{"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "QUOTE_NOT_IN_TRACE"}]}],
        }))
        self.assertFalse(v6["knowledge_verified"])

        # Changed claim with same ID must invalidate verify_input_sha cache
        with tempfile.TemporaryDirectory() as td:
            ckpt_p = Path(td) / "ver.ckpt.json"
            good_caller = _make_probe_caller({
                "knowledge_verified": True, "verification_reason": "OK",
                "verified_claims": ["C1"], "unresolved_factual_claims": [], "hypotheses_or_recommendations": [],
                "claim_verdicts": [{"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "209707008"}]}],
            })
            v_ok = al.model_verify_knowledge(cand, msgs, model_caller=good_caller, checkpoint_path=ckpt_p)
            self.assertTrue(v_ok["knowledge_verified"])

            cand_changed = json.loads(json.dumps(cand))
            cand_changed["claims"][0]["statement"] = "CHANGED_CLAIM_SAME_ID"
            v_stale_recheck = al.model_verify_knowledge(cand_changed, msgs, model_caller=good_caller, checkpoint_path=ckpt_p)
            # Must NOT reuse cached True verdict; statement mismatch causes rejection!
            self.assertFalse(v_stale_recheck["knowledge_verified"])
            self.assertNotEqual(v_ok["verification_identity"]["verify_input_sha"], v_stale_recheck["verification_identity"]["verify_input_sha"])

    def test_v54_mandatory_contract_no_omission_no_legacy_fallback_and_chunk_payload(self) -> None:
        """QA 5135a0b probe: omitting claims in new v5.4 reflection MUST fail; admission/review/resume cannot bypass v5.4; no_learning & legacy preserved; verify_chunk gets canonical candidate."""
        msgs = _make_trace_msgs()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            lib_root = root / "lib"

            # 1. Exact QA probe: reflection omits claims when should_learn=true, verifier returns {"knowledge_verified":true,"verification_reason":"OK"} -> MUST NOT admit!
            def caller_no_claims(messages, stage="x", max_tokens=2048):
                sys_txt = messages[0]["content"]
                if "chunk_findings" in sys_txt:
                    return {"content": json.dumps({"chunk_findings": ["ok"], "cited_msg_ids": ["m2"]}), "request_id": "rc"}
                if "Knowledge Verification Auditor" in sys_txt:
                    return {"content": json.dumps({"knowledge_verified": True, "verification_reason": "OK"}), "request_id": "rv"}
                return {
                    "content": json.dumps({
                        "should_learn": True,
                        "category": "operational_experience",
                        "title": "No claims test",
                        "cue": "sql log",
                        "applicability_conditions": ["SQL"],
                        "generalized_lesson": "Use DMV.",
                        "evidence_citations": [{"msg_id": "m2", "tool": "db_read", "claim": "ok", "verified_by_output": True}],
                        "semantic_relation": "unique",
                        "target_id": None,
                        "relation_reason": "new",
                    }),
                    "request_id": "rr",
                }

            with self.assertRaises(Exception):
                al.model_reflect_session("ses_omitted", msgs, model_caller=caller_no_claims)

            # 2. Boundary checks: validate_candidate_schema, model_verify_knowledge, _is_auto_admit_eligible, review_candidate(admit)
            bad_v54 = {
                "candidate_id": "c_bad54",
                "contract_version": "v5.4",
                "session_id": "ses_b54",
                "category": "operational_experience",
                "applicability_conditions": ["SQL"],
                "generalized_lesson": "Use DMV",
                "evidence_citations": [{"msg_id": "m2", "tool": "db_read", "claim": "ok", "verified_by_output": True}],
                "provenance": {"raw_trace_sha256": "abc", "model_invocation": {"request_id": "r1"}},
                "claims": [],
                "schema_valid": True,
                "knowledge_verified": True,
                "evidence_coverage": {"full_coverage": True},
            }
            ok_sch, _ = al.validate_candidate_schema(bad_v54, {"m2"})
            self.assertFalse(ok_sch)

            store = al.AutoLearningStore(root / "al", library_root=lib_root, model_caller=caller_no_claims, auto_admit=True)
            store.auto_admit_policy["evaluation"] = True
            self.assertFalse(store._is_auto_admit_eligible(bad_v54, "evaluation", {"knowledge_verified": True}, "unique"))

            # Tampered v5.4 candidate with missing verification_identity cannot bypass review_candidate(admit)
            v54_no_id = {
                **bad_v54,
                "claims": [{"claim_id": "C1", "statement": "s1", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "209707008"}]}],
                "claim_verdicts": [{"claim_id": "C1", "statement": "s1", "status": "supported"}],
            }
            v54_ok, _ = store._verify_v54_contract_for_admission(v54_no_id)
            self.assertFalse(v54_ok)

            # 3. Positive no_learning (should_learn=false without claims) -> valid!
            def caller_nolearn(messages, stage="x", max_tokens=2048):
                if "chunk_findings" in messages[0]["content"]:
                    return {"content": json.dumps({"chunk_findings": ["none"], "cited_msg_ids": ["m2"]}), "request_id": "rc_nl"}
                return {"content": json.dumps({"should_learn": False, "skip_reason": "routine_check"}), "request_id": "rr_nl"}

            store_nl = al.AutoLearningStore(root / "al_nl", library_root=lib_root / "nl", model_caller=caller_nolearn, auto_admit=True)
            res_nl = store_nl.record_from_session("ses_nl", msgs, provenance_scope="evaluation", evaluation_scope="eval-nl")
            self.assertEqual(res_nl["outcome"], "no_learning")

            # 4. Verify chunk path receives canonical candidate (not just candidate_lesson)
            chunk_payloads = []

            def caller_chunk(messages, stage="x", max_tokens=2048):
                sys_txt = messages[0]["content"]
                if "chunk_observations" in sys_txt:
                    chunk_payloads.append(json.loads(messages[-1]["content"]))
                    return {"content": json.dumps({"chunk_observations": ["obs"]}), "request_id": "rvc"}
                return {
                    "content": json.dumps({
                        "knowledge_verified": True, "verification_reason": "OK",
                        "verified_claims": ["C1"], "unresolved_factual_claims": [], "hypotheses_or_recommendations": [],
                        "claim_verdicts": [{"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "209707008"}]}],
                    }),
                    "request_id": "rvf",
                }

            cand_chunk = {
                "candidate_id": "c_ch",
                "contract_version": "v5.4",
                "version": 1,
                "category": "operational_experience",
                "session_title": "Chunk Title",
                "cue": "chunk cue",
                "generalized_lesson": "Chunk lesson",
                "applicability_conditions": ["SQL"],
                "claims": [{"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "209707008"}]}],
                "evidence_citations": [{"msg_id": "m2", "tool": "db_read", "claim": "209707008", "verified_by_output": True}],
            }
            v_ch = al.model_verify_knowledge(cand_chunk, msgs, max_chunk_chars=300, model_caller=caller_chunk)
            self.assertTrue(v_ch["knowledge_verified"])
            self.assertTrue(chunk_payloads)
            self.assertIn("candidate", chunk_payloads[0])
            self.assertEqual(chunk_payloads[0]["candidate"]["claims"], cand_chunk["claims"])

    def test_v54_publish_hypothesis_immutability_and_pre590b77e_stage_resume_and_gates(self) -> None:
        """QA 8245208220: (a) hypothesis immutability across verify->publish->admit, (b) pre-590b77e stage ckpt upgrade, (c) fail-closed gates & legacy ADMITTED preserved."""
        import hashlib
        import json
        import tempfile
        from pathlib import Path
        import runtime.auto_learning as al

        msgs = [
            {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "Check SQL Server log usage"}]},
            {
                "info": {"id": "m2", "role": "assistant", "finish": "stop"},
                "parts": [
                    {
                        "id": "p2",
                        "type": "tool",
                        "tool": "db_read",
                        "state": {
                            "status": "completed",
                            "input": {"sql": "SELECT total_log_size_in_bytes FROM sys.dm_db_log_space_usage"},
                            "output": '[{"total_log_size_in_bytes": 209707008}]',
                        },
                    },
                    {"id": "p3", "type": "text", "text": "total_log_size_in_bytes is 209707008."},
                ],
            },
        ]

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            lib_root = root / "lib" / "aiops"
            (lib_root / "harnesses").mkdir(parents=True, exist_ok=True)
            (lib_root / "INDEX.md").write_text("# Index\n", encoding="utf-8")
            (root / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
            (root / "workspace" / "portal_live" / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")

            # (a) Reflection has hypotheses_or_recommendations=["check other host"]; Verifier omits it (returns []).
            # Must NOT mutate canonical candidate or break canonical_candidate_sha at publish/admit!
            def caller_hyp(messages, stage="x", max_tokens=2048):
                sys_txt = messages[0]["content"]
                if "Knowledge Verification Auditor" in sys_txt:
                    if "inspecting a chunk" in sys_txt:
                        return {"content": json.dumps({"chunk_observations": ["obs"]}), "finish_reason": "stop", "request_id": "rvc"}
                    return {
                        "content": json.dumps({
                            "knowledge_verified": True,
                            "verification_reason": "Observed 209707008 in db_read",
                            "verified_claims": ["total_log_size_in_bytes is 209707008"],
                            "unresolved_factual_claims": [],
                            "claim_verdicts": [
                                {
                                    "claim_id": "C1",
                                    "statement": "total_log_size_in_bytes is 209707008",
                                    "status": "supported",
                                    "reason": "Matched db_read",
                                    "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "209707008"}],
                                }
                            ],
                        }),
                        "finish_reason": "stop",
                        "request_id": "rv_hyp",
                    }
                return {
                    "content": json.dumps({
                        "should_learn": True,
                        "category": "operational_experience",
                        "title": "SQL Log Space DMV",
                        "cue": "Check sys.dm_db_log_space_usage",
                        "applicability_conditions": ["SQL Server"],
                        "generalized_lesson": "Use sys.dm_db_log_space_usage to inspect log size.",
                        "hypotheses_or_recommendations": ["check other host"],
                        "claims": [
                            {
                                "claim_id": "C1",
                                "statement": "total_log_size_in_bytes is 209707008",
                                "claim_type": "observed_fact",
                                "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "209707008"}],
                            }
                        ],
                        "evidence_citations": [{"msg_id": "m2", "tool": "db_read", "claim": "209707008", "verified_by_output": True}],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }),
                    "finish_reason": "stop",
                    "request_id": "rr_hyp",
                }

            store = al.AutoLearningStore(root / "al_a", library_root=lib_root, model_caller=caller_hyp, auto_admit=True)
            store.auto_admit_policy["evaluation"] = True
            res_a = store.record_from_session("ses_hyp", msgs, provenance_scope="evaluation", evaluation_scope="eval-hyp")
            self.assertTrue(res_a["ok"], res_a)
            self.assertEqual(res_a["outcome"], "admitted", res_a)
            cand_a = res_a["candidate"]
            self.assertEqual(cand_a["hypotheses_or_recommendations"], ["check other host"])
            self.assertEqual(cand_a["verifier_hypotheses_or_recommendations"], [])
            self.assertEqual(cand_a["admission_status"], "ADMITTED")
            self.assertTrue(store._verify_v54_contract_for_admission(cand_a)[0])

            # Manual review path on same hypothesis-immutable shape (auto_admit=False -> CANDIDATE_PENDING_REVIEW -> review_candidate(admit))
            store_man = al.AutoLearningStore(root / "al_man", library_root=lib_root / "man", model_caller=caller_hyp, auto_admit=False)
            res_man = store_man.record_from_session("ses_hyp_man", msgs, provenance_scope="operational")
            self.assertEqual(res_man["outcome"], "candidate_recorded", res_man)
            cid_man = res_man["candidate"]["candidate_id"]
            rev_man = store_man.review_candidate(cid_man, action="admit", expected_sha256=res_man["candidate"]["sha256"])
            self.assertTrue(rev_man["ok"], rev_man)
            self.assertEqual(rev_man["candidate"]["admission_status"], "ADMITTED")

            # (b) Genuine pre-590b77e stored stage checkpoint (matching stage_ctx_sha, unversioned reflection without claims & initial_verify without claim_verdicts)
            store_b = al.AutoLearningStore(root / "al_b", library_root=lib_root / "b", model_caller=caller_hyp, auto_admit=True)
            store_b.auto_admit_policy["evaluation"] = True
            raw_sha = hashlib.sha256(json.dumps(msgs, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
            caller_id = getattr(caller_hyp, "__qualname__", None) or getattr(caller_hyp, "__name__", None) or type(caller_hyp).__name__
            model_rev = getattr(caller_hyp, "model_id", None) or "qwen4-35b-a3b-compact"
            stage_ctx_sha = hashlib.sha256(
                json.dumps(
                    {
                        "raw_trace_sha": raw_sha,
                        "provenance_scope": "evaluation",
                        "evaluation_scope": "eval-pre590",
                        "max_chunk_chars": store_b.max_chunk_chars,
                        "model_caller": caller_id,
                        "model_id": str(model_rev),
                        "prompt_schema_version": "v5.4",
                    },
                    sort_keys=True,
                    ensure_ascii=False,
                ).encode("utf-8")
            ).hexdigest()
            ckpt_dir = store_b.checkpoint_dir
            ckpt_dir.mkdir(parents=True, exist_ok=True)
            stage_ckpt_path = ckpt_dir / f"ses_pre590_{raw_sha[:12]}.stages.json"
            stage_ckpt_path.write_text(
                json.dumps({
                    "stage_ctx_sha": stage_ctx_sha,
                    "raw_trace_sha": raw_sha,
                    "catalog_snapshot": [],
                    "catalog_snapshot_sha": hashlib.sha256(b"[]").hexdigest(),
                    "reflection": {
                        "eligible": True,
                        "session_id": "ses_pre590",
                        "category": "operational_experience",
                        "session_title": "Legacy Pre590",
                        "cue": "Legacy cue",
                        "applicability_conditions": ["SQL Server"],
                        "generalized_lesson": "Legacy cached lesson without claims",
                        "evidence_citations": [{"msg_id": "m2", "tool": "db_read", "claim": "209707008", "verified_by_output": True}],
                        "semantic_relation": {"relation": "unique", "target_id": None},
                        "valid_msg_ids": ["m1", "m2"],
                        "provenance": {"raw_trace_sha256": raw_sha, "message_count": 2, "model_invocation": {"request_id": "old_r"}},
                    },
                    "initial_verify": {
                        "ver_res": {
                            "knowledge_verified": True,
                            "verification_reason": "Old verify without claim_verdicts",
                            "unsupported_claims": [],
                            "verified_claims": ["209707008"],
                            "hypotheses_or_recommendations": [],
                            "verification_invocation": {"request_id": "old_v"},
                        }
                    },
                }),
                encoding="utf-8",
            )
            res_b = store_b.record_from_session("ses_pre590", msgs, provenance_scope="evaluation", evaluation_scope="eval-pre590")
            self.assertTrue(res_b["ok"], res_b)
            self.assertEqual(res_b["outcome"], "admitted", res_b)
            cand_b = res_b["candidate"]
            self.assertEqual(cand_b["contract_version"], al.CURRENT_CONTRACT_VERSION)
            self.assertTrue(cand_b["claims"])
            self.assertTrue(cand_b["claim_verdicts"])
            self.assertEqual(cand_b["provenance"]["model_invocation"]["request_id"], "rr_hyp")

            # (c) Missing/altered identity blocked (unversioned candidate, "not-a-digest", altered trace sha), historical ADMITTED preserved
            unver_cand = {
                "candidate_id": "auto_unver",
                "eligible": True,
                "schema_valid": True,
                "knowledge_verified": True,
                "evidence_coverage": {"full_coverage": True},
                "provenance_scope": "operational",
                "provenance": {"raw_trace_sha256": raw_sha},
                "verified_source_revision": raw_sha,
            }
            self.assertFalse(store_b._is_auto_admit_eligible(unver_cand, "operational", {"knowledge_verified": True}, "unique"))
            self.assertFalse(store_b._verify_v54_contract_for_admission(unver_cand)[0])

            bad_digest_cand = {
                **cand_a,
                "verification_identity": {**cand_a["verification_identity"], "verify_input_sha": "not-a-digest"},
            }
            self.assertFalse(store._verify_v54_contract_for_admission(bad_digest_cand)[0])
            self.assertFalse(store._is_auto_admit_eligible(bad_digest_cand, "evaluation", {"knowledge_verified": True}, "unique"))

            # Historical ADMITTED record without contract_version stays ADMITTED
            hist_dir = store_man.cand_dir / "auto_hist_01"
            hist_dir.mkdir(parents=True, exist_ok=True)
            hist_md = hist_dir / "EXPERIENCE.md"
            hist_md.write_text("# Historical Experience\n", encoding="utf-8")
            hist_sha = hashlib.sha256(hist_md.read_bytes()).hexdigest()
            db_hist = store_man._load()
            db_hist["candidates"]["auto_hist_01"] = {
                "candidate_id": "auto_hist_01",
                "session_id": "ses_hist",
                "category": "operational_experience",
                "cue": "historical cue",
                "generalized_lesson": "historical lesson",
                "admission_status": "ADMITTED",
                "lifecycle_state": "ADMITTED",
                "provenance_scope": "operational",
                "artifact_path": str(hist_md),
                "sha256": hist_sha,
                "verified_artifact_sha256": hist_sha,
            }
            store_man._save(db_hist)
            loaded_hist = store_man.get_candidate("auto_hist_01")
            self.assertEqual(loaded_hist["admission_status"], "ADMITTED")
            self.assertEqual(loaded_hist["lifecycle_state"], "ADMITTED")

    def test_v55_verifier_contract_no_echo_terminal_hint_and_a1_a2_replay(self) -> None:
        """v5.5: backend binds immutable statement from canonical claims; terminal turn disables request_archive_refs; A1/A2 failure modes stay fail-closed."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cand = {
                "contract_version": al.CURRENT_CONTRACT_VERSION,
                "category": sorted(al.LEARNING_CATEGORIES)[0],
                "session_id": "ses_a2_replay",
                "session_title": "OpsLabDB Log Audit",
                "cue": "OpsLabDB FULL recovery LOG_BACKUP",
                "applicability_conditions": ["SQL Server read-only db_read"],
                "generalized_lesson": "Check recovery_model_desc and log_reuse_wait_desc via db_read.",
                "claims": [
                    {
                        "claim_id": "c1",
                        "statement": "OpsLabDB uses FULL recovery and LOG_BACKUP wait",
                        "claim_type": "observed_fact",
                        "evidence_refs": [{"msg_id": "m2", "part_id": "p1", "quote": "FULL"}],
                    }
                ],
                "evidence_citations": [{"msg_id": "m2", "claim": "FULL", "verified_by_output": True}],
                "evidence_coverage": {"full_coverage": True, "chunks_viewed": 1, "chunks_total": 1},
                "provenance": {"raw_trace_sha256": "a" * 64, "model_invocation": {"request_id": "r1"}},
            }
            msgs = [
                {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p0", "type": "text", "text": "Check OpsLabDB"}]},
                {
                    "info": {"id": "m2", "role": "assistant", "finish": "stop"},
                    "parts": [{"id": "p1", "type": "tool", "tool": "db_read", "state": {"status": "completed", "output": "OpsLabDB | FULL | LOG_BACKUP"}}],
                },
            ]

            # 1) A2-style: verifier omits statement echo; backend binds canonical statement cleanly
            def _caller_no_echo(messages, **kwargs):
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "Directly verified in tool output",
                        "verified_claims": ["c1"],
                        "hypotheses_or_recommendations": [],
                        "unresolved_factual_claims": [],
                        "claim_verdicts": [
                            {
                                "claim_id": "c1",
                                "status": "supported",
                                "reason": "Observed FULL and LOG_BACKUP in m2/p1",
                                "evidence_refs": [{"msg_id": "m2", "part_id": "p1", "quote": "FULL"}],
                            }
                        ],
                    }),
                    "finish_reason": "stop",
                    "request_id": "ver_no_echo",
                }

            ver_ok = al.model_verify_knowledge(cand, msgs, model_caller=_caller_no_echo)
            self.assertTrue(ver_ok["knowledge_verified"], ver_ok)
            self.assertEqual(ver_ok["claim_verdicts"][0]["statement"], "OpsLabDB uses FULL recovery and LOG_BACKUP wait")
            self.assertEqual(ver_ok["verification_identity"]["prompt_schema_version"], al.CURRENT_CONTRACT_VERSION)

            # 2) Unexpected field or mismatched statement in claim_verdicts MUST fail closed
            with self.assertRaises(ValueError):
                al._validate_verify_final_schema({
                    "knowledge_verified": True,
                    "verification_reason": "ok",
                    "claim_verdicts": [{"claim_id": "c1", "status": "supported", "reason": "ok", "unexpected": 1}],
                })

            def _caller_mismatch_stmt(messages, **kwargs):
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "ok",
                        "claim_verdicts": [
                            {
                                "claim_id": "c1",
                                "statement": "Totally different statement",
                                "status": "supported",
                                "reason": "ok",
                                "evidence_refs": [{"msg_id": "m2", "part_id": "p1", "quote": "FULL"}],
                            }
                        ],
                    }),
                    "finish_reason": "stop",
                }

            ver_bad_stmt = al.model_verify_knowledge(cand, msgs, model_caller=_caller_mismatch_stmt)
            self.assertFalse(ver_bad_stmt["knowledge_verified"])
            self.assertTrue(any("mismatched statement" in u for u in ver_bad_stmt["unsupported_claims"]))

            # 3) A2 raw replay: model returns status='unsupported' -> MUST remain unsupported (no forced admission)
            def _caller_a2_raw_unsupported(messages, **kwargs):
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "Narrative says ok",
                        "claim_verdicts": [
                            {
                                "claim_id": "c1",
                                "status": "unsupported",
                                "reason": "Not verified",
                                "evidence_refs": [{"msg_id": "m2", "part_id": "p1", "quote": "FULL"}],
                            }
                        ],
                    }),
                    "finish_reason": "stop",
                }

            ver_a2_unsup = al.model_verify_knowledge(cand, msgs, model_caller=_caller_a2_raw_unsupported)
            self.assertFalse(ver_a2_unsup["knowledge_verified"])
            self.assertEqual(ver_a2_unsup["claim_verdicts"][0]["status"], "unsupported")

            # 4) A1-style terminal turn: pre-populated 2 readback turns -> terminal turn prompt & repair hint omit request_archive_refs and include claim_verdicts
            ckpt_a1 = root / "a1_terminal.json"
            raw_trace_sha = al._sha256_bytes(json.dumps(msgs, sort_keys=True, ensure_ascii=False).encode("utf-8"))
            full_trace, _, _, _ = al._build_lossless_trace(msgs)
            # Compute verify_input_sha by running once or inspecting terminal prompt when archive exists
            seen_prompts = []
            turn_counter = {"n": 0}

            def _caller_terminal_check(messages_in, **kwargs):
                turn_counter["n"] += 1
                seen_prompts.append((kwargs.get("stage"), messages_in[0]["content"], messages_in[1]["content"]))
                if turn_counter["n"] == 1:
                    # Simulate repair-triggered invalid empty request_archive_refs on terminal turn
                    return {"content": json.dumps({"request_archive_refs": []}), "finish_reason": "stop"}
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "Recovered via synchronized repair_schema_hint",
                        "verified_claims": ["c1"],
                        "hypotheses_or_recommendations": [],
                        "unresolved_factual_claims": [],
                        "claim_verdicts": [
                            {
                                "claim_id": "c1",
                                "status": "supported",
                                "reason": "Verified FULL in m2/p1",
                                "evidence_refs": [{"msg_id": "m2", "part_id": "p1", "quote": "FULL"}],
                            }
                        ],
                    }),
                    "finish_reason": "stop",
                }

            ver_term = al.model_verify_knowledge(cand, msgs, model_caller=_caller_terminal_check, checkpoint_path=ckpt_a1)
            self.assertTrue(ver_term["knowledge_verified"], ver_term)
            # No archive present -> request_archive_refs must NOT be advertised in sys_msg or repair prompt
            self.assertNotIn("request_archive_refs", seen_prompts[0][1])
            repair_sys_msg = seen_prompts[1][1]
            self.assertIn("claim_verdicts", repair_sys_msg)
            self.assertNotIn("request_archive_refs", repair_sys_msg)

    def test_v54_to_v55_checkpoint_handoff_preserves_valid_work_and_blocks_invalid_cache(self) -> None:
        """QA #8299286338: v5.4 in-flight reflection & .stages.json checkpoints resume cleanly under v5.5 without relabeling v5.4 or reusing invalid caches."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            msgs = [
                {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p0", "type": "text", "text": "Check service"}]},
                {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p1", "type": "tool", "tool": "db_read", "state": {"status": "completed", "output": "OK_DATA_12345"}}]},
            ]
            raw_sha = al._sha256_bytes(json.dumps(msgs, sort_keys=True, ensure_ascii=False).encode("utf-8"))
            full_trace, _, _, _ = al._build_lossless_trace(msgs)

            # Part A: In-flight v5.4 reflection checkpoint (1 chunk done, 1 chunk pending) resumes under v5.5 without re-running chunk 1
            eff_chars = al._compute_effective_chunk_chars(requested_max_chars=450, sys_prompt="X" * 1000, catalog_view=[])
            # Use actual sys_prompt from model_reflect_session by computing v5.4 reflect_input_sha
            chunks = al._chunk_lossless_trace(full_trace, 450)
            self.assertGreaterEqual(len(chunks), 2)
            ckpt_r = root / "ses_handoff_r.json"
            # Run 1st chunk under simulated v5.4 sha by checking actual reflect_input_sha computation
            # Build exact v5.4 reflect_input_sha by calling model_reflect_session with should_yield after chunk 1, then rewriting sha to v5.4
            yield_flag = {"y": False}
            calls_r = []

            def _caller_r(messages_in, **kwargs):
                user_txt = messages_in[1]["content"]
                is_chunk = '"trace_chunk"' in user_txt
                calls_r.append("chunk" if is_chunk else "final")
                if is_chunk:
                    yield_flag["y"] = True
                    return {"content": json.dumps({"chunk_findings": ["observed OK_DATA_12345"], "observed_ids": ["m2/p1"]}), "finish_reason": "stop", "request_id": "req_chunk"}
                return {
                    "content": json.dumps({
                        "should_learn": True,
                        "category": sorted(al.LEARNING_CATEGORIES)[0],
                        "title": "Handoff Test",
                        "cue": "OK_DATA_12345",
                        "applicability_conditions": ["lab"],
                        "generalized_lesson": "Use db_read.",
                        "claims": [{"claim_id": "c1", "statement": "OK_DATA_12345 observed", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m2", "part_id": "p1", "quote": "OK_DATA_12345"}]}],
                        "evidence_citations": [{"msg_id": "m2", "claim": "OK_DATA_12345", "verified_by_output": True}],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }),
                    "finish_reason": "stop",
                    "request_id": "req_r_final",
                }

            orig_ver = al.CURRENT_CONTRACT_VERSION
            try:
                al.CURRENT_CONTRACT_VERSION = "v5.4"
                with self.assertRaises(al.WatcherYieldRequested):
                    al.model_reflect_session("ses_handoff", msgs, max_chunk_chars=450, model_caller=_caller_r, should_yield=lambda: yield_flag["y"], checkpoint_path=ckpt_r)
            finally:
                al.CURRENT_CONTRACT_VERSION = orig_ver
            self.assertEqual(len(calls_r), 1)
            ck_data = json.loads(ckpt_r.read_text(encoding="utf-8"))
            v54_sha = ck_data["reflect_input_sha"]
            # Resume under v5.5: MUST reuse chunk 1 without re-running reflection_chunk_1
            calls_r.clear()
            yield_flag["y"] = False
            res_r = al.model_reflect_session("ses_handoff", msgs, max_chunk_chars=450, model_caller=_caller_r, checkpoint_path=ckpt_r)
            self.assertTrue(res_r["eligible"])
            self.assertEqual(calls_r.count("chunk"), len(chunks) - 1)
            self.assertNotEqual(v54_sha, "")
            # Negative control: mismatched reflect_input_sha must NOT reuse chunks
            ck_data["reflect_input_sha"] = "f" * 64
            ckpt_r.write_text(json.dumps(ck_data), encoding="utf-8")
            calls_r.clear()
            al.model_reflect_session("ses_handoff", msgs, max_chunk_chars=450, model_caller=_caller_r, checkpoint_path=ckpt_r)
            self.assertEqual(calls_r.count("chunk"), len(chunks))

            # Part B: Completed v5.4 .stages.json resumes under v5.5 with 0 model calls and preserves v5.4 identity (no relabeling)
            def _no_call_v54(*a, **k):
                raise AssertionError("Should reuse v5.4 stages without calling model")

            store = al.AutoLearningStore(root / "al_store", max_chunk_chars=4000, auto_admit_policy={"evaluation": True, "operational": True, "unknown": False}, model_caller=_no_call_v54)
            cand_v54 = {
                "eligible": True,
                "contract_version": "v5.4",
                "session_id": "ses_v54_stages",
                "session_title": "V54 Stages",
                "category": sorted(al.LEARNING_CATEGORIES)[0],
                "cue": "OK_DATA_12345",
                "applicability_conditions": ["lab"],
                "generalized_lesson": "Use db_read.",
                "claims": [{"claim_id": "c1", "statement": "OK_DATA_12345 observed", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m2", "part_id": "p1", "quote": "OK_DATA_12345"}]}],
                "hypotheses_or_recommendations": [],
                "research_claims": [],
                "ephemeral_observations": [],
                "sources": [],
                "verified_claims": ["c1"],
                "evidence_citations": [{"msg_id": "m2", "claim": "OK_DATA_12345", "verified_by_output": True}],
                "semantic_relation": {"relation": "unique", "target_id": None, "reason": "unique"},
                "evidence_coverage": {"full_coverage": True, "chunks_viewed": 1, "chunks_total": 1},
                "provenance": {"source_type": "model_driven_session_reflection", "session_id": "ses_v54_stages", "raw_trace_sha256": raw_sha, "message_count": 2, "last_message_id": "m2", "model_invocation": {"request_id": "r_v54"}, "invocations": []},
                "valid_msg_ids": ["m1", "m2"],
            }
            canon_sha = al._sha256_bytes(json.dumps(al._canonical_candidate_for_verification(cand_v54), sort_keys=True, ensure_ascii=False).encode("utf-8"))
            ver_v54 = {
                "knowledge_verified": True,
                "verification_reason": "Verified under v5.4",
                "unsupported_claims": [],
                "verified_claims": ["c1"],
                "claim_verdicts": [{"claim_id": "c1", "statement": "OK_DATA_12345 observed", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": "m2", "part_id": "p1", "quote": "OK_DATA_12345"}]}],
                "verification_identity": {"verify_input_sha": "1" * 64, "canonical_candidate_sha": canon_sha, "raw_trace_sha256": raw_sha, "prompt_schema_version": "v5.4"},
                "hypotheses_or_recommendations": [],
                "verification_invocation": {"request_id": "v_v54"},
                "verification_invocations": [],
                "evidence_coverage": {"full_coverage": True},
            }
            stage_ctx_v54 = al._sha256_bytes(json.dumps({
                "raw_trace_sha": raw_sha,
                "provenance_scope": "evaluation",
                "evaluation_scope": "eval-v54-handoff",
                "max_chunk_chars": 4000,
                "model_caller": _no_call_v54.__qualname__,
                "model_id": "qwen4-35b-a3b-compact",
                "prompt_schema_version": "v5.4",
            }, sort_keys=True, ensure_ascii=False).encode("utf-8"))
            st_path = store.checkpoint_dir / f"ses_v54_stages_{raw_sha[:12]}.stages.json"
            st_path.parent.mkdir(parents=True, exist_ok=True)
            st_path.write_text(json.dumps({
                "stage_ctx_sha": stage_ctx_v54,
                "raw_trace_sha": raw_sha,
                "reflection": cand_v54,
                "initial_verify": {"ver_res": ver_v54},
            }), encoding="utf-8")
            res_s = store.record_from_session("ses_v54_stages", msgs, provenance_scope="evaluation", evaluation_scope="eval-v54-handoff")
            self.assertTrue(res_s["ok"], res_s)
            self.assertEqual(res_s["outcome"], "admitted", res_s)
            self.assertEqual(res_s["candidate"]["contract_version"], "v5.4")
            self.assertEqual(res_s["candidate"]["verification_identity"]["prompt_schema_version"], "v5.4")

            # Negative control: invalid/altered stage_ctx_sha (e.g. wrong model_id) MUST NOT reuse cache
            store_bad = al.AutoLearningStore(root / "al_store2", max_chunk_chars=9999, model_caller=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("cache_not_reused")))
            st_path2 = store_bad.checkpoint_dir / f"ses_v54_bad_{raw_sha[:12]}.stages.json"
            st_path2.parent.mkdir(parents=True, exist_ok=True)
            st_path2.write_text(json.dumps({
                "stage_ctx_sha": stage_ctx_v54,
                "raw_trace_sha": raw_sha,
                "reflection": cand_v54,
                "initial_verify": {"ver_res": ver_v54},
            }), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                store_bad.record_from_session("ses_v54_bad", msgs, provenance_scope="evaluation", evaluation_scope="eval-v54-handoff")



if __name__ == "__main__":
    unittest.main()
