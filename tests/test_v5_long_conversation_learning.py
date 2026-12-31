import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import runtime.auto_learning as al


def _make_long_trace(
    *,
    prefix_fact: str,
    middle_fact: str,
    tail_fact: str,
    filler_chars_per_part: int = 120_000,
) -> list[dict]:
    """Build a multi-message lossless trace with Vietnamese Unicode, SQL, JSON, and facts at start/middle/end."""
    sql_block = (
        "SELECT d.name, d.recovery_model_desc, ls.used_log_space_in_bytes "
        "FROM sys.databases d CROSS APPLY sys.dm_db_log_space_usage ls "
        "WHERE d.name = N'BệnhÁn_175';"
    )
    filler = ("Tiếng Việt có dấu — JSON {\"k\": \"v\", \"sql\": \"" + sql_block + "\"}\n") * max(
        1, filler_chars_per_part // 120
    )
    return [
        {
            "info": {"id": "msg_01", "role": "user"},
            "parts": [{"id": "prt_01", "type": "text", "text": f"Khởi đầu: {prefix_fact}\n{filler[:3000]}"}],
        },
        {
            "info": {"id": "msg_02", "role": "assistant", "finish": "tool-calls"},
            "parts": [
                {
                    "id": "prt_02",
                    "type": "tool",
                    "tool": "db_read",
                    "state": {
                        "status": "completed",
                        "input": {"endpoint_id": "ep_lab", "sql": sql_block},
                        "output": f"START_BLOCK\n{filler}\nMID_FACT: {middle_fact}\n{filler}",
                    },
                }
            ],
        },
        {
            "info": {"id": "msg_03", "role": "assistant", "finish": "stop"},
            "parts": [
                {
                    "id": "prt_03",
                    "type": "text",
                    "text": f"Kết luận cuối phiên: {tail_fact}",
                }
            ],
        },
    ]


