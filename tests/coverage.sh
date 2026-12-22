#!/usr/bin/env bash
# The suite under coverage, combined and reported; exits non-zero if the tests fail or LINE coverage of gvrun is
# below 90 % (R15.2). coverage (7.10 or later) is development only, installed outside the repo:
#   PYTHON=/path/to/venv/bin/python bash tests/coverage.sh
# The whole output goes to $COVERAGE_LOG (default: a new file under $TMPDIR); data files go to a temporary directory,
# so nothing is written in the tree. The options of the run are in .coveragerc.
set -u
min=90
root="$(cd "$(dirname "$0")/.." && pwd)" || exit 2
py="${PYTHON:-python3}"
case "$py" in /*) ;; */*) py="$PWD/$py" ;; esac  # a relative path is the caller's, not the root's

if ! "$py" -c 'import sys, coverage; sys.exit(coverage.version_info < (7, 10))' >/dev/null 2>&1; then
  echo "coverage.sh: coverage 7.10 or later is missing in '$py'. Install it outside the repo and pass PYTHON:" >&2
  echo "  python3 -m venv /tmp/gvrun-cov && /tmp/gvrun-cov/bin/pip install coverage" >&2
  echo "  PYTHON=/tmp/gvrun-cov/bin/python bash tests/coverage.sh" >&2
  exit 2
fi

if [ -n "${COVERAGE_LOG:-}" ]; then
  log="$COVERAGE_LOG"
  case "$log" in /*) ;; *) log="$PWD/$log" ;; esac
else
  log="$(mktemp "${TMPDIR:-/tmp}/gvrun-coverage.XXXXXX")" || exit 2
fi
: > "$log" || { echo "coverage.sh: cannot write the log $log" >&2; exit 2; }
work="$(mktemp -d "${TMPDIR:-/tmp}/gvrun-coverage-data.XXXXXX")" || exit 2
trap 'rm -rf "$work"' EXIT
# Absolute: the child processes of the tests run in other directories.
export COVERAGE_FILE="$work/.coverage"
cd "$root" || exit 2

echo "coverage.sh: whole output in $log"
status=0
"$py" -m coverage run -m unittest discover -s tests >>"$log" 2>&1 </dev/null \
  || { echo "coverage.sh: the tests FAILED" | tee -a "$log"; status=1; }
"$py" -m coverage combine >>"$log" 2>&1 \
  || { echo "coverage.sh: 'coverage combine' FAILED" | tee -a "$log"; status=1; }
if "$py" -m coverage report >"$work/report.txt" 2>&1; then
  cat "$work/report.txt"
else
  echo "coverage.sh: 'coverage report' FAILED" | tee -a "$log"
  status=1
fi
cat "$work/report.txt" >>"$log"

# Lines only, from the totals: coverage's own `fail_under` mixes lines and branches when `branch` is on.
if "$py" -m coverage json -o "$work/coverage.json" >>"$log" 2>&1; then
  "$py" - "$work/coverage.json" "$min" >"$work/lines.txt" 2>&1 <<'PY' || status=1
import json
import sys

path, minimum = sys.argv[1], int(sys.argv[2])
try:
    with open(path, encoding="utf-8") as f:
        totals = json.load(f)["totals"]
    covered, total = totals["covered_lines"], totals["num_statements"]
    if type(covered) is not int or type(total) is not int or not 0 <= covered <= total or total == 0:
        raise ValueError("covered_lines=%r, num_statements=%r" % (covered, total))
except Exception as e:
    sys.exit("coverage.sh: unreadable coverage report: %r" % e)
# Truncated, never rounded up: 89.999 % must not read as 90.00 %.
line = "coverage.sh: line coverage %.2f %% (%d of %d lines)" % (covered * 10000 // total / 100, covered, total)
if covered * 100 < minimum * total:
    sys.exit("%s is below the minimum of %d %%" % (line, minimum))
print("%s, minimum %d %%" % (line, minimum))
PY
  cat "$work/lines.txt" | tee -a "$log"
else
  echo "coverage.sh: 'coverage json' FAILED, no report to check" | tee -a "$log"
  status=1
fi
exit "$status"
