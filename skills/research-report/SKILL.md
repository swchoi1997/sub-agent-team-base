---
name: research-report
description: All-in-one research flow — research a problem in depth, save the findings as a Markdown report, then build an easy single-file HTML explainer (summary and example at the top, then short, picture-first details). Use when the user asks to analyze/research a topic and save it as Markdown, to explain a Markdown report as HTML, or both.
argument-hint: "\"<question to research>\" | <path/to/report.md>"
---
# research-report

Input: $ARGUMENTS

Standalone skill: everything it needs is in this skill's folder (the folder containing this
SKILL.md, called `SKILL_DIR` below):
`templates/report.md`, `templates/explainer.html`, `references/html-guidelines.md`,
`scripts/check-explainer.sh`.

Talk to the user in their language (default: the language of the request) and write both files in it.

## Mode
- Input is an existing `.md` path → **explain only**: skip to step 3 with that file.
- Otherwise → **full flow**: steps 0–4. The HTML is always part of the deliverable; never stop after
  the Markdown.
- Empty input → ask for the topic (or a `.md` path) in one question and stop.

## 0. Setup
1. Short kebab-case English slug from the topic (≤ 5 words).
2. Folder `docs/research/<YYYY-MM-DD>-<slug>/` (the user's path if they named one; append `-2`, `-3`,
   … if it exists). Files: `report.md`, `report.html`.

## 1. Research
- If a `deep-research` skill is available (e.g. `anthropic-skills:deep-research`), invoke it with the
  topic and follow it; tell it the result will be saved as a Markdown report, not a chat answer.
- Otherwise: split the question into 3–5 sub-questions and run them in parallel (subagents if
  available, else your own web search / fetches / code reading). Collect claims **with sources**
  (URL, or `path:line` for code). Prefer primary, recent sources and concrete numbers; note
  disagreements.

## 2. Save `report.md`
Follow `SKILL_DIR/templates/report.md`: TL;DR → example → findings → comparison → recommendation →
open questions → sources. Every non-obvious claim cites `[n]`. The Markdown is the full record; it may
be longer than the HTML.

## 3. Build the HTML explainer
Goal: the reader gets it in **30 seconds from the top**, and digs into details through pictures.
1. Read `SKILL_DIR/references/html-guidelines.md` and the whole Markdown. Use only its facts; keep its
   source links.
2. Plan:
   - **Summary** — 3 one-line key points, ≤ 3 key numbers, one-line conclusion.
   - **Example** — one concrete scenario with real values (before/after, input → output,
     walk-through, or ≤ 15-line code).
   - **Details** — 3–6 sections, each = statement-style title + ≤ 3 short sentences + **one visual**
     chosen from the guidelines' table (flow, SVG diagram, bars, comparison table, cards, timeline).
3. Copy `SKILL_DIR/templates/explainer.html` next to the report as `report.html` and fill it. It is a
   filled sample: replace all content, delete unused components, repeat needed ones, and remove the
   `TEMPLATE-SAMPLE` comment. Keep the CSS and class names.
4. Fixed order and ids: `#summary` → `#example` → `#details` → `#sources`. Single file, inline
   CSS/SVG, no external resources, light/dark, readable at 390px. Long text goes into
   `<details><summary>더 보기</summary>…</details>`.

## 4. Check and report
1. `bash SKILL_DIR/scripts/check-explainer.sh <report.html>` → fix every FAIL.
2. If a browser (Playwright) is available, screenshot at 390px and desktop width; fix overflow or
   unreadable diagrams.
3. Reply in ≤ 10 lines: the 3-line summary and both file paths. If an artifact / file-send tool is
   available, offer to publish or send the HTML (send it if the user asked to see it). Do not commit
   unless asked.
