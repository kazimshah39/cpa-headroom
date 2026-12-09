package main

import (
	"container/list"
	"crypto/sha256"
	"encoding/json"
	"sync"
	"time"
)

const (
	maxRequestBytes = 32 << 20
	recentLimit     = 2048
	recentTTL       = 2 * time.Minute
	internalSource  = "plugin_host_model_callback"
)

type requestKey struct {
	trace, format string
}

type recentBody struct {
	key     requestKey
	sum     [sha256.Size]byte
	expires time.Time
}

// Keep only bounded, short-lived fingerprints, never request text. Entries
// survive reads so every candidate and retry can reuse the outer body.
type recentBodies struct {
	mu    sync.Mutex
	order list.List // Oldest entry first.
	byKey map[requestKey]*list.Element
}

func (c *recentBodies) remember(key requestKey, sum [sha256.Size]byte, now time.Time) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.byKey == nil {
		c.byKey = make(map[requestKey]*list.Element)
	}
	if old := c.byKey[key]; old != nil {
		c.order.Remove(old)
	}
	for front := c.order.Front(); front != nil; front = c.order.Front() {
		entry := front.Value.(recentBody)
		if entry.expires.After(now) && c.order.Len() < recentLimit {
			break
		}
		delete(c.byKey, entry.key)
		c.order.Remove(front)
	}
	c.byKey[key] = c.order.PushBack(recentBody{key, sum, now.Add(recentTTL)})
}

func (c *recentBodies) matches(key requestKey, sum [sha256.Size]byte, now time.Time) bool {
	c.mu.Lock()
	defer c.mu.Unlock()
	if el := c.byKey[key]; el != nil {
		entry := el.Value.(recentBody)
		return entry.expires.After(now) && entry.sum == sum
	}
	return false
}

func bodyFingerprint(body []byte) ([sha256.Size]byte, bool) {
	if len(body) > maxRequestBytes {
		return [sha256.Size]byte{}, false
	}
	var fields map[string]json.RawMessage
	if json.Unmarshal(body, &fields) != nil || fields == nil {
		return [sha256.Size]byte{}, false
	}
	// Combo Access changes the top-level model and re-encodes the JSON. Keep
	// every other field, including the system, messages, and tool schemas.
	delete(fields, "model")
	canonical, err := json.Marshal(fields)
	if err != nil {
		return [sha256.Size]byte{}, false
	}
	return sha256.Sum256(canonical), true
}

func (req interceptRequest) recentKey() (requestKey, bool) {
	return requestKey{req.TraceID, req.SourceFormat}, req.TraceID != "" && len(req.TraceID) <= 36 && req.SourceFormat != "" && len(req.SourceFormat) <= 64
}

func (req interceptRequest) isInternal() bool {
	// This field comes from the host RPC, not from client headers or body.
	source, _ := req.Metadata["source"].(string)
	return source == internalSource
}

func intercept(req interceptRequest, cfg *runtimeConfig) ([]byte, error) {
	key, tracked := req.recentKey()
	if cfg != nil && cfg.recent != nil && tracked && req.isInternal() {
		if sum, ok := bodyFingerprint(req.Body); ok && cfg.recent.matches(key, sum, time.Now()) {
			return nil, nil
		}
	}
	body, err := compressBody(req, cfg)
	if cfg != nil && cfg.recent != nil && tracked && !req.isInternal() {
		forwarded := body
		if err != nil || len(body) == 0 {
			forwarded = req.Body
		}
		if sum, ok := bodyFingerprint(forwarded); ok {
			cfg.recent.remember(key, sum, time.Now())
		}
	}
	return body, err
}
