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
            self.assertTrue(any("lacks valid msg_id/part_id binding" in x for x in ver_bad["unsupported_claims"]))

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
                                    {"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008 observed", "status": "supported", "reason": "in p2", "evidence_refs": [{"msg_id": "m2", "part_id": "p2"}]},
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
                                {"claim_id": "C1", "statement": "total_log_size_in_bytes=209707008 observed", "status": "supported", "reason": "in p2", "evidence_refs": [{"msg_id": "m2", "part_id": "p2"}]},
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

            # 4. Legacy v5.2 stage checkpoint isolation: old v5.2 stage_ctx_sha must NOT match v5.3
            ckpt_file = root / "al" / "checkpoints" / f"ses_legacy_{al._sha256_bytes(json.dumps(msgs, sort_keys=True, ensure_ascii=False).encode('utf-8'))[:12]}.stages.json"
            ckpt_file.parent.mkdir(parents=True, exist_ok=True)
            ckpt_file.write_text(json.dumps({"stage_ctx_sha": "legacy_v52_sha", "initial_verify": {"ver_res": {"knowledge_verified": False}}}), encoding="utf-8")
            res_leg = store.record_from_session("ses_legacy", msgs, provenance_scope="evaluation", evaluation_scope="eval-v53")
            self.assertEqual(res_leg["outcome"], "admitted")


if __name__ == "__main__":
    unittest.main()
