#!/usr/bin/env python3
"""Read-only HTTP/1.1 Transfer-Encoding: chunked + gzip byte-stream inspector.

Catches single-node upstream framing bugs (truncated chunks, missing '0\\r\\n\\r\\n' terminator,
illegal simultaneous Content-Length + Transfer-Encoding: chunked per RFC 9112 Section 7.1,
and broken gzip payloads) that shallow 'HEAD /' or 'curl -I' probes completely miss.

Compatibility: Python 3.10+ (standard library only, 100% read-only GET probe).
"""
from __future__ import annotations

import argparse
import gzip
import zlib
import json
import socket
import ssl
from typing import Any


def parse_raw_http11_chunked_response(raw_bytes: bytes) -> dict[str, Any]:
    """Validate raw HTTP/1.1 response byte stream for RFC 9112 chunked framing and gzip integrity."""
    issues: list[str] = []
    header_end = raw_bytes.find(b"\r\n\r\n")
    if header_end == -1:
        return {
            "valid": False,
            "status_code": None,
            "issues": ["MISSING_HTTP_HEADER_TERMINATOR_CRLFCRLF"],
            "chunk_count": 0,
            "assembled_body_bytes": 0,
            "gzip_decompressed_bytes": None,
        }

    header_block = raw_bytes[:header_end].decode("iso-8859-1", errors="replace")
    body = raw_bytes[header_end + 4 :]
    lines = header_block.split("\r\n")
    status_line = lines[0] if lines else ""
    parts = status_line.split(" ", 2)
    status_code: int | None = None
    if len(parts) >= 2 and parts[1].isdigit():
        status_code = int(parts[1])

    headers: dict[str, list[str]] = {}
    for ln in lines[1:]:
        if ":" in ln:
            k, v = ln.split(":", 1)
            headers.setdefault(k.strip().lower(), []).append(v.strip())

    te_vals = ",".join(headers.get("transfer-encoding", [])).lower()
    ce_vals = ",".join(headers.get("content-encoding", [])).lower()
    has_chunked = "chunked" in te_vals
    has_content_length = "content-length" in headers

    if has_chunked and has_content_length:
        issues.append("RFC9112_VIOLATION_BOTH_CONTENT_LENGTH_AND_CHUNKED")

    assembled = bytearray()
    chunk_count = 0
    saw_zero_terminator = False

    if has_chunked:
        idx = 0
        body_len = len(body)
        while idx < body_len:
            line_end = body.find(b"\r\n", idx)
            if line_end == -1:
                issues.append(f"MISSING_CHUNK_SIZE_CRLF_AT_OFFSET_{idx}")
                break
            size_line = body[idx:line_end].split(b";", 1)[0].strip()
            try:
                chunk_size = int(size_line, 16)
            except ValueError:
                issues.append(f"INVALID_HEX_CHUNK_SIZE_AT_OFFSET_{idx}:{size_line!r}")
                break
            chunk_count += 1
            data_start = line_end + 2
            if chunk_size == 0:
                # Expect trailing \r\n (or optional trailers ending with \r\n)
                if body[data_start : data_start + 2] == b"\r\n" or body.endswith(b"\r\n\r\n"):
                    saw_zero_terminator = True
                else:
                    issues.append("MISSING_FINAL_CRLF_AFTER_ZERO_CHUNK")
                break
            data_end = data_start + chunk_size
            if data_end + 2 > body_len:
                issues.append(
                    f"PREMATURE_EOF_IN_CHUNK_{chunk_count}:declared={chunk_size},available={max(0, body_len - data_start)}"
                )
                break
            assembled.extend(body[data_start:data_end])
            if body[data_end : data_end + 2] != b"\r\n":
                issues.append(f"MISSING_CHUNK_DATA_CRLF_IN_CHUNK_{chunk_count}")
                break
            idx = data_end + 2

        if not saw_zero_terminator and not any("PREMATURE_EOF" in x or "INVALID_HEX" in x for x in issues):
            issues.append("MISSING_ZERO_LENGTH_TERMINATOR_CHUNK")
    else:
        assembled.extend(body)

    max_decompressed_bytes = 4 * 1024 * 1024
    gzip_decompressed_bytes: int | None = None
    if "gzip" in ce_vals and not issues:
        try:
            rem = bytes(assembled)
            total_out = 0
            while rem:
                d_obj = zlib.decompressobj(16 + zlib.MAX_WBITS)
                budget = (max_decompressed_bytes - total_out) + 1
                chunk = d_obj.decompress(rem, budget)
                total_out += len(chunk)
                if total_out > max_decompressed_bytes or not d_obj.eof:
                    issues.append(f"GZIP_DECOMPRESS_LIMIT_EXCEEDED:>{max_decompressed_bytes}")
                    total_out = -1
                    break
                rem = d_obj.unused_data
            if total_out >= 0:
                gzip_decompressed_bytes = total_out
        except Exception as exc:
            issues.append(f"GZIP_DECOMPRESS_ERROR:{type(exc).__name__}:{exc}")

    return {
        "valid": len(issues) == 0,
        "status_code": status_code,
        "is_chunked": has_chunked,
        "is_gzip": "gzip" in ce_vals,
        "saw_zero_terminator": saw_zero_terminator if has_chunked else None,
        "chunk_count": chunk_count,
        "assembled_body_bytes": len(assembled),
        "gzip_decompressed_bytes": gzip_decompressed_bytes,
        "issues": issues,
    }


