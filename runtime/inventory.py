"""Single-source SQLite inventory for Groups, Systems, Endpoints, Encrypted Credentials & Checks."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import socket
import sqlite3
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from .crypto_store import DEFAULT_KEY_FILE, decrypt_secret, encrypt_secret, rotate_key
from .sql_safety import classify_sql_statement, verify_sql_database_scope

SUPPORTED_PROTOCOLS = ("SSH", "SQL Server", "PostgreSQL", "HTTP", "HTTPS")
SECRET_TYPES = ("password", "private_key", "token")


def _slug(Prefix: str) -> str:
    return f"{Prefix}_{uuid.uuid4().hex[:8]}"


class InventoryStore:
    def __init__(self, db_path: Path, key_file: Path = DEFAULT_KEY_FILE) -> None:
        self.db_path = db_path
        self.key_file = key_file
        self.raw_dir = db_path.parent / "tool_outputs"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _save_raw_bytes(self, prefix: str, data: bytes, ext: str = "bin") -> str:
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        out_path = self.raw_dir / f"{prefix}_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}.{ext}"
        out_path.write_bytes(data)
        return str(out_path)

    def _save_raw_output(self, prefix: str, content: str, ext: str = "log") -> str:
        return self._save_raw_bytes(prefix, content.encode("utf-8"), ext=ext)

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.db_path)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        return c

    def _init_schema(self) -> None:
        with contextlib.closing(self._conn()) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS groups (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    parent_id TEXT REFERENCES groups(id),
                    description TEXT DEFAULT '',
                    environment TEXT DEFAULT '',
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS credentials (
                    id TEXT PRIMARY KEY,
                    label TEXT NOT NULL UNIQUE,
                    username TEXT NOT NULL,
                    secret_type TEXT NOT NULL,
                    encrypted_payload TEXT NOT NULL,
                    key_id TEXT NOT NULL,
                    metadata_json TEXT DEFAULT '{}',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS systems (
                    id TEXT PRIMARY KEY,
                    group_id TEXT NOT NULL REFERENCES groups(id),
                    display_name TEXT NOT NULL,
                    hostname TEXT NOT NULL,
                    aliases_json TEXT DEFAULT '[]',
                    os_type TEXT DEFAULT '',
                    tags_json TEXT DEFAULT '[]',
                    notes TEXT DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS endpoints (
                    id TEXT PRIMARY KEY,
                    system_id TEXT NOT NULL REFERENCES systems(id) ON DELETE CASCADE,
                    display_name TEXT NOT NULL,
                    protocol TEXT NOT NULL,
                    address TEXT NOT NULL,
                    port INTEGER NOT NULL,
                    database_name TEXT DEFAULT '',
                    default_path TEXT DEFAULT '',
                    credential_id TEXT REFERENCES credentials(id),
                    enabled INTEGER NOT NULL DEFAULT 1,
                    last_check_status TEXT DEFAULT 'UNCHECKED',
                    last_check_at REAL DEFAULT 0,
                    last_check_detail TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS connection_checks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    endpoint_id TEXT NOT NULL REFERENCES endpoints(id) ON DELETE CASCADE,
                    checked_at REAL NOT NULL,
                    status TEXT NOT NULL,
                    detail TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS scoped_grants (
                    id TEXT PRIMARY KEY,
                    capability TEXT NOT NULL,
                    group_ids_json TEXT NOT NULL DEFAULT '[]',
                    endpoint_ids_json TEXT NOT NULL DEFAULT '[]',
                    allowed_databases_json TEXT NOT NULL DEFAULT '[]',
                    allowed_operations_json TEXT NOT NULL DEFAULT '[]',
                    reason TEXT DEFAULT '',
                    granted_by TEXT DEFAULT 'owner',
                    created_at REAL NOT NULL,
                    expires_at REAL,
                    revoked_at REAL
                );
                """
            )
            conn.commit()

    # ---------------- Groups ----------------
    def list_groups(self) -> list[dict[str, Any]]:
        with contextlib.closing(self._conn()) as conn:
            rows = conn.execute("SELECT * FROM groups ORDER BY name").fetchall()
        return [dict(r) for r in rows]

    def upsert_group(self, name: str, *, gid: str | None = None, parent_id: str | None = None, description: str = "", environment: str = "") -> dict[str, Any]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Group name is required")
        now = time.time()
        with contextlib.closing(self._conn()) as conn:
            if parent_id:
                p_row = conn.execute("SELECT id FROM groups WHERE id=?", (parent_id,)).fetchone()
                if not p_row:
                    raise ValueError(f"Parent group {parent_id} not found")
            if gid:
                cur_row = conn.execute("SELECT id FROM groups WHERE id=?", (gid,)).fetchone()
                if not cur_row:
                    raise ValueError(f"Group {gid} not found")
                conn.execute(
                    "UPDATE groups SET name=?, parent_id=?, description=?, environment=? WHERE id=?",
                    (clean_name, parent_id, description, environment, gid),
                )
            else:
                existing = conn.execute("SELECT id FROM groups WHERE name=?", (clean_name,)).fetchone()
                if existing:
                    gid = existing["id"]
                else:
                    gid = _slug("grp")
                    conn.execute(
                        "INSERT INTO groups (id, name, parent_id, description, environment, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (gid, clean_name, parent_id, description, environment, now),
                    )
            conn.commit()
            row = conn.execute("SELECT * FROM groups WHERE id=?", (gid,)).fetchone()
        return dict(row)

    def delete_group(self, gid: str) -> tuple[bool, str]:
        with contextlib.closing(self._conn()) as conn:
            ref_sys = conn.execute("SELECT COUNT(*) FROM systems WHERE group_id=?", (gid,)).fetchone()[0]
            ref_child = conn.execute("SELECT COUNT(*) FROM groups WHERE parent_id=?", (gid,)).fetchone()[0]
            if ref_sys or ref_child:
                return False, f"GROUP_IN_USE: {ref_sys} systems, {ref_child} child groups reference {gid}"
            conn.execute("DELETE FROM groups WHERE id=?", (gid,))
            conn.commit()
        return True, "deleted"

    # ---------------- Credentials (Fernet encrypted, never returned plaintext) ----------------
    def list_credentials(self) -> list[dict[str, Any]]:
        with contextlib.closing(self._conn()) as conn:
            rows = conn.execute(
                "SELECT id, label, username, secret_type, key_id, metadata_json, created_at, updated_at FROM credentials ORDER BY label"
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
            d["secret_masked"] = "********"
            d["masked_preview"] = "********"
            out.append(d)
        return out

    def create_or_update_credential(
        self,
        *,
        cid: str | None = None,
        label: str,
        username: str,
        secret_type: str,
        secret_value: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if secret_type not in SECRET_TYPES:
            raise ValueError(f"Unsupported secret_type {secret_type!r}; expected {SECRET_TYPES}")
        now = time.time()
        with contextlib.closing(self._conn()) as conn:
            existing_rows = conn.execute(
                "SELECT key_id, encrypted_payload FROM credentials WHERE encrypted_payload IS NOT NULL AND encrypted_payload != ''"
            ).fetchall()
            has_existing = len(existing_rows) > 0
            expected_key_ids = {r["key_id"] for r in existing_rows if r["key_id"]}
            sample_ct = existing_rows[0]["encrypted_payload"] if existing_rows else None
            if cid:
                row = conn.execute("SELECT * FROM credentials WHERE id=?", (cid,)).fetchone()
                if not row:
                    raise ValueError(f"Credential {cid} not found")
                if secret_value:
                    enc, key_id = encrypt_secret(
                        secret_value,
                        self.key_file,
                        has_existing_secrets=has_existing,
                        expected_key_ids=expected_key_ids,
                        sample_ciphertext=sample_ct,
                    )
                else:
                    enc, key_id = row["encrypted_payload"], row["key_id"]
                conn.execute(
                    "UPDATE credentials SET label=?, username=?, secret_type=?, encrypted_payload=?, key_id=?, metadata_json=?, updated_at=? WHERE id=?",
                    (label, username, secret_type, enc, key_id, json.dumps(metadata or {}), now, cid),
                )
            else:
                if not secret_value:
                    raise ValueError("secret_value is required when creating a credential")
                enc, key_id = encrypt_secret(
                    secret_value,
                    self.key_file,
                    has_existing_secrets=has_existing,
                    expected_key_ids=expected_key_ids,
                    sample_ciphertext=sample_ct,
                )
                cid = _slug("cred")
                conn.execute(
                    "INSERT INTO credentials (id, label, username, secret_type, encrypted_payload, key_id, metadata_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (cid, label, username, secret_type, enc, key_id, json.dumps(metadata or {}), now, now),
                )
            conn.commit()
            res = conn.execute(
                "SELECT id, label, username, secret_type, key_id, metadata_json, created_at, updated_at FROM credentials WHERE id=?",
                (cid,),
            ).fetchone()
        d = dict(res)
        d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
        d["secret_masked"] = "********"
        d["masked_preview"] = "********"
        return d

    def delete_credential(self, cid: str) -> tuple[bool, str]:
        with contextlib.closing(self._conn()) as conn:
            cnt = conn.execute("SELECT COUNT(*) FROM endpoints WHERE credential_id=?", (cid,)).fetchone()[0]
            if cnt:
                return False, f"CREDENTIAL_IN_USE: {cnt} endpoints reference {cid}"
            conn.execute("DELETE FROM credentials WHERE id=?", (cid,))
            conn.commit()
        return True, "deleted"

    def rotate_encryption_key(self) -> dict[str, str | int]:
        snapshot: list[tuple[str, str, str, float]] = []

        def _reencrypt_all(reencrypt_fn: Any) -> int:
            with contextlib.closing(self._conn()) as conn:
                rows = conn.execute("SELECT id, encrypted_payload, key_id, updated_at FROM credentials").fetchall()
                snapshot.clear()
                for r in rows:
                    snapshot.append((r["id"], r["encrypted_payload"], r["key_id"], float(r["updated_at"])))
                # Compute all new ciphertexts before committing so partial failures leave DB untouched
                updates: list[tuple[str, float, str]] = []
                now = time.time()
                for r in rows:
                    new_ct = reencrypt_fn(r["encrypted_payload"])
                    updates.append((new_ct, now, r["id"]))
                for new_ct, ts, cid in updates:
                    conn.execute("UPDATE credentials SET encrypted_payload=?, updated_at=? WHERE id=?", (new_ct, ts, cid))
                conn.commit()
                return len(rows)

        def _rollback_all() -> None:
            if not snapshot:
                return
            with contextlib.closing(self._conn()) as conn:
                for cid, old_ct, old_kid, old_ts in snapshot:
                    conn.execute(
                        "UPDATE credentials SET encrypted_payload=?, key_id=?, updated_at=? WHERE id=?",
                        (old_ct, old_kid, old_ts, cid),
                    )
                conn.commit()

        info = rotate_key(_reencrypt_all, self.key_file, rollback_callback=_rollback_all)
        with contextlib.closing(self._conn()) as conn:
            conn.execute("UPDATE credentials SET key_id=?", (info["new_key_id"],))
            conn.commit()
        return info

    def _decrypt_credential(self, cid: str) -> tuple[str, str, str]:
        """Decrypt secret ONLY in memory at connector execution time."""
        with contextlib.closing(self._conn()) as conn:
            row = conn.execute("SELECT username, secret_type, encrypted_payload FROM credentials WHERE id=?", (cid,)).fetchone()
        if not row:
            raise ValueError(f"Credential {cid} not found")
        secret = decrypt_secret(row["encrypted_payload"], self.key_file)
        return row["username"], row["secret_type"], secret

    # ---------------- Systems & Endpoints ----------------
    def list_systems(self, *, search: str = "", group_id: str = "", enabled_only: bool = False) -> list[dict[str, Any]]:
        with contextlib.closing(self._conn()) as conn:
            rows = conn.execute(
                "SELECT s.*, g.name AS group_name FROM systems s JOIN groups g ON s.group_id = g.id ORDER BY g.name, s.display_name"
            ).fetchall()
            ep_rows = conn.execute(
                "SELECT e.*, c.label AS credential_label, c.username AS credential_username FROM endpoints e LEFT JOIN credentials c ON e.credential_id = c.id ORDER BY e.display_name"
            ).fetchall()

        eps_by_sys: dict[str, list[dict[str, Any]]] = {}
        for er in ep_rows:
            ed = dict(er)
            ed["enabled"] = bool(ed["enabled"])
            eps_by_sys.setdefault(ed["system_id"], []).append(ed)

        q = search.strip().lower()
        out = []
        for r in rows:
            d = dict(r)
            d["aliases"] = json.loads(d.pop("aliases_json") or "[]")
            d["tags"] = json.loads(d.pop("tags_json") or "[]")
            d["enabled"] = bool(d["enabled"])
            if group_id and d["group_id"] != group_id:
                continue
            if enabled_only and not d["enabled"]:
                continue
            if q:
                hay = " ".join([d["display_name"], d["hostname"], d["group_name"], *d["aliases"], *d["tags"]]).lower()
                if q not in hay:
                    continue
            d["endpoints"] = [e for e in eps_by_sys.get(d["id"], []) if not enabled_only or e["enabled"]]
            out.append(d)
        return out

    def create_or_update_system(
        self,
        *,
        sid: str | None = None,
        group_id: str,
        display_name: str,
        hostname: str,
        aliases: list[str] | None = None,
        os_type: str | None = "",
        tags: list[str] | None = None,
        notes: str | None = "",
        enabled: bool | None = True,
    ) -> dict[str, Any]:
        if not display_name.strip() or not hostname.strip():
            raise ValueError("display_name and hostname are required")
        now = time.time()
        with contextlib.closing(self._conn()) as conn:
            if not conn.execute("SELECT id FROM groups WHERE id=?", (group_id,)).fetchone():
                raise ValueError(f"Group {group_id} not found")
            if sid:
                existing = conn.execute("SELECT * FROM systems WHERE id=?", (sid,)).fetchone()
                if not existing:
                    raise ValueError(f"System {sid} not found")
                eff_aliases = json.dumps(aliases) if aliases is not None else existing["aliases_json"]
                eff_os = os_type if os_type is not None else existing["os_type"]
                eff_tags = json.dumps(tags) if tags is not None else existing["tags_json"]
                eff_notes = notes if notes is not None else existing["notes"]
                eff_enabled = int(enabled) if enabled is not None else int(existing["enabled"])
                conn.execute(
                    "UPDATE systems SET group_id=?, display_name=?, hostname=?, aliases_json=?, os_type=?, tags_json=?, notes=?, enabled=? WHERE id=?",
                    (group_id, display_name.strip(), hostname.strip(), eff_aliases, eff_os, eff_tags, eff_notes, eff_enabled, sid),
                )
            else:
                sid = _slug("sys")
                eff_enabled = 1 if enabled is None else int(enabled)
                conn.execute(
                    "INSERT INTO systems (id, group_id, display_name, hostname, aliases_json, os_type, tags_json, notes, enabled, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (sid, group_id, display_name.strip(), hostname.strip(), json.dumps(aliases or []), os_type or "", json.dumps(tags or []), notes or "", eff_enabled, now),
                )
            conn.commit()
        return [s for s in self.list_systems() if s["id"] == sid][0]

    def delete_system(self, sid: str) -> tuple[bool, str]:
        with contextlib.closing(self._conn()) as conn:
            conn.execute("DELETE FROM systems WHERE id=?", (sid,))
            conn.commit()
        return True, "deleted"

    def create_or_update_endpoint(
        self,
        *,
        eid: str | None = None,
        system_id: str,
        display_name: str,
        protocol: str,
        address: str,
        port: int,
        database_name: str | None = "",
        default_path: str | None = "",
        credential_id: str | None = None,
        preserve_credential: bool = False,
        enabled: bool | None = True,
    ) -> dict[str, Any]:
        if protocol not in SUPPORTED_PROTOCOLS:
            raise ValueError(f"Unsupported protocol {protocol!r}; supported: {SUPPORTED_PROTOCOLS}")
        if not display_name.strip() or not address.strip():
            raise ValueError("display_name and address are required")
        port_i = int(port)
        if not (1 <= port_i <= 65535):
            raise ValueError(f"Invalid port {port_i}; expected 1..65535")
        with contextlib.closing(self._conn()) as conn:
            if not conn.execute("SELECT id FROM systems WHERE id=?", (system_id,)).fetchone():
                raise ValueError(f"System {system_id} not found")
            if credential_id and not conn.execute("SELECT id FROM credentials WHERE id=?", (credential_id,)).fetchone():
                raise ValueError(f"Credential {credential_id} not found")
            if eid:
                existing = conn.execute("SELECT * FROM endpoints WHERE id=?", (eid,)).fetchone()
                if not existing:
                    raise ValueError(f"Endpoint {eid} not found")
                if existing["system_id"] != system_id:
                    raise ValueError("Cannot reassign endpoint to another system")
                eff_db = database_name if database_name is not None else existing["database_name"]
                eff_path = default_path if default_path is not None else existing["default_path"]
                eff_cred = existing["credential_id"] if preserve_credential else (credential_id or None)
                eff_enabled = int(enabled) if enabled is not None else int(existing["enabled"])
                conn.execute(
                    "UPDATE endpoints SET system_id=?, display_name=?, protocol=?, address=?, port=?, database_name=?, default_path=?, credential_id=?, enabled=? WHERE id=?",
                    (system_id, display_name.strip(), protocol, address.strip(), port_i, eff_db, eff_path, eff_cred, eff_enabled, eid),
                )
            else:
                eid = _slug("ep")
                eff_enabled = 1 if enabled is None else int(enabled)
                conn.execute(
                    "INSERT INTO endpoints (id, system_id, display_name, protocol, address, port, database_name, default_path, credential_id, enabled) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (eid, system_id, display_name.strip(), protocol, address.strip(), port_i, database_name or "", default_path or "", credential_id or None, eff_enabled),
                )
            conn.commit()
            row = conn.execute("SELECT * FROM endpoints WHERE id=?", (eid,)).fetchone()
        d = dict(row)
        d["enabled"] = bool(d["enabled"])
        return d

    def get_endpoint(self, eid: str) -> dict[str, Any] | None:
        with contextlib.closing(self._conn()) as conn:
            row = conn.execute(
                "SELECT e.*, c.label AS credential_label, c.username AS credential_username "
                "FROM endpoints e LEFT JOIN credentials c ON e.credential_id = c.id WHERE e.id=?",
                (eid,),
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["enabled"] = bool(d["enabled"])
        return d

    def delete_endpoint(self, eid: str) -> tuple[bool, str]:
        with contextlib.closing(self._conn()) as conn:
            conn.execute("DELETE FROM endpoints WHERE id=?", (eid,))
            conn.commit()
        return True, "deleted"

    def resolve_target(self, query: str) -> dict[str, Any]:
        """Resolve a system or endpoint by exact ID, alias, display_name, or hostname; flag duplicates."""
        q = query.strip().lower()
        systems = self.list_systems(enabled_only=True)
        ep_matches: list[dict[str, Any]] = []
        sys_matches: list[dict[str, Any]] = []
        for s in systems:
            for ep in s["endpoints"]:
                if ep["id"].lower() == q or ep["display_name"].lower() == q:
                    ep_matches.append({"system": s["display_name"], "endpoint": ep})
            names = [s["id"].lower(), s["display_name"].lower(), s["hostname"].lower(), *[a.lower() for a in s["aliases"]]]
            if q in names:
                sys_matches.append(s)
        if len(ep_matches) == 1:
            return {"ok": True, "kind": "endpoint", "endpoint": ep_matches[0]["endpoint"]}
        if len(ep_matches) > 1:
            return {"ok": False, "error": "AMBIGUOUS_ENDPOINT", "matches": ep_matches}
        if len(sys_matches) == 1:
            return {"ok": True, "kind": "system", "system": sys_matches[0]}
        if len(sys_matches) > 1:
            return {"ok": False, "error": "AMBIGUOUS_SYSTEM", "matches": [m["display_name"] for m in sys_matches]}
        return {"ok": False, "error": f"TARGET_NOT_FOUND_OR_DISABLED: {query}"}

    # ---------------- Native Connection Checks & Execution ----------------
    def _record_check(self, eid: str, status: str, detail: str) -> dict[str, Any]:
        now = time.time()
        clean_detail = detail[:500]
        with contextlib.closing(self._conn()) as conn:
            conn.execute(
                "UPDATE endpoints SET last_check_status=?, last_check_at=?, last_check_detail=? WHERE id=?",
                (status, now, clean_detail, eid),
            )
            conn.execute(
                "INSERT INTO connection_checks (endpoint_id, checked_at, status, detail) VALUES (?, ?, ?, ?)",
                (eid, now, status, clean_detail),
            )
            conn.commit()
        return {"endpoint_id": eid, "status": status, "checked_at": now, "detail": clean_detail}

    def _get_enabled_endpoint(self, eid: str) -> dict[str, Any]:
        with contextlib.closing(self._conn()) as conn:
            row = conn.execute(
                "SELECT e.*, s.enabled AS sys_enabled FROM endpoints e JOIN systems s ON e.system_id = s.id WHERE e.id=?",
                (eid,),
            ).fetchone()
        if not row:
            raise ValueError(f"Endpoint {eid} not found")
        if not row["enabled"] or not row["sys_enabled"]:
            raise PermissionError(f"ENDPOINT_DISABLED: endpoint {eid} or its system is disabled")
        return dict(row)

    def check_endpoint(self, eid: str, *, allow_disabled: bool = False) -> dict[str, Any]:
        with contextlib.closing(self._conn()) as conn:
            row = conn.execute("SELECT * FROM endpoints WHERE id=?", (eid,)).fetchone()
        if not row:
            raise ValueError(f"Endpoint {eid} not found")
        ep = dict(row)
        if not allow_disabled and not ep["enabled"]:
            return self._record_check(eid, "DISABLED", "Endpoint is disabled")

        proto = ep["protocol"]
        addr = ep["address"]
        port = int(ep["port"])
        try:
            if proto in ("HTTP", "HTTPS"):
                scheme = proto.lower()
                url = f"{scheme}://{addr}:{port}{ep['default_path'] or '/'}"
                req = urllib.request.Request(url, method="GET")
                with urllib.request.urlopen(req, timeout=8) as r:
                    return self._record_check(eid, "ONLINE", f"HTTP {r.status} ({url})")
            if proto == "PostgreSQL":
                import pg8000
                if not ep["credential_id"]:
                    return self._record_check(eid, "AUTH_MISSING", "No credential bound")
                user, _, secret = self._decrypt_credential(ep["credential_id"])
                conn = pg8000.connect(host=addr, port=port, user=user, password=secret, database=ep["database_name"] or "postgres", timeout=8)
                cur = conn.cursor()
                cur.execute("SELECT version()")
                ver = cur.fetchone()[0]
                conn.close()
                return self._record_check(eid, "ONLINE", str(ver)[:120])
            if proto == "SQL Server":
                import pytds
                if not ep["credential_id"]:
                    return self._record_check(eid, "AUTH_MISSING", "No credential bound")
                user, _, secret = self._decrypt_credential(ep["credential_id"])
                with pytds.connect(server=addr, port=port, user=user, password=secret, database=ep["database_name"] or "master", timeout=8) as conn:
                    with conn.cursor() as cur:
                        cur.execute("SELECT LEFT(@@VERSION, 100)")
                        ver = cur.fetchone()[0]
                return self._record_check(eid, "ONLINE", str(ver).strip())
            if proto == "SSH":
                if not ep["credential_id"]:
                    return self._record_check(eid, "AUTH_MISSING", "No credential bound")
                known_hosts = Path(os.environ.get("AIOPS_SSH_KNOWN_HOSTS", str(self.key_file.parent / "ssh_known_hosts")))
                if not known_hosts.is_file():
                    return self._record_check(eid, "HOST_KEY_VERIFICATION_FAILED", f"Pinned SSH known_hosts missing at {known_hosts}")
                with socket.create_connection((addr, port), timeout=5):
                    pass
                res = self._run_ssh_command(ep, "uname -a", timeout_s=10, known_hosts=known_hosts)
                if res.get("ok"):
                    return self._record_check(eid, "ONLINE", res.get("stdout", "").strip()[:120])
                err = str(res.get("error") or res.get("stdout") or "").strip()
                low_err = err.lower()
                if "host key verification failed" in low_err:
                    st = "HOST_KEY_VERIFICATION_FAILED"
                elif "permission denied" in low_err or "auth" in low_err:
                    st = "AUTH_FAILED"
                else:
                    st = "UNREACHABLE"
                return self._record_check(eid, st, err[:200])
            return self._record_check(eid, "UNSUPPORTED", f"No native adapter for {proto}")
        except urllib.error.HTTPError as exc:
            return self._record_check(eid, "ONLINE" if exc.code < 500 else "HTTP_ERROR", f"HTTP {exc.code}")
        except Exception as exc:
            msg = str(exc)
            low = msg.lower()
            if any(k in low for k in ("password", "login failed", "authentication", "28p01", "18456")):
                return self._record_check(eid, "AUTH_FAILED", msg[:200])
            return self._record_check(eid, "UNREACHABLE", f"{type(exc).__name__}: {msg[:180]}")

    def _load_sql_pilot_policy(self) -> dict[str, Any]:
        policy_path = Path(os.environ.get("AIOPS_SQL_PILOT_POLICY", "/data/aiops-qwen4/config/sql_pilot_policy.json"))
        if policy_path.is_file():
            try:
                data = json.loads(policy_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        # Fail-closed when policy file is missing or malformed
        return {
            "allowed_environments": [],
            "allowed_endpoints": [],
            "allowed_databases": {},
            "deny_environments": ["Production", "PROD"],
        }

    def get_endpoint_policy(self, eid: str) -> dict[str, Any]:
        with contextlib.closing(self._conn()) as conn:
            row = conn.execute(
                "SELECT e.*, s.display_name AS system_name, s.enabled AS system_enabled, g.name AS group_name, g.environment AS group_env "
                "FROM endpoints e JOIN systems s ON e.system_id = s.id JOIN groups g ON s.group_id = g.id WHERE e.id=?",
                (eid,),
            ).fetchone()
        if not row:
            return {"exists": False, "enabled": False, "read_allowed": False, "write_allowed": False, "allowed_databases": [], "reason": f"Endpoint {eid} not found"}
        ep = dict(row)
        enabled = bool(ep["enabled"]) and bool(ep["system_enabled"])
        proto = ep["protocol"]
        if proto not in ("SQL Server", "PostgreSQL"):
            return {
                **ep,
                "exists": True,
                "enabled": enabled,
                "read_allowed": enabled and proto in ("SSH", "HTTP", "HTTPS"),
                "write_allowed": False,
                "allowed_databases": [],
                "reason": (
                    f"Read-only allowed for enabled {proto} endpoint; writes require explicit approval"
                    if (enabled and proto in ("SSH", "HTTP", "HTTPS"))
                    else f"Protocol {proto} disabled or unsupported for auto-read"
                ),
            }
        policy = self._load_sql_pilot_policy()
        env_norm = str(ep.get("group_env") or "").strip().upper()
        deny_envs = {str(x).strip().upper() for x in (policy.get("deny_environments") or ["PRODUCTION", "PROD"])}
        allow_envs = {str(x).strip().upper() for x in (policy.get("allowed_environments") or [])}
        allow_eps = {str(x).strip() for x in (policy.get("allowed_endpoints") or [])}
        if env_norm in deny_envs:
            return {**ep, "exists": True, "enabled": enabled, "read_allowed": False, "write_allowed": False, "allowed_databases": [], "reason": f"Environment {ep.get('group_env')} is denied"}
        # Explicit AND: endpoint enabled, in allowed_endpoints, in allowed_environments, non-empty allowed_databases, and default_db in allowed_databases
        base_policy_ok = enabled and (eid in allow_eps) and (env_norm in allow_envs)
        default_db = str(ep.get("database_name") or ("master" if proto == "SQL Server" else "postgres")).strip()
        db_map = policy.get("allowed_databases") if isinstance(policy.get("allowed_databases"), dict) else {}
        raw_allowed = db_map.get(eid)
        allowed_dbs = [str(d).strip() for d in raw_allowed if str(d).strip()] if isinstance(raw_allowed, list) else []
        allowed_norm = {d.strip("[]\"` ").lower() for d in allowed_dbs}
        default_db_allowed = bool(default_db) and (default_db.strip("[]\"` ").lower() in allowed_norm)
        in_policy = base_policy_ok and bool(allowed_dbs) and default_db_allowed
        if not base_policy_ok:
            reason = "Endpoint/environment not in explicit SQL pilot policy"
        elif not allowed_dbs:
            reason = f"No allowed_databases configured for endpoint {eid} (fail-closed)"
        elif not default_db_allowed:
            reason = f"Config drift: endpoint default database '{default_db}' is not in allowed_databases={allowed_dbs}"
        else:
            reason = "Allowed by explicit SQL pilot policy"
        return {
            **ep,
            "exists": True,
            "enabled": enabled,
            "read_allowed": in_policy,
            "write_allowed": in_policy,
            "allowed_databases": allowed_dbs,
            "reason": reason,
        }

    def inspect_sql_target(self, eid: str, sql: str) -> dict[str, Any]:
        pol = self.get_endpoint_policy(eid)
        if not pol.get("exists"):
            return {
                "ok": False,
                "endpoint_id": eid,
                "endpoint_name": "unknown",
                "database": "unknown",
                "protocol": "unknown",
                "enabled": False,
                "read_allowed": False,
                "operation_category": "UNSAFE_OR_UNKNOWN",
                "reason": pol.get("reason", "Endpoint not found"),
                "risk": "Target endpoint does not exist.",
            }
        proto = pol["protocol"]
        if proto in ("SQL Server", "PostgreSQL"):
            scope = verify_sql_database_scope(sql, proto, allowed_databases=pol.get("allowed_databases"))
            cls = classify_sql_statement(sql, proto, allowed_databases=pol.get("allowed_databases"))
            if not scope.get("ok"):
                cls = {
                    **cls,
                    "is_safe_read": False,
                    "reason": scope.get("reason") or cls.get("reason"),
                    "risk": scope.get("risk") or cls.get("risk"),
                }
        else:
            return {
                "ok": True,
                "is_sql_endpoint": False,
                "endpoint_id": eid,
                "endpoint_name": pol.get("display_name") or pol.get("system_name") or eid,
                "system_name": pol.get("system_name") or "",
                "database": pol.get("database_name") or "",
                "protocol": proto,
                "allowed_databases": list(pol.get("allowed_databases") or []),
                "db_scope_ok": False,
                "enabled": bool(pol.get("enabled")),
                "read_allowed": bool(pol.get("read_allowed")),
                "is_safe_read": False,
                "operation_category": "NON_SQL_COMMAND",
                "reason": None,
                "risk": f"Non-SQL {proto} endpoint command; governed by native bash/{proto} permission.",
            }
        return {
            "ok": True,
            "is_sql_endpoint": True,
            "endpoint_id": eid,
            "endpoint_name": pol.get("display_name") or pol.get("system_name") or eid,
            "system_name": pol.get("system_name") or "",
            "database": pol.get("database_name") or ("master" if proto == "SQL Server" else "postgres"),
            "protocol": proto,
            "allowed_databases": list(pol.get("allowed_databases") or []),
            "db_scope_ok": bool(scope.get("ok")),
            "enabled": bool(pol.get("enabled")),
            "read_allowed": bool(pol.get("read_allowed")),
            "is_safe_read": bool(cls.get("is_safe_read")),
            "operation_category": cls.get("operation_category"),
            "reason": cls.get("reason"),
            "risk": cls.get("risk"),
        }

    def exec_db_read(
        self,
        eid: str,
        sql: str,
        *,
        timeout_s: int = 60,
        plan_mode: str = "none",
        stats_io_time: bool = False,
    ) -> dict[str, Any]:
        """Execute a strictly AST-verified single read-only SQL query on an enabled pilot/lab endpoint."""
        pol = self.get_endpoint_policy(eid)
        if not pol.get("exists") or not pol.get("enabled"):
            return {"ok": False, "status": "BLOCKED", "error_code": "ENDPOINT_NOT_FOUND_OR_DISABLED", "error": pol.get("reason", "Endpoint disabled or missing")}
        if not pol.get("read_allowed"):
            return {"ok": False, "status": "BLOCKED", "error_code": "READ_NOT_ALLOWED_ON_ENDPOINT", "error": pol.get("reason", "Endpoint not in read_allow policy")}
        proto = pol["protocol"]
        scope = verify_sql_database_scope(sql, proto, allowed_databases=pol.get("allowed_databases"))
        if not scope.get("ok"):
            return {
                "ok": False,
                "status": "BLOCKED",
                "error_code": scope.get("error_code") or "CROSS_DATABASE_BLOCKED",
                "reason": scope.get("reason"),
                "risk": scope.get("risk"),
                "error": f"Blocked in db_read ({scope.get('error_code')}): {scope.get('reason')}",
            }
        cls = classify_sql_statement(sql, proto, allowed_databases=pol.get("allowed_databases"))
        if not cls.get("is_safe_read"):
            return {
                "ok": False,
                "status": "BLOCKED",
                "error_code": "UNSAFE_OR_WRITE_SQL_BLOCKED",
                "operation_category": cls.get("operation_category"),
                "reason": cls.get("reason"),
                "risk": cls.get("risk"),
                "error": f"Blocked in db_read ({cls.get('operation_category')}): {cls.get('reason')}. Use db_write (requires Owner approval).",
            }
        res = self.exec_on_endpoint(
            eid,
            sql,
            timeout_s=timeout_s,
            allow_write=False,
            plan_mode=plan_mode,
            stats_io_time=stats_io_time,
        )
        res["ast_read_verified"] = True
        res["operation_category"] = cls.get("operation_category")
        return res

    def create_scoped_grant(
        self,
        *,
        capability: str,
        group_ids: list[str] | None = None,
        endpoint_ids: list[str] | None = None,
        allowed_databases: list[str] | None = None,
        allowed_operations: list[str] | None = None,
        reason: str = "",
        granted_by: str = "owner",
        expires_at: float | None = None,
        ttl_seconds: float | None = None,
    ) -> dict[str, Any]:
        cap = (capability or "").strip()
        if not cap:
            raise ValueError("capability is required")
        gids = [str(g).strip() for g in (group_ids or []) if str(g).strip()]
        eids = [str(e).strip() for e in (endpoint_ids or []) if str(e).strip()]
        if not gids and not eids:
            raise ValueError("At least one group_id or endpoint_id is required; wildcard global grants are forbidden")
        if "*" in gids or "*" in eids:
            raise ValueError("Wildcard '*' is forbidden in group_ids or endpoint_ids")
        dbs = [str(d).strip() for d in (allowed_databases or []) if str(d).strip()]
        ops = [str(o).strip().upper() for o in (allowed_operations or []) if str(o).strip()]
        if cap == "db_write" and not ops:
            ops = ["WRITE_DML"]
        now = time.time()
        eff_exp = float(expires_at) if expires_at is not None else ((now + float(ttl_seconds)) if ttl_seconds is not None else None)
        gid = f"grant_{uuid.uuid4().hex[:10]}"
        with contextlib.closing(self._conn()) as conn:
            conn.execute(
                """
                INSERT INTO scoped_grants(
                    id, capability, group_ids_json, endpoint_ids_json,
                    allowed_databases_json, allowed_operations_json,
                    reason, granted_by, created_at, expires_at, revoked_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    gid,
                    cap,
                    json.dumps(gids, ensure_ascii=False),
                    json.dumps(eids, ensure_ascii=False),
                    json.dumps(dbs, ensure_ascii=False),
                    json.dumps(ops, ensure_ascii=False),
                    (reason or "").strip(),
                    (granted_by or "owner").strip(),
                    now,
                    eff_exp,
                ),
            )
            conn.commit()
        return {
            "ok": True,
            "id": gid,
            "capability": cap,
            "group_ids": gids,
            "endpoint_ids": eids,
            "allowed_databases": dbs,
            "allowed_operations": ops,
            "reason": (reason or "").strip(),
            "granted_by": (granted_by or "owner").strip(),
            "created_at": now,
            "expires_at": eff_exp,
            "revoked_at": None,
            "is_active": (eff_exp is None or eff_exp > now),
        }

    def list_scoped_grants(self, *, active_only: bool = False) -> list[dict[str, Any]]:
        now = time.time()
        with contextlib.closing(self._conn()) as conn:
            rows = conn.execute("SELECT * FROM scoped_grants ORDER BY created_at DESC").fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            exp = r["expires_at"]
            rev = r["revoked_at"]
            is_active = (rev is None) and (exp is None or float(exp) > now)
            if active_only and not is_active:
                continue
            out.append({
                "id": r["id"],
                "capability": r["capability"],
                "group_ids": json.loads(r["group_ids_json"] or "[]"),
                "endpoint_ids": json.loads(r["endpoint_ids_json"] or "[]"),
                "allowed_databases": json.loads(r["allowed_databases_json"] or "[]"),
                "allowed_operations": json.loads(r["allowed_operations_json"] or "[]"),
                "reason": r["reason"] or "",
                "granted_by": r["granted_by"] or "owner",
                "created_at": r["created_at"],
                "expires_at": exp,
                "revoked_at": rev,
                "is_active": is_active,
            })
        return out

    def revoke_scoped_grant(self, grant_id: str) -> dict[str, Any]:
        gid = (grant_id or "").strip()
        if not gid:
            return {"ok": False, "error_code": "MISSING_GRANT_ID", "error": "grant_id is required"}
        now = time.time()
        with contextlib.closing(self._conn()) as conn:
            row = conn.execute("SELECT id, revoked_at FROM scoped_grants WHERE id = ?", (gid,)).fetchone()
            if not row:
                return {"ok": False, "error_code": "GRANT_NOT_FOUND", "error": f"Grant '{gid}' not found"}
            if row["revoked_at"] is None:
                conn.execute("UPDATE scoped_grants SET revoked_at = ? WHERE id = ?", (now, gid))
                conn.commit()
        return {"ok": True, "id": gid, "revoked_at": row["revoked_at"] if row["revoked_at"] is not None else now}

    def check_scoped_grant(
        self,
        capability: str,
        *,
        endpoint_id: str = "",
        database: str = "",
        operation: str = "",
        grant_id: str | None = None,
        now: float | None = None,
    ) -> dict[str, Any]:
        cap = (capability or "").strip()
        eid = (endpoint_id or "").strip()
        db = (database or "").strip()
        op = (operation or "").strip().upper()
        now_ts = float(now if now is not None else time.time())

        pol: dict[str, Any] = {}
        endpoint_group_ids: set[str] = set()
        if eid:
            pol = self.get_endpoint_policy(eid)
            if not pol.get("exists") or not pol.get("enabled"):
                return {"allowed": False, "error_code": "ENDPOINT_NOT_FOUND_OR_DISABLED", "reason": pol.get("reason", "Endpoint disabled or missing")}
            if cap == "db_write" and not pol.get("write_allowed"):
                return {"allowed": False, "error_code": "WRITE_NOT_ALLOWED_ON_ENDPOINT", "reason": pol.get("reason", "Endpoint/environment not in SQL pilot policy")}
            with contextlib.closing(self._conn()) as conn:
                row = conn.execute(
                    "SELECT s.group_id FROM endpoints e JOIN systems s ON e.system_id = s.id WHERE e.id = ?",
                    (eid,),
                ).fetchone()
                cur_gid = row["group_id"] if row else None
                while cur_gid:
                    endpoint_group_ids.add(cur_gid)
                    prow = conn.execute("SELECT parent_id FROM groups WHERE id = ?", (cur_gid,)).fetchone()
                    cur_gid = prow["parent_id"] if prow and prow["parent_id"] not in endpoint_group_ids else None

        grants = [g for g in self.list_scoped_grants(active_only=False) if g["capability"] == cap]
        if grant_id:
            grants = [g for g in grants if g["id"] == grant_id]

        saw_revoked = False
        saw_expired = False
        saw_db_mismatch = False
        saw_op_mismatch = False
        for g in grants:
            target_match = (eid and eid in g["endpoint_ids"]) or bool(endpoint_group_ids & set(g["group_ids"]))
            if not target_match:
                continue
            if g["revoked_at"] is not None:
                saw_revoked = True
                continue
            if g["expires_at"] is not None and float(g["expires_at"]) <= now_ts:
                saw_expired = True
                continue
            if op and g["allowed_operations"] and op not in {o.upper() for o in g["allowed_operations"]}:
                saw_op_mismatch = True
                continue
            if db and g["allowed_databases"]:
                if db.lower() not in {d.lower() for d in g["allowed_databases"]}:
                    saw_db_mismatch = True
                    continue
            if db and pol.get("allowed_databases"):
                if db.lower() not in {str(d).lower() for d in pol["allowed_databases"]}:
                    saw_db_mismatch = True
                    continue
            return {"allowed": True, "grant_id": g["id"], "grant": g}

        if saw_op_mismatch:
            return {"allowed": False, "error_code": "GRANT_OPERATION_NOT_ALLOWED", "reason": f"Operation '{op}' is not permitted by active scoped grant"}
        if saw_db_mismatch:
            return {"allowed": False, "error_code": "GRANT_DATABASE_NOT_ALLOWED", "reason": f"Database '{db}' is not in active scoped grant scope"}
        if saw_revoked:
            return {"allowed": False, "error_code": "GRANT_REVOKED", "reason": "Matching scoped grant has been revoked"}
        if saw_expired:
            return {"allowed": False, "error_code": "GRANT_EXPIRED", "reason": "Matching scoped grant has expired"}
        return {"allowed": False, "error_code": "SCOPED_GRANT_REQUIRED", "reason": "No active Owner scoped grant covers this target"}

    def exec_db_write(
        self,
        eid: str,
        sql: str,
        *,
        timeout_s: int = 60,
        plan_mode: str = "none",
        stats_io_time: bool = False,
        require_grant: bool = False,
        grant_id: str | None = None,
    ) -> dict[str, Any]:
        """Execute a SQL statement on an enabled SQL endpoint (enforces policy + optional scoped_grant + called after native ASK)."""
        pol = self.get_endpoint_policy(eid)
        if not pol.get("exists") or not pol.get("enabled"):
            return {"ok": False, "status": "BLOCKED", "error_code": "ENDPOINT_NOT_FOUND_OR_DISABLED", "error": pol.get("reason", "Endpoint disabled or missing")}
        if not pol.get("write_allowed"):
            return {"ok": False, "status": "BLOCKED", "error_code": "WRITE_NOT_ALLOWED_ON_ENDPOINT", "error": pol.get("reason", "Endpoint/environment not in SQL pilot policy")}
        proto = pol["protocol"]
        if proto not in ("SQL Server", "PostgreSQL"):
            return {"ok": False, "status": "BLOCKED", "error_code": "UNSUPPORTED_SQL_PROTOCOL", "error": f"Unsupported SQL protocol: {proto}"}
        cls = classify_sql_statement(sql, proto, allowed_databases=pol.get("allowed_databases"))
        scope = verify_sql_database_scope(sql, proto, allowed_databases=pol.get("allowed_databases"), allow_procedural=True)
        if not scope.get("ok"):
            return {
                "ok": False,
                "status": "BLOCKED",
                "error_code": scope.get("error_code") or "CROSS_DATABASE_BLOCKED",
                "operation_category": cls.get("operation_category"),
                "reason": scope.get("reason"),
                "risk": scope.get("risk"),
                "error": f"Blocked in db_write ({scope.get('error_code')}): {scope.get('reason')}",
            }
        matched_grant_id: str | None = None
        if require_grant or grant_id or os.environ.get("AIOPS_ENFORCE_SCOPED_GRANT", "").strip() == "1":
            ref_dbs = list(scope.get("referenced_databases") or [])
            if not ref_dbs and pol.get("allowed_databases"):
                ref_dbs = [str(pol["allowed_databases"][0])]
            op_cat = str(cls.get("operation_category") or "")
            if not ref_dbs:
                g_res = self.check_scoped_grant("db_write", endpoint_id=eid, database="", operation=op_cat, grant_id=grant_id)
                if not g_res.get("allowed"):
                    return {
                        "ok": False,
                        "status": "BLOCKED",
                        "error_code": g_res.get("error_code") or "SCOPED_GRANT_REQUIRED",
                        "operation_category": op_cat,
                        "reason": g_res.get("reason"),
                        "error": f"Blocked in db_write ({g_res.get('error_code')}): {g_res.get('reason')}",
                    }
                matched_grant_id = g_res.get("grant_id")
            else:
                for db_name in ref_dbs:
                    g_res = self.check_scoped_grant("db_write", endpoint_id=eid, database=db_name, operation=op_cat, grant_id=grant_id)
                    if not g_res.get("allowed"):
                        return {
                            "ok": False,
                            "status": "BLOCKED",
                            "error_code": g_res.get("error_code") or "SCOPED_GRANT_REQUIRED",
                            "operation_category": op_cat,
                            "reason": g_res.get("reason"),
                            "error": f"Blocked in db_write ({g_res.get('error_code')}): {g_res.get('reason')}",
                        }
                    matched_grant_id = g_res.get("grant_id")
        res = self.exec_on_endpoint(
            eid,
            sql,
            timeout_s=timeout_s,
            allow_write=True,
            plan_mode=plan_mode,
            stats_io_time=stats_io_time,
        )
        res["operation_category"] = cls.get("operation_category")
        if matched_grant_id:
            res["grant_id"] = matched_grant_id
        return res

    @staticmethod
    def classify_ssh_readonly_command(command: str) -> dict[str, Any]:
        """Validate that an SSH command is strictly read-only without shell chaining or mutation."""
        import shlex

        cmd = (command or "").strip()
        if not cmd:
            return {"ok": False, "reason": "Empty SSH command"}
        if any(ch in cmd for ch in ("\n", "\r", "\x00")):
            return {"ok": False, "reason": "Multiline or control characters are not allowed in ssh_read"}
        for dangerous in ("`", "$(", "${"):
            if dangerous in cmd:
                return {"ok": False, "reason": f"Command substitution '{dangerous}' is not allowed in ssh_read"}

        # Scan for shell operators outside single/double quotes
        in_sq = False
        in_dq = False
        i = 0
        pipe_positions: list[int] = []
        n = len(cmd)
        while i < n:
            ch = cmd[i]
            if ch == "'" and not in_dq:
                in_sq = not in_sq
            elif ch == '"' and not in_sq:
                in_dq = not in_dq
            elif ch == "\\" and in_dq and i + 1 < n:
                i += 1
            elif not in_sq and not in_dq:
                two = cmd[i:i + 2]
                if two in ("&&", "||"):
                    return {"ok": False, "reason": f"Shell operator '{two}' is not allowed in ssh_read; use bash if mutation/scripting is required"}
                if ch in (";", ">", "<"):
                    return {"ok": False, "reason": f"Shell operator '{ch}' is not allowed in ssh_read; use bash if mutation/scripting is required"}
                if ch == "&":
                    return {"ok": False, "reason": "Background operator '&' is not allowed in ssh_read"}
                if ch == "|":
                    pipe_positions.append(i)
            i += 1
        if in_sq or in_dq:
            return {"ok": False, "reason": "Unclosed quote in ssh_read command"}

        # Positive read-only utility allowlist (all other commands/flags route to bash with ASK)
        pure_read_cmds = {
            "cat", "head", "grep", "egrep", "fgrep", "rg", "wc", "sort", "uniq",
            "cut", "tr", "ls", "ll", "stat", "file", "readlink", "realpath", "which",
            "id", "whoami", "hostname", "uname", "uptime", "date", "timedatectl",
            "df", "du", "free", "lscpu", "lsblk", "lsmod", "lspci", "lsusb",
            "ps", "pgrep", "pidof", "vmstat", "iostat", "mpstat", "sar", "ss", "netstat",
            "route", "arp", "dig", "nslookup", "getent", "journalctl", "dmesg",
            "nvidia-smi", "pwd", "jq", "echo", "printf", "test", "true", "false",
        }
        segments: list[str] = []
        last = 0
        for pos in pipe_positions:
            segments.append(cmd[last:pos].strip())
            last = pos + 1
        segments.append(cmd[last:].strip())
        if any(not seg for seg in segments):
            return {"ok": False, "reason": "Invalid empty pipeline segment in ssh_read"}

        for seg in segments:
            try:
                parts = shlex.split(seg)
            except ValueError as exc:
                return {"ok": False, "reason": f"Unbalanced quotes in ssh_read command: {exc}"}
            if not parts:
                return {"ok": False, "reason": "Empty command segment"}
            base = os.path.basename(parts[0])
            args = parts[1:]
            args_lower = [a.lower() for a in args]
            if base in pure_read_cmds:
                continue
            if base == "tail":
                if any(a in ("-f", "--follow") or a.startswith("--follow=") or (a.startswith("-") and not a.startswith("--") and "f" in a[1:]) for a in args_lower):
                    return {"ok": False, "reason": "tail -f/--follow requires bash"}
                continue
            if base == "sed":
                if not args or any(a.startswith(("-i", "-f", "--file")) or re.search(r"(?:^|[;/])w\s+\S", a) for a in args):
                    return {"ok": False, "reason": "Only non-mutating inline sed expressions are allowed in ssh_read"}
                continue
            if base == "awk":
                if any("system(" in a or "getline" in a or ">" in a for a in args_lower):
                    return {"ok": False, "reason": "awk with external I/O requires bash"}
                continue
            if base == "find":
                if any(a.startswith(("-delete", "-exec", "-ok", "-fprint", "-fls")) for a in args_lower):
                    return {"ok": False, "reason": "find with action flags requires bash"}
                continue
            if base == "nginx" and args in (["-t"], ["-T"], ["-v"], ["-V"]):
                continue
            if base == "haproxy" and any(a in ("-c", "-v", "-vv") for a in args_lower):
                continue
            if base == "curl":
                # Only allow simple GET/HEAD curl with -s/-S/-I/-i/-L/-v/-H/--max-time/--connect-timeout
                allowed_curl_flags = {"-s", "--silent", "-i", "--include", "-l", "--location", "-v", "--verbose", "-h", "--header", "--max-time", "--connect-timeout", "-m", "-k", "--insecure", "-w", "--write-out"}
                bad_curl = False
                skip_next = False
                for a in args_lower:
                    if skip_next:
                        skip_next = False
                        continue
                    if a.startswith("http://") or a.startswith("https://"):
                        continue
                    if a in ("-h", "--header", "--max-time", "--connect-timeout", "-m", "-w", "--write-out"):
                        skip_next = True
                        continue
                    if a in allowed_curl_flags:
                        continue
                    bad_curl = True
                    break
                if not bad_curl:
                    continue
                return {"ok": False, "reason": "Only read-only GET curl is allowed in ssh_read; use bash for approval"}
            if base == "systemctl":
                subcmds = [a for a in args_lower if not a.startswith("-")]
                if subcmds and subcmds[0] in {"status", "is-active", "is-enabled", "is-failed", "show", "list-units", "list-unit-files", "list-timers", "cat"}:
                    continue
                return {"ok": False, "reason": f"systemctl '{subcmds[0] if subcmds else ''}' requires bash"}
            if base == "docker":
                subcmds = [a for a in args_lower if not a.startswith("-")]
                if subcmds and subcmds[0] in {"ps", "images", "stats", "logs", "inspect", "info", "version", "top", "port"}:
                    continue
                return {"ok": False, "reason": f"docker '{subcmds[0] if subcmds else ''}' requires bash"}
            if base == "ip":
                subcmds = [a for a in args_lower if not a.startswith("-")]
                if subcmds and subcmds[0] in {"addr", "address", "route", "link", "neigh"} and (len(subcmds) == 1 or subcmds[1] in {"show", "list"}):
                    continue
                return {"ok": False, "reason": "Only ip show/list is allowed in ssh_read"}
            if base == "top" and ("-b" in args_lower or "-bn1" in args_lower):
                continue
            return {"ok": False, "reason": f"Command '{base}' is not in the ssh_read read-only allowlist; use bash for approval"}

        return {"ok": True, "reason": "Read-only SSH command verified"}

    def exec_ssh_read(self, eid: str, command: str, *, timeout_s: int = 60) -> dict[str, Any]:
        """Execute a verified read-only command on an enabled SSH endpoint."""
        pol = self.get_endpoint_policy(eid)
        if not pol.get("exists") or not pol.get("enabled"):
            return {"ok": False, "status": "BLOCKED", "error_code": "ENDPOINT_NOT_FOUND_OR_DISABLED", "error": pol.get("reason", "Endpoint disabled or missing")}
        if not pol.get("read_allowed"):
            return {"ok": False, "status": "BLOCKED", "error_code": "READ_NOT_ALLOWED_ON_ENDPOINT", "error": pol.get("reason", "Endpoint read not allowed")}
        if pol.get("protocol") != "SSH":
            return {"ok": False, "status": "BLOCKED", "error_code": "UNSUPPORTED_SSH_PROTOCOL", "error": f"Endpoint protocol is {pol.get('protocol')}, expected SSH"}
        check = self.classify_ssh_readonly_command(command)
        if not check.get("ok"):
            return {
                "ok": False,
                "status": "BLOCKED",
                "error_code": "SSH_READONLY_VIOLATION",
                "reason": check.get("reason"),
                "error": f"Blocked in ssh_read: {check.get('reason')}",
            }
        return self.exec_on_endpoint(eid, command, timeout_s=timeout_s, allow_write=False)

    @staticmethod
    def _json_safe_cell(val: Any) -> Any:
        if val is None or isinstance(val, (bool, int, float, str, list, dict)):
            return val
        if isinstance(val, (bytes, bytearray)):
            return "0x" + bytes(val).hex()
        if hasattr(val, "isoformat"):
            return val.isoformat()
        try:
            from decimal import Decimal
            if isinstance(val, Decimal):
                return str(val)
        except Exception:
            pass
        return str(val)

    @staticmethod
    def _extract_pytds_messages(cur: Any) -> list[str]:
        msgs: list[str] = []
        raw_msgs = getattr(cur, "messages", None) or []
        for item in raw_msgs:
            if isinstance(item, (tuple, list)) and len(item) >= 2:
                exc = item[1]
                txt = getattr(exc, "message", None) or str(exc)
            else:
                txt = str(item)
            txt = str(txt).strip()
            if txt:
                msgs.append(txt)
        return msgs

    def exec_on_endpoint(
        self,
        eid: str,
        payload: str,
        *,
        http_method: str = "GET",
        http_path: str = "",
        timeout_s: int = 60,
        allow_write: bool = False,
        plan_mode: str = "none",
        stats_io_time: bool = False,
        max_raw_bytes: int = 10 * 1024 * 1024,
        _bypass_enabled_check: bool = False,
    ) -> dict[str, Any]:
        """Execute a command, SQL, or HTTP call on an enabled endpoint (read-only enforced by default)."""
        if _bypass_enabled_check:
            return {
                "ok": False,
                "status": "BLOCKED",
                "error_code": "BYPASS_FORBIDDEN",
                "error": "Bypassing enabled endpoint check is forbidden.",
            }
        ep = self._get_enabled_endpoint(eid)
        proto = ep["protocol"]
        addr = ep["address"]
        port = int(ep["port"])
        t0 = time.monotonic()

        if proto == "PostgreSQL":
            import pg8000
            user, _, secret = self._decrypt_credential(ep["credential_id"])
            conn = pg8000.connect(host=addr, port=port, user=user, password=secret, database=ep["database_name"] or "postgres", timeout=min(60, timeout_s))
            conn.autocommit = bool(allow_write)
            try:
                cur = conn.cursor()
                if not allow_write:
                    cur.execute("SET TRANSACTION READ ONLY")
                eff_sql = payload
                pmode = (plan_mode or "none").lower()
                if pmode == "estimated":
                    eff_sql = f"EXPLAIN (FORMAT JSON) {payload}"
                elif pmode == "actual":
                    eff_sql = f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {payload}"
                cur.execute(eff_sql)
                rows = cur.fetchall() if cur.description else []
                cols = [d[0] for d in cur.description] if cur.description else []
                all_rows = [[self._json_safe_cell(c) for c in r] for r in rows]
                plan_json = None
                if pmode in ("estimated", "actual") and all_rows and all_rows[0]:
                    plan_json = all_rows[0][0]
                rs_entry = {
                    "index": 0,
                    "columns": cols,
                    "rows": all_rows[:200],
                    "row_count": len(all_rows),
                    "truncated": len(all_rows) > 200,
                }
                info_messages = [str(n) for n in (getattr(conn, "notices", None) or [])]
                raw_path = None
                if len(all_rows) > 200 or plan_json is not None:
                    raw_path = self._save_raw_output(
                        f"pg_{eid}",
                        json.dumps(
                            {"columns": cols, "row_count": len(all_rows), "rows": all_rows, "plan_json": plan_json, "info_messages": info_messages},
                            ensure_ascii=False,
                            indent=2,
                        ),
                        ext="json",
                    )
                pg_out: dict[str, Any] = {
                    "ok": True,
                    "protocol": proto,
                    "read_only_enforced": not allow_write,
                    "ast_read_only_enforced": not allow_write,
                    "engine_read_only_enforced": not allow_write,
                    "plan_mode": pmode,
                    "columns": cols,
                    "rows": all_rows[:200],
                    "row_count": len(all_rows),
                    "truncated": len(all_rows) > 200,
                    "result_set_count": 1 if cols else 0,
                    "info_messages": info_messages,
                    "plan_json": plan_json,
                    "raw_output_path": raw_path,
                    "elapsed_s": round(time.monotonic() - t0, 3),
                }
                return pg_out
            finally:
                if not allow_write:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                conn.close()

        if proto == "SQL Server":
            import pytds
            user, _, secret = self._decrypt_credential(ep["credential_id"])
            pmode = (plan_mode or "none").lower()
            with pytds.connect(server=addr, port=port, user=user, password=secret, database=ep["database_name"] or "master", autocommit=True, timeout=min(60, timeout_s)) as conn:
                with conn.cursor() as cur:
                    info_messages: list[str] = []
                    result_sets_full: list[dict[str, Any]] = []
                    plans_xml: list[dict[str, Any]] = []
                    try:
                        if pmode == "estimated":
                            cur.execute("SET SHOWPLAN_XML ON;")
                        else:
                            if pmode == "actual":
                                cur.execute("SET STATISTICS XML ON;")
                            if stats_io_time:
                                cur.execute("SET STATISTICS IO ON; SET STATISTICS TIME ON;")

                        cur.execute(payload)
                        while True:
                            if cur.description:
                                cols = [d[0] for d in cur.description]
                                col_types = [
                                    str(getattr(d[1], "__name__", d[1])) if len(d) > 1 and d[1] is not None else "unknown"
                                    for d in cur.description
                                ]
                                raw_rows = cur.fetchall()
                                typed_rows = [[self._json_safe_cell(c) for c in r] for r in raw_rows]
                                is_showplan = (
                                    len(cols) == 1
                                    and "XML Showplan" in str(cols[0])
                                    and typed_rows
                                    and isinstance(typed_rows[0][0], str)
                                )
                                if is_showplan:
                                    for row_item in typed_rows:
                                        if isinstance(row_item[0], str) and row_item[0].strip():
                                            plans_xml.append(
                                                {
                                                    "index": len(plans_xml),
                                                    "after_result_set": len(result_sets_full) - 1,
                                                    "xml": row_item[0],
                                                }
                                            )
                                else:
                                    result_sets_full.append(
                                        {
                                            "index": len(result_sets_full),
                                            "columns": cols,
                                            "column_types": col_types,
                                            "rows": typed_rows,
                                            "row_count": len(typed_rows),
                                            "truncated": len(typed_rows) > 200,
                                        }
                                    )
                            if not cur.nextset():
                                break
                        info_messages = self._extract_pytds_messages(cur)
                    finally:
                        with contextlib.suppress(Exception):
                            if pmode == "estimated":
                                cur.execute("SET SHOWPLAN_XML OFF;")
                            else:
                                resets = []
                                if pmode == "actual":
                                    resets.append("SET STATISTICS XML OFF;")
                                if stats_io_time:
                                    resets.append("SET STATISTICS IO OFF; SET STATISTICS TIME OFF;")
                                if resets:
                                    cur.execute(" ".join(resets))

                    plan_entries: list[dict[str, Any]] = []
                    for p_item in plans_xml:
                        p_xml = p_item["xml"]
                        p_path = self._save_raw_output(f"mssql_plan_{eid}_s{p_item['index']}", p_xml, ext="sqlplan")
                        plan_entries.append(
                            {
                                "index": p_item["index"],
                                "after_result_set": p_item["after_result_set"],
                                "bytes": len(p_xml.encode("utf-8")),
                                "path": p_path,
                            }
                        )
                    plan_xml = plans_xml[0]["xml"] if plans_xml else None
                    plan_xml_path = plan_entries[0]["path"] if plan_entries else None

                    result_sets_preview = [
                        {
                            "index": rs["index"],
                            "columns": rs["columns"],
                            "column_types": rs["column_types"],
                            "rows": rs["rows"][:200],
                            "row_count": rs["row_count"],
                            "truncated": rs["truncated"],
                        }
                        for rs in result_sets_full
                    ]
                    first_rs = result_sets_preview[0] if result_sets_preview else {"columns": [], "rows": [], "row_count": 0, "truncated": False}
                    need_raw = (
                        any(rs["truncated"] for rs in result_sets_full)
                        or len(result_sets_full) > 1
                        or bool(plans_xml)
                        or bool(info_messages)
                    )
                    raw_path = None
                    if need_raw:
                        raw_path = self._save_raw_output(
                            f"mssql_{eid}",
                            json.dumps(
                                {
                                    "plan_mode": pmode,
                                    "stats_io_time": bool(stats_io_time),
                                    "result_sets": result_sets_full,
                                    "info_messages": info_messages,
                                    "plans_xml": [
                                        {
                                            "index": p["index"],
                                            "after_result_set": p["after_result_set"],
                                            "path": plan_entries[i]["path"],
                                            "xml": p["xml"],
                                        }
                                        for i, p in enumerate(plans_xml)
                                    ],
                                    "plan_xml": plan_xml,
                                },
                                ensure_ascii=False,
                                indent=2,
                            ),
                            ext="json",
                        )

                    ms_out: dict[str, Any] = {
                        "ok": True,
                        "protocol": proto,
                        "read_only_enforced": False,
                        "ast_read_only_enforced": not allow_write,
                        "engine_read_only_enforced": False,
                        "note": "SQL Server engine-level read-only is not enforced on privileged logins; AST validation (db_read) and native OpenCode ASK gate govern execution.",
                        "plan_mode": pmode,
                        "stats_io_time": bool(stats_io_time),
                        "columns": first_rs["columns"],
                        "rows": first_rs["rows"],
                        "row_count": first_rs["row_count"],
                        "truncated": first_rs["truncated"],
                        "result_set_count": len(result_sets_preview),
                        "info_messages": info_messages,
                        "has_plan_xml": bool(plan_xml),
                        "plan_count": len(plan_entries),
                        "plans": plan_entries,
                        "plan_xml_bytes": len(plan_xml.encode("utf-8")) if plan_xml else 0,
                        "plan_xml_path": plan_xml_path,
                        "plan_xml_preview": (plan_xml[:4000] + "\n...[truncated]...") if (plan_xml and len(plan_xml) > 4000) else plan_xml,
                        "raw_output_path": raw_path,
                        "elapsed_s": round(time.monotonic() - t0, 3),
                    }
                    if len(result_sets_preview) > 1:
                        ms_out["result_sets"] = result_sets_preview
                    return ms_out

        if proto in ("HTTP", "HTTPS"):
            method_u = http_method.upper()
            if not allow_write and method_u not in ("GET", "HEAD"):
                return {
                    "ok": False,
                    "status": "BLOCKED",
                    "error_code": "HTTP_MUTATION_BLOCKED",
                    "error": f"HTTP {method_u} mutation blocked in default read-only mode; explicit Owner approval required.",
                }
            url = f"{proto.lower()}://{addr}:{port}{http_path or ep['default_path'] or '/'}"
            data = payload.encode("utf-8") if (payload and method_u in ("POST", "PUT", "PATCH")) else None
            hdrs = {"Content-Type": "application/json"} if data else {}
            req = urllib.request.Request(url, data=data, headers=hdrs, method=method_u)
            buf = bytearray()
            raw_truncated = False
            raw_complete = False
            premature_eof = False
            expected_len: int | None = None
            stream_err = ""
            http_status = 0
            try:
                with urllib.request.urlopen(req, timeout=min(60, timeout_s)) as r:
                    http_status = r.status
                    cl_raw = r.headers.get("Content-Length") if hasattr(r, "headers") and hasattr(r.headers, "get") else None
                    ce_raw = r.headers.get("Content-Encoding") if hasattr(r, "headers") and hasattr(r.headers, "get") else None
                    cl_hdr = cl_raw.strip() if isinstance(cl_raw, str) else ""
                    ce_hdr = ce_raw.strip().lower() if isinstance(ce_raw, str) else ""
                    if cl_hdr.isdigit() and ce_hdr in ("", "identity"):
                        expected_len = int(cl_hdr)
                    while True:
                        remaining = max_raw_bytes - len(buf)
                        if remaining <= 0:
                            extra = r.read(1)
                            if extra:
                                raw_truncated = True
                            elif expected_len is not None and len(buf) < expected_len:
                                premature_eof = True
                                stream_err = f"premature_eof: expected {expected_len} bytes, got {len(buf)}"
                            else:
                                raw_complete = True
                            break
                        read_sz = min(65536, remaining)
                        chunk = r.read(read_sz)
                        if not chunk:
                            if expected_len is not None and len(buf) < expected_len:
                                premature_eof = True
                                stream_err = f"premature_eof: expected {expected_len} bytes, got {len(buf)}"
                            else:
                                raw_complete = True
                            break
                        buf.extend(chunk)
            except Exception as exc:
                stream_err = f"{type(exc).__name__}: {exc}"
                raw_complete = False

            raw_bytes = bytes(buf)
            raw_sha256 = hashlib.sha256(raw_bytes).hexdigest()
            body = raw_bytes.decode("utf-8", errors="replace")
            raw_path = None
            view = body
            preview_truncated = len(body) > 16000
            if preview_truncated or raw_truncated or premature_eof or (stream_err and raw_bytes):
                raw_path = self._save_raw_bytes(f"http_{eid}", raw_bytes, ext="bin")
            if preview_truncated:
                view = body[:10000] + f"\n...[preview truncated; {len(raw_bytes)} bytes (complete={raw_complete}) saved at {raw_path}]...\n" + body[-4000:]
            return {
                "ok": (not stream_err) and (not raw_truncated) and raw_complete,
                "partial": bool(stream_err or raw_truncated or premature_eof or not raw_complete),
                "protocol": proto,
                "status": http_status,
                "url": url,
                "body": view,
                "preview": view,
                "total_chars": len(body),
                "raw_bytes": len(raw_bytes),
                "raw_sha256": raw_sha256,
                "raw_limit_bytes": max_raw_bytes,
                "expected_bytes": expected_len,
                "premature_eof": premature_eof,
                "raw_complete": raw_complete,
                "raw_truncated": raw_truncated,
                "truncated": preview_truncated or raw_truncated,
                "raw_output_path": raw_path,
                "error": stream_err or ("raw_quota_exceeded" if raw_truncated else ""),
                "elapsed_s": round(time.monotonic() - t0, 3),
            }

        if proto == "SSH":
            known_hosts = Path(os.environ.get("AIOPS_SSH_KNOWN_HOSTS", str(self.key_file.parent / "ssh_known_hosts")))
            if not known_hosts.is_file():
                return {
                    "ok": False,
                    "status": "BLOCKED",
                    "error_code": "HOST_KEY_VERIFICATION_FAILED",
                    "error": f"Pinned SSH known_hosts file missing at {known_hosts}; refusing blind host key trust.",
                }
            if not ep["credential_id"]:
                return {"ok": False, "error": "AUTH_MISSING: SSH endpoint has no credential"}
            return self._run_ssh_command(ep, payload, timeout_s=timeout_s, known_hosts=known_hosts)

        return {"ok": False, "error": f"Unsupported protocol: {proto}"}

    def _run_ssh_command(self, ep: Any, payload: str, *, timeout_s: int, known_hosts: Path) -> dict[str, Any]:
        t0 = time.monotonic()
        eid = ep["id"]
        addr = ep["address"]
        port = int(ep["port"])
        user, stype, secret = self._decrypt_credential(ep["credential_id"])
        if stype == "password":
            import fcntl, pty, select, subprocess, termios
            master, slave = pty.openpty()
            cmd = [
                "ssh", "-T", "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={known_hosts}",
                "-o", "ConnectTimeout=10", "-p", str(port), f"{user}@{addr}", payload,
            ]

            def _attach_ctty() -> None:
                os.setsid()
                fcntl.ioctl(slave, termios.TIOCSCTTY, 0)

            proc = subprocess.Popen(
                cmd, stdin=slave, stdout=slave, stderr=slave,
                preexec_fn=_attach_ctty, close_fds=True,
            )
            os.close(slave)
            out_buf = bytearray()
            sent_pw = False
            deadline = time.monotonic() + timeout_s
            while time.monotonic() < deadline:
                r, _, _ = select.select([master], [], [], 0.25)
                if r:
                    try:
                        chunk = os.read(master, 4096)
                    except OSError:
                        break
                    if not chunk:
                        break
                    out_buf.extend(chunk)
                    if not sent_pw and b"password:" in out_buf.lower():
                        os.write(master, (secret + "\n").encode("utf-8"))
                        sent_pw = True
                        out_buf.clear()
                elif proc.poll() is not None:
                    break
            if proc.poll() is None:
                proc.kill()
            os.close(master)
            rc = proc.wait(timeout=5)
            text = out_buf.decode("utf-8", errors="replace").replace("\r\n", "\n").lstrip("\n")
            raw_path = None
            view = text
            if len(text) > 16000:
                raw_path = self._save_raw_output(f"ssh_{eid}", text, ext="log")
                view = text[:10000] + f"\n...[truncated; full {len(text)} chars saved at {raw_path}]...\n" + text[-4000:]
            return {
                "ok": rc == 0,
                "protocol": "SSH",
                "exit_code": rc,
                "stdout": view,
                "total_chars": len(text),
                "truncated": len(text) > 16000,
                "raw_output_path": raw_path,
                "elapsed_s": round(time.monotonic() - t0, 3),
            }
        return {"ok": False, "error": f"Unsupported SSH secret_type: {stype}"}

    # ---------------- Dynamic Prompt Metadata (Zero Secrets) ----------------
    def prompt_metadata_summary(self) -> str:
        systems = self.list_systems(enabled_only=True)
        if not systems:
            return "Danh mục hệ thống: chưa có target nào được bật."
        lines = [f"Danh mục hệ thống được cấu hình ({len(systems)} hệ thống; dùng `python3 -m runtime.inventory list|get|test|exec-ro|exec-rw` hoặc native tool `db_read` để tra cứu & thực thi):"]
        for s in systems[:30]:
            eps = ", ".join(
                f"{e['id']}({e['display_name']}: {e['protocol']} {e['address']}:{e['port']}" + (f" db={e['database_name']}" if e["database_name"] else "") + ")"
                for e in s["endpoints"]
            )
            lines.append(f"- [{s['group_name']}] {s['display_name']} (id={s['id']}, host={s['hostname']}, aliases={s['aliases']}): {eps}")
        if len(systems) > 30:
            lines.append(f"... còn {len(systems) - 30} hệ thống khác; hãy gọi `python3 -m runtime.inventory list` để xem đầy đủ.")
        return "\n".join(lines)

    # ---------------- Idempotent 3-Lab + AI Server Seeder ----------------
    @staticmethod
    def _load_external_seed_secrets() -> dict[str, dict[str, str]]:
        """Load initial Lab credentials from outside Git/source (JSON file or env vars)."""
        seed_path = Path(os.environ.get("AIOPS_SEED_CREDENTIALS_FILE", "/data/aiops-qwen4/secrets/seed_credentials.json"))
        if seed_path.is_file():
            try:
                data = json.loads(seed_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return {str(k): dict(v) for k, v in data.items() if isinstance(v, dict)}
            except Exception:
                pass
        out: dict[str, dict[str, str]] = {}
        env_map = {
            "lab-infra-root": ("root", "AIOPS_SEED_SSH_PASSWORD"),
            "lab-mssql-sa": ("sa", "AIOPS_SEED_MSSQL_PASSWORD"),
            "lab-pg-postgres": ("postgres", "AIOPS_SEED_PG_PASSWORD"),
        }
        for label, (user, env_key) in env_map.items():
            val = os.environ.get(env_key, "")
            if val:
                out[label] = {"username": user, "secret_type": "password", "secret_value": val}
        return out

    def seed_default_labs(self, legacy_env_config: Path | None = None) -> None:
        g_lab = self.upsert_group("LAB", description="Môi trường Lab vận hành độc lập", environment="LAB")["id"]
        g_infra = self.upsert_group("Infrastructure", parent_id=g_lab, description="Hạ tầng Linux / Web / Proxy", environment="LAB")["id"]
        g_db = self.upsert_group("Database", parent_id=g_lab, description="Cơ sở dữ liệu Lab", environment="LAB")["id"]
        self.upsert_group("Production", description="Hệ thống Production (do Owner cấu hình)", environment="Production")
        self.upsert_group("Staging/Test", description="Hệ thống Staging/Test", environment="Staging")
        g_ai = self.upsert_group("AI Platform", description="Máy chủ AI Local", environment="Local")["id"]

        if self.list_systems():
            return

        # Load initial credentials strictly from external host config (never literal passwords in source)
        ext_creds = self._load_external_seed_secrets()
        cred_ids: dict[str, str | None] = {}
        for lbl in ("lab-infra-root", "lab-mssql-sa", "lab-pg-postgres"):
            spec = ext_creds.get(lbl)
            if spec and spec.get("secret_value"):
                cred_ids[lbl] = self.create_or_update_credential(
                    label=lbl,
                    username=str(spec.get("username") or lbl.split("-")[-1]),
                    secret_type=str(spec.get("secret_type") or "password"),
                    secret_value=str(spec["secret_value"]),
                )["id"]
            else:
                cred_ids[lbl] = None

        s_infra = self.create_or_update_system(
            group_id=g_infra, display_name="Infrastructure Lab", hostname="127.0.0.1",
            aliases=["lab-infra", "infra-lab"], os_type="Ubuntu 22.04", tags=["lab", "nginx", "haproxy", "docker"],
        )["id"]
        self.create_or_update_endpoint(system_id=s_infra, display_name="SSH Root", protocol="SSH", address="127.0.0.1", port=2222, credential_id=cred_ids["lab-infra-root"])
        self.create_or_update_endpoint(system_id=s_infra, display_name="Nginx HTTP", protocol="HTTP", address="127.0.0.1", port=18080, default_path="/health")
        self.create_or_update_endpoint(system_id=s_infra, display_name="HAProxy HTTP", protocol="HTTP", address="127.0.0.1", port=18081, default_path="/health")
        self.create_or_update_endpoint(system_id=s_infra, display_name="HAProxy Stats", protocol="HTTP", address="127.0.0.1", port=18404, default_path="/stats;csv;norefresh")

        s_mssql = self.create_or_update_system(
            group_id=g_db, display_name="SQL Server Lab", hostname="127.0.0.1",
            aliases=["lab-mssql", "mssql-lab"], os_type="SQL Server 2022 Developer", tags=["lab", "mssql"],
        )["id"]
        self.create_or_update_endpoint(system_id=s_mssql, display_name="SQL Server 2022", protocol="SQL Server", address="127.0.0.1", port=1433, database_name="OpsLabDB", credential_id=cred_ids["lab-mssql-sa"])

        s_pg = self.create_or_update_system(
            group_id=g_db, display_name="PostgreSQL Lab", hostname="127.0.0.1",
            aliases=["lab-pg", "pg-lab"], os_type="PostgreSQL 14", tags=["lab", "postgresql"],
        )["id"]
        self.create_or_update_endpoint(system_id=s_pg, display_name="PostgreSQL 14", protocol="PostgreSQL", address="127.0.0.1", port=5432, database_name="opslab_pg", credential_id=cred_ids["lab-pg-postgres"])

        self.create_or_update_system(
            group_id=g_ai, display_name="AI Server", hostname="10.176.69.41",
            aliases=["ai-server", "localhost"], os_type="Ubuntu 22.04", tags=["ai-platform", "strata"],
            notes="Local AI Server host metadata (no SSH account auto-created).",
        )

        # Strip plaintext secrets from legacy environments.json once migrated
        if legacy_env_config and legacy_env_config.is_file():
            legacy_env_config.write_text(json.dumps({"migrated_to_sqlite_inventory": True}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Read/execute against configured InventoryStore without exposing secrets.")
    parser.add_argument("--db", default=os.environ.get("AIOPS_DB_PATH", "/data/aiops-qwen4/data/sessions.db"))
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p_get = sub.add_parser("get")
    p_get.add_argument("query")
    p_test = sub.add_parser("test")
    p_test.add_argument("endpoint_id")
    p_exec = sub.add_parser("exec")
    p_exec.add_argument("endpoint_id")
    p_exec.add_argument("payload", nargs="?", default="")
    p_exec.add_argument("--method", default="GET")
    p_exec.add_argument("--path", default="")
    p_exec.add_argument("--plan", choices=["none", "estimated", "actual"], default="none")
    p_exec.add_argument("--stats", action="store_true")
    p_insp = sub.add_parser("inspect-sql")
    p_insp.add_argument("endpoint_id")
    p_insp.add_argument("sql")
    p_ro = sub.add_parser("exec-ro")
    p_ro.add_argument("endpoint_id")
    p_ro.add_argument("sql")
    p_ro.add_argument("--plan", choices=["none", "estimated", "actual"], default="none")
    p_ro.add_argument("--stats", action="store_true")
    p_rw = sub.add_parser("exec-rw")
    p_rw.add_argument("endpoint_id")
    p_rw.add_argument("sql")
    p_rw.add_argument("--plan", choices=["none", "estimated", "actual"], default="none")
    p_rw.add_argument("--stats", action="store_true")
    p_rw.add_argument("--require-grant", action="store_true")
    p_rw.add_argument("--grant-id", default=None)
    p_ssh_ro = sub.add_parser("exec-ssh-ro")
    p_ssh_ro.add_argument("endpoint_id")
    p_ssh_ro.add_argument("command")
    p_ssh_ro.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args()

    store = InventoryStore(Path(args.db))
    if args.cmd == "list":
        print(json.dumps({"groups": store.list_groups(), "systems": store.list_systems(enabled_only=True)}, ensure_ascii=False, indent=2))
    elif args.cmd == "get":
        print(json.dumps(store.resolve_target(args.query), ensure_ascii=False, indent=2))
    elif args.cmd == "test":
        print(json.dumps(store.check_endpoint(args.endpoint_id), ensure_ascii=False, indent=2))
    elif args.cmd == "exec":
        pol = store.get_endpoint_policy(args.endpoint_id)
        if pol.get("protocol") in ("SQL Server", "PostgreSQL"):
            print(json.dumps(store.exec_db_read(args.endpoint_id, args.payload, plan_mode=args.plan, stats_io_time=args.stats), ensure_ascii=False, indent=2))
        else:
            print(json.dumps(store.exec_on_endpoint(args.endpoint_id, args.payload, http_method=args.method, http_path=args.path), ensure_ascii=False, indent=2))
    elif args.cmd == "inspect-sql":
        print(json.dumps(store.inspect_sql_target(args.endpoint_id, args.sql), ensure_ascii=False, indent=2))
    elif args.cmd == "exec-ro":
        print(json.dumps(store.exec_db_read(args.endpoint_id, args.sql, plan_mode=args.plan, stats_io_time=args.stats), ensure_ascii=False, indent=2))
    elif args.cmd == "exec-rw":
        print(json.dumps(store.exec_db_write(args.endpoint_id, args.sql, plan_mode=args.plan, stats_io_time=args.stats, require_grant=bool(args.require_grant), grant_id=args.grant_id), ensure_ascii=False, indent=2))
    elif args.cmd == "exec-ssh-ro":
        print(json.dumps(store.exec_ssh_read(args.endpoint_id, args.command, timeout_s=args.timeout), ensure_ascii=False, indent=2))
