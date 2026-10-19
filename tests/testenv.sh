# Common test environment — source this from test-*.sh scripts
# Usage: source tests/testenv.sh

PYTHON=${PYTHON:-python3}
VD="${VD:-$PYTHON -m visidata --config tests/.visidatarc --visidata-dir tests/.visidata}"
NPROCS=${NPROCS:-$(nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)}
OUTDIR=${OUTDIR:-tests/output}

# macOS ships no timeout(1); coreutils installs it as gtimeout. Empty means
# tests still run, just unbounded -- use as ${TIMEOUT:+$TIMEOUT <secs>}.
if command -v timeout >/dev/null 2>&1; then
    TIMEOUT=timeout
elif command -v gtimeout >/dev/null 2>&1; then
    TIMEOUT=gtimeout
else
    TIMEOUT=""
fi
export NO_COLOR=1
unset ANTHROPIC_API_KEY

# BSD date has no %N, so fall back to whole seconds there
if [ "$(date +%N)" = "N" ]; then
    _now() { date +%s; }
else
    _now() { date +%s.%N; }
fi

# elapsed: seconds (%.1f) since this file was sourced
T_START=$(_now)
elapsed() { awk "BEGIN{printf \"%.1f\", $(_now) - $T_START}"; }

# vd_testtmp: export $VD_TESTTMP, a suite-wide scratch dir removed when the creating script exits
vd_testtmp() {
    [ -n "$VD_TESTTMP" ] && return
    VD_TESTTMP=$(mktemp -d "/tmp/vd-tests-$(date +%Y%m%d-%H%M%S)-XXXXXX") || exit 1
    export VD_TESTTMP
    trap 'rm -rf "$VD_TESTTMP"' EXIT
}
