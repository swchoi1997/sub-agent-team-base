#!/usr/bin/env bash
# Tests for plugins/research/scripts/check-explainer.py and standalone-skill sync.
# Usage: bash tests/research-explainer.test.sh   (exit 0 = all pass)
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CHECK="$ROOT/plugins/research/scripts/check-explainer.py"
TPL="$ROOT/plugins/research/templates/explainer.html"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
pass=0; fail=0
expect() { # $1 = pass|fail, $2 = label, $3.. = args
  local want="$1" label="$2"; shift 2
  if python3 "$CHECK" "$@" >/dev/null 2>&1; then got=pass; else got=fail; fi
  if [ "$got" = "$want" ]; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL expected=$want got=$got :: $label"; fi
}
clean="$tmp/clean.html"; sed '/TEMPLATE-SAMPLE/,/-->/d' "$TPL" > "$clean"

expect fail "raw template (sample marker)" "$TPL"
expect pass "template with marker removed" "$clean"
sed 's/id="example"/id="ex"/' "$clean" > "$tmp/a.html";  expect fail "missing #example" "$tmp/a.html"
sed 's/id="summary"/id="tmp"/; s/id="details"/id="summary"/; s/id="tmp"/id="details"/' "$clean" > "$tmp/b.html"
expect fail "details before summary" "$tmp/b.html"
sed 's|</head>|<script src="https://cdn.example.com/x.js"></script></head>|' "$clean" > "$tmp/c.html"
expect fail "external script" "$tmp/c.html"
python3 - "$clean" "$tmp/d.html" <<'PY'
import re,sys
s=open(sys.argv[1]).read()
s=re.sub(r'(<article class="chapter" id="c6">).*?(</article>)', r'\1<h3>text only</h3><p>no visual here</p>\2', s, flags=re.S)
open(sys.argv[2],'w').write(s)
PY
expect fail "chapter without visual" "$tmp/d.html"

# coverage against a report
cat > "$tmp/r.md" <<'MD'
# t
## Glossary
| Term | Meaning |
|---|---|
| 임베딩 | x |
## Findings
### 1. a
### 2. b
### 3. c
## Sources
1. a
2. b
MD
expect pass "covers a 3-finding report" "$clean" "$tmp/r.md"
python3 -c "print('\n'.join(['### x']*9))" > "$tmp/more.txt"
sed "/^### 3. c/r $tmp/more.txt" "$tmp/r.md" > "$tmp/r2.md"
expect fail "fewer chapters than findings" "$clean" "$tmp/r2.md"
python3 -c "print('\n'.join(f'{i}. s' for i in range(3,20)))" >> "$tmp/r.md"
expect fail "fewer sources than report" "$clean" "$tmp/r.md"

# standalone skill copies must match the plugin's files
for f in templates/report.md templates/explainer.html references/html-guidelines.md references/research-method.md scripts/check-explainer.py; do
  if cmp -s "$ROOT/plugins/research/$f" "$ROOT/skills/research-report/$f"; then pass=$((pass+1));
  else fail=$((fail+1)); echo "FAIL out of sync: skills/research-report/$f (cp from plugins/research/$f)"; fi
done

echo "research-explainer: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
