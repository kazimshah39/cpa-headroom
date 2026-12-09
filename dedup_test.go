package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func TestMatchedInternalDispatchOnly(t *testing.T) {
	var calls atomic.Int32
	service := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		var payload struct{ Messages []map[string]any }
		if err := json.NewDecoder(r.Body).Decode(&payload); err != nil {
			t.Error(err)
			w.WriteHeader(400)
			return
		}
		payload.Messages[0]["content"] = "short retained text"
		_ = json.NewEncoder(w).Encode(map[string]any{"messages": payload.Messages})
	}))
	defer service.Close()
	cfg := &runtimeConfig{config: config{Endpoint: service.URL, MinChars: 4, CompressUserMessages: true}, client: service.Client()}
	outer := interceptRequest{TraceID: "trace-A", SourceFormat: "openai", Body: []byte(`{"model":"combo","messages":[{"role":"user","content":"original conversation was long"}]}`)}
	compressed, err := intercept(outer, cfg)
	if err != nil || len(compressed) == 0 || calls.Load() != 1 {
		t.Fatalf("outer compression: calls=%d, err=%v", calls.Load(), err)
	}
	nested := outer
	nested.Metadata = map[string]any{"source": internalSource}
	// The combo re-encodes the top-level object, preserving nested field order.
	nested.Body = []byte(`{"model":"backup", "messages":[{"content":"short retained text","role":"user"}]}`)
	for i := 0; i < 2; i++ {
		body, err := intercept(nested, cfg)
		if body != nil || err != nil || calls.Load() != 1 {
			t.Fatalf("matched callback %d: calls=%d, err=%v", i, calls.Load(), err)
		}
	}
	changed := nested
	changed.Body = outer.Body
	otherTrace := nested
	otherTrace.TraceID = "trace-B"
	untrusted := nested
	untrusted.Metadata = map[string]any{"source": []string{internalSource}}
	for _, req := range []interceptRequest{changed, otherTrace, untrusted} {
		if _, err := intercept(req, cfg); err != nil {
			t.Fatal(err)
		}
	}
	if calls.Load() != 4 {
		t.Fatalf("unmatched and direct requests must run normally: calls=%d", calls.Load())
	}
}

func TestRecentBodiesBoundAndExpiry(t *testing.T) {
	var recent recentBodies
	t0 := time.Now()
	key := requestKey{"trace-old", "openai"}
	sum, _ := bodyFingerprint([]byte(`{"input":"test"}`))
	recent.remember(key, sum, t0)
	if !recent.matches(key, sum, t0) || recent.matches(key, sum, t0.Add(recentTTL)) {
		t.Fatal("entry must match only before it expires")
	}
	for i := 0; i < recentLimit; i++ {
		recent.remember(requestKey{string(rune(i)), "openai"}, sum, t0)
	}
	if recent.order.Len() != recentLimit || len(recent.byKey) != recentLimit || recent.matches(key, sum, t0) {
		t.Fatal("cache did not evict its oldest entry at capacity")
	}
}
