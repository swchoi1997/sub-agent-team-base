---
name: explain
description: Turn a Markdown report into a responsive, visual knowledge-base style HTML page — summary and example at the top, then one illustrated chapter per finding, glossary and sources. Uses the frontend-design skill when available. Use when the user asks to explain a .md file as HTML or wants a visual HTML version of a report.
argument-hint: "<path/to/report.md> [output.html]"
---
# /research:explain

Arguments: $ARGUMENTS

Goal: the reader gets the answer in **one minute from the top**, then goes deep through pictures.
The page carries everything in the report — re-shaped visually, never a thin digest.
Write in the report's language.

## 1. Input
- Input = first argument (`.md`). Output = second argument, else the same path with `.html`.
- No argument → newest `docs/research/*/report.md`; none → ask for the path and stop.
- Read the whole Markdown and `${CLAUDE_PLUGIN_ROOT}/references/html-guidelines.md`.

## 2. Content plan (write it down before any HTML)
Make a coverage map from the report, following the guidelines' coverage rules:
- hero: answer-as-statement title, 2–3 sentence abstract, facts, 4–7 concepts for the concept map;
- summary: verdict, 3 points (with cites), 3 key figures;
- example: stepper steps with real values, before/after;
- **one chapter per Finding**: title, dimension, confidence, lead line, ≤ 3 sentences, chosen visual
  (from the guidelines' table — vary types), keypoint, what goes into "깊이 읽기";
- where each comparison / timeline / case / criticism / number lands; glossary; sources.

## 3. Design pass
- If the `frontend-design` skill is available (any namespace, e.g. `frontend-design`,
  `anthropics:frontend-design`), **invoke it** with this brief: "single-file knowledge-base article
  explaining <topic> for <audience>; deep, scholarly feel; must keep the page shape, section ids,
  component classes and single-file rule from the template; retune the theme tokens, typography,
  hero and concept-map treatment to fit the topic." Follow its plan → review → build process.
- Otherwise use the template's theme as is, applying the guidelines' Design section.

## 4. Build
- Copy `${CLAUDE_PLUGIN_ROOT}/templates/explainer.html` and fill it. It is a filled sample: replace
  all content and every sample number/source, delete unused components, repeat needed ones, update
  the TOC to match the chapters, and remove the `TEMPLATE-SAMPLE` comment.
- Order and ids: hero → `#summary` → `#example` → `#details` (`article.chapter` × N) → `#glossary` →
  `#sources`. Single file, inline CSS/JS/SVG, no external resources, light/dark, responsive.

## 5. Check
1. `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/check-explainer.py <output.html> <report.md>` → fix every
   FAIL, and WARNs where reasonable.
2. If a browser is available (Playwright), screenshot at 390, 820 and 1440px widths (light and dark)
   and look at them: fix horizontal scroll, overlapping labels, unreadable SVG text, empty areas.

## 6. Report back
Output path, the 3-line summary, chapter count. If an Artifact / file-send tool is available, offer
to publish or send the HTML (send it if the user asked to see it).
