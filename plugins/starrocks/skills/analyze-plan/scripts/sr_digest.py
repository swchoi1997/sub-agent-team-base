#!/usr/bin/env python3
"""Digest StarRocks plan / profile text into a compact Markdown summary.

Accepts the output of:
  EXPLAIN <sql>                          -> kind "explain"
  EXPLAIN VERBOSE <sql> / EXPLAIN COSTS  -> kind "verbose"
  EXPLAIN ANALYZE <sql> / ANALYZE PROFILE FROM '<id>'  -> kind "analyze"
  SELECT get_query_profile('<id>')       -> kind "profile"

Usage:
  python3 sr_digest.py <file>            (or '-' / no argument for stdin)
  python3 sr_digest.py --kind profile <file>
  python3 sr_digest.py --top 15 <file>

Only the Python standard library is used. The heuristics printed under
"Flags" are hints to verify against the raw text, not conclusions.
"""
import argparse
import json
import re
import sys
from collections import OrderedDict

# --------------------------------------------------------------------------
# value parsing

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
TIME_TOKEN_RE = re.compile(r"(\d+(?:\.\d+)?)(ms|us|ns|h|m|s)")
TIME_FULL_RE = re.compile(r"^(?:\d+(?:\.\d+)?(?:ms|us|ns|h|m|s))+$")
TIME_NS = {"h": 3600e9, "m": 60e9, "s": 1e9, "ms": 1e6, "us": 1e3, "ns": 1.0}
BYTES_RE = re.compile(r"^(-?\d+(?:\.\d+)?)\s*(B|KB|MB|GB|TB|PB)$")
BYTES_MUL = {"B": 1, "KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3, "TB": 1024 ** 4, "PB": 1024 ** 5}
COUNT_PAREN_RE = re.compile(r"^-?[\d.]+[KMBG]?\s*\((-?\d+)\)$")
COUNT_SUFFIX_RE = re.compile(r"^(-?\d+(?:\.\d+)?)([KMBG])$")
COUNT_MUL = {"K": 1e3, "M": 1e6, "B": 1e9, "G": 1e9}


def parse_time(s):
    """'1s234ms' -> nanoseconds (float) or None."""
    if s is None:
        return None
    s = s.strip().split(" ")[0]
    if not TIME_FULL_RE.match(s):
        return None
    return sum(float(n) * TIME_NS[u] for n, u in TIME_TOKEN_RE.findall(s))


def parse_bytes(s):
    if s is None:
        return None
    m = BYTES_RE.match(s.strip())
    return float(m.group(1)) * BYTES_MUL[m.group(2)] if m else None


def parse_count(s):
    """'1.238M (1237653)' / '1237653' / '1.2E7' / '1.5K' -> float or None."""
    if s is None:
        return None
    s = s.strip()
    m = COUNT_PAREN_RE.match(s)
    if m:
        return float(m.group(1))
    m = COUNT_SUFFIX_RE.match(s)
    if m:
        return float(m.group(1)) * COUNT_MUL[m.group(2)]
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def fmt_time(ns):
    if ns is None:
        return "-"
    if ns >= 60e9:
        return "%dm%.1fs" % (ns // 60e9, (ns % 60e9) / 1e9)
    if ns >= 1e9:
        return "%.2fs" % (ns / 1e9)
    if ns >= 1e6:
        return "%.1fms" % (ns / 1e6)
    if ns >= 1e3:
        return "%.1fus" % (ns / 1e3)
    return "%dns" % ns


def fmt_bytes(b):
    if b is None:
        return "-"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(b) < 1024 or unit == "TB":
            return ("%d %s" % (b, unit)) if unit == "B" else ("%.1f %s" % (b, unit))
        b /= 1024.0
    return "-"


def fmt_count(n):
    if n is None:
        return "-"
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(n) >= div:
            return "%.2f%s" % (n / div, suf)
    return "%d" % n


def pct(part, whole):
    return (100.0 * part / whole) if whole else 0.0


# --------------------------------------------------------------------------
# input normalisation and kind detection

def normalize(text):
    text = ANSI_RE.sub("", text).replace("\r\n", "\n")
    # mysql batch mode without -r escapes newlines as literal "\n"
    if text.count("\n") < 5 and text.count("\\n") > 5:
        text = text.replace("\\n", "\n").replace("\\t", "\t")
    lines = text.split("\n")
    # interactive mysql client table borders: "| ... |"
    body = [l for l in lines if l.strip()]
    bordered = [l for l in body if l.lstrip().startswith("|") and l.rstrip().endswith("|")]
    plan_like = any(re.match(r"^\s*\|\s*(\d+:|\|----)", l) for l in body)
    if body and len(bordered) > 0.8 * len(body) and not plan_like:
        out = []
        for l in lines:
            s = l.strip()
            if s.startswith("+") and set(s) <= set("+-"):
                continue
            if s.startswith("|") and s.endswith("|"):
                l = l.strip()[1:-1]
                if l.startswith(" "):
                    l = l[1:]
                l = l.rstrip()
            out.append(l)
        lines = out
    return "\n".join(lines)


def detect_kind(text):
    if re.search(r"^\s*Query:\s*$", text, re.M) and re.search(r"\(plan_node_id=-?\d+\)", text):
        return "profile"
    if re.search(r"^\s*Execution:\s*$", text, re.M) and re.search(r"^\s*Fragment \d+:\s*$", text, re.M):
        return "profile"
    if re.search(r"Top Most Time-consuming Nodes", text) or (
        re.search(r"^Summary\s*$", text, re.M) and re.search(r"\(id=\d+\)", text)
    ):
        return "analyze"
    if re.search(r"PLAN FRAGMENT \d+", text):
        verbose_markers = (
            r"cardinality: \d",
            r"column statistics:",
            r"\[\d+: [^,\]]+, [A-Z]+[A-Z0-9(),]*, (true|false)\]",
            r"build runtime filters:",
            r"probe runtime filters:",
            r"partitionsRatio=",
            r"tabletsRatio=",
        )
        if any(re.search(p, text) for p in verbose_markers):
            return "verbose"
        return "explain"
    return "unknown"


# --------------------------------------------------------------------------
# raw profile (get_query_profile)

SECTION_RE = re.compile(r"^(\s*)([^\s-][^:]*?):\s*$")
COUNTER_RE = re.compile(r"^(\s*)- ([^:]+?):(?:\s(.*))?$")
OP_NAME_RE = re.compile(r"^([A-Z][A-Z0-9_]*)(?: \(plan_node_id=(-?\d+)\))?$")
PIPE_RE = re.compile(r"^Pipeline \(id=(\d+)\)$")
FRAG_RE = re.compile(r"^Fragment (\d+)$")


class Section(object):
    __slots__ = ("name", "indent", "counters", "children", "parent")

    def __init__(self, name, indent, parent=None):
        self.name = name
        self.indent = indent
        self.counters = OrderedDict()
        self.children = []
        self.parent = parent

    def child(self, name):
        for c in self.children:
            if c.name == name:
                return c
        return None

    def find_all(self, pred):
        out = []
        stack = list(self.children)
        while stack:
            s = stack.pop(0)
            if pred(s):
                out.append(s)
            stack[0:0] = s.children
        return out


def parse_profile_tree(text):
    root = Section("<root>", -1)
    stack = [root]
    for line in text.split("\n"):
        if not line.strip():
            continue
        m = COUNTER_RE.match(line)
        if m:
            indent = len(m.group(1).expandtabs())
            while len(stack) > 1 and stack[-1].indent >= indent:
                stack.pop()
            key = m.group(2).strip()
            val = (m.group(3) or "").strip()
            sec = stack[-1]
            if key in sec.counters:
                # same key repeated (e.g. per-instance) -> keep first, store suffixed
                i = 2
                while "%s#%d" % (key, i) in sec.counters:
                    i += 1
                key = "%s#%d" % (key, i)
            sec.counters[key] = val
            continue
        m = SECTION_RE.match(line)
        if m:
            indent = len(m.group(1).expandtabs())
            while len(stack) > 1 and stack[-1].indent >= indent:
                stack.pop()
            sec = Section(m.group(2).strip(), indent, stack[-1])
            stack[-1].children.append(sec)
            stack.append(sec)
    return root


def merged_metrics(op_sec):
    """Operator counters: own + CommonMetrics + UniqueMetrics (+ nested sections)."""
    out = OrderedDict(op_sec.counters)
    for c in op_sec.children:
        for k, v in c.counters.items():
            out.setdefault(k, v)
        for gc in c.children:  # e.g. scanner sub-sections in some versions
            for k, v in gc.counters.items():
                out.setdefault(k, v)
    return out


def metric(mx, *names):
    for n in names:
        if n in mx and mx[n] != "":
            return mx[n]
    return None


def t(mx, *names):
    return parse_time(metric(mx, *names))


def c(mx, *names):
    return parse_count(metric(mx, *names))


def b(mx, *names):
    return parse_bytes(metric(mx, *names))


def digest_profile(text, top):
    root = parse_profile_tree(text)
    query = root.child("Query") or root
    summary = query.child("Summary") or Section("Summary", 0)
    execution = query.child("Execution") or query
    out = []
    flags = []

    # ---- summary
    s = summary.counters
    e = execution.counters
    out.append("# StarRocks query profile digest\n")
    out.append("## Summary")
    for label, keys in (
        ("Query ID", ("Query ID",)),
        ("Version", ("StarRocks Version",)),
        ("State", ("Query State",)),
        ("Total", ("Total",)),
        ("Query type", ("Query Type",)),
        ("User / DB", ("User",)),
        ("Warehouse", ("Warehouse",)),
    ):
        v = metric(s, *keys)
        if label == "User / DB" and v:
            v = "%s / %s" % (v, s.get("Default Db", "-"))
        if v:
            out.append("- %s: %s" % (label, v))
    sql = s.get("Sql Statement")
    if sql:
        out.append("- SQL: `%s`" % (sql if len(sql) <= 300 else sql[:300] + " ..."))
    nd = s.get("NonDefaultSessionVariables") or s.get("Variables")
    if nd and len(nd) < 600:
        out.append("- Non-default variables: %s" % nd)

    exec_keys = (
        "QueryExecutionWallTime", "QueryCumulativeCpuTime", "QueryCumulativeOperatorTime",
        "QueryCumulativeScanTime", "QueryCumulativeNetworkTime", "QueryPeakScheduleTime",
        "ResultDeliverTime", "QueryPeakMemoryUsage", "QueryAllocatedMemoryUsage",
        "QuerySumMemoryUsage", "QueryDeallocatedMemoryUsage", "QuerySpillBytes",
    )
    present = [(k, e[k]) for k in exec_keys if k in e]
    if present:
        out.append("\n## Execution totals")
        for k, v in present:
            out.append("- %s: %s" % (k, v))
    wall = t(e, "QueryExecutionWallTime") or parse_time(s.get("Total"))
    cum_op = t(e, "QueryCumulativeOperatorTime")
    cum_scan = t(e, "QueryCumulativeScanTime")
    cum_net = t(e, "QueryCumulativeNetworkTime")
    if cum_op and cum_scan is not None:
        out.append("- Scan share of cumulative operator time: %.1f%%" % pct(cum_scan, cum_op))
        if pct(cum_scan, cum_op) >= 60:
            flags.append("SCAN-BOUND: QueryCumulativeScanTime is %.0f%% of cumulative operator time"
                         % pct(cum_scan, cum_op))
    if cum_op and cum_net and pct(cum_net, cum_op) >= 30:
        flags.append("NETWORK-HEAVY: QueryCumulativeNetworkTime is %.0f%% of cumulative operator time"
                     % pct(cum_net, cum_op))
    spill = b(e, "QuerySpillBytes")
    if spill:
        flags.append("SPILL: query spilled %s to disk" % fmt_bytes(spill))
    sched = t(e, "QueryPeakScheduleTime")
    if sched and wall and pct(sched, wall) >= 20:
        flags.append("SCHEDULING: QueryPeakScheduleTime is %.0f%% of wall time (CPU contention / too many drivers?)"
                     % pct(sched, wall))
    rdt = t(e, "ResultDeliverTime")
    if rdt and wall and pct(rdt, wall) >= 20:
        flags.append("CLIENT-SLOW: ResultDeliverTime is %.0f%% of wall time (client fetching slowly / huge result)"
                     % pct(rdt, wall))

    # ---- topology
    topo_raw = e.get("Topology")
    if topo_raw:
        try:
            topo = json.loads(topo_raw)
            nodes = {n["id"]: n for n in topo.get("nodes", [])}
            out.append("\n## Plan shape (Topology)")
            out.append("```")
            seen = set()

            def walk(nid, depth):
                if nid not in nodes or nid in seen:
                    return
                seen.add(nid)
                n = nodes[nid]
                out.append("%s%s (id=%s)" % ("  " * depth, n.get("name"), nid))
                for ch in n.get("children", []):
                    walk(ch, depth + 1)

            walk(topo.get("rootId"), 0)
            out.append("```")
        except (ValueError, KeyError, TypeError):
            pass

    # ---- operators
    ops = []
    for frag in execution.find_all(lambda x: FRAG_RE.match(x.name)):
        fid = FRAG_RE.match(frag.name).group(1)
        backend_num = frag.counters.get("BackendNum")
        for pipe in [ch for ch in frag.children if PIPE_RE.match(ch.name)]:
            pid = PIPE_RE.match(pipe.name).group(1)
            pc = pipe.counters
            for op in pipe.children:
                m = OP_NAME_RE.match(op.name)
                if not m:
                    continue
                mx = merged_metrics(op)
                ops.append({
                    "frag": fid, "pipe": pid, "name": m.group(1),
                    "node": m.group(2), "mx": mx, "pipe_mx": pc, "backends": backend_num,
                })

    if not ops:
        out.append("\n_No operators found. Is this a pipeline-engine profile (StarRocks 3.x)?_")
        return "\n".join(out)

    for o in ops:
        mx = o["mx"]
        o["time"] = t(mx, "OperatorTotalTime") or 0.0
        o["tmax"] = t(mx, "__MAX_OF_OperatorTotalTime")
        o["tmin"] = t(mx, "__MIN_OF_OperatorTotalTime")
        o["push"] = c(mx, "PushRowNum")
        o["pull"] = c(mx, "PullRowNum")
    total_time = sum(o["time"] for o in ops) or 1.0

    out.append("\n## Top operators by OperatorTotalTime")
    out.append("Merged profiles show the per-instance average; max/min are across instances.\n")
    out.append("| # | Operator | node | F/P | time | share | max | max/avg | rows in | rows out |")
    out.append("|---|---|---|---|---|---|---|---|---|---|")
    for i, o in enumerate(sorted(ops, key=lambda x: -x["time"])[:top], 1):
        skew = (o["tmax"] / o["time"]) if (o["tmax"] and o["time"]) else None
        out.append("| %d | %s | %s | %s/%s | %s | %.1f%% | %s | %s | %s | %s |" % (
            i, o["name"], o["node"] if o["node"] is not None else "-", o["frag"], o["pipe"],
            fmt_time(o["time"]), pct(o["time"], total_time), fmt_time(o["tmax"]),
            ("%.1fx" % skew) if skew else "-", fmt_count(o["push"]), fmt_count(o["pull"])))

    # per plan node
    by_node = OrderedDict()
    for o in ops:
        if o["node"] is None or o["node"] == "-1":
            continue
        d = by_node.setdefault(o["node"], {"time": 0.0, "names": []})
        d["time"] += o["time"]
        if o["name"] not in d["names"]:
            d["names"].append(o["name"])
    if by_node:
        out.append("\n## Time by plan node (sum of its operators)")
        out.append("| plan_node_id | operators | time | share |")
        out.append("|---|---|---|---|")
        for nid, d in sorted(by_node.items(), key=lambda kv: -kv[1]["time"])[:top]:
            out.append("| %s | %s | %s | %.1f%% |" % (nid, ", ".join(d["names"]), fmt_time(d["time"]),
                                                     pct(d["time"], total_time)))
        hot_nid, hot = max(by_node.items(), key=lambda kv: kv[1]["time"])
        if pct(hot["time"], total_time) >= 30:
            flags.append("HOTSPOT: plan node %s (%s) takes %.0f%% of operator time"
                         % (hot_nid, "/".join(hot["names"]), pct(hot["time"], total_time)))

    # skew
    for o in ops:
        if o["tmax"] and o["time"] and o["tmax"] >= 100e6 and o["tmax"] / o["time"] >= 2.5:
            flags.append("TIME-SKEW: %s (node %s) max %s vs avg %s (%.1fx) -> data or instance skew"
                         % (o["name"], o["node"], fmt_time(o["tmax"]), fmt_time(o["time"]),
                            o["tmax"] / o["time"]))
        for key in ("PushRowNum", "PullRowNum"):
            mx_, mn_ = c(o["mx"], "__MAX_OF_" + key), c(o["mx"], "__MIN_OF_" + key)
            if mx_ and mx_ >= 1e5 and (mn_ == 0 or (mn_ and mx_ / mn_ >= 5)):
                flags.append("ROW-SKEW: %s (node %s) %s max %s vs min %s"
                             % (o["name"], o["node"], key, fmt_count(mx_), fmt_count(mn_)))
                break

    # ---- scans
    scans = [o for o in ops if o["name"].endswith("_SCAN") or o["name"] in ("OLAP_SCAN", "CONNECTOR_SCAN")]
    if scans:
        out.append("\n## Scans")
        scan_keys = (
            "Table", "Rollup", "TabletCount", "MorselsCount", "SharedScan", "PushdownPredicates",
            "Predicates", "PushdownAccessPaths", "RawRowsRead", "RowsRead", "BytesRead",
            "CompressedBytesRead", "UncompressedBytesRead", "ScanTime", "IOTaskExecTime",
            "IOTaskWaitTime", "IOTime", "SegmentInit", "SegmentRead", "ReadPagesNum",
            "CachedPagesNum", "ShortKeyFilterRows", "SegmentZoneMapFilterRows",
            "ZoneMapIndexFilterRows", "BloomFilterFilterRows", "BitmapIndexFilterRows",
            "DelVecFilterRows", "PredFilterRows", "SegmentRuntimeZoneMapFilterRows",
            "RuntimeFilterRows", "JoinRuntimeFilterInputRows", "JoinRuntimeFilterOutputRows",
            "RuntimeInFilterNum", "RuntimeBloomFilterNum",
        )
        for o in scans:
            mx = o["mx"]
            out.append("\n### %s (plan_node_id=%s) — %s" % (o["name"], o["node"], fmt_time(o["time"])))
            for k in scan_keys:
                if k in mx and mx[k] != "":
                    v = mx[k]
                    out.append("- %s: %s" % (k, v if len(v) <= 300 else v[:300] + " ..."))
            for k, v in mx.items():  # shared-data / data cache / external
                if (("Remote" in k or "Cache" in k or "LocalDisk" in k) and not k.startswith("__")
                        and k not in scan_keys):
                    out.append("- %s: %s" % (k, v))
            raw, read = c(mx, "RawRowsRead"), c(mx, "RowsRead")
            if raw and read is not None and raw >= 1e6:
                ratio = read / raw
                out.append("- => %.1f%% of raw rows survive storage-level filtering" % (100 * ratio))
                if ratio <= 0.1:
                    flags.append("LATE-FILTER: %s node %s reads %s raw rows but keeps %.1f%% — predicate "
                                 "evaluated after reading; check sort key / zonemap / bloom filter / partition pruning"
                                 % (o["name"], o["node"], fmt_count(raw), 100 * ratio))
            wait, ex = t(mx, "IOTaskWaitTime"), t(mx, "IOTaskExecTime")
            if wait and ex and wait > ex and wait >= 500e6:
                flags.append("IO-QUEUE: %s node %s IOTaskWaitTime %s > IOTaskExecTime %s — scan threads "
                             "saturated (concurrency) rather than slow IO" % (o["name"], o["node"],
                                                                              fmt_time(wait), fmt_time(ex)))
            preds = metric(mx, "Predicates")
            pushed = metric(mx, "PushdownPredicates")
            if preds and pushed in ("0", None) and preds not in ("", "[]"):
                flags.append("NO-PUSHDOWN: %s node %s has Predicates but PushdownPredicates=%s"
                             % (o["name"], o["node"], pushed))

    # ---- joins
    builds = {o["node"]: o for o in ops if o["name"] in ("HASH_JOIN_BUILD", "NL_JOIN_BUILD")}
    probes = {o["node"]: o for o in ops if o["name"] in ("HASH_JOIN_PROBE", "NL_JOIN_PROBE")}
    if builds or probes:
        out.append("\n## Joins")
        out.append("| node | type | distribution | build rows | probe rows in | rows out | hash table mem | build time | probe time |")
        out.append("|---|---|---|---|---|---|---|---|---|")
        for nid in sorted(set(builds) | set(probes), key=lambda x: int(x) if x else 0):
            bo, po = builds.get(nid), probes.get(nid)
            bmx = bo["mx"] if bo else {}
            pmx = po["mx"] if po else {}
            jtype = metric(bmx, "JoinType") or metric(pmx, "JoinType") or ("NESTLOOP" if (bo and bo["name"].startswith("NL")) else "-")
            dist = metric(bmx, "DistributionMode") or metric(pmx, "DistributionMode") or "-"
            brows = bo["push"] if bo else None
            prows = po["push"] if po else None
            orows = po["pull"] if po else None
            mem = b(bmx, "HashTableMemoryUsage", "PeakMemoryUsage")
            out.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                nid, jtype, dist, fmt_count(brows), fmt_count(prows), fmt_count(orows), fmt_bytes(mem),
                fmt_time(bo["time"]) if bo else "-", fmt_time(po["time"]) if po else "-"))
            jp = metric(bmx, "JoinPredicates") or metric(pmx, "JoinPredicates")
            if jp:
                out.append("|  | predicates: `%s` |||||||| " % jp[:200])
            if brows and prows is not None and brows > max(prows, 1) * 2 and brows >= 1e6:
                flags.append("JOIN-ORDER: node %s build side (%s rows) is larger than probe side (%s rows) — "
                             "stale stats or bad reorder" % (nid, fmt_count(brows), fmt_count(prows)))
            if "BROADCAST" in dist.upper() and brows and brows >= 5e6:
                flags.append("BIG-BROADCAST: node %s broadcasts %s build rows to every instance — consider "
                             "[shuffle] / bucket shuffle" % (nid, fmt_count(brows)))
            if orows and prows and orows >= prows * 10 and orows >= 1e6:
                flags.append("JOIN-EXPLOSION: node %s outputs %s rows from %s probe rows (%.0fx) — "
                             "non-unique keys or missing join condition" % (nid, fmt_count(orows),
                                                                             fmt_count(prows), orows / prows))
            if bo and bo["name"].startswith("NL"):
                flags.append("NESTLOOP: node %s is a nested-loop join (no usable equi-join condition)" % nid)

    # ---- aggregations
    aggs = [o for o in ops if o["name"].startswith("AGGREGATE")]
    if aggs:
        out.append("\n## Aggregations")
        out.append("| operator | node | time | rows in | rows out | hash table size | hash mem | pass-through |")
        out.append("|---|---|---|---|---|---|---|---|")
        for o in aggs:
            mx = o["mx"]
            out.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
                o["name"], o["node"], fmt_time(o["time"]), fmt_count(o["push"]), fmt_count(o["pull"]),
                fmt_count(c(mx, "HashTableSize")), fmt_bytes(b(mx, "HashTableMemoryUsage")),
                fmt_count(c(mx, "PassThroughRowCount"))))
            if o["name"] == "AGGREGATE_STREAMING_SINK" and o["push"] and o["push"] >= 1e6:
                pt = c(mx, "PassThroughRowCount") or 0
                if pt / o["push"] >= 0.8:
                    flags.append("PREAGG-INEFFECTIVE: node %s streaming pre-aggregation passed through %.0f%% "
                                 "of %s rows (high-cardinality GROUP BY)" % (o["node"], 100 * pt / o["push"],
                                                                             fmt_count(o["push"])))

    # ---- exchanges
    xs = [o for o in ops if o["name"] == "EXCHANGE_SINK"]
    if xs:
        out.append("\n## Exchanges (sinks)")
        out.append("| node | part type | rows | bytes sent | network time | time |")
        out.append("|---|---|---|---|---|---|")
        for o in sorted(xs, key=lambda x: -(b(x["mx"], "BytesSent") or 0)):
            mx = o["mx"]
            out.append("| %s | %s | %s | %s | %s | %s |" % (
                o["node"], metric(mx, "PartType") or "-", fmt_count(o["push"]),
                fmt_bytes(b(mx, "BytesSent")), metric(mx, "NetworkTime") or "-", fmt_time(o["time"])))

    # ---- sorts / analytic
    for o in ops:
        if o["name"] in ("LOCAL_SORT_SINK", "PARTITION_SORT_SINK", "ANALYTIC_SINK", "SORT_SINK") and \
                pct(o["time"], total_time) >= 20:
            flags.append("SORT-HEAVY: %s node %s takes %.0f%% of operator time (%s rows)"
                         % (o["name"], o["node"], pct(o["time"], total_time), fmt_count(o["push"])))

    # ---- spill per operator
    for o in ops:
        for k, v in o["mx"].items():
            if "Spill" in k and not k.startswith("__") and (parse_bytes(v) or 0) > 0:
                flags.append("OP-SPILL: %s node %s %s=%s" % (o["name"], o["node"], k, v))
                break

    # ---- pipelines (blocking)
    pipes = OrderedDict()
    for o in ops:
        pipes.setdefault((o["frag"], o["pipe"]), o["pipe_mx"])
    rows = []
    for (fid, pid), pc in pipes.items():
        drv = t(pc, "DriverTotalTime")
        if not drv:
            continue
        rows.append((fid, pid, pc.get("DegreeOfParallelism", "-"), drv, t(pc, "ActiveTime"),
                     t(pc, "PendingTime"), t(pc, "InputEmptyTime"), t(pc, "OutputFullTime"),
                     t(pc, "PreconditionBlockTime"), t(pc, "ScheduleTime")))
    if rows:
        out.append("\n## Pipelines")
        out.append("| F/P | DOP | DriverTotal | Active | Pending | InputEmpty | OutputFull | PreconditionBlock | Schedule |")
        out.append("|---|---|---|---|---|---|---|---|---|")
        for r in sorted(rows, key=lambda x: -x[3])[:top]:
            out.append("| %s/%s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                r[0], r[1], r[2], fmt_time(r[3]), fmt_time(r[4]), fmt_time(r[5]), fmt_time(r[6]),
                fmt_time(r[7]), fmt_time(r[8]), fmt_time(r[9])))
            if r[9] and r[4] and r[9] > r[4] and r[9] >= 500e6:
                flags.append("SCHEDULE-WAIT: pipeline %s/%s ScheduleTime %s > ActiveTime %s — BE CPU contention"
                             % (r[0], r[1], fmt_time(r[9]), fmt_time(r[4])))
            if r[8] and r[3] and pct(r[8], r[3]) >= 50 and r[8] >= 1e9:
                flags.append("BLOCKED-ON-BUILD: pipeline %s/%s spends %s in PreconditionBlockTime (waiting for "
                             "join build / runtime filter)" % (r[0], r[1], fmt_time(r[8])))

    out.append("\n## Flags (heuristics — verify in raw text)")
    if flags:
        seen = set()
        for f in flags:
            if f not in seen:
                seen.add(f)
                out.append("- " + f)
    else:
        out.append("- none triggered")
    return "\n".join(out)


