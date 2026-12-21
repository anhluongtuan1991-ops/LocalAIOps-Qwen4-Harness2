"""Automated verification for Task K1 — Native Knowledge Admission (isolated)."""
from __future__ import annotations

import gzip
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

from runtime.sql_safety import classify_sql_statement

ROOT = Path(__file__).resolve().parent.parent
K1 = ROOT / "knowledge" / "k1_isolated"


def _load_mod(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class TestK1NativeAdmission(unittest.TestCase):
    def test_22_native_skills_valid_in_isolated_arms(self) -> None:
        for arm in ("arm1_skills_only", "arm4_full"):
            sdir = K1 / "arms" / arm / ".opencode" / "skills"
            skills = sorted(sdir.glob("*/SKILL.md"))
            self.assertEqual(len(skills), 22, msg=f"Expected 22 skills in {arm}")
            for sk in skills:
                txt = sk.read_text(encoding="utf-8")
                self.assertRegex(txt, rf"(?m)^name:\s*{re.escape(sk.parent.name)}\s*$")
                self.assertRegex(txt, r"(?m)^description:\s*\S+")

    def test_qa_gate_dlp_redacts_custom_headers_and_unlisted_query_params(self) -> None:
        dlp = _load_mod(K1 / "shared" / "scripts" / "infra" / "safe_scanner_blocklist_and_dlp.py", "k1_dlp")
        raw = (
            "GET /cb?page=2&custom_sid=SECRET_XYZ&code=OAUTH_123 HTTP/1.1\n"
            "X-Custom-Access-Token: my_secret_tok\n"
            "Referer: https://sso.example/cb?tab=info&my_secret_param=TOPSECRET\n"
        )
        res = dlp.sanitize_http_diagnostic_headers(raw)
        joined = res["sanitized_headers"]
        self.assertNotIn("SECRET_XYZ", joined)
        self.assertNotIn("OAUTH_123", joined)
        self.assertNotIn("my_secret_tok", joined)
        self.assertNotIn("TOPSECRET", joined)
        self.assertIn("page=2", joined)
        self.assertIn("tab=info", joined)

    def test_qa_gate_http_gzip_decompression_cap(self) -> None:
        insp = _load_mod(K1 / "shared" / "scripts" / "infra" / "http11_chunked_gzip_inspector.py", "k1_http_insp")
        for payload in (
            gzip.compress(b"A" * (5 * 1024 * 1024)),
            gzip.compress(b"x") + gzip.compress(b"A" * (5 * 1024 * 1024)),
        ):
            wire = (
                b"HTTP/1.1 200 OK\r\n"
                b"Content-Encoding: gzip\r\n"
                + f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii")
                + payload
            )
            parsed = insp.parse_raw_http11_chunked_response(wire)
            self.assertFalse(parsed["valid"])
            self.assertTrue(any("GZIP_DECOMPRESS_LIMIT_EXCEEDED" in i for i in parsed["issues"]))

    def test_staged_skill_and_experience_links_resolved_cleanly(self) -> None:
        for sk in (K1 / "skills").glob("*/SKILL.md"):
            txt = sk.read_text(encoding="utf-8")
            self.assertNotIn("knowledge/infrastructure/", txt, msg=f"Unpatched link in {sk}")
            self.assertNotIn("knowledge/sqlserver/", txt, msg=f"Unpatched link in {sk}")
        idx_p = K1 / "candidate_experiences" / "INDEX.md"
        idx_txt = idx_p.read_text(encoding="utf-8")
        for rel in re.findall(r"\((\./[^)]+\.md)\)", idx_txt):
            self.assertTrue((idx_p.parent / rel).is_file(), msg=f"Broken link in INDEX.md: {rel}")

    def test_sql_scripts_ast_classification_on_head(self) -> None:
        sdir = K1 / "shared" / "scripts" / "sqlserver"
        cls_map = json.loads((K1 / "SCRIPT_CLASSIFICATION.json").read_text(encoding="utf-8"))["sqlserver"]
        for name, label in cls_map.items():
            sql = (sdir / name).read_text(encoding="utf-8")
            ast_res = classify_sql_statement(sql, "SQL Server", allowed_databases=["OpsLabDB", "master"])
            if label.startswith("DIAG_RO_AST_SAFE"):
                self.assertTrue(ast_res["is_safe_read"], msg=f"{name}: {ast_res}")
            else:
                self.assertFalse(ast_res["is_safe_read"], msg=f"{name} should NOT be auto-safe")

    def test_memory_normalization_and_5_arm_isolation(self) -> None:
        compact = (K1 / "memory" / "always_on_compact_LTM.md").read_text(encoding="utf-8")
        self.assertLess(len(compact.encode("utf-8")), 2048)
        scoped = (K1 / "memory" / "scoped_enterprise_ha_patterns.md").read_text(encoding="utf-8")
        self.assertIn("SCOPE NOTICE (QA Gate #4)", scoped)

        self.assertFalse((K1 / "arms" / "arm0_baseline" / ".opencode" / "skills").exists())
        self.assertTrue((K1 / "arms" / "arm1_skills_only" / ".opencode" / "skills").is_dir())
        self.assertTrue((K1 / "arms" / "arm2_memory_only" / "memory").is_dir())
        self.assertTrue((K1 / "arms" / "arm3_experience_only" / "candidate_experiences" / "INDEX.md").is_file())
        self.assertTrue((K1 / "arms" / "arm4_full" / ".opencode" / "skills").is_dir())
        self.assertTrue((K1 / "arms" / "arm4_full" / "memory").is_dir())
        self.assertTrue((K1 / "arms" / "arm4_full" / "candidate_experiences" / "INDEX.md").is_file())


if __name__ == "__main__":
    unittest.main()
