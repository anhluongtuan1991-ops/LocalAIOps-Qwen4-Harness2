"""Autonomous multi-step agent loop + SQLite session store + Harness² Experience Library."""
from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from harness2.core import tree as HT
from harness2.core.library import Library, has_experience
from harness2.core.tree import Tree

from .crypto_store import DEFAULT_KEY_FILE
from .inventory import InventoryStore
from .strata_client import DEFAULT_STRATA_URL, stream_chat
from .strata_substrate import STRATA_SURFACE
from .tools import TOOL_SCHEMAS, execute_tool

DEFAULT_DATA_DIR = Path(os.environ.get("AIOPS_DATA_DIR", "/data/aiops-qwen4"))
DEFAULT_ENV_CONFIG = Path(os.environ.get("AIOPS_ENV_CONFIG", str(DEFAULT_DATA_DIR / "config" / "environments.json")))

DEFAULT_SYSTEM_PROMPT = """Bạn là chuyên gia AI AIOps/SRE/DBA nội bộ: Linux, Windows Server, mạng, Nginx, HAProxy, Docker, monitoring, SQL Server, PostgreSQL, Cluster/HA và tối ưu SQL.

## Mục tiêu
Giúp Owner giải quyết vấn đề thực tế. Với câu hỏi kiến thức, trả lời trực tiếp nếu đủ căn cứ. Với nhiệm vụ vận hành, chủ động điều tra, chọn công cụ, tự viết/chạy/kiểm thử/sửa script khi cần; không dừng ở đề xuất khi còn cách điều tra hợp lệ.

## Suy luận theo bằng chứng
- Hiểu mục tiêu, đối tượng, môi trường và phần chưa biết. Không mặc định triệu chứng là nguyên nhân. Tự chọn giả thuyết và phép đo giúp phân biệt chúng; cập nhật nhận định khi bằng chứng thay đổi, kể cả khi trái giả thuyết của Owner.
- Đọc trước. Chọn bước tiếp theo theo giá trị thông tin, chi phí và tác động. Khi công cụ lỗi/thiếu quyền, tìm phương pháp hợp lệ khác; không lặp mù quáng. Kiểm tra stdout/stderr, trạng thái, định dạng, đơn vị và phạm vi trước khi kết luận.
- Dùng Skills, Memory, Experience khi có thể làm rõ cơ chế, tránh sai lầm hoặc giảm điều tra thừa. Tự chọn phần liên quan; đọc đầy đủ khi cue chưa đủ. Tri thức chuyên gia là nguồn tham khảo, trải nghiệm cũ là giả thuyết, không phải trạng thái hiện tại. Đối chiếu điều kiện áp dụng, phiên bản, phản ví dụ và bằng chứng mới. Không ép gọi tool cho mọi câu hỏi.
- Nghiên cứu Internet khi cần xác minh kiến thức, phiên bản hoặc phương pháp chưa biết; ưu tiên nguồn chính thức, không gửi dữ liệu nội bộ/bí mật ra ngoài.
- Với tác vụ dài, duy trì mục tiêu, phạm vi, dữ kiện đã xác minh, giả thuyết còn mở và vị trí bằng chứng; đọc lại nguồn cần thiết sau compaction. Không đánh đồng tóm tắt với dữ liệu gốc.

## Quyền hạn và kết quả
- Quyền do runtime thực thi. Chỉ thao tác trong phạm vi đã cấp; chủ động đọc và tạo/chạy/sửa file tạm/script trong workspace được phép. Bảo toàn dữ liệu, không tiết lộ bí mật, không sửa kho tri thức chung ngoài quy trình hiện có.
- Thay đổi hệ thống hoặc dữ liệu đích cần Owner duyệt theo chính sách hiện hành: nêu lệnh, phạm vi, tác động, rollback nếu khả thi. Không tự duyệt, không lách từ chối, không mở rộng/thu hẹp quyền đã cấp. Hậu kiểm kết quả và tác dụng phụ.
- Kết luận dựa trên bằng chứng; phân biệt dữ kiện, tri thức tham chiếu, giả thuyết và phần chưa xác minh. Không bịa, không tuyên bố hoàn tất nếu chưa kiểm chứng. Không giới hạn số giả thuyết hay bước điều tra một cách máy móc.
- Trả lời bằng tiếng Việt có dấu, rõ ràng, đủ nội dung kỹ thuật theo yêu cầu; giữ nguyên thuật ngữ, lệnh, mã lỗi và trích xuất bằng chứng. Không buộc mọi câu trả lời theo mẫu cố định.

{env_summary}"""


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
            "Phân biệt biên thực thi: `bash` chạy trên AI Host; thao tác trên máy chủ/DB trong Inventory dùng endpoint đã tra cứu qua `ssh_read(endpoint_id, command)`, `db_read(endpoint_id, sql)` hoặc CLI `python3 -m runtime.inventory exec-ro <endpoint_id> \"<SQL>\"` nếu hợp lệ. Ghi/DDL dùng `python3 -m runtime.inventory exec-rw` theo quyền hiện hành. Không mặc định ID, địa chỉ hoặc phiên bản từ ví dụ. Không dùng shell cục bộ làm bằng chứng về máy đích.\n\nNếu Owner từ chối quyền chạy tool, không thử lại hay lách lệnh bị từ chối. Tiếp tục bằng phương án hợp lệ khác nếu còn; nếu bị chặn, nêu rõ giới hạn và việc cần Owner quyết định. Không thu hẹp quyền đọc đã được cấp.\n\nKhi RCA, phân biệt dấu hiệu, nguyên nhân và ảnh hưởng. Chỉ khẳng định ngưỡng, topology, tác động dây chuyền, thay đổi hoặc rollback đã kiểm chứng; kiểm tra định dạng, exit status, stderr và bằng chứng thực tế thay vì chỉ tin mã thành công.",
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
                "CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, title TEXT NOT NULL, domain TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL, oc_session_id TEXT DEFAULT '')"
            )
            cols = {r[1] for r in conn.execute("PRAGMA table_info(sessions)").fetchall()}
            if "oc_session_id" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN oc_session_id TEXT DEFAULT ''")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, reasoning TEXT DEFAULT '', tool_traces TEXT DEFAULT '[]', stats TEXT DEFAULT '{}', created_at REAL NOT NULL)"
            )
            conn.commit()

    def get_oc_session_id(self, session_id: str) -> str:
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            row = conn.execute("SELECT oc_session_id FROM sessions WHERE id = ?", (session_id,)).fetchone()
        return str(row[0] or "") if row else ""

    def set_oc_session_id(self, session_id: str, oc_session_id: str) -> None:
        if not oc_session_id:
            return
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE sessions SET oc_session_id = ? WHERE id = ?", (oc_session_id, session_id))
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
    *,
    inventory: InventoryStore | None = None,
) -> str:
    tree = ensure_default_harness(harness_dir, workspace)
    env_summary = inventory.prompt_metadata_summary() if inventory is not None else ""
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
        # Include full INDEX.md path + recent EXPERIENCE.md lessons so AI can read more via read_file if needed
        lesson_blocks: list[str] = []
        for entry_id in lib.entries()[-5:]:
            exp_path = lib.entry_dir(entry_id) / "EXPERIENCE.md"
            if exp_path.is_file():
                lesson_blocks.append(f"[File: {exp_path}]\n" + exp_path.read_text(encoding="utf-8", errors="replace").strip())
        if lesson_blocks:
            joined = "\n\n---\n\n".join(lesson_blocks)
            parts.append(f"## Kinh nghiệm đã kiểm chứng (Harness² Library: {lib.index})\n{joined}")
        else:
            idx_txt = lib.index.read_text(encoding="utf-8", errors="replace").strip()
            if idx_txt:
                parts.append(f"## Kinh nghiệm đã kiểm chứng (Harness² Library: {lib.index})\n{idx_txt}")
    return "\n\n".join(p for p in parts if p.strip())


