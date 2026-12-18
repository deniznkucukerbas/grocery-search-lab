"""Small CLI for local capacity reservations and measurements."""

import argparse
import json
import os
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def api(path="/api/state", **body):
    url = "http://127.0.0.1:" + str(int(os.getenv("LAB_PORT", "8765"))) + path
    data = json.dumps(body).encode() if body else None
    req = Request(url, data, {"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=15) as resp:
            return json.load(resp)
    except HTTPError as e:
        raise ValueError(e.read().decode()) from None


def run(action, **args):
    if action == "proposal":
        return api("/api/proposal")
    if action == "check":
        return api("/api/action", action=action, paths=args.get("paths"))
    if action in ("clear-team", "restore-team"):
        api("/api/action", action=action)
        return run("check")
    state = (
        api()
        if action in ("status", "capacity", "report")
        else api("/api/action", action=action, **args)
    )
    if action == "capacity":
        return state["capacity"]
    d = state["run"]
    if action == "report":
        return d or {}
    return dict(
        engine=state["engine"],
        capacity=state["capacity"],
        run=None
        if not d
        else {
            **{k: d[k] for k in ("id", "status", "active", "summary")},
            "completed": len(d["rows"]),
            "total": len(d["plan"]),
            "recent": d["events"][-4:],
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "action",
        choices="proposal check status capacity report start pause resume end reserve release clear-team restore-team".split(),
    )
    p.add_argument("--n", type=int, default=150)
    p.add_argument("--reps", type=int, default=1)
    p.add_argument("--stress", action="store_true")
    p.add_argument("--focus")
    p.add_argument("--path", dest="paths", action="append")
    try:
        print(json.dumps(run(**vars(p.parse_args())), indent=2))
    except (OSError, ValueError) as e:
        sys.exit(str(e))
