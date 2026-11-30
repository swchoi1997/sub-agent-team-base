---
name: analyze-plan
description: Analyze StarRocks query execution plans and query profiles — the output of EXPLAIN, EXPLAIN VERBOSE (or EXPLAIN COSTS), EXPLAIN ANALYZE (or ANALYZE PROFILE FROM), and SELECT get_query_profile('<query_id>'). Finds the bottleneck (scan, join, aggregation, exchange, skew, spill, stale statistics, scheduling) with evidence from the numbers, and gives ranked, concrete fixes. Use when the user pastes or points to StarRocks plan/profile text, gives a StarRocks query_id, or asks why a StarRocks query is slow or how to tune it.
argument-hint: "[file path | query_id | SQL]  (or paste the output)"
---
# /starrocks:analyze-plan

Input: $ARGUMENTS

Talk to the user in their language (Korean if they write Korean). Keep StarRocks identifiers, metric
names, SQL and session variables in their original form.

Reference files (read only what the input needs):
- `${CLAUDE_SKILL_DIR}/references/explain.md` — reading EXPLAIN / EXPLAIN VERBOSE / COSTS
- `${CLAUDE_SKILL_DIR}/references/profile.md` — reading EXPLAIN ANALYZE and get_query_profile, metric meanings
- `${CLAUDE_SKILL_DIR}/references/diagnosis.md` — symptom → cause → fix playbook (always read before writing fixes)
- Digest script: `${CLAUDE_SKILL_DIR}/scripts/sr_digest.py`

## 1. Get the text

| What the user gave | Do |
|---|---|
| Pasted output | Use it. If it is longer than ~150 lines, write it to a scratch file and run the digest (step 3). |
| A file path | Read it (or run the digest on it if large). |
| A query_id | If a `mysql` client and connection details are available, run `mysql -h <fe> -P <9030> -u <user> -p -N -r -e "SELECT get_query_profile('<id>')" > <scratch>/profile.txt` (`-r` keeps newlines). Otherwise give the user that command and stop. |
| Only SQL | You may run `EXPLAIN` / `EXPLAIN VERBOSE` / `EXPLAIN COSTS` (they do not execute the query). **Ask before** `EXPLAIN ANALYZE`: it really executes the query and uses cluster resources (for `INSERT` it executes then aborts the transaction). Never run DML/DDL. |
| Nothing usable | Tell the user which command to run (table below) and stop. |

Which command answers what — suggest the next level when the current one cannot answer the question:

| Command | Executes query? | Shows | Use for |
|---|---|---|---|
| `EXPLAIN` | no | fragments, operators, join method, partitions/tablets pruned, estimated cardinality | plan shape, pruning, join distribution |
| `EXPLAIN VERBOSE` / `EXPLAIN COSTS` | no | + column types, runtime filters, per-node cardinality, column statistics (COSTS) | estimate quality, stats missing, RF planned |
| `EXPLAIN ANALYZE` (3.1+) / `ANALYZE PROFILE FROM '<id>'` | yes / no (reads stored profile) | per-node time %, actual rows vs estimates, memory, hotspot nodes | "which node is slow", estimate errors |
| `SELECT get_query_profile('<id>')` (needs `enable_profile=true` or a profile kept for a slow query) | no (reads stored profile) | raw per-operator metrics per pipeline, max/min across instances | deep root cause: IO, filters, skew, RF, network, scheduling |

Getting a query_id: run the query with `SET enable_profile = true;` then `SELECT last_query_id();`,
or `SHOW PROFILELIST;`. A large query may also have a profile recorded automatically when
`big_query_profile_threshold` is set.

## 2. Identify the input kind

- **EXPLAIN**: `PLAN FRAGMENT N`, `OUTPUT EXPRS`, nodes like `3:HASH JOIN`, `0:OlapScanNode`, `cardinality=…`.
- **EXPLAIN VERBOSE / COSTS**: same, plus typed columns `[1: k1, INT, true]`, `cardinality: N`,
  `build runtime filters:` / `probe runtime filters:`, `partitionsRatio=`, `column statistics:` (COSTS).
- **EXPLAIN ANALYZE / ANALYZE PROFILE**: `Summary` with `Top Most Time-consuming Nodes`, tree drawn with
  `└──` / `│`, nodes `NAME (id=N)`, `Estimates: [row: …]`, `TotalTime: … (x%)`, `OutputRows`.
