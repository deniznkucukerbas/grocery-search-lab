"""Local, single-user HTTP interface for the performance queue and storefront."""

import argparse
import atexit
import json
import mimetypes
import os
import signal
import socket
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen

from activity import assess, checkout, proposal_diff
from economics import evaluate
from runner import ROOT, Runner, build, identify


def serve(extension=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--work", type=Path, default=ROOT / ".work")
    ap.add_argument("--patch", type=Path)
    ap.add_argument("--console", type=Path)
    args = ap.parse_args()
    os.environ.setdefault("GOMAXPROCS", "4")
    queue = Runner(args.work, args.patch)
    activity_file = queue.work / "team-157-finished"

    def activity(paths=None):
        return (
            checkout(not activity_file.exists())
            if paths is None
            else assess(paths, not activity_file.exists())
        )

    address = "127.0.0.1"
    base = f"http://{address}:{args.port}"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, form, *params):
            if form.startswith("code "):
                print(form % params, file=sys.stderr)

        def send(self, data, kind="application/json", status=200):
            if isinstance(data, (dict, list)):
                data = json.dumps(data, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            try:
                self.wfile.write(data)
            except (ConnectionResetError, BrokenPipeError):
                pass

        def valid(self):
            hosts = (f"127.0.0.1:{args.port}", f"localhost:{args.port}")
            if self.headers.get("Host") not in hosts or self.headers.get(
                "Origin", "http://" + hosts[0]
            ) not in tuple("http://" + v for v in hosts):
                self.send_error(403)
                return False
            return True

        def do_POST(self):
            if not self.valid():
                return
            if self.path != "/api/action" or self.headers.get_content_type() != "application/json":
                return self.send_error(400)
            try:
                n = int(self.headers.get("Content-Length", 0))
                if n < 1 or n > 8192:
                    raise ValueError("Invalid payload length")
                p = json.loads(self.rfile.read(n))
                a = p["action"]
                if extension and a.startswith("local-"):
                    if a == "local-start" and (queue.busy or queue.hold):
                        raise ValueError(
                            "Wait for available capacity before starting a controlled experiment."
                        )
                    return self.send(extension(a[6:]))
                if a == "check":
                    return self.send(activity(p.get("paths") or None))
                if a == "clear-team":
                    activity_file.touch()
                elif a == "restore-team":
                    activity_file.unlink(missing_ok=True)
                elif a in ("start", "resume"):
                    if not queue.patch and activity()["overlap"]:
                        raise ValueError("Overlapping edits. Check active work before scheduling.")
                    with queue.lock:
                        if (
                            a == "resume"
                            and p.get("expected")
                            and (queue.current or {}).get("id") != p["expected"]
                        ):
                            raise ValueError("Checkpoint changed. Check run ID.")
                        queue.start(
                            n=int(p.get("n", 150)),
                            reps=int(p.get("reps", 1)),
                            stress=bool(p.get("stress")),
                            resume=a == "resume",
                            focus=p.get("focus"),
                        )
                else:
                    queue.action(a)
                self.send({**queue.state(), "activity": activity([])})
            except Exception as err:
                self.send(dict(error=str(err)), status=409)

        def asset(self, root, path):
            root = root.resolve()
            full = (root / (path or "index.html")).resolve()
            if not full.is_relative_to(root) or not full.is_file():
                return self.send_error(404)
            self.send(
                full.read_bytes(), mimetypes.guess_type(full.name)[0] or "application/octet-stream"
            )

        def do_GET(self):
            if not self.valid():
                return
            parts = urlsplit(self.path)
            path = unquote(parts.path)
            try:
                if path == "/api/state":
                    return self.send({**queue.state(), "activity": activity([])})
                if path == "/api/health":
                    return self.send(dict(ok=True, app="search-lab", engine=queue.engine))
                if path == "/api/search":
                    with urlopen(go_url + "/search?" + parts.query, timeout=10) as r:
                        return self.send(r.read())
                if path.startswith("/api/runs/"):
                    parts = path.split("/")
                    key = parts[3]
                    d = queue.get(key)
                    if len(parts) == 4:
                        return self.send(d)
                    if len(parts) == 5 and parts[4] == "playback" and d["status"] == "complete":
                        return self.send(
                            [
                                evaluate(d["rows"][:n], d["meta"]["cfg"])
                                for n in range(len(d["rows"]) + 1)
                            ]
                        )
                    if len(parts) == 5 and any(v["trace"] == parts[4] for v in d["rows"]):
                        return self.asset(queue.work / key, parts[4])
                    return self.send_error(404)
                if path == "/api/proposal":
                    return self.send(
                        dict(
                            title="Expand grocery recall",
                            number=142,
                            owner="Grocery relevance",
                            diff=proposal_diff(),
                        )
                    )
                if path == "/shop":
                    self.send_response(302)
                    self.send_header("Location", "/shop/")
                    self.end_headers()
                    return
                if path.startswith("/shop/"):
                    return self.asset(ROOT / "grocery/web", path[6:])
                if path == "/" and not args.console:
                    return self.send(queue.state())
                if args.console:
                    return self.asset(args.console, path.lstrip("/"))
                self.send_error(404)
            except Exception as exc:
                self.send(dict(error=str(exc)), status=400)

    server = ThreadingHTTPServer((address, args.port), Handler)
    sig, meta = identify(queue.patch)
    binary = build(queue.work, sig, meta, queue.patch, "base")
    with socket.socket() as s:
        s.bind((address, 0))
        inner = s.getsockname()[1]
    go_url = f"http://{address}:{inner}"
    go = subprocess.Popen([binary, "serve", "-addr", f"{address}:{inner}"], cwd=ROOT / "grocery")

    def cleanup():
        if go.poll() is None:
            go.terminate()
            go.wait(timeout=4)

    atexit.register(cleanup)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    for _ in range(200):
        if go.poll() is not None:
            raise RuntimeError("Search process exited")
        try:
            with urlopen(go_url + "/health", timeout=1):
                break
        except OSError:
            time.sleep(0.1)
    else:
        raise RuntimeError("Search service did not start")
    print(f"Listening at {base} · {queue.engine}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    serve()
