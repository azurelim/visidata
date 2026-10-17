#!/usr/bin/env bash
# Run test scripts with labeled output
# Usage: test-all.sh [test scripts...]

source tests/testenv.sh
vd_testtmp
# PYTHONFAULTHANDLER: SIGABRT → all-thread traceback dump
export PYTHON VD NPROCS OUTDIR PYTHONFAULTHANDLER=1

TEST_TIMEOUT=${TEST_TIMEOUT:-120}

# ABRT rather than TERM so PYTHONFAULTHANDLER dumps every thread on a hang
if [ -n "$TIMEOUT" ]; then
    RUN=("$TIMEOUT" --signal=ABRT --kill-after=5 "$TEST_TIMEOUT")
else
    echo "note: no timeout(1) found; hung tests will not be bounded" >&2
    RUN=()
fi

FAILED=""
N=0

if [ $# -eq 0 ]; then
    set -- tests/test-*.sh
fi

for t in "$@"; do
    name=$(basename "$t" .sh)
    N=$((N + 1))
    "${RUN[@]}" "$t" 2>&1 | sed -u "s/^/$name: /"
    rc=${PIPESTATUS[0]}
    if [ $rc -eq 124 ] || [ $rc -eq 137 ]; then
        echo "FAIL: $name (timed out after ${TEST_TIMEOUT}s)"
        FAILED="$FAILED $name"
    elif [ $rc -ne 0 ]; then
        echo "FAIL: $name"
        FAILED="$FAILED $name"
    fi
done

NF=$(echo $FAILED | wc -w)
NP=$((N - NF))
if [ -n "$FAILED" ]; then
    echo ""
    echo "FAILED:$FAILED"
    echo "FAIL: $NP/$N tests passed"
    exit 1
else
    echo "PASS: $NP/$N tests passed"
fi
