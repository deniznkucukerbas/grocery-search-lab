package main

import (
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"log"
	"net/http"
	"os"
	"strconv"
	"sync/atomic"
	"time"
)

func validDepth(d int) bool { return d == 20 || d == 60 }

func (c *catalog) handler() http.Handler {
	mux := http.NewServeMux()
	var seq atomic.Uint64
	mux.HandleFunc("GET /health", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprintf(w, `{"ok":true,"offers":%d,"depth":%d}`, c.count, defaultDepth)
	})
	mux.HandleFunc("GET /search", func(w http.ResponseWriter, r *http.Request) {
		params := r.URL.Query()
		depth := defaultDepth
		if params.Has("depth") {
			depth, _ = strconv.Atoi(params.Get("depth"))
		}
		if !validDepth(depth) {
			http.Error(w, "depth must be 20 or 60", http.StatusBadRequest)
			return
		}
		q := params.Get("q")
		if len(q) > 160 {
			http.Error(w, "query too long", http.StatusBadRequest)
			return
		}
		ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
		defer cancel()
		winner := c.run(ctx, "afternoon", int(seq.Add(1)), normalize(q), depth)
		if winner.err != nil {
			http.Error(w, "search unavailable", http.StatusServiceUnavailable)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(winner.result)
	})
	return mux
}

func execute(args []string) error {
	if len(args) < 1 {
		return errors.New("expected serve or bench")
	}
	var opts benchOptions
	var addr string
	flags := flag.NewFlagSet(args[0], flag.ContinueOnError)
	switch args[0] {
	case "serve":
		flags.StringVar(&addr, "addr", "127.0.0.1:8080", "HTTP address")
	case "bench":
		flags.IntVar(&opts.n, "n", 300, "number of logical searches")
		flags.IntVar(&opts.depth, "depth", defaultDepth, "candidate depth: 20 or 60")
		flags.StringVar(&opts.profile, "profile", "dinner", "morning, lunch, afternoon, dinner, slownode, refresh")
		flags.StringVar(&opts.trace, "trace", "", "write request observations as NDJSON")
		flags.StringVar(&opts.cpuProfile, "cpuprofile", "", "write Go CPU profile")
	default:
		return errors.New("expected serve or bench")
	}
	if err := flags.Parse(args[1:]); err != nil {
		return err
	}
	if args[0] == "bench" {
		if _, ok := profiles[opts.profile]; !ok || opts.n < 1 || opts.n > 1_000_000 || !validDepth(opts.depth) {
			return errors.New("invalid profile, depth or request count")
		}
	}
	c, err := buildCatalog(seedJSON, offerCount)
	if err != nil {
		return err
	}
	defer c.idx.Close()
	if args[0] == "serve" {
		server := &http.Server{Addr: addr, Handler: c.handler(), ReadHeaderTimeout: 5 * time.Second}
		return server.ListenAndServe()
	}
	return c.benchmark(opts, os.Stdout)
}

func main() {
	if err := execute(os.Args[1:]); err != nil {
		log.Fatal(err)
	}
}
