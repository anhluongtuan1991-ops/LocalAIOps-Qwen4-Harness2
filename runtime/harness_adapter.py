"""Native-first Harness² entrypoint wrapper (no compensating runtime, no core edits)."""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from harness2.core import schedule
from harness2.core.library import Library
from harness2.core.proposer import Proposer
from harness2.core.spec import BenchPrompts, BenchSpec, ChannelSpec
from harness2.core.tree import Tree
from harness2.substrate.opencode import OPENCODE_SURFACE, OpencodeSubstrate

from .agent_loop import DEFAULT_DATA_DIR, ensure_default_harness
from .strata_client import DEFAULT_STRATA_URL, get_active_model


@dataclass
class LabTask:
    task_id: str
    domain: str
    prompt: str


class NativeHarnessAdapter:
    """Minimal BenchmarkAdapter wiring strictly to upstream harness2.core.schedule.run_task."""

    def __init__(
        self,
        tasks_list: list[LabTask],
        *,
        data_dir: Path = DEFAULT_DATA_DIR,
        base_url: str = DEFAULT_STRATA_URL,
        runs_root: Path | None = None,
    ) -> None:
        self.data_dir = data_dir
        self.base_url = base_url
        self._tasks = {t.task_id: t for t in tasks_list}
        model_id = get_active_model(base_url, timeout=5)
        ch = ChannelSpec(kind="opencode", model=model_id, effort="high", steps=16, timeout=300)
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

    def _native_launcher(self, req, install) -> list[Path]:
        # Upstream OpencodeSubstrate requires an opencode CLI launcher; no custom runtime fallback.
        self.substrate.preflight()
        raise RuntimeError("NATIVE_INCOMPATIBLE: no opencode launcher configured for Strata")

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
        from harness2.substrate.base import RunRequest
        dirs = self.substrate.execute(task_id, install, [run_id], int(timeout or 300))
        return dirs[0]

    def delivered(self, run_dir: Path) -> bool:
        ans = run_dir / "answer.md"
        return ans.is_file() and bool(ans.read_text(encoding="utf-8", errors="replace").strip())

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
    inventory=None,
) -> dict:
    """Invoke upstream harness2.core.schedule.run_task without compensating runtime."""
    del expected_artifact, inventory
    t0 = time.monotonic()
    task = LabTask(task_id=task_id, domain=domain, prompt=prompt)
    adapter = NativeHarnessAdapter([task], data_dir=data_dir, base_url=base_url)
    lib = Library(data_dir / "harness_library", domain, OPENCODE_SURFACE)
    prop = Proposer(adapter.spec.channels["proposer"])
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
