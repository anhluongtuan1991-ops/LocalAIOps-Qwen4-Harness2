"""Native-first Harness² + OpenCode launcher wiring (zero compensating runtime, zero core edits)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from harness2.core import schedule
from harness2.core.library import Library
from harness2.core.proposer import Proposer
from harness2.core.spec import BenchPrompts, BenchSpec, ChannelSpec
from harness2.core.tree import Tree
from harness2.substrate.base import Install, RunRequest
from harness2.substrate.opencode import OPENCODE_SURFACE, OpencodeSubstrate

from .agent_loop import DEFAULT_DATA_DIR, ensure_default_harness
from .inventory import InventoryStore
from .strata_client import DEFAULT_STRATA_URL, get_active_model


@dataclass
class LabTask:
    task_id: str
    domain: str
    prompt: str


def _oc_model_id(raw_model: str) -> str:
    return raw_model if "/" in raw_model else f"strata/{raw_model}"


def extract_opencode_text(trajectory_path: Path) -> str:
    """Extract concatenated assistant text parts from native OpenCode JSON event stream."""
    if not trajectory_path.is_file():
        return ""
    texts: list[str] = []
    for raw in trajectory_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "text":
            part = ev.get("part") or {}
            txt = str(part.get("text") or "").strip()
            if txt:
                texts.append(txt)
    return "\n\n".join(texts).strip()


def build_opencode_agents_md(staging_dir: Path, inventory: InventoryStore | None = None) -> str:
    """Compose AGENTS.md from staged Harness² always-on files and secret-free inventory metadata."""
    parts: list[str] = []
    for rel in OPENCODE_SURFACE.always_on:
        p = staging_dir / rel
        if p.is_file():
            txt = p.read_text(encoding="utf-8", errors="replace").strip()
            if txt:
                parts.append(txt)
    if inventory is not None:
        meta = inventory.prompt_metadata_summary().strip()
        if meta:
            cli_hint = (
                "Truy cập danh mục và kết nối qua tài khoản mã hóa bằng CLI (không lộ mật khẩu):\n"
                "- `python3 -m runtime.inventory list`\n"
                "- `python3 -m runtime.inventory get <tên/alias>`\n"
                "- `python3 -m runtime.inventory test <endpoint_id>`\n"
                "- `python3 -m runtime.inventory exec <endpoint_id> \"<lệnh/SQL>\"`"
            )
            parts.append(f"# CONFIGURED INVENTORY\n{meta}\n\n{cli_hint}")
    return "\n\n---\n\n".join(parts)


def run_opencode_native(
    prompt: str,
    workspace: Path,
    *,
    model: str,
    staging_dir: Path | None = None,
    inventory: InventoryStore | None = None,
    title: str = "aiops",
    timeout: int = 3600,
    steps: int = 120,
    trajectory_out: Path | None = None,
    on_event: Any = None,
) -> dict[str, Any]:
    """Execute one prompt through upstream OpenCode v1.14.18 CLI (Strata provider)."""
    substrate = OpencodeSubstrate()
    substrate.preflight()
    workspace.mkdir(parents=True, exist_ok=True)
    if staging_dir is not None and staging_dir.is_dir():
        shutil.copytree(staging_dir, workspace, dirs_exist_ok=True)
        for folder in ("skills", "plugin", "sub_agents"):
            src_sub = staging_dir / folder
            if src_sub.is_dir():
                dst_sub = workspace / ".opencode" / folder
                dst_sub.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(src_sub, dst_sub, dirs_exist_ok=True)
        agents_txt = build_opencode_agents_md(staging_dir, inventory=inventory)
        if agents_txt:
            (workspace / "AGENTS.md").write_text(agents_txt, encoding="utf-8")
    elif inventory is not None and not (workspace / "AGENTS.md").is_file():
        (workspace / "AGENTS.md").write_text(
            f"# CONFIGURED INVENTORY\n{inventory.prompt_metadata_summary()}\n\n"
            "CLI: `python3 -m runtime.inventory list|get|test|exec`",
            encoding="utf-8",
        )

    oc_cfg_path = workspace / "opencode.json"
    if not oc_cfg_path.is_file():
        oc_cfg_path.write_text(json.dumps({"agent": {"build": {"steps": steps}}}, indent=2), encoding="utf-8")

    oc_model = _oc_model_id(model)
    app_root = Path(__file__).resolve().parent.parent
    argv = substrate.run_argv(prompt, workspace, oc_model, title=title, variant="high")
    env = substrate.run_env(os.environ, workspace, extra_allowed=(str(app_root),), model=oc_model)
    env["XDG_DATA_HOME"] = str(workspace / ".ocdata")
    env["XDG_STATE_HOME"] = str(workspace / ".ocstate")
    env["PATH"] = f"{Path(sys.executable).parent}:{env.get('PATH', os.environ.get('PATH', ''))}"
    env["PYTHONPATH"] = f"{os.environ.get('PYTHONPATH', '')}:{app_root}".strip(":")
    if inventory is not None:
        env["AIOPS_DB_PATH"] = str(inventory.db_path)

    t0 = time.monotonic()
    proc = subprocess.Popen(
        argv,
        cwd=workspace,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    raw_lines: list[str] = []
    timed_out = False
    assert proc.stdout is not None

    def _read_stdout() -> None:
        assert proc.stdout is not None
        try:
            for raw_line in proc.stdout:
                raw_lines.append(raw_line)
                if on_event is not None:
                    s = raw_line.strip()
                    if s.startswith("{"):
                        try:
                            on_event(json.loads(s))
                        except json.JSONDecodeError:
                            pass
        except Exception:
            pass

    def _on_timeout() -> None:
        nonlocal timed_out
        timed_out = True
        try:
            proc.kill()
        except OSError:
            pass

    reader = threading.Thread(target=_read_stdout, daemon=True)
    timer = threading.Timer(timeout, _on_timeout)
    reader.start()
    timer.start()
    try:
        rc = proc.wait(timeout=timeout + 2)
    except subprocess.TimeoutExpired:
        _on_timeout()
        rc = -1
    finally:
        timer.cancel()
    reader.join(timeout=2)
    stderr = proc.stderr.read() if (proc.stderr is not None and not timed_out) else ""
    if timed_out:
        rc = -1
        stderr = f"OpenCode timed out after {timeout}s"

    raw_text = "".join(raw_lines)
    if trajectory_out is not None:
        trajectory_out.parent.mkdir(parents=True, exist_ok=True)
        trajectory_out.write_text(raw_text, encoding="utf-8")
    return {
        "ok": rc == 0,
        "exit_code": rc,
        "stdout": raw_text,
        "stderr": stderr,
        "elapsed_s": round(time.monotonic() - t0, 3),
    }


class NativeHarnessAdapter:
    """BenchmarkAdapter wiring upstream Harness² schedule.run_task to native OpenCode + Strata."""

    def __init__(
        self,
        tasks_list: list[LabTask],
        *,
        data_dir: Path = DEFAULT_DATA_DIR,
        base_url: str = DEFAULT_STRATA_URL,
        runs_root: Path | None = None,
        inventory: InventoryStore | None = None,
    ) -> None:
        self.data_dir = data_dir
        self.base_url = base_url
        self._tasks = {t.task_id: t for t in tasks_list}
        if inventory is not None:
            self.inventory: InventoryStore | None = inventory
        elif (data_dir / "sessions.db").is_file():
            self.inventory = InventoryStore(data_dir / "sessions.db")
        else:
            self.inventory = None
        raw_model = get_active_model(base_url, timeout=5)
        self.oc_model = _oc_model_id(raw_model)
        ch = ChannelSpec(kind="opencode", model=self.oc_model, effort="high", steps=120, timeout=3600)
        self.substrate = OpencodeSubstrate(launcher=self._native_launcher)
        self.spec = BenchSpec(
            name="operational-lab",
            runs_root=runs_root or (data_dir / "harness_runs"),
            install_mode="workspace_config",
            prompts=BenchPrompts(
                work="Investigate Linux, Nginx, HAProxy, Docker, SQL Server 2022, and PostgreSQL 14 environments.",
                domain_word="operational domain",
                inv_levers="systemprompt.md, guardrails.md, tool_guidance.md",
                dom_levers="skills, scripts, LongTermMEMORY.md",
                yardstick="factual accuracy verified against real outputs",
                deliverable_word="operational report",
                prompt_pack="adapt",
            ),
            channels={"proposer": ch, "selector": ch},
            domain_word="domain",
            obs_trunc=50_000,
        )

    def _native_launcher(self, req: RunRequest, install: Install) -> list[Path]:
        run_dirs: list[Path] = []
        prompt = self.task_prompt(req.task_ref)
        for run_id in req.run_ids:
            run_dir = self.spec.runs_root / "rollouts" / req.task_ref / run_id
            run_dir.mkdir(parents=True, exist_ok=True)
            traj_path = run_dir / "trajectory.jsonl"
            ans_path = run_dir / "answer.md"
            if not traj_path.is_file():
                ws = run_dir / "workspace"
                run_res = run_opencode_native(
                    prompt,
                    ws,
                    model=self.oc_model,
                    staging_dir=install.staging_dir,
                    inventory=self.inventory,
                    title=run_id,
                    timeout=req.timeout,
                    trajectory_out=traj_path,
                )
                ans_txt = extract_opencode_text(traj_path)
                if not ans_txt and (ws / "answer.md").is_file():
                    ans_txt = (ws / "answer.md").read_text(encoding="utf-8", errors="replace").strip()
                ans_path.write_text(ans_txt, encoding="utf-8")
                (run_dir / "result.json").write_text(
                    json.dumps(
                        {
                            "ok": run_res["ok"],
                            "exit_code": run_res["exit_code"],
                            "elapsed_s": run_res["elapsed_s"],
                            "stderr": run_res["stderr"][:2000],
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
            run_dirs.append(run_dir)
        return run_dirs

    def tasks(self, split: str = "all") -> list[str]:
        return list(self._tasks.keys())

    def domain_of(self, task_id: str) -> str:
        return self._tasks[task_id].domain

    def task_prompt(self, task_id: str) -> str:
        return self._tasks[task_id].prompt

    def task_files(self, task_id: str) -> Path | None:
        return None

    def base_harness(self) -> Path:
        hdir = self.data_dir / "harness_active"
        ensure_default_harness(hdir, self.data_dir / "workspace")
        return hdir

    def validate_tree(self, tree: Tree) -> None:
        if not tree.get("systemprompt.md", "").strip():
            raise ValueError("systemprompt.md must not be empty")

    def execute(self, task_id: str, harness_dir: Path | None, run_id: str, *, timeout: int | None = None) -> Path:
        src = harness_dir if harness_dir is not None else self.base_harness()
        install = self.substrate.materialise(src, self.spec, {})
        dirs = self.substrate.execute(task_id, install, [run_id], int(timeout or 3600))
        return dirs[0]

    def delivered(self, run_dir: Path) -> bool:
        ans = run_dir / "answer.md"
        if not ans.is_file() or not ans.read_text(encoding="utf-8", errors="replace").strip():
            return False
        res_p = run_dir / "result.json"
        if not res_p.is_file():
            return False
        try:
            res_data = json.loads(res_p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        return res_data.get("ok") is True and res_data.get("exit_code") == 0

    def trajectory(self, run_dir: Path, *, obs_trunc: int) -> str:
        return self.substrate.read_trajectory(run_dir / "trajectory.jsonl", obs_trunc=obs_trunc, max_chars=50_000)

    def deliverable_files(self, run_dir: Path) -> dict[str, str]:
        ans = run_dir / "answer.md"
        return {"answer.md": ans.read_text(encoding="utf-8", errors="replace")} if ans.is_file() else {}

    def deliverable_text(self, run_dir: Path) -> str:
        ans = run_dir / "answer.md"
        return ans.read_text(encoding="utf-8", errors="replace") if ans.is_file() else ""

    def score(self, run_dir: Path, task_id: str) -> dict | None:
        return None


def run_propose_probe_compose(
    task_id: str,
    prompt: str,
    *,
    domain: str = "aiops",
    expected_artifact: str = "",
    data_dir: Path = DEFAULT_DATA_DIR,
    base_url: str = DEFAULT_STRATA_URL,
    inventory: InventoryStore | None = None,
) -> dict:
    """Invoke upstream harness2.core.schedule.run_task with native OpenCode + Strata."""
    del expected_artifact
    t0 = time.monotonic()
    task = LabTask(task_id=task_id, domain=domain, prompt=prompt)
    adapter = NativeHarnessAdapter([task], data_dir=data_dir, base_url=base_url, inventory=inventory)
    lib = Library(data_dir / "harness_library", domain, OPENCODE_SURFACE)
    prop = Proposer(adapter.spec.channels["proposer"], audit_dir=adapter.spec.runs_root / "proposer_audit")
    try:
        adapter.substrate.preflight()
        res = schedule.run_task(
            task_id,
            1,
            adapter=adapter,
            prop=prop,
            runs_root=adapter.spec.runs_root,
            modes=("seq",),
            library=lib,
        )
        return {
            "ok": res.status == "ok",
            "status": res.status,
            "task_id": task_id,
            "errors": res.errors,
            "result": res.to_dict(),
            "elapsed_s": round(time.monotonic() - t0, 2),
        }
    except Exception as exc:
        return {
            "ok": False,
            "status": "BLOCKED",
            "error_code": "NATIVE_INCOMPATIBLE",
            "task_id": task_id,
            "error": f"{type(exc).__name__}: {exc}",
            "elapsed_s": round(time.monotonic() - t0, 2),
        }
