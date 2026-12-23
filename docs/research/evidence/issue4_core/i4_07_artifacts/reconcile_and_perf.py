import json
import re
import subprocess

SPS = {
    "v1": "dbo.usp_lab_issue4_order_report",
    "v2": "dbo.usp_lab_issue4_order_report_v2",
    "v3": "dbo.usp_lab_issue4_order_report_v3",
}

CASES = [
    ("A_2025-06_CUST01", "@Year=2025, @Month=6, @CustomerPrefix='CUST01'"),
    ("B_2025-06_NULLprefix", "@Year=2025, @Month=6, @CustomerPrefix=NULL"),
    ("C_2020-01_CUST01", "@Year=2020, @Month=1, @CustomerPrefix='CUST01'"),
    ("D_2020-01_NULLprefix", "@Year=2020, @Month=1, @CustomerPrefix=NULL"),
    ("E_2025-12_CUST01_month12_edge", "@Year=2025, @Month=12, @CustomerPrefix='CUST01'"),
    ("F_9999-12_CUST01_overflow_edge", "@Year=9999, @Month=12, @CustomerPrefix='CUST01'"),
    ("G_NULL_params", "@Year=NULL, @Month=NULL, @CustomerPrefix=NULL"),
]

def exec_sp(sp_name, params, stats=False, plan="none"):
    sql = f"EXEC {SPS[sp_name]} {params}"
    cmd = ["python3", "-m", "runtime.inventory", "exec-rw", "ep_0e752282", sql]
    if plan != "none":
        cmd += ["--plan", plan]
    if stats:
        cmd += ["--stats"]
    out = subprocess.run(cmd, capture_output=True, text=True, cwd="/tmp/i4_07_ws")
    try:
        return json.loads(out.stdout)
    except Exception:
        return {"ok": False, "raw": (out.stdout or "")[:300] + (out.stderr or "")[:300]}

def stats_of(d):
    """Returns (reads, scans, cpu_ms, elapsed_ms) using the LAST Execution Times message
    (DECLARE lines emit their own 0 ms messages; the SELECT line is last)."""
    reads = scans = cpu = elapsed = None
    exec_msgs = []
    for m in d.get("info_messages", []):
        flat = " ".join(m.split())
        if "logical reads" in flat:
            mr = re.search(r"logical reads (\d+)", flat)
            ms = re.search(r"Scan count (\d+)", flat)
            if mr:
                reads = int(mr.group(1))
            if ms:
                scans = int(ms.group(1))
        if "Execution Times" in flat:
            exec_msgs.append(flat)
    if exec_msgs:
        last = exec_msgs[-1]
        mc = re.search(r"CPU time = (\d+) ms", last)
        me = re.search(r"elapsed time = (\d+) ms", last)
        if mc:
            cpu = int(mc.group(1))
        if me:
            elapsed = int(me.group(1))
    return reads, scans, cpu, elapsed

def main():
    all_same = True
    print("=== DATA RECONCILIATION v1 vs v2 vs v3 (exact row-by-row, order + NULLs) ===")
    for tag, params in CASES:
        res = {}
        for sp in SPS:
            d = exec_sp(sp, params)
            res[sp] = d
        ok_all = all(res[sp].get("ok") for sp in SPS)
        rows = {sp: res[sp].get("rows") for sp in SPS}
        same_12 = rows["v1"] == rows["v2"] == rows["v3"]
        print(f"\n--- {tag} ({params})")
        print(f"    all exec ok: {ok_all} | row counts: v1={len(rows['v1'] or [])}, v2={len(rows['v2'] or [])}, v3={len(rows['v3'] or [])}")
        print(f"    EXACT MATCH (values+order+NULL): {same_12}")
        if not same_12 or not ok_all:
            all_same = False
            print("    !!! MISMATCH DETAIL !!!")
            print("    v1 first rows:", (rows["v1"] or [])[:3])
            print("    v3 first rows:", (rows["v3"] or [])[:3])
        # show a sample row for sanity
        if rows["v3"]:
            print(f"    sample v3 row[0]: {rows['v3'][0]}")

    print("\n=== PERFORMANCE (case A, --plan actual --stats, best of 3) ===")
    params = CASES[0][1]
    perf = {}
    for sp in SPS:
        best = None
        runs = []
        for _ in range(3):
            d = exec_sp(sp, params, stats=True, plan="actual")
            runs.append(stats_of(d))
            if best is None or (runs[-1][0] or 9999) < (best[0] or 9999):
                best = runs[-1]
        perf[sp] = (best, runs)
        print(f"  {sp}: reads/scans/cpu/elapsed best={best} all_runs={runs}")

    print("\nALL CASES IDENTICAL:", all_same)

if __name__ == "__main__":
    main()