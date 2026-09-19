#!/usr/bin/env bash
# Ensure VisiData starts and can open a directory
source tests/testenv.sh
set -e   # without this the echo below reports a pass whatever vd did

VERSION=$($VD --version)
$VD -f dir . --batch -o /dev/null
echo "$VERSION; 1 passed in $(elapsed)s"
