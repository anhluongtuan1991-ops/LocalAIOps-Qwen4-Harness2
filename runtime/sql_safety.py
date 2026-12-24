"""AST-based SQL read/write classifier using sqlglot (T-SQL & PostgreSQL dialects)."""
from __future__ import annotations

import re
from typing import Any

import sqlglot
from sqlglot import exp

_SAFE_ANONYMOUS_FUNCS = frozenset({
    "db_name", "db_id", "serverproperty", "object_name", "object_id", "schema_name",
    "schema_id", "type_name", "suser_sname", "user_name", "host_name", "app_name",
    "getdate", "getutcdate", "sysdatetime", "sysutcdatetime", "datalength", "isnull",
    "coalesce", "nullif", "iif", "choose", "len", "left", "right", "substring",
    "upper", "lower", "ltrim", "rtrim", "trim", "replace", "charindex", "patindex",
    "concat", "format", "cast", "convert", "try_cast", "try_convert", "dateadd",
    "datediff", "datepart", "datename", "year", "month", "day", "row_number",
    "rank", "dense_rank", "ntile", "count", "sum", "avg", "min", "max",
    "pg_is_in_recovery", "pg_database_size", "pg_total_relation_size",
    "pg_relation_size", "pg_indexes_size", "pg_size_pretty",
    "pg_postmaster_start_time", "pg_blocking_pids", "pg_backend_pid",
    "current_database", "current_user", "session_user",
    "version", "now", "age", "date_trunc", "extract",
    "dm_exec_sql_text", "dm_exec_query_plan", "dm_exec_text_query_plan",
    "dm_os_volume_stats",
})

_SAFE_MSDB_BACKUP_TABLES = frozenset({
    "backupset", "backupmediafamily", "backupmediaset",
})


def _is_safe_msdb_backup_table(node: Any, dialect: str) -> bool:
    if dialect != "tsql" or not isinstance(node, exp.Table):
        return False
    cat = _norm_ident(node.catalog)
    db = _norm_ident(node.db or "dbo")
    tbl = _norm_ident(node.name)
    return cat == "msdb" and db in ("", "dbo") and tbl in _SAFE_MSDB_BACKUP_TABLES

_UNSAFE_FUNC_NAMES = frozenset({
    "openrowset", "opendatasource", "openquery", "xp_cmdshell", "sp_oacreate",
    "sp_executesql", "pg_sleep", "dblink", "dblink_exec", "dblink_connect",
    "lo_import", "lo_export", "pg_read_file", "pg_read_binary_file",
    "pg_write_file", "pg_ls_dir", "pg_stat_file", "pg_terminate_backend",
    "pg_cancel_backend", "pg_reload_conf", "pg_rotate_logfile",
})

_UNSAFE_LOCK_HINTS = frozenset({
    "updlock", "xlock", "tablockx", "holdlock", "paglock", "rowlock",
})

_MUTATION_EXPR_TYPES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Merge,
)

_DDL_EXPR_TYPES = (
    exp.Create,
    exp.Drop,
    exp.Alter,
    exp.TruncateTable,
)

_ADMIN_OR_OTHER_UNSAFE_TYPES = tuple(
    t for t in (
        exp.Command,
        exp.Execute,
        exp.Set,
        exp.Transaction,
        exp.Commit,
        exp.Rollback,
        exp.Grant,
        exp.Revoke,
        exp.Use,
        exp.Lock,
        exp.Into,
        exp.Returning,
        getattr(exp, "Copy", None),
    )
    if t is not None
)


def _dialect_for_protocol(protocol: str) -> str:
    p = (protocol or "").strip().lower()
    if p == "postgresql":
        return "postgres"
    if p == "sql server":
        return "tsql"
    raise ValueError(f"Unsupported SQL protocol: {protocol!r}")


_CROSS_BOUNDARY_FUNCS = frozenset({
    "openrowset", "opendatasource", "openquery", "dblink", "dblink_exec", "dblink_connect",
})


def _norm_ident(val: Any) -> str:
    return str(val or "").strip("[]\"` ").lower()


