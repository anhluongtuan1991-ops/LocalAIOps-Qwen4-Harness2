#!/usr/bin/env python3
"""Offline QA only. Never connects to database, proxy, model or changes runtime permission."""
import argparse
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from hashlib import sha256
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = (HERE / '../../../..').resolve()
AP = argparse.ArgumentParser()
AP.add_argument("--payload", type=Path, default=HERE / "payload")
AP.add_argument("--validator", type=Path, default=ROOT / "runtime/sql_safety.py")
AP.add_argument("--negative", type=Path, default=HERE / "QA_BLOCKED_SQL.json")
args = AP.parse_args()
spec = importlib.util.spec_from_file_location("sql_safety_qa", args.validator)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
import sqlglot
assert sqlglot.__version__ == "30.41.0", sqlglot.__version__
skill_root = args.payload / "harness_active/skills"
assert len(list(skill_root.glob("*/SKILL.md"))) == 22
assert len(list(skill_root.glob("*/REFERENCE.md"))) == 22

def blocks(file, lang):
    return re.findall(r"^" + chr(96)*3 + lang + r"\s*\n(.*?)^" + chr(96)*3 + r"\s*$",
                      file.read_text(encoding="utf-8"), re.M | re.S)

sample_specs = {
    "sqlserver-blocking-deadlock-and-transactions": ["blocking_chain", "deadlock_ring"],
    "sqlserver-memory-grant-and-buffer-pool": ["memory_grant"],
    "sqlserver-tempdb-and-transaction-log": ["log_space", "log_files", "tempdb_space"],
    "sqlserver-query-store-dmv-and-xevents": ["query_store_weighted"],
}
results = []
for skill, names in sample_specs.items():
    file = skill_root / skill / "REFERENCE.md"
    samples = blocks(file, "sql")
    assert len(samples) == len(names), (skill, len(samples), names)
    for name, sql in zip(names, samples):
        allowed = ["tempdb"] if name == "tempdb_space" else ["qa_db"]
        classified = m.classify_sql_statement(sql, "SQL Server", allowed_databases=allowed)
        scoped = m.verify_sql_database_scope(sql, "SQL Server", allowed_databases=allowed)
        row = {"id": name, "path": str(file.relative_to(args.payload)), "sql_sha256": sha256(sql.strip().encode()).hexdigest(),
               "classification": classified, "scope": scoped}
        results.append(row)
        assert classified["is_safe_read"] and classified["operation_category"] == "READ_SELECT" and scoped["ok"], row
negative = []
for case in json.loads(args.negative.read_text(encoding="utf-8"))["cases"]:
    result = m.classify_sql_statement(case["sql"], "SQL Server", allowed_databases=["qa_db"])
    assert not result["is_safe_read"] and case["expected"] in result["reason"], result
    negative.append(dict(id=case["id"], result=result))
for name, sql in [("write", "DELETE FROM dbo.Orders"), ("cross_database", "SELECT * FROM outside_db.dbo.Orders")]:
    result = m.classify_sql_statement(sql, "SQL Server", allowed_databases=["qa_db"])
    assert not result["is_safe_read"], result
    negative.append(dict(id=name,result=result))

# Exercise exactly the new documentation snippets with synthetic files. No production calls.
with tempfile.TemporaryDirectory() as d:
    work = Path(d)
    logs = [
        '[26/Dec/2026:10:00:00.000] fe app/s1 0/4900/2/15/4919 200 300 - - ---- 90/70/20/20/0 0/37 "GET /x HTTP/1.1"',
        '[26/Dec/2026:10:00:00.001] fe app/<NOSRV> 0/5000/-1/-1/5000 503 200 - - sQ-- 90/70/20/0/0 0/37 "GET /x HTTP/1.1"',
        '[26/Dec/2026:10:00:00.002] fe app/s1 0/1/2/50/+53 504 0 - - sH-- 90/70/20/20/0 0/37 "GET /x HTTP/1.1"',
        '[26/Dec/2026:10:00:00.003] fe app/s1 0/2/3/-1/5 502 0 - - SH-- 90/70/20/20/0 0/37 "GET /x HTTP/1.1"',
        '[26/Dec/2026:10:00:00.004] fe app/s1 0/3/4/5/12 502 0 - - PH-- 90/70/20/20/0 0/37 "GET /x HTTP/1.1"',
        '[26/Dec/2026:10:00:00.005] fe app/s1 0/4/-1/-1/4 503 0 - - SC-- 90/70/20/20/0 0/37 "GET /x HTTP/1.1"',
        "malformed line"
    ]
    (work / "haproxy_http_sample.log").write_text("\n".join(logs)+"\n", encoding="utf-8")
    commands = blocks(skill_root/"haproxy-load-balancing-and-timers/REFERENCE.md", "bash")
    assert len(commands) == 1
    hap = subprocess.run(["bash","-c",commands[0]],cwd=work,check=True,text=True,capture_output=True).stdout
    sq = next(s for s in hap.splitlines() if s.startswith("sQ "))
    sh = next(s for s in hap.splitlines() if s.startswith("sH "))
    assert "'avg_ms': 5000.0" in sq and "'Tc'" not in sq and "'Tr'" not in sq, sq
    assert "partial_Ta 1" in sh and "'Ta'" not in sh, sh
    assert all(f"{s} rows 1" in hap for s in ("sQ","sH","SH","PH","SC"))
    assert "unparsed_lines 1" in hap
    root = ET.Element("RingBufferTarget", truncated="0")
    for i in (1,6,3,5,2,4):
        ET.SubElement(root, "event", name="xml_deadlock_report", timestamp=f"2026-12-26T00:00:0{i}Z")
    ET.SubElement(root,"event",name="other_event",timestamp="2026-12-26T01:00:00Z")
    ET.ElementTree(root).write(work/"deadlocks.xml", encoding="utf-8")
    scripts = blocks(skill_root/"sqlserver-blocking-deadlock-and-transactions/REFERENCE.md", "python")
    assert len(scripts) == 1
    (work/"deadlock_excerpt.py").write_text(scripts[0],encoding="utf-8")
    dead = subprocess.run([sys.executable,str(work/"deadlock_excerpt.py"),str(work/"deadlocks.xml")],cwd=work,check=True,capture_output=True,text=True).stdout
    assert "retained_deadlocks= 6" in dead and "other_event" not in dead
    outputs = dead.splitlines()[1:]
    assert len(outputs)==5 and outputs[0].startswith("2026-12-26T00:00:06Z") and outputs[-1].startswith("2026-12-26T00:00:02Z"), outputs

report = {
    "sqlglot_version": sqlglot.__version__,
    "validator_sha256": sha256(args.validator.read_bytes()).hexdigest(),
    "read_pass_count": len(results), "read_total": sum(map(len,sample_specs.values())),
    "samples": results, "negative_controls": negative,
    "haproxy_fixture": {"status": "PASS", "stdout": hap},
    "deadlock_fixture": {"status":"PASS", "stdout":dead},
    "live_sql_and_qwen": "NOT_RUN"
}
print(json.dumps(report,ensure_ascii=False,indent=2))
