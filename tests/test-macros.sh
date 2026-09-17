#!/usr/bin/env bash
# Test replaying macros  #1652
source tests/testenv.sh
mkdir -p $OUTDIR
VD_DATA_DIR=tests/xdg/data/visidata XDG_CONFIG_HOME=tests/xdg/config \
    $VD --batch -p tests/macros/test_macro.vd --output $OUTDIR/test_macro.tsv
if ! diff tests/macros/golden/test_macro.tsv $OUTDIR/test_macro.tsv; then
    echo "FAIL: test_macro"
    exit 1
fi
echo "1 passed in $(elapsed)s"
