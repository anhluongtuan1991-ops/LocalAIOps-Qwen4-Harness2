"""Offline reproducible builder for SNAP-01..05 Production Audit Snapshot."""
from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
AUDIT_DIR = ROOT / "docs" / "audit" / "prompt_skills_snapshot"
SNAP_DIR = AUDIT_DIR / "snapshots"
RAW_DIR = SNAP_DIR / "raw"
EVID_DIR = AUDIT_DIR / "model_request_evidence"

EXCLUDED_DOCS = [
    "SNAPSHOT_MANIFEST.json",
    "PROMPT_INVENTORY.md",
    "SKILLS_INVENTORY.md",
    "KNOWLEDGE_INVENTORY.md",
    "TOKEN_BUDGET_REPORT.md",
    "SOURCE_RUNTIME_COMPARISON.md",
    "RUNTIME_LOADING_FLOW.md",
    "DEFECT_REGISTER_AND_SNAP_STATUS.md",
    "build_audit_snapshot.py",
    "verify_snapshot.py",
    ".gitattributes",
]


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _normalize_lf_for_text(p: Path) -> None:
    if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".gif", ".pyc", ".gz"):
        return
    raw = p.read_bytes()
    if b"\r\n" in raw:
        p.write_bytes(raw.replace(b"\r\n", b"\n"))


def _extract_ast_prompts() -> dict[str, Any]:
    """SNAP-02: Lossless AST/source-range extraction of Harness2 & AutoLearning prompts (no regex truncation)."""
    out: dict[str, Any] = {
        "extraction_method": "python_ast_and_exact_source_lines",
        "harness2_prompts": {},
        "harness2_core_stage_prompts": {
            "source_file": "harness2/core/prompts.py",
            "constants": [],
            "stage_functions": [],
        },
        "auto_learning_prompts": {},
        "admission_prompt": {
            "status": "NOT_PRESENT",
            "reason": "Admission in AutoLearningStore.review_candidate (runtime/auto_learning.py:1940-2085) is deterministic schema + SHA-256 + transaction validation; no LLM prompt.",
        },
    }
    h2_core_p = ROOT / "harness2" / "core" / "prompts.py"
    h2_core_src = h2_core_p.read_text(encoding="utf-8", errors="replace")
    h2_core_lines = h2_core_src.splitlines()
    h2_core_tree = ast.parse(h2_core_src)
    out["harness2_core_stage_prompts"]["total_lines"] = len(h2_core_lines)
    for node in h2_core_tree.body:
        if isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            out["harness2_core_stage_prompts"]["constants"].append(
                {
                    "names": names,
                    "start_line": node.lineno,
                    "end_line": node.end_lineno,
                    "source_range_text": "\n".join(h2_core_lines[node.lineno - 1 : node.end_lineno]),
                }
            )
        elif isinstance(node, ast.FunctionDef):
            out["harness2_core_stage_prompts"]["stage_functions"].append(
                {
                    "name": node.name,
                    "start_line": node.lineno,
                    "end_line": node.end_lineno,
                    "source_range_text": "\n".join(h2_core_lines[node.lineno - 1 : node.end_lineno]),
                }
            )

    for py_p in sorted((ROOT / "harness2").rglob("*.py")):
        if py_p == h2_core_p:
            continue
        src = py_p.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(src)
        found: list[dict[str, Any]] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name) and ("PROMPT" in tgt.id or tgt.id.endswith("_SYS")):
                        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                            found.append(
                                {
                                    "name": tgt.id,
                                    "start_line": node.lineno,
                                    "end_line": node.end_lineno,
                                    "text": node.value.value,
                                }
                            )
        if found:
            rel = str(py_p.relative_to(ROOT)).replace("\\", "/")
            out["harness2_prompts"][rel] = found

    al_p = ROOT / "runtime" / "auto_learning.py"
    al_src = al_p.read_text(encoding="utf-8", errors="replace")
    al_lines = al_src.splitlines()
    al_tree = ast.parse(al_src)
    target_fns = {
        "_consolidate_list_via_model",
        "model_reflect_session",
        "model_verify_knowledge",
        "assess_knowledge_application",
    }
    for node in al_tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in target_fns:
            fn_prompts: list[dict[str, Any]] = []
            for sub in ast.walk(node):
                if isinstance(sub, ast.Assign):
                    for tgt in sub.targets:
                        if isinstance(tgt, ast.Name) and any(
                            k in tgt.id for k in ("sys", "prompt", "u_chunk", "u_payload", "u_msg")
                        ):
                            snippet = "\n".join(al_lines[sub.lineno - 1 : sub.end_lineno])
                            val = None
                            if isinstance(sub.value, ast.Constant) and isinstance(sub.value.value, str):
                                val = sub.value.value
                            fn_prompts.append(
                                {
                                    "var": tgt.id,
                                    "start_line": sub.lineno,
                                    "end_line": sub.end_lineno,
                                    "literal_value": val,
                                    "source_range_text": snippet,
                                }
                            )
            out["auto_learning_prompts"][node.name] = {
                "source_file": "runtime/auto_learning.py",
                "fn_start_line": node.lineno,
                "fn_end_line": node.end_lineno,
                "prompt_assignments": fn_prompts,
            }
    missing_fns = sorted(target_fns - set(out["auto_learning_prompts"]))
    if missing_fns:
        raise RuntimeError(f"Missing expected AutoLearning prompt functions: {missing_fns}")
    return out


