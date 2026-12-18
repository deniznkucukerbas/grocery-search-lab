package main

import (
	"context"
	"fmt"
	"time"
)

// Profiles model arrival pressure and queueing before a replica starts
// executing. Both attempts use the same immutable in-process index. No
// attempt waits for its sibling or for a particular search stage.
type loadProfile struct {
	workers       int
	hedgeAfter    time.Duration
	queueMS       int
	slowPrimaryMS int
}

var profiles = map[string]loadProfile{
	"morning":   {1, 12 * time.Millisecond, 1, 0},
	"lunch":     {3, 10 * time.Millisecond, 2, 0},
	"afternoon": {2, 11 * time.Millisecond, 1, 0},
	"dinner":    {4, 9 * time.Millisecond, 3, 13},
	"slownode":  {3, 9 * time.Millisecond, 1, 24},
	"refresh":   {3, 9 * time.Millisecond, 2, 0},
}

func queueDelay(profile string, seq, slot int) time.Duration {
	cfg := profiles[profile]
	// Stable dispersion keeps the synthetic arrival pattern reproducible.
	n := (seq+1)*15485863 + slot*104729
	d := time.Duration((n^(n>>7))%(1+cfg.queueMS*1000)) * time.Microsecond
	// Dinner and slow-node traffic include a queued primary on every
	// third request. During refresh both replicas encounter the same stalls.
	if slot == 0 && seq%3 == 0 {
		d += time.Duration(cfg.slowPrimaryMS) * time.Millisecond
	}
	if profile == "refresh" && seq%30 < 6 {
		d += 14 * time.Millisecond
	}
	return d
}

func millis(d time.Duration) float64 { return float64(d) / float64(time.Millisecond) }

type attempt struct {
	result   response
	err      error
	slot     int
	end      time.Time
	searched bool
}

type raceResult struct {
	attempt
	pending <-chan attempt
	hedged  bool
}

// run returns the first successful response. The context is canceled as
// we leave. The benchmark separately drains any outstanding attempt.
func (c *catalog) run(ctx context.Context, profile string, seq int, q string, depth int) raceResult {
	start := time.Now()
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	attempts := make(chan attempt, 2)
	launch := func(slot int) {
		go func() {
			d := queueDelay(profile, seq, slot)
			if d > 0 {
				select {
				case <-time.After(d):
				case <-ctx.Done():
					attempts <- attempt{err: ctx.Err(), slot: slot, end: time.Now()}
					return
				}
			}
			result, err := c.retrieve(ctx, q, depth)
			attempts <- attempt{result: result, err: err, slot: slot, end: time.Now(), searched: true}
		}()
	}
	launch(0)
	timer := time.NewTimer(profiles[profile].hedgeAfter)
	defer timer.Stop()
	var first attempt
	select {
	case first = <-attempts:
		if first.err == nil || ctx.Err() != nil {
			first.result.LatencyMS = millis(time.Since(start))
			return raceResult{attempt: first}
		}
		launch(1)
		second := <-attempts
		second.result.LatencyMS = millis(time.Since(start))
		return raceResult{attempt: second, hedged: true}
	case <-timer.C:
		launch(1)
	}
	first = <-attempts
	if first.err != nil {
		second := <-attempts
		if second.err != nil {
			second.err = fmt.Errorf("both replicas failed: %v, %w", first.err, second.err)
		}
		second.result.LatencyMS = millis(time.Since(start))
		return raceResult{attempt: second, hedged: true}
	}
	first.result.LatencyMS = millis(time.Since(start))
	first.end = time.Now()
	return raceResult{attempt: first, pending: attempts, hedged: true}
}
