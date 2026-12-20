"""Autonomous multi-step agent loop + SQLite session store + Harness² Experience Library."""
from __future__ import annotations

import contextlib
import json
import os
import re
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from harness2.core import tree as HT
from harness2.core.library import Library, has_experience
from harness2.core.tree import Tree

from .strata_client import DEFAULT_STRATA_URL, stream_chat
from .strata_substrate import STRATA_SURFACE
from .tools import TOOL_SCHEMAS, execute_tool

DEFAULT_DATA_DIR = Path(os.environ.get("AIOPS_DATA_DIR", "/data/aiops-qwen4"))
DEFAULT_ENV_CONFIG = Path(os.environ.get("AIOPS_ENV_CONFIG", str(DEFAULT_DATA_DIR / "config" / "environments.json")))

DEFAULT_SYSTEM_PROMPT = """Bạn là Kỹ sư AIOps / SRE / DBA tự chủ chạy cục bộ trên máy chủ Linux (Qwen4-35B-A3B-Compact + Strata + Harness²).

Workspace làm việc: {workspace}
{env_summary}

Nguyên tắc làm việc:
- Tự suy luận và lựa chọn công cụ (`bash`, `read_file`, `write_file`, `web_fetch`) phù hợp với yêu cầu.
- Với hội thoại thông thường, trả lời trực tiếp, không gọi công cụ thừa.
- Với nhiệm vụ kỹ thuật/điều tra/DBA/báo cáo: tự viết script hoặc chạy lệnh thực tế, kiểm chứng kết quả từ đầu ra thật, không suy đoán số liệu chưa đo.
- Trả lời rõ ràng bằng tiếng Việt (trừ code/lệnh/thuật ngữ chuẩn), kèm bằng chứng thực tế đã kiểm chứng."""


def load_env_summary(env_config_path: Path = DEFAULT_ENV_CONFIG) -> str:
    """Load Lab/environment inventory from external config file (never hardcoded in source)."""
    if not env_config_path.is_file():
        return "Tài nguyên Lab: đọc cấu hình động nếu được cung cấp tại " + str(env_config_path)
    try:
        data = json.loads(env_config_path.read_text(encoding="utf-8"))
        envs = data.get("environments") or []
        if not envs:
            return ""
        lines = ["Môi trường Lab được cấu hình (toàn quyền quản trị trong Lab):"]
        for item in envs:
            lines.append(f"- {item.get('name', 'lab')}: {json.dumps(item, ensure_ascii=False)}")
        return "\n".join(lines)
    except Exception as exc:
        return f"Cảnh báo đọc cấu hình môi trường ({env_config_path}): {exc}"


def ensure_default_harness(harness_dir: Path, workspace: Path) -> Tree:
    """Ensure a valid Harness² c1..c8 directory exists without overwriting user/improved edits."""
    sys_p = harness_dir / "systemprompt.md"
    if not sys_p.is_file():
        harness_dir.mkdir(parents=True, exist_ok=True)
        (harness_dir / "tool_descriptions").mkdir(parents=True, exist_ok=True)
        for d in ("sub_agents", "skills", "scripts"):
            (harness_dir / d).mkdir(parents=True, exist_ok=True)
        sys_p.write_text(
            DEFAULT_SYSTEM_PROMPT.format(workspace=str(workspace), env_summary="{env_summary}"),
            encoding="utf-8",
        )
        (harness_dir / "guardrails.md").write_text(
            "Luôn kiểm chứng đầu ra lệnh/SQL thực tế trước khi kết luận. Bảo vệ dữ liệu ngoài Lab (/data/jupyter).",
            encoding="utf-8",
        )
        (harness_dir / "tool_descriptions" / "tool_guidance.md").write_text(
            "Ưu tiên bash cho chẩn đoán Linux/Docker/DB/Python; read_file/write_file cho đọc/ghi tệp; web_fetch cho tra cứu tài liệu.",
            encoding="utf-8",
        )
        (harness_dir / "LongTermMEMORY.md").write_text("", encoding="utf-8")
    return HT.read_tree(STRATA_SURFACE, harness_dir)


class SessionStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, title TEXT NOT NULL, domain TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, reasoning TEXT DEFAULT '', tool_traces TEXT DEFAULT '[]', stats TEXT DEFAULT '{}', created_at REAL NOT NULL)"
            )
            conn.commit()

    def create_session(self, title: str = "Phiên làm việc mới", domain: str = "aiops") -> dict[str, Any]:
        sid = f"ses_{uuid.uuid4().hex[:12]}"
        now = time.time()
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "INSERT INTO sessions (id, title, domain, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (sid, title, domain, now, now),
            )
            conn.commit()
        return {"id": sid, "title": title, "domain": domain, "created_at": now, "updated_at": now}

    def list_sessions(self) -> list[dict[str, Any]]:
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute(
                "SELECT id, title, domain, created_at, updated_at FROM sessions ORDER BY updated_at DESC"
            ).fetchall()
        return [
            {"id": r[0], "title": r[1], "domain": r[2], "created_at": r[3], "updated_at": r[4]}
            for r in rows
        ]

    def get_messages(self, session_id: str) -> list[dict[str, Any]]:
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute(
                "SELECT id, role, content, reasoning, tool_traces, stats, created_at FROM messages WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
        return [
            {
                "id": r[0],
                "role": r[1],
                "content": r[2],
                "reasoning": r[3],
                "tool_traces": json.loads(r[4] or "[]"),
                "stats": json.loads(r[5] or "{}"),
                "created_at": r[6],
            }
            for r in rows
        ]

    def append_message(
        self,
        session_id: str,
        role: str,
        content: str,
        *,
        reasoning: str = "",
        tool_traces: list[dict[str, Any]] | None = None,
        stats: dict[str, Any] | None = None,
        update_title: str | None = None,
    ) -> None:
        now = time.time()
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "INSERT INTO messages (session_id, role, content, reasoning, tool_traces, stats, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    session_id,
                    role,
                    content,
                    reasoning,
                    json.dumps(tool_traces or [], ensure_ascii=False),
                    json.dumps(stats or {}, ensure_ascii=False),
                    now,
                ),
            )
            if update_title:
                conn.execute("UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?", (update_title, now, session_id))
            else:
                conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))
            conn.commit()


def build_system_prompt(
    harness_dir: Path,
    library_root: Path,
    workspace: Path,
    domain: str,
    env_config_path: Path = DEFAULT_ENV_CONFIG,
) -> str:
    tree = ensure_default_harness(harness_dir, workspace)
    env_summary = load_env_summary(env_config_path)
    sys_txt = tree.get("systemprompt.md", "").replace("{env_summary}", env_summary).replace("{workspace}", str(workspace))
    parts = [
        sys_txt,
        tree.get("guardrails.md", ""),
        tree.get("tool_descriptions/tool_guidance.md", ""),
    ]
    mem = tree.get("LongTermMEMORY.md", "").strip()
    if mem:
        parts.append(f"## Bộ nhớ Harness\n{mem}")

    lib = Library(library_root, domain, STRATA_SURFACE)
    if lib.exists():
        # Inject both INDEX.md and actual EXPERIENCE.md lessons so prior verified lessons are reusable in new sessions
        lesson_blocks: list[str] = []
        for entry_id in lib.entries()[-5:]:
            exp_path = lib.entry_dir(entry_id) / "EXPERIENCE.md"
            if exp_path.is_file():
                lesson_blocks.append(exp_path.read_text(encoding="utf-8", errors="replace").strip())
        if lesson_blocks:
            joined = "\n\n---\n\n".join(lesson_blocks)
            parts.append(f"## Kinh nghiệm đã kiểm chứng (Harness² Library)\n{joined[:8000]}")
        else:
            idx_txt = lib.index.read_text(encoding="utf-8", errors="replace").strip()
            if idx_txt:
                parts.append(f"## Kinh nghiệm đã kiểm chứng (Harness² Library)\n{idx_txt[:4000]}")
    return "\n\n".join(p for p in parts if p.strip())