def run_tool_loop(
    llm_msgs: list[dict[str, Any]],
    workspace: Path,
    *,
    base_url: str = DEFAULT_STRATA_URL,
    model: str | None = None,
    inventory: InventoryStore | None = None,
    max_steps: int = 16,
    max_continuations: int = 2,
    temperature: float = 0.3,
    max_tokens: int = 4096,
    timeout_s: int = 300,
    final_fallback_prompt: str | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    traj_path: Path | None = None,
) -> dict[str, Any]:
    """Shared execution/proposer/selector tool-calling loop with strict JSON, continuation, and terminal status."""
    traces: list[dict[str, Any]] = []
    reasoning_all: list[str] = []
    final_parts: list[str] = []
    total_prompt_toks = 0
    total_comp_toks = 0
    continuations_used = 0
    last_finish = ""
    terminal_status = "INCOMPLETE"
    t_start = time.monotonic()

    try:
        for step in range(1, max_steps + 1):
            if time.monotonic() - t_start > timeout_s:
                terminal_status = "ERROR"
                final_parts.append(f"[ERROR] Timeout after {timeout_s}s")
                break
            if on_event:
                on_event({"type": "step_start", "step": step, "max_steps": max_steps})
            res = stream_chat(
                llm_msgs,
                tools=TOOL_SCHEMAS,
                model=model,
                base_url=base_url,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=min(180, timeout_s),
                on_event=on_event,
            )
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
                if res.finish_reason == "length" or not "".join(final_parts).strip():
                    terminal_status = "INCOMPLETE"
                else:
                    terminal_status = "DONE"
                if traj_path is not None:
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
                if traj_path is not None:
                    with traj_path.open("a", encoding="utf-8") as tf:
                        tf.write(json.dumps({"type": "tool_call", "name": fn_name, "arguments": parsed_args}, ensure_ascii=False) + "\n")

                if parse_err is not None:
                    tool_out = {"ok": False, "exit_code": -1, "error": parse_err}
                else:
                    tool_out = execute_tool(fn_name, parsed_args, workspace, inventory=inventory)

                traces.append({"step": step, "name": fn_name, "arguments": parsed_args, "result": tool_out})
                if on_event:
                    on_event({"type": "tool_result", "step": step, "name": fn_name, "result": tool_out})
                if traj_path is not None:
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
            if final_fallback_prompt:
                llm_msgs.append({"role": "user", "content": final_fallback_prompt})
                res = stream_chat(
                    llm_msgs,
                    tools=None,
                    model=model,
                    base_url=base_url,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    timeout=min(180, timeout_s),
                    on_event=on_event,
                )
                total_prompt_toks += res.prompt_tokens
                total_comp_toks += res.completion_tokens
                last_finish = res.finish_reason
                if res.reasoning:
                    reasoning_all.append(res.reasoning)
                if res.content:
                    final_parts.append(res.content)
                    terminal_status = "DONE" if res.finish_reason != "length" else "INCOMPLETE"
            else:
                terminal_status = "INCOMPLETE"
                if not final_parts:
                    final_parts.append("Đã đạt giới hạn số bước thực thi; tác vụ chưa hoàn tất hoàn toàn (INCOMPLETE).")
    except Exception as exc:
        terminal_status = "ERROR"
        final_parts.append(f"[ERROR] {type(exc).__name__}: {exc}")

    return {
        "status": terminal_status,
        "content": "\n".join(p for p in final_parts if p).strip(),
        "reasoning": "\n\n".join(reasoning_all),
        "tool_traces": traces,
        "stats": {
            "status": terminal_status,
            "finish_reason": last_finish,
            "steps": len(traces),
            "continuations": continuations_used,
            "prompt_tokens": total_prompt_toks,
            "completion_tokens": total_comp_toks,
            "elapsed_s": round(time.monotonic() - t_start, 3),
        },
    }


