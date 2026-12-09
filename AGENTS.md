# CPA Headroom

- Project ID and artifact prefix: `cpa-headroom`. Project name: **CPA Headroom**. UI display name: **Headroom**. Headroom also names the separate upstream compression service; do not rename that contract or remove required attribution.
- Keep the plugin independent of `references/` and never track those checkouts.
- Compress eligible text once per unchanged request across Combo Access candidates. Trust only CPA metadata for internal dispatches; do not trust client headers, cache raw bodies, or store private data in stats. Fail open to the original request if the compressor is slow or unavailable.
- Keep the public dashboard static and the statistics APIs behind CPA management authentication. Do not change Combo Access policy, routing, or timeout rules here.
- Test and deploy only on native CLIProxyAPI, not Docker. Use temporary settings, local mock upstreams and fresh test keys. On an authorized live deployment, stage a new versioned library, keep rollback copies, preserve unrelated config and checks, and verify version, health and dashboard. Never overwrite a mapped library.
- Do not publish a release or submit a store entry without an explicit request.