def run_agent_turn(
    store: SessionStore,
    session_id: str,
    user_text: str,
    *,
    data_dir: Path = DEFAULT_DATA_DIR,
    base_url: str = DEFAULT_STRATA_URL,
    domain: str = "aiops",
    max_steps: int = 16,
    max_continuations: int = 2,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    workspace = data_dir / "workspace"
    harness_dir = data_dir / "harness_active"
    library_root = data_dir / "harness_library"
    traj_dir = data_dir / "trajectories"
    traj_dir.mkdir(parents=True, exist_ok=True)

    prior = store.get_messages(session_id)
    title_update = user_text.strip().splitlines()[0][:60] if not prior else None
    store.append_message(session_id, "user", user_text, update_title=title_update)

    sys_prompt = build_system_prompt(harness_dir, library_root, workspace, domain)
    llm_msgs: list[dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
    for m in prior[-12:]:
        llm_msgs.append({"role": m["role"], "content": m["content"]})
    llm_msgs.append({"role": "user", "content": user_text})

    traces: list[dict[str, Any]] = []
    reasoning_all: list[str] = []
    total_prompt_toks = 0
    total_comp_toks = 0
    t_start = time.monotonic()
    traj_path = traj_dir / f"{session_id}.jsonl"

    final_parts: list[str] = []
    terminal_status = "INCOMPLETE"
    last_finish = ""
    continuations_used = 0

    try:
        for step in range(1, max_steps + 1):
            if on_event:
                on_event({"type": "step_start", "step": step, "max_steps": max_steps})
            res = stream_chat(llm_msgs, tools=TOOL_SCHEMAS, base_url=base_url, on_event=on_event)
            total_prompt_toks += res.prompt_tokens
            total_comp_toks += res.completion_tokens
            last_finish = res.finish_reason
            if res.reasoning:
                reasoning_all.append(res.reasoning)

            if not res.tool_calls:
                if res.content:
                    final_parts.append(res.content)
                if res.finish_reason == "length" and continuations_used < max_continuations:
                    continuations_used += 1
                    llm_msgs.append({"role": "assistant", "content": res.content or ""})
                    llm_msgs.append({"role": "user", "content": "Tiếp tục phần còn lại ngay từ chỗ vừa dừng."})
                    continue
                if res.finish_reason == "length":
                    terminal_status = "INCOMPLETE"
                else:
                    terminal_status = "DONE"
                with traj_path.open("a", encoding="utf-8") as tf:
                    tf.write(
                        json.dumps(
                            {"type": "assistant_final", "status": terminal_status, "finish_reason": last_finish, "text": "\n".join(final_parts)},
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                break

            llm_msgs.append({"role": "assistant", "content": res.content or "", "tool_calls": res.tool_calls})
            for tc in res.tool_calls:
                fn_name = tc["function"]["name"]
                raw_args = tc["function"]["arguments"] or "{}"
                parse_err: str | None = None
                try:
                    parsed_args = json.loads(raw_args)
                    if not isinstance(parsed_args, dict):
                        parse_err = f"INVALID_TOOL_JSON: expected JSON object, got {type(parsed_args).__name__}"
                except json.JSONDecodeError as exc:
                    parse_err = f"INVALID_TOOL_JSON: {exc}. Emit valid JSON arguments."
                    parsed_args = {"_raw": raw_args}

                if on_event:
                    on_event({"type": "tool_call", "step": step, "name": fn_name, "arguments": parsed_args})
                with traj_path.open("a", encoding="utf-8") as tf:
                    tf.write(json.dumps({"type": "tool_call", "name": fn_name, "arguments": parsed_args}, ensure_ascii=False) + "\n")

                if parse_err is not None:
                    tool_out = {"ok": False, "exit_code": -1, "error": parse_err}
                else:
                    tool_out = execute_tool(fn_name, parsed_args, workspace)

                traces.append({"step": step, "name": fn_name, "arguments": parsed_args, "result": tool_out})
                if on_event:
                    on_event({"type": "tool_result", "step": step, "name": fn_name, "result": tool_out})
                with traj_path.open("a", encoding="utf-8") as tf:
                    tf.write(json.dumps({"type": "tool_result", "name": fn_name, "result": tool_out}, ensure_ascii=False) + "\n")

                llm_msgs.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": json.dumps(tool_out, ensure_ascii=False),
                    }
                )
        else:
            terminal_status = "INCOMPLETE"
            if not final_parts:
                final_parts.append("Đã đạt giới hạn số bước thực thi; tác vụ chưa hoàn tất hoàn toàn (INCOMPLETE).")
    except Exception as exc:
        terminal_status = "ERROR"
        final_parts.append(f"[ERROR] {type(exc).__name__}: {exc}")

    final_text = "\n".join(p for p in final_parts if p).strip()
    elapsed_s = round(time.monotonic() - t_start, 3)
    stats = {
        "status": terminal_status,
        "finish_reason": last_finish,
        "steps": len(traces),
        "continuations": continuations_used,
        "prompt_tokens": total_prompt_toks,
        "completion_tokens": total_comp_toks,
        "elapsed_s": elapsed_s,
    }
    store.append_message(
        session_id,
        "assistant",
        final_text,
        reasoning="\n\n".join(reasoning_all),
        tool_traces=traces,
        stats=stats,
    )
    if on_event:
        on_event({"type": "done", "status": terminal_status, "content": final_text, "stats": stats, "tool_traces": traces})
    return {"status": terminal_status, "content": final_text, "stats": stats, "tool_traces": traces}


def verify_evidence_against_traces(evidence: str, traces: list[dict[str, Any]]) -> tuple[bool, str]:
    """Verify that reflection evidence references actual observed tool traces (never ungrounded claims)."""
    if not traces:
        return False, "UNGROUNDED_REFLECTION: session has 0 tool traces; cannot store operational experience without observed execution"
    trace_blob = json.dumps(traces, ensure_ascii=False).lower()
    # Extract concrete technical tokens (paths, exit codes, commands, identifiers >= 4 chars) from evidence
    tokens = set(re.findall(r"[a-z0-9_./:-]{4,}", evidence.lower()))
    matched = [t for t in tokens if t in trace_blob]
    if len(matched) < 2:
        return False, "UNGROUNDED_REFLECTION: evidence does not match observed tool traces in this session"
    return True, f"verified_tokens={len(matched)}"


def reflect_and_record(
    store: SessionStore,
    session_id: str,
    *,
    data_dir: Path = DEFAULT_DATA_DIR,
    base_url: str = DEFAULT_STRATA_URL,
    domain: str = "aiops",
) -> dict[str, Any]:
    """Use Strata + Harness² Library to reflect on a real session and store trace-verified experience."""
    msgs = store.get_messages(session_id)
    if not msgs:
        return {"ok": False, "error": "empty_session"}
    all_traces: list[dict[str, Any]] = []
    for m in msgs:
        all_traces.extend(m.get("tool_traces") or [])
    if not all_traces:
        return {"ok": False, "error": "UNGROUNDED_REFLECTION: session has no tool traces to verify"}

    workspace = data_dir / "workspace"
    harness_dir = data_dir / "harness_active"
    library_root = data_dir / "harness_library"
    tree = ensure_default_harness(harness_dir, workspace)

    transcript = json.dumps(msgs[-4:], ensure_ascii=False)[:12000]
    prompt = (
        "Hãy rút kinh nghiệm từ phiên làm việc thực tế dưới đây theo chuẩn Harness² Experience Library.\n"
        "Chỉ trả về một JSON object duy nhất với đúng 3 trường string: "
        '{"cue": "khi nào áp dụng", "lesson": "bài học kỹ thuật súc tích", "evidence": "bằng chứng thực tế trích từ lệnh/đầu ra tool trong phiên"}.\n\n'
        f"Phiên {session_id}:\n{transcript}"
    )
    res = stream_chat([{"role": "user", "content": prompt}], base_url=base_url, temperature=0.1, max_tokens=2048)
    raw = (res.content or res.reasoning or "").strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end <= start:
        return {"ok": False, "error": "reflection_not_json", "raw": raw[:300]}
    try:
        exp = json.loads(raw[start : end + 1], strict=False)
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": f"reflection_json_decode_error: {exc}", "raw": raw[start : end + 1][:300]}
    if not has_experience(exp):
        return {"ok": False, "error": "incomplete_experience", "parsed": exp}

    ok_ev, ev_note = verify_evidence_against_traces(str(exp.get("evidence", "")), all_traces)
    if not ok_ev:
        return {"ok": False, "error": ev_note, "parsed": exp}

    lib = Library(library_root, domain, STRATA_SURFACE)
    lib.add(task_id=session_id, harness=tree, experience=exp)
    return {"ok": True, "experience": exp, "verification": ev_note, "index_path": str(lib.index)}
