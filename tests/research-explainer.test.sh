#!/usr/bin/env bash
# Tests for plugins/research/scripts/check-explainer.sh
# Usage: bash tests/research-explainer.test.sh   (exit 0 = all pass)
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CHECK="$ROOT/plugins/research/scripts/check-explainer.sh"
TPL="$ROOT/plugins/research/templates/explainer.html"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
pass=0; fail=0
expect() { # $1 = pass|fail, $2 = label, $3 = file
  if bash "$CHECK" "$3" >/dev/null 2>&1; then got=pass; else got=fail; fi
  if [ "$got" = "$1" ]; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL expected=$1 got=$got :: $2"; fi
}
clean="$tmp/clean.html"; sed '/TEMPLATE-SAMPLE/,/-->/d' "$TPL" > "$clean"

expect fail "raw template (sample marker)" "$TPL"
expect pass "template with marker removed" "$clean"
sed 's/id="example"/id="ex"/' "$clean" > "$tmp/a.html";            expect fail "missing #example" "$tmp/a.html"
sed 's/id="summary"/id="tmp"/; s/id="details"/id="summary"/; s/id="tmp"/id="details"/' "$clean" > "$tmp/b.html"
expect fail "details before summary" "$tmp/b.html"
sed 's|</head>|<script src="https://cdn.example.com/x.js"></script></head>|' "$clean" > "$tmp/c.html"
expect fail "external script" "$tmp/c.html"
python3 - "$clean" "$tmp/d.html" <<'PY'
import re,sys
s=open(sys.argv[1]).read(); i=s.index('id="details"'); j=s.index('id="sources"')
open(sys.argv[2],'w').write(s[:i]+'id="details"><h2>x</h2><p>only text</p></section><section '+s[j:])
PY
expect fail "text-only details" "$tmp/d.html"

# standalone skill copies must match the plugin's files
for f in templates/report.md templates/explainer.html references/html-guidelines.md scripts/check-explainer.sh; do
  if cmp -s "$ROOT/plugins/research/$f" "$ROOT/skills/research-report/$f"; then pass=$((pass+1));
  else fail=$((fail+1)); echo "FAIL out of sync: skills/research-report/$f (cp from plugins/research/$f)"; fi
done

echo "research-explainer: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
