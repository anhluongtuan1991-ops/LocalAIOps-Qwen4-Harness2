#!/usr/bin/env python3
"""Deterministic verification suite for all reusable scripts in knowledge/infrastructure/scripts/.

Run:
    python3 knowledge/infrastructure/scripts/test_all_scripts.py
"""
from __future__ import annotations

import gzip
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import docker_bluegreen_parity_checker as bg  # noqa: E402
import haproxy_nginx_log_forensics as forensics  # noqa: E402
import http11_chunked_gzip_inspector as chunked  # noqa: E402
import linux_storage_and_port_auditor as linux_aud  # noqa: E402
import safe_scanner_blocklist_and_dlp as sec_dlp  # noqa: E402


class InfrastructureScriptsTestSuite(unittest.TestCase):
    def test_01_nginx_quantiles_and_multitry_timings(self) -> None:
        records = [
            {"uht": "-, 0.040"},
            {"uht": "15.001"},
            {"uht": "-"},
            {"uht": "0.020"},
            {"uht": "0.050 : N/A"},
        ]
        res = forensics.summarize_nginx_upstream_timings(records)
        self.assertEqual(res["request_count"], 5)
        self.assertEqual(res["multi_try_requests"], 2)
        self.assertEqual(res["total_attempts"], 7)
        self.assertEqual(res["valid_count"], 4)
        self.assertEqual(res["null_dash_attempts"], 2)
        self.assertEqual(res["malformed_or_negative_attempts"], 1)
        self.assertEqual(res["p95_nearest_rank_sec"], 15.001)
        self.assertAlmostEqual(res["p95_linear_type7_sec"], 12.75835, places=5)

    def test_02_haproxy_timers_logasap_and_sweepline_0ms(self) -> None:
        hap = forensics.parse_haproxy_timers(
            ["1/0/1/45/47 (--NI)", "2/500/-1/-1/502 (sQ--)", "1/0/2/53/+56 (--NI)"]
        )
        self.assertEqual(hap["incomplete_logasap_ta_count"], 1)
        self.assertEqual(hap["phases"]["Tr"]["mean_ms"], 49.0)
        self.assertEqual(hap["phases"]["Tr"]["aborted_neg1_excluded"], 1)
        self.assertEqual(hap["termination_state_counts"], {"--": 2, "sQ": 1})

        swp = forensics.compute_peak_concurrency_sweepline(
            [(6.0, 4.0), (10.0, 2.0), (10.0, 0.0), (10.0, 0.0), (11.0, -1.0)]
        )
        self.assertEqual(swp["peak_concurrency"], 3)
        self.assertEqual(swp["min_observed"], 0)
        self.assertEqual(swp["final_active"], 0)
        self.assertEqual(swp["invalid_excluded"], 1)
        self.assertTrue(swp["invariants_ok"])

    def test_03_spa_fanout_and_3gate_reconciliation(self) -> None:
        events = [("clientA", 100.0 + i * 0.03, f"/api/label/{i}") for i in range(20)]
        events.append(("clientB", 100.5, "/api/home"))
        fan = forensics.detect_client_burst_fanout(events, window_sec=1.0, burst_threshold=15)
        self.assertEqual(fan["max_fanout_in_window"], 20)
        self.assertEqual(fan["max_fanout_client"], "clientA")
        self.assertEqual(fan["burst_episodes"], 1)

        gate = forensics.validate_3gate_reconciliation(
            physical_lines=24002,
            header_lines=1,
            blank_or_comment_lines=1,
            data_records=24000,
            status_buckets={"1xx": 50, "2xx": 21550, "3xx": 0, "4xx": 600, "5xx": 1800},
            valid_request_times=24000,
            invalid_request_times=0,
            proxied_requests=23400,
            valid_upstream_attempts=23600,
            null_or_failed_upstream_attempts=250,
        )
        self.assertTrue(gate["passed"])
        self.assertEqual(gate["retry_extra_attempts"], 450)

    def test_04_http11_chunked_gzip_valid_vs_truncated_and_rfc9112(self) -> None:
        payload = gzip.compress(b'{"config":"ok","items":[' + b"1," * 4000 + b"2]}")
        c1, c2 = payload[:30], payload[30:]
        good_wire = (
            b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nTransfer-Encoding: chunked\r\n\r\n"
            + f"{len(c1):x}\r\n".encode()
            + c1
            + b"\r\n"
            + f"{len(c2):x}\r\n".encode()
            + c2
            + b"\r\n0\r\n\r\n"
        )
        ok_res = chunked.parse_raw_http11_chunked_response(good_wire)
        self.assertTrue(ok_res["valid"])
        self.assertEqual(ok_res["chunk_count"], 3)
        self.assertGreater(ok_res["gzip_decompressed_bytes"], 8000)

        truncated_wire = good_wire[:-12]
        bad_res = chunked.parse_raw_http11_chunked_response(truncated_wire)
        self.assertFalse(bad_res["valid"])

        dual_hdr_wire = b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nhello\r\n0\r\n\r\n"
        rfc_res = chunked.parse_raw_http11_chunked_response(dual_hdr_wire)
        self.assertFalse(rfc_res["valid"])
        self.assertIn("RFC9112_VIOLATION_BOTH_CONTENT_LENGTH_AND_CHUNKED", rfc_res["issues"])

    def test_05_linux_enospc_ports_flock_and_atomic_write(self) -> None:
        diag = linux_aud.diagnose_linux_enospc(
            total_gb=30.0,
            used_gb=28.6,
            avail_nonroot_gb=0.0,
            du_visible_gb=14.2,
            total_inodes=100000,
            free_inodes=0,
        )
        self.assertIn("INODE_EXHAUSTION", diag["causes"])
        self.assertIn("UNLINKED_OPEN_FD_OR_MASKED_MOUNT_SPACE_LEAK", diag["causes"])
        self.assertIn("EXT4_RESERVED_BLOCKS_EXHAUSTED_FOR_NONROOT", diag["causes"])

        port_check = linux_aud.audit_host_and_docker_ports(
            ss_listeners=[{"proto": "udp", "bind_ip": "127.0.0.1", "port": 5432, "process": "udp_mon"}],
            docker_nat_bindings=[{"proto": "tcp", "host_ip": "0.0.0.0", "host_port": 5432, "container": "legacy_mdm_pg"}],
            candidate_proto="tcp",
            candidate_bind_ip="127.0.0.1",
            candidate_port=5432,
        )
        self.assertTrue(port_check["has_conflict"])
        self.assertEqual(port_check["conflicts"][0]["source"], "docker_nat_binding")

        leaked = linux_aud.evaluate_flock_ofd_lifecycle(
            parent_alive=False, child_alive=True, child_fd_closed_or_cloexec=False
        )
        self.assertTrue(leaked["lock_still_held"])
        clean = linux_aud.evaluate_flock_ofd_lifecycle(
            parent_alive=False, child_alive=True, child_fd_closed_or_cloexec=True
        )
        self.assertFalse(clean["lock_still_held"])

        with tempfile.TemporaryDirectory() as td:
            out = linux_aud.atomic_write_json(Path(td) / "state.json", {"ok": True, "count": 42})
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["count"], 42)

    def test_06_docker_bluegreen_5layer_parity(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            blue = Path(td) / "blue"
            green = Path(td) / "green"
            (blue / "data" / "html").mkdir(parents=True)
            (blue / "data" / "nginx" / "proxy_host").mkdir(parents=True)
            (blue / "data" / "nginx" / "custom").mkdir(parents=True)

            (blue / "data" / "html" / "maintenance.html").write_text("<h1>Maintenance</h1>", encoding="utf-8")
            (blue / "data" / "nginx" / "custom" / "events.conf").write_text("# tuning\n", encoding="utf-8")
            vhost = (
                "include /data/nginx/custom/events.conf;\n"
                "root /data/html;\n"
                "rewrite ^ /maintenance.html break;\n"
            )
            (blue / "data" / "nginx" / "proxy_host" / "1.conf").write_text(vhost, encoding="utf-8")
            (blue / "data" / "database.sqlite").write_bytes(b"SQLite format 3\x00")
            (blue / "data" / "database.sqlite-wal").write_bytes(b"wal-frames")

            # Green missing maintenance.html, custom/events.conf, and copied without online backup
            (green / "data" / "nginx" / "proxy_host").mkdir(parents=True)
            (green / "data" / "nginx" / "proxy_host" / "1.conf").write_text(vhost, encoding="utf-8")
            (green / "data" / "database.sqlite").write_bytes(b"SQLite format 3\x00")

            fail_res = bg.verify_container_migration_parity(blue, green, used_online_sqlite_backup=False)
            self.assertFalse(fail_res["passed"])
            self.assertTrue(len(fail_res["missing_files"]) >= 2)
            self.assertTrue(len(fail_res["missing_nginx_references"]) >= 2)
            self.assertTrue(len(fail_res["sqlite_wal_hazards"]) == 1)

            # Fix Green completely and use online backup
            (green / "data" / "html").mkdir(parents=True)
            (green / "data" / "nginx" / "custom").mkdir(parents=True)
            (green / "data" / "html" / "maintenance.html").write_text("<h1>Maintenance</h1>", encoding="utf-8")
            (green / "data" / "nginx" / "custom" / "events.conf").write_text("# tuning\n", encoding="utf-8")

            ok_res = bg.verify_container_migration_parity(blue, green, used_online_sqlite_backup=True)
            self.assertTrue(ok_res["passed"])

    def test_07_safe_blocklist_antivirus_guard_and_oauth_dlp(self) -> None:
        candidates = [
            {"ip": "93.184.216.34", "total_requests": 120, "malicious_requests": 114},
            {"ip": "203.0.113.45", "total_requests": 100, "malicious_requests": 95},
            {"ip": "::ffff:127.0.0.1", "total_requests": 80, "malicious_requests": 70},
            {"ip": "100.64.1.25", "total_requests": 500, "malicious_requests": 20},
        ]
        filtered = sec_dlp.filter_safe_blocklist(candidates, org_protected_cidrs=["198.51.100.0/24"])
        self.assertEqual(filtered["approved_for_owner_review"], ["93.184.216.34"])
        self.assertEqual(len(filtered["internal_endpoint_av_alerts"]), 2)

        big_cookie = "a" * 5000
        raw_hdr = (
            "HTTP/1.1 302 Found\r\n"
            "Location: https://app.example.org/signin-oidc?code=secret_auth_code_999&id_token=eyJhbGciOi&state=xyz\r\n"
            f"Set-Cookie: .AspNetCore.Cookies={big_cookie}; Path=/; HttpOnly; Secure\r\n"
        )
        san = sec_dlp.sanitize_http_diagnostic_headers(raw_hdr)
        self.assertTrue(san["exceeds_default_4k_proxy_buffer"])
        self.assertGreaterEqual(san["recommended_proxy_buffer_size_kb"], 16)
        self.assertNotIn("secret_auth_code_999", san["sanitized_headers"])
        self.assertNotIn("eyJhbGciOi", san["sanitized_headers"])

        wrapper = SCRIPTS_DIR / "flock_safe_cron_wrapper.sh"
        self.assertTrue(wrapper.is_file())
        txt = wrapper.read_text(encoding="utf-8")
        self.assertIn("flock -n 9", txt)
        self.assertIn("9>&-", txt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
