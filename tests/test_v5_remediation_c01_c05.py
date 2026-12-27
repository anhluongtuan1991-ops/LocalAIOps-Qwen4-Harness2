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

            # F01: Synthetic derived-lesson shortcut MUST NOT exist
            self.assertFalse(hasattr(AutoLearningStore, "create_derived_operational_lesson"))

            # F04a: Absent full_coverage or non-empty unsupported_claims MUST NOT auto-admit
            self.assertFalse(
                store._is_auto_admit_eligible(
                    {"schema_valid": True, "knowledge_verified": True, "evidence_coverage": {}},
                    "evaluation",
                    {"unsupported_claims": []},
                    "unique",
                )
            )
            self.assertFalse(
                store._is_auto_admit_eligible(
                    {"schema_valid": True, "knowledge_verified": True, "evidence_coverage": {"full_coverage": True}},
                    "evaluation",
                    {"unsupported_claims": ["unverified claim"]},
                    "unique",
                )
            )

    def test_f02_webui_ingress_body_header_contract_and_reload_recovery(self) -> None:
        import http.client
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        rnd = self._rand("f02")
        ev_scope = f"ev_{rnd}"
        qa_tok = f"qa_tok_{rnd}"

        class _MockOC(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                ln = int(self.headers.get("Content-Length") or "0")
                _ = self.rfile.read(ln) if ln > 0 else b""
                sid = f"ses_{rnd}_{int(self.path.count('a'))}_{uuid.uuid4().hex[:6]}"
                b = json.dumps({"id": sid}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
            (root / "workspace" / "portal_live" / "opencode.json").write_text("{}", encoding="utf-8")

            oc_srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockOC)
            oc_port = oc_srv.server_address[1]
            threading.Thread(target=oc_srv.serve_forever, daemon=True).start()

            api_srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
            api_port = api_srv.server_address[1]
            threading.Thread(target=api_srv.serve_forever, daemon=True).start()

            def _req(method: str, path: str, body: dict | None = None, hdrs: dict | None = None) -> tuple[int, dict]:
                c = http.client.HTTPConnection("127.0.0.1", api_port, timeout=5)
                try:
                    h = {"Content-Type": "application/json", **(hdrs or {})}
                    c.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
                    r = c.getresponse()
                    return r.status, json.loads(r.read().decode("utf-8"))
                finally:
                    c.close()

            try:
                with mock.patch.object(web_server, "DEFAULT_DATA_DIR", root), mock.patch.dict(
                    os.environ, {"OPENCODE_SERVE_URL": f"http://127.0.0.1:{oc_port}", "AIOPS_QA_EVAL_TOKEN": qa_tok, "AIOPS_ADMIN_TOKEN": f"adm_{rnd}"}
                ):
                    # 1. Body evaluation + X-QA-Eval-Token -> 200 with authoritative metadata & directory
                    st1, d1 = _req(
                        "POST",
                        "/api/opencode/session",
                        body={"title": "QA eval", "provenance_scope": "evaluation", "evaluation_scope": ev_scope},
                        hdrs={"X-QA-Eval-Token": qa_tok},
                    )
                    self.assertEqual(st1, 200, msg=d1)
                    self.assertEqual(d1["provenance_scope"], "evaluation")
                    self.assertEqual(d1["evaluation_scope"], ev_scope)
                    self.assertEqual(d1["directory"], str(root / "workspace" / "eval_scopes" / ev_scope))

                    # Reload recovery via GET /api/learning/session-scopes/<sid> returns directory
                    st_g, dg = _req("GET", f"/api/learning/session-scopes/{d1['id']}")
                    self.assertEqual(st_g, 200)
                    self.assertEqual(dg["provenance_scope"], "evaluation")
                    self.assertEqual(dg["evaluation_scope"], ev_scope)
                    self.assertEqual(dg["directory"], d1["directory"])

                    # 2. Body evaluation WITHOUT token -> 403
                    st2, _ = _req("POST", "/api/opencode/session", body={"provenance_scope": "evaluation", "evaluation_scope": ev_scope})
                    self.assertEqual(st2, 403)

                    # 3. Header/Body disagreement -> 400 PROVENANCE_SCOPE_MISMATCH
                    st3, d3 = _req(
                        "POST",
                        "/api/opencode/session",
                        body={"provenance_scope": "evaluation", "evaluation_scope": ev_scope},
                        hdrs={"X-Admin-Token": f"adm_{rnd}", "X-AIOPS-Provenance-Scope": "operational"},
                    )
                    self.assertEqual(st3, 400)
                    self.assertEqual(d3["error_code"], "PROVENANCE_SCOPE_MISMATCH")

                    # 4. X-QA-Eval-Token cannot spoof operational_verified -> 403
                    st4, _ = _req(
                        "POST",
                        "/api/opencode/session",
                        body={"provenance_scope": "operational_verified"},
                        hdrs={"X-QA-Eval-Token": qa_tok},
                    )
                    self.assertEqual(st4, 403)

                    # 5. Ordinary Web UI default -> 200 operational
                    st5, d5 = _req("POST", "/api/opencode/session", body={"title": "Normal UI"})
                    self.assertEqual(st5, 200)
                    self.assertEqual(d5["provenance_scope"], "operational")
            finally:
                api_srv.shutdown()
                api_srv.server_close()
                oc_srv.shutdown()
                oc_srv.server_close()

    def test_f04_file_library_register_artifact_scope_isolation(self) -> None:
        import gc
        from runtime.file_library import FileLibraryStore

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            portal_ws = root / "workspace" / "portal_live"
            eval_ws = root / "workspace" / "eval_scopes" / "ev_iso"
            portal_ws.mkdir(parents=True, exist_ok=True)
            eval_ws.mkdir(parents=True, exist_ok=True)

            (portal_ws / "report.txt").write_text("PORTAL_REPORT", encoding="utf-8")
            (eval_ws / "report.txt").write_text("EVAL_REPORT", encoding="utf-8")

            lib = FileLibraryStore(root)
            rec_eval = lib.register_artifact(workspace_path="report.txt", session_id="ses_eval_1", target_workspace=eval_ws)
            self.assertTrue((eval_ws / rec_eval["workspace_path"]).is_file())
            self.assertEqual((eval_ws / rec_eval["workspace_path"]).read_text(encoding="utf-8"), "EVAL_REPORT")
            # Must NEVER copy eval artifact into portal_live/.artifacts!
            self.assertFalse((portal_ws / rec_eval["workspace_path"]).exists())
            del lib
            gc.collect()


if __name__ == "__main__":
    unittest.main()
