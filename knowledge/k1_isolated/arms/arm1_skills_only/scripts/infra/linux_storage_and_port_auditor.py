#!/usr/bin/env python3
"""Linux VFS 4-cause ENOSPC classifier, co-tenant Host+Docker NAT port conflict auditor,
flock(2) Open File Description (OFD) lifecycle evaluator, and atomic same-FS JSON writer.

Compatibility: Python 3.10+ (standard library only).
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable

WILDCARD_IPS = {"0.0.0.0", "::", "*", "[::]", ""}


def diagnose_linux_enospc(
    *,
    total_gb: float,
    used_gb: float,
    avail_nonroot_gb: float,
    du_visible_gb: float,
    total_inodes: int,
    free_inodes: int,
    reserved_pct: float = 5.0,
) -> dict[str, Any]:
    """Classify all 4 Linux/ext4 ENOSPC mechanisms simultaneously."""
    causes: list[str] = []
    remediations: list[str] = []

    if total_inodes > 0 and free_inodes == 0:
        causes.append("INODE_EXHAUSTION")
        remediations.append("Inspect high-file-count cache/spool directories (df -i; find ... -xdev).")

    hidden_delta_gb = round(max(0.0, used_gb - du_visible_gb), 3)
    if total_gb > 0 and (hidden_delta_gb / total_gb) >= 0.10:
        causes.append("UNLINKED_OPEN_FD_OR_MASKED_MOUNT_SPACE_LEAK")
        remediations.append(
            "Inspect /proc/[0-9]*/fd for '(deleted)' files and reopen service logs gracefully (no blind kill -9)."
        )

    physical_free_gb = max(0.0, total_gb - used_gb)
    reserved_gb = total_gb * (reserved_pct / 100.0)
    if avail_nonroot_gb <= 0.05 and physical_free_gb > 0.10 and physical_free_gb <= (reserved_gb + 0.25):
        causes.append("EXT4_RESERVED_BLOCKS_EXHAUSTED_FOR_NONROOT")
        remediations.append(
            "Non-root service hit ext4 5% root-reserved ceiling (~95% used); move app/temp data off Root OS volume."
        )

    if du_visible_gb >= (total_gb * (1.0 - reserved_pct / 100.0) - 0.10):
        causes.append("TRUE_VISIBLE_BLOCK_EXHAUSTION")
        remediations.append("Clean/archive large visible artifacts and enforce 3-tier OS/App/Data volume separation.")

    return {
        "causes": causes,
        "hidden_delta_gb": hidden_delta_gb,
        "inode_used_pct": round(((total_inodes - free_inodes) / total_inodes) * 100.0, 2) if total_inodes > 0 else 0.0,
        "block_used_pct": round((used_gb / total_gb) * 100.0, 2) if total_gb > 0 else 0.0,
        "recommended_actions": remediations,
    }


def _ips_conflict(ip_a: str, ip_b: str) -> bool:
    norm_a = ip_a.strip("[]")
    norm_b = ip_b.strip("[]")
    if norm_a in WILDCARD_IPS or norm_b in WILDCARD_IPS:
        return True
    return norm_a == norm_b


def audit_host_and_docker_ports(
    *,
    ss_listeners: Iterable[dict[str, Any]],
    docker_nat_bindings: Iterable[dict[str, Any]],
    candidate_proto: str,
    candidate_bind_ip: str,
    candidate_port: int,
) -> dict[str, Any]:
    """Detect port conflicts across both host sockets (ss -tulpn) and Docker iptables DNAT
    (critical on CentOS/RHEL hosts where userland-proxy=false hides Docker ports from ss).
    """
    proto = candidate_proto.lower().strip()
    conflicts: list[dict[str, Any]] = []

    for item in ss_listeners:
        if str(item.get("proto", "")).lower() != proto or int(item.get("port", -1)) != candidate_port:
            continue
        bind_ip = str(item.get("bind_ip", "0.0.0.0"))
        if _ips_conflict(candidate_bind_ip, bind_ip):
            conflicts.append(
                {
                    "source": "host_ss_listener",
                    "owner": item.get("process", "unknown"),
                    "proto": proto,
                    "bind_ip": bind_ip,
                    "port": candidate_port,
                }
            )

    for item in docker_nat_bindings:
        if str(item.get("proto", "")).lower() != proto or int(item.get("host_port", -1)) != candidate_port:
            continue
        bind_ip = str(item.get("host_ip", "0.0.0.0"))
        if _ips_conflict(candidate_bind_ip, bind_ip):
            conflicts.append(
                {
                    "source": "docker_nat_binding",
                    "owner": item.get("container", "unknown_container"),
                    "proto": proto,
                    "bind_ip": bind_ip,
                    "port": candidate_port,
                }
            )

    return {
        "candidate": {"proto": proto, "bind_ip": candidate_bind_ip, "port": candidate_port},
        "has_conflict": len(conflicts) > 0,
        "conflicts": conflicts,
    }


def evaluate_flock_ofd_lifecycle(*, parent_alive: bool, child_alive: bool, child_fd_closed_or_cloexec: bool) -> dict[str, Any]:
    """Model Linux kernel flock(2) Open File Description (OFD) lock retention semantics."""
    parent_holds = parent_alive
    child_holds = child_alive and (not child_fd_closed_or_cloexec)
    lock_still_held = parent_holds or child_holds
    return {
        "lock_still_held": lock_still_held,
        "held_by_ leaked_child_ofd": (not parent_alive) and child_holds,
        "explanation": (
            "Child inherited open FD to the same kernel OFD, keeping flock locked after parent exit."
            if (not parent_alive and child_holds)
            else "Lock cleanly tied solely to parent OFD." if not child_holds else "Parent active."
        ),
    }


def atomic_write_json(target_path: str | Path, payload: Any) -> Path:
    """Write JSON atomically on the same filesystem via temp file + flush + fsync + os.replace."""
    dst = Path(target_path).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dst.name}.", suffix=".tmp", dir=str(dst.parent))
    tmp_path = Path(tmp_name)
    try:
        data = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(str(tmp_path), str(dst))
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise
    return dst


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only Linux storage ENOSPC & Docker co-tenant port auditor.")
    parser.add_argument("--demo", action="store_true", help="Run built-in verification demo.")
    args = parser.parse_args()
    if args.demo:
        storage = diagnose_linux_enospc(
            total_gb=30.0,
            used_gb=28.6,
            avail_nonroot_gb=0.0,
            du_visible_gb=14.2,
            total_inodes=1966080,
            free_inodes=0,
        )
        ports = audit_host_and_docker_ports(
            ss_listeners=[{"proto": "udp", "bind_ip": "127.0.0.1", "port": 5432, "process": "telemetry"}],
            docker_nat_bindings=[{"proto": "tcp", "host_ip": "0.0.0.0", "host_port": 5432, "container": "legacy-mdm-pg"}],
            candidate_proto="tcp",
            candidate_bind_ip="127.0.0.1",
            candidate_port=5432,
        )
        print(json.dumps({"storage_demo": storage, "port_demo": ports}, indent=2, ensure_ascii=False))
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
