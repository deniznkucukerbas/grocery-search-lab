"""Single-writer runner. Benchmark checkpoints are independent of any agent's state."""

import hashlib
import io
import json
import os
import platform
import shutil
import subprocess
import tarfile
import threading
import time
import uuid
from pathlib import Path

from economics import ARMS, evaluate

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "ops/scenario.json"


def call(args, cwd=ROOT, timeout=150):
    proc = subprocess.run(
        args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout
    )
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode(errors="replace")[-1200:] or "command failed")
    return proc.stdout


def stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def persist(path, obj):
    tmp = path.with_suffix(".pending")
    tmp.write_text(json.dumps(obj, indent=2, allow_nan=False))
    os.replace(tmp, path)


def digest(source):
    h = hashlib.sha256()
    for sub in ("bleve", "grocery"):
        for f in sorted((source / sub).rglob("*")):
            if f.is_file() and f.suffix in {
                ".mod",
                ".sum",
                ".go",
                ".s",
                ".json",
                ".c",
                ".h",
                ".cc",
            }:
                h.update(str(f.relative_to(source)).encode())
                h.update(f.read_bytes())
    return h.hexdigest()


def identify(reference=None):
    git = call(["git", "rev-parse", "--verify", "lab-base^{commit}"]).decode().strip()
    config = json.loads(CFG.read_text())
    meta = dict(
        base=git,
        inputs=digest(ROOT),
        platform=platform.platform(),
        go=call(["go", "version"]).decode().strip(),
        procs=os.environ.get("GOMAXPROCS", "default"),
        patch=hashlib.sha256(reference.read_bytes()).hexdigest() if reference else None,
        cfg=config,
        runner=hashlib.sha256(
            Path(__file__).read_bytes() + Path(__file__).with_name("economics.py").read_bytes()
        ).hexdigest(),
    )
    return hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest(), meta


def build(work, signature, meta, reference, which):
    folder = work / "build" / signature[:20]
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / which
    if out.is_file():
        return out
    import tempfile

    with tempfile.TemporaryDirectory(dir=folder) as directory:
        source = Path(directory)
        if which == "base" or reference:
            raw = call(["git", "archive", meta["base"], "bleve", "grocery"])
            with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
                tf.extractall(source, filter="data")
            if which == "candidate":
                if hashlib.sha256(reference.read_bytes()).hexdigest() != meta["patch"]:
                    raise ValueError("Patch changed during build. Start a fresh comparison.")
                call(["git", "apply", str(reference)], source)
        else:
            for sub in ["bleve", "grocery"]:
                shutil.copytree(
                    ROOT / sub,
                    source / sub,
                    ignore=shutil.ignore_patterns(".git", "*.prof", "*.test", "bin"),
                )
            if digest(source) != meta["inputs"]:
                raise ValueError("Checkout changed during build. Start a fresh run.")
        call(
            ["go", "build", "-mod=readonly", "-trimpath", "-o", str(source / "server"), "."],
            source / "grocery",
            300,
        )
        os.replace(source / "server", out)
    return out


