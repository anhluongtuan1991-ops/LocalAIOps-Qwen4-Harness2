import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runtime.harness_adapter import configure_portal_opencode_permissions
from runtime.inventory import InventoryStore
from runtime.sql_safety import classify_sql_statement, verify_sql_database_scope


def test_def01_opencode_context_and_ssh_read_permission(tmp_path: Path, monkeypatch) -> None:
    ws = tmp_path / "portal_live"
    data = tmp_path / "data"
    ws.mkdir()
    data.mkdir()
    (ws / "opencode.json").write_text(json.dumps({"permission": {"bash": {"*": "ask"}}}), encoding="utf-8")
    monkeypatch.setenv("AIOPS_STRATA_CONTEXT", "262144")
    cfg_path = configure_portal_opencode_permissions(ws, data)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    limit = cfg["provider"]["strata"]["models"]["qwen4-35b-a3b-compact"]["limit"]
    assert limit["context"] == 262144
    assert limit["output"] == 16384
    assert cfg["permission"]["db_read"] == "allow"
    assert cfg["permission"]["ssh_read"] == "allow"
    assert cfg["permission"]["bash"]["*"] == "ask"


def test_def02_ssh_readonly_classifier_allow_and_block() -> None:
    for ok_cmd in (
        "df -h",
        "ss -tulpn | head -n 20",
        "systemctl status nginx",
        "docker ps --format '{{.Names}}'",
        "cat /etc/nginx/nginx.conf | grep -n proxy_pass",
        "free -m",
        "curl -s 'http://127.0.0.1:18404/stats;csv;norefresh'",
        "nginx -t",
        "haproxy -c -f /etc/haproxy/haproxy.cfg",
    ):
        res = InventoryStore.classify_ssh_readonly_command(ok_cmd)
        assert res["ok"] is True, f"Expected allow for {ok_cmd}: {res}"

    for bad_cmd in (
        "rm -rf /tmp/test",
        "echo hi > /tmp/out",
        "systemctl restart nginx",
        "sed -i 's/a/b/' /tmp/f",
        "sed -n 'w /tmp/out' /etc/hosts",
        "awk 'BEGIN{system(\"id\")}'",
        "awk '{print > \"/tmp/x\"}' /etc/hosts",
        "tail -f /var/log/syslog",
        "env",
        "ls && whoami",
        "ls; id",
        "echo $(whoami)",
        "find /tmp -delete",
        "find /tmp -fprint /tmp/out",
        "docker rm -f lab-infra",
        "ip addr add 10.0.0.1/24 dev eth0",
        "curl -X POST http://127.0.0.1:8080/x -d '{}'",
        "curl -o /tmp/x http://127.0.0.1:8080/",
        "nginx -s reload",
        "haproxy -f /etc/haproxy/haproxy.cfg",
    ):
        res = InventoryStore.classify_ssh_readonly_command(bad_cmd)
        assert res["ok"] is False, f"Expected block for {bad_cmd}: {res}"


def test_def06_sql_dmvs_and_msdb_backup_readonly() -> None:
    # 1. sys.dm_os_volume_stats
    sql_vol = "SELECT volume_mount_point, total_bytes, available_bytes FROM sys.dm_os_volume_stats(DB_ID(), 1)"
    cls_vol = classify_sql_statement(sql_vol, "SQL Server", allowed_databases=["OpsLabDB"])
    assert cls_vol["is_safe_read"] is True, cls_vol
    scp_vol = verify_sql_database_scope(sql_vol, "SQL Server", allowed_databases=["OpsLabDB"], allow_procedural=False)
    assert scp_vol["ok"] is True, scp_vol

    # 2. pg_blocking_pids & pg_backend_pid
    sql_pg = "SELECT pid, pg_backend_pid(), pg_blocking_pids(pid) FROM pg_stat_activity WHERE state <> 'idle'"
    cls_pg = classify_sql_statement(sql_pg, "PostgreSQL", allowed_databases=["opslab_pg"])
    assert cls_pg["is_safe_read"] is True, cls_pg
    scp_pg = verify_sql_database_scope(sql_pg, "PostgreSQL", allowed_databases=["opslab_pg"], allow_procedural=False)
    assert scp_pg["ok"] is True, scp_pg

    # 3. msdb.dbo.backupset / backupmediafamily / backupmediaset (read-only allowed)
    sql_bk = (
        "SELECT TOP 5 b.database_name, b.backup_finish_date, m.physical_device_name "
        "FROM msdb.dbo.backupset b "
        "JOIN msdb.dbo.backupmediafamily m ON b.media_set_id = m.media_set_id "
        "JOIN msdb.dbo.backupmediaset s ON b.media_set_id = s.media_set_id"
    )
    cls_bk = classify_sql_statement(sql_bk, "SQL Server", allowed_databases=["OpsLabDB"])
    assert cls_bk["is_safe_read"] is True, cls_bk
    scp_bk = verify_sql_database_scope(sql_bk, "SQL Server", allowed_databases=["OpsLabDB"], allow_procedural=False)
    assert scp_bk["ok"] is True, scp_bk

    # Negative: write to msdb must remain blocked
    sql_bk_del = "DELETE FROM msdb.dbo.backupset WHERE database_name = 'OpsLabDB'"
    cls_del = classify_sql_statement(sql_bk_del, "SQL Server", allowed_databases=["OpsLabDB"])
    assert cls_del["is_safe_read"] is False, cls_del
    scp_del = verify_sql_database_scope(sql_bk_del, "SQL Server", allowed_databases=["OpsLabDB"], allow_procedural=True)
    assert scp_del["ok"] is False, scp_del

    # Negative: arbitrary cross-DB read still blocked
    sql_cross = "SELECT TOP 1 * FROM other_db.dbo.users"
    cls_cross = classify_sql_statement(sql_cross, "SQL Server", allowed_databases=["OpsLabDB"])
    assert cls_cross["is_safe_read"] is False, cls_cross
    scp_cross = verify_sql_database_scope(sql_cross, "SQL Server", allowed_databases=["OpsLabDB"], allow_procedural=False)
    assert scp_cross["ok"] is False, scp_cross
