package main

import (
	"context"
	_ "embed"
	"encoding/json"
	"errors"
	"fmt"
	"strconv"
	"strings"
	"unicode"

	"github.com/blevesearch/bleve/v2"
	"github.com/blevesearch/bleve/v2/document"
	"github.com/blevesearch/bleve/v2/search/highlight"
	"github.com/blevesearch/bleve/v2/search/query"
)

const offerCount = 50_000

//go:embed catalog/seed.json
var seedJSON []byte

type Product struct {
	Name     string  `json:"name"`
	Brand    string  `json:"brand"`
	Category string  `json:"category"`
	Art      string  `json:"art"`
	Price    float64 `json:"price"`
}

type Item struct {
	Product
	ID        string `json:"id"`
	Store     string `json:"store"`
	Highlight string `json:"highlight,omitempty"`
}

// The fulfillment snapshot is attached to the stored offer, not indexed:
// a pickup-only listing can match the text search yet fail delivery eligibility.
type stock struct {
	OnHand          int  `json:"on_hand"`
	Reserved        int  `json:"reserved"`
	AcceptingOrders bool `json:"accepting_orders"`
}

func (s stock) eligible() bool { return s.AcceptingOrders && s.OnHand > s.Reserved }

type offer struct {
	Item
	Location string `json:"location_id"`
	Delivery stock  `json:"delivery"`
	Pickup   stock  `json:"pickup"`
}

type catalog struct {
	idx      bleve.Index
	products []Product
	offers   []offer
	displays []*document.Document
	titles   []string
	keywords []string
	count    int
}

var stores = []string{"Beacon Market", "Harbor Foods", "Grove Grocer", "Park Fresh", "Union Market"}

func normalize(s string) string {
	s = strings.ReplaceAll(strings.ToLower(s), "oatmilk", "oat milk")
	return strings.Join(strings.FieldsFunc(s, func(r rune) bool { return !unicode.IsLetter(r) && !unicode.IsDigit(r) }), " ")
}

// The catalog has one document per store offer. Its completion key includes
// a delivery zone. Each zone contains one location of each store chain.
// Padded document IDs encode a fixed proximity ordering for this fixture.
func buildCatalog(seed []byte, count int) (*catalog, error) {
	c := &catalog{count: count}
	if err := json.Unmarshal(seed, &c.products); err != nil {
		return nil, err
	}
	if len(c.products) == 0 {
		return nil, errors.New("catalog has no products")
	}
	for _, p := range c.products {
		c.titles = append(c.titles, normalize(p.Name))
		c.keywords = append(c.keywords, normalize(p.Name+" "+p.Brand+" "+p.Category))
		c.displays = append(c.displays, document.NewDocument("").AddField(document.NewTextField("display", nil, []byte(p.Name))))
	}
	m := bleve.NewIndexMapping()
	m.DefaultMapping = bleve.NewDocumentStaticMapping()
	field := bleve.NewKeywordFieldMapping()
	field.Store, field.DocValues, field.IncludeInAll, field.IncludeTermVectors = false, false, false, false
	m.DefaultMapping.AddFieldMappingsAt("completion", field)
	stored := bleve.NewTextFieldMapping()
	stored.Store, stored.Index, stored.DocValues, stored.IncludeInAll, stored.IncludeTermVectors = true, false, false, false, false
	m.DefaultMapping.AddFieldMappingsAt("offer", stored)
	display := bleve.NewTextFieldMapping()
	display.IncludeInAll, display.DocValues = false, false
	m.DefaultMapping.AddFieldMappingsAt("display", display)
	idx, err := bleve.NewMemOnly(m)
	if err != nil {
		return nil, err
	}
	c.idx = idx
	c.offers = make([]offer, 0, count)
	batch := idx.NewBatch()
	oatRank := 0
	for rank := 0; rank < count; rank++ {
		sku, store := rank%len(c.products), rank/len(c.products)
		available := (rank*17+store*13)%11 >= 2
		if matches(c.keywords[sku], "oat milk") {
			// A local stock gap: the nearest 26 oat milk listings are unavailable.
			oatRank++
			available = oatRank > 26
		}
		id := fmt.Sprintf("%06d", rank)
		reserved := rank % 4
		onHand := reserved
		if available {
			onHand += 1 + rank%12
		}
		record := offer{
			Item:     Item{Product: c.products[sku], ID: id, Store: stores[store%len(stores)]},
			Location: fmt.Sprintf("store-%04d", store),
			Delivery: stock{OnHand: onHand, Reserved: reserved, AcceptingOrders: true},
			Pickup:   stock{OnHand: rank % 15, Reserved: rank % 3, AcceptingOrders: store%7 != 0},
		}
		c.offers = append(c.offers, record)
		payload, err := json.Marshal(record)
		if err != nil {
			idx.Close()
			return nil, err
		}
		key := c.titles[sku] + "|" + strconv.Itoa(store/len(stores))
		if err := batch.Index(id, map[string]string{"completion": key, "offer": string(payload), "display": c.products[sku].Name}); err != nil {
			idx.Close()
			return nil, err
		}
	}
	if err := idx.Batch(batch); err != nil {
		idx.Close()
		return nil, err
	}
	return c, nil
}

