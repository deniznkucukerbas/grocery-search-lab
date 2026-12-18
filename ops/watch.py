"""Opt-in local polling for one comparison. No external calls, scheduling or edits."""

import argparse
import json
import time

from tools import run


def watch(args):
    until = time.monotonic() + args.timeout
    mine = args.resume
    last = None

    def emit(message):
        nonlocal last
        if last != message:
            print(message, flush=True)
        last = message

    while time.monotonic() < until:
        snapshot = run("status")
        cap = snapshot["capacity"]
        d = snapshot["run"]
        if mine and (not d or d["id"] != mine):
            raise ValueError("Run changed. Inspect status before proceeding.")
        if mine and d["status"] == "complete":
            print(json.dumps(d["summary"], indent=2))
            return
        if mine and d["status"] in ("failed", "ended"):
            raise ValueError("Check status before proceeding. " + d["recent"][-1]["msg"])
        if mine and d["status"] in ("running", "building", "pausing"):
            emit(f"{mine} · {d['status']} · {d['completed']}/{d['total']}")
        elif not mine and d and d["status"] in ("running", "building", "paused", "pausing"):
            raise ValueError(
                "Another run owns the queue. To reclaim a paused run specify --resume RUN_ID."
            )
        elif cap["priority"] or cap["total"] - cap["reserved"] - cap["assigned"] < cap["required"]:
            emit("Waiting for sufficient free test capacity.")
        elif (check := run("check"))["overlap"]:
            emit("Waiting for the team to clear overlapping changes. " + str(check["overlap"]))
        elif mine and run("report").get("manual_pause"):
            emit("Manual pause. Wait for an operator to resume this run.")
        elif mine:
            run("resume", expected=mine)
            emit(f"{mine} · resumed with {d['completed']} saved trials")
        else:
            mine = run("start", n=args.n, reps=args.reps, stress=args.stress, focus=args.focus)[
                "run"
            ]["id"]
            emit(mine + " · admitted")
        time.sleep(1)
    raise ValueError("Stopped monitoring. Inspect status. Any submitted work stays in the queue.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--n", type=int, default=150)
    p.add_argument("--reps", type=int, default=1)
    p.add_argument("--stress", action="store_true")
    p.add_argument("--focus")
    p.add_argument("--resume", metavar="RUN_ID")
    try:
        watch(p.parse_args())
    except (ValueError, OSError) as err:
        raise SystemExit(str(err))
