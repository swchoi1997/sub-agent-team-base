# HTML explainer guidelines

The page is a **knowledge-base article**: someone should get the answer in one minute from the top,
and be able to go deep through pictures — without walls of text. It must carry **everything** the
report found, re-shaped visually, not a thin digest.

## Page shape (fixed)

```
top bar (title, TOC button on mobile, theme toggle) + reading progress
┌ sidebar TOC (sticky ≥1080px, drawer on mobile)
│ hero       h1 = the answer as a statement · abstract (2–3 sentences) · facts (date, sources,
│            confidence, reading time) · concept map (constellation SVG of 4–7 key concepts)
│ #summary   verdict (1 sentence) · 3 key points with cites · 3 key-figure tiles with meters
│ #example   stepper with real input/output values · before/after
│ #details   one chapter per report Finding (6–10), each = statement title + meta (dimension,
│            confidence) + lead line + ≤3 short sentences + ≥1 visual + optional keypoint + "깊이 읽기"
│ #glossary  every term from the report's glossary
└ #sources   every source from the report, numbered, with 1차/primary tag
```

## Coverage rules (the HTML must not be thinner than the report)
- Every `###` under **Findings** → one `article.chapter` (same order, same claim).
- Every number in TL;DR / key numbers → shown in a figure tile, bar, donut or table.
- Comparison table → `.scorecard` (meters) or `.quadrant`; timeline → `.timeline`;
  case studies → `.tabs` or a chapter of their own; criticism → `.mf` (myth vs fact) or `.keypoint`.
- Every glossary term → `#glossary`, and its first use in a chapter wrapped in `<dfn data-def="…">`.
- Every source → `#sources` with an `id="sN"`, cited inline as `<a class="cite" href="#sN">N</a>`.
- Long evidence, method notes and quotes go into `<details class="deep">` — kept, not deleted.

## Writing rules
- One idea per sentence; ≤ ~60 Korean characters / ~25 English words.
- Paragraphs ≤ 3 sentences. Headings are statements ("캐시가 지연을 70% 줄인다"), not topics.
- Lead with the answer, then the reason. Numbers with units and a citation.
- At most one bold phrase per paragraph. Plain words; define jargon with `<dfn>`.

## Pick the visual by what the content *is*

| Content | Component | Notes |
|---|---|---|
| Concepts and how they relate | constellation SVG (hero) / custom SVG | 4–7 nodes, labels ≤ 3 words |
| Process, pipeline, request path | `.flow` | 3–5 nodes, mark the key step `.key` |
| Step-by-step scenario | `.stepper` with `.io` | real values in `.io` |
| Before vs after | `.ba` | |
| Options × criteria | `.scorecard` (meters) | best row `.best` |
| Trade-off between two axes | `.quadrant` | points via `left`/`bottom` % |
| Magnitudes | `.bars` | `--v` = share of max |
| Parts of a whole | `.donut` + `.legend` | segments via `pathLength=100` |
| Layered system / stack | `.layers` | key layer `.key` |
| History, milestones | `.timeline` | milestones `.key` |
| Misconceptions, critique | `.mf` | |
| Parallel cases / variants | `.tabs` | readable without JS |
| Architecture | inline SVG boxes + labeled arrows | ≤ 7 boxes |
| Code / commands | `<pre><code>` | ≤ 15 lines |

Vary visuals: don't use the same component in more than two consecutive chapters. Prefer a visual
that shows the *mechanism* over one that decorates.

## Design
- Start from `templates/explainer.html` (theme tokens at the top). Keep class names and section ids.
- If the `frontend-design` skill is available, use it for the design pass (see SKILL step); it may
  retune the tokens (palette, type), the hero/concept-map treatment and spacing to fit the topic.
  It must not change the page shape, coverage, ids, or the single-file rule.
- Without it, apply its core ideas yourself: one memorable element (the concept map), everything else
  quiet; colors from 4–6 tokens; no decoration that doesn't encode information; avoid generic AI
  tells (all-caps eyebrow labels, cream + terracotta, identical card grids everywhere, gradient washes).
- Light and dark via tokens (`prefers-color-scheme` + `data-theme` toggle). SVG colors use
  `var(--…)` so both themes work.

## Technical
- Single file: inline CSS/JS/SVG; no external scripts, stylesheets, fonts or images.
- Responsive: no horizontal scroll at 390px; sidebar TOC ≥1080px; check 390 / 820 / 1440 widths.
- Accessible: `lang`, `aria-label` on SVGs, visible focus, `prefers-reduced-motion` respected,
  content readable with JS off (tabs show all panels).
- Run `python3 scripts/check-explainer.py <html> <report.md>`.
