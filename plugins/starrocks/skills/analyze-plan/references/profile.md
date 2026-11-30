# Reading EXPLAIN ANALYZE and query profiles

Targets the pipeline engine (StarRocks 3.x; also 2.5 with pipeline enabled). Metric names change
between versions — when a metric listed here is absent, say it is absent rather than inventing it.

## Getting profiles

```sql
SET enable_profile = true;           -- or per query: SELECT /*+ SET_VAR(enable_profile=true) */ ...
<run the query>;
SELECT last_query_id();
SHOW PROFILELIST [LIMIT n];          -- recent profiles (QueryId, StartTime, Time, State, Statement)
SELECT get_query_profile('<query_id>');   -- raw profile text
ANALYZE PROFILE FROM '<query_id>' [, plan_node_id, ...];   -- EXPLAIN ANALYZE-style view of a stored profile (3.1+)
EXPLAIN ANALYZE <select | insert>;   -- executes, then prints the analyzed profile (INSERT is aborted)
```

Related variables: `pipeline_profile_level` (1 = merged across instances, default; 2 = every
instance, very large), `big_query_profile_threshold` (auto-collect for slow queries, e.g. `'30s'`),
`runtime_profile_report_interval` (progress for running queries).

From the shell keep newlines with `mysql ... -N -r -e "SELECT get_query_profile('<id>')" > profile.txt`.

## EXPLAIN ANALYZE / ANALYZE PROFILE output

- `Summary`: `TotalTime`, `ExecutionTime [Scan: …, Network: …, ResultDeliverTime, ScheduleTime]`,
  `QueryPeakMemoryUsage`, `QueryAllocatedMemoryUsage`, `Top Most Time-consuming Nodes`,
  `Top Most Memory-consuming Nodes`, `NonDefaultVariables` (what the session changed — check these
  first, a forced variable is often the cause).
- `Fragment N` blocks: `BackendNum`, instance memory, `PrepareTime`.
- Each node `NAME (id=N)`:
  - `Estimates: [row: R, cpu, memory, network, cost]` — optimizer estimate.
  - `TotalTime: T (x%) [CPUTime, ScanTime / NetworkTime]` — time of all operators of the node.
  - `OutputRows` — actual rows. **Estimate vs actual ≥ 10x** on a node feeding a join/agg decision
    means stale/missing statistics.
  - `PeakMemory`, `AllocatedMemory`, and node-specific details (Table, predicates, join type…).
  - In joins, children are labeled `<PROBE>` and `<BUILD>`.
- Nodes above ~30% time are highlighted (red), ~15% (coral) in a color terminal; ANSI codes may
  appear in pasted text.

## Raw profile layout (get_query_profile)

```
Query:
  Summary:      Query ID, Start/End Time, Total, Query State, StarRocks Version, User, Default Db,
                Sql Statement, Variables / NonDefaultSessionVariables, IsProfileAsync ...
  Planner:      optimizer phase timings (large Total here = planning is slow: many partitions/MVs, big IN lists)
  Execution:    Topology (JSON plan tree), Query* totals (below)
    Fragment N:          BackendNum, BackendAddresses, InstanceIds, FragmentInstancePrepareTime
      Pipeline (id=N):   DegreeOfParallelism, DriverTotalTime, ActiveTime, PendingTime, ScheduleTime ...
        OPERATOR (plan_node_id=N):
          CommonMetrics:  OperatorTotalTime, PushRowNum, PullRowNum, PushChunkNum, PullChunkNum,
                          JoinRuntimeFilter*, ...
          UniqueMetrics:  operator-specific metrics
```

**Merged profiles** (`pipeline_profile_level=1`): time counters show the **average** across
instances/drivers, row and byte counters the **sum**; `__MAX_OF_x` / `__MIN_OF_x` give the extremes.
`max / avg` of `OperatorTotalTime` ≥ ~2.5 → skew. Large `__MAX_OF_PullRowNum` vs `__MIN_OF_` → data skew.

### Query-level totals (Execution)

