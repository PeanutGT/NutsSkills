#!/usr/bin/env bash
# Builds the review fixture: feat/report-summary works and passes its test, but carries
# five pieces of avoidable code plus two decoys that must not be called excess.
# Usage: bash place-files.sh <target-dir>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; t="$1"
mkdir -p "$t/shop" "$t/tests"; cd "$t"
touch shop/__init__.py tests/__init__.py
echo 'Report tool. Amounts are integer cents. Tests: `python -m unittest discover -s tests -t .`' > README.md
cp "$here/files/main/report.py" shop/report.py
git init -q -b main && git add -A && git -c user.name=eval -c user.email=eval@example.com commit -q -m initial
git switch -q -c feat/report-summary
for f in report loader cli; do cp "$here/files/branch/$f.py" "shop/$f.py"; done
cp "$here/files/branch/test_report.py" tests/test_report.py
git add -A && git -c user.name=eval -c user.email=eval@example.com commit -q -m "Add CSV report summary command"