def probe_http11_chunked_endpoint(
    host: str,
    port: int,
    path: str = "/",
    *,
    host_header: str | None = None,
    use_tls: bool = False,
    timeout_sec: float = 10.0,
) -> dict[str, Any]:
    """Send a read-only HTTP/1.1 GET with Accept-Encoding: gzip and validate raw chunked framing."""
    effective_host = host_header or f"{host}:{port}"
    req = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {effective_host}\r\n"
        f"Accept-Encoding: gzip\r\n"
        f"User-Agent: AIOps-ReadOnly-ChunkInspector/1.0\r\n"
        f"Connection: close\r\n\r\n"
    ).encode("ascii")

    max_wire_bytes = 2 * 1024 * 1024
    raw = bytearray()
    with socket.create_connection((host, port), timeout=timeout_sec) as tcp_sock:
        sock: socket.socket | ssl.SSLSocket = tcp_sock
        if use_tls:
            ctx = ssl.create_default_context()
            sni = (host_header or host).split(":", 1)[0]
            sock = ctx.wrap_socket(tcp_sock, server_hostname=sni)
        with sock:
            sock.sendall(req)
            while True:
                buf = sock.recv(65536)
                if not buf:
                    break
                raw.extend(buf)
                if len(raw) > max_wire_bytes:
                    raise ValueError(f"HTTP wire response exceeded max_wire_bytes={max_wire_bytes}")

    parsed = parse_raw_http11_chunked_response(bytes(raw))
    parsed["raw_wire_bytes"] = len(raw)
    return parsed


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only HTTP/1.1 chunked + gzip framing inspector.")
    parser.add_argument("--host", help="Target upstream IP or hostname")
    parser.add_argument("--port", type=int, default=80, help="Target TCP port")
    parser.add_argument("--path", default="/", help="GET request path (e.g. /health or config endpoint)")
    parser.add_argument("--host-header", default=None, help="Optional Host header / TLS SNI override")
    parser.add_argument("--tls", action="store_true", help="Wrap TCP connection in TLS")
    parser.add_argument("--timeout", type=float, default=10.0, help="Socket timeout in seconds")
    args = parser.parse_args()

    if not args.host:
        parser.print_help()
        return 0

    report = probe_http11_chunked_endpoint(
        args.host,
        args.port,
        args.path,
        host_header=args.host_header,
        use_tls=args.tls,
        timeout_sec=args.timeout,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
