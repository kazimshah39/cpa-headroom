package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestServiceEndpointsCachedAndFiltered(t *testing.T) {
	var hits atomic.Int32
	release := make(chan struct{})
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hits.Add(1)
		<-release
		if r.URL.Path == "/readyz" {
			w.WriteHeader(503)
		}
		json.NewEncoder(w).Encode(map[string]any{"status": "healthy", "version": "fixture", "config": map[string]any{"secret": "must-not-escape"}, "checks": map[string]any{"upstream": map[string]any{"status": "healthy", "url": "https://private.example/?token=secret"}}, "tokens": map[string]any{"saved": 12}, "series": map[string]any{"daily": []any{map[string]any{"timestamp": "2026-09-16T00:00:00Z", "tokens_saved": 12, "by_model": map[string]any{"private-label": 1}}}}})
	}))
	defer s.Close()
	setup(t, s.URL)
	cfg := settings.Load()
	// A slow engine used to hold management calls open. First load should
	// complete while every service request is still blocked.
	got := make(chan map[string]any, 1)
	go func() { got <- serviceSnapshot(cfg) }()
	select {
	case a := <-got:
		if a != nil || serviceSnapshot(cfg) != nil {
			close(release)
			t.Fatal("first load should return no snapshot yet")
		}
	case <-time.After(500 * time.Millisecond):
		close(release)
		t.Fatal("management call waited for the engine")
	}
	close(release)
	deadline := time.Now().Add(2 * time.Second)
	var a map[string]any
	for a == nil && time.Now().Before(deadline) {
		a = serviceSnapshot(cfg)
		time.Sleep(time.Millisecond)
	}
	if a == nil {
		t.Fatal("no completed snapshot")
	}
	serviceSnapshot(cfg)
	if hits.Load() != 5 {
		t.Fatalf("expected one read of each endpoint, got %d", hits.Load())
	}
	raw, _ := json.Marshal(a)
	for _, secret := range []string{"must-not-escape", "private.example", "private-label"} {
		if strings.Contains(string(raw), secret) {
			t.Fatal("sensitive metadata leaked")
		}
	}
	entries := a["endpoints"].([]map[string]any)
	if entries[1]["ok"] != false {
		t.Fatal("readiness failure hidden")
	}
}
