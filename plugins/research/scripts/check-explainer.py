#!/usr/bin/env python3
"""Structural check for an HTML explainer built by the research skills.

Usage: python3 check-explainer.py <file.html> [report.md]
Exit 0 = no FAIL. With report.md, also checks the HTML covers the report
(one chapter per Finding, every source and glossary term carried over).
"""
import re
import sys

VISUAL = re.compile(
    r'<svg|<table|<pre|class="[^"]*\b(flow|stepper|ba|scorecard|quadrant|bars|donut|layers|timeline|mf|tabs|figures)\b'
)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    html = open(sys.argv[1], encoding="utf-8").read()
    md = open(sys.argv[2], encoding="utf-8").read() if len(sys.argv) > 2 else None
    fails, warns = [], []

    if "TEMPLATE-SAMPLE" in html:
        fails.append("template sample marker still present (replace the sample content)")
    if not re.search(r'<meta[^>]*name=["\']viewport', html, re.I):
        fails.append("missing viewport meta")
    if not re.search(r"<title>[^<]+</title>", html, re.I):
        fails.append("missing <title>")
    if "prefers-color-scheme" not in html:
        warns.append("no dark-mode styles")

    pos = {}
    for sid in ("summary", "example", "details", "sources"):
        m = re.search(rf'id=["\']{sid}["\']', html)
        pos[sid] = m.start() if m else -1
        if not m:
            (fails if sid != "sources" else warns).append(f'missing section id="{sid}"')
    if min(pos["summary"], pos["example"], pos["details"]) >= 0 and not (
        pos["summary"] < pos["example"] < pos["details"]
    ):
        fails.append("section order must be summary -> example -> details")

    if re.search(r'<script[^>]+src=|<link[^>]+rel=["\']?stylesheet|<img[^>]+src=["\']?https?:|@import', html, re.I):
        fails.append("external script/stylesheet/image found (inline everything)")

    chapters = re.split(r'<article[^>]*class="[^"]*\bchapter\b', html)[1:]
    chapters = [c.split("</article>")[0] for c in chapters]
    if len(chapters) < 3:
        fails.append(f'only {len(chapters)} article.chapter in #details (need >= 3; one per report Finding)')
    for i, c in enumerate(chapters, 1):
        title = re.sub(r"<[^>]+>", "", (re.search(r"<h3[^>]*>(.*?)</h3>", c, re.S) or [None, f"#{i}"])[1]).strip()
        if not VISUAL.search(c):
            fails.append(f"chapter {i} ({title[:30]}) has no visual component")
        for p in re.findall(r"<p[^>]*>(.*?)</p>", c, re.S):
            if len(re.sub(r"<[^>]+>", "", p)) > 320 and "<details" not in c[: c.find(p)][-200:]:
                warns.append(f"chapter {i}: long paragraph — shorten or move into <details class=\"deep\">")
                break

    kinds = set(m.group(1) for m in VISUAL.finditer("".join(chapters)) if m.group(1))
    if chapters and len(kinds) < min(4, len(chapters)):
        warns.append(f"only {len(kinds)} visual component types across chapters — vary them")

    if pos["summary"] >= 0 and pos["example"] > pos["summary"]:
        text = re.sub(r"<[^>]+>", " ", html[pos["summary"]:pos["example"]])
        if len(" ".join(text.split())) > 1000:
            warns.append("summary is long — verdict + 3 points + 3 figures")

    if md:
        fsec = re.search(r"^## Findings\s*$(.*?)(?=^## )", md, re.S | re.M)
        n_find = len(re.findall(r"^### ", fsec.group(1), re.M)) if fsec else 0
        if n_find and len(chapters) < n_find:
            fails.append(f"report has {n_find} findings but HTML has {len(chapters)} chapters")
        ssec = re.search(r"^## Sources\s*$(.*)", md, re.S | re.M)
        n_src = len(re.findall(r"^\s*\d+\.\s", ssec.group(1), re.M)) if ssec else 0
        h_src = len(re.findall(r'<li[^>]*id=["\']s\d+', html))
        if n_src and h_src < n_src:
            fails.append(f"report has {n_src} sources but #sources lists {h_src} (need id=\"sN\" each)")
        gsec = re.search(r"^## Glossary\s*$(.*?)(?=^## )", md, re.S | re.M)
        if gsec:
            terms = [t.strip() for t in re.findall(r"^\|\s*([^|]+?)\s*\|", gsec.group(1), re.M)]
            terms = [t for t in terms if t and not set(t) <= set("-: ") and t.lower() not in ("term", "용어")]
            missing = [t for t in terms if t not in html]
            if missing:
                warns.append("glossary terms missing from HTML: " + ", ".join(missing[:8]))

    for f in fails:
        print("FAIL:", f)
    for w in warns:
        print("WARN:", w)
    print(f"---- {len(fails)} FAIL, {len(warns)} WARN :: {sys.argv[1]} ({len(chapters)} chapters)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
