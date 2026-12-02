---
name: report
description: Research a problem in depth (multi-wave, 15+ sources), save a rich Markdown report, then build a responsive, visual knowledge-base style HTML explainer from it (summary and example first, then one illustrated chapter per finding). Use when the user asks to analyze/research a topic and wants it saved as Markdown and/or explained as an HTML page.
argument-hint: "\"<question or problem to research>\""
---
# /research:report

Topic: $ARGUMENTS

## Context (injected)
- Today: !`date +%F`
- Existing reports: !`ls docs/research 2>/dev/null | tail -5 || true`

Talk to the user in their language (default: the language of the topic); write both files in it.
Three fixed steps — research, Markdown, HTML. Never stop after the Markdown.

## 0. Setup
1. Empty `$ARGUMENTS` → ask for the topic in one question and stop.
2. Slug: short kebab-case English (≤ 5 words). Folder: `docs/research/<YYYY-MM-DD>-<slug>/`
   (the user's path if given; append `-2`, `-3`… if it exists). Files: `report.md`, `report.html`.

## 1. Research — same method everywhere
Follow `${CLAUDE_PLUGIN_ROOT}/references/research-method.md` **in every environment**: Phase 1 plan
(6–10 sub-questions across what / how / why / how much / compared to / in practice / history /
critique / next) → Phase 2 parallel collection → Phase 3 gap check and second wave → Phase 4
synthesis, and meet its minimums (≥ 15 sources, 6–10 findings, ≥ 10 numbers, ≥ 2 cases…).
If a `deep-research` skill is available (e.g. `anthropic-skills:deep-research`) you may use it to run
Phase 2, but Phases 1, 3, 4 and the minimums still apply — it is a helper, not a replacement.
Tell the user in one line when each phase starts (plan → collecting → filling gaps → writing).

## 2. Save `report.md`
Follow `${CLAUDE_PLUGIN_ROOT}/templates/report.md` (TL;DR → big picture → example → glossary →
findings → comparison → timeline → cases → criticism → recommendation → open questions → sources).
Every non-obvious claim cites `[n]`. Before moving on, check the minimums table; list any unmet item
with its reason under **Open questions**.

## 3. Build the HTML explainer
Follow `${CLAUDE_PLUGIN_ROOT}/skills/explain/SKILL.md` from its step 1 with `report.md` as input and
`report.html` as output. The HTML re-presents the report — every finding, number, term and source —
visually; it adds no new facts.

## 4. Report back (≤ 10 lines)
The 3-line summary, counts (sources / findings / chapters), both paths. If an Artifact / file-send
tool is available, offer to publish or send `report.html` (send it if the user asked to see it).
Do not commit unless asked.
