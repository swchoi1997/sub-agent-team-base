---
name: report
description: Research a problem in depth, save the findings as a Markdown report, then build an easy HTML explainer from it (summary and example at the top, then short, picture-first details). Use when the user asks to analyze/research a topic and wants the result saved as Markdown and/or explained as an HTML page.
argument-hint: "\"<question or problem to research>\""
---
# /research:report

Topic: $ARGUMENTS

## Context (injected)
- Today: !`date +%F`
- Existing reports: !`ls docs/research 2>/dev/null | tail -5 || true`
- Branch: !`git branch --show-current 2>/dev/null || true`

Talk to the user in their language (default: the language of the topic). Write the report and the HTML
in that same language.

The flow has three fixed steps. Do not skip step 2 or 3 — the HTML is always part of the deliverable.

## 0. Setup
1. If `$ARGUMENTS` is empty, ask for the topic in one question and stop.
2. Make a short kebab-case English slug from the topic (≤ 5 words).
3. Output folder: `docs/research/<YYYY-MM-DD>-<slug>/` (use the user's path instead if they named one).
   If the folder exists, append `-2`, `-3`, ….
4. Files you will create there: `report.md` (step 1–2) and `report.html` (step 3).

## 1. Research
- If the `deep-research` skill is available (e.g. `anthropic-skills:deep-research`), invoke it with the
  topic and follow it. Tell it the final output is a Markdown report you will save — not a chat answer.
- Otherwise research directly: split the question into 3–5 sub-questions, run them in parallel
  (subagents via the Agent tool if available, else your own WebSearch / web fetches / codebase reads),
  and collect claims **with their source URLs or file paths**.
- If the topic is about the current codebase, read the code — sources are `path:line`.
- Prefer primary sources, recent dates, and concrete numbers. Note disagreements between sources.

## 2. Save the Markdown report
Write `report.md` following `${CLAUDE_PLUGIN_ROOT}/templates/report.md`:
- Same section order as the template: TL;DR → example → findings → comparison → recommendation →
  open questions → sources.
- Every non-obvious claim gets a source reference `[n]` that resolves in **Sources**.
- The Markdown is the full record: it may be longer than the HTML. The HTML is the easy version.

## 3. Build the HTML explainer
Run the `/research:explain` procedure on the saved `report.md`
(follow `${CLAUDE_PLUGIN_ROOT}/skills/explain/SKILL.md` from its step 1, with `report.md` as input and
`report.html` as output). Do not invent new facts in the HTML — it only re-presents the report.

## 4. Report back (≤ 10 lines)
- The 3-line summary.
- Paths to `report.md` and `report.html`.
- If an Artifact / file-send tool is available, offer to publish or send `report.html` (or send it
  if the user asked to see it).
- Do not commit unless the user asks.