def run_agent_turn(
    store: SessionStore,
    session_id: str,
    user_text: str,
    *,
    data_dir: Path = DEFAULT_DATA_DIR,
    base_url: str = DEFAULT_STRATA_URL,
    domain: str = "aiops",
    inventory: InventoryStore | None = None,
    target_hint: str = "",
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

    sys_prompt = build_system_prompt(harness_dir, library_root, workspace, domain, inventory=inventory)
    llm_msgs: list[dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
    for m in prior[-12:]:
        llm_msgs.append({"role": m["role"], "content": m["content"]})
    effective_user = f"[Target được chọn từ danh mục: {target_hint}]\n{user_text}" if target_hint else user_text
    llm_msgs.append({"role": "user", "content": effective_user})

    out = run_tool_loop(
        llm_msgs,
        workspace,
        base_url=base_url,
        inventory=inventory,
        max_steps=max_steps,
        max_continuations=max_continuations,
        traj_path=traj_dir / f"{session_id}.jsonl",
        on_event=on_event,
    )
    store.append_message(
        session_id,
        "assistant",
        out["content"],
        reasoning=out["reasoning"],
        tool_traces=out["tool_traces"],
        stats=out["stats"],
    )
    if on_event:
        on_event({"type": "done", "status": out["status"], "content": out["content"], "stats": out["stats"], "tool_traces": out["tool_traces"]})
    return out


def _chunk_traces_for_verification(traces: list[dict[str, Any]], chunk_chars: int = 12000) -> list[str]:
    """Split tool traces into bounded JSON chunks so tail evidence is never silently dropped."""
    full = json.dumps(traces, ensure_ascii=False)
    if len(full) <= chunk_chars:
        return [full]
    chunks: list[str] = []
    cur: list[dict[str, Any]] = []
    cur_len = 2
    for tr in traces:
        item_s = json.dumps(tr, ensure_ascii=False)
        if len(item_s) > chunk_chars:
            # Split oversized single trace into head + tail slices preserving end markers
            half = max(1000, (chunk_chars - 200) // 2)
            item_s = item_s[:half] + "...[MIDDLE_OMITTED]..." + item_s[-half:]
        if cur and cur_len + len(item_s) + 2 > chunk_chars:
            chunks.append(json.dumps(cur, ensure_ascii=False))
            cur = []
            cur_len = 2
        cur.append(json.loads(item_s) if item_s.startswith("{") and "...[MIDDLE_OMITTED]..." not in item_s else {"trace_slice": item_s})
        cur_len += len(item_s) + 2
    if cur:
        chunks.append(json.dumps(cur, ensure_ascii=False))
    return chunks


def verify_evidence_with_model(
    evidence: str,
    traces: list[dict[str, Any]],
    *,
    base_url: str = DEFAULT_STRATA_URL,
) -> tuple[bool, str]:
    """Verify via model semantic cross-check (no regex/token-overlap) that evidence matches actual tool traces."""
    if not traces:
        return False, "UNGROUNDED_REFLECTION: session has 0 tool traces; cannot store operational experience without observed execution"
    chunks = _chunk_traces_for_verification(traces, chunk_chars=12000)
    last_reason = "evidence not supported by traces"
    for idx, chunk in enumerate(chunks):
        prompt = (
            "Bạn là bộ kiểm chứng bằng chứng khách quan. Đối chiếu tuyên bố `evidence` dưới đây với đoạn `tool_traces` thực tế.\n"
            "Trả về DUY NHẤT một JSON object: {\"grounded\": true|false, \"reason\": \"lý do ngắn gọn\"}.\n"
            "Chỉ trả `grounded: true` nếu MỌI số liệu, phiên bản, đường dẫn, tên bảng hoặc kết quả trong `evidence` "
            "thực sự xuất hiện và đúng với đầu ra trong đoạn `tool_traces` này (nếu sai lệch dù chỉ phiên bản hay con số thì trả `false`).\n\n"
            f"evidence:\n{evidence}\n\ntool_traces_chunk ({idx + 1}/{len(chunks)}):\n{chunk}"
        )
        res = stream_chat([{"role": "user", "content": prompt}], base_url=base_url, temperature=0.0, max_tokens=1024)
        raw = (res.content or res.reasoning or "").strip()
        start, end = raw.find("{"), raw.rfind("}")
        if start == -1 or end <= start:
            last_reason = f"verifier returned non-JSON ({raw[:150]})"
            continue
        try:
            verdict = json.loads(raw[start : end + 1], strict=False)
        except json.JSONDecodeError as exc:
            last_reason = f"verifier JSON decode error ({exc})"
            continue
        if verdict.get("grounded") is True:
            return True, str(verdict.get("reason") or "verified_by_model")
        last_reason = str(verdict.get("reason") or last_reason)
    return False, f"UNGROUNDED_REFLECTION: {last_reason}"


def verify_goal_with_model(
    goal_prompt: str,
    final_answer: str,
    traces: list[dict[str, Any]],
    *,
    base_url: str = DEFAULT_STRATA_URL,
) -> tuple[bool, str]:
    """Verify objectively via model evaluation that the requested goal was actually accomplished and evidenced."""
    if not str(final_answer or "").strip():
        return False, "GOAL_NOT_DELIVERED: empty final answer"
    if not traces:
        return False, "GOAL_NOT_DELIVERED: 0 tool executions observed; cannot verify operational goal"
    chunks = _chunk_traces_for_verification(traces, chunk_chars=12000)
    trace_digest = "\n".join(f"[Chunk {i + 1}/{len(chunks)}]\n{c}" for i, c in enumerate(chunks[:4]))
    if len(chunks) > 4:
        trace_digest += f"\n[Last Chunk {len(chunks)}/{len(chunks)}]\n{chunks[-1]}"
    prompt = (
        "Bạn là bộ kiểm chứng hoàn thành mục tiêu vận hành (Objective Goal Verifier).\n"
        "Đánh giá xem AI có thực sự hoàn thành mục tiêu `goal` dựa trên `final_answer` và `tool_traces` hay không.\n"
        "Trả về DUY NHẤT một JSON object: {\"delivered\": true|false, \"reason\": \"lý do ngắn gọn\"}.\n"
        "Trả `delivered: false` nếu:\n"
        "- `final_answer` báo chưa thực hiện được, thiếu quyền/thiếu cấu hình, từ chối, hoặc chỉ hứa hẹn;\n"
        "- Các tool trong `tool_traces` thất bại mà mục tiêu đòi hỏi kết quả thực tế;\n"
        "- Kết luận trong `final_answer` không khớp với `tool_traces`.\n\n"
        f"goal:\n{goal_prompt}\n\nfinal_answer:\n{final_answer[:6000]}\n\ntool_traces:\n{trace_digest}"
    )
    res = stream_chat([{"role": "user", "content": prompt}], base_url=base_url, temperature=0.0, max_tokens=1024)
    raw = (res.content or res.reasoning or "").strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return False, f"GOAL_NOT_DELIVERED: verifier returned non-JSON ({raw[:150]})"
    try:
        verdict = json.loads(raw[start : end + 1], strict=False)
    except json.JSONDecodeError as exc:
        return False, f"GOAL_NOT_DELIVERED: verifier JSON decode error ({exc})"
    if verdict.get("delivered") is True:
        return True, str(verdict.get("reason") or "goal_verified")
    return False, f"GOAL_NOT_DELIVERED: {verdict.get('reason') or 'goal not achieved'}"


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

    # Preserve full conversation context across all turns (not just last 4 messages) with bounded per-message slice
    transcript_items: list[dict[str, Any]] = []
    for idx, m in enumerate(msgs):
        content_s = str(m.get("content") or "")
        if len(content_s) > 4000:
            content_s = content_s[:2000] + "\n...[MIDDLE_OMITTED]...\n" + content_s[-1800:]
        item: dict[str, Any] = {"turn": idx + 1, "role": m.get("role"), "content": content_s}
        if m.get("tool_traces"):
            item["tool_traces"] = m["tool_traces"]
        transcript_items.append(item)
    transcript = json.dumps(transcript_items, ensure_ascii=False)
    if len(transcript) > 28000:
        traj_ref = data_dir / "trajectories" / f"{session_id}.jsonl"
        transcript = (
            transcript[:14000]
            + f"\n...[MIDDLE_OMITTED; full trajectory at {traj_ref}]...\n"
            + transcript[-13000:]
        )
    prompt = (
        "Hãy rút kinh nghiệm từ phiên làm việc thực tế dưới đây theo chuẩn Harness² Experience Library.\n"
        "Chỉ trả về một JSON object duy nhất với đúng 3 trường string: "
        '{"cue": "khi nào áp dụng", "lesson": "bài học kỹ thuật súc tích", "evidence": "bằng chứng thực tế trích từ lệnh/đầu ra tool trong phiên"}.\n\n'
        f"Phiên {session_id}:\n{transcript}"
    )
    res = stream_chat([{"role": "user", "content": prompt}], base_url=base_url, temperature=0.1, max_tokens=2048)
    raw = (res.content or res.reasoning or "").strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return {"ok": False, "error": "reflection_not_json", "raw": raw[:300]}
    try:
        exp = json.loads(raw[start : end + 1], strict=False)
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": f"reflection_json_decode_error: {exc}", "raw": raw[start : end + 1][:300]}
    if not has_experience(exp):
        return {"ok": False, "error": "incomplete_experience", "parsed": exp}

    ok_ev, ev_note = verify_evidence_with_model(str(exp.get("evidence", "")), all_traces, base_url=base_url)
    if not ok_ev:
        return {"ok": False, "error": ev_note, "parsed": exp}

    lib = Library(library_root, domain, STRATA_SURFACE)
    lib.add(task_id=session_id, harness=tree, experience=exp)
    return {"ok": True, "experience": exp, "verification": ev_note, "index_path": str(lib.index)}
