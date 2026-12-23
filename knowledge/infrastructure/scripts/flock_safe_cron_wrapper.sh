#!/usr/bin/env bash
# Production-hardened periodic job wrapper with kernel flock(2) OFD leak protection,
# free-disk preflight gate, and bounded execution timeout.
#
# Key guarantees:
#   1. Non-blocking flock (-n) on FD 9; returns EX_TEMPFAIL (75) when busy so monitoring
#      distinguishes lock-skip from clean success (0) or crash (!=0).
#   2. Never unlinks (rm -f) LOCK_FILE (which would create a second inode and break mutual exclusion).
#   3. Explicitly closes FD 9 (9>&-) for the spawned child tree so background grandchildren
#      cannot inherit the Open File Description and wedge the lock after timeout/exit.
#   4. Enforces MIN_FREE_GB on WORK_MOUNT before starting disk-heavy log extraction/ETL.

set -euo pipefail

LOCK_FILE="${LOCK_FILE:-/run/lock/aiops_periodic_job.lock}"
MAX_SEC="${MAX_SEC:-1800}"
KILL_GRACE_SEC="${KILL_GRACE_SEC:-30}"
WORK_MOUNT="${WORK_MOUNT:-/}"
MIN_FREE_GB="${MIN_FREE_GB:-10}"

if [[ $# -eq 0 ]]; then
    echo "Usage: LOCK_FILE=/run/lock/job.lock MAX_SEC=1800 MIN_FREE_GB=20 $0 <command> [args...]" >&2
    exit 64
fi

avail_kb="$(df -Pk "$WORK_MOUNT" | awk 'NR==2 {print $4}')"
min_kb=$(( MIN_FREE_GB * 1024 * 1024 ))
if [[ -n "$avail_kb" && "$avail_kb" -lt "$min_kb" ]]; then
    echo "[ERROR] Free space on $WORK_MOUNT (${avail_kb} KB) is below MIN_FREE_GB=${MIN_FREE_GB} GB; aborting safely." >&2
    exit 73
fi

exec 9>"$LOCK_FILE"
if ! flock -n 9; then
    echo "[WARN] Lock busy on $LOCK_FILE (active Open File Description held by running instance)." >&2
    exit 75
fi

# Close FD 9 (9>&-) in the child process group so no background child leaks the flock OFD.
timeout --preserve-status -k "${KILL_GRACE_SEC}s" "${MAX_SEC}s" "$@" 9>&-