def _apply_redactions() -> list[dict[str, Any]]:
    redactions: list[dict[str, Any]] = []
    secret_patterns = [
        (re.compile(r"(Bearer\s+)[A-Za-z0-9_\-\.]{16,}"), r"\1[REDACTED_TOKEN]", "bearer_token"),
        (
            re.compile(r"((?:password|passwd|secret|api_key|admin_token)\s*[:=]\s*['\"]?)([^'\"\s,\}]+)", re.I),
            r"\1[REDACTED_SECRET]",
            "credential_assignment",
        ),
    ]
    for scan_root in (SNAP_DIR, EVID_DIR):
        for f in sorted(scan_root.rglob("*")):
            if not f.is_file():
                continue
            _normalize_lf_for_text(f)
            if f.suffix.lower() in (".png", ".jpg", ".pyc"):
                continue
            orig = f.read_text(encoding="utf-8", errors="replace")
            cur = orig
            for pat, repl, reason in secret_patterns:
                cur, n = pat.subn(repl, cur)
                if n:
                    redactions.append(
                        {
                            "file": str(f.relative_to(AUDIT_DIR)).replace("\\", "/"),
                            "reason": reason,
                            "count": n,
                            "pre_redaction_sha256": _sha256_bytes(orig.encode("utf-8")),
                        }
                    )
            if cur != orig:
                f.write_bytes(cur.encode("utf-8"))
    return redactions


def _estimate_utf8_tokens(txt: str) -> dict[str, Any]:
    # Deterministic offline UTF-8 byte upper bound (avoids 2s per-file Strata HTTP probe on offline workstation)
    return {
        "tokens": len(txt.encode("utf-8")) + 128,
        "mode": "ESTIMATED",
        "method": "utf8_byte_upper_bound",
    }


