"""OperationalLabAdapter: connects upstream Harness² (recursion, selection, library) to Strata + Agent Runtime."""
from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from harness2.core import recursion, selection
from harness2.core import tree as HT
from harness2.core.library import Library
from harness2.core.proposer import Proposer
from harness2.core.spec import BenchPrompts, BenchSpec, ChannelSpec, RunView
from harness2.core.tree import Tree

from .agent_loop import (
    DEFAULT_DATA_DIR,
    SessionStore,
    ensure_default_harness,
    run_agent_turn,
    verify_evidence_with_model,
    verify_goal_with_model,
)
from .inventory import InventoryStore
from .strata_client import DEFAULT_STRATA_URL, get_active_model
from .strata_substrate import STRATA_SURFACE, StrataSubstrate


@dataclass
class LabTask:
    task_id: str
    domain: str
    prompt: str
    expected_artifact: str = ""


class OperationalLabAdapter:
    """Implements harness2.core.spec.BenchmarkAdapter for live AIOps tasks on Strata."""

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
        model_id = get_active_model(base_url, timeout=5)
        ch = ChannelSpec(kind="strata", model=model_id, effort="high", steps=16, timeout=300)
        self.substrate = StrataSubstrate(base_url=base_url)
        self.spec = BenchSpec(
            name="operational-lab",
            runs_root=runs_root or (data_dir / "harness_runs"),
            install_mode="workspace_config",
            prompts=BenchPrompts(
                work="Investigate Linux, Nginx, HAProxy, Docker, SQL Server 2022, and PostgreSQL 14 environments using real commands and tools, verify all observations, and deliver accurate operational outputs.",
                domain_word="operational domain",
                inv_levers="systemprompt.md structure, guardrails.md verification discipline, tool_guidance.md command/script hygiene",
                dom_levers="domain-specific diagnostic skills, reusable scripts, and LongTermMEMORY.md notes",
                yardstick="factual accuracy verified against real tool outputs and completeness of requested deliverables",
                deliverable_word="operational report",
                prompt_pack="adapt",
            ),
            channels={"proposer": ch, "selector": ch},
            domain_word="domain",
            obs_trunc=50_000,
        )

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

    def execute(
        self, task_id: str, harness_dir: Path | None, run_id: str, *, timeout: int | None = None
    ) -> Path:
        run_dir = self.spec.runs_root / "rollouts" / task_id / run_id
        marker = run_dir / "result.json"
        if marker.is_file():
            return run_dir
        run_dir.mkdir(parents=True, exist_ok=True)

        # Isolate candidate harness AND workspace per rollout so artifacts never leak across base/candidates
        iso_data = run_dir / "iso_data"
        iso_ws = iso_data / "workspace"
        if iso_ws.is_symlink():
            iso_ws.unlink()
        iso_ws.mkdir(parents=True, exist_ok=True)
        t_files = self.task_files(task_id)
        if t_files and t_files.is_dir():
            shutil.copytree(t_files, iso_ws, dirs_exist_ok=True)

        src_harness = harness_dir if harness_dir is not None else self.base_harness()
        shutil.copytree(src_harness, iso_data / "harness_active", dirs_exist_ok=True)
        lib_src = self.data_dir / "harness_library"
        if lib_src.is_dir():
            shutil.copytree(lib_src, iso_data / "harness_library", dirs_exist_ok=True)

        store = SessionStore(iso_data / "sessions.db")
        ses = store.create_session(title=f"PPC:{task_id}:{run_id}", domain=self.domain_of(task_id))
        out = run_agent_turn(
            store,
            ses["id"],
            self.task_prompt(task_id),
            data_dir=iso_data,
            base_url=self.base_url,
            domain=self.domain_of(task_id),
            inventory=self.inventory,
            max_steps=12,
        )
        # Verify goal completion objectively (DONE generation != achieved goal)
        task = self._tasks.get(task_id)
        art_ok = True
        art_reason = ""
        if task and task.expected_artifact:
            art = iso_ws / task.expected_artifact
            if not art.is_file() or art.stat().st_size == 0:
                art_ok = False
                art_reason = f"EXPECTED_ARTIFACT_MISSING: {task.expected_artifact}"
        if out.get("status") != "DONE":
            deliv_ok, deliv_reason = False, f"GENERATION_STATUS_{out.get('status')}"
        elif not art_ok:
            deliv_ok, deliv_reason = False, art_reason
        else:
            deliv_ok, deliv_reason = verify_goal_with_model(
                self.task_prompt(task_id),
                out.get("content", ""),
                out.get("tool_traces") or [],
                base_url=self.base_url,
            )
        out["delivery_verified"] = deliv_ok
        out["delivery_reason"] = deliv_reason
        traj_src = iso_data / "trajectories" / f"{ses['id']}.jsonl"
        if traj_src.is_file():
            shutil.copy2(traj_src, run_dir / "trajectory.jsonl")
        (run_dir / "answer.md").write_text(out.get("content", ""), encoding="utf-8")
        marker.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        return run_dir

    def delivered(self, run_dir: Path) -> bool:
        res_p = run_dir / "result.json"
        if not res_p.is_file():
            return False
        data = json.loads(res_p.read_text(encoding="utf-8"))
        if data.get("status") != "DONE" or not str(data.get("content", "")).strip():
            return False
        task_id = run_dir.parent.name
        task = self._tasks.get(task_id)
        if task and task.expected_artifact:
            art = run_dir / "iso_data" / "workspace" / task.expected_artifact
            if not art.is_file() or art.stat().st_size == 0:
                return False
        if "delivery_verified" in data:
            return bool(data["delivery_verified"])
        ok, _ = verify_goal_with_model(
            self.task_prompt(task_id),
            data.get("content", ""),
            data.get("tool_traces") or [],
            base_url=self.base_url,
        )
        return ok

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
    """Execute one real upstream Harness² Propose-Probe-Compose cycle (k=1) and persist trace-verified lessons."""
    task = LabTask(task_id=task_id, domain=domain, prompt=prompt, expected_artifact=expected_artifact)
    adapter = OperationalLabAdapter([task], data_dir=data_dir, base_url=base_url, inventory=inventory)
    lib = Library(data_dir / "harness_library", domain, STRATA_SURFACE)
    work_dir = adapter.spec.runs_root / "ppc" / f"{task_id}_{int(time.time())}"
    work_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()

    base_run_id = f"{task_id}_base_{int(t0)}"
    base_run_dir = adapter.execute(task_id, None, base_run_id)
    base_res = json.loads((base_run_dir / "result.json").read_text(encoding="utf-8"))
    base_deliv = adapter.delivered(base_run_dir)
    base_view = RunView(
        label="base",
        run_id=base_run_id,
        run_dir=base_run_dir,
        ok=bool(base_res.get("status") == "DONE" and base_deliv),
        delivered=base_deliv,
        wall_s=float(base_res.get("stats", {}).get("elapsed_s", 0.0)),
    )
    prop = Proposer(adapter.spec.channels["proposer"], audit_dir=work_dir / "proposer_audit", attempts=1)
    base_tree = HT.read_tree(STRATA_SURFACE, adapter.base_harness())
    res = recursion.run_sequential(
        task_id,
        1,
        [base_view],
        adapter=adapter,
        prop=prop,
        work_dir=work_dir,
        run_id_of=lambda lbl: f"{task_id}_{lbl}_{int(time.time())}",
        base_tree=base_tree,
        library_dir=lib.context_dir(),
        propose_workers=1,
        rollout_workers=1,
    )
    # Run upstream Harness² selection + experience reflection over candidates
    candidates = selection.selection_pool("seq", 1, res.rollouts, [base_view])
    sel = selection.run_selection(
        task_id,
        1,
        "seq",
        candidates,
        adapter=adapter,
        prop=prop,
        work_dir=work_dir,
    )
    exp = selection.reflect_adoption(
        task_id,
        sel,
        candidates,
        adapter=adapter,
        prop=prop,
        work_dir=work_dir,
    )
    exp_stored = False
    exp_rejected_reason = ""
    if sel.ok and sel.chosen_label:
        chosen_view = candidates.get(sel.chosen_label) if isinstance(candidates, dict) else next((c for c in candidates if c.label == sel.chosen_label), None)
        chosen_delivered = bool(chosen_view and chosen_view.delivered)
        adopted_tree = res.trees.get(sel.chosen_label)
        if adopted_tree and not sel.chosen_is_base and chosen_delivered:
            HT.write_tree(STRATA_SURFACE, adopted_tree, data_dir / "harness_active", stubs=False)
        if not chosen_delivered:
            exp_rejected_reason = f"CHOSEN_RUN_NOT_DELIVERED: {sel.chosen_label}"
        elif adopted_tree and isinstance(exp, dict) and exp.get("lesson"):
            chosen_traces: list[dict] = []
            if chosen_view and (chosen_view.run_dir / "result.json").is_file():
                chosen_traces = json.loads((chosen_view.run_dir / "result.json").read_text(encoding="utf-8")).get("tool_traces") or []
            ok_ev, ev_note = verify_evidence_with_model(str(exp.get("evidence", "")), chosen_traces, base_url=base_url)
            if ok_ev:
                lib.add(
                    task_id=task_id,
                    harness=adopted_tree,
                    why=sel.why,
                    label=sel.chosen_label,
                    run_id=sel.chosen_run_id or base_run_id,
                    experience=exp,
                )
                exp_stored = True
            else:
                exp_rejected_reason = ev_note
    return {
        "ok": bool(res.ok and sel.ok),
        "task_id": task_id,
        "work_dir": str(work_dir),
        "finals": res.finals,
        "experience_stored": exp_stored,
        "experience_rejected_reason": exp_rejected_reason,
        "selection": {
            "chosen_label": sel.chosen_label,
            "chosen_is_base": sel.chosen_is_base,
            "why": sel.why,
            "experience": exp,
            "fallback": sel.fallback,
        },
        "stages": [
            {"label": s.label, "dim": s.dim, "kept_base": s.kept_base, "fell_back": s.fell_back, "error": s.error}
            for s in res.stages
        ],
        "errors": res.errors,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