def verify_sql_database_scope(
    sql: str,
    protocol: str,
    *,
    allowed_databases: list[str] | set[str] | None = None,
    allow_procedural: bool = False,
) -> dict[str, Any]:
    """Independently verify that all SQL statements stay within allowed_databases; fail closed on any ambiguity."""
    if not isinstance(sql, str) or not sql.strip():
        return {
            "ok": False,
            "error_code": "DB_SCOPE_UNVERIFIED",
            "reason": "Empty or non-string SQL payload",
            "risk": "Database scope cannot be verified for empty SQL.",
            "dialect": None,
        }
    allowed_norm = {_norm_ident(d) for d in (allowed_databases or ()) if _norm_ident(d)}
    if not allowed_norm:
        return {
            "ok": False,
            "error_code": "DB_SCOPE_UNVERIFIED",
            "reason": "No allowed_databases configured for endpoint",
            "risk": "Fail-closed: endpoint has no approved database scope.",
            "dialect": None,
        }

    dialect = _dialect_for_protocol(protocol)
    try:
        trees = sqlglot.parse(sql, read=dialect, error_level=sqlglot.ErrorLevel.RAISE)
    except Exception as exc:
        if not allow_procedural:
            return {
                "ok": False,
                "error_code": "DB_SCOPE_UNVERIFIED",
                "reason": f"SQL AST parse error ({type(exc).__name__}): {str(exc)[:160]}",
                "risk": "Unparsed SQL cannot be verified to stay within allowed databases.",
                "dialect": dialect,
            }
        # Normalize parser-supported T-SQL `CREATE OR ALTER PROCEDURE` -> `CREATE PROCEDURE` and re-parse;
        # or allow verified single-statement `EXEC [schema.]proc` (without dynamic SQL or cross-DB 3-part name).
        normalized = re.sub(r"\bCREATE\s+OR\s+ALTER\s+(PROCEDURE|PROC|FUNCTION|TRIGGER|VIEW)\b", r"CREATE \1", sql, flags=re.IGNORECASE)
        trees = []
        if normalized != sql:
            try:
                trees = sqlglot.parse(normalized, read=dialect, error_level=sqlglot.ErrorLevel.RAISE)
            except Exception:
                trees = []
        if not trees:
            stripped_chk = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
            stripped_chk = re.sub(r"--[^\r\n]*", " ", stripped_chk)
            stripped_chk = re.sub(r"N?'(?:''|[^'])*'", "''", stripped_chk).strip()
            exec_only = re.fullmatch(
                r"(?:EXEC|EXECUTE)\s+(?:\[[^\]]+\]|[A-Za-z_][A-Za-z0-9_@#$]*)(?:\.(?:\[[^\]]+\]|[A-Za-z_][A-Za-z0-9_@#$]*))?(?:\s+[^;]+)?\;?",
                stripped_chk,
                flags=re.IGNORECASE,
            )
            if not exec_only:
                return {
                    "ok": False,
                    "error_code": "DB_SCOPE_UNVERIFIED",
                    "reason": f"SQL AST parse error ({type(exc).__name__}): {str(exc)[:160]}",
                    "risk": "Malformed or parser-unsupported SQL cannot be verified to stay within allowed databases.",
                    "dialect": dialect,
                }

    trees = [t for t in trees if t is not None]
    if not trees and not allow_procedural:
        return {
            "ok": False,
            "error_code": "DB_SCOPE_UNVERIFIED",
            "reason": "No SQL statements parsed",
            "risk": "Database scope cannot be verified.",
            "dialect": dialect,
        }

    if allow_procedural:
        # Strip comments and string literals before procedural boundary checks
        stripped = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
        stripped = re.sub(r"--[^\r\n]*", " ", stripped)
        stripped = re.sub(r"N?'(?:''|[^'])*'", "''", stripped)
        if re.search(r"\b(?:EXEC|EXECUTE)\s*\(|\bsp_executesql\b", stripped, flags=re.IGNORECASE):
            return {
                "ok": False,
                "error_code": "DB_SCOPE_UNVERIFIED",
                "reason": "Dynamic SQL (EXEC(...) / sp_executesql) blocked in procedural scope check",
                "risk": "Dynamic SQL can construct cross-database statements at runtime.",
                "dialect": dialect,
            }
        for m in re.finditer(r"\bUSE\s+(\[[^\]]+\]|\"[^\"]+\"|[A-Za-z_][A-Za-z0-9_@#$]*)", stripped, flags=re.IGNORECASE):
            tgt = _norm_ident(m.group(1))
            if tgt and tgt not in allowed_norm:
                return {
                    "ok": False,
                    "error_code": "CROSS_DATABASE_BLOCKED",
                    "reason": f"USE database blocked ({tgt}); allowed={sorted(allowed_norm)}",
                    "risk": "Switching database context outside approved scope is forbidden.",
                    "dialect": dialect,
                }
        if re.search(r"\b(?:CREATE|ALTER|DROP)\s+DATABASE\b", stripped, flags=re.IGNORECASE):
            return {
                "ok": False,
                "error_code": "CROSS_DATABASE_BLOCKED",
                "reason": "Database-level DDL blocked",
                "risk": "Creating, altering, or dropping databases is outside single-database scope.",
                "dialect": dialect,
            }
        for fn in _CROSS_BOUNDARY_FUNCS:
            if re.search(rf"\b{re.escape(fn)}\b", stripped, flags=re.IGNORECASE):
                return {
                    "ok": False,
                    "error_code": "CROSS_DATABASE_BLOCKED",
                    "reason": f"Cross-database/remote function blocked ({fn})",
                    "risk": "Remote or cross-database functions bypass database scope.",
                    "dialect": dialect,
                }
        for m in re.finditer(r"(?:\[[^\]]+\]|[A-Za-z_][A-Za-z0-9_@#$]*)\s*\.\s*(?:\[[^\]]+\]|[A-Za-z_][A-Za-z0-9_@#$]*)\s*\.\s*(?:\[[^\]]+\]|[A-Za-z_][A-Za-z0-9_@#$]*)", stripped):
            first_part = _norm_ident(m.group(0).split(".")[0])
            if first_part and first_part not in allowed_norm:
                return {
                    "ok": False,
                    "error_code": "CROSS_DATABASE_BLOCKED",
                    "reason": f"Cross-database reference blocked ({first_part}); allowed={sorted(allowed_norm)}",
                    "risk": "Query targets a database outside the endpoint's approved database scope.",
                    "dialect": dialect,
                }

    for tree in trees:
        for node in tree.walk():
            if isinstance(node, (exp.Command, exp.Execute)):
                if not allow_procedural:
                    return {
                        "ok": False,
                        "error_code": "DB_SCOPE_UNVERIFIED",
                        "reason": f"Unverified procedural/command statement ({type(node).__name__}) cannot guarantee database scope",
                        "risk": "Procedural or unparsed commands may switch or access other databases.",
                        "dialect": dialect,
                    }
                continue
            if isinstance(node, exp.Use):
                target_db = _norm_ident(node.this.name if hasattr(node.this, "name") else node.this)
                if target_db not in allowed_norm:
                    return {
                        "ok": False,
                        "error_code": "CROSS_DATABASE_BLOCKED",
                        "reason": f"USE database blocked ({target_db}); allowed={sorted(allowed_norm)}",
                        "risk": "Switching database context outside approved scope is forbidden.",
                        "dialect": dialect,
                    }
            if isinstance(node, (exp.Create, exp.Drop, exp.Alter)):
                kind = str(node.args.get("kind") or "").strip().upper()
                if kind == "DATABASE":
                    return {
                        "ok": False,
                        "error_code": "CROSS_DATABASE_BLOCKED",
                        "reason": f"Database-level DDL blocked ({type(node).__name__} DATABASE)",
                        "risk": "Creating, altering, or dropping databases is outside single-database scope.",
                        "dialect": dialect,
                    }
            if isinstance(node, exp.Table):
                if len(node.parts) > 3:
                    return {
                        "ok": False,
                        "error_code": "CROSS_DATABASE_BLOCKED",
                        "reason": f"4-part linked-server table reference blocked ({node.sql(dialect=dialect)})",
                        "risk": "Linked-server queries cross server and database boundaries.",
                        "dialect": dialect,
                    }
                if node.catalog:
                    cat_norm = _norm_ident(node.catalog)
                    if cat_norm not in allowed_norm and not (not allow_procedural and _is_safe_msdb_backup_table(node, dialect)):
                        return {
                            "ok": False,
                            "error_code": "CROSS_DATABASE_BLOCKED",
                            "reason": f"Cross-database reference blocked ({node.catalog}); allowed={sorted(allowed_norm)}",
                            "risk": "Query targets a database outside the endpoint's approved database scope.",
                            "dialect": dialect,
                        }
            if isinstance(node, (exp.Anonymous, exp.Func)):
                fn = _norm_ident(node.name if isinstance(node, exp.Anonymous) else node.sql_name()).split(".")[-1]
                if fn in _CROSS_BOUNDARY_FUNCS:
                    return {
                        "ok": False,
                        "error_code": "CROSS_DATABASE_BLOCKED",
                        "reason": f"Cross-database/remote function blocked ({fn})",
                        "risk": "Remote or cross-database functions bypass database scope.",
                        "dialect": dialect,
                    }

    return {
        "ok": True,
        "allowed_databases": sorted(allowed_norm),
        "dialect": dialect,
    }


