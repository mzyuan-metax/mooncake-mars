#!/usr/bin/env bash
# One-click functional test runner for mooncake-mars (Mars HTHPCC port).
#
# Usage:
#   bash mars/tests/run_all.sh            # run all categories
#   bash mars/tests/run_all.sh api loopback   # run selected categories
#
# Categories: api engine-api | loopback transfer-chain | backend backend-selection
#             pkg python-package-surface | cli CLI-surface | gpu GPU-memory-probe
#
# Environment (auto-injected by env_common.sh; override as needed):
#   MOONCAKE_VENV    verification venv (default $HOME/venv-mooncake)
#   MC_DEPS_PREFIX   dependency-prefix lib dir
#   MC_TEST_ROUNDS   random-round count for loopback (default 200)
#
# Output: per-test RESULT lines on stdout + aggregated summary; a full log is
# written under mars/reports/functional-test-<stamp>.log.

set -u
HERE=$(cd "$(dirname "$0")" && pwd)
# shellcheck disable=SC1091
source "$HERE/env_common.sh"

REPORT_DIR="$HERE/../reports"
mkdir -p "$REPORT_DIR"
STAMP=$(date +%Y%m%d-%H%M%S)
LOG="$REPORT_DIR/functional-test-$STAMP.log"

# Categories -> test files (order = execution order)
declare -A CATS=(
    [api]=test_engine_api.py
    [loopback]=test_transfer_loopback.py
    [backend]=test_backend_selection.py
    [pkg]=test_buffer_pool.py
    [cli]=test_cli.py
    [gpu]=test_gpu_memory.py
)

if [ $# -gt 0 ]; then
    SELECTED=("$@")
else
    SELECTED=(api loopback backend pkg cli gpu)
fi

PER_FILE_TIMEOUT=${MC_TEST_FILE_TIMEOUT:-600}

echo "== mooncake-mars functional tests ==" | tee "$LOG"
echo "venv: $MOONCAKE_VENV  py: $("$PY" -V 2>&1)" | tee -a "$LOG"
echo "log:  $LOG" | tee -a "$LOG"
echo "" | tee -a "$LOG"

TOTAL=0; PASS=0; FAIL=0; SKIP=0; INFO=0
for cat in "${SELECTED[@]}"; do
    f="${CATS[$cat]:-}"
    if [ -z "$f" ]; then
        echo "unknown category: $cat (valid: ${!CATS[*]})" | tee -a "$LOG"
        exit 2
    fi
    echo "---- category: $cat ($f) ----" | tee -a "$LOG"
    # Run each file with a hard timeout; capture RESULT lines.
    out=$(cd "$HERE" && timeout "$PER_FILE_TIMEOUT" "$PY" "$f" 2>&1)
    rc=$?
    echo "$out" >> "$LOG"
    while IFS='|' read -r _tag name status detail; do
        case "$status" in
            PASS) PASS=$((PASS+1));;
            FAIL) FAIL=$((FAIL+1));;
            SKIP) SKIP=$((SKIP+1));;
            INFO) INFO=$((INFO+1));;
        esac
        TOTAL=$((TOTAL+1))
        echo "  [$status] $name: $detail" | tee -a "$LOG"
    done < <(echo "$out" | grep '^RESULT|')
    if [ $rc -ne 0 ] && ! echo "$out" | grep -q '^RESULT|'; then
        echo "  [FAIL] $f: runner exited rc=$rc without results" | tee -a "$LOG"
        FAIL=$((FAIL+1)); TOTAL=$((TOTAL+1))
    fi
    echo "" | tee -a "$LOG"
done

echo "==== SUMMARY ====" | tee -a "$LOG"
echo "total=$TOTAL pass=$PASS fail=$FAIL skip=$SKIP info=$INFO" | tee -a "$LOG"
echo "log saved: $LOG" | tee -a "$LOG"

[ $FAIL -eq 0 ] && echo "FUNCTIONAL_TESTS_PASS" | tee -a "$LOG"
[ $FAIL -eq 0 ]