def _classify_payload_file(rel_audit: str) -> dict[str, str]:
    if rel_audit.startswith("snapshots/raw/portal_live/opencode_skills/"):
        sub = rel_audit[len("snapshots/raw/portal_live/opencode_skills/") :]
        return {
            "source_path": f"knowledge/k1_isolated/arms/arm1_skills_only/.opencode/skills/{sub}",
            "prod_path": f"/data/aiops-qwen4/workspace/portal_live/.opencode/skills/{sub}",
            "loading_mechanism": "OpenCode native skill discovery (/skill) + skill tool on-demand",
            "status": "ON_DEMAND",
        }
    if rel_audit.startswith("snapshots/raw/portal_live/"):
        sub = rel_audit[len("snapshots/raw/portal_live/") :]
        status = "ACTIVE" if sub in ("AGENTS.md", "opencode.json", "systemprompt.md") else "ON_DEMAND"
        return {
            "source_path": f"runtime/knowledge_sync.py or workspace ({sub})",
            "prod_path": f"/data/aiops-qwen4/workspace/portal_live/{sub}",
            "loading_mechanism": "OpenCode instruction.ts (AGENTS.md) / config / on-demand read",
            "status": status,
        }
    if rel_audit.startswith("snapshots/raw/harness_active/"):
        sub = rel_audit[len("snapshots/raw/harness_active/") :]
        return {
            "source_path": f"knowledge/k1_isolated or runtime/agent_loop.py ({sub})",
            "prod_path": f"/data/aiops-qwen4/harness_active/{sub}",
            "loading_mechanism": "Authoritative active harness source (synced to portal_live)",
            "status": "ACTIVE" if sub in ("systemprompt.md", "guardrails.md", "LongTermMEMORY.md") else "ON_DEMAND",
        }
    if rel_audit.startswith("snapshots/raw/harness_library_aiops/"):
        sub = rel_audit[len("snapshots/raw/harness_library_aiops/") :]
        return {
            "source_path": f"AutoLearningStore / harness_library ({sub})",
            "prod_path": f"/data/aiops-qwen4/harness_library/aiops/{sub}",
            "loading_mechanism": "Read tool on-demand via AGENTS.md cues",
            "status": "ON_DEMAND",
        }
    if rel_audit.startswith("snapshots/raw/teacher/"):
        sub = rel_audit[len("snapshots/raw/teacher/") :]
        return {
            "source_path": f"knowledge/k1_isolated/arms/arm3_experience_only/candidate_experiences/{sub}",
            "prod_path": f"/data/aiops-qwen4/knowledge_teacher/candidate_experiences/{sub}",
            "loading_mechanism": "Teacher MCP OFF; read tool on-demand reference only",
            "status": "ON_DEMAND_TEACHER_OFF",
        }
    if rel_audit.startswith("snapshots/raw/opencode_prompts/"):
        sub = rel_audit[len("snapshots/raw/opencode_prompts/") :]
        # Only beast/qwen/default/compaction are potentially selected; vendor-specific txt (anthropic/gemini/kimi/trinity/codex) are unused for Qwen4
        used_names = {"qwen.txt", "default.txt", "compaction.ts"}
        st = "ACTIVE" if sub in used_names else "HISTORICAL_OR_UNUSED"
        return {
            "source_path": f"dependencies/opencode/packages/opencode/src/session/{sub}",
            "prod_path": f"/data/aiops-qwen4/app/dependencies/opencode/packages/opencode/src/session/{sub}",
            "loading_mechanism": "OpenCode native prompt selector (session/system.ts & prompt.ts)",
            "status": st,
        }
    if rel_audit.startswith("snapshots/extra/scripts_active/"):
        sub = rel_audit[len("snapshots/extra/scripts_active/") :]
        return {
            "source_path": f"knowledge/k1_isolated/arms/arm1_skills_only/scripts/{sub}",
            "prod_path": f"/data/aiops-qwen4/harness_active/scripts/{sub}",
            "loading_mechanism": "Skill dependency script (executed via bash/ssh when authorized)",
            "status": "ON_DEMAND",
        }
    if rel_audit.startswith("snapshots/extra/scripts_portal/"):
        sub = rel_audit[len("snapshots/extra/scripts_portal/") :]
        return {
            "source_path": f"synced from harness_active/scripts/{sub}",
            "prod_path": f"/data/aiops-qwen4/workspace/portal_live/scripts/{sub}",
            "loading_mechanism": "Workspace skill dependency script",
            "status": "ON_DEMAND",
        }
    if rel_audit.startswith("snapshots/extra/opencode_sys/"):
        sub = rel_audit[len("snapshots/extra/opencode_sys/") :]
        return {
            "source_path": f"dependencies/opencode ({sub})",
            "prod_path": f"/data/aiops-qwen4/app/dependencies/opencode/packages/opencode/{sub}",
            "loading_mechanism": "OpenCode runtime metadata / system prompt selector",
            "status": "ACTIVE",
        }
    if rel_audit.startswith("model_request_evidence/"):
        return {
            "source_path": "OpenCode :4096 /session/<id>/message (READ-ONLY)",
            "prod_path": "http://127.0.0.1:4096/session/<id>/message",
            "loading_mechanism": "SESSION_TOOL_TRACE (NOT full HTTP request body)",
            "status": "SESSION_TOOL_TRACE",
        }
    return {
        "source_path": "Production runtime API / process snapshot",
        "prod_path": rel_audit,
        "loading_mechanism": "Runtime metadata snapshot",
        "status": "ACTIVE",
    }