# --------------------------------------------------------------------------
# EXPLAIN / EXPLAIN VERBOSE / EXPLAIN COSTS

PLAN_NODE_RE = re.compile(r"^(?P<prefix>[\s|]*?)(?:\|----)?(?P<id>\d+):(?P<name>[A-Za-z][A-Za-z0-9_ \-]*?)(?:\s*\((?P<arg>[^)]*)\))?\s*$")
FRAG_HDR_RE = re.compile(r"^\s*PLAN FRAGMENT (\d+)")


def digest_plan(text, kind, top):
    lines = text.split("\n")
    frags = []
    cur_frag = None
    cur_node = None
    for raw in lines:
        m = FRAG_HDR_RE.match(raw)
        if m:
            cur_frag = {"id": m.group(1), "attrs": [], "nodes": []}
            frags.append(cur_frag)
            cur_node = None
            continue
        if cur_frag is None:
            continue
        m = PLAN_NODE_RE.match(raw)
        if m and not raw.strip().startswith("EXCHANGE ID"):
            cur_node = {"id": int(m.group("id")), "name": m.group("name").strip(),
                        "arg": (m.group("arg") or "").strip(), "attrs": []}
            cur_frag["nodes"].append(cur_node)
            continue
        s = raw.strip().lstrip("|").strip()
        if not s:
            continue
        if cur_node is None:
            cur_frag["attrs"].append(s)
        else:
            cur_node["attrs"].append(s)

    out = ["# StarRocks %s digest\n" % ("EXPLAIN VERBOSE/COSTS" if kind == "verbose" else "EXPLAIN")]
    flags = []
    all_nodes = [(f["id"], n) for f in frags for n in f["nodes"]]
    out.append("- Fragments: %d, plan nodes: %d, exchanges: %d" % (
        len(frags), len(all_nodes), sum(1 for _, n in all_nodes if n["name"].upper() == "EXCHANGE")))

    out.append("\n## Fragments")
    for f in frags:
        part = next((a for a in f["attrs"] if a.upper().startswith(("PARTITION:", "INPUT PARTITION:"))), "")
        sink = [a for a in f["attrs"] if not a.upper().startswith(("OUTPUT EXPRS", "PARTITION:", "INPUT PARTITION:"))]
        out.append("- F%s %s | sink: %s | nodes: %s" % (
            f["id"], part, " / ".join(sink[:3]) or "-",
            ", ".join("%d:%s%s" % (n["id"], n["name"], (" (%s)" % n["arg"]) if n["arg"] else "") for n in f["nodes"])))

    def attr(n, *keys):
        for a in n["attrs"]:
            for k in keys:
                if a.lower().startswith(k.lower()):
                    return a[len(k):].strip().lstrip(":=").strip()
        return None

    def find_kv(n, key):
        pat = re.compile(r"(?:^|[\s,])%s[=:]\s*([^,\s]+)" % re.escape(key), re.I)
        for a in n["attrs"]:
            m = pat.search(a)
            if m:
                return m.group(1)
        return None

    def card(n):
        v = find_kv(n, "cardinality")
        return parse_count(v) if v else None

    scans = [(fid, n) for fid, n in all_nodes if "SCAN" in n["name"].upper()]
    if scans:
        out.append("\n## Scans")
        out.append("| node | type | table | partitions | tablets | cardinality | preagg | predicates |")
        out.append("|---|---|---|---|---|---|---|---|")
        for fid, n in scans:
            table = attr(n, "TABLE:", "table:") or "-"
            table = table.split(",")[0].strip()
            parts = find_kv(n, "partitions") or find_kv(n, "partitionsRatio") or "-"
            tablets = find_kv(n, "tabletRatio") or find_kv(n, "tabletsRatio") or "-"
            preagg = attr(n, "PREAGGREGATION:", "preAggregation:") or "-"
            preds = attr(n, "PREDICATES:", "Predicates:") or ""
            cd = card(n)
            out.append("| %d | %s | %s | %s | %s | %s | %s | %s |" % (
                n["id"], n["name"], table, parts, tablets, fmt_count(cd), preagg.split(",")[0],
                ("`%s`" % preds[:120]) if preds else "-"))
            pm = re.match(r"(\d+)/(\d+)", parts)
            if pm and int(pm.group(2)) > 1 and pm.group(1) == pm.group(2):
                flags.append("NO-PARTITION-PRUNING: scan %d on %s reads all %s partitions"
                             % (n["id"], table, pm.group(2)))
            if preagg.upper().startswith("OFF"):
                reason = attr(n, "PREAGGREGATION:", "preAggregation:")
                flags.append("PREAGG-OFF: scan %d on %s (%s) — Aggregate/Unique key table merges at read time"
                             % (n["id"], table, reason))
            if cd is not None and cd <= 1 and table != "-":
                flags.append("STATS?: scan %d on %s estimates cardinality=%s — statistics likely missing/stale"
                             % (n["id"], table, fmt_count(cd)))
            if not preds and n["name"] in ("OlapScanNode",) and pm and int(pm.group(2)) > 1:
                flags.append("NO-FILTER: scan %d on %s has no predicates" % (n["id"], table))
            for a in n["attrs"]:
                if "UNKNOWN" in a and ("statistics" in a.lower() or "-->" in a):
                    flags.append("STATS-UNKNOWN: scan %d on %s has columns with unknown statistics" % (n["id"], table))
                    break

    joins = [(fid, n) for fid, n in all_nodes if "JOIN" in n["name"].upper()]
    if joins:
        out.append("\n## Joins")
        out.append("| node | algorithm | join op | colocate | equi-conjunct | cardinality | runtime filters |")
        out.append("|---|---|---|---|---|---|---|")
        for fid, n in joins:
            op = attr(n, "join op:") or "-"
            colo = attr(n, "colocate:") or "-"
            eq = attr(n, "equal join conjunct:") or ""
            rf = any("runtime filter" in a.lower() for a in n["attrs"])
            cd = card(n)
            out.append("| %d | %s | %s | %s | %s | %s | %s |" % (
                n["id"], n["name"], op, colo.split(",")[0], ("`%s`" % eq[:80]) if eq else "-",
                fmt_count(cd), "yes" if rf else "-"))
            upper = (n["name"] + " " + op).upper()
            if "NESTLOOP" in upper or "CROSS" in upper:
                flags.append("NESTLOOP/CROSS: join %d (%s) — no usable equi-join condition" % (n["id"], op))
            elif not eq:
                flags.append("NO-EQUI-CONJUNCT: join %d (%s) has no equal join conjunct" % (n["id"], op))
            if "BROADCAST" in upper:
                # build side = the child after "|----" : approximate by next EXCHANGE / node cardinality
                flags.append("CHECK-BROADCAST: join %d is BROADCAST — confirm the build side is small "
                             "(build rows x #instances is sent over the network)" % n["id"])
            others = attr(n, "other join conjunct:") or attr(n, "other predicates:")
            if others:
                flags.append("POST-JOIN-FILTER: join %d evaluates `%s` after the join" % (n["id"], others[:100]))

    aggs = [(fid, n) for fid, n in all_nodes if n["name"].upper().startswith("AGGREGATE")]
    if aggs:
        out.append("\n## Aggregations")
        for fid, n in aggs:
            out.append("- %d:AGGREGATE (%s) in F%s | group by: %s | output: %s" % (
                n["id"], n["arg"], fid, (attr(n, "group by:") or "-")[:120], (attr(n, "output:") or "-")[:120]))
        phases = [n["arg"] for _, n in aggs]
        if len(aggs) >= 3:
            flags.append("MULTI-PHASE-AGG: %d aggregation nodes (%s) — typical of COUNT(DISTINCT)/multi-stage"
                         % (len(aggs), "; ".join(phases)))

    for fid, n in all_nodes:
        nm = n["name"].upper()
        if nm in ("SORT", "TOP-N", "ANALYTIC", "UNION", "INTERSECT", "EXCEPT", "REPEAT_NODE", "TABLE FUNCTION"):
            pass
        if nm == "SORT" and not any("limit" in a.lower() for a in n["attrs"]):
            flags.append("FULL-SORT: node %d sorts without LIMIT" % n["id"])

    mv = [a for _, n in scans for a in n["attrs"] if "MaterializedView" in a]
    if mv:
        out.append("\n- Materialized view rewrite markers: %s" % "; ".join(mv[:5]))

    out.append("\n## Flags (heuristics — verify in raw text)")
    if flags:
        for f in OrderedDict.fromkeys(flags):
            out.append("- " + f)
    else:
        out.append("- none triggered")
    return "\n".join(out)


