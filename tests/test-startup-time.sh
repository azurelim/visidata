#!/usr/bin/env bash
# Guard startup time  #2216
# features/ is auto-imported, so a costly import there shows up here.
source tests/testenv.sh

# elapsed() in testenv.sh falls back to whole seconds on BSD date, too coarse
# for a ~150ms startup; $PYTHON is always present and gives sub-millisecond.
now() { $PYTHON -c 'import time; print(time.time())'; }

MAX_MS=${STARTUP_MAX_MS:-400}
RUNS=${STARTUP_RUNS:-3}

# Take the fastest run. A real regression raises the floor, while load on a
# busy machine only ever adds time -- measuring once turns that into a flake.
ms=""
for _ in $(seq "$RUNS"); do
    t0=$(now)
    $VD -b -N -p dev/quit.vdx
    rc=$?
    t1=$(now)

    if [ $rc -ne 0 ]; then
        echo "FAIL: vd exited $rc during startup"
        exit 1
    fi

    this=$($PYTHON -c "print(int(($t1 - $t0) * 1000))")
    if [ -z "$ms" ] || [ "$this" -lt "$ms" ]; then
        ms=$this
    fi
done
rev=$(git rev-parse --short HEAD 2>/dev/null || echo unknown)
py=$($PYTHON -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')

if [ "$ms" -gt "$MAX_MS" ]; then
    echo "FAIL: startup took ${ms}ms, over the ${MAX_MS}ms budget ($rev py$py)"
    echo "      raise STARTUP_MAX_MS to override on a slow machine"
    exit 1
fi

echo "startup: ${ms}ms of ${MAX_MS}ms (best of $RUNS, $rev py$py); 1 passed in $(elapsed)s"
