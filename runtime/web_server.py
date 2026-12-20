"""Fixed-endpoint Vietnamese Web UI & SSE API server for LocalAIOps-Qwen4-Harness2."""
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import queue
import subprocess
import threading
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from harness2.core.library import Library

from .agent_loop import DEFAULT_DATA_DIR, SessionStore, ensure_default_harness, reflect_and_record, run_agent_turn
from .harness_adapter import run_propose_probe_compose
from .strata_client import DEFAULT_STRATA_URL, get_active_model
from .strata_substrate import STRATA_SURFACE

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
PORT = int(os.environ.get("AIOPS_WEB_PORT", "18000"))
STORE = SessionStore(DEFAULT_DATA_DIR / "data" / "sessions.db")


def collect_version_manifest() -> dict[str, Any]:
    app_root = Path(__file__).resolve().parent.parent
    git_sha = "unknown"
    try:
        git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(app_root), text=True, timeout=3).strip()
    except Exception:
        pass
    files_sha: dict[str, str] = {}
    for sub in ("runtime", "web", "harness2/core"):
        d = app_root / sub
        if d.is_dir():
            for p in sorted(d.glob("*")):
                if p.is_file() and p.suffix in (".py", ".js", ".html", ".css"):
                    rel = str(p.relative_to(app_root)).replace("\\", "/")
                    files_sha[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return {"git_sha": git_sha, "app_root": str(app_root), "files_sha256": files_sha}


def collect_telemetry() -> dict[str, Any]:
    gpus: list[dict[str, Any]] = []
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=index,name,memory.used,memory.total,temperature.gpu,utilization.gpu", "--format=csv,noheader,nounits"],
            text=True,
            timeout=5,
        ).strip()
        for line in out.splitlines():
            p = [x.strip() for x in line.split(",")]
            gpus.append({
                "index": int(p[0]),
                "name": p[1],
                "vram_used_mib": int(p[2]),
                "vram_total_mib": int(p[3]),
                "temp_c": int(p[4]),
                "util_pct": int(p[5]),
            })
    except Exception as exc:
        gpus.append({"error": str(exc)})

    ram = {}
    try:
        mi = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            k, v = line.split(":", 1)
            mi[k.strip()] = int(v.strip().split()[0])
        ram = {
            "total_gib": round(mi["MemTotal"] / (1024 * 1024), 2),
            "used_gib": round((mi["MemTotal"] - mi["MemAvailable"]) / (1024 * 1024), 2),
        }
    except Exception:
        pass

    strata_model = None
    strata_ok = False
    try:
        strata_model = get_active_model(DEFAULT_STRATA_URL, timeout=3)
        strata_ok = True
    except Exception:
        pass

    return {"strata_ok": strata_ok, "model": strata_model, "gpus": gpus, "ram": ram}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send_json(self, code: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        n = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(n) if n > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/health":
            self._send_json(200, {"status": "ok"})
            return
        if path == "/api/version":
            self._send_json(200, collect_version_manifest())
            return
        if path == "/api/telemetry":
            self._send_json(200, collect_telemetry())
            return
        if path == "/api/sessions":
            self._send_json(200, {"sessions": STORE.list_sessions()})
            return
        if path.startswith("/api/sessions/") and path.endswith("/messages"):
            sid = path.split("/")[3]
            self._send_json(200, {"messages": STORE.get_messages(sid)})
            return
        if path == "/api/harness":
            tree = ensure_default_harness(DEFAULT_DATA_DIR / "harness_active", DEFAULT_DATA_DIR / "workspace")
            lib = Library(DEFAULT_DATA_DIR / "harness_library", "aiops", STRATA_SURFACE)
            idx_txt = lib.index.read_text(encoding="utf-8", errors="replace") if lib.exists() else ""
            ws_files = sorted(
                str(p.relative_to(DEFAULT_DATA_DIR / "workspace")).replace("\\", "/")
                for p in (DEFAULT_DATA_DIR / "workspace").rglob("*")
                if p.is_file() and ".tool_outputs" not in p.parts
            )[:100]
            self._send_json(200, {"files": list(tree.keys()), "library_index": idx_txt, "workspace_files": ws_files})
            return
        if path.startswith("/api/files/"):
            rel = urllib.parse.unquote(path[len("/api/files/"):]).lstrip("/")
            ws = (DEFAULT_DATA_DIR / "workspace").resolve()
            target = (ws / rel).resolve()
            if not str(target).startswith(str(ws)) or not target.is_file():
                self._send_json(404, {"error": "file_not_found"})
                return
            data = target.read_bytes()
            ctype, _ = mimetypes.guess_type(str(target))
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        # Serve static Web UI
        rel_ui = "index.html" if path == "/" else path.lstrip("/")
        ui_target = (WEB_DIR / rel_ui).resolve()
        if not str(ui_target).startswith(str(WEB_DIR.resolve())) or not ui_target.is_file():
            self._send_json(404, {"error": "not_found"})
            return
        data = ui_target.read_bytes()
        ctype, _ = mimetypes.guess_type(str(ui_target))
        self.send_response(200)
        self.send_header("Content-Type", ctype or "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/sessions":
            body = self._read_json()
            ses = STORE.create_session(title=str(body.get("title") or "Phiên mới"), domain=str(body.get("domain") or "aiops"))
            self._send_json(201, ses)
            return

        if path == "/api/harness/improve":
            body = self._read_json()
            tid = str(body.get("task_id") or f"ppc_{int(threading.get_ident())}")
            prompt = str(body.get("prompt") or "").strip()
            domain = str(body.get("domain") or "aiops")
            if not prompt:
                self._send_json(400, {"error": "empty_prompt"})
                return
            try:
                res = run_propose_probe_compose(tid, prompt, domain=domain)
            except Exception as exc:
                res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            self._send_json(200 if res.get("ok") else 500, res)
            return

        if path.startswith("/api/sessions/") and path.endswith("/reflect"):
            sid = path.split("/")[3]
            try:
                res = reflect_and_record(STORE, sid)
            except Exception as exc:
                res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            self._send_json(200 if res.get("ok") else 400, res)
            return

        if path.startswith("/api/sessions/") and path.endswith("/chat"):
            sid = path.split("/")[3]
            body = self._read_json()
            prompt = str(body.get("message") or "").strip()
            if not prompt:
                self._send_json(400, {"error": "empty_message"})
                return

            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()

            q: queue.Queue[dict[str, Any] | None] = queue.Queue()

            def _worker() -> None:
                try:
                    run_agent_turn(STORE, sid, prompt, on_event=q.put)
                except Exception as exc:
                    q.put({"type": "error", "error": f"{type(exc).__name__}: {exc}"})
                finally:
                    q.put(None)

            threading.Thread(target=_worker, daemon=True).start()
            while True:
                ev = q.get()
                if ev is None:
                    break
                line = f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode("utf-8")
                self.wfile.write(line)
                self.wfile.flush()
            return

        self._send_json(404, {"error": "not_found"})


def main() -> None:
    ensure_default_harness(DEFAULT_DATA_DIR / "harness_active", DEFAULT_DATA_DIR / "workspace")
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"LocalAIOps-Qwen4-Harness2 Web UI listening on http://0.0.0.0:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
