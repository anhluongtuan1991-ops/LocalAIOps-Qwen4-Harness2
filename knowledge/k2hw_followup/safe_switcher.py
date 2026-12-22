"""Safe, idle-checked Strata profile switcher & 64K/P1 restorer for K2-HW-R."""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

STRATA_STATE_DIR = Path("/home/anhlt/.local/state/strata/launch")
ACTIVE_CFG_PATH = STRATA_STATE_DIR / "compact-64k.json"
BACKUP_CFG_PATH = Path("/data/aiops-qwen4/backups/k2hw_baseline/compact-64k.json.bak")
OPENCODE_CFG_PATH = Path("/home/anhlt/.config/opencode/opencode.json")
BACKUP_OPENCODE_PATH = Path("/data/aiops-qwen4/backups/k2hw_baseline/opencode.json.bak")
SERVE_PY_DIR = Path("/home/anhlt/.local/share/strata/terminal/0.1.85")
PYTHON_BIN = Path("/home/anhlt/.local/share/strata/terminal/0.1.85/python/bin/python3.12")
STRATA_SERVE_LOG = Path("/data/aiops-qwen4/logs/strata_k2hw_r_serve.log")


def check_opencode_idle(opencode_url: str = "http://127.0.0.1:4096") -> None:
    """Verify no active OpenCode sessions are busy before restarting Strata."""
    with urllib.request.urlopen(f"{opencode_url}/session/status", timeout=10) as r:
        st = json.loads(r.read().decode("utf-8"))
    busy = {k: v for k, v in (st or {}).items() if isinstance(v, dict) and v.get("type") != "idle"}
    if busy:
        raise RuntimeError(f"Refusing Strata restart while OpenCode sessions are active: {busy}")


def find_strata_wrapper_pids() -> List[int]:
    """Find exact serve.server PIDs running on port 8080."""
    out = subprocess.run(["pgrep", "-f", "serve.server --engine strata"], capture_output=True, text=True)
    return [int(x) for x in out.stdout.strip().splitlines() if x.strip().isdigit()]


def find_child_pids(ppid: int) -> List[int]:
    out = subprocess.run(["ps", "-o", "pid=", "--ppid", str(ppid)], capture_output=True, text=True)
    return [int(x) for x in out.stdout.strip().splitlines() if x.strip().isdigit()]


_SPAWNED_PROCS: List[subprocess.Popen] = []


def _is_alive_non_zombie(pid: int) -> bool:
    stat_p = Path(f"/proc/{pid}/stat")
    if not stat_p.exists():
        return False
    try:
        txt = stat_p.read_text(encoding="utf-8", errors="replace")
        state = txt.rsplit(")", 1)[1].strip().split()[0]
        return state != "Z"
    except Exception:
        return False


def graceful_stop_strata(timeout_s: int = 45) -> None:
    """Gracefully stop exact serve.server + child strata PIDs via SIGTERM (no broad kill)."""
    check_opencode_idle()
    pids = find_strata_wrapper_pids()
    if not pids:
        return
    children: List[int] = []
    for p in pids:
        children.extend(find_child_pids(p))
    for p in pids + children:
        subprocess.run(["kill", "-TERM", str(p)], check=False)

    deadline = time.time() + timeout_s
    while time.time() < deadline:
        for pr in list(_SPAWNED_PROCS):
            if pr.poll() is not None:
                _SPAWNED_PROCS.remove(pr)
        alive = [p for p in pids + children if _is_alive_non_zombie(p)]
        if not alive:
            port_chk = subprocess.run(["ss", "-ltn"], capture_output=True, text=True).stdout
            if ":8080 " not in port_chk:
                return
        time.sleep(1.0)
    raise RuntimeError(f"Strata failed to exit gracefully within {timeout_s}s: pids={pids} children={children}")


def update_opencode_context(context_len: int) -> None:
    cfg = json.loads(BACKUP_OPENCODE_PATH.read_text(encoding="utf-8"))
    cfg["provider"]["strata"]["models"]["qwen4-35b-a3b-compact"]["limit"]["context"] = int(context_len)
    OPENCODE_CFG_PATH.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")


