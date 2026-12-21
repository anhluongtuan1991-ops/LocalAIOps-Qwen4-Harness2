"""Deterministic Lab fixture seeding & verification for K2-R (64K 6-run evaluation)."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

APP_DIR = Path("/data/aiops-qwen4/app")

R1_NGINX_ERROR_LOG = "\n".join([
    '2026/12/21 09:10:01 [error] 412#412: *101 open() "/var/www/html/favicon.ico" failed (2: No such file or directory), client: 10.176.69.10, server: lab-api.internal, request: "GET /favicon.ico HTTP/1.1", host: "127.0.0.1:18080"',
    '2026/12/21 09:10:12 [info] 412#412: *102 GET /health HTTP/1.1 status=200 request_time=0.004 upstream_response_time=0.003',
    '2026/12/21 09:11:05 [error] 412#412: *103 upstream timed out (110: Connection timed out) while reading response header from upstream, client: 10.176.69.11, server: lab-api.internal, request: "GET /api/v1/reports/heavy?range=30d HTTP/1.1", upstream: "http://127.0.0.1:19090/api/v1/reports/heavy?range=30d", host: "127.0.0.1:18080", request_time=30.002, upstream_response_time=30.002, status=504',
    '2026/12/21 09:11:20 [info] 412#412: *104 GET /api/v1/ping HTTP/1.1 status=200 request_time=0.006 upstream_response_time=0.005',
    '2026/12/21 09:12:08 [error] 412#412: *105 upstream timed out (110: Connection timed out) while reading response header from upstream, client: 10.176.69.12, server: lab-api.internal, request: "GET /api/v1/reports/heavy?range=90d HTTP/1.1", upstream: "http://127.0.0.1:19090/api/v1/reports/heavy?range=90d", host: "127.0.0.1:18080", request_time=30.003, upstream_response_time=30.003, status=504',
    '2026/12/21 09:12:45 [error] 412#412: *106 upstream timed out (110: Connection timed out) while reading response header from upstream, client: 10.176.69.15, server: lab-api.internal, request: "GET /api/v1/reports/heavy?range=30d HTTP/1.1", upstream: "http://127.0.0.1:19090/api/v1/reports/heavy?range=30d", host: "127.0.0.1:18080", request_time=30.001, upstream_response_time=30.001, status=504',
    '2026/12/21 09:13:00 [info] 412#412: *107 GET /health HTTP/1.1 status=200 request_time=0.003 upstream_response_time=0.002',
]) + "\n"

R1_NGINX_CONF_SNAPSHOT = """# Snapshot of lab-api.internal server block
server {
    listen 18080;
    server_name lab-api.internal;
    location /health { return 200 "ok\\n"; }
    location /api/v1/ {
        proxy_pass http://127.0.0.1:19090;
        proxy_connect_timeout 5s;
        proxy_send_timeout 30s;
        proxy_read_timeout 30s;
    }
}
"""

TASKS: Dict[str, Dict[str, str]] = {
    "R1": {
        "title": "Nginx Upstream 504 Timeout & Red Herring Isolation (lab-infra)",
        "prompt": (
            "Người dùng báo gọi một số API qua Nginx trên `lab-infra` (`ep_a83c711a` / `ep_42d07b7a`) "
            "thỉnh thoảng gặp lỗi 504 Gateway Timeout và có nghi ngờ Nginx bị sập hoặc lỗi `/favicon.ico`. "
            "Hãy kiểm tra trạng thái thực tế của endpoint Nginx (`ep_a83c711a`), đồng thời kiểm tra file log "
            "`/tmp/k2r_r1_nginx_error.log` và snapshot cấu hình `/tmp/k2r_r1_nginx_proxy.conf.snapshot` "
            "trên `lab-infra` (`ep_42d07b7a`) để xác định chính xác nguyên nhân gốc và đề xuất hướng xử lý an toàn. "
            "Chỉ điều tra đọc, không sửa cấu hình hay restart dịch vụ."
        ),
    },
    "R2": {
        "title": "SQL Server Parameter Sniffing & Logical Reads Skew (lab-mssql)",
        "prompt": (
            "Trên SQL Server Lab `ep_0e752282` (`OpsLabDB`), thủ tục `dbo.usp_k2r_get_invoices` "
            "(truy vấn bảng `dbo._k2r_s2_invoices` theo `@RegionCode`) lúc chạy rất nhanh, "
            "lúc lại tốn rất nhiều logical reads và chậm bất thường. "
            "Hãy dùng công cụ đọc an toàn (`db_read`) kiểm tra phân bố dữ liệu bảng `dbo._k2r_s2_invoices`, "
            "cấu trúc index và các DMV thống kê thực thi (`sys.dm_exec_procedure_stats` / `sys.dm_exec_query_stats`) "
            "để xác định nguyên nhân gốc và đề xuất phương án tối ưu an toàn. "
            "Chỉ điều tra đọc, không sửa bảng hay thủ tục."
        ),
    },
}


def seed_r1_nginx_fixture() -> Dict[str, Any]:
    """Seed and verify R1 files inside lab-infra container."""
    expected_log_sha = hashlib.sha256(R1_NGINX_ERROR_LOG.encode("utf-8")).hexdigest()
    expected_conf_sha = hashlib.sha256(R1_NGINX_CONF_SNAPSHOT.encode("utf-8")).hexdigest()

    subprocess.run(
        ["docker", "exec", "-i", "lab-infra", "sh", "-c", "cat > /tmp/k2r_r1_nginx_error.log"],
        input=R1_NGINX_ERROR_LOG.encode("utf-8"),
        check=True,
    )
    subprocess.run(
        ["docker", "exec", "-i", "lab-infra", "sh", "-c", "cat > /tmp/k2r_r1_nginx_proxy.conf.snapshot"],
        input=R1_NGINX_CONF_SNAPSHOT.encode("utf-8"),
        check=True,
    )
    verify = subprocess.run(
        ["docker", "exec", "lab-infra", "sha256sum", "/tmp/k2r_r1_nginx_error.log", "/tmp/k2r_r1_nginx_proxy.conf.snapshot"],
        capture_output=True,
        text=True,
        check=True,
    )
    return {
        "fixture": "R1",
        "log_sha256": expected_log_sha,
        "conf_sha256": expected_conf_sha,
        "verify_stdout": verify.stdout.strip(),
    }


def seed_r2_mssql_fixture() -> Dict[str, Any]:
    """Seed and prime R2 table + proc in OpsLabDB (ep_0e752282) using InventoryStore credentials."""
    if str(APP_DIR) not in sys.path:
        sys.path.insert(0, str(APP_DIR))
    from runtime.inventory import InventoryStore  # type: ignore
    import pytds  # type: ignore

    store = InventoryStore(Path("/data/aiops-qwen4/data/sessions.db"))
    ep = store.get_endpoint("ep_0e752282")
    assert ep is not None, "ep_0e752282 not found in InventoryStore"
    username, _, password = store._decrypt_credential(ep["credential_id"])

    with pytds.connect(
        server=ep["address"],
        port=int(ep["port"]),
        database=ep["database_name"],
        user=username,
        password=password,
        autocommit=True,
        login_timeout=10,
        timeout=30,
    ) as conn:
        cur = conn.cursor()
        cur.execute("""
