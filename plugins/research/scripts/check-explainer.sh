#!/usr/bin/env bash
# Structural check for an HTML explainer built by /research:explain.
# Usage: bash check-explainer.sh <file.html>   (exit 0 = no FAIL)
set -u
f="${1:-}"
[ -f "$f" ] || { echo "usage: $0 <file.html>"; exit 2; }
fails=0; warns=0
fail() { echo "FAIL: $*"; fails=$((fails+1)); }
warn() { echo "WARN: $*"; warns=$((warns+1)); }

html="$(tr '\n' ' ' < "$f")"
pos() { # byte offset of first match of id="$1", or -1
  local p; p="$(printf '%s' "$html" | grep -bo "id=[\"']$1[\"']" | head -1 | cut -d: -f1)"
  echo "${p:--1}"
}

grep -q 'TEMPLATE-SAMPLE' "$f" && fail "template sample marker still present (replace the sample content)"
grep -qi '<meta[^>]*name=["'"'"']viewport' "$f" || fail "missing viewport meta"
grep -qi '<title>[^<]\+</title>' "$f" || fail "missing <title>"
grep -qi 'prefers-color-scheme: *dark' "$f" || warn "no dark-mode styles"

s=$(pos summary); e=$(pos example); d=$(pos details)
[ "$s" -ge 0 ] || fail 'missing section id="summary"'
[ "$e" -ge 0 ] || fail 'missing section id="example"'
[ "$d" -ge 0 ] || fail 'missing section id="details"'
if [ "$s" -ge 0 ] && [ "$e" -ge 0 ] && [ "$d" -ge 0 ]; then
  { [ "$s" -lt "$e" ] && [ "$e" -lt "$d" ]; } || fail "section order must be summary → example → details"
fi

# external resources (page must work offline)
if grep -Eqi '<script[^>]+src=|<link[^>]+rel=["'"'"']?stylesheet|<img[^>]+src=["'"'"']?https?:' "$f"; then
  fail "external script/stylesheet/image found (inline everything)"
fi

# details must be visual: count visual components after #details
if [ "$d" -ge 0 ]; then
  tail="${html:$d}"
  v=$(printf '%s' "$tail" | grep -Eo '<svg|class="[^"]*\b(flow|bars|compare|ba|timeline|cards)\b|<table|<pre' | wc -l)
  [ "$v" -ge 2 ] || fail "#details has $v visual components (need ≥2: svg, flow, bars, table, cards, timeline, ba, pre)"
  # long paragraphs
  long=$(printf '%s' "$tail" | grep -Eo '<p[ >][^<]*' | awk '{ if (length($0) > 400) c++ } END { print c+0 }')
  [ "$long" -eq 0 ] || warn "$long long paragraph(s) in #details — shorten or move into <details>"
fi

# summary should be short
if [ "$s" -ge 0 ] && [ "$e" -gt "$s" ]; then
  sum="${html:$s:$((e-s))}"
  txt=$(printf '%s' "$sum" | sed 's/<[^>]*>//g' | tr -s ' ' | wc -m)
  [ "$txt" -le 900 ] || warn "summary is long ($txt chars) — aim for 3 points + numbers + 1-line conclusion"
fi

echo "---- $fails FAIL, $warns WARN :: $f"
[ "$fails" -eq 0 ]
