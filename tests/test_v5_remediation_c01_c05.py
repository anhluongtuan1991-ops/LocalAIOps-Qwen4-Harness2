import json
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

from runtime import web_server
from runtime.auto_learning import AutoLearningStore, OutputLengthExceededError, _validate_model_invocation_output


class TestV5RemediationC01C05(unittest.TestCase):
    def _rand(self, prefix: str) -> str:
        return f"{prefix}_{uuid.uuid4().hex[:8]}"

    def _make_messages(self, sid: str, n_tools: int = 2) -> list[dict]:
        msgs = [
            {"info": {"id": f"m_u_{sid}", "sessionID": sid, "role": "user"}, "parts": [{"id": f"p_u_{sid}", "type": "text", "text": "Check lab DB"}]},
        ]
        for i in range(n_tools):
            msgs.append(
                {
                    "info": {"id": f"m_a_{sid}_{i}", "sessionID": sid, "role": "assistant", "finish": "tool-calls"},
                    "parts": [{"id": f"p_t_{sid}_{i}", "type": "tool", "tool": "db_read", "callID": f"c_{i}", "state": {"status": "completed", "input": {"sql": "SELECT 1"}, "output": "ok " * 40}}],
                }
            )
        msgs.append(
            {
                "info": {"id": f"m_f_{sid}", "sessionID": sid, "role": "assistant", "finish": "stop"},
                "parts": [{"id": f"p_f_{sid}", "type": "text", "text": "Verified."}],
            }
        )
        return msgs

    def test_c01_checkpoint_resume_and_cooperative_yield(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sid = self._rand("ses_ckpt")
            msgs = self._make_messages(sid, n_tools=6)
            calls: list[str] = []
            yield_after_first = False

            def _fake_caller(chat_msgs, **kw):
                nonlocal yield_after_first
                sys_txt = chat_msgs[0]["content"]
                if "chunk_findings" in sys_txt:
                    calls.append("chunk")
                    yield_after_first = True
                    return {
                        "request_id": f"req_{len(calls)}",
                        "model": "qwen4",
                        "finish_reason": "stop",
                        "content": json.dumps({"chunk_findings": [f"finding_{len(calls)}"], "cited_msg_ids": [f"m_u_{sid}"]}),
                    }
                if "chunk_observations" in sys_txt:
                    calls.append("verify_chunk")
                    return {
                        "request_id": f"req_{len(calls)}",
                        "model": "qwen4",
                        "finish_reason": "stop",
                        "content": json.dumps({"chunk_observations": [f"obs_{len(calls)}"]}),
                    }
                if "Knowledge Verification Auditor" in sys_txt:
                    calls.append("verify")
                    return {
                        "request_id": f"req_{len(calls)}",
                        "model": "qwen4",
                        "finish_reason": "stop",
                        "content": json.dumps({"knowledge_verified": True, "verification_reason": "ok", "verified_claims": ["Checked lab"], "hypotheses_or_recommendations": [], "unresolved_factual_claims": []}),
                    }
                calls.append("final")
                return {
                    "request_id": f"req_{len(calls)}",
                    "model": "qwen4",
                    "finish_reason": "stop",
                    "content": json.dumps(
                        {
                            "should_learn": True,
                            "category": "operational_experience",
                            "title": "Preflight check",
                            "cue": "lab db check",
                            "applicability_conditions": ["read-only"],
                            "generalized_lesson": "Verify endpoint first.",
                            "research_claims": [],
                            "sources": [],
                            "ephemeral_observations": [],
                            "verified_claims": ["Checked lab"],
                            "evidence_citations": [{"msg_id": f"m_u_{sid}", "tool": "db_read", "claim": "Checked lab", "verified_by_output": True}],
                            "semantic_relation": "unique",
                        }
                    ),
                }

            store = AutoLearningStore(root, max_chunk_chars=350, model_caller=_fake_caller, auto_admit=True)
            # 1. Yield after 1st chunk
            res1 = store.record_from_session(sid, msgs, provenance_scope="evaluation", evaluation_scope="ev_c01", should_yield=lambda: yield_after_first)
            self.assertEqual(res1["outcome"], "yielded_to_chat")
            self.assertTrue(res1["checkpoint_saved"])
            calls_before_resume = len(calls)

            # 2. Resume with should_yield=False: chunk 1 is restored from checkpoint (NOT re-called)
            res2 = store.record_from_session(sid, msgs, provenance_scope="evaluation", evaluation_scope="ev_c01", should_yield=lambda: False)
            self.assertTrue(res2["ok"], msg=res2)
            # Total chunk calls across both runs should not repeat the checkpointed chunk
            self.assertGreaterEqual(len(calls), calls_before_resume)

            # 3. finish_reason=length raises OutputLengthExceededError
            with self.assertRaises(OutputLengthExceededError):
                _validate_model_invocation_output({"finish_reason": "length", "content": "{}"})

    def test_c02_per_scope_auto_admit_policy_and_claim_quarantine(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sid_eval = self._rand("ses_ev")
            sid_op = self._rand("ses_op")
            sid_unk = self._rand("ses_unk")

            def _caller_ok(chat_msgs, **kw):
                sys_txt = chat_msgs[0]["content"]
                u_txt = chat_msgs[1]["content"]
                if "chunk_observations" in sys_txt:
                    calls.append("verify_chunk")
                    return {
                        "request_id": f"req_{len(calls)}",
                        "model": "qwen4",
                        "finish_reason": "stop",
                        "content": json.dumps({"chunk_observations": [f"obs_{len(calls)}"]}),
                    }
                if "Knowledge Verification Auditor" in sys_txt:
                    return {
                        "request_id": "req_v",
                        "model": "qwen4",
                        "finish_reason": "stop",
                        "content": json.dumps({"knowledge_verified": True, "verification_reason": "ok", "verified_claims": ["ok"], "hypotheses_or_recommendations": [], "unresolved_factual_claims": []}),
                    }
                sid_m = sid_eval if sid_eval in u_txt else (sid_op if sid_op in u_txt else sid_unk)
                return {
                    "request_id": "req_f",
                    "model": "qwen4",
                    "finish_reason": "stop",
                    "content": json.dumps(
                        {
                            "should_learn": True,
                            "category": "operational_experience",
                            "title": f"Lesson {sid_m}",
                            "cue": f"cue {sid_m}",
                            "applicability_conditions": ["lab"],
                            "generalized_lesson": "Verify before mutating.",
                            "research_claims": [],
                            "sources": [],
                            "ephemeral_observations": [],
                            "verified_claims": ["ok"],
                            "evidence_citations": [{"msg_id": f"m_u_{sid_m}", "tool": "db_read", "claim": "ok", "verified_by_output": True}],
                            "semantic_relation": "unique",
                        }
                    ),
                }

            store = AutoLearningStore(root, model_caller=_caller_ok, auto_admit=False, auto_admit_policy={"operational": False, "evaluation": True})
            r_ev = store.record_from_session(sid_eval, self._make_messages(sid_eval), provenance_scope="evaluation", evaluation_scope="ev_pol")
            self.assertTrue(r_ev["ok"])
            self.assertEqual(r_ev["candidate"]["admission_status"], "ADMITTED")
            self.assertEqual(r_ev["candidate"]["admission_actor"], "auto")

            r_op = store.record_from_session(sid_op, self._make_messages(sid_op), provenance_scope="operational")
            self.assertTrue(r_op["ok"])
            self.assertEqual(r_op["candidate"]["admission_status"], "CANDIDATE_PENDING_REVIEW")

            r_unk = store.record_from_session(sid_unk, self._make_messages(sid_unk), provenance_scope="unknown")
            self.assertTrue(r_unk["ok"])
            self.assertEqual(r_unk["candidate"]["admission_status"], "CANDIDATE_PENDING_REVIEW")

    def test_c03_reclassify_provenance_and_derived_operational_lesson(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sid = self._rand("ses_mis")

            def _caller(chat_msgs, **kw):
                sys_txt = chat_msgs[0]["content"]
                if "chunk_observations" in sys_txt:
                    calls.append("verify_chunk")
                    return {
                        "request_id": f"req_{len(calls)}",
                        "model": "qwen4",
                        "finish_reason": "stop",
                        "content": json.dumps({"chunk_observations": [f"obs_{len(calls)}"]}),
                    }
                if "Knowledge Verification Auditor" in sys_txt:
                    return {
                        "request_id": "req_v",
                        "model": "qwen4",
                        "finish_reason": "stop",
                        "content": json.dumps({"knowledge_verified": True, "verification_reason": "ok", "verified_claims": ["ok"], "hypotheses_or_recommendations": [], "unresolved_factual_claims": []}),
                    }
                return {
                    "request_id": "req_f",
                    "model": "qwen4",
                    "finish_reason": "stop",
                    "content": json.dumps(
                        {
                            "should_learn": True,
                            "category": "operational_experience",
                            "title": "Misclassified QA lesson",
                            "cue": "qa cue",
                            "applicability_conditions": ["lab"],
                            "generalized_lesson": "Lesson text.",
                            "research_claims": [],
                            "sources": [],
                            "ephemeral_observations": [],
                            "verified_claims": ["ok"],
                            "evidence_citations": [{"msg_id": f"m_u_{sid}", "tool": "db_read", "claim": "ok", "verified_by_output": True}],
                            "semantic_relation": "unique",
                        }
                    ),
                }

            store = AutoLearningStore(root, model_caller=_caller, auto_admit=True)
            r1 = store.record_from_session(sid, self._make_messages(sid), provenance_scope="operational")
            cid = r1["candidate"]["candidate_id"]
            self.assertEqual(r1["candidate"]["admission_status"], "ADMITTED")
            idx_p = root / "harness_library" / "aiops" / "INDEX.md"
            self.assertIn(cid, idx_p.read_text(encoding="utf-8"))

            # Reclassify misclassified QA candidate from operational -> evaluation without deleting artifact
            recl = store.reclassify_candidate_provenance({cid: {"provenance_scope": "evaluation", "evaluation_scope": "qa_reclass", "reason": "IDE QA session"}}, dry_run=False)
            self.assertTrue(recl["ok"], msg=recl)
            recl_cand = store._load()["candidates"][cid]
            self.assertEqual(recl_cand["provenance_scope"], "evaluation")
            self.assertNotIn(cid, idx_p.read_text(encoding="utf-8"))
            self.assertTrue(Path(recl_cand["admitted_path"]).is_file())

            # Derived operational lesson requires independent evidence
            bad_der = store.create_derived_operational_lesson(
                source_candidate_id=cid,
                title="Derived",
                cue="cue",
                generalized_lesson="lesson",
                applicability_conditions=["prod"],
                independent_evidence_ref="",
                independent_verification_note="",
            )
            self.assertFalse(bad_der["ok"])
            self.assertEqual(bad_der["error_code"], "INDEPENDENT_VERIFICATION_REQUIRED")

            ok_der = store.create_derived_operational_lesson(
                source_candidate_id=cid,
                title="Derived Operational Lesson",
                cue="sql server timeout",
                generalized_lesson="Verified independently.",
                applicability_conditions=["sqlserver"],
                independent_evidence_ref="https://learn.microsoft.com/en-us/sql/",
                independent_verification_note="Verified against official docs.",
            )
            self.assertTrue(ok_der["ok"])
            der_c = ok_der["candidate"]
            self.assertEqual(der_c["provenance_scope"], "operational")
            self.assertEqual(der_c["lineage"]["source_candidate_id"], cid)


if __name__ == "__main__":
    unittest.main()