# --------------------------------------------------------------------------
# EXPLAIN ANALYZE / ANALYZE PROFILE

AN_NODE_RE = re.compile(r"^(?P<prefix>[\s│├└─|`+\-]*)(?:<[A-Z]+>\s*)?(?P<name>[A-Z][A-Z0-9_]*(?: \([a-z ]+\))?) \(id=(?P<id>-?\d+)\)")


def digest_analyze(text, top):
    lines = text.split("\n")
    out = ["# StarRocks EXPLAIN ANALYZE digest\n"]
    flags = []
    # summary block = lines until first "Fragment N"
    summ = []
    for l in lines:
        if re.match(r"^\s*Fragment \d+", l):
            break
        summ.append(l.rstrip())
    out.append("## Summary (verbatim)")
    out.append("```")
    out.extend([l for l in summ if l.strip()][:60])
    out.append("```")

    nodes = []
    cur = None
    for l in lines:
        m = AN_NODE_RE.match(l)
        if m:
            cur = {"id": m.group("id"), "name": m.group("name"), "attrs": {}}
            nodes.append(cur)
            continue
        if cur is None:
            continue
        s = re.sub(r"^[\s│├└─|]+", "", l).strip()
        km = re.match(r"^([A-Za-z][A-Za-z0-9_ ]*?):\s*(.*)$", s)
        if km and km.group(1) not in cur["attrs"]:
            cur["attrs"][km.group(1)] = km.group(2)

    if nodes:
        out.append("\n## Nodes: time and estimate accuracy")
        out.append("| id | node | time | share | est rows | actual rows | error | peak mem |")
        out.append("|---|---|---|---|---|---|---|---|")
        rows = []
        for n in nodes:
            a = n["attrs"]
            tt = a.get("TotalTime", "")
            tm = re.match(r"(\S+)(?:\s*\(([\d.]+)%\))?", tt)
            tns = parse_time(tm.group(1)) if tm else None
            share = float(tm.group(2)) if (tm and tm.group(2)) else None
            est = None
            em = re.search(r"row:\s*([^,\]]+)", a.get("Estimates", ""))
            if em:
                est = parse_count(em.group(1))
            act = parse_count(a.get("OutputRows", "").split(" [")[0]) if a.get("OutputRows") else None
            err = None
            if est is not None and act is not None and max(est, act) >= 1000:
                err = max(est, act) / max(min(est, act), 1)
            rows.append((n, tns, share, est, act, err, a.get("PeakMemory", "-").split(",")[0]))
        for n, tns, share, est, act, err, mem in sorted(rows, key=lambda r: -(r[1] or 0))[:max(top, 15)]:
            out.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
                n["id"], n["name"], fmt_time(tns), ("%.1f%%" % share) if share is not None else "-",
                fmt_count(est), fmt_count(act), ("%.0fx" % err) if err else "-", mem))
        for n, tns, share, est, act, err, mem in rows:
            if share is not None and share >= 30:
                flags.append("HOTSPOT: %s (id=%s) takes %.0f%% of time" % (n["name"], n["id"], share))
            if err and err >= 10:
                flags.append("ESTIMATE-ERROR: %s (id=%s) estimated %s rows, actual %s (%.0fx) — refresh statistics"
                             % (n["name"], n["id"], fmt_count(est), fmt_count(act), err))
    sp = re.search(r"Spill\w*:\s*([\d.]+\s*[KMGT]?B)", text)
    if sp and (parse_bytes(sp.group(1)) or 0) > 0:
        flags.append("SPILL: %s" % sp.group(0))

    out.append("\n## Flags (heuristics — verify in raw text)")
    out.extend(["- " + f for f in OrderedDict.fromkeys(flags)] or ["- none triggered"])
    return "\n".join(out)


