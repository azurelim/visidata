#!/usr/bin/env bash
# Run perf tests and report wall time  #2369
source tests/testenv.sh
vd_testtmp

# /usr/bin/time -f is GNU-only; $PYTHON is portable and sub-millisecond
now() { $PYTHON -c 'import time; print(time.time())'; }

N=0
FAILED=""
TIMES=""
for i in tests/*-perf.vd*; do
    testname=$(basename "$i" | sed 's/\.vd.*//')

    t0=$(now)
    $VD --batch --play "$i" -o /dev/null
    rc=$?
    t1=$(now)

    if [ $rc -ne 0 ]; then
        echo "FAIL: $testname exited $rc"
        FAILED="$FAILED $testname"
        continue
    fi

    secs=$($PYTHON -c "print('%.2f' % ($t1 - $t0))")
    TIMES="$TIMES${TIMES:+, }$testname: ${secs}s"
    N=$((N + 1))
done

if [ -n "$FAILED" ]; then
    echo "FAILED:$FAILED"
    exit 1
fi

echo "$TIMES; $N passed in $(elapsed)s"
