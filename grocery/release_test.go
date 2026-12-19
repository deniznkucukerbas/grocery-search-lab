package main

import (
	"context"
	"testing"
)

func TestLaunchOatMilkAvailability(t *testing.T) {
	got, err := testCatalog(t).retrieve(context.Background(), "oat milk", defaultDepth)
	if err != nil || len(got.Items) != 6 {
		t.Fatalf("expected six available oat milks, got %v and %v", got, err)
	}
}