def classify_sql_statement(
    sql: str,
    protocol: str,
    *,
    allowed_databases: list[str] | set[str] | None = None,
) -> dict[str, Any]:
    """Classify a SQL string via real AST parsing; fail closed on any ambiguity, cross-DB, or unsafe construct."""
    if not isinstance(sql, str) or not sql.strip():
        return {
            "is_safe_read": False,
            "operation_category": "UNSAFE_OR_UNKNOWN",
            "reason": "Empty or non-string SQL payload",
            "risk": "Cannot verify empty SQL statement.",
            "dialect": None,
        }

    dialect = _dialect_for_protocol(protocol)
    try:
        trees = sqlglot.parse(sql, read=dialect, error_level=sqlglot.ErrorLevel.RAISE)
    except Exception as exc:
        return {
            "is_safe_read": False,
            "operation_category": "UNSAFE_OR_UNKNOWN",
            "reason": f"SQL AST parse error ({type(exc).__name__}): {str(exc)[:160]}",
            "risk": "Malformed or unparsed SQL cannot be verified as read-only.",
            "dialect": dialect,
        }

    trees = [t for t in trees if t is not None]
    if len(trees) != 1:
        return {
            "is_safe_read": False,
            "operation_category": "MULTI_STATEMENT",
            "reason": f"Expected exactly 1 statement, got {len(trees)}",
            "risk": "Multi-statement SQL batch may combine reads with writes or DDL.",
            "dialect": dialect,
        }

    tree = trees[0]

    # Check root & all descendant nodes for DML, DDL, admin commands, INTO, linked servers, unsafe funcs
    for node in tree.walk():
        if isinstance(node, _DDL_EXPR_TYPES):
            return {
                "is_safe_read": False,
                "operation_category": "DDL",
                "reason": f"DDL statement or clause detected ({type(node).__name__})",
                "risk": "Schema/object modification (CREATE/ALTER/DROP/TRUNCATE) can destroy or alter database structure.",
                "dialect": dialect,
            }
        if isinstance(node, _MUTATION_EXPR_TYPES):
            return {
                "is_safe_read": False,
                "operation_category": "WRITE_DML",
                "reason": f"Data modification statement detected ({type(node).__name__})",
                "risk": "INSERT/UPDATE/DELETE/MERGE modifies database rows.",
                "dialect": dialect,
            }
        if isinstance(node, _ADMIN_OR_OTHER_UNSAFE_TYPES):
            return {
                "is_safe_read": False,
                "operation_category": "EXEC_OR_ADMIN",
                "reason": f"Privileged, procedural, INTO, or session-control construct ({type(node).__name__})",
                "risk": "May execute arbitrary commands, create tables (SELECT INTO), or alter session/transaction state.",
                "dialect": dialect,
            }
        if isinstance(node, exp.Table):
            if len(node.parts) > 3:
                return {
                    "is_safe_read": False,
                    "operation_category": "EXEC_OR_ADMIN",
                    "reason": f"4-part linked-server table reference blocked ({node.sql(dialect=dialect)})",
                    "risk": "Linked-server queries cross server boundaries.",
                    "dialect": dialect,
                }
            if node.catalog:
                cat_norm = str(node.catalog).strip("[]\"` ").lower()
                allowed_norm = {str(d).strip("[]\"` ").lower() for d in (allowed_databases or ()) if str(d).strip()}
                if cat_norm not in allowed_norm and not _is_safe_msdb_backup_table(node, dialect):
                    return {
                        "is_safe_read": False,
                        "operation_category": "EXEC_OR_ADMIN",
                        "reason": f"Cross-database reference blocked ({node.catalog}); allowed={sorted(allowed_norm)}",
                        "risk": "Query targets a database outside the endpoint's approved database scope.",
                        "dialect": dialect,
                    }
            for hint in node.args.get("hints") or []:
                h_txt = hint.sql(dialect=dialect).lower()
                if any(lh in h_txt for lh in _UNSAFE_LOCK_HINTS):
                    return {
                        "is_safe_read": False,
                        "operation_category": "EXEC_OR_ADMIN",
                        "reason": f"Locking table hint detected ({h_txt})",
                        "risk": "Locking hints can block concurrent transactions.",
                        "dialect": dialect,
                    }
        if isinstance(node, exp.Anonymous):
            fn_name = str(node.name or "").strip().lower()
            parent = node.parent
            if isinstance(parent, exp.Dot):
                # Qualified call like public.now() or dbo.fn() — only allow sys.* or pg_catalog.* safe funcs
                qual = str(parent.this or "").strip("[]\"` ").lower()
                if qual not in ("sys", "pg_catalog"):
                    return {
                        "is_safe_read": False,
                        "operation_category": "EXEC_OR_ADMIN",
                        "reason": f"Schema-qualified function call blocked ({qual}.{fn_name})",
                        "risk": "User-schema qualified functions may execute arbitrary or side-effect code.",
                        "dialect": dialect,
                    }
            fn_short = fn_name.split(".")[-1]
            if fn_short not in _SAFE_ANONYMOUS_FUNCS or fn_short in _UNSAFE_FUNC_NAMES:
                return {
                    "is_safe_read": False,
                    "operation_category": "EXEC_OR_ADMIN",
                    "reason": f"Unverified or side-effect function call ({node.name})",
                    "risk": "Unknown or external function may trigger side effects or command execution.",
                    "dialect": dialect,
                }
        elif isinstance(node, exp.Func):
            if isinstance(node.parent, exp.Dot):
                qual = str(node.parent.this or "").strip("[]\"` ").lower()
                if qual not in ("sys", "pg_catalog"):
                    return {
                        "is_safe_read": False,
                        "operation_category": "EXEC_OR_ADMIN",
                        "reason": f"Schema-qualified function call blocked ({qual}.{node.sql_name()})",
                        "risk": "User-schema qualified functions may shadow built-ins or cause side effects.",
                        "dialect": dialect,
                    }
            fn_name = str(node.sql_name() or "").strip().lower()
            fn_short = fn_name.split(".")[-1]
            if fn_short in _UNSAFE_FUNC_NAMES or fn_short.startswith(("xp_", "sp_")):
                return {
                    "is_safe_read": False,
                    "operation_category": "EXEC_OR_ADMIN",
                    "reason": f"Unsafe system/remote function ({fn_name})",
                    "risk": "System or remote function may cause side effects or cross-host access.",
                    "dialect": dialect,
                }

    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        return {
            "is_safe_read": False,
            "operation_category": "EXEC_OR_ADMIN",
            "reason": f"Root AST node {type(tree).__name__} is not a read-only SELECT/CTE/set-op",
            "risk": "Only single SELECT/CTE/UNION read queries are auto-allowed.",
            "dialect": dialect,
        }

    return {
        "is_safe_read": True,
        "operation_category": "READ_SELECT",
        "reason": "Single verified read-only SELECT/CTE/DMV query",
        "risk": "None (read-only query verified by AST)",
        "dialect": dialect,
    }
