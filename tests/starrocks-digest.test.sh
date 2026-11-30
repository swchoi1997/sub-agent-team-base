#!/usr/bin/env bash
# Tests for plugins/starrocks/skills/analyze-plan/scripts/sr_digest.py
# Usage: bash tests/starrocks-digest.test.sh   (exit 0 = all pass)
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIGEST="$ROOT/plugins/starrocks/skills/analyze-plan/scripts/sr_digest.py"
FX="$ROOT/tests/fixtures/starrocks"
pass=0; fail=0

check() { # $1 = fixture, $2 = expected kind, then grep patterns that must appear
  f="$1"; kind="$2"; shift 2
  out="$(python3 "$DIGEST" "$FX/$f" 2>&1)"
  if printf '%s' "$out" | grep -q "\[sr_digest\] kind=$kind"; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL $f: kind != $kind"; fi
  for p in "$@"; do
    if printf '%s' "$out" | grep -qF -- "$p"; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL $f: missing '$p'"; fi
  done
}

check explain.txt explain \
  "NO-PARTITION-PRUNING: scan 0 on lineitem" \
  "STATS?: scan 1 on orders" \
  "CHECK-BROADCAST: join 3" \
  "| 1 | OlapScanNode | orders | 1/12 |"

check explain_verbose.txt verbose \
  "PREAGG-OFF: scan 1 on t1" \
  "STATS-UNKNOWN: scan 1 on t1" \
  "INNER JOIN (PARTITIONED)" \
  "| 6 | OlapScanNode | t0 | 3/30 |"

check explain_analyze.txt analyze \
  "HOTSPOT: OLAP_SCAN (id=0)" \
  "ESTIMATE-ERROR: EXCHANGE (id=2)" \
  "Top Most Time-consuming Nodes"

check profile.txt profile \
  "SCAN-BOUND" \
  "TIME-SKEW: OLAP_SCAN (node 0)" \
  "ROW-SKEW: OLAP_SCAN (node 0)" \
  "BIG-BROADCAST: node 3" \
  "PREAGG-INEFFECTIVE: node 5" \
  "LATE-FILTER: OLAP_SCAN node 1" \
  "| 3 | HASH_JOIN_PROBE, HASH_JOIN_BUILD |" \
  "HASH_JOIN (id=3)"

# mysql client table borders and escaped newlines are normalised
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
python3 - "$FX/profile.txt" "$tmp" <<'PY'
import sys
src = open(sys.argv[1]).read()
open(sys.argv[2] + "/escaped.txt", "w").write(src.replace("\n", "\\n"))
w = max(len(l) for l in src.split("\n"))
lines = ["+" + "-" * (w + 2) + "+", "| get_query_profile('x')" + " " * (w - 21) + " |", "+" + "-" * (w + 2) + "+"]
lines += ["| " + l.ljust(w) + " |" for l in src.split("\n")]
open(sys.argv[2] + "/bordered.txt", "w").write("\n".join(lines) + "\n")
PY
for v in escaped bordered; do
  out="$(python3 "$DIGEST" "$tmp/$v.txt" 2>&1)"
  if printf '%s' "$out" | grep -q "BIG-BROADCAST: node 3"; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL $v profile not parsed"; fi
done

# Windows: UTF-16 (PowerShell '>') with CRLF, cp949 file, cp949 console
python3 - "$FX" "$tmp" <<'PY'
import sys
fx, out = sys.argv[1], sys.argv[2]
src = open(fx + "/profile.txt", encoding="utf-8").read()
open(out + "/u16.txt", "w", encoding="utf-16").write(src.replace("\n", "\r\n"))
open(out + "/cp949.txt", "wb").write(("-- 한글 주석\n" + open(fx + "/explain.txt", encoding="utf-8").read()).encode("cp949"))
PY
if PYTHONIOENCODING=cp949 python3 "$DIGEST" "$tmp/u16.txt" 2>&1 | grep -q "BIG-BROADCAST: node 3"; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL utf-16 profile"; fi
if PYTHONIOENCODING=cp949 python3 "$DIGEST" "$tmp/cp949.txt" 2>&1 | grep -q "NO-PARTITION-PRUNING"; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL cp949 explain"; fi

# stdin + unknown input
if python3 "$DIGEST" < "$FX/explain.txt" 2>&1 | grep -q "kind=explain"; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL stdin"; fi
if echo "hello" | python3 "$DIGEST" >/dev/null 2>&1; then fail=$((fail+1)); echo "FAIL unknown input should exit non-zero"; else pass=$((pass+1)); fi

echo "pass=$pass fail=$fail"
[ "$fail" -eq 0 ]
