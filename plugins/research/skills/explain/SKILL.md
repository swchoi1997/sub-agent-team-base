---
name: explain
description: Turn a Markdown report or analysis into an easy single-file HTML explainer — summary and example at the top, then details explained with short sentences and diagrams. Use when the user asks to explain a .md file as HTML, or to make a visual/easy HTML version of a report.
argument-hint: "<path/to/report.md> [output.html]"
---
# /research:explain

Arguments: $ARGUMENTS

Goal: a reader understands the report in **30 seconds from the top of the page**, and can dig into
details with pictures, not walls of text. Write in the report's language.

## 1. Input
- Input = first argument (a `.md` path). Output = second argument, else the same path with `.html`.
- No argument → use the newest `docs/research/*/report.md`; none → ask for the path and stop.
- Read the whole Markdown file. Use only its content (no new facts). Keep its source links.

## 2. Plan the page (before writing HTML)
Read `${CLAUDE_PLUGIN_ROOT}/references/html-guidelines.md`, then decide:
1. **Summary** — 3 key points (one line each) + up to 3 key numbers + one-line conclusion.
2. **Example** — one concrete scenario that shows the main idea working (before/after, a mini
   walk-through, a sample input → output, or a code snippet). Real values, not placeholders.
3. **Details** — 3–6 sections. For each: a title, ≤ 3 short sentences, and **one visual**
   (diagram, flow, comparison table, bar, timeline, card grid). Pick the visual type from the
   guidelines' table by what the section is about.

## 3. Write the HTML
- Copy `${CLAUDE_PLUGIN_ROOT}/templates/explainer.html` and fill it. Keep its CSS and component
  classes; delete components you don't use; repeat ones you need.
- Fixed section order, with these ids: `#summary` → `#example` → `#details` (→ optional `#sources`).
  Nothing substantive goes above `#summary` except the title line.
- Single self-contained file: inline CSS/SVG, no external scripts, fonts or images. Works offline,
  light and dark mode, readable on a phone.
- Long explanations from the Markdown go inside `<details>` ("더 보기" / "More") so the default view
  stays short.

## 4. Check
Run `bash ${CLAUDE_PLUGIN_ROOT}/scripts/check-explainer.sh <output.html>` and fix every FAIL.
If a browser is available (Playwright), take one screenshot at phone width (390px) and one at desktop
width, look at them, and fix overflow or unreadable diagrams.

## 5. Report back
Output path + the 3-line summary. If an Artifact / file-send tool is available, offer to publish or
send the HTML (send it if the user asked to see it).
