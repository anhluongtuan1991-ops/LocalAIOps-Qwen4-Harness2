"""Harness² Substrate implementation for Strata local inference + Python agent runtime."""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from typing import Mapping

from harness2.core import tree as HT
from harness2.core.tree import SurfaceSpec, Tree
from harness2.substrate.base import Install, Launcher, RunRequest

from .strata_client import DEFAULT_STRATA_URL, get_active_model

STRATA_SURFACE = SurfaceSpec(
    name="strata",
    always_on=(
        "systemprompt.md",
        "guardrails.md",
        "LongTermMEMORY.md",
        "tool_descriptions/tool_guidance.md",
    ),
    always_on_max=24_000,
    always_on_cap_reason="every token here competes with the agent's own output budget",
    skill_dir="skills",
    skill_name_rule="must_match",
    trigger_hint=(
        "Add a trigger line naming `{name}` to systemprompt.md or guardrails.md."
    ),
    autotrigger_file="guardrails.md",
    trigger_line="- When {desc}, load the `{name}` skill.\n",
    subagent_requires_mode=False,
    plugin_dir=None,
    hooks_file=None,
)


class StrataSubstrate:
    """Connects Harness² c1..c8 trees & Propose-Probe-Compose to local Strata inference."""

    name = "strata"

    def __init__(self, launcher: Launcher | None = None, base_url: str = DEFAULT_STRATA_URL) -> None:
        self._launcher = launcher
        self._base_url = base_url

    def surface(self) -> SurfaceSpec:
        return STRATA_SURFACE

    def preflight(self) -> None:
        try:
            get_active_model(self._base_url, timeout=5)
        except Exception as exc:
            raise RuntimeError(
                f"Strata endpoint {self._base_url} is not reachable ({exc}). "
                "Start it with `strata launch --family qwen4-35b-a3b --model Compact --no-tui`."
            ) from exc

    def materialise(self, tree_dir: Path, spec, ctx: Mapping[str, str]) -> Install:
        staging = Path(tempfile.mkdtemp(prefix="harness2_strata_"))
        tree: Tree = HT.read_tree(self.surface(), Path(tree_dir))
        for rel, content in tree.items():
            rendered = content
            for k, v in ctx.items():
                if not k.startswith("file:"):
                    rendered = rendered.replace("{{" + k + "}}", v)
            dst = staging / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(rendered, encoding="utf-8")
        for k, v in ctx.items():
            if k.startswith("file:"):
                rel = k[5:]
                dst = staging / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(v, dst)
        fp = hashlib.sha256(json.dumps(sorted(tree.items())).encode("utf-8")).hexdigest()[:16]
        return Install(staging_dir=staging, fingerprint=fp, extras={"base_url": self._base_url})

    def execute(self, task_ref: str, install: Install, run_ids: list[str], timeout: int) -> list[Path]:
        if self._launcher is None:
            raise RuntimeError("StrataSubstrate.execute requires a launcher callback")
        req = RunRequest(task_ref=task_ref, run_ids=tuple(run_ids), timeout=timeout)
        return self._launcher(req, install)

    def read_trajectory(
        self, stream_path: Path, *, obs_trunc: int, max_chars: int, args_trunc: int = 400
    ) -> str:
        """Render a JSONL trajectory into Harness²'s shared trajectory grammar."""
        if not stream_path.is_file():
            return ""
        lines_out: list[str] = []
        for raw in stream_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not raw.strip():
                continue
            ev = json.loads(raw)
            kind = ev.get("type", "")
            if kind == "tool_call":
                args_s = json.dumps(ev.get("arguments", {}), ensure_ascii=False)[:args_trunc]
                lines_out.append(f"[TOOL] {ev.get('name')}({args_s})")
            elif kind == "tool_result":
                obs = json.dumps(ev.get("result", {}), ensure_ascii=False)[:obs_trunc]
                lines_out.append(f"[OBS] {obs}")
            elif kind == "assistant_final":
                lines_out.append(f"[FINAL] {str(ev.get('text', ''))[:obs_trunc]}")
        joined = "\n".join(lines_out)
        return joined[:max_chars]
