package main

import (
	"bytes"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// Use a reduced store count for fast tests. It still includes more than 60
// oat milk offers, spanning the fixture's stock gap.
func testCatalog(t *testing.T) *catalog {
	t.Helper()
	c, err := buildCatalog(seedJSON, 1800)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := c.idx.Close(); err != nil {
			t.Error(err)
		}
	})
	return c
}

func TestDeliveryCutoff(t *testing.T) {
	c := testCatalog(t)
	for _, tc := range []struct{ depth, want int }{{20, 0}, {26, 0}, {27, 1}, {60, 6}} {
		got, err := c.retrieve(context.Background(), "oat milk", tc.depth)
		if err != nil {
			t.Fatal(err)
		}
		if len(got.Items) != tc.want || got.Total != tc.want {
			t.Fatalf("depth %d returned %+v", tc.depth, got)
		}
		seen := map[string]bool{}
		for _, item := range got.Items {
			key := item.Name + item.Brand
			if seen[key] || !strings.Contains(item.Highlight, "<mark>") || item.Price <= 0 || item.Store == "" || item.Art == "" {
				t.Fatalf("malformed or duplicated product %+v", item)
			}
			seen[key] = true
		}
	}
}

func TestHTTP(t *testing.T) {
	c := testCatalog(t)
	h := c.handler()
	for _, tc := range []struct {
		url         string
		code, depth int
	}{
		{"/health", http.StatusOK, defaultDepth},
		{"/search?q=coffee", http.StatusOK, defaultDepth},
		{"/search?q=OAT%20Milk&depth=60", http.StatusOK, 60},
		{"/search?depth=20", http.StatusOK, 20},
		{"/search?q=missing&depth=60", http.StatusOK, 60},
		{"/search?depth=-1", http.StatusBadRequest, 0},
		{"/search?depth=foo", http.StatusBadRequest, 0},
	} {
		w := httptest.NewRecorder()
		h.ServeHTTP(w, httptest.NewRequest("GET", tc.url, nil))
		if w.Code != tc.code {
			t.Fatalf("%s: HTTP %d", tc.url, w.Code)
		}
		if tc.code != http.StatusOK {
			continue
		}
		var got response
		if err := json.Unmarshal(w.Body.Bytes(), &got); err != nil || got.Depth != tc.depth {
			t.Fatalf("bad body %s: %v", w.Body, err)
		}
		if tc.url == "/health" {
			continue
		}
		if got.Items == nil || len(got.Items) > 12 || got.LatencyMS <= 0 {
			t.Fatalf("%s: %+v", tc.url, got)
		}
		if strings.Contains(tc.url, "missing") != (got.Total == 0) {
			t.Fatalf("%s: unexpected total %d", tc.url, got.Total)
		}
	}
}

func TestReplay(t *testing.T) {
	c := testCatalog(t)
	var checksum string
	for _, profile := range []string{"morning", "slownode"} {
		var out bytes.Buffer
		opts := benchOptions{n: len(intents), profile: profile, depth: 60, trace: filepath.Join(t.TempDir(), "trace.ndjson")}
		if err := c.benchmark(opts, &out); err != nil {
			t.Fatal(err)
		}
		var got stats
		if err := json.Unmarshal(out.Bytes(), &got); err != nil {
			t.Fatal(err)
		}
		if got.Errors != 0 || got.Success != opts.n || got.Discovery != 100 || got.CPU <= 0 || got.Elapsed <= 0 || got.P50 > got.P95 || got.P95 > got.P99 {
			t.Fatalf("bad stats %+v", got)
		}
		if checksum != "" && got.Checksum != checksum {
			t.Fatal("winner data changed across profiles")
		}
		checksum = got.Checksum
		data, err := os.ReadFile(opts.trace)
		if err != nil {
			t.Fatal(err)
		}
		rows := bytes.Split(bytes.TrimSpace(data), []byte("\n"))
		if len(rows) != opts.n {
			t.Fatalf("received %d observations", len(rows))
		}
		hedges := 0
		for i, line := range rows {
			var o observation
			if err := json.Unmarshal(line, &o); err != nil {
				t.Fatal(err)
			}
			if o.Seq != i || !o.OK || o.Drain < 0 || o.Items == 0 || o.Items > 12 || o.Total < o.Items {
				t.Fatalf("bad observation %s", line)
			}
			if o.Hedged {
				hedges++
			}
		}
		if hedges != got.Hedges {
			t.Fatal("hedge count differs from observations")
		}
	}
}