class TestV5LongConversationLearning(unittest.TestCase):
    def test_l01_budget_enforcement_before_provider_call(self) -> None:
        """_invoke_model_with_budget must enforce full prompt + output_reserve against context_limit."""
        called = [0]

        def never_called(messages, **kwargs):
            called[0] += 1
            return {"content": "{}", "finish_reason": "stop"}

        with mock.patch.object(
            al,
            "get_runtime_context_capability",
            return_value={"context_limit": 1200, "output_reserve": 400},
        ), mock.patch.object(
            al,
            "count_chat_tokens",
            return_value={"mode": "EXACT", "tokens": 1500},
        ):
            msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "word " * 1500}]
            with self.assertRaises(al.ContextBudgetExceededError):
                al._invoke_model_with_budget(never_called, msgs, stage="reflection_final", max_tokens=400)
        self.assertEqual(called[0], 0)

    def test_l01_json_repair_no_silent_12000_truncation_and_error_distinction(self) -> None:
        """JSON repair preserves >12000 char raw_output when within budget, and distinguishes finish=stop invalid JSON vs escalation->invalid."""
        big_bad = '{"should_learn": true, "pad": "' + ("A" * 16000) + '", BAD_JSON'
        seen_repair_len = [0]

        def caller_repair(messages, **kwargs):
            sys_p = messages[0]["content"]
            usr_p = messages[1]["content"]
            if "Repair the malformed JSON" in sys_p:
                u = json.loads(usr_p)
                seen_repair_len[0] = len(u["raw_output"])
                self.assertIn("raw_output_sha256", u)
                return {"content": json.dumps({"should_learn": False, "skip_reason": "repaired"}), "finish_reason": "stop"}
            return {"content": big_bad, "finish_reason": "stop"}

        ckpt: dict = {}
        parsed, invs = al._invoke_and_validate_with_repair(
            caller_repair,
            [{"role": "system", "content": "reflect"}, {"role": "user", "content": "trace"}],
            stage="reflection_final",
            input_sha="abc",
            expected_keys=("should_learn",),
            checkpoint_state=ckpt,
        )
        self.assertFalse(parsed["should_learn"])
        self.assertGreater(seen_repair_len[0], 15000, "Silent [:12000] truncation must not occur within budget")
        self.assertEqual(len(invs), 2)

        # Length escalation followed by invalid JSON on escalated call -> enters json_repair cleanly
        seq = [0]

        def caller_esc_then_bad(messages, **kwargs):
            seq[0] += 1
            if seq[0] == 1:
                return {"content": "{", "finish_reason": "length"}
            if seq[0] == 2:
                return {"content": "{bad_json_on_stop", "finish_reason": "stop"}
            return {"content": json.dumps({"should_learn": False}), "finish_reason": "stop"}

        parsed2, invs2 = al._invoke_and_validate_with_repair(
            caller_esc_then_bad,
            [{"role": "system", "content": "reflect"}, {"role": "user", "content": "trace"}],
            stage="reflection_chunk_1",
            input_sha="def",
            expected_keys=("should_learn",),
            checkpoint_state={},
        )
        self.assertFalse(parsed2["should_learn"])
        self.assertEqual([i["stage"] for i in invs2], ["reflection_chunk_1", "reflection_chunk_1_escalated", "reflection_chunk_1_json_repair"])

    def test_l01_l03_574k_plus_1m_lossless_reconstruct_and_atomic_last_chunk_resume(self) -> None:
        """Reproduce >574k char single trace (>=1M chars across 2 traces) with facts at start/mid/end + crash on last chunk."""
        msgs_580k = _make_long_trace(
            prefix_fact="PREFIX_FACT_ALPHA",
            middle_fact="MIDDLE_FACT_BETA",
            tail_fact="TAIL_FACT_GAMMA",
            filler_chars_per_part=290_000,
        )
        raw_json_len = len(json.dumps(msgs_580k, ensure_ascii=False))
        self.assertGreater(raw_json_len, 574_000)

        full_trace, v_mids, v_pids, auth_ok = al._build_lossless_trace(msgs_580k)
        self.assertTrue(auth_ok)
        self.assertEqual(v_mids, {"msg_01", "msg_02", "msg_03"})
        self.assertEqual(v_pids, {"prt_01", "prt_02", "prt_03"})

        chunks = al._chunk_lossless_trace(full_trace, max_chunk_chars=48_000)
        self.assertGreaterEqual(len(chunks), 12)
        reconstructed = al.reconstruct_lossless_trace(chunks)
        self.assertEqual(
            hashlib.sha256(json.dumps(reconstructed, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest(),
            hashlib.sha256(json.dumps(full_trace, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest(),
        )

        # Simulate crash/yield right when the LAST chunk (reflection_final) is in-flight!
        with tempfile.TemporaryDirectory() as td:
            ckpt_path = Path(td) / "ses_580k.ckpt.json"
            yield_on_final = [True]
            chunk_calls = [0]
            final_calls = [0]

            def caller(messages, **kwargs):
                sys_p = messages[0]["content"]
                if "reading a multi-chunk lossless session trace" in sys_p:
                    chunk_calls[0] += 1
                    return {
                        "content": json.dumps({
                            "chunk_findings": [f"Finding_{chunk_calls[0]}"],
                            "cited_msg_ids": ["msg_02"],
                        }),
                        "finish_reason": "stop",
                        "prompt_tokens": 1000,
                        "completion_tokens": 80,
                    }
                final_calls[0] += 1
                return {
                    "content": json.dumps({
                        "should_learn": True,
                        "category": "sql_optimization",
                        "title": "SQL Server DMV Log Space",
                        "cue": "Use sys.dm_db_log_space_usage for OpsLabDB",
                        "applicability_conditions": ["SQL Server 2022"],
                        "generalized_lesson": "Observed PREFIX_FACT_ALPHA, MIDDLE_FACT_BETA, TAIL_FACT_GAMMA.",
                        "claims": [{"claim_id": "C1", "statement": "PREFIX_FACT_ALPHA", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_01", "part_id": "prt_01", "quote": "PREFIX_FACT_ALPHA"}]}],
                        "evidence_citations": [
                            {"msg_id": "msg_01", "part_id": "prt_01", "claim": "PREFIX_FACT_ALPHA", "verified_by_output": True},
                            {"msg_id": "msg_02", "part_id": "prt_02", "claim": "MIDDLE_FACT_BETA", "verified_by_output": True},
                            {"msg_id": "msg_03", "part_id": "prt_03", "claim": "TAIL_FACT_GAMMA", "verified_by_output": True},
                        ],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }),
                    "finish_reason": "stop",
                    "prompt_tokens": 2000,
                    "completion_tokens": 200,
                }

            def should_yield():
                # Yield ONLY when we reach the last chunk (all non-last chunks done)
                if yield_on_final[0] and ckpt_path.is_file():
                    ck = json.loads(ckpt_path.read_text(encoding="utf-8"))
                    if len(ck.get("pending_chunks") or []) == 1:
                        yield_on_final[0] = False
                        return True
                return False

            with self.assertRaises(al.WatcherYieldRequested):
                al.model_reflect_session(
                    "ses_580k",
                    msgs_580k,
                    max_chunk_chars=48_000,
                    model_caller=caller,
                    should_yield=should_yield,
                    checkpoint_path=ckpt_path,
                )
            ck_mid = json.loads(ckpt_path.read_text(encoding="utf-8"))
            self.assertEqual(len(ck_mid["pending_chunks"]), 1, "Last chunk MUST remain in pending_chunks on yield/crash")
            self.assertGreaterEqual(len(ck_mid.get("full_findings_archive") or []), 11)
            calls_before_resume = chunk_calls[0]

            # Resume: must NOT re-run completed chunks, and must complete final synthesis!
            res = al.model_reflect_session(
                "ses_580k",
                msgs_580k,
                max_chunk_chars=48_000,
                model_caller=caller,
                should_yield=lambda: False,
                checkpoint_path=ckpt_path,
            )
            self.assertTrue(res["eligible"])
            self.assertEqual(chunk_calls[0], calls_before_resume, "Completed chunks must not be re-run on resume")
            self.assertEqual(final_calls[0], 1)
            self.assertTrue(res["evidence_coverage"]["full_coverage"])

            # Calling reflect again with finished checkpoint must return cached final_parsed without calling model!
            res2 = al.model_reflect_session(
                "ses_580k",
                msgs_580k,
                max_chunk_chars=48_000,
                model_caller=caller,
                should_yield=lambda: False,
                checkpoint_path=ckpt_path,
            )
            self.assertTrue(res2["eligible"])
            self.assertEqual(final_calls[0], 1)

    def test_l01_proactive_prior_notes_consolidation_before_overflow(self) -> None:
        """When prior_notes pushes request over available_input, proactive consolidation triggers before overflow while archiving full notes."""
        msgs = _make_long_trace(
            prefix_fact="P1",
            middle_fact="M1",
            tail_fact="T1",
            filler_chars_per_part=2500,
        )
        consolidate_calls = [0]

        def caller(messages, **kwargs):
            sys_p = messages[0]["content"]
            if "Consolidate/summarize" in sys_p:
                consolidate_calls[0] += 1
                return {"content": json.dumps({"summary_items": ["compact_note"]}), "finish_reason": "stop"}
            if "reading a multi-chunk lossless session trace" in sys_p:
                return {
                    "content": json.dumps({
                        "chunk_findings": ["Detailed finding " + ("X" * 400)],
                        "cited_msg_ids": ["msg_02"],
                    }),
                    "finish_reason": "stop",
                }
            return {
                "content": json.dumps({
                    "should_learn": False,
                    "skip_reason": "no_new_pattern",
                }),
                "finish_reason": "stop",
            }

        with tempfile.TemporaryDirectory() as td:
            ckpt = Path(td) / "proactive.ckpt.json"
            with mock.patch.object(
                al,
                "get_runtime_context_capability",
                return_value={"context_limit": 20000, "output_reserve": 16384},
            ):
                res = al.model_reflect_session(
                    "ses_pro",
                    msgs,
                    max_chunk_chars=1200,
                    model_caller=caller,
                    checkpoint_path=ckpt,
                )
            self.assertFalse(res["eligible"])
            self.assertEqual(res["reason"], "no_new_pattern")
            self.assertGreaterEqual(consolidate_calls[0], 1, "Proactive consolidation must trigger before provider overflow")

    def test_l03_a_to_b_scoped_reuse_with_different_host_and_wording(self) -> None:
        """L03: End-to-end A->B learning in evaluation scope with different host/wording and negative scope isolation."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            msgs_a = _make_long_trace(
                prefix_fact="DBCC SQLPERF(LOGSPACE) blocked by AST",
                middle_fact="sys.dm_db_log_space_usage returned 12.4% on ep_0e752282",
                tail_fact="Use sys.dm_db_log_space_usage for SQL Server log usage",
                filler_chars_per_part=25_000,
            )

            def caller(messages, **kwargs):
                sys_p = messages[0]["content"]
                if "reading a multi-chunk lossless session trace" in sys_p:
                    return {"content": json.dumps({"chunk_findings": ["DBCC blocked; DMV worked"], "cited_msg_ids": ["msg_02"]}), "finish_reason": "stop", "request_id": "rc"}
                if "Knowledge Verification Auditor" in sys_p:
                    if "inspecting a chunk" in sys_p:
                        return {"content": json.dumps({"chunk_observations": ["Verified DMV output"]}), "finish_reason": "stop", "request_id": "rvc"}
                    return {
                        "content": json.dumps({
                            "knowledge_verified": True,
                            "verification_reason": "Verified against lossless trace",
                            "verified_claims": ["sys.dm_db_log_space_usage works under db_read"],
                            "claim_verdicts": [{"claim_id": "C1", "statement": "sys.dm_db_log_space_usage works under db_read", "status": "supported", "reason": "Verified in trace", "evidence_refs": [{"msg_id": "msg_02", "part_id": "prt_02", "quote": "12.4%"}]}],
                            "hypotheses_or_recommendations": [],
                            "unresolved_factual_claims": [],
                        }),
                        "finish_reason": "stop",
                        "request_id": "rv",
                    }
                return {
                    "content": json.dumps({
                        "should_learn": True,
                        "category": "sql_optimization",
                        "title": "SQL Server Log Usage via DMV",
                        "cue": "Check transaction log space without DBCC",
                        "applicability_conditions": ["SQL Server read-only db_read"],
                        "generalized_lesson": "Query sys.dm_db_log_space_usage instead of DBCC SQLPERF(LOGSPACE).",
                        "claims": [{"claim_id": "C1", "statement": "sys.dm_db_log_space_usage works under db_read", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_02", "part_id": "prt_02", "quote": "12.4%"}]}],
                        "evidence_citations": [{"msg_id": "msg_02", "part_id": "prt_02", "claim": "DMV returned 12.4%", "verified_by_output": True}],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }),
                    "finish_reason": "stop",
                    "request_id": "rr",
                }

            store = al.AutoLearningStore(root, max_chunk_chars=20_000, model_caller=caller, auto_admit=True)
            store.auto_admit_policy["evaluation"] = True
            res_a = store.record_from_session(
                "ses_a_eval",
                msgs_a,
                provenance_scope="evaluation",
                evaluation_scope="l03-scope-1",
            )
            self.assertTrue(res_a["ok"])
            self.assertEqual(res_a["outcome"], "admitted")
            cid = res_a["candidate"]["candidate_id"]

            # Negative scope check: operational INDEX.md must NOT contain evaluation candidate
            op_idx = root / "harness_library" / "aiops" / "INDEX.md"
            if op_idx.is_file():
                self.assertNotIn(cid, op_idx.read_text(encoding="utf-8"))

            # B in same evaluation scope reads A's EXPERIENCE.md via read tool -> assessment records APPLIED
            exp_path = Path(res_a["candidate"]["admitted_path"])
            self.assertTrue(exp_path.is_file())
            exp_text = exp_path.read_text(encoding="utf-8")
            msgs_b = [
                {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "Measure transaction log space on ep_hinno_sql"}]},
                {
                    "info": {"id": "m2", "role": "assistant", "finish": "stop"},
                    "parts": [
                        {"id": "p2", "type": "tool", "tool": "read", "state": {"status": "completed", "input": {"filePath": str(exp_path)}, "output": exp_text}},
                        {"id": "p3", "type": "tool", "tool": "db_read", "state": {"status": "completed", "input": {"endpoint_id": "ep_hinno_sql", "sql": "SELECT * FROM sys.dm_db_log_space_usage;"}, "output": "used_log_space_in_percent=8.1"}},
                        {"id": "p4", "type": "text", "text": "Used log space on ep_hinno_sql is 8.1%."},
                    ],
                },
            ]

            def assess_caller(messages, **kwargs):
                return {
                    "content": json.dumps({
                        "application_status": "APPLIED",
                        "demonstrated_benefit": True,
                        "assessment_reason": "Read A's experience and queried sys.dm_db_log_space_usage on ep_hinno_sql.",
                        "cited_evidence": [
                            {"msg_id": "m2", "part_id": "p3", "tool": "db_read", "claim": "Queried sys.dm_db_log_space_usage"}
                        ],
                    }),
                    "finish_reason": "stop",
                    "request_id": "ra",
                }

            store.model_caller = assess_caller
            ass = store.assess_session_retrievals("ses_b_eval", msgs_b)
            self.assertEqual(len(ass), 1)
            self.assertEqual(ass[0]["application_status"], "APPLIED")

    def test_q1_json_repair_refuses_prefix_truncation_when_exceeding_budget(self) -> None:
        """Q1: When raw_output exceeds repair budget, MUST NOT send truncated prefix and accept should_learn=false."""
        long_raw = '{"should_learn": true, "pad": "' + ("X" * 13000) + '", "tail": "TAIL_FACT_CRITICAL" BAD'
        repair_called = [0]

        def caller(messages, **kwargs):
            sys_p = messages[0]["content"]
            if "Repair the malformed JSON" in sys_p:
                repair_called[0] += 1
                return {"content": json.dumps({"should_learn": False}), "finish_reason": "stop"}
            return {"content": long_raw, "finish_reason": "stop"}

        ckpt: dict = {}
        with mock.patch.object(
            al,
            "get_runtime_context_capability",
            return_value={"context_limit": 1200, "output_reserve": 400},
        ):
            with self.assertRaises(al.OutputLengthExceededError):
                al._invoke_and_validate_with_repair(
                    caller,
                    [{"role": "system", "content": "reflect"}, {"role": "user", "content": "short"}],
                    stage="reflection_final",
                    input_sha="q1_sha",
                    expected_keys=("should_learn",),
                    checkpoint_state=ckpt,
                )
        self.assertEqual(repair_called[0], 0, "Must not call repair with truncated prefix")
        self.assertEqual(ckpt["pending_invocation"]["raw_output"], long_raw)
        self.assertIn("raw_output_sha256", ckpt["pending_invocation"])

    def test_q2_q3_invalid_json_bounded_recovery_and_strict_schema_cache_guard(self) -> None:
        """Q2 & Q3: expected_keys rejects {'unexpected': true}; invalid finish=stop JSON splits/fails boundedly; invalid finished ckpt is rejected."""
        # Q3a: expected_keys rejects {"unexpected": true}
        with self.assertRaises(al.InvalidModelOutputError):
            al._validate_model_invocation_output(
                {"content": '{"unexpected": true}', "finish_reason": "stop"},
                expected_keys=("should_learn",),
            )

        # Q2: both initial and repair return "not json" with finish=stop -> terminal InvalidModelOutputError (not no_learning)
        msgs = _make_long_trace(prefix_fact="P", middle_fact="M", tail_fact="T", filler_chars_per_part=200)
        calls = [0]

        def always_bad(messages, **kwargs):
            calls[0] += 1
            return {"content": "not json", "finish_reason": "stop", "request_id": f"b_{calls[0]}"}

        with tempfile.TemporaryDirectory() as td:
            ckpt = Path(td) / "bad.ckpt.json"
            with self.assertRaises(al.InvalidModelOutputError):
                al.model_reflect_session("ses_q2", msgs, max_chunk_chars=50_000, model_caller=always_bad, checkpoint_path=ckpt)
            self.assertLessEqual(calls[0], 6, "Must fail boundedly without infinite retries")

        # Q3b: Invalid finished checkpoint (reflect_finished=True with missing required fields) MUST NOT be reused!
        with tempfile.TemporaryDirectory() as td:
            ckpt_bad = Path(td) / "bad_fin.ckpt.json"
            full_t, _, _, _ = al._build_lossless_trace(msgs)
            raw_sha = al._sha256_text(json.dumps(msgs, sort_keys=True, ensure_ascii=False))
            ckpt_bad.write_text(
                json.dumps({
                    "raw_trace_sha": raw_sha,
                    "reflect_input_sha": "ignored_will_recheck",
                    "pending_chunks": [],
                    "reflect_finished": True,
                    "final_parsed": {"unexpected": True},
                }),
                encoding="utf-8",
            )
            synth_calls = [0]

            def good_caller(messages, **kwargs):
                synth_calls[0] += 1
                return {"content": json.dumps({"should_learn": False, "skip_reason": "fresh_run"}), "finish_reason": "stop"}

            res = al.model_reflect_session("ses_q3b", msgs, max_chunk_chars=50_000, model_caller=good_caller, checkpoint_path=ckpt_bad)
            self.assertEqual(res["reason"], "fresh_run")
            self.assertGreaterEqual(synth_calls[0], 1)

    def test_q4_l03_single_session_1m_chars_contradicting_evidence_and_archive_index(self) -> None:
        """L03 & Q4: Single session >= 1,000,000 chars with scattered facts & contradicting evidence; proactive consolidation exposes archived_findings_index."""
        msgs_1m = _make_long_trace(
            prefix_fact="COND_ONLY_SQL2022",
            middle_fact="CONTRADICT_DBCC_DENIED_ON_READONLY",
            tail_fact="USE_DMV_LOG_SPACE_USAGE",
            filler_chars_per_part=520_000,
        )
        raw_len = len(json.dumps(msgs_1m, ensure_ascii=False))
        self.assertGreaterEqual(raw_len, 1_000_000, f"Single session must be >=1M chars, got {raw_len}")

        seen_archive_index = [False]
        extracted_facts: list[str] = []

        def dynamic_caller(messages, **kwargs):
            sys_p = messages[0]["content"]
            usr_p = messages[1]["content"]
            if "Consolidate/summarize" in sys_p:
                u = json.loads(usr_p)
                items_txt = json.dumps(u.get("items") or [], ensure_ascii=False)
                kept = [tok for tok in ("COND_ONLY_SQL2022", "CONTRADICT_DBCC_DENIED_ON_READONLY") if tok in items_txt]
                return {"content": json.dumps({"summary_items": kept or ["condensed"]}), "finish_reason": "stop"}
            if "reading a multi-chunk lossless session trace" in sys_p:
                u = json.loads(usr_p)
                chunk_txt = json.dumps(u.get("trace_chunk") or [], ensure_ascii=False)
                found = [tok for tok in ("COND_ONLY_SQL2022", "CONTRADICT_DBCC_DENIED_ON_READONLY", "USE_DMV_LOG_SPACE_USAGE") if tok in chunk_txt]
                extracted_facts.extend(found)
                return {"content": json.dumps({"chunk_findings": found or ["filler_chunk"], "cited_msg_ids": ["msg_02"]}), "finish_reason": "stop"}
            u = json.loads(usr_p)
            if "archived_findings_index" in u:
                seen_archive_index[0] = True
            last_txt = json.dumps(u.get("trace_chunk") or [], ensure_ascii=False)
            if "USE_DMV_LOG_SPACE_USAGE" in last_txt:
                extracted_facts.append("USE_DMV_LOG_SPACE_USAGE")
            return {
                "content": json.dumps({
                    "should_learn": True,
                    "category": "sql_optimization",
                    "title": "Dynamic 1M Synthesis",
                    "cue": "DMV log space with contradicting DBCC check",
                    "applicability_conditions": [f for f in extracted_facts if "COND" in f] or ["SQL Server"],
                    "generalized_lesson": "Synthesized from findings: " + ", ".join(sorted(set(extracted_facts))),
                    "claims": [{"claim_id": "C1", "statement": "Observed", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_02", "part_id": "prt_02", "quote": "Observed"}]}],
                    "evidence_citations": [{"msg_id": "msg_02", "part_id": "prt_02", "claim": "Observed", "verified_by_output": True}],
                    "semantic_relation": "unique",
                    "target_id": None,
                }),
                "finish_reason": "stop",
            }

        with tempfile.TemporaryDirectory() as td:
            ckpt = Path(td) / "1m.ckpt.json"
            with mock.patch.object(
                al,
                "get_runtime_context_capability",
                return_value={"context_limit": 24000, "output_reserve": 16384},
            ):
                res = al.model_reflect_session("ses_1m", msgs_1m, max_chunk_chars=48_000, model_caller=dynamic_caller, checkpoint_path=ckpt)
            self.assertTrue(res["eligible"])
            self.assertTrue(res["evidence_coverage"]["full_coverage"])
            self.assertIn("COND_ONLY_SQL2022", res["generalized_lesson"])
            self.assertIn("CONTRADICT_DBCC_DENIED_ON_READONLY", res["generalized_lesson"])
            self.assertIn("USE_DMV_LOG_SPACE_USAGE", res["generalized_lesson"])

    def test_r1_corrupt_final_parsed_in_valid_checkpoint_rebuilds_and_reruns_both_phases(self) -> None:
        """R1: Exact QA scenario — matching raw/input SHA + empty pending + finished=True + {'unexpected': True} reruns synthesis/verify cleanly."""
        msgs = _make_long_trace(prefix_fact="P1", middle_fact="M1", tail_fact="T1", filler_chars_per_part=2500)
        chunk_calls = [0]
        final_calls = [0]
        ver_chunk_calls = [0]
        ver_final_calls = [0]

        def caller(messages, **kwargs):
            sys_p = messages[0]["content"]
            if "reading a multi-chunk lossless session trace" in sys_p:
                chunk_calls[0] += 1
                return {"content": json.dumps({"chunk_findings": ["f1"], "cited_msg_ids": ["msg_02"]}), "finish_reason": "stop", "request_id": "rc"}
            if "Knowledge Verification Auditor" in sys_p:
                if "inspecting a chunk" in sys_p:
                    ver_chunk_calls[0] += 1
                    return {"content": json.dumps({"chunk_observations": ["vo1"]}), "finish_reason": "stop", "request_id": "rvc"}
                ver_final_calls[0] += 1
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "Verified",
                        "verified_claims": ["c1"],
                        "claim_verdicts": [{"claim_id": "C1", "statement": "c1", "status": "supported", "reason": "Verified", "evidence_refs": [{"msg_id": "msg_02", "part_id": "prt_02", "quote": "M1"}]}],
                        "hypotheses_or_recommendations": [],
                        "unresolved_factual_claims": [],
                    }),
                    "finish_reason": "stop",
                    "request_id": "rvf",
                }
            final_calls[0] += 1
            return {
                "content": json.dumps({
                    "should_learn": True,
                    "category": "sql_optimization",
                    "title": "R1 Title",
                    "cue": "R1 Cue",
                    "applicability_conditions": ["SQL"],
                    "generalized_lesson": "R1 Lesson",
                    "claims": [{"claim_id": "C1", "statement": "c1", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_02", "part_id": "prt_02", "quote": "M1"}]}],
                    "evidence_citations": [{"msg_id": "msg_02", "part_id": "prt_02", "claim": "c1", "verified_by_output": True}],
                    "semantic_relation": "unique",
                    "target_id": None,
                }),
                "finish_reason": "stop",
                "request_id": "rf",
            }

        with tempfile.TemporaryDirectory() as td:
            ckpt_r = Path(td) / "r1_reflect.ckpt.json"
            res1 = al.model_reflect_session("ses_r1", msgs, max_chunk_chars=1200, model_caller=caller, checkpoint_path=ckpt_r)
            self.assertTrue(res1["eligible"])
            chunks_after_1 = chunk_calls[0]
            self.assertEqual(final_calls[0], 1)

            # Corrupt ONLY final_parsed while keeping raw_trace_sha, reflect_input_sha, empty pending_chunks, reflect_finished=True
            ck = json.loads(ckpt_r.read_text(encoding="utf-8"))
            self.assertTrue(ck["reflect_finished"])
            self.assertEqual(ck["pending_chunks"], [])
            ck["final_parsed"] = {"unexpected": True}
            ckpt_r.write_text(json.dumps(ck), encoding="utf-8")

            res2 = al.model_reflect_session("ses_r1", msgs, max_chunk_chars=1200, model_caller=caller, checkpoint_path=ckpt_r)
            self.assertTrue(res2["eligible"])
            self.assertEqual(final_calls[0], 2, "Must re-run final synthesis when final_parsed in checkpoint is invalid")
            self.assertEqual(chunk_calls[0], chunks_after_1, "Must not re-run already completed chunks")
            self.assertTrue(res2["evidence_coverage"]["full_coverage"])

            # Same exact corruption test for model_verify_knowledge
            ckpt_v = Path(td) / "r1_verify.ckpt.json"
            ver1 = al.model_verify_knowledge(res2, msgs, max_chunk_chars=1200, model_caller=caller, checkpoint_path=ckpt_v)
            self.assertTrue(ver1["knowledge_verified"])
            vchunks_after_1 = ver_chunk_calls[0]
            self.assertEqual(ver_final_calls[0], 1)

            ckv = json.loads(ckpt_v.read_text(encoding="utf-8"))
            self.assertTrue(ckv["verify_finished"])
            self.assertEqual(ckv["verify_pending_chunks"], [])
            ckv["verify_final_parsed"] = {"unexpected": True}
            ckpt_v.write_text(json.dumps(ckv), encoding="utf-8")

            ver2 = al.model_verify_knowledge(res2, msgs, max_chunk_chars=1200, model_caller=caller, checkpoint_path=ckpt_v)
            self.assertTrue(ver2["knowledge_verified"])
            self.assertEqual(ver_final_calls[0], 2, "Must re-run verify_final when verify_final_parsed in checkpoint is invalid")
            self.assertEqual(ver_chunk_calls[0], vchunks_after_1)

    def test_r2_archive_index_preserves_middle_and_model_requests_readback(self) -> None:
        """R2: Middle finding is preserved in index; model double (stateless, using ONLY invocation input) requests readback and retrieves archive."""
        idx = al._build_archived_findings_index([
            {"chunk_sha": "abc123456789", "note": {"chunk_findings": ["head", "MIDDLE_CRITICAL", "tail"], "cited_msg_ids": ["msg_02"]}}
        ])
        self.assertIn("MIDDLE_CRITICAL", json.dumps(idx))

        msgs = _make_long_trace(
            prefix_fact="HEAD_SQL2022",
            middle_fact="MIDDLE_CRITICAL_CONFLICT",
            tail_fact="TAIL_DMV",
            filler_chars_per_part=2500,
        )
        readback_requested = [0]

        def stateless_caller(messages, **kwargs):
            sys_p = messages[0]["content"]
            usr_p = messages[1]["content"]
            if "Consolidate/summarize" in sys_p:
                # Deliberately condense down so full details live in full_findings_archive
                return {"content": json.dumps({"summary_items": ["condensed_summary_only"]}), "finish_reason": "stop"}
            if "reading a multi-chunk lossless session trace" in sys_p:
                u = json.loads(usr_p)
                chunk_txt = json.dumps(u.get("trace_chunk") or [], ensure_ascii=False)
                findings = [t for t in ("HEAD_SQL2022", "MIDDLE_CRITICAL_CONFLICT", "TAIL_DMV") if t in chunk_txt]
                return {"content": json.dumps({"chunk_findings": findings or ["filler"], "cited_msg_ids": ["msg_02"]}), "finish_reason": "stop"}
            # Final synthesis inspects ONLY `usr_p` (no external state!)
            u = json.loads(usr_p)
            if "retrieved_archive_details" not in u and "archived_findings_index" in u and readback_requested[0] == 0:
                readback_requested[0] += 1
                ref_id = u["archived_findings_index"][0]["claim_id"]
                return {"content": json.dumps({"request_archive_refs": [ref_id, "msg_02"]}), "finish_reason": "stop"}
            # Now build lesson purely from what is present in `usr_p`!
            has_middle = "MIDDLE_CRITICAL_CONFLICT" in usr_p
            return {
                "content": json.dumps({
                    "should_learn": True,
                    "category": "sql_optimization",
                    "title": "Readback Verified Lesson",
                    "cue": "DMV with conflict check",
                    "applicability_conditions": ["SQL 2022"],
                    "generalized_lesson": "Retrieved MIDDLE_CRITICAL_CONFLICT from archive" if has_middle else "Missing middle",
                    "claims": [{"claim_id": "C1", "statement": "MIDDLE_CRITICAL_CONFLICT" if has_middle else "none", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_02", "part_id": "prt_02", "quote": "MIDDLE_CRITICAL_CONFLICT" if has_middle else "none"}]}],
                    "evidence_citations": [{"msg_id": "msg_02", "part_id": "prt_02", "claim": "MIDDLE_CRITICAL_CONFLICT" if has_middle else "none", "verified_by_output": has_middle}],
                    "semantic_relation": "unique",
                    "target_id": None,
                }),
                "finish_reason": "stop",
            }

        with tempfile.TemporaryDirectory() as td:
            ckpt = Path(td) / "r2.ckpt.json"
            with mock.patch.object(
                al,
                "get_runtime_context_capability",
                return_value={"context_limit": 20000, "output_reserve": 16384},
            ):
                res = al.model_reflect_session("ses_r2", msgs, max_chunk_chars=1200, model_caller=stateless_caller, checkpoint_path=ckpt)
            self.assertTrue(res["eligible"])
            self.assertEqual(readback_requested[0], 1, "Model should request archive readback when consolidated")
            self.assertIn("MIDDLE_CRITICAL_CONFLICT", res["generalized_lesson"])

    def test_r2_contract_574k_paging_missing_ref_mutual_exclusion_and_interrupted_readback(self) -> None:
        """R2 contract: 574K raw tool output paged within max_chars; missing ref=not_found; mixed keys rejected; yield mid-readback preserves ledger."""
        # 1. Oversized 574K raw tool output + multiple refs + missing ref
        big_out = "B" * 574_161
        full_t = [
            {"msg_id": "msg_02", "parts": [{"id": "prt_02", "type": "tool", "state": {"output": big_out}}]}
        ]
        archive = [{"chunk_sha": "abc123456789", "note": {"chunk_findings": ["small note"], "cited_msg_ids": ["msg_02"]}}]
        res_rb = al._resolve_archive_refs(["claim_chunk_1", "msg_02", "msg_missing_999"], archive, full_t, max_chars=48_000)
        res_json_len = len(json.dumps(res_rb, ensure_ascii=False))
        self.assertLessEqual(res_json_len, 48_000, f"Read-back exceeded strict max_chars cap: {res_json_len}")
        self.assertEqual(res_rb["statuses"]["claim_chunk_1"], "fulfilled")
        self.assertEqual(res_rb["statuses"]["msg_02"], "partial")
        self.assertEqual(res_rb["statuses"]["msg_missing_999"], "not_found")
        self.assertTrue(any("msg_02#part=prt_02&offset=" in c for c in res_rb["continuation_refs"]))

        # Page 2 via continuation_ref advances offset cleanly
        cont_ref = [c for c in res_rb["continuation_refs"] if c.startswith("msg_02#")][0]
        res_rb2 = al._resolve_archive_refs([cont_ref], archive, full_t, max_chars=48_000)
        self.assertGreater(res_rb2["items"][0]["offset"], 0)

        # 2. Mixed mutual-exclusion rejected in Reflection and Verification (never commits finished=True)
        msgs = _make_long_trace(prefix_fact="P1", middle_fact="M_CONFLICT", tail_fact="T1", filler_chars_per_part=2500)
        mixed_calls = [0]

        def mixed_caller(messages, **kwargs):
            sys_p = messages[0]["content"]
            if "reading a multi-chunk lossless session trace" in sys_p:
                return {"content": json.dumps({"chunk_findings": ["f1"], "cited_msg_ids": ["msg_02"]}), "finish_reason": "stop"}
            mixed_calls[0] += 1
            return {"content": json.dumps({"request_archive_refs": ["claim_chunk_1"], "should_learn": True}), "finish_reason": "stop"}

        with tempfile.TemporaryDirectory() as td:
            ckpt = Path(td) / "mixed.ckpt.json"
            with self.assertRaises(al.InvalidModelOutputError):
                al.model_reflect_session("ses_mix", msgs, max_chunk_chars=1200, model_caller=mixed_caller, checkpoint_path=ckpt)
            ck_data = json.loads(ckpt.read_text(encoding="utf-8"))
            self.assertFalse(ck_data.get("reflect_finished", False))

        # 3. Prompt contract visible + interrupted readback preserves ledger across yield (Reflection + Verification)
        rb_turns = [0]
        yield_after_rb = [False]

        def rb_yield_caller(messages, **kwargs):
            sys_p = messages[0]["content"]
            usr_p = messages[1]["content"]
            if "Consolidate/summarize" in sys_p:
                return {"content": json.dumps({"summary_items": ["condensed"]}), "finish_reason": "stop"}
            if "reading a multi-chunk lossless session trace" in sys_p:
                return {"content": json.dumps({"chunk_findings": ["M_CONFLICT"], "cited_msg_ids": ["msg_02"]}), "finish_reason": "stop"}
            if "Knowledge Verification Auditor" in sys_p:
                if "inspecting a chunk" in sys_p:
                    return {"content": json.dumps({"chunk_observations": ["obs1"]}), "finish_reason": "stop"}
                self.assertIn("request_archive_refs", sys_p)
                u = json.loads(usr_p)
                if "retrieved_archive_details" not in u and "archived_findings_index" in u:
                    return {"content": json.dumps({"request_archive_refs": ["claim_chunk_1"]}), "finish_reason": "stop"}
                return {
                    "content": json.dumps({
                        "knowledge_verified": True,
                        "verification_reason": "Verified",
                        "verified_claims": ["M_CONFLICT"],
                        "claim_verdicts": [{"claim_id": "C1", "statement": "M_CONFLICT", "status": "supported", "reason": "Verified", "evidence_refs": [{"msg_id": "msg_02", "part_id": "prt_02", "quote": "M_CONFLICT"}]}],
                        "hypotheses_or_recommendations": [],
                        "unresolved_factual_claims": [],
                    }),
                    "finish_reason": "stop",
                }
            self.assertIn("request_archive_refs", sys_p)
            u = json.loads(usr_p)
            if "retrieved_archive_details" not in u:
                rb_turns[0] += 1
                yield_after_rb[0] = True
                return {"content": json.dumps({"request_archive_refs": ["claim_chunk_1"]}), "finish_reason": "stop"}
            return {
                "content": json.dumps({
                    "should_learn": True,
                    "category": "sql_optimization",
                    "title": "R2 Ledger Resume",
                    "cue": "R2 Cue",
                    "applicability_conditions": ["SQL"],
                    "generalized_lesson": "Lesson from ledger: " + ("M_CONFLICT" if "M_CONFLICT" in usr_p else "missing"),
                    "claims": [{"claim_id": "C1", "statement": "M_CONFLICT", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_02", "part_id": "prt_02", "quote": "M_CONFLICT"}]}],
                    "evidence_citations": [{"msg_id": "msg_02", "part_id": "prt_02", "claim": "M_CONFLICT", "verified_by_output": True}],
                    "semantic_relation": "unique",
                    "target_id": None,
                }),
                "finish_reason": "stop",
            }

        with tempfile.TemporaryDirectory() as td:
            ckpt_rb = Path(td) / "rb_yield.ckpt.json"
            with mock.patch.object(
                al,
                "get_runtime_context_capability",
                return_value={"context_limit": 20000, "output_reserve": 16384},
            ):
                with self.assertRaises(al.WatcherYieldRequested):
                    al.model_reflect_session(
                        "ses_rb_y",
                        msgs,
                        max_chunk_chars=1200,
                        model_caller=rb_yield_caller,
                        should_yield=lambda: yield_after_rb[0],
                        checkpoint_path=ckpt_rb,
                    )
                self.assertEqual(rb_turns[0], 1)
                res_rb_done = al.model_reflect_session(
                    "ses_rb_y",
                    msgs,
                    max_chunk_chars=1200,
                    model_caller=rb_yield_caller,
                    should_yield=lambda: False,
                    checkpoint_path=ckpt_rb,
                )
                self.assertTrue(res_rb_done["eligible"])
                self.assertEqual(rb_turns[0], 1, "Read-back turn 0 must not re-run after ledger persisted")
                self.assertIn("M_CONFLICT", res_rb_done["generalized_lesson"])

                ver_rb = al.model_verify_knowledge(res_rb_done, msgs, max_chunk_chars=1200, model_caller=rb_yield_caller)
                self.assertTrue(ver_rb["knowledge_verified"])

    def test_r2_strict_serialized_budget_escaping_and_multipart_paging_invariants(self) -> None:
        """R2 invariants: strict <= max_chars after JSON escaping; multi-part boundary never reports fulfilled while parts remain; full canonical reconstruction."""
        import random
        rng = random.Random(42)

        # 1. Single 574,161 ASCII ref, max_chars=48000 -> strict <= 48000
        m574 = [{"msg_id": "msg_1", "parts": [{"id": "p1", "type": "tool", "state": {"output": "A" * 574_161}}]}]
        r1 = al._resolve_archive_refs(["msg_1"], [], m574, max_chars=48_000)
        self.assertLessEqual(len(json.dumps(r1, ensure_ascii=False)), 48_000)
        self.assertEqual(r1["statuses"]["msg_1"], "partial")
        self.assertTrue(r1["continuation_refs"])

        # 2. Heavily escaped SQL/JSON (750k chars) with varied max_chars caps -> strict <= cap
        escaped_unit = 'SELECT "col" FROM \\"tbl\\" WHERE x = \'a\\nb\\tc\';\n'
        big_escaped = escaped_unit * (750_000 // len(escaped_unit) + 1)
        m_esc = [{"msg_id": "msg_esc", "parts": [{"id": "pe", "type": "tool", "state": {"output": big_escaped}}]}]
        for cap in (12_000, 24_000, 48_000):
            re_cap = al._resolve_archive_refs(["msg_esc"], [], m_esc, max_chars=cap)
            ser_len = len(json.dumps(re_cap, ensure_ascii=False))
            self.assertLessEqual(ser_len, cap, f"Escaped output exceeded cap={cap}: {ser_len}")
            self.assertEqual(re_cap["statuses"]["msg_esc"], "partial")
            self.assertTrue(re_cap["continuation_refs"])

        # 3. Two parts near boundary: p1='a'*47700, p2='EVIDENCE_SECOND_PART', max_chars=48000
        p1_obj = {"id": "p1", "type": "text", "text": "a" * 47_700}
        p2_obj = {"id": "p2", "type": "text", "text": "EVIDENCE_SECOND_PART"}
        m_multi = [{"msg_id": "msg_m", "parts": [p1_obj, p2_obj]}]
        rm = al._resolve_archive_refs(["msg_m"], [], m_multi, max_chars=48_000)
        self.assertLessEqual(len(json.dumps(rm, ensure_ascii=False)), 48_000)
        self.assertEqual(rm["statuses"]["msg_m"], "partial", "Must NOT report fulfilled when p2 is unread")
        self.assertTrue(rm["continuation_refs"], "Must provide continuation_ref for unread p2")

        # 4. Page to completion across random escaped multi-part message and verify canonical SHA-256 reconstruction
        rand_parts = []
        for idx in range(3):
            txt = "".join(rng.choice(['a', '"', '\\', '\n', 'ế', ' ']) for _ in range(3500))
            rand_parts.append({"id": f"rp_{idx}", "type": "text", "text": txt})
        m_rand = [{"msg_id": "msg_rand", "parts": rand_parts}]
        collected_by_part: dict[str, list[str]] = {}
        queue = ["msg_rand"]
        steps = 0
        while queue and steps < 50:
            steps += 1
            cur_ref = queue.pop(0)
            res_p = al._resolve_archive_refs([cur_ref], [], m_rand, max_chars=2500)
            self.assertLessEqual(len(json.dumps(res_p, ensure_ascii=False)), 2500)
            for it in res_p["items"]:
                collected_by_part.setdefault(it["part_id"], []).append(it["content_slice"])
            for cr in res_p["continuation_refs"]:
                if cr not in queue:
                    queue.append(cr)
        self.assertEqual(set(collected_by_part.keys()), {"rp_0", "rp_1", "rp_2"})
        for p in rand_parts:
            expected_json = json.dumps(p, ensure_ascii=False)
            reconstructed_json = "".join(collected_by_part[p["id"]])
            self.assertEqual(
                al._sha256_text(reconstructed_json),
                al._sha256_text(expected_json),
                f"Canonical reconstruction SHA mismatch for {p['id']}",
            )

        # 5. Two independent refs near cap (50,000 chars each, max_chars=48,000 and max_chars=2,000) -> strict <= cap
        m_two = [
            {"msg_id": "msg_a", "parts": [{"id": "pa", "type": "text", "text": "A" * 50_000}]},
            {"msg_id": "msg_b", "parts": [{"id": "pb", "type": "text", "text": "B" * 50_000}]},
        ]
        for cap in (48_000, 2_000):
            rtwo = al._resolve_archive_refs(["msg_a", "msg_b"], [], m_two, max_chars=cap)
            ser_two = len(json.dumps(rtwo, ensure_ascii=False))
            self.assertLessEqual(ser_two, cap, f"2-ref output exceeded cap={cap}: {ser_two}")
            self.assertEqual(rtwo["statuses"]["msg_a"], "partial")
            self.assertEqual(rtwo["statuses"]["msg_b"], "partial")
            self.assertTrue(any("msg_a" in c for c in rtwo["continuation_refs"]))
            self.assertTrue(any("msg_b" in c for c in rtwo["continuation_refs"]))


if __name__ == "__main__":
    unittest.main()
