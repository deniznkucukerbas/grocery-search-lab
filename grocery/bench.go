package main

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"runtime"
	"runtime/pprof"
	"slices"
	"sync"
	"syscall"
	"time"
)

type benchOptions struct {
	n, depth                   int
	profile, trace, cpuProfile string
}

// Each profile replays the same discovery intents in the same order.
// All intents refer to products present in the fixture, including out-of-stock
// nearby listings. A search succeeds at discovery when it surfaces any offer.
var intents = []string{
	"oat milk", "banana", "coff", "pizz", "sourdough", "spag", "avocado",
	"ginger", "appl", "lemon", "oat mil", "ice cream", "popc", "mango",
	"salte", "bread", "cream", "oat milk", "chick", "vanilla", "tomato",
	"peanut", "espresso", "juice", "pasta",
}

type observation struct {
	Seq           int     `json:"seq"`
	Profile       string  `json:"profile"`
	Depth         int     `json:"depth"`
	QueryHash     string  `json:"query_hash"`
	PrefixLen     int     `json:"prefix_len"`
	Latency       float64 `json:"latency_ms"`
	Hedged        bool    `json:"hedged"`
	Winner        string  `json:"winner"`
	Items         int     `json:"items"`
	Total         int     `json:"total"`
	OK            bool    `json:"ok"`
	Drain         float64 `json:"drain_ms"`
	LoserSearched bool    `json:"loser_searched"`
	LoserCanceled bool    `json:"loser_canceled"`
}

type stats struct {
	Profile   string  `json:"profile"`
	Depth     int     `json:"depth"`
	Requests  int     `json:"requests"`
	Success   int     `json:"success"`
	Errors    int     `json:"errors"`
	CPU       float64 `json:"cpu_ms"`
	P50       float64 `json:"p50_ms"`
	P95       float64 `json:"p95_ms"`
	P99       float64 `json:"p99_ms"`
	Hedges    int     `json:"hedges"`
	HedgeWins int     `json:"hedge_wins"`
	Checksum  string  `json:"checksum"`
	Discovery float64 `json:"discovery"`
	Elapsed   float64 `json:"elapsed_ms"`
}

func cpuMillis() (float64, error) {
	var u syscall.Rusage
	if err := syscall.Getrusage(syscall.RUSAGE_SELF, &u); err != nil {
		return 0, err
	}
	return float64(u.Utime.Nano()+u.Stime.Nano()) / 1e6, nil
}

func (c *catalog) benchmark(o benchOptions, out io.Writer) error {
	results := make([]raceResult, o.n)
	traces := make([]observation, o.n)
	jobs := make(chan int, o.n)
	for i := range o.n {
		jobs <- i
	}
	close(jobs)
	// Exclude index creation, its garbage collection, and report formatting.
	runtime.GC()
	if o.cpuProfile != "" {
		f, err := os.Create(o.cpuProfile)
		if err != nil {
			return err
		}
		defer f.Close()
		if err := pprof.StartCPUProfile(f); err != nil {
			return err
		}
		defer pprof.StopCPUProfile()
	}
	before, err := cpuMillis()
	if err != nil {
		return err
	}
	start := time.Now()
	var wg sync.WaitGroup
	for range profiles[o.profile].workers {
		wg.Go(func() {
			for i := range jobs {
				results[i] = c.run(context.Background(), o.profile, i, intents[i%len(intents)], o.depth)
			}
		})
	}
	wg.Wait()
	for i, win := range results {
		if win.pending != nil {
			lost := <-win.pending
			traces[i].Drain = max(0, millis(lost.end.Sub(win.end)))
			traces[i].LoserSearched = lost.searched
			traces[i].LoserCanceled = errors.Is(lost.err, context.Canceled)
		}
	}
	elapsed := millis(time.Since(start))
	after, err := cpuMillis()
	if err != nil {
		return err
	}
	st := stats{Requests: o.n, CPU: after - before, Elapsed: elapsed, Profile: o.profile, Depth: o.depth}
	var trace *json.Encoder
	if o.trace != "" {
		f, err := os.Create(o.trace)
		if err != nil {
			return err
		}
		defer f.Close()
		trace = json.NewEncoder(f)
	}
	digest := sha256.New()
	encodeWinner := json.NewEncoder(digest)
	latencies := make([]float64, 0, o.n)
	found := 0
	for i, win := range results {
		res := win.result
		q := intents[i%len(intents)]
		hash := sha256.Sum256([]byte(q))
		ob := traces[i]
		ob.Seq, ob.Profile, ob.Depth = i, o.profile, o.depth
		ob.QueryHash, ob.PrefixLen = fmt.Sprintf("%x", hash[:8]), len(q)
		ob.Latency, ob.Hedged, ob.Winner = res.LatencyMS, win.hedged, "primary"
		ob.Items, ob.Total, ob.OK = len(res.Items), res.Total, win.err == nil
		if ob.Hedged {
			st.Hedges++
		}
		if win.err != nil {
			st.Errors++
			ob.Winner = "none"
		} else {
			st.Success++
			if win.slot == 1 {
				ob.Winner = "hedge"
				st.HedgeWins++
			}
			if len(res.Items) > 0 {
				found++
			}
			latencies = append(latencies, res.LatencyMS)
		}
		fmt.Fprintf(digest, "%s:%t:%d", ob.QueryHash, ob.OK, res.Total)
		if err := encodeWinner.Encode(res.Items); err != nil {
			return err
		}
		if trace != nil {
			if err := trace.Encode(ob); err != nil {
				return err
			}
		}
	}
	st.Checksum = fmt.Sprintf("%x", digest.Sum(nil))
	st.Discovery = 100 * float64(found) / float64(o.n)
	if len(latencies) > 0 {
		slices.Sort(latencies)
		quantile := func(p int) float64 { return latencies[(len(latencies)*p+99)/100-1] }
		st.P50, st.P95, st.P99 = quantile(50), quantile(95), quantile(99)
	}
	return json.NewEncoder(out).Encode(st)
}