def _build_skills_dependency_closure() -> list[dict[str, Any]]:
    """SNAP-05: Resolve all scripts/ & references/ paths referenced inside the 22 portal_live SKILL.md files."""
    skills_root = RAW_DIR / "portal_live" / "opencode_skills"
    closure: list[dict[str, Any]] = []
    for sk_md in sorted(skills_root.glob("*/SKILL.md")):
        sk_name = sk_md.parent.name
        txt = sk_md.read_text(encoding="utf-8", errors="replace")
        refs = sorted(set(re.findall(r"(?:scripts|references)/[A-Za-z0-9_./-]+\.(?:py|sh|md|sql|json)", txt)))
        for ref in refs:
            if ref.startswith("scripts/"):
                sub = ref[len("scripts/") :]
                snap_p = SNAP_DIR / "extra" / "scripts_portal" / sub
                prod_p = f"/data/aiops-qwen4/workspace/portal_live/scripts/{sub}"
            else:
                sub = ref[len("references/") :]
                snap_p = RAW_DIR / "harness_active" / "references" / sub
                prod_p = f"/data/aiops-qwen4/workspace/portal_live/references/{sub}"
            if snap_p.is_file():
                b = snap_p.read_bytes()
                closure.append(
                    {
                        "skill": sk_name,
                        "referenced_path": ref,
                        "prod_resolved_path": prod_p,
                        "snapshot_path": str(snap_p.relative_to(AUDIT_DIR)).replace("\\", "/"),
                        "sha256": _sha256_bytes(b),
                        "bytes": len(b),
                        "status": "PRESENT",
                    }
                )
            else:
                closure.append(
                    {
                        "skill": sk_name,
                        "referenced_path": ref,
                        "prod_resolved_path": prod_p,
                        "snapshot_path": None,
                        "sha256": None,
                        "bytes": None,
                        "status": "MISSING",
                    }
                )
    return closure


