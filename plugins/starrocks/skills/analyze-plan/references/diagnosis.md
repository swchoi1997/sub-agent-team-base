# Diagnosis playbook: symptom → cause → fix

Thresholds are rules of thumb. Confirm with the metric, then propose the cheapest fix that removes
the cost. Check `NonDefaultVariables` / `Variables` first: a forced session variable
(e.g. `pipeline_dop`, `new_planner_agg_stage`, `broadcast_row_limit`, join hints) is often the cause.
Verify syntax for the user's version when it matters (hints and variable names change).

## 1. Statistics and estimates

| Symptom | Likely cause | Fix |
|---|---|---|
| `cardinality=1` / tiny estimate on a big table; `UNKNOWN` column stats; estimate vs actual ≥ 10x in EXPLAIN ANALYZE | missing / stale statistics → wrong join order, wrong broadcast, wrong agg phases | `ANALYZE TABLE db.tbl;` (sample) or `ANALYZE FULL TABLE db.tbl (c1, c2);` for join/filter columns; skewed columns: `ANALYZE TABLE db.tbl UPDATE HISTOGRAM ON c1;`. Check `SHOW STATS META;`, `SHOW ANALYZE STATUS;`. External tables need their own analyze job. |
| Estimate fine at scans but wrong after a join | correlated predicates / non-unique join keys | rewrite (pre-aggregate before join), or force order/distribution with hints after confirming |

## 2. Scan-bound queries

| Symptom | Likely cause | Fix |
|---|---|---|
| `partitions=N/N` with a filter on time | filter not on the partition column, wrapped in a function (`date(ts)`, `substr`), type mismatch / implicit cast | filter the partition column directly with literals of the same type (`dt >= '2026-11-01'`); add a partition-column predicate derived from the business filter |
| `RawRowsRead` ≫ `RowsRead`, most rows removed by `PredFilterRows` | predicate can't use short key / zonemap / bloom | put frequently filtered columns at the front of the sort key (`ORDER BY` in DDL); bloom filter index for high-cardinality equality (`bloom_filter_columns`); bitmap index for low-cardinality; avoid functions on the column |
| No predicate, big `BytesRead` | full scan of many columns | select only needed columns; pre-aggregate with an async MV / rollup; partition + filter |
| `IOTaskWaitTime` > `IOTaskExecTime` | scan thread pool saturated by concurrency | reduce concurrency / use resource groups; not a per-query plan problem |
| High `SegmentInit`, many segments/rowsets | compaction lag, many small loads | check compaction score; batch loads; this is ops, not SQL |
| `PREAGGREGATION: OFF` on Aggregate/Unique key table | query aggregates value columns in a way storage can't pre-merge (or filters on value columns) | use primary key table for update workloads; align query aggregations with the column's aggregate type; MV |
| Shared-data / external: large remote bytes/time | cold data cache, small files | warm cache (`CACHE SELECT` in 3.3+), enable data cache, compact small files; push predicates (partition columns) |
| Scan rows uneven (`__MAX_OF_PullRowNum` ≫ `__MIN_OF_`) | tablet/bucket skew (bad bucket key) or few tablets | choose a higher-cardinality bucket key; more buckets for big partitions; random bucketing (3.1+) where colocation is not needed |
| Probe-side scan shows `JoinRuntimeFilterInputRows` = 0 / no RF counters while the join is selective | runtime filter not generated, too large, or arrived late | check `probe runtime filters` in EXPLAIN VERBOSE; keep join keys of matching types; selective build side helps; for global RF check `enable_global_runtime_filter` |

## 3. Joins

