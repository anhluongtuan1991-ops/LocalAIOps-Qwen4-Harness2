#!/usr/bin/env python3
"""IANA/RFC-compliant scanner blocklist safety gate, OAuth2/HTTP diagnostic header sanitizer,
and pre-commit / pre-report DLP leak scanner.

Prevents self-inflicted outages (e.g. auto-blocking internal LAN or organization WAN NAT IPs
triggered by Endpoint Antivirus link scanners) and strips credentials, OAuth tokens, and
protected internal CIDRs before reporting or committing to Git.

Compatibility: Python 3.10+ (standard library only, 100% read-only).
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import re
from pathlib import Path
from typing import Any, Iterable, Sequence

DOC_NETS_V4 = (
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
)
CGNAT_V4 = ipaddress.ip_network("100.64.0.0/10")
BENCHMARK_V4 = ipaddress.ip_network("198.18.0.0/15")


def unwrap_ip(ip_str: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """Parse IPv4/IPv6 and unwrap IPv4-mapped IPv6 addresses (e.g. ::ffff:127.0.0.1 -> 127.0.0.1)."""
    addr = ipaddress.ip_address(ip_str.strip())
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        return addr.ipv4_mapped
    return addr


def classify_ip_for_blocklist(
    ip_str: str,
    org_protected_cidrs: Sequence[str] = (),
) -> dict[str, Any]:
    """Classify an IP address against IANA special ranges and organization protected CIDRs."""
    try:
        addr = unwrap_ip(ip_str)
    except ValueError:
        return {"normalized_ip": ip_str, "category": "INVALID_IP", "eligible_for_block": False}

    org_nets = [ipaddress.ip_network(c.strip(), strict=False) for c in org_protected_cidrs if c.strip()]
    if any(addr.version == net.version and addr in net for net in org_nets):
        return {"normalized_ip": str(addr), "category": "PROTECTED_ORG_WAN_OR_NAT", "eligible_for_block": False}
    if addr.is_loopback:
        return {"normalized_ip": str(addr), "category": "PROTECTED_LOOPBACK", "eligible_for_block": False}
    if addr.is_link_local:
        return {"normalized_ip": str(addr), "category": "PROTECTED_LINK_LOCAL", "eligible_for_block": False}
    if isinstance(addr, ipaddress.IPv4Address):
        if addr in CGNAT_V4:
            return {"normalized_ip": str(addr), "category": "PROTECTED_CARRIER_GRADE_NAT", "eligible_for_block": False}
        if any(addr in net for net in DOC_NETS_V4):
            return {
                "normalized_ip": str(addr),
                "category": "NON_ROUTABLE_DOCUMENTATION_NET",
                "eligible_for_block": False,
            }
        if addr in BENCHMARK_V4:
            return {"normalized_ip": str(addr), "category": "NON_ROUTABLE_BENCHMARK_NET", "eligible_for_block": False}
    if addr.is_multicast or addr.is_unspecified or addr.is_reserved or addr.is_private or not addr.is_global:
        return {"normalized_ip": str(addr), "category": "PROTECTED_PRIVATE_OR_RESERVED", "eligible_for_block": False}

    return {"normalized_ip": str(addr), "category": "ELIGIBLE_GLOBAL_PUBLIC_IP", "eligible_for_block": True}


def filter_safe_blocklist(
    candidates: Iterable[dict[str, Any]],
    *,
    org_protected_cidrs: Sequence[str] = (),
    min_requests: int = 15,
    min_malicious_ratio: float = 0.60,
) -> dict[str, Any]:
    """Separate scanner candidates into Owner-reviewable public blocks vs internal AV alerts."""
    approved_for_owner_review: list[str] = []
    internal_endpoint_av_alerts: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for item in candidates:
        raw_ip = str(item.get("ip", ""))
        total = int(item.get("total_requests", 0))
        malicious = int(item.get("malicious_requests", 0))
        ratio = (malicious / total) if total > 0 else 0.0
        cls = classify_ip_for_blocklist(raw_ip, org_protected_cidrs=org_protected_cidrs)

        if not cls["eligible_for_block"]:
            entry = {
                "ip": cls["normalized_ip"],
                "category": cls["category"],
                "total_requests": total,
                "malicious_requests": malicious,
                "malicious_ratio": round(ratio, 4),
            }
            if malicious > 0 and cls["category"].startswith("PROTECTED_"):
                internal_endpoint_av_alerts.append(entry)
            rejected.append(entry)
            continue

        if total >= min_requests and ratio >= min_malicious_ratio:
            approved_for_owner_review.append(cls["normalized_ip"])
        else:
            rejected.append(
                {
                    "ip": cls["normalized_ip"],
                    "category": "BELOW_BEHAVIORAL_THRESHOLD",
                    "total_requests": total,
                    "malicious_requests": malicious,
                    "malicious_ratio": round(ratio, 4),
                }
            )

    return {
        "requires_owner_approval": True,
        "approved_for_owner_review": sorted(set(approved_for_owner_review)),
        "internal_endpoint_av_alerts": internal_endpoint_av_alerts,
        "rejected": rejected,
    }


SENSITIVE_HEADER_NAMES = {
    "authorization", "proxy-authorization", "cookie", "set-cookie",
    "x-api-key", "x-auth-token", "x-access-token", "x-session-token",
}
SENSITIVE_HEADER_KEY_FRAGMENTS = ("token", "secret", "auth", "cookie", "session", "key", "password", "credential")
SAFE_QUERY_PARAM_ALLOWLIST = {"page", "limit", "offset", "sort", "order", "view", "tab", "lang", "format"}
SENSITIVE_QUERY_PARAM_RE = re.compile(r"([?&#])([^=&#\s]+)=([^&#\s]+)")


def sanitize_http_diagnostic_headers(raw_header_block: str) -> dict[str, Any]:
    """Redact credentials, cookies, and OAuth redirect tokens while measuring Nginx buffer needs."""
    raw_bytes_len = len(raw_header_block.encode("utf-8"))
    sanitized_lines: list[str] = []

    for line in raw_header_block.splitlines():
        if ":" not in line:
            sanitized_lines.append(SENSITIVE_QUERY_PARAM_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}={m.group(3)}" if m.group(2).lower() in SAFE_QUERY_PARAM_ALLOWLIST else f"{m.group(1)}{m.group(2)}=<REDACTED>", line))
            continue
        name, val = line.split(":", 1)
        lname = name.strip().lower()
        if lname in SENSITIVE_HEADER_NAMES or any(frag in lname for frag in SENSITIVE_HEADER_KEY_FRAGMENTS):
            if lname == "set-cookie":
                cookie_name = val.strip().split("=", 1)[0]
                sanitized_lines.append(f"{name}: {cookie_name}=<REDACTED_COOKIE>")
            else:
                sanitized_lines.append(f"{name}: <REDACTED>")
        elif lname in {"location", "referer"}:
            def _redact_qp(m: re.Match[str]) -> str:
                sep, k, v = m.group(1), m.group(2), m.group(3)
                return f"{sep}{k}={v}" if k.lower() in SAFE_QUERY_PARAM_ALLOWLIST else f"{sep}{k}=<REDACTED>"
            sanitized_lines.append(f"{name}:{SENSITIVE_QUERY_PARAM_RE.sub(_redact_qp, val)}")
        else:
            sanitized_lines.append(line)

    exceeds_4k = raw_bytes_len > 4096
    recommended_kb = 4
    if exceeds_4k:
        recommended_kb = max(16, 1 << (math.ceil(raw_bytes_len / 1024) - 1).bit_length() * 1)
        # Round up to clean power-of-two KB >= 16
        p = 16
        while p * 1024 < raw_bytes_len:
            p *= 2
        recommended_kb = p

    return {
        "raw_header_bytes": raw_bytes_len,
        "exceeds_default_4k_proxy_buffer": exceeds_4k,
        "recommended_proxy_buffer_size_kb": recommended_kb,
        "sanitized_headers": "\n".join(sanitized_lines),
    }


import math  # noqa: E402

DLP_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("PRIVATE_KEY_BLOCK", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----")),
    ("JWT_TOKEN", re.compile(r"\beyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\b")),
    ("GITHUB_PAT", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b|github_pat_[A-Za-z0-9_]{40,}\b")),
    ("AWS_ACCESS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    (
        "CREDENTIAL_ASSIGNMENT",
        re.compile(
            r"(?i)\b(?:password|passwd|pwd|client_secret|api_key|bearer_token)\s*[:=]\s*['\"]?(?!<REDACTED|\$\{|None\b|null\b|''|\"\")[A-Za-z0-9!@#$%^&*()_+=-]{8,}"
        ),
    ),
)


def scan_text_for_dlp_risks(text: str, forbidden_cidrs: Sequence[str] = ()) -> list[dict[str, Any]]:
    """Scan text for secret patterns and any IP falling inside forbidden internal CIDRs."""
    findings: list[dict[str, Any]] = []
    for label, pat in DLP_PATTERNS:
        for m in pat.finditer(text):
            findings.append({"type": label, "match_preview": m.group(0)[:24] + "..."})

    if forbidden_cidrs:
        nets = [ipaddress.ip_network(c, strict=False) for c in forbidden_cidrs if c.strip()]
        ip_pat = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
        for m in ip_pat.finditer(text):
            token = m.group(0)
            try:
                ip_obj = ipaddress.ip_address(token)
            except ValueError:
                continue
            if any(ip_obj in net for net in nets):
                findings.append({"type": "FORBIDDEN_INTERNAL_IP", "match_preview": token})
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Safe IP blocklist classifier, OAuth header scrubber & DLP scanner.")
    parser.add_argument("--scan-dir", help="Directory to recursively scan for DLP secret patterns")
    parser.add_argument(
        "--forbid-cidr",
        action="append",
        default=[],
        help="CIDR range that must never appear in scanned files (repeatable)",
    )
    args = parser.parse_args()
    if not args.scan_dir:
        parser.print_help()
        return 0

    root = Path(args.scan_dir).resolve()
    total_files = 0
    violations: dict[str, Any] = {}
    for f in sorted(root.rglob("*")):
        if not f.is_file() or ".git" in f.parts:
            continue
        total_files += 1
        txt = f.read_text(encoding="utf-8", errors="replace")
        hits = scan_text_for_dlp_risks(txt, forbidden_cidrs=args.forbid_cidr)
        if hits:
            violations[f.relative_to(root).as_posix()] = hits

    print(json.dumps({"scanned_files": total_files, "clean": len(violations) == 0, "violations": violations}, indent=2))
    return 0 if not violations else 2


if __name__ == "__main__":
    raise SystemExit(main())
