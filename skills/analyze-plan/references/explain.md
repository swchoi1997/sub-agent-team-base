# Reading EXPLAIN / EXPLAIN VERBOSE / EXPLAIN COSTS

Applies to StarRocks 2.5–3.x (CBO). Field names vary slightly by version; plain EXPLAIN tends to use
`KEY: value` / `key=value`, VERBOSE uses lower-camel names and typed column refs.

## Structure

- The plan is split into **fragments** (`PLAN FRAGMENT N`). A fragment is a unit that runs as one or
  more instances on BEs/CNs. Fragments are connected by **exchanges**: the sender side is the
  fragment's `STREAM DATA SINK` (`EXCHANGE ID: NN`), the receiver is an `NN:EXCHANGE` /
  `MERGING-EXCHANGE` node in the parent fragment.
- Fragment 0 holds `RESULT SINK` (to the client) or `OLAP TABLE SINK` (INSERT).
- Inside a fragment, read nodes **bottom-up**: the lowest node runs first. `N:NAME` gives the node id
  (the same id appears in EXPLAIN ANALYZE as `id=N` and in profiles as `plan_node_id=N`).
- In a join, the child drawn on the `|----` branch is the **right / build side** (hash table); the
  child continuing straight down is the **left / probe side**. The build side should be the smaller one.
- `PARTITION:` / `Input Partition:` = how the fragment's input is distributed (`UNPARTITIONED` = one
  instance, `RANDOM` = scan-driven, `HASH_PARTITIONED: cols` = shuffled by cols,
  `BUCKET_SHUFFLE_HASH_PARTITIONED` = shuffled to match the table's bucketing).
- Sink distribution: `UNPARTITIONED` (gather / broadcast to one), `HASH_PARTITIONED: cols` (shuffle),
  `RANDOM`. A sink feeding a BROADCAST join sends a full copy to every instance.

## Scan nodes (`OlapScanNode`, `HdfsScanNode`, `IcebergScanNode`, `HudiScanNode`, `JDBCScanNode`, `MetaScan`, …)

| Field | Meaning | Look for |
|---|---|---|
| `TABLE` / `table` | table scanned | |
| `rollup` | index actually used (base table, rollup or sync MV) | rollup ≠ table → rollup/MV chosen |
| `PREAGGREGATION` / `preAggregation` | ON = storage may pre-merge Aggregate/Unique key rows | `OFF. Reason: …` on Aggregate/Unique-key tables → every version merged at read time (slow) |
| `PREDICATES` / `Predicates` | predicates evaluated in the scan | absent on a big table → no filter; functions on columns (e.g. `date(ts)`, casts) may block index use |
| `partitions=a/b` / `partitionsRatio=a/b` | partitions selected / total | a == b on a partitioned table with a date filter → pruning failed (filter not on partition column, or wrapped in a function / type mismatch) |
| `tabletRatio=a/b` / `tabletsRatio=a/b` | tablets selected / total in chosen partitions | a < b means bucket pruning on the bucket key (equality filter) |
| `cardinality` | estimated output rows | `1` or `0` on a big table → statistics missing; compare with `actualRows` (VERBOSE) |
| `actualRows` (VERBOSE) | row count from tablet meta, before predicates | big gap vs cardinality is expected when predicates are selective; huge gap with no predicates → stale stats |
| `avgRowSize` | estimated bytes per row | |
| `column statistics` (COSTS) | `[min, max, nulls_fraction, avg_size, ndv] ESTIMATE/UNKNOWN` | `UNKNOWN` → run ANALYZE |
| `probe runtime filters` (VERBOSE) | runtime filters this scan will receive | none on the probe-side scan of a selective join → RF missing (see diagnosis) |
| `MaterializedView: true` / table is an MV | async MV rewrite happened | expected MV not used → check MV freshness / rewrite rules |

External tables: also check `partitions`, `NON-PARTITION PREDICATES`, `MIN/MAX PREDICATES`,
file count / `cardinality`, and whether predicates are pushed into the connector.

## Join nodes (`HASH JOIN`, `NESTLOOP JOIN`, `CROSS JOIN` in older versions)

| Field | Meaning |
|---|---|
| `join op: <TYPE> (<DIST>)` | type (`INNER`, `LEFT OUTER`, `LEFT SEMI`, `LEFT ANTI`, `NULL AWARE LEFT ANTI`, `CROSS`…) and distribution |
| `colocate: true/false, reason: …` | colocate join used or why not |
| `equal join conjunct` | equi-join keys (hash keys) — absent → nested loop |
| `other join conjunct` | non-equi conditions evaluated per matched pair |
| `other predicates` | filters applied after the join |
| `build runtime filters` / `probe runtime filters` (VERBOSE) | RFs built from the build side, pushed to probe-side scans (`remote = true` = global RF across BEs) |
| `output columns` / `cardinality` (VERBOSE) | |

Distribution modes, cheapest first when tables are large:
- `COLOCATE` — both sides bucketed identically in a colocation group; no network.
- `BUCKET_SHUFFLE` — left side stays in place (join key = its bucket key), right side shuffled to match.
- `BROADCAST` — right side copied to every instance of the left. Good when right is small; bad when
  `right rows × number of instances` is large (network + memory per instance). Controlled by
  `broadcast_row_limit` and cost.
- `PARTITIONED` / `SHUFFLE` — both sides hash-shuffled on the join key.
- `REPLICATED` — right side is a replicated table available locally.

Red flags: `NESTLOOP JOIN` / `CROSS JOIN` on large inputs; BROADCAST with a large estimated build
side; build side estimated much larger than probe side (stats); `NULL AWARE LEFT ANTI` from
`NOT IN` (can be slow; `NOT EXISTS` may plan better); join cardinality ≫ both inputs (key not unique).

## Aggregation

- Node label shows the phase: `AGGREGATE (update finalize)` = single phase; `(update serialize)` →
  `(merge finalize)` = two phase (local pre-agg, shuffle, final). `COUNT(DISTINCT)` and multiple
  distinct aggregates can produce 3–4 phases.
- `STREAMING` on the first phase = streaming pre-aggregation that can pass rows through when the
  reduction is poor (high-cardinality group by).
- `group by`, `output` (aggregate functions), `having`.
- Single-phase aggregation over a huge input in one fragment, or many phases for one distinct, are
  places to try `new_planner_agg_stage`.

## Other nodes

- `TOP-N` (order by + limit), `SORT` (full sort — no LIMIT), `MERGING-EXCHANGE` (merge sorted streams).
- `ANALYTIC` (window functions; preceded by a SORT on partition/order keys).
- `UNION`, `INTERSECT`, `EXCEPT`, `REPEAT_NODE` (GROUPING SETS / ROLLUP / CUBE), `TABLE FUNCTION`
  (unnest / lateral view), `Project`, `SELECT` (filter), `ASSERT NUMBER OF ROWS` (scalar subquery),
  `CTEAnchor` / `MultiCastDataSink` (CTE reuse).
- Global dictionary (low-cardinality string) optimization appears as `Decode` nodes and
  `dict_col=` / `DictDecode` in VERBOSE.

## What EXPLAIN cannot tell you

Real time, real rows, skew, spill, IO, network, runtime filter effectiveness. For "why is it slow",
ask for `EXPLAIN ANALYZE` or the profile.
