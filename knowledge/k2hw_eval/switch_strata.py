"""Controlled Strata profile switcher & 64K baseline restorer for K2-HW."""
from __future__ import annotations

import copy
import json
import shutil
import signal
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict

STRATA_STATE_DIR = Path("/home/anhlt/.local/state/strata/launch")
ACTIVE_CFG_PATH = STRATA_STATE_DIR / "compact-64k.json"
BACKUP_CFG_PATH = Path("/data/aiops-qwen4/backups/k2hw_baseline/compact-64k.json.bak")
OPENCODE_CFG_PATH = Path("/home/anhlt/.config/opencode/opencode.json")
BACKUP_OPENCODE_PATH = Path("/data/aiops-qwen4/backups/k2hw_baseline/opencode.json.bak")
SERVE_PY_DIR = Path("/home/anhlt/.local/share/strata/terminal/0.1.85")
PYTHON_BIN = Path("/home/anhlt/.local/share/strata/terminal/0.1.85/python/bin/python3.12")
STRATA_SERVE_LOG = Path("/data/aiops-qwen4/logs/strata_k2hw_serve.log")


def stop_strata() -> None:
    """Gracefully stop serve.server and wait for both wrapper & strata engine to exit."""
    for pat in ("serve.server", "q4_lite/engine/0.1.84"):
        out = subprocess.run(["pgrep", "-f", pat], capture_output=True, text=True)
        for pid_s in out.stdout.strip().splitlines():
            if pid_s.isdigit():
                try:
                    subprocess.run(["kill", "-TERM", pid_s], check=False)
                except Exception:
                    pass
    for _ in range(30):
        p1 = subprocess.run(["pgrep", "-f", "q4_lite/engine/0.1.84"], capture_output=True, text=True).stdout.strip()
        p2 = subprocess.run(["pgrep", "-f", "serve.server"], capture_output=True, text=True).stdout.strip()
        if not p1 and not p2:
            break
        time.sleep(1.0)
    # Force kill if wrapper still lingers
    for pat in ("serve.server", "q4_lite/engine/0.1.84"):
        out = subprocess.run(["pgrep", "-f", pat], capture_output=True, text=True)
        for pid_s in out.stdout.strip().splitlines():
            if pid_s.isdigit():
                subprocess.run(["kill", "-KILL", pid_s], check=False)
    time.sleep(2.0)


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


def wait_strata_ready(expected_ctx: int, timeout_s: int = 120) -> Dict[str, Any]:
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


def build_arm_profile(arm: str) -> tuple[Dict[str, Any], int]:
    """Build staged Strata launch JSON from exact backup baseline, modifying only the arm's independent variables."""
    base = json.loads(BACKUP_CFG_PATH.read_text(encoding="utf-8"))
    cfg = copy.deepcopy(base)

    # Note: actual running Strata uses --spec 3 --spec-long-ctx 3072; preserve those exact MTP flags!
    def set_arg(args: list, flag: str, val: str | None) -> list:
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

    def remove_flag(args: list, flag: str, has_val: bool = True) -> list:
        out = []
        i = 0
        while i < len(args):
            if args[i] == flag:
                i += 2 if has_val else 1
                continue
            out.append(args[i])
            i += 1
        return out

    args = list(cfg["args"])
    args = set_arg(args, "--spec", "3")
    args = set_arg(args, "--spec-long-ctx", "3072")

    if arm == "B":
        ctx = 262144
        args = set_arg(args, "--max-context", str(ctx))
        cfg["log"] = str(STRATA_STATE_DIR / "k2hw-arm-b-256k.engine.log")
    elif arm == "C":
        ctx = 262144
        args = set_arg(args, "--max-context", str(ctx))
        args = remove_flag(args, "--kv-grow", has_val=False)
        args = set_arg(args, "--kv-resident", "20480")
        cfg["log"] = str(STRATA_STATE_DIR / "k2hw-arm-c-256k-resident.engine.log")
    elif arm == "D":
        ctx = 262144
        args = set_arg(args, "--max-context", str(ctx))
        # Enable both GPUs (RTX 2070 SUPER as CUDA0, Quadro P5000 as CUDA1) via native --layer-split auto
        args = remove_flag(args, "--kv-grow", has_val=False)
        args = remove_flag(args, "--kv-resident", has_val=True)
        args = set_arg(args, "--layer-split", "auto")
        cfg["gpu_roles"] = {"0": "main", "1": "main"}
        cfg["gpu"] = "0,1"
        cfg["log"] = str(STRATA_STATE_DIR / "k2hw-arm-d-256k-2gpu.engine.log")
    else:
        raise ValueError(f"Unsupported arm: {arm}")

    cfg["args"] = args
    cfg["args_written"] = list(args)
    cfg["args_derived"] = list(args)
    return cfg, ctx


def switch_to_arm(arm: str, workspace_dir: str) -> Dict[str, Any]:
    cfg, ctx = build_arm_profile(arm)
    cfg_path = STRATA_STATE_DIR / f"k2hw-arm-{arm.lower()}.json"
    cfg_path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")

    stop_strata()
    update_opencode_context(ctx)
    STRATA_SERVE_LOG.parent.mkdir(parents=True, exist_ok=True)
    with STRATA_SERVE_LOG.open("ab") as lf:
        subprocess.Popen(
            [
                str(PYTHON_BIN), "-m", "serve.server",
                "--engine", "strata",
                "--config", str(cfg_path),
                "--host", "127.0.0.1",
                "--port", "8080",
                "--parallel", "1",
                "--shutdown-timeout", "30.0",
            ],
            cwd=str(SERVE_PY_DIR),
            stdout=lf,
            stderr=lf,
            start_new_session=True,
        )
    model_info = wait_strata_ready(ctx, timeout_s=150)
    dispose_opencode(workspace_dir)
    ps_line = subprocess.check_output("ps -ef | grep 'q4_lite/engine/0.1.84' | grep -v grep", shell=True, text=True).strip()
    return {"arm": arm, "config_path": str(cfg_path), "engine_log": cfg["log"], "model_info": model_info, "effective_ps": ps_line}


def restore_baseline(workspace_dir: str) -> Dict[str, Any]:
    stop_strata()
    shutil.copy2(BACKUP_CFG_PATH, ACTIVE_CFG_PATH)
    shutil.copy2(BACKUP_OPENCODE_PATH, OPENCODE_CFG_PATH)
    with STRATA_SERVE_LOG.open("ab") as lf:
        subprocess.Popen(
            [
                str(PYTHON_BIN), "-m", "serve.server",
                "--engine", "strata",
                "--config", str(ACTIVE_CFG_PATH),
                "--host", "127.0.0.1",
                "--port", "8080",
                "--parallel", "1",
                "--shutdown-timeout", "30.0",
            ],
            cwd=str(SERVE_PY_DIR),
            stdout=lf,
            stderr=lf,
            start_new_session=True,
        )
    model_info = wait_strata_ready(65536, timeout_s=150)
    dispose_opencode(workspace_dir)
    dispose_opencode("/data/aiops-qwen4/workspace/portal_live")
    ps_line = subprocess.check_output("ps -ef | grep 'q4_lite/engine/0.1.84' | grep -v grep", shell=True, text=True).strip()
    return {"restored": True, "model_info": model_info, "effective_ps": ps_line}