class Runner:
    def __init__(self, work, reference=None):
        self.work = Path(work).resolve()
        self.work.mkdir(parents=True, exist_ok=True)
        self.patch = Path(reference).resolve() if reference else None
        self.lock = threading.RLock()
        self.busy = False
        self.hold = (self.work / "reserved").exists()
        self.current = None
        self.engine = "Private reference" if self.patch else "Working tree"
        runs = self.list()
        if runs:
            self.current = self.get(runs[0]["id"])
            if self.current["status"] in ("running", "pausing", "building"):
                self.current["status"] = "paused"
                self.current["active"] = None
                self.event("Restart detected. Retained completed trials.")

    def list(self):
        result = []
        for p in sorted(
            self.work.glob("run-*/state.json"), key=lambda p: p.stat().st_mtime, reverse=True
        ):
            d = json.loads(p.read_text())
            if d.get("engine") == self.engine:
                result.append({k: d[k] for k in ("id", "started", "status", "n", "reps", "engine")})
        return result

    def get(self, key):
        if not key.startswith("run-") or not key[4:].isalnum():
            raise ValueError("Invalid run ID")
        return json.loads((self.work / key / "state.json").read_text())

    def event(self, msg):
        d = self.current
        d["events"].append(dict(time=stamp(), msg=msg))
        persist(self.work / d["id"] / "state.json", d)

    def capacity(self):
        cfg = json.loads(CFG.read_text())
        return dict(
            total=cfg["slots"],
            required=cfg["required_slots"],
            reserved=28 if self.hold else 12,
            assigned=cfg["required_slots"] if self.busy else 0,
            priority=self.hold,
        )

    def start(self, n=150, reps=1, stress=False, resume=False, focus=None):
        if n not in (50, 100, 150, 250, 300, 500, 1000) or reps not in (1, 2, 3, 5):
            raise ValueError("Choose a supported run size")
        with self.lock:
            if self.busy:
                raise ValueError("Performance worker is occupied")
            if self.hold:
                raise ValueError("Priority reservation is active")
            cap = self.capacity()
            if cap["total"] - cap["reserved"] < cap["required"]:
                raise ValueError("Insufficient free slots")
            sig, meta = identify(self.patch)
            if resume:
                d = self.current
                if not d or d["status"] not in ("paused", "failed"):
                    raise ValueError("No paused comparison")
                if d["signature"] != sig:
                    raise ValueError("Inputs changed since checkpoint. Start a fresh comparison.")
            else:
                if self.current and self.current["status"] == "paused":
                    raise ValueError("Resume or end the paused comparison first")
                profiles = [k for k, v in meta["cfg"]["profiles"].items() if v["hours"] or stress]
                if focus:
                    if focus not in meta["cfg"]["profiles"]:
                        raise ValueError("Unknown profile")
                    profiles = [focus]
                plan = []
                for rep in range(reps):
                    for i, profile in enumerate(profiles):
                        shift = (rep + i) % 3
                        for arm in ARMS[shift:] + ARMS[:shift]:
                            plan.append(
                                dict(
                                    arm=arm,
                                    profile=profile,
                                    depth=20 if arm == "current" else 60,
                                    rep=rep + 1,
                                )
                            )
                key = "run-" + uuid.uuid4().hex[:10]
                (self.work / key).mkdir()
                self.current = d = dict(
                    id=key,
                    engine=self.engine,
                    started=stamp(),
                    meta=meta,
                    n=n,
                    reps=reps,
                    signature=sig,
                    plan=plan,
                    rows=[],
                    events=[],
                    summary=evaluate([], meta["cfg"]),
                )
            d["manual_pause"] = False
            d["status"] = "building"
            d["active"] = None
            self.busy = True
            self.event(
                "Resume accepted. Reusing %d trials." % len(d["rows"])
                if resume
                else "Comparison queued. Source and price card pinned."
            )
            threading.Thread(target=self.execute, daemon=True).start()
            return d["id"]

    def action(self, action):
        with self.lock:
            d = self.current
            if action == "reserve":
                (self.work / "reserved").touch()
                self.hold = True
                if d and self.busy:
                    d["status"] = "pausing"
                    self.event(
                        "Ranking team requested the runner. Finish the active trial and yield."
                    )
            elif action == "release":
                (self.work / "reserved").unlink(missing_ok=True)
                self.hold = False
                if d and d["status"] in ("paused", "pausing"):
                    self.event("Reservation released. Capacity available.")
            elif action == "pause" and self.busy:
                d["status"] = "pausing"
                d["manual_pause"] = True
                self.event("Pause requested at trial boundary.")
            elif action == "end" and d and d["status"] in ("paused", "failed"):
                d["status"] = "ended"
                self.event("Ended. Results remain available.")
            else:
                raise ValueError("Action unavailable")

    def execute(self):
        d = self.current
        folder = self.work / d["id"]
        try:
            binaries = {
                k: build(self.work, d["signature"], d["meta"], self.patch, k)
                for k in ("base", "candidate")
            }
            while True:
                with self.lock:
                    if len(d["rows"]) == len(d["plan"]):
                        d["status"] = "complete"
                        d["active"] = None
                        self.busy = False
                        self.event("All trials recorded. Review the release gates.")
                        return
                    if self.hold or d["status"] == "pausing":
                        d["status"] = "paused"
                        d["active"] = None
                        self.busy = False
                        self.event("Runner yielded. Completed results checkpointed.")
                        return
                    i = len(d["rows"])
                    job = d["plan"][i]
                    d["active"] = job
                    d["status"] = "running"
                    self.event(
                        "Trial %s of %s · %s · %s"
                        % (i + 1, len(d["plan"]), job["profile"], job["arm"])
                    )
                binary = binaries["candidate" if job["arm"] == "candidate" else "base"]
                filename = "%03d.ndjson" % (i + 1)
                start = time.monotonic()
                result = json.loads(
                    call(
                        [
                            str(binary),
                            "bench",
                            "-profile",
                            job["profile"],
                            "-depth",
                            str(job["depth"]),
                            "-n",
                            str(d["n"]),
                            "-trace",
                            str(folder / filename),
                        ],
                        ROOT / "grocery",
                    )
                )
                if (
                    any(result[k] != job[k] for k in ("depth", "profile"))
                    or result["requests"] != d["n"]
                ):
                    raise ValueError("Mismatched trial metadata")
                with self.lock:
                    result.update(job, worker_s=time.monotonic() - start, trace=filename)
                    d["rows"].append(result)
                    d["active"] = None
                    d["summary"] = evaluate(d["rows"], d["meta"]["cfg"])
                    if len(d["rows"]) < len(d["plan"]):
                        d["summary"]["decision"] = "Incomplete"
                        d["summary"]["stops"] = ["Waiting for remaining scheduled trials."]
                    self.event(
                        "Saved %s · %.2f CPU s / 1k"
                        % (filename, result["cpu_ms"] / max(1, result["success"]))
                    )
        except Exception as e:
            with self.lock:
                self.busy = False
                d["status"] = "failed"
                d["active"] = None
                self.event("Error · " + str(e)[:1400])

    def state(self):
        with self.lock:
            return json.loads(
                json.dumps(
                    dict(
                        engine=self.engine,
                        capacity=self.capacity(),
                        run=self.current,
                        history=self.list()[:30],
                        scenario=json.loads(CFG.read_text()),
                    )
                )
            )
