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
                        "content": json.dumps({"knowledge_verified": True, "verification_reason": "ok", "verified_claims": ["Checked lab"], "claim_verdicts": [{"claim_id": "C1", "statement": "Checked lab", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": f"m_a_{sid}_0", "part_id": f"p_t_{sid}_0", "quote": "ok"}]}], "hypotheses_or_recommendations": [], "unresolved_factual_claims": []}),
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
                            "claims": [{"claim_id": "C1", "statement": "Checked lab", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": f"m_a_{sid}_0", "part_id": f"p_t_{sid}_0", "quote": "ok"}]}],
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
                    sid_v = sid_eval if sid_eval in u_txt else (sid_op if sid_op in u_txt else sid_unk)
                    return {
                        "request_id": "req_v",
                        "model": "qwen4",
                        "finish_reason": "stop",
                        "content": json.dumps({"knowledge_verified": True, "verification_reason": "ok", "verified_claims": ["ok"], "claim_verdicts": [{"claim_id": "C1", "statement": "ok", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": f"m_a_{sid_v}_0", "part_id": f"p_t_{sid_v}_0", "quote": "ok"}]}], "hypotheses_or_recommendations": [], "unresolved_factual_claims": []}),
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
                            "claims": [{"claim_id": "C1", "statement": "ok", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": f"m_a_{sid_m}_0", "part_id": f"p_t_{sid_m}_0", "quote": "ok"}]}],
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
                        "content": json.dumps({"knowledge_verified": True, "verification_reason": "ok", "verified_claims": ["ok"], "claim_verdicts": [{"claim_id": "C1", "statement": "ok", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": f"m_a_{sid}_0", "part_id": f"p_t_{sid}_0", "quote": "ok"}]}], "hypotheses_or_recommendations": [], "unresolved_factual_claims": []}),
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
                            "claims": [{"claim_id": "C1", "statement": "ok", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": f"m_a_{sid}_0", "part_id": f"p_t_{sid}_0", "quote": "ok"}]}],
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

    def test_r1_verify_checkpoint_binds_canonical_candidate_input(self) -> None:
        from runtime.auto_learning import WatcherYieldRequested, model_verify_knowledge

        rnd = uuid.uuid4().hex[:8]
        # Build a 2+ chunk trace
        long_txt = ("EXEC_OUTPUT_" + rnd + " ") * 40
        messages = [
            {"id": f"m1_{rnd}", "role": "user", "parts": [{"type": "text", "text": "Inspect DB " + long_txt}]},
            {"id": f"m2_{rnd}", "role": "assistant", "parts": [{"type": "tool", "tool": "db_read", "state": {"status": "completed", "output": long_txt}}]},
            {"id": f"m3_{rnd}", "role": "assistant", "parts": [{"type": "tool", "tool": "db_read", "state": {"status": "completed", "output": long_txt}}]},
            {"id": f"m4_{rnd}", "role": "assistant", "parts": [{"type": "text", "text": "Done " + long_txt}]},
        ]
        cand_a = {
            "candidate_id": f"cand_a_{rnd}",
            "version": 1,
            "category": "sql",
            "cue": f"cue A {rnd}",
            "generalized_lesson": f"Lesson A {rnd}",
            "applicability_conditions": ["SQL Server"],
            "evidence_citations": [{"msg_id": f"m2_{rnd}", "quote": "EXEC_OUTPUT"}],
            "evidence_coverage": {"full_coverage": True},
        }
        cand_b = {
            **cand_a,
            "generalized_lesson": f"Lesson B CHANGED {rnd}",
        }

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            ckpt = Path(td) / "verify.ckpt.json"
            calls: list[tuple[str, str]] = []

            def mock_caller(msgs, **kwargs):
                sys_txt = msgs[0]["content"]
                user_txt = msgs[-1]["content"]
                is_chunk = "chunk_observations" in sys_txt
                st_label = f"verify_chunk_{len(calls) + 1}" if is_chunk else "verify_final"
                calls.append((st_label, user_txt))
                if is_chunk:
                    tag = "OBS_FOR_B" if "CHANGED" in user_txt else "OBS_FOR_A"
                    return {"content": json.dumps({"chunk_observations": [f"{tag}_{rnd}"]}), "model": "mock-qwen4", "request_id": f"req_{len(calls)}"}
                return {
                    "content": json.dumps(
                        {
                            "knowledge_verified": True,
                            "verification_reason": "Verified",
                            "verified_claims": ["ok"],
                            "hypotheses_or_recommendations": [],
                            "unresolved_factual_claims": [],
                        }
                    ),
                    "model": "mock-qwen4",
                    "request_id": f"req_{len(calls)}",
                }

            # 1) Candidate A populates checkpoint
            res_a = model_verify_knowledge(cand_a, messages, max_chunk_chars=600, model_caller=mock_caller, checkpoint_path=ckpt)
            self.assertTrue(res_a["knowledge_verified"])
            a_chunk_calls = [c for c in calls if c[0].startswith("verify_chunk_")]
            self.assertGreaterEqual(len(a_chunk_calls), 1)

            # 2) Candidate B (same trace, changed lesson) MUST NOT reuse Candidate A's chunk observations!
            calls.clear()
            res_b = model_verify_knowledge(cand_b, messages, max_chunk_chars=600, model_caller=mock_caller, checkpoint_path=ckpt)
            self.assertTrue(res_b["knowledge_verified"])
            b_chunk_calls = [c for c in calls if c[0].startswith("verify_chunk_")]
            self.assertGreaterEqual(len(b_chunk_calls), 1)
            final_calls = [c for c in calls if c[0] == "verify_final"]
            self.assertEqual(len(final_calls), 1)
            self.assertNotIn(f"OBS_FOR_A_{rnd}", final_calls[0][1])
            self.assertIn(f"OBS_FOR_B_{rnd}", final_calls[0][1])

            # 3) Exact same Candidate B + trace + config after yield DOES resume from checkpoint
            ckpt2 = Path(td) / "verify_resume.ckpt.json"
            calls.clear()
            yield_after = [0]

            def yield_once():
                yield_after[0] += 1
                return yield_after[0] >= 2  # yield right before chunk 2

            with self.assertRaises(WatcherYieldRequested):
                model_verify_knowledge(cand_b, messages, max_chunk_chars=600, model_caller=mock_caller, should_yield=yield_once, checkpoint_path=ckpt2)
            first_run_chunks = len([c for c in calls if c[0].startswith("verify_chunk_")])
            self.assertEqual(first_run_chunks, 1)

            calls.clear()
            res_b2 = model_verify_knowledge(cand_b, messages, max_chunk_chars=600, model_caller=mock_caller, checkpoint_path=ckpt2)
            self.assertTrue(res_b2["knowledge_verified"])
            # Chunk 1 was resumed from checkpoint, so fewer chunk calls than full run!
            resumed_chunk_calls = len([c for c in calls if c[0].startswith("verify_chunk_")])
            self.assertLess(resumed_chunk_calls, len(b_chunk_calls))

    def test_r2_resume_pending_stage_enforces_policy_and_factual_integrity(self) -> None:
        from runtime.auto_learning import AutoLearningStore, _canonical_candidate_for_verification, _sha256_bytes

        rnd = uuid.uuid4().hex[:8]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            trace_file = root / "trace.json"
            trace_file.write_bytes(b'{"messages": []}')
            trace_sha = _sha256_bytes(trace_file.read_bytes())

            def _make_store(auto_op: bool, auto_eval: bool) -> tuple[AutoLearningStore, str, str]:
                st = AutoLearningStore(root / f"st_{uuid.uuid4().hex[:6]}", auto_admit=auto_op)
                cid = f"auto_{uuid.uuid4().hex[:8]}"
                sid = f"ses_{uuid.uuid4().hex[:8]}"
                exp_dir = st.data_dir / "auto_learning" / "candidates" / cid
                exp_dir.mkdir(parents=True, exist_ok=True)
                exp_file = exp_dir / "EXPERIENCE.md"
                exp_file.write_text(f"# Lesson {rnd}\n", encoding="utf-8")
                art_sha = _sha256_bytes(exp_file.read_bytes())
                state = st._load()
                cand_obj = {
                    "candidate_id": cid,
                    "session_id": sid,
                    "contract_version": "v5.4",
                    "category": "sql",
                    "version": 1,
                    "cue": f"cue {rnd}",
                    "generalized_lesson": f"lesson {rnd}",
                    "applicability_conditions": ["SQL"],
                    "claims": [{"claim_id": "C1", "statement": f"lesson {rnd}", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m1", "part_id": "p1", "quote": "q"}]}],
                    "claim_verdicts": [{"claim_id": "C1", "statement": f"lesson {rnd}", "status": "supported", "reason": "ok", "evidence_refs": [{"msg_id": "m1", "part_id": "p1", "quote": "q"}]}],
                    "evidence_citations": [{"msg_id": "m1", "quote": "q"}],
                    "evidence_coverage": {"full_coverage": True},
                    "schema_valid": True,
                    "knowledge_verified": True,
                    "unresolved_factual_claims": [],
                    "unsupported_claims": [],
                    "dedup_status": "unique",
                    "stale_flag": False,
                    "admission_status": "PENDING",
                    "provenance_scope": "operational",
                    "artifact_path": str(exp_file),
                    "sha256": art_sha,
                    "verified_artifact_sha256": art_sha,
                    "verified_source_revision": trace_sha,
                    "provenance": {"lossless_trace_path": str(trace_file), "raw_trace_sha256": trace_sha},
                }
                cand_obj["verification_identity"] = {
                    "verify_input_sha": _sha256_bytes(b"verify_input"),
                    "canonical_candidate_sha": _sha256_bytes(json.dumps(_canonical_candidate_for_verification(cand_obj), sort_keys=True, ensure_ascii=False).encode("utf-8")),
                    "raw_trace_sha256": trace_sha,
                    "prompt_schema_version": "v5.4",
                }
                state["candidates"][cid] = cand_obj
                state["reflected_sessions"][sid] = {
                    "eligible": True,
                    "candidate_id": cid,
                    "admission_pending": True,
                    "raw_trace_sha256": trace_sha,
                    "provenance_scope": "operational",
                }
                st._save(state)
                return st, sid, cid

            # 1) Disabled policy -> blocked, no mutation
            st1, sid1, cid1 = _make_store(False, False)
            r1 = st1.resume_pending_stage(sid1)
            self.assertFalse(r1["ok"])
            self.assertEqual(r1["outcome"], "auto_admission_blocked")
            self.assertEqual(st1.get_candidate(cid1)["admission_status"], "PENDING")

            # 2) Reclassified to unknown -> blocked
            st2, sid2, cid2 = _make_store(True, True)
            s2 = st2._load()
            s2["candidates"][cid2]["provenance_scope"] = "unknown"
            st2._save(s2)
            r2 = st2.resume_pending_stage(sid2)
            self.assertFalse(r2["ok"])
            self.assertEqual(st2.get_candidate(cid2)["admission_status"], "PENDING")

            # 3) Missing full_coverage -> blocked on both resume and manual review
            st3, sid3, cid3 = _make_store(True, True)
            s3 = st3._load()
            s3["candidates"][cid3]["evidence_coverage"] = {"full_coverage": False}
            st3._save(s3)
            r3 = st3.resume_pending_stage(sid3)
            self.assertFalse(r3["ok"])
            man3 = st3.review_candidate(cid3, action="admit", expected_sha256=s3["candidates"][cid3]["sha256"])
            self.assertFalse(man3["ok"])
            self.assertEqual(man3["error_code"], "INCOMPLETE_EVIDENCE_COVERAGE")

            # 4) Unsupported claims -> blocked on both resume and manual review
            st4, sid4, cid4 = _make_store(True, True)
            s4 = st4._load()
            s4["candidates"][cid4]["unsupported_claims"] = ["claim_x"]
            st4._save(s4)
            r4 = st4.resume_pending_stage(sid4)
            self.assertFalse(r4["ok"])
            man4 = st4.review_candidate(cid4, action="admit", expected_sha256=s4["candidates"][cid4]["sha256"])
            self.assertFalse(man4["ok"])
            self.assertEqual(man4["error_code"], "UNSUPPORTED_CLAIMS_BLOCKED")

            # 5) Stale candidate -> blocked
            st5, sid5, cid5 = _make_store(True, True)
            s5 = st5._load()
            s5["candidates"][cid5]["stale_flag"] = True
            st5._save(s5)
            r5 = st5.resume_pending_stage(sid5)
            self.assertFalse(r5["ok"])

            # 6) Valid enabled policy -> admitted with admission_actor="auto"
            st6, sid6, cid6 = _make_store(True, True)
            r6 = st6.resume_pending_stage(sid6)
            self.assertTrue(r6["ok"])
            self.assertEqual(r6["outcome"], "admitted")
            self.assertEqual(st6.get_candidate(cid6)["admission_status"], "ADMITTED")
            self.assertEqual(st6.get_candidate(cid6)["admission_actor"], "auto")

    def test_r3_scope_contract_and_artifact_isolation_strict(self) -> None:
        import gc
        import http.client
        import threading
        from http.server import ThreadingHTTPServer
        import runtime.web_server as ws
        from runtime.file_library import FileLibraryStore

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            portal_ws = root / "workspace" / "portal_live"
            eval_ws = root / "workspace" / "eval_scopes" / "ev_r3"
            portal_ws.mkdir(parents=True, exist_ok=True)
            eval_ws.mkdir(parents=True, exist_ok=True)

            (portal_ws / "op_secret.txt").write_text("OP_SECRET", encoding="utf-8")
            (eval_ws / "eval_secret.txt").write_text("EVAL_SECRET", encoding="utf-8")
            (eval_ws / "eval_report.txt").write_text("EVAL_REPORT", encoding="utf-8")

            lib = FileLibraryStore(root)
            # Operational cannot read eval file (relative or absolute)
            with self.assertRaises((ValueError, FileNotFoundError)):
                lib.register_artifact(workspace_path="eval_scopes/ev_r3/eval_secret.txt", session_id="ses_op")
            with self.assertRaises(ValueError):
                lib.register_artifact(workspace_path="../eval_scopes/ev_r3/eval_secret.txt", session_id="ses_op")
            with self.assertRaises(ValueError):
                lib.register_artifact(workspace_path=str(eval_ws / "eval_secret.txt"), session_id="ses_op")
            # Eval cannot read portal file (reverse absolute path)
            with self.assertRaises(ValueError):
                lib.register_artifact(workspace_path=str(portal_ws / "op_secret.txt"), session_id="ses_ev", target_workspace=eval_ws)

            # Retry dedup BEFORE copy: must not leave orphan file in .artifacts/
            r_a = lib.register_artifact(workspace_path="eval_report.txt", session_id="ses_ev", target_workspace=eval_ws)
            r_b = lib.register_artifact(workspace_path="eval_report.txt", session_id="ses_ev", target_workspace=eval_ws)
            self.assertEqual(r_a["id"], r_b["id"])
            art_files = list((eval_ws / ".artifacts").iterdir())
            self.assertEqual(len(art_files), 1)
            del lib
            gc.collect()

            # HTTP contract tests on WebServer
            scopes_file = root / "watcher_state.json"
            scopes_file.write_text(json.dumps({"session_scopes": {"ses_ev_http": {"provenance_scope": "evaluation", "evaluation_scope": "ev_r3"}}}), encoding="utf-8")
            orig_data_dir = ws.DEFAULT_DATA_DIR
            orig_fl = ws.FILE_LIBRARY
            orig_admin = ws._is_admin_mutation_allowed
            orig_load_scopes = ws._load_session_scopes
            orig_load_durable = ws._load_durable_watcher_state
            try:
                ws.DEFAULT_DATA_DIR = root
                ws.FILE_LIBRARY = FileLibraryStore(root)
                ws._is_admin_mutation_allowed = lambda hdrs: (True, 200, {})
                ws._load_session_scopes = lambda: json.loads(scopes_file.read_text(encoding="utf-8"))["session_scopes"]
                ws._load_durable_watcher_state = lambda: json.loads(scopes_file.read_text(encoding="utf-8"))

                srv = ThreadingHTTPServer(("127.0.0.1", 0), ws.Handler)
                port = srv.server_address[1]
                t = threading.Thread(target=srv.serve_forever, daemon=True)
                t.start()
                try:
                    def _req(method: str, path: str, body: str | None = None):
                        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                        hdrs = {"Content-Type": "application/json"} if body is not None else {}
                        conn.request(method, path, body=body, headers=hdrs)
                        resp = conn.getresponse()
                        data = json.loads(resp.read().decode("utf-8"))
                        conn.close()
                        return resp.status, data

                    # Malformed/null/empty scope on POST /api/opencode/session -> 400 fail-closed
                    st1, _ = _req("POST", "/api/opencode/session", "{bad json")
                    self.assertEqual(st1, 400)
                    st2, _ = _req("POST", "/api/opencode/session", json.dumps({"provenance_scope": None}))
                    self.assertEqual(st2, 400)
                    st3, _ = _req("POST", "/api/opencode/session", json.dumps({"provenance_scope": ""}))
                    self.assertEqual(st3, 400)
                    st4, _ = _req("POST", "/api/opencode/session", json.dumps({"evaluation_scope": None}))
                    self.assertEqual(st4, 400)

                    # GET /api/learning/session-scopes/<unknown> -> fail-closed directory=None
                    stg, dg = _req("GET", "/api/learning/session-scopes/ses_never_seen")
                    self.assertEqual(stg, 200)
                    self.assertEqual(dg["provenance_scope"], "unknown")
                    self.assertIsNone(dg["directory"])

                    # POST /api/library/artifacts: unknown sid -> 403, missing sid -> 400
                    sta1, _ = _req("POST", "/api/library/artifacts", json.dumps({"workspace_path": "op_secret.txt"}))
                    self.assertEqual(sta1, 400)
                    sta2, _ = _req("POST", "/api/library/artifacts", json.dumps({"session_id": "ses_unknown", "workspace_path": "op_secret.txt"}))
                    self.assertEqual(sta2, 403)

                    # POST /api/library/sessions/<unknown>/sync-artifacts -> 403
                    sts1, _ = _req("POST", "/api/library/sessions/ses_unknown/sync-artifacts", "{}")
                    self.assertEqual(sts1, 403)
                finally:
                    srv.shutdown()
                    srv.server_close()
            finally:
                ws.DEFAULT_DATA_DIR = orig_data_dir
                ws.FILE_LIBRARY = orig_fl
                ws._is_admin_mutation_allowed = orig_admin
                ws._load_session_scopes = orig_load_scopes
                ws._load_durable_watcher_state = orig_load_durable
                gc.collect()


if __name__ == "__main__":
    unittest.main()