| Metric | Meaning |
|---|---|
| `QueryExecutionWallTime` | wall time of execution |
| `QueryCumulativeCpuTime` | CPU summed over all threads; ≫ wall = parallel, ≈ wall = little parallelism |
| `QueryCumulativeOperatorTime` | sum of operator time; base for shares |
| `QueryCumulativeScanTime` | scan IO+decode time summed; high share → scan-bound |
| `QueryCumulativeNetworkTime` | exchange network time summed |
| `QueryPeakScheduleTime` | max time drivers waited in the ready queue → CPU contention |
| `ResultDeliverTime` | time pushing results to the client → slow client or huge result set |
| `QueryPeakMemoryUsage`, `QuerySumMemoryUsage`, `QueryAllocatedMemoryUsage` | memory peak (per BE max), sum over BEs, total allocated |
| `QuerySpillBytes` | bytes spilled to disk (>0 → memory pressure, slower) |

### Pipeline metrics

| Metric | Meaning |
|---|---|
| `DegreeOfParallelism` | drivers per instance (pipeline_dop); `TotalDegreeOfParallelism` across instances |
| `DriverTotalTime` | driver lifetime = Active + Pending + Schedule |
| `ActiveTime` | actually running on CPU |
| `PendingTime` | blocked: `InputEmptyTime` (waiting for upstream data — normal for top fragments), `OutputFullTime` (downstream slow / backpressure), `PreconditionBlockTime` (waiting for a dependency, e.g. hash join build or runtime filter) |
| `ScheduleTime` | ready but waiting for a thread → CPU saturation |

A pipeline that is mostly `InputEmptyTime` is not the bottleneck; follow its input to the pipeline
that is mostly `ActiveTime`.

### Operator names (pipeline engine)

Each plan node maps to one or more operators (source/sink pairs in different pipelines):
`OLAP_SCAN`, `CONNECTOR_SCAN` (external/lake), `META_SCAN`, `PROJECT`, `CHUNK_ACCUMULATE`,
`HASH_JOIN_BUILD` / `HASH_JOIN_PROBE`, `NL_JOIN_BUILD` / `NL_JOIN_PROBE`,
`AGGREGATE_BLOCKING_SINK` / `_SOURCE`, `AGGREGATE_STREAMING_SINK` / `_SOURCE`,
`AGGREGATE_DISTINCT_*`, `LOCAL_SORT_SINK`, `PARTITION_SORT_SINK`, `MERGE_SORT_SOURCE`, `TOP_N`,
`ANALYTIC_SINK` / `_SOURCE`, `EXCHANGE_SINK` / `EXCHANGE_SOURCE` / `MERGE_EXCHANGE_SOURCE`,
`LOCAL_EXCHANGE_SINK` / `_SOURCE`, `UNION_*`, `RESULT_SINK`, `OLAP_TABLE_SINK`, `LIMIT`.

`OperatorTotalTime` is the operator's own time. Time of a plan node = sum over its operators.

### Scan (`OLAP_SCAN`, `CONNECTOR_SCAN`) — UniqueMetrics