func matches(keywords, q string) bool {
	for _, token := range strings.Fields(q) {
		if !strings.Contains(" "+keywords, " "+token) {
			return false
		}
	}
	return true
}

func prefix(text string) query.Query {
	p := bleve.NewPrefixQuery(text)
	p.SetField("completion")
	return p
}

// A short lexicon of product titles lets shoppers also search by brand,
// category or a word in the middle of a name. Bleve expands the matching
// prefixes into ranked store-level offers.
func (c *catalog) autocomplete(q string) query.Query {
	if q == "" {
		return bleve.NewMatchAllQuery()
	}
	clauses := []query.Query{prefix(q)}
	seen := map[string]bool{}
	for i, title := range c.titles {
		if !strings.HasPrefix(title, q) && !seen[title] && matches(c.keywords[i], q) {
			clauses = append(clauses, prefix(title+"|"))
			seen[title] = true
		}
	}
	if len(clauses) == 1 {
		return clauses[0]
	}
	return bleve.NewDisjunctionQuery(clauses...)
}

type response struct {
	Items     []Item  `json:"items"`
	Total     int     `json:"total"`
	LatencyMS float64 `json:"latency_ms"`
	Depth     int     `json:"depth"`
}

func (c *catalog) retrievalRequest(q string, depth int) *bleve.SearchRequest {
	look := c.autocomplete(q)
	if q != "" {
		withHighlights := bleve.NewBooleanQuery()
		withHighlights.AddMust(look)
		for _, word := range strings.Fields(q) {
			token := bleve.NewPrefixQuery(word)
			token.SetField("display")
			withHighlights.AddShould(token)
		}
		look = withHighlights
	}
	req := bleve.NewSearchRequestOptions(look, depth, 0, false)
	req.SortBy([]string{"_id"})
	req.Score = "none"
	return req
}

func (c *catalog) retrieve(ctx context.Context, q string, depth int) (response, error) {
	req := c.retrievalRequest(q, depth)
	req.IncludeLocations = q != ""
	hits, err := c.idx.SearchInContext(ctx, req)
	if err != nil {
		return response{}, err
	}
	var highlighter highlight.Highlighter
	if req.IncludeLocations {
		highlighter, err = bleve.Config.Cache.HighlighterNamed(bleve.Config.DefaultHighlighter)
		if err != nil {
			return response{}, err
		}
	}
	out := response{Depth: depth, Items: make([]Item, 0, 12)}
	seen := map[string]bool{}
	for _, h := range hits.Hits {
		rank, err := strconv.Atoi(h.ID)
		if err != nil || rank < 0 || rank >= len(c.offers) || c.offers[rank].ID != h.ID {
			return response{}, fmt.Errorf("missing offer %s", h.ID)
		}
		record := &c.offers[rank]
		key := record.Name + "\x00" + record.Brand
		if !record.Delivery.eligible() || seen[key] {
			continue
		}
		seen[key] = true
		out.Total++
		if len(out.Items) < 12 {
			item := record.Item
			if highlighter != nil {
				display := c.displays[rank%len(c.products)]
				if fragments := highlighter.BestFragmentsInField(h, display, "display", 1); len(fragments) > 0 {
					item.Highlight = fragments[0]
				}
			}
			out.Items = append(out.Items, item)
		}
	}
	return out, nil
}
