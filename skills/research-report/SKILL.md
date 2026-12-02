---
name: research-report
description: All-in-one research flow — research a problem in depth (multi-wave, 15+ sources), save a rich Markdown report, then build a responsive, visual knowledge-base style HTML explainer (summary and example first, then one illustrated chapter per finding). Uses the frontend-design skill when available. Use when the user asks to analyze/research a topic and save it as Markdown, to explain a Markdown report as HTML, or both.
argument-hint: "\"<question to research>\" | <path/to/report.md>"
---
# research-report

Input: $ARGUMENTS

Standalone skill: everything it needs is in this skill's folder (the folder containing this
SKILL.md, called `SKILL_DIR` below): `references/research-method.md`, `templates/report.md`,
`references/html-guidelines.md`, `templates/explainer.html`, `scripts/check-explainer.py`.

Talk to the user in their language (default: the language of the request); write both files in it.

## Mode
- Input is an existing `.md` path → **explain only**: steps 3–5 with that file.
- Otherwise → **full flow**: steps 0–5. Never stop after the Markdown.
- Empty input → ask for the topic (or a `.md` path) in one question and stop.

## 0. Setup
Slug: short kebab-case English (≤ 5 words). Folder `docs/research/<YYYY-MM-DD>-<slug>/` (the user's
path if given; append `-2`, `-3`… if it exists). Files: `report.md`, `report.html`.

## 1. Research — same method everywhere
Follow `SKILL_DIR/references/research-method.md` **in every environment**: Phase 1 plan (6–10
sub-questions across what / how / why / how much / compared to / in practice / history / critique /
next) → Phase 2 parallel collection → Phase 3 gap check and second wave → Phase 4 synthesis, and meet
its minimums (≥ 15 sources, 6–10 findings, ≥ 10 numbers, ≥ 2 cases…).
If a `deep-research` skill is available you may use it to run Phase 2, but Phases 1, 3, 4 and the
minimums still apply. Tell the user in one line when each phase starts.

## 2. Save `report.md`
Follow `SKILL_DIR/templates/report.md`. Every non-obvious claim cites `[n]`. Check the minimums;
list unmet items with reasons under **Open questions**.

## 3. Plan the HTML
Read `SKILL_DIR/references/html-guidelines.md` and the whole Markdown. Write a coverage map:
hero (answer-as-statement title, abstract, facts, 4–7 concepts for the concept map) · summary
(verdict, 3 cited points, 3 key figures) · example (stepper with real values, before/after) ·
**one chapter per Finding** (title, dimension, confidence, lead, ≤ 3 sentences, a visual chosen from
the guidelines' table — vary types, keypoint, "깊이 읽기") · where every comparison / timeline / case /
criticism / number lands · glossary · sources. The HTML adds no new facts.

## 4. Design and build
- If the `frontend-design` skill is available (any namespace), **invoke it** with this brief:
  "single-file knowledge-base article explaining <topic> for <audience>; deep, scholarly feel; must
  keep the page shape, section ids, component classes and single-file rule from the template; retune
  the theme tokens, typography, hero and concept-map treatment to fit the topic." Follow its process.
  Otherwise use the template's theme, applying the guidelines' Design section.
- Copy `SKILL_DIR/templates/explainer.html` next to the report as `report.html` and fill it. It is a
  filled sample: replace all content and sample numbers/sources, delete unused components, repeat
  needed ones, update the TOC, remove the `TEMPLATE-SAMPLE` comment.
- Order and ids: hero → `#summary` → `#example` → `#details` (`article.chapter` × N) → `#glossary` →
  `#sources`. Single file, inline CSS/JS/SVG, no external resources, light/dark, responsive.

## 5. Check and report
1. `python3 SKILL_DIR/scripts/check-explainer.py <report.html> <report.md>` → fix every FAIL.
2. If a browser (Playwright) is available, screenshot at 390 / 820 / 1440px (light and dark) and fix
   horizontal scroll, overlapping labels, unreadable SVG text.
3. Reply in ≤ 10 lines: 3-line summary, counts (sources / findings / chapters), both paths. If an
   artifact / file-send tool is available, offer to publish or send the HTML. Do not commit unless asked.