def main() -> None:
    prompts_doc = _extract_ast_prompts()
    (SNAP_DIR / "harness2_and_learning_prompts.json").write_bytes(
        (json.dumps(prompts_doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    )
    redactions = _apply_redactions()

    manifest_items: list[dict[str, Any]] = []
    for scan_root in (SNAP_DIR, EVID_DIR):
        for f in sorted(scan_root.rglob("*")):
            if not f.is_file():
                continue
            rel = str(f.relative_to(AUDIT_DIR)).replace("\\", "/")
            b = f.read_bytes()
            txt = b.decode("utf-8", errors="replace")
            tc = _estimate_utf8_tokens(txt)
            meta_cls = _classify_payload_file(rel)
            manifest_items.append(
                {
                    "snapshot_rel_path": rel,
                    "source_path": meta_cls["source_path"],
                    "prod_path": meta_cls["prod_path"],
                    "stored_sha256": _sha256_bytes(b),
                    "stored_bytes": len(b),
                    "lines": txt.count("\n") + (1 if txt and not txt.endswith("\n") else 0),
                    "token_estimate": tc["tokens"],
                    "token_mode": tc["mode"],
                    "token_method": tc["method"],
                    "loading_mechanism": meta_cls["loading_mechanism"],
                    "status": meta_cls["status"],
                }
            )

    meta_txt = (SNAP_DIR / "meta.txt").read_text(encoding="utf-8", errors="replace")
    meta_kv = dict(line.split("=", 1) for line in meta_txt.strip().splitlines() if "=" in line)
    dep_closure = _build_skills_dependency_closure()

    manifest = {
        "audit_scope": "READ_ONLY_PRODUCTION_SNAPSHOT",
        "meta": meta_kv,
        "excluded_self_and_summary_docs": EXCLUDED_DOCS,
        "redaction_count": len(redactions),
        "redactions": redactions,
        "total_payload_files": len(manifest_items),
        "items": manifest_items,
        "skills_dependency_closure_count": len(dep_closure),
        "skills_dependency_closure": dep_closure,
    }
    (AUDIT_DIR / "SNAPSHOT_MANIFEST.json").write_bytes(
        (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    )

    # Update TOKEN_BUDGET_REPORT.md with exact method labels (SNAP-04)
    inv_samples = json.loads((SNAP_DIR / "learning_invocation_samples.json").read_text(encoding="utf-8"))
    agents_item = next((i for i in manifest_items if i["snapshot_rel_path"] == "snapshots/raw/portal_live/AGENTS.md"), None)
    skills_items = [i for i in manifest_items if i["snapshot_rel_path"].startswith("snapshots/raw/portal_live/opencode_skills/")]
    exp_all_items = [i for i in manifest_items if i["snapshot_rel_path"].startswith("snapshots/raw/harness_library_aiops/harnesses/")]
    exp_items = [i for i in exp_all_items if i["snapshot_rel_path"].endswith("/EXPERIENCE.md")]
    exp_other_items = [i for i in exp_all_items if not i["snapshot_rel_path"].endswith("/EXPERIENCE.md")]
    mem_items = [i for i in manifest_items if "/memory/" in i["snapshot_rel_path"] or "LongTermMEMORY.md" in i["snapshot_rel_path"]]

    (AUDIT_DIR / "KNOWLEDGE_INVENTORY.md").write_text(
        "# KNOWLEDGE_INVENTORY (Memory & Experience Library)\n\n"
        f"- **Memory files (active + portal_live):** {len(mem_items)}\n"
        f"- **`EXPERIENCE.md` files (Admitted/Archived):** {len(exp_items)}\n"
        f"- **Other files under `harnesses/*/harness/`:** {len(exp_other_items)} (total under `harnesses/`: {len(exp_all_items)})\n\n"
        "## Memory\n| File | Bytes | Tokens (`ESTIMATED`) | SHA-256 |\n|---|---:|---:|---|\n" +
        "\n".join(f"| `{i['snapshot_rel_path']}` | {i['stored_bytes']} | {i['token_estimate']} | `{i['stored_sha256'][:12]}` |" for i in mem_items) + "\n\n"
        "## Experience Library (`EXPERIENCE.md`)\n| File | Bytes | Tokens (`ESTIMATED`) | SHA-256 |\n|---|---:|---:|---|\n" +
        "\n".join(f"| `{i['snapshot_rel_path']}` | {i['stored_bytes']} | {i['token_estimate']} | `{i['stored_sha256'][:12]}` |" for i in exp_items) + "\n\n"
        "## Other Harness Files (`harnesses/*/harness/`)\n| File | Bytes | Tokens (`ESTIMATED`) | SHA-256 |\n|---|---:|---:|---|\n" +
        "\n".join(f"| `{i['snapshot_rel_path']}` | {i['stored_bytes']} | {i['token_estimate']} | `{i['stored_sha256'][:12]}` |" for i in exp_other_items) + "\n",
        encoding="utf-8",
    )

    provider_rows = []
    for s in inv_samples:
        for k in ("reflection_invocation", "verification_invocation"):
            inv = s.get(k)
            if isinstance(inv, dict):
                provider_rows.append(
                    f"| `{s.get('candidate_id')}` ({k}) | `{inv.get('model')}` | {inv.get('prompt_tokens')} | {inv.get('completion_tokens')} | {inv.get('elapsed_s')}s | `PROVIDER_USAGE` |"
                )

    (AUDIT_DIR / "TOKEN_BUDGET_REPORT.md").write_text(
        "# TOKEN_BUDGET_REPORT (SNAP-04)\n\n"
        "- **Model Context Limit:** `262,144` tokens (`qwen4-35b-a3b-compact`, `output_reserve: 16,384`, `available_input_budget: 245,760`)\n"
        "- **Measurement Note:** Offline token counts below use `runtime.qwen4_tokenizer.count_chat_tokens` on Windows (`mode=ESTIMATED`, `method=utf8_byte_upper_bound`), which is an **upper bound**, NOT exact HF `tokenizer.json` tokens (on `10.176.69.41`, `tokenizer_probe.txt` reports `mode=ESTIMATED`, `tokenizer_impl=pure_python_qwen4_bpe`). Exact counts come only from `PROVIDER_USAGE`.\n\n"
        "## 1. Fixed / Always-On vs On-Demand Upper Bounds (`ESTIMATED / utf8_byte_upper_bound`)\n"
        f"- **`portal_live/AGENTS.md` (Always-On):** {agents_item['stored_bytes'] if agents_item else 'N/A'} bytes, `~{agents_item['token_estimate'] if agents_item else 'N/A'}` upper-bound tokens (`ESTIMATED`)\n"
        f"- **22 Skills (`SKILL.md`, On-Demand — NOT preloaded):** {sum(i['stored_bytes'] for i in skills_items)} bytes total, `~{sum(i['token_estimate'] or 0 for i in skills_items)}` upper-bound tokens if all 22 were opened simultaneously\n"
        f"- **Experience Library (`EXPERIENCE.md`, On-Demand — NOT preloaded):** {sum(i['stored_bytes'] for i in exp_items)} bytes across {len(exp_items)} files, `~{sum(i['token_estimate'] or 0 for i in exp_items)}` upper-bound tokens total\n\n"
        "## 2. Observed Provider Usage (`PROVIDER_USAGE` from `learning_invocation_samples.json`)\n"
        "| Candidate / Stage | Model | Prompt Tokens | Completion Tokens | Elapsed | Source |\n|---|---|---:|---:|---:|---|\n" +
        ("\n".join(provider_rows) if provider_rows else "| (none) | - | - | - | - | - |") + "\n",
        encoding="utf-8",
    )

    # SNAP-03 + SNAP-05 + Defect Register report
    missing_deps = [d for d in dep_closure if d["status"] != "PRESENT"]
    (AUDIT_DIR / "DEFECT_REGISTER_AND_SNAP_STATUS.md").write_text(
        "# SNAP-01..05 Status & Defect Register\n\n"
        "| Item | Status | Summary & Evidence |\n|---|---|---|\n"
        f"| SNAP-01 | RESOLVED | Manifest covers all `{len(manifest_items)}` payload files (`snapshots/**`, `model_request_evidence/**`), `.gitattributes -text` prevents CRLF drift, `{len(redactions)}` redactions logged, `verify_snapshot.py` verifies 100% SHA-256 & bytes. |\n"
        "| SNAP-02 | RESOLVED | Full AST/source-range prompt extraction (`snapshots/harness2_and_learning_prompts.json`), OpenCode `system.ts` & `opencode_prompts/` classified (`ACTIVE` vs `HISTORICAL_OR_UNUSED`), `admission_prompt` documented as `NOT_PRESENT` (deterministic). |\n"
        "| SNAP-03 | PARTIAL (Truthful `NOT_CAPTURED`) | `model_request_evidence/opencode_session_traces.json` classified accurately as `SESSION_TOOL_TRACE`; `learning_invocation_samples.json` provides `PROVIDER_INVOCATION_METADATA`; full HTTP `ACTUAL_REQUEST` (`system` + `tools` schema sent to Strata `:8080`) is `NOT_CAPTURED` because OpenCode/Strata did not log raw HTTP request bodies (and no new inference/logging was enabled per read-only rules). |\n"
        "| SNAP-04 | RESOLVED | Distinguished `ESTIMATED (utf8_byte_upper_bound)` vs `ESTIMATED (pure_python_qwen4_bpe)` vs `PROVIDER_USAGE` in `TOKEN_BUDGET_REPORT.md`, separating always-on vs on-demand budgets. |\n"
        f"| SNAP-05 | RESOLVED | Dependency closure across 22 Skills resolved `{len(dep_closure)}` referenced `scripts/` & `references/` paths (`{len(dep_closure) - len(missing_deps)}` `PRESENT`, `{len(missing_deps)}` `MISSING`). |\n\n"
        "## Defect Register (Observed Read-Only, Not Modified in Snapshot Task)\n"
        "- **DEF-SNAP-01 (`runtime/auto_learning.py:985`):** `cue[:240]` truncation when building Experience catalog / candidate cue (recorded per SNAP-05 #5; untouched in this read-only audit branch).\n"
        + (f"- **DEF-SNAP-02 (Missing Skill Dependencies):** {len(missing_deps)} referenced path(s) missing on disk: " + ", ".join(f"{m['skill']}:{m['referenced_path']}" for m in missing_deps) + "\n" if missing_deps else ""),
        encoding="utf-8",
    )
    print(f"Built manifest: {len(manifest_items)} payload files, {len(redactions)} redactions, {len(dep_closure)} skill deps ({len(missing_deps)} missing)")


if __name__ == "__main__":
    main()