# --------------------------------------------------------------------------

def decode_bytes(data):
    """Decode file bytes: BOM-aware (PowerShell '>' writes UTF-16), then UTF-8, then cp949."""
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    if len(data) >= 4 and data[1:2] == b"\x00" and data[3:4] == b"\x00":
        return data.decode("utf-16-le", errors="replace")  # UTF-16LE without BOM
    for enc in ("utf-8", "cp949"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", errors="replace")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", default="-")
    ap.add_argument("--kind", choices=("auto", "explain", "verbose", "analyze", "profile"), default="auto")
    ap.add_argument("--top", type=int, default=10)
    args = ap.parse_args(argv)
    # Windows consoles/pipes may default to cp949 etc.; always emit UTF-8
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if args.file == "-":
        data = sys.stdin.buffer.read()
    else:
        with open(args.file, "rb") as fh:
            data = fh.read()
    raw = decode_bytes(data)
    text = normalize(raw)
    kind = detect_kind(text) if args.kind == "auto" else args.kind
    if kind == "profile":
        print(digest_profile(text, args.top))
    elif kind in ("explain", "verbose"):
        print(digest_plan(text, kind, args.top))
    elif kind == "analyze":
        print(digest_analyze(text, args.top))
    else:
        sys.stderr.write("Could not detect input kind; pass --kind explain|verbose|analyze|profile\n")
        return 2
    sys.stderr.write("[sr_digest] kind=%s\n" % kind)
    return 0


if __name__ == "__main__":
    sys.exit(main())
