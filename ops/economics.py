"""Compute fixed-volume scenario comparisons from raw replay samples."""

import math
from statistics import median

ARMS = ("current", "launch", "candidate")


def per_thousand(row):
    if row["success"] <= 0:
        return None
    return row["cpu_ms"] / row["success"]  # ms/request = seconds per 1000 requests


def required_hosts(cpu, rps, cfg):
    raw = rps * cpu / 1000 / cfg["vcpu_per_instance"] / cfg["utilization"]
    return max(cfg["minimum_instances"], math.ceil(raw))


def evaluate(rows, cfg):
    summary, stops = {}, []
    for arm in ARMS:
        group = [r for r in rows if r["arm"] == arm]
        if not group:
            continue
        details = {}
        for k, point in cfg["profiles"].items():
            reps = [r for r in group if r["profile"] == k]
            if not reps or any(r["success"] <= 0 for r in reps):
                continue
            cpu = median([per_thousand(r) for r in reps])
            hosts = required_hosts(cpu, point["rps"], cfg)
            details[k] = dict(
                cpu=cpu,
                p99=max(r["p99_ms"] for r in reps),
                hosts=hosts,
                n=len(reps),
                cost=round(hosts * cfg["usd_per_instance_hour"] * point["hours"] * cfg["days"], 2),
            )
        volume = sum(v["rps"] * v["hours"] * 3600 * cfg["days"] for v in cfg["profiles"].values())
        complete = all(not pt["hours"] or k in details for k, pt in cfg["profiles"].items())
        spend = round(sum(p["cost"] for p in details.values()), 2) if complete else None
        successful = sum(r["success"] for r in group)
        total = sum(r["requests"] for r in group)
        summary[arm] = dict(
            details=details,
            monthly=spend,
            unit=spend * 1e6 / volume if complete else None,
            seconds=sum(r["cpu_ms"] for r in group) / successful if successful else None,
            p99=max(r["p99_ms"] for r in group),
            discovery=sum(r["discovery"] for r in group) / len(group),
            success=successful,
            requests=total,
            hedge_pct=100 * sum(r["hedges"] for r in group) / total,
            errors=sum(r["errors"] for r in group),
        )
    if len(summary) < 3 or any(v["monthly"] is None for v in summary.values()):
        return dict(
            arms=summary,
            decision="Incomplete",
            stops=["Awaiting matched trials across all billing periods."],
        )
    cur, launch, candidate = (summary[k] for k in ARMS)
    groups = [{(r["profile"], r["rep"]): r for r in rows if r["arm"] == k} for k in ARMS]
    matched = all(g.keys() == groups[0].keys() for g in groups)
    if not matched:
        return dict(arms=summary, decision="Incomplete", stops=["Unmatched trials."])
    valid = all(r["success"] == r["requests"] and not r["errors"] for r in rows)
    same = all(
        row["checksum"] == groups[1][key]["checksum"]
        and row["discovery"] == groups[1][key]["discovery"]
        for key, row in groups[2].items()
    )
    if not same:
        stops.append("Candidate results differ from PR #142.")
    if not valid:
        stops.append("Request errors or incomplete responses.")
    if candidate["p99"] > cfg["latency_limit_ms"]:
        stops.append("Tail latency above target.")
    if candidate["monthly"] > cur["monthly"]:
        stops.append("Projected serving spend exceeds Current.")
    avoided = launch["monthly"] - candidate["monthly"]
    trial_cost = sum(r.get("worker_s", 0) for r in rows) * cfg["runner_usd_hour"] / 3600
    costs = cfg["agent_spend_usd"] + cfg["review_hours"] * cfg["review_usd_hour"] + trial_cost
    return dict(
        arms=summary,
        decision="Hold" if stops else "Canary eligible",
        stops=stops,
        checksum_ok=same,
        clean=valid,
        avoided=avoided,
        trial_cost=trial_cost,
        work_cost=costs,
        net=avoided - costs,
        net_at_cap=avoided - costs + cfg["agent_spend_usd"] - cfg["agent_cap_usd"],
        headroom=cur["monthly"] - candidate["monthly"],
    )
