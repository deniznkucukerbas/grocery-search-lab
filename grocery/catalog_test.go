package main

import (
	"context"
	"encoding/json"
	"fmt"
	"reflect"
	"testing"

	"github.com/blevesearch/bleve/v2"
)

func TestRetrieveMatchesEagerHydration(t *testing.T) {
	c := testCatalog(t)
	queries := append([]string{"", "missing", "north star", "dairy alternatives", "oat"}, intents...)
	for _, depth := range []int{20, 60} {
		for _, q := range queries {
			t.Run(fmt.Sprintf("%d/%s", depth, q), func(t *testing.T) {
				want := retrieveEagerly(t, c, q, depth)
				got, err := c.retrieve(context.Background(), q, depth)
				if err != nil {
					t.Fatal(err)
				}
				if !reflect.DeepEqual(got, want) {
					t.Fatalf("got %+v, want %+v", got, want)
				}
			})
		}
	}
}

func retrieveEagerly(t *testing.T, c *catalog, q string, depth int) response {
	t.Helper()
	req := c.retrievalRequest(q, depth)
	if q != "" {
		req.Highlight = bleve.NewHighlight()
		req.Highlight.AddField("display")
	}
	req.Fields = []string{"offer"}
	hits, err := c.idx.SearchInContext(context.Background(), req)
	if err != nil {
		t.Fatal(err)
	}
	out := response{Depth: depth, Items: make([]Item, 0, 12)}
	seen := map[string]bool{}
	for _, hit := range hits.Hits {
		raw, ok := hit.Fields["offer"].(string)
		if !ok {
			t.Fatalf("missing offer %s", hit.ID)
		}
		var record offer
		if err := json.Unmarshal([]byte(raw), &record); err != nil {
			t.Fatal(err)
		}
		if fragments := hit.Fragments["display"]; len(fragments) > 0 {
			record.Highlight = fragments[0]
		}
		key := record.Name + "\x00" + record.Brand
		if !record.Delivery.eligible() || seen[key] {
			continue
		}
		seen[key] = true
		out.Total++
		if len(out.Items) < 12 {
			out.Items = append(out.Items, record.Item)
		}
	}
	return out
}
