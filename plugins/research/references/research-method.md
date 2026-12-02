# Research method (rich mode)

Goal: a report someone could learn the topic from — mechanisms, numbers, cases, history, criticism —
not a thin summary of the first few search results. Follow all four phases. If a `deep-research`
skill is available you may use it to run Phase 2, but Phases 1, 3, 4 and the minimums still apply.

## Minimums (check before writing the report)

| Item | Web topic | Codebase topic |
|---|---|---|
| Distinct sources | ≥ 15 (≥ 5 primary: papers, official docs, specs, filings, datasets) | ≥ 10 files / docs, cited as `path:line` |
| Findings (report `###` under Findings) | 6–10 | 5–8 |
| Concrete numbers with units + source | ≥ 10 | ≥ 5 (sizes, counts, timings, versions) |
| Case studies / real examples | ≥ 2 | ≥ 2 (real call paths, real data) |
| Glossary terms | ≥ 6 | ≥ 4 |
| Counter-evidence / criticism | ≥ 1 section | ≥ 1 (risks, tech debt) |

If a minimum can't be met, say so in **Open questions** with the reason (topic too new, paywalled…).

## Phase 1 — Scope and plan
1. Restate the question in one line and list what a reader must walk away knowing.
2. Break it into 6–10 sub-questions covering these dimensions (skip only those that truly don't apply):
   - **What** — definitions, key terms, boundaries
   - **How** — mechanism, architecture, step-by-step process
   - **Why** — motivation, problem it solves, trade-offs
   - **How much** — numbers: size, performance, cost, adoption, growth
   - **Compared to** — alternatives, competitors, prior approaches
   - **In practice** — case studies, real deployments, failures
   - **History** — origin, milestones, how it got here
   - **Critique** — limits, risks, open debates, counter-evidence
   - **Next** — trends, roadmap, what to watch
3. For each sub-question, list 3–5 concrete search queries (mix languages if useful: English + the
   user's language) and the source types to target.

## Phase 2 — Parallel collection (wave 1)
Run sub-questions in parallel: one subagent per 1–2 sub-questions (Agent tool), else sequentially
yourself. Give each worker this brief:

```
Research: <sub-question>  (part of: <main question>)
Search with several different queries; open and read the actual pages (not just snippets).
Prefer primary sources and the most recent data. Collect at least 5 sources.
Return a list of findings, each as:
- claim: <one sentence>
- evidence: <numbers / quote / details that support it>
- source: <title> — <URL> (<publisher>, <date>)
- confidence: high | medium | low  (+ why)
Also return: key terms with one-line definitions, notable numbers, one concrete example or case,
and anything that contradicts other sources.
```

## Phase 3 — Gap check and wave 2
1. Merge all findings. Build a coverage table: dimension → findings count → sources count.
2. Fix gaps with a second, targeted wave:
   - dimensions with < 2 findings,
   - key numbers backed by only one source (find a second, independent one or mark "single source"),
   - claims from secondary sources (chase the primary),
   - contradictions (find what explains the difference: date, definition, method).
3. Repeat once more if a minimum is still unmet and more searching can plausibly fix it.

## Phase 4 — Synthesis
- Group findings into 6–10 themes; each theme = one report Finding with a statement-style title.
- For each Finding write: the point → the mechanism / reasoning → evidence with numbers and `[n]`
  citations → a concrete example → caveats. 150–400 words each.
- Build the comparison table, timeline and glossary from the collected material.
- Mark confidence per Finding (high / medium / low).
- Keep every source in **Sources**, numbered, with URL and date.