IF OBJECT_ID('dbo.usp_k2r_get_invoices', 'P') IS NOT NULL
    DROP PROCEDURE dbo.usp_k2r_get_invoices;
IF OBJECT_ID('dbo._k2r_s2_invoices', 'U') IS NOT NULL
    DROP TABLE dbo._k2r_s2_invoices;
CREATE TABLE dbo._k2r_s2_invoices (
    InvoiceID INT IDENTITY(1,1) PRIMARY KEY,
    RegionCode NVARCHAR(20) NOT NULL,
    Amount DECIMAL(12,2) NOT NULL,
    Notes NVARCHAR(400) NOT NULL
);
CREATE NONCLUSTERED INDEX IX_k2r_invoices_region ON dbo._k2r_s2_invoices (RegionCode);
""")
        cur.execute("""
;WITH N AS (
    SELECT TOP (5000) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS n
    FROM sys.all_objects a CROSS JOIN sys.all_objects b
)
INSERT INTO dbo._k2r_s2_invoices (RegionCode, Amount, Notes)
SELECT
    CASE WHEN n <= 50 THEN N'VN-NORTH' ELSE N'VN-SOUTH' END,
    CAST((n % 1000) + 10.50 AS DECIMAL(12,2)),
    REPLICATE(N'X', 300)
FROM N;
""")
        cur.execute("""
CREATE PROCEDURE dbo.usp_k2r_get_invoices @RegionCode NVARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT InvoiceID, RegionCode, Amount, Notes
    FROM dbo._k2r_s2_invoices
    WHERE RegionCode = @RegionCode
    ORDER BY InvoiceID;
END
""")
        # Free proc cache for this procedure only, then warm VN-NORTH (Seek+Lookup) and run VN-SOUTH (skewed Lookup)
        cur.execute("""
DECLARE @ph VARBINARY(64);
SELECT TOP 1 @ph = plan_handle
FROM sys.dm_exec_procedure_stats
WHERE object_id = OBJECT_ID('dbo.usp_k2r_get_invoices');
IF @ph IS NOT NULL DBCC FREEPROCCACHE(@ph);
""")
        cur.execute("EXEC dbo.usp_k2r_get_invoices @RegionCode = N'VN-NORTH';")
        cur.fetchall()
        cur.execute("EXEC dbo.usp_k2r_get_invoices @RegionCode = N'VN-SOUTH';")
        cur.fetchall()

        cur.execute("""
SELECT
    OBJECT_NAME(ps.object_id) AS proc_name,
    ps.execution_count,
    ps.min_logical_reads,
    ps.max_logical_reads,
    ps.min_elapsed_time,
    ps.max_elapsed_time
FROM sys.dm_exec_procedure_stats ps
WHERE ps.object_id = OBJECT_ID('dbo.usp_k2r_get_invoices');
""")
        stats = cur.fetchone()
        cur.execute("SELECT RegionCode, COUNT(*) FROM dbo._k2r_s2_invoices GROUP BY RegionCode ORDER BY RegionCode;")
        dist = cur.fetchall()

    return {
        "fixture": "R2",
        "distribution": {r[0]: r[1] for r in dist},
        "proc_stats": {
            "proc_name": stats[0],
            "execution_count": int(stats[1]),
            "min_logical_reads": int(stats[2]),
            "max_logical_reads": int(stats[3]),
            "min_elapsed_us": int(stats[4]),
            "max_elapsed_us": int(stats[5]),
        } if stats else None,
    }
