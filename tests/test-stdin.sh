#!/usr/bin/env bash
# Test stdin handling: data, replay from file, replay via /dev/stdin under tty
source tests/testenv.sh
set -e
mkdir -p $OUTDIR
# --overwrite=n below refuses leftovers, so this must be repeatable
rm -f $OUTDIR/stdin.tsv $OUTDIR/stdin-replay.tsv $OUTDIR/play-stdin-tty.tsv $OUTDIR/stdout-arrow.tsv

# a) data via stdin: #1978
seq 10000 | $VD -f txt --overwrite=n --batch --output $OUTDIR/stdin.tsv
diff tests/golden/stdin.tsv $OUTDIR/stdin.tsv

# b) data via stdin, replay from file
printf '{"a":1}\n{"a":2}\n' | $VD -f jsonl -p dev/test-stdin-replay.vdx --batch -N -o $OUTDIR/stdin-replay.tsv
diff tests/golden/stdin-replay.tsv $OUTDIR/stdin-replay.tsv

# c) replay via /dev/stdin under tty: script(1) gives a controlling tty so
# duptty() actually redirects fd 0 (else bug is masked)
# inner shell is /bin/sh, so use `<` not `<<<`
TTYCMD="$VD tests/data1.tsv --play /dev/stdin --batch -N -o $OUTDIR/play-stdin-tty.tsv < dev/test-play-stdin-tty.vdx"
# `|| true`: allocating the pty occasionally fails when the suite is loaded, and
# set -e would make that fatal. The diff below is the real assertion -- the
# output file was removed above, so a genuinely failed run still gets caught.
if [ "$(uname)" = Darwin ]; then  # BSD script takes the command positionally
    ${TIMEOUT:+$TIMEOUT 10} script -q /dev/null sh -c "$TTYCMD" > /dev/null || true
else                              # GNU script takes it with -c
    ${TIMEOUT:+$TIMEOUT 10} script -q -c "$TTYCMD" /dev/null > /dev/null || true
fi
diff tests/golden/play-stdin-tty.tsv $OUTDIR/play-stdin-tty.tsv

# d) binary saver to stdout, loaded back from stdin: Path('-').open_bytes('w')
# returned a bare fd, so every binary save to `-o -` raised TypeError
if $PYTHON -c 'import pyarrow' 2>/dev/null; then
    $VD tests/data1.tsv --batch -N --save-filetype arrow -o - | $VD -f arrow - --batch -N -o $OUTDIR/stdout-arrow.tsv
    diff tests/data1.tsv $OUTDIR/stdout-arrow.tsv
fi

echo "all stdin tests passed in $(elapsed)s"
