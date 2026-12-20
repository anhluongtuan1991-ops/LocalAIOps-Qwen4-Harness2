"""General-purpose autonomous tools for the Local AIOps Engineer."""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": "Execute a bash command in the workspace. Use for Linux/Docker/network diagnostics, running Python scripts, SSH, psql, sqlcmd, etc.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "The bash command to run."},
                    "timeout_s": {"type": "integer", "description": "Timeout in seconds (default 60, max 300)."},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a text file with optional line range (1-based).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "start_line": {"type": "integer", "default": 1},
                    "end_line": {"type": "integer", "default": 200},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_fetch",
            "description": "Fetch an HTTP/HTTPS documentation or API URL (GET) and return status + text.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "max_chars": {"type": "integer", "default": 16000},
                },
                "required": ["url"],
            },
        },
    },
]


def _resolve_path(workspace: Path, raw_path: str) -> Path:
    p = Path(raw_path)
    return p if p.is_absolute() else (workspace / p)


def execute_tool(name: str, args: dict[str, Any], workspace: Path) -> dict[str, Any]:
    """Execute one tool call and return structured output (never swallowing errors)."""
    t0 = time.monotonic()
    workspace.mkdir(parents=True, exist_ok=True)
    try:
        if name == "bash":
            cmd = args.get("command")
            if not isinstance(cmd, str) or not cmd.strip():
                return {"ok": False, "exit_code": -1, "error": "EMPTY_COMMAND: 'command' must be a non-empty string"}
            timeout_s = min(300, max(5, int(args.get("timeout_s") or 60)))
            proc = subprocess.run(
                ["bash", "-lc", cmd],
                cwd=str(workspace),
                capture_output=True,
                text=True,
                timeout=timeout_s,
            )
            out = proc.stdout
            err = proc.stderr
            # Preserve full output on disk if large while returning bounded view to context
            full_path = None
            if len(out) + len(err) > 20000:
                dump_dir = workspace / ".tool_outputs"
                dump_dir.mkdir(exist_ok=True)
                full_path = str(dump_dir / f"bash_{int(time.time() * 1000)}.log")
                Path(full_path).write_text(f"=== STDOUT ===\n{out}\n=== STDERR ===\n{err}", encoding="utf-8")
                out = out[:10000] + f"\n...[truncated; full output saved at {full_path}]...\n" + out[-4000:]
                err = err[:4000]
            return {
                "ok": proc.returncode == 0,
                "exit_code": proc.returncode,
                "stdout": out,
                "stderr": err,
                "full_output_path": full_path,
                "elapsed_s": round(time.monotonic() - t0, 3),
            }

        if name == "read_file":
            target = _resolve_path(workspace, str(args.get("path", "")))
            if not target.is_file():
                return {"ok": False, "error": f"File not found: {target}"}
            lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
            start = max(1, int(args.get("start_line") or 1))
            end = min(len(lines), int(args.get("end_line") or (start + 199)))
            numbered = "\n".join(f"{i}: {lines[i - 1]}" for i in range(start, end + 1))
            return {
                "ok": True,
                "path": str(target),
                "total_lines": len(lines),
                "start_line": start,
                "end_line": end,
                "content": numbered,
            }

        if name == "write_file":
            target = _resolve_path(workspace, str(args.get("path", "")))
            target.parent.mkdir(parents=True, exist_ok=True)
            content = str(args.get("content", ""))
            target.write_text(content, encoding="utf-8")
            return {"ok": True, "path": str(target), "bytes_written": len(content.encode("utf-8"))}

        if name == "web_fetch":
            url = str(args.get("url", ""))
            max_chars = min(64000, max(1000, int(args.get("max_chars") or 16000)))
            req = urllib.request.Request(url, headers={"User-Agent": "LocalAIOps-Harness2/0.1"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read(256 * 1024).decode("utf-8", errors="replace")
                return {"ok": True, "status": resp.status, "url": resp.geturl(), "content": raw[:max_chars]}

        return {"ok": False, "error": f"Unknown tool: {name}"}
    except subprocess.TimeoutExpired as exc:
        return {"ok": False, "error": f"Command timed out after {exc.timeout}s", "elapsed_s": round(time.monotonic() - t0, 3)}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "elapsed_s": round(time.monotonic() - t0, 3)}
