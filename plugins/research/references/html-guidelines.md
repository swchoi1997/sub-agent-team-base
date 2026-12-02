# HTML explainer guidelines

The page is for someone who will **not** read a long report. Short text, big pictures.

## Page shape (fixed)

```
┌ Title (one line) + date / question
├ #summary   3 key points · ≤3 key numbers · one-line conclusion     ← visible without scrolling
├ #example   one concrete scenario (before/after, input→output, steps, code)
├ #details   3–6 sections, each = title + ≤3 sentences + 1 visual
└ #sources   numbered links (small text)
```

## Writing rules
- One idea per sentence. Sentences ≤ ~25 words (Korean: ≤ ~60 characters).
- Paragraphs ≤ 3 sentences. No paragraph longer than the visual next to it.
- Headings are statements, not topics: "캐시가 지연을 70% 줄인다" > "캐시 분석".
- Lead with the answer, then the reason. Numbers with units and a source mark `[n]`.
- Bold at most one phrase per paragraph.
- Anything longer goes into `<details><summary>더 보기</summary>…</details>`.
- No new facts beyond the Markdown report.

## Pick a visual by content

| Section is about… | Use component |
|---|---|
| A process / pipeline / request path | `.flow` (steps with arrows) or SVG boxes-and-arrows |
| Options compared | `.compare` table with ✓ / ✗ / △, or `.cards` side by side |
| Before vs after | `.ba` (two columns) |
| Sizes, shares, benchmarks | `.bars` (horizontal bars, values labeled) |
| Change over time / history | `.timeline` |
| Parts of a system | SVG architecture diagram (boxes, labeled arrows) |
| A list of independent facts | `.cards` grid with an emoji/icon each |
| Code / commands | `<pre><code>` inside `.example`, ≤ 15 lines |
| Risk / caveat | `.callout.warn` |

Every `#details` section must contain at least one of: `svg`, `.flow`, `.bars`, `.compare`, `.ba`,
`.timeline`, `.cards`, `table`, `pre`.

## SVG diagrams
- Inline `<svg viewBox="…" role="img" aria-label="…">`, width 100%, no fixed pixel width.
- Use CSS variables for color (`fill="var(--accent)"`, `stroke="var(--line)"`, text `fill="var(--fg)"`)
  so dark mode works.
- ≤ 7 boxes per diagram, labels ≤ 3 words, every arrow labeled if its meaning isn't obvious.
- Font size in SVG ≥ 12 (viewBox units scaled to ~1:1 at desktop width).

## Technical
- Single file, inline CSS, no external JS/CSS/fonts/images (works offline, can be emailed).
- `<meta name="viewport" content="width=device-width, initial-scale=1">`, no horizontal scroll at 390px.
- Light/dark via `prefers-color-scheme`; colors only through the template's CSS variables.
- `<html lang="ko">` (or the report's language).