| Symptom | Likely cause | Fix |
|---|---|---|
| Build side rows ≫ probe side rows; big `HashTableMemoryUsage` | stats wrong → bad join order | ANALYZE first; as a stopgap write the small table on the right and use `JOIN [UNREORDER]` (or a distribution hint) to keep that order |
| BROADCAST with millions of build rows (build `PushRowNum` = rows × instances) | broadcast chosen on bad estimate or limit | `JOIN [SHUFFLE]` (or `[BUCKET]` if left side is bucketed by the key); fix stats; `broadcast_row_limit` |
| Large SHUFFLE of both sides for a frequent join | tables not co-located | bucket both by the join key with the same bucket count and a `colocate_with` group → `COLOCATE`; or bucket the big table on the key → `BUCKET_SHUFFLE` |
| Join output ≫ inputs | many-to-many keys, missing join condition | add the missing condition; dedupe/aggregate before joining |
| `NESTLOOP JOIN` / `CROSS JOIN` | no equi condition (OR across keys, range join, function on key) | rewrite OR into UNION ALL; turn range joins into equality + filter where possible; compute expressions in a subquery so keys are plain columns |
| `NULL AWARE LEFT ANTI JOIN` slow | `NOT IN (subquery)` with nullable columns | `NOT EXISTS`, or make columns NOT NULL / filter nulls |
| High `OtherJoinConjunctEvaluateTime` | non-equi condition on many matched pairs | pre-filter, move condition to WHERE when semantics allow |
| Probe pipeline mostly `PreconditionBlockTime` | waiting for a slow build side | speed up the build side (filter it earlier, smaller side as build) |

Hint syntax: `SELECT ... FROM a JOIN [BROADCAST|SHUFFLE|BUCKET|COLOCATE|UNREORDER] b ON ...`.
Session variables per query: `SELECT /*+ SET_VAR(var = value) */ ...`.

## 4. Aggregation

| Symptom | Likely cause | Fix |
|---|---|---|
| Streaming pre-agg `PassThroughRowCount` ≈ input; final agg receives nearly all rows | high-cardinality GROUP BY | expected in auto mode; if the final phase dominates, try `SET_VAR(new_planner_agg_stage=1)` (or 2) and compare; `streaming_preaggregation_mode` (`auto`/`force_streaming`/`force_preaggregation`) |
| `COUNT(DISTINCT)` multi-phase plan dominating | exact distinct over big data | `approx_count_distinct` / `ndv` if acceptable; bitmap/HLL columns or MV with `bitmap_union` |
| Huge `HashTableMemoryUsage`, spill | many groups | reduce group-by cardinality, pre-aggregate in MV, enable spill (`enable_spill`) or raise `query_mem_limit` as a last resort |
| One instance much slower (time skew) on final agg | skewed group key (null / default values) | handle hot keys separately (filter + UNION ALL), salting |

## 5. Exchange / network

| Symptom | Likely cause | Fix |
|---|---|---|
| Large `BytesSent` on HASH_PARTITIONED sinks, high `QueryCumulativeNetworkTime` | shuffles of wide rows | project fewer columns before the shuffle; colocate / bucket shuffle; aggregate before join |
| Big UNPARTITIONED (gather) into one instance before a SORT/AGG | single-instance final step on many rows | add LIMIT/TOP-N, aggregate earlier; avoid ORDER BY over the full result |

## 6. Sort / window

| Symptom | Fix |
|---|---|
| `SORT` without LIMIT over many rows | add LIMIT (TOP-N), or drop ORDER BY if not needed by the client |
| `ANALYTIC` hotspot with few huge partitions | partition by a finer key; `ROW_NUMBER() ... <= N` patterns can use partition TOP-N in 3.x |

## 7. Cluster-level signals (not fixable in SQL alone)

| Symptom | Meaning | Action |
|---|---|---|
| `ScheduleTime` / `QueryPeakScheduleTime` large vs `ActiveTime` | BE CPU contention | concurrency / resource groups / scale out |
| `IOTaskWaitTime` large | scan thread pool queueing | same as above |
| `ResultDeliverTime` large | client fetching slowly or huge result | fetch less, paginate, export via `INSERT INTO FILES` / `SELECT INTO OUTFILE` |
| Planner `Total` large | slow optimization (many partitions, MVs, huge IN lists, deep joins) | reduce IN list size, limit MV candidates, check `Planner:` breakdown |
| `FragmentInstancePrepareTime` large | many tablets / instances | fewer buckets for small tables |
| `QuerySpillBytes` > 0 | memory pressure | see aggregation/join rows above; `query_mem_limit`, `spill_mode` |

## 8. Before recommending DOP / parallelism changes

`pipeline_dop` (0 = auto) and `parallel_fragment_exec_instance_num` change parallelism. Only suggest
them when CPU is idle (`QueryCumulativeCpuTime` close to wall time, low `ScheduleTime`) and the query
runs alone; under concurrency they make things worse.