- **Raw profile (get_query_profile)**: `Query:` → `Summary:` / `Planner:` / `Execution:` → `Fragment N:` →
  `Pipeline (id=N):` → `OPERATOR (plan_node_id=N):` → `CommonMetrics:` / `UniqueMetrics:`.

Note the StarRocks version (`StarRocks Version`/`Version`) when present; metric names differ across
versions, so say so if something expected is missing rather than assuming.

## 3. Digest large inputs

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/sr_digest.py" <file>        # auto-detects kind
python3 "${CLAUDE_SKILL_DIR}/scripts/sr_digest.py" --kind profile --top 15 <file>
```

Python: use `python3`; if it is missing or opens the Microsoft Store (Windows), use `py -3` or
`python` instead (check with `--version`). Input files may be UTF-8, UTF-16 (PowerShell `>`) or cp949;
the script handles all of them. On Windows, quote paths (`"C:/Users/me/plan.txt"`, forward slashes).

The digest ranks operators/nodes by time, summarises scans, joins, aggregations, exchanges and
pipelines, and prints heuristic **Flags**. Flags are leads, not conclusions: confirm each one against
the raw text (grep the operator by `plan_node_id`) before reporting it. If the digest finds no
operators, read the raw text directly (old non-pipeline profiles have a different layout).

## 4. Analyze

Work top-down; stop digging where the time is not.

1. **Where does the time go?** Wall time vs. cumulative CPU/scan/network; the top nodes by time share.
   A node under ~10% of time is rarely worth tuning — say so.
2. **For each hotspot node**, explain *why* using its metrics (see `references/profile.md` and
   `references/diagnosis.md`): e.g. for a scan, rows read vs raw rows, which index filtered how much,
   IO wait vs exec, tablets/partitions scanned; for a join, build vs probe rows, distribution mode,
   hash table memory, runtime filter effect; for aggregation, input vs output rows, pass-through.
3. **Plan-level checks** (from EXPLAIN text, or the plan side of a profile): partition/tablet pruning,
   predicate pushdown, join order (small side should be build/right side), join distribution
   (BROADCAST / SHUFFLE / BUCKET_SHUFFLE / COLOCATE), aggregation phases, materialized-view rewrite,
   estimate quality (cardinality=1 on a big table, `UNKNOWN` column statistics, estimate vs actual ≥ 10x).
4. **Cross-cutting**: skew (max vs avg across instances), spill, memory peak vs limit, scheduling /
   CPU contention (ScheduleTime, IOTaskWaitTime), client fetch (ResultDeliverTime).
5. When both a plan and a profile are given, join them by node id (`N:` in EXPLAIN = `id=N` in
   EXPLAIN ANALYZE = `plan_node_id=N` in the profile). When two profiles are given (before/after),
   compare per node and state what changed.

Every claim in the report must cite the number it rests on (metric name + value). If the evidence
needed is not in the input (e.g. only EXPLAIN given but the question is "why slow"), say what is
missing and which command provides it, instead of guessing.

## 5. Report

Use this structure (in the user's language), concise:

```
## 결론
<1–2 sentences: main bottleneck and its cause> (총 시간 X, 피크 메모리 Y, 입력 종류/버전)

## 병목 (영향 큰 순)
1. <node / operator (id)> — <time or share> — <what the metrics show, with numbers>
2. ...

## 개선안 (우선순위)
| # | 조치 | 근거 | 예상 효과 | 위험/비용 |
|---|---|---|---|---|
| 1 | <concrete: SQL rewrite / ANALYZE TABLE / hint / session var / schema change> | <metric> | <estimate> | <tradeoff> |

## 적용 예시
<SQL / SET statements / DDL sketches for the top 1–3 fixes>

## 확인 필요 / 다음 단계
<missing info, which command to run next, how to verify the fix (re-run with profile and compare X)>
```

Rules for fixes:
- Prefer, in order: query rewrite and statistics → hints / session variables for this query →
  table design (partitioning, bucketing, sort key, indexes, colocation, MVs). Schema changes are
  suggestions only; never run DDL.
- Scope session variables to the query (`SET_VAR` hint or session `SET`), not `SET GLOBAL`, unless
  the user asks.
- Give the expected effect qualitatively unless the numbers support an estimate.
- If the query is already reasonable, say so and name the dominant cost that remains (e.g. "the scan
  of 600M rows is inherent without a pre-aggregated MV").
