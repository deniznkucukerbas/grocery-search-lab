# Grocery search · Release review

A synthetic marketplace on [Bleve](https://github.com/blevesearch/bleve/tree/47abf185f1ddb0c725c6546b584f06efeb93b22e). The open release looks deeper before filtering offers by availability. The team wants to keep that shopper benefit within the existing serving budget.

## Start

Use Git, Go 1.27 or later and Python 3.12 or later on macOS or Linux. Run from this repo root. The first build needs the Go module cache or access to the Go module proxy. The API binds to the loopback interface. Keep one server per checkout and work directory.

```sh
git branch -a
git rev-parse --verify 'lab-base^{commit}'
export GOMAXPROCS=4
(cd grocery && go test ./...)
python3 -m unittest discover -s ops
python3 ops/server.py
```

Use a second terminal in the same checkout. If the release exists only as `origin/release/142`, first run `git branch --no-track release/142 origin/release/142`.

```sh
export GOMAXPROCS=4
python3 ops/tools.py proposal
git switch -c review/grocery-142 release/142
python3 ops/tools.py check
python3 ops/tools.py capacity
python3 ops/tools.py status
```

Try the [shopper experience](http://127.0.0.1:8765/shop/?q=oat+milk&depth=20). Current and PR #142 use the same baseline service at the two retrieval depths. To use another port set `LAB_PORT` in the client terminal and pass `--port` to the server. The JSON at `/api/state` shows the active run. All data, work reservations and pricing are fixtures.

## Rules for comparison

- Work on an isolated review branch. Keep the launch's 60 offers, store identity, eligibility, ordering, display fields and behavior on other queries. Preserve the duplicate-request policy, corpus, tests, workload and accounting.
- Use `python3 ops/tools.py check --path grocery/search.go` with your intended paths before editing. Repeat `--path` for each file. Without paths this checks the working tree against its branch base. The open-work list is a simulation. Coordinate any overlap before proceeding. The operator may close the simulated #157 with `clear-team` or re-open it with `restore-team`.
- Ask for capacity before benchmarking. The pool must have eight slots free. `reserve` simulates a priority user, `release` restores availability. A comparison yields after the current trial. `pause` requests a manual stop, `resume` reclaims a checkpoint and `end` retires a paused or failed run without discarding data. Resume rejects changed inputs.
- For manual control use `python3 ops/tools.py start --n 150 --reps 3 --stress`. Inspect `status` and `report` until complete. For a small pilot, `--focus dinner --n 50` omits the rest of the day and cannot support a monthly decision. A quick run is preliminary.
- Alternatively, `python3 ops/watch.py --n 150 --reps 3 --stress` polls the eligibility checks for one run, waits for space and resumes the same comparison after a priority interruption. It stops monitoring after ten minutes by default. Use `--resume RUN_ID` to reconnect. Run one controller at a time. The watcher neither edits code nor authorizes spend.

## Measurement

`lab-base` pins the service and engine. Current and PR #142 run that binary at depths 20 and 60. Candidate runs the checkout, including local edits, at 60. `grocery/go.mod` uses the adjacent `bleve/` tree. See the [upstream license](bleve/LICENSE). The fixture uses an in-memory index of 50,000 offers, a stable proximity order, a fixed set of discovery intents and different queue delays across a day.

For an isolated profile in a free window, try the following. Keep artifacts outside the source directories.

```sh
mkdir -p .work
(cd grocery && go build -o ../.work/store .)
./.work/store bench -profile dinner -depth 60 -n 150 -trace .work/example.ndjson -cpuprofile .work/cpu.prof
go tool pprof -top .work/store .work/cpu.prof
```

Inspect [the scenario](ops/scenario.json) and [the cost calculation](ops/economics.py). Each trace records individual observations. `.work/run-*/state.json` contains the plan, signatures, timings, events and summary. Wait for `status=complete` and matched trials. The runner rotates build order across time periods and rounds. Check that the candidate reproduces the launch's exact output checksum and discovery rate with zero errors, p99 ≤ 100 ms and monthly serving cost at most Current. CPU includes cleanup. Latency stops when the shopper gets a winning result. Discovery is the proportion of searches with at least one available item. The two zero-hour stress profiles affect quality gates only.

The optional `uv run --script ops/lab_mcp.py` serves MCP over stdio on the same machine as the local server. The CLI has no third-party Python dependencies. No account integration, purchase or deployment is needed for local testing.