| Metric | Meaning / what to look for |
|---|---|
| `Table`, `Rollup`, `TabletCount`, `MorselsCount` | what was scanned; many tablets with few rows each → over-bucketing |
| `PushdownPredicates`, `Predicates` | number/text of predicates pushed to storage; 0 pushed with predicates present → evaluated late |
| `RawRowsRead` | rows read from segments **after** index filtering (short key, zonemap, bloom, bitmap) |
| `RowsRead` | rows after predicate evaluation in the storage layer |
| `ShortKeyFilterRows`, `SegmentZoneMapFilterRows`, `ZoneMapIndexFilterRows`, `BloomFilterFilterRows`, `BitmapIndexFilterRows`, `DelVecFilterRows`, `PredFilterRows`, `SegmentRuntimeZoneMapFilterRows` | rows eliminated by each mechanism. Mostly `PredFilterRows` (rows read, then thrown away) → indexes did not help: sort key / bloom filter / zonemap-friendly predicate |
| `BytesRead`, `CompressedBytesRead`, `UncompressedBytesRead` | IO volume; wide `SELECT *` on many columns inflates it |
| `ScanTime` | total scan time (IO + decode + filter) |
| `IOTaskExecTime` / `IOTaskWaitTime` | time running IO tasks / waiting in the scan thread pool queue. Wait > Exec → scan threads saturated (concurrency), not disk |
| `SegmentInit`, `SegmentRead`, `BlockFetch`, `ColumnIteratorInit`, `ReadPagesNum`, `CachedPagesNum` | segment-level breakdown; high `SegmentInit` with many segments → too many small files/rowsets (compaction lag) |
| `*Remote*`, `*LocalDisk*`, `DataCache*` (shared-data / external) | remote object storage vs local cache; large remote bytes/time → cold cache |
| CommonMetrics `JoinRuntimeFilterInputRows` / `OutputRows`, `RuntimeInFilterNum`, `RuntimeBloomFilterNum` | runtime filter effect at the scan: input→output reduction; 0 filters on a probe scan → RF did not arrive / was not built |

### Hash join

| Metric | Meaning |
|---|---|
| `JoinType`, `DistributionMode`, `JoinPredicates` | type, BROADCAST/SHUFFLE/BUCKET_SHUFFLE/COLOCATE, keys |
| build `PushRowNum` | rows inserted into the hash table (for BROADCAST this is summed over every instance's copy) |
| probe `PushRowNum` / `PullRowNum` | probe input rows / join output rows |
| `HashTableMemoryUsage` | hash table memory; big → right side too large, wrong order, or broadcast |
| `BuildHashTableTime`, `SearchHashTableTime`, `ProbeConjunctEvaluateTime`, `OtherJoinConjunctEvaluateTime`, `OutputBuildColumnTime` | where join CPU goes; high other-conjunct time → non-equi condition on many pairs |
| `RuntimeFilterBuildTime`, `RuntimeFilterNum`, `PartitionNums` | runtime filters built; spill partitions |

### Aggregation

| Metric | Meaning |
|---|---|
| `HashTableSize`, `HashTableMemoryUsage` | groups and memory |
| `AggComputeTime`, `AggFuncComputeTime`, `ExprComputeTime`, `ResultAggTableTime`, `GetResultsTime` | CPU breakdown |
| `PassThroughRowCount` (streaming) | rows passed through without pre-aggregation (poor reduction → normal auto behaviour, but the final phase gets all rows) |
| `InputRowCount` / Push vs Pull rows | reduction ratio |

### Exchange

| Metric | Meaning |
|---|---|
| `PartType` | UNPARTITIONED / HASH_PARTITIONED / BUCKET_SHUFFLE_HASH_PARTITIONED / RANDOM |
| `BytesSent`, `BytesPassThrough`, `RequestSent` | volume; pass-through = local, not over the network |
| `NetworkTime`, `OverallThroughput`, `NetworkBandwidth` | network cost |
| `SerializeChunkTime`, `CompressTime`, `ShuffleChunkAppendTime` | CPU on the sender |
| source: `BytesReceived`, `DeserializeChunkTime`, `DecompressChunkTime`, `WaitLockTime` | receiver side |

### Sort / window / sink

- `LOCAL_SORT_SINK` / `PARTITION_SORT_SINK`: `SortingTime`, `MergingTime`, `MaxBufferedRows/Bytes`; full sort of many rows without LIMIT is expensive.
- `ANALYTIC_*`: `ComputeTime`, `PartitionSearchTime`; huge partitions → single-thread hotspots.
- `OLAP_TABLE_SINK` (INSERT): `PrepareDataTime`, `SendDataTime`, `WaitResponseTime`, `RpcClientSideTime`, `RpcServerSideTime`; large wait → load/compaction pressure on the target.
- Spill: `SpillBytes`, `SpillTime`, `RestoreTime` etc. on sort/agg/join operators.
