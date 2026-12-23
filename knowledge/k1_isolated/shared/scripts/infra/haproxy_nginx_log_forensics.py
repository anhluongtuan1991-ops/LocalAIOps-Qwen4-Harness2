#!/usr/bin/env python3
"""Reusable Nginx & HAProxy streaming log forensics, 0ms-safe Sweep-Line concurrency,
SPA micro-burst fan-out detection, and 3-Gate statistical reconciliation.

Compatibility: Python 3.10+ (standard library only, 100% read-only).
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter, deque
from typing import Any, Iterable, Sequence


def compute_quantile(values: Sequence[float], q: float, method: str = "nearest_rank") -> float:
    """Compute an explicit quantile using 'nearest_rank' or 'linear_type7' (Hyndman-Fan Type 7)."""
    if not values:
        raise ValueError("Cannot compute quantile of empty sequence")
    if not (0.0 < q <= 1.0):
        raise ValueError(f"Quantile q must be in (0, 1], got {q}")
    s = sorted(float(v) for v in values)
    n = len(s)
    if method == "nearest_rank":
        idx = max(0, math.ceil(q * n) - 1)
        return round(s[idx], 6)
    if method == "linear_type7":
        if n == 1:
            return round(s[0], 6)
        pos = (n - 1) * q
        lo = math.floor(pos)
        hi = math.ceil(pos)
        frac = pos - lo
        return round(s[lo] + frac * (s[hi] - s[lo]), 6)
    raise ValueError(f"Unsupported quantile method: {method}")


def summarize_nginx_upstream_timings(records: Iterable[dict[str, Any]], field: str = "uht") -> dict[str, Any]:
    """Decompose Nginx multi-try upstream timing strings (',' and ':' delimiters) cleanly."""
    request_count = 0
    multi_try_requests = 0
    total_attempts = 0
    null_dash_attempts = 0
    malformed_or_negative_attempts = 0
    valid_values: list[float] = []

    for rec in records:
        request_count += 1
        raw = str(rec.get(field, "-")).strip()
        tokens = [tok.strip() for tok in re.split(r"[,:]", raw) if tok.strip()]
        if not tokens:
            tokens = ["-"]
        if len(tokens) > 1:
            multi_try_requests += 1
        for tok in tokens:
            total_attempts += 1
            if tok == "-":
                null_dash_attempts += 1
                continue
            normalized = tok.replace(",", ".")
            try:
                val = float(normalized)
            except ValueError:
                malformed_or_negative_attempts += 1
                continue
            if not math.isfinite(val) or val < 0.0:
                malformed_or_negative_attempts += 1
                continue
            valid_values.append(val)

    result: dict[str, Any] = {
        "request_count": request_count,
        "multi_try_requests": multi_try_requests,
        "total_attempts": total_attempts,
        "valid_count": len(valid_values),
        "null_dash_attempts": null_dash_attempts,
        "null_rate_pct": round((null_dash_attempts / total_attempts * 100.0), 2) if total_attempts else 0.0,
        "malformed_or_negative_attempts": malformed_or_negative_attempts,
        "p50_nearest_rank_sec": None,
        "p95_nearest_rank_sec": None,
        "p95_linear_type7_sec": None,
        "max_sec": None,
    }
    if valid_values:
        result["p50_nearest_rank_sec"] = compute_quantile(valid_values, 0.50, "nearest_rank")
        result["p95_nearest_rank_sec"] = compute_quantile(valid_values, 0.95, "nearest_rank")
        result["p95_linear_type7_sec"] = compute_quantile(valid_values, 0.95, "linear_type7")
        result["max_sec"] = round(max(valid_values), 6)
    return result


def parse_haproxy_timers(samples: Iterable[str]) -> dict[str, Any]:
    """Parse HAProxy 2.x HTTP 5-timer tokens 'TR/Tw/Tc/Tr/Ta' with optional '(%tsc)' state.

    Separates '+Ta' (option logasap incomplete body duration) from completed session durations
    and excludes '-1' aborted phases from phase latency averages.
    """
    phases: dict[str, list[int]] = {"TR": [], "Tw": [], "Tc": [], "Tr": [], "Ta_complete": []}
    aborted_counts: Counter[str] = Counter()
    incomplete_logasap_ta: list[int] = []
    termination_2char: Counter[str] = Counter()
    malformed_samples = 0

    pattern = re.compile(r"^\s*(-?\d+)/(-?\d+)/(-?\d+)/(-?\d+)/(\+?\d+)(?:\s+\(?([A-Za-z-]{2,4})\)?)?\s*$")
    for sample in samples:
        m = pattern.match(sample)
        if not m:
            malformed_samples += 1
            continue
        tr_req, tw, tc, tr_resp, ta_raw, tsc = m.groups()
        for name, raw_val in (("TR", tr_req), ("Tw", tw), ("Tc", tc), ("Tr", tr_resp)):
            ival = int(raw_val)
            if ival < 0:
                aborted_counts[name] += 1
            else:
                phases[name].append(ival)
        if ta_raw.startswith("+"):
            incomplete_logasap_ta.append(int(ta_raw[1:]))
        else:
            phases["Ta_complete"].append(int(ta_raw))
        if tsc:
            termination_2char[tsc[:2]] += 1

    summary: dict[str, Any] = {
        "malformed_samples": malformed_samples,
        "incomplete_logasap_ta_count": len(incomplete_logasap_ta),
        "termination_state_counts": dict(termination_2char),
        "phases": {},
    }
    for name in ("TR", "Tw", "Tc", "Tr", "Ta_complete"):
        vals = phases[name]
        summary["phases"][name] = {
            "valid_count": len(vals),
            "aborted_neg1_excluded": aborted_counts[name],
            "mean_ms": round(sum(vals) / len(vals), 3) if vals else None,
            "p95_nearest_rank_ms": compute_quantile(vals, 0.95, "nearest_rank") if vals else None,
        }
    return summary


def compute_peak_concurrency_sweepline(intervals: Iterable[tuple[float, float]]) -> dict[str, Any]:
    """Compute exact peak concurrency over (start_ts, duration) pairs with 0ms-safe 3-tier priority.

    Priority at identical timestamp t:
      0 -> (-1) close positive-duration interval [start, t) where start < t
      1 -> (+1) open interval [t, end) OR arrival of instantaneous interval dur == 0 at t
      2 -> (-1) close instantaneous interval dur == 0 at t
    """
    events: list[tuple[float, int, int]] = []
    valid_intervals = 0
    zero_duration_count = 0
    invalid_excluded = 0

    for start_ts, duration in intervals:
        if not (math.isfinite(start_ts) and math.isfinite(duration)) or duration < 0.0:
            invalid_excluded += 1
            continue
        valid_intervals += 1
        if duration == 0.0:
            zero_duration_count += 1
            events.append((start_ts, 1, +1))
            events.append((start_ts, 2, -1))
        else:
            events.append((start_ts, 1, +1))
            events.append((start_ts + duration, 0, -1))

    events.sort(key=lambda x: (x[0], x[1]))
    cur = 0
    peak = 0
    peak_ts: float | None = None
    min_observed = 0

    for ts, _prio, delta in events:
        cur += delta
        if cur < min_observed:
            min_observed = cur
        if cur > peak:
            peak = cur
            peak_ts = ts

    return {
        "valid_intervals": valid_intervals,
        "zero_duration_count": zero_duration_count,
        "invalid_excluded": invalid_excluded,
        "peak_concurrency": peak,
        "peak_timestamp": peak_ts,
        "min_observed": min_observed,
        "final_active": cur,
        "invariants_ok": (min_observed == 0 and cur == 0),
    }


def detect_client_burst_fanout(
    events: Iterable[tuple[str, float, str]],
    window_sec: float = 1.0,
    burst_threshold: int = 15,
) -> dict[str, Any]:
    """Detect SPA N+1 micro-burst fan-out per client within a sliding window (default 1.0s).

    Each input event is (client_key, timestamp_sec, endpoint_path).
    """
    by_client: dict[str, list[tuple[float, str]]] = {}
    for client_key, ts, path in events:
        if math.isfinite(ts):
            by_client.setdefault(client_key, []).append((ts, path))

    max_fanout = 0
    max_client: str | None = None
    burst_episodes = 0

    for client_key, items in by_client.items():
        items.sort(key=lambda x: x[0])
        win: deque[tuple[float, str]] = deque()
        in_burst = False
        for ts, path in items:
            win.append((ts, path))
            while win and (ts - win[0][0]) > window_sec:
                win.popleft()
            cur_fanout = len(win)
            if cur_fanout > max_fanout:
                max_fanout = cur_fanout
                max_client = client_key
            if cur_fanout >= burst_threshold and not in_burst:
                burst_episodes += 1
                in_burst = True
            elif cur_fanout < burst_threshold:
                in_burst = False

    return {
        "distinct_clients": len(by_client),
        "window_sec": window_sec,
        "burst_threshold": burst_threshold,
        "max_fanout_in_window": max_fanout,
        "max_fanout_client": max_client,
        "burst_episodes": burst_episodes,
    }


def validate_3gate_reconciliation(
    *,
    physical_lines: int,
    header_lines: int,
    blank_or_comment_lines: int,
    data_records: int,
    status_buckets: dict[str, int],
    valid_request_times: int,
    invalid_request_times: int,
    proxied_requests: int,
    valid_upstream_attempts: int,
    null_or_failed_upstream_attempts: int,
) -> dict[str, Any]:
    """Verify 3-Gate arithmetic conservation laws before publishing any operational RCA report."""
    errors: list[str] = []
    if any(v < 0 for v in (physical_lines, header_lines, blank_or_comment_lines, data_records)):
        errors.append("Gate 1 violation: negative line counters")
    if physical_lines != (header_lines + blank_or_comment_lines + data_records):
        errors.append("Gate 1 violation: physical_lines != header_lines + blank_or_comment_lines + data_records")

    if any(cnt < 0 for cnt in status_buckets.values()):
        errors.append("Gate 2 violation: negative count in status_buckets")
    if sum(status_buckets.values()) != data_records:
        errors.append("Gate 2 violation: sum(status_buckets) != data_records")
    if valid_request_times < 0 or invalid_request_times < 0:
        errors.append("Gate 2 violation: negative request_time counters")
    if (valid_request_times + invalid_request_times) != data_records:
        errors.append("Gate 2 violation: valid_request_times + invalid_request_times != data_records")

    if not (0 <= proxied_requests <= data_records):
        errors.append("Gate 2 violation: proxied_requests out of [0, data_records]")
    total_upstream_attempts = valid_upstream_attempts + null_or_failed_upstream_attempts
    if valid_upstream_attempts < 0 or null_or_failed_upstream_attempts < 0:
        errors.append("Gate 2 violation: negative upstream attempt counters")
    if total_upstream_attempts < proxied_requests:
        errors.append("Gate 2 violation: total_upstream_attempts < proxied_requests")

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "total_upstream_attempts": total_upstream_attempts,
        "retry_extra_attempts": total_upstream_attempts - proxied_requests,
    }


def _run_demo() -> dict[str, Any]:
    ngx = summarize_nginx_upstream_timings(
        [{"uht": "-, 0.040"}, {"uht": "15.001"}, {"uht": "-"}, {"uht": "0.020"}, {"uht": "0.050 : N/A"}]
    )
    hap = parse_haproxy_timers(["1/0/1/45/47 (--NI)", "2/500/-1/-1/502 (sQ--)", "1/0/2/53/+56 (--NI)"])
    swp = compute_peak_concurrency_sweepline([(6.0, 4.0), (10.0, 2.0), (10.0, 0.0), (10.0, 0.0), (11.0, -1.0)])
    return {"nginx_demo": ngx, "haproxy_demo": hap, "sweepline_demo": swp}


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only Nginx/HAProxy log timing & concurrency forensics.")
    parser.add_argument("--demo", action="store_true", help="Run built-in deterministic verification demo.")
    args = parser.parse_args()
    if args.demo:
        print(json.dumps(_run_demo(), indent=2, ensure_ascii=False))
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
