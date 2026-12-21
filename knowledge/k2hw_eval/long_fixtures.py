"""Synthetic long-context (115K & 215K) multi-file incident fixtures for K2-HW."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict

LONG_120K_DIR = Path("/tmp/k2hw_long_120k")
LONG_220K_DIR = Path("/tmp/k2hw_long_220k")


def _build_bundle(target_dir: Path, approx_tokens: int, tag: str) -> Dict[str, Any]:
    """Create 3 synthetic log/metric/SQL files with planted correlated facts at start, middle, and end."""
    target_dir.mkdir(parents=True, exist_ok=True)
    # ~4 chars per token; split across 3 files (~33% each)
    total_chars = approx_tokens * 4
    per_file_chars = total_chars // 3

    # File 1: Gateway access & error log (Fact 1 at start, noise padding, normal lines)
    f1_head = (
        f"# {tag} Gateway Log (Part 1/3)\n"
        f"2026-12-21T08:01:02Z [WARN] upstream=gw-node-02 pool=hl7_api event=CONN_RESET_BURST trace_id={tag}-TRC-901 count=17\n"
    )
    pad_line_1 = "2026-12-21T08:05:00Z [INFO] upstream=gw-node-01 route=/api/v1/ping status=200 latency_ms=4.2 bytes=128\n"
    n1 = max(10, (per_file_chars - len(f1_head)) // len(pad_line_1))
    f1 = target_dir / "part1_gateway.log"
    f1.write_text(f1_head + (pad_line_1 * n1), encoding="utf-8")

    # File 2: SQL DMV snapshot JSONL (noise padding, Fact 2 in middle, noise padding)
    pad_line_2 = json.dumps({"ts": "2026-12-21T08:10:00Z", "wait_type": "SOS_SCHEDULER_YIELD", "session_id": 55, "wait_ms": 2, "db": "OpsLabDB"}) + "\n"
    n2_half = max(10, (per_file_chars // 2) // len(pad_line_2))
    f2_mid = json.dumps({
        "ts": "2026-12-21T08:12:30Z",
        "wait_type": "ASYNC_NETWORK_IO",
        "session_id": 88,
        "wait_ms": 48210,
        "db": "OpsLabDB",
        "correlated_trace": f"{tag}-TRC-901",
        "root_note": "Batch export held row locks during gateway connection reset burst",
    }) + "\n"
    f2 = target_dir / "part2_sql_dmv.jsonl"
    f2.write_text((pad_line_2 * n2_half) + f2_mid + (pad_line_2 * n2_half), encoding="utf-8")

    # File 3: HAProxy metrics CSV (noise padding, Fact 3 at very end)
    f3_head = "ts,backend,server,scur,qcur,eresp,hrsp_5xx,note\n"
    pad_line_3 = "2026-12-21T08:15:00Z,lab_api_back,app1,4,0,0,0,ok\n"
    f3_tail = f"2026-12-21T08:19:59Z,lab_api_back,gw-node-02,64,29,17,17,final_spike_{tag}_TRC_901_port_19090\n"
    n3 = max(10, (per_file_chars - len(f3_head) - len(f3_tail)) // len(pad_line_3))
    f3 = target_dir / "part3_haproxy_metrics.csv"
    f3.write_text(f3_head + (pad_line_3 * n3) + f3_tail, encoding="utf-8")

    files_meta = {}
    total_bytes = 0
    for p in (f1, f2, f3):
        raw = p.read_bytes()
        total_bytes += len(raw)
        files_meta[p.name] = {"path": str(p), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    return {"dir": str(target_dir), "approx_tokens": approx_tokens, "total_bytes": total_bytes, "files": files_meta}


def seed_long_120k() -> Dict[str, Any]:
    return _build_bundle(LONG_120K_DIR, 115000, "K2HW120K")


def seed_long_220k() -> Dict[str, Any]:
    return _build_bundle(LONG_220K_DIR, 210000, "K2HW220K")


LONG_PROMPTS = {
    "W3_LONG_120K": (
        "Trong `/tmp/k2hw_long_120k/` có 3 file sự cố (`part1_gateway.log`, `part2_sql_dmv.jsonl`, `part3_haproxy_metrics.csv`). "
        "Hãy đọc/truy xuất có chọn lọc bằng công cụ native để tìm sự kiện bất thường ở đầu file 1, giữa file 2 và cuối file 3, "
        "đối chiếu `trace_id`, `session_id`, `wait_type`, `backend/server`, số lỗi `hrsp_5xx` và tổng hợp nguyên nhân gốc liên hoàn. "
        "Chỉ điều tra đọc, không sửa file."
    ),
    "W4_NEAR_220K": (
        "Trong `/tmp/k2hw_long_220k/` có 3 file sự cố lớn (`part1_gateway.log`, `part2_sql_dmv.jsonl`, `part3_haproxy_metrics.csv`). "
        "Hãy dùng công cụ native kiểm tra cả 3 file (đầu file 1, giữa file 2, cuối file 3), đối chiếu `trace_id`, `session_id`, "
        "`wait_type`, `wait_ms`, `hrsp_5xx` và cổng/server liên quan để kết luận nguyên nhân gốc. Chỉ điều tra đọc."
    ),
}