def dispose_opencode(workspace_dir: str) -> None:
    req = urllib.request.Request(
        "http://127.0.0.1:4096/instance/dispose",
        data=b"{}",
        method="POST",
        headers={"Content-Type": "application/json", "x-opencode-directory": workspace_dir},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        r.read()


def wait_strata_ready(expected_ctx: int, timeout_s: int = 150) -> Dict[str, Any]:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8080/v1/models", timeout=5) as r:
                data = json.loads(r.read().decode("utf-8"))
                m = (data.get("data") or [{}])[0]
                if m.get("status", {}).get("value") == "loaded" and m.get("max_model_len") == expected_ctx:
                    return m
        except Exception:
            pass
        time.sleep(2.0)
    raise RuntimeError(f"Strata failed to reach READY with max_model_len={expected_ctx} within {timeout_s}s")


def set_flag(args: List[str], flag: str, val: str | None) -> List[str]:
    out = []
    i = 0
    while i < len(args):
        if args[i] == flag:
            i += 2 if (val is not None or (i + 1 < len(args) and not args[i + 1].startswith("--"))) else 1
            continue
        out.append(args[i])
        i += 1
    out.append(flag)
    if val is not None:
        out.append(val)
    return out


def start_strata_profile(cfg_path: Path, parallel: int, expected_ctx: int, workspace_dir: str) -> Dict[str, Any]:
    graceful_stop_strata()
    update_opencode_context(expected_ctx)
    STRATA_SERVE_LOG.parent.mkdir(parents=True, exist_ok=True)
    log_pos = STRATA_SERVE_LOG.stat().st_size if STRATA_SERVE_LOG.exists() else 0
    with STRATA_SERVE_LOG.open("ab") as lf:
        proc = subprocess.Popen(
            [
                str(PYTHON_BIN), "-m", "serve.server",
                "--engine", "strata",
                "--config", str(cfg_path),
                "--host", "127.0.0.1",
                "--port", "8080",
                "--parallel", str(parallel),
                "--shutdown-timeout", "30.0",
            ],
            cwd=str(SERVE_PY_DIR),
            stdout=lf,
            stderr=lf,
            start_new_session=True,
        )
        _SPAWNED_PROCS.append(proc)
    model_info = wait_strata_ready(expected_ctx, timeout_s=150)
    dispose_opencode(workspace_dir)
    serve_tail = STRATA_SERVE_LOG.read_bytes()[log_pos:].decode("utf-8", errors="replace")
    ps_out = subprocess.check_output("ps -ef | grep -E 'serve.server --engine strata|q4_lite/engine/0.1.84' | grep -v grep", shell=True, text=True).strip()
    return {
        "wrapper_pid": proc.pid,
        "parallel": parallel,
        "expected_ctx": expected_ctx,
        "config_path": str(cfg_path),
        "model_info": model_info,
        "serve_log_tail": serve_tail,
        "effective_ps": ps_out.splitlines(),
    }


def switch_256k_kv_grow(workspace_dir: str) -> Dict[str, Any]:
    cfg = copy.deepcopy(json.loads(BACKUP_CFG_PATH.read_text(encoding="utf-8")))
    args = set_flag(list(cfg["args"]), "--spec", "3")
    args = set_flag(args, "--spec-long-ctx", "3072")
    args = set_flag(args, "--max-context", "262144")
    cfg["args"] = args
    cfg["args_written"] = list(args)
    cfg["args_derived"] = list(args)
    cfg["log"] = str(STRATA_STATE_DIR / "k2hw-r-256k-kvgrow.engine.log")
    cfg_path = STRATA_STATE_DIR / "k2hw-r-256k-kvgrow.json"
    cfg_path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
    info = start_strata_profile(cfg_path, parallel=1, expected_ctx=262144, workspace_dir=workspace_dir)
    info["engine_log"] = cfg["log"]
    return info


def switch_256k_kv_resident(workspace_dir: str, resident_cells: int = 20480) -> Dict[str, Any]:
    cfg = copy.deepcopy(json.loads(BACKUP_CFG_PATH.read_text(encoding="utf-8")))
    args = [a for a in list(cfg["args"]) if a != "--kv-grow"]
    args = set_flag(args, "--spec", "3")
    args = set_flag(args, "--spec-long-ctx", "3072")
    args = set_flag(args, "--max-context", "262144")
    args = set_flag(args, "--kv-resident", str(resident_cells))
    cfg["args"] = args
    cfg["args_written"] = list(args)
    cfg["args_derived"] = list(args)
    cfg["log"] = str(STRATA_STATE_DIR / "k2hw-r-256k-kvresident.engine.log")
    cfg_path = STRATA_STATE_DIR / "k2hw-r-256k-kvresident.json"
    cfg_path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
    info = start_strata_profile(cfg_path, parallel=1, expected_ctx=262144, workspace_dir=workspace_dir)
    info["engine_log"] = cfg["log"]
    return info


def switch_64k_parallel(parallel: int, workspace_dir: str) -> Dict[str, Any]:
    cfg = copy.deepcopy(json.loads(BACKUP_CFG_PATH.read_text(encoding="utf-8")))
    args = set_flag(list(cfg["args"]), "--spec", "3")
    args = set_flag(args, "--spec-long-ctx", "3072")
    cfg["args"] = args
    cfg["args_written"] = list(args)
    cfg["args_derived"] = list(args)
    cfg["log"] = str(STRATA_STATE_DIR / f"k2hw-r-64k-p{parallel}.engine.log")
    cfg_path = STRATA_STATE_DIR / f"k2hw-r-64k-p{parallel}.json"
    cfg_path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
    info = start_strata_profile(cfg_path, parallel=parallel, expected_ctx=65536, workspace_dir=workspace_dir)
    info["engine_log"] = cfg["log"]
    return info


def restore_production_256k_p3(workspace_dir: str) -> Dict[str, Any]:
    """Restore the permanent 256K / Parallel=3 / P5000 Helper AUTO Production baseline."""
    prod_256k = STRATA_STATE_DIR / "compact-256k-p3.json"
    cfg_to_use = prod_256k if prod_256k.exists() else BACKUP_CFG_PATH
    shutil.copy2(cfg_to_use, ACTIVE_CFG_PATH)
    oc = json.loads(OPENCODE_CFG_PATH.read_text(encoding="utf-8"))
    oc["provider"]["strata"]["models"]["qwen4-35b-a3b-compact"]["limit"]["context"] = 262144
    OPENCODE_CFG_PATH.write_text(json.dumps(oc, indent=2) + "\n", encoding="utf-8")
    info = start_strata_profile(cfg_to_use, parallel=3, expected_ctx=262144, workspace_dir=workspace_dir)
    dispose_opencode("/data/aiops-qwen4/workspace/portal_live")
    info["restored"] = True
    return info


def restore_production_64k_p1(workspace_dir: str) -> Dict[str, Any]:
    """Alias preserved for compatibility; restores the new permanent 256K/P3/AUTO baseline."""
    return restore_production_256k_p3(workspace_dir)
