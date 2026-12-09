# CPA Headroom

A native CLIProxyAPI plugin that sends eligible request text to a separate [Headroom](https://github.com/headroomlabs-ai/headroom) compression service. **Compress once. Reuse across fallbacks.** CPA still owns authentication, model routing, and streaming.

For example, a request to `Opus` is compressed before Combo Access chooses a candidate. Codex and any fallback get the same compressed conversation. A direct model call still receives its normal compression pass. If compression fails or times out, the request continues unchanged.

## Build and install

Requires Go 1.26, a C compiler, and Python 3. Tested on native Linux amd64 with CLIProxyAPI v8.1.13 and Combo Access v0.1.18. A separate Headroom service must support `/v1/compress` in `lossy_inline` mode. `references/` is not needed to build or run.

```sh
sh scripts/build.sh
(cd dist && sha256sum -c checksums.txt)
```

The build produces `dist/cpa-headroom.so` and `dist/cpa-headroom_0.1.2_linux_amd64.zip`. Install the library as `cpa-headroom-v0.1.2.so` under CPA's configured `plugins/linux/amd64/` directory. Do not overwrite a loaded library. If replacing another Headroom interceptor, disable that interceptor so the plugins do not both compress the request.

```yaml
plugins:
  enabled: true
  configs:
    cpa-headroom:
      enabled: true
      priority: 10
      endpoint: http://127.0.0.1:8787/v1/compress
      stats_path: plugins/data/cpa-headroom/stats.json
      timeout_ms: 10000
      min_chars: 512
      target_ratio: 0.5
      compress_user_messages: true
```

Set `token_env` only if the service needs a token; use the environment variable name, not the token itself. `service_url` optionally overrides the origin for service health and statistics. Use trusted service endpoints. Empty `stats_path` keeps statistics in memory. To roll back, disable `cpa-headroom` or restore the previous CPA config without overwriting a newer unrelated change.

## Dashboard and privacy

Open **Management Center → Plugins → Headroom** or `/v0/resource/plugins/cpa-headroom/stats`. Only the dashboard shell is public. CPA management authentication protects the statistics APIs, and the page reuses the remembered login from Management Center on the same origin. In Oh My CPA, open **Headroom** from the sidebar to use its existing dashboard session without entering a CPA management key. A direct native visit without a remembered login can use a key in memory for that page. The local history records compression outcomes, not model usage or billing. Headroom service totals include other clients and are shown separately.

The plugin can compress long user messages and tool results. Set `compress_user_messages: false` to compress only tool results. System instructions, tool IDs, and images are not sent for compression. Compression is lossy; leave it off for workflows that need exact wording. Bodies above 32 MiB bypass compression. Metrics and fingerprints do not store request text, credentials, or headers.

For internal callbacks, the plugin uses the CPA trace ID and server-generated source metadata. It skips a second pass only if the body still matches the outer request after ignoring the top-level model. A changed body or unmatched request follows normal compression. Fingerprints are bounded and expire; delayed callbacks, high traffic, or a reload can cause a new pass. Native integration covers Chat (streaming and non-streaming) and streaming Responses with Combo Access. Other protocols and WebSockets have not been verified end to end.

## Checks

```sh
go test -race ./...
go vet ./...
node tests/dashboard_auth.js
CPA_TEST_HOST=/path/to/native/cli-proxy-api \
CPA_TEST_COMBO_ARTIFACT=/path/to/cpa-combo-access-v0.1.18.so \
python3 tests/integration.py
```

The native integration uses temporary settings, synthetic keys, and loopback-only mock compression and inference. It may use a separately built library via `CPA_TEST_ARTIFACT`.

## References and license

- [Headroom service](https://github.com/headroomlabs-ai/headroom): compression endpoint contract. It is not bundled in this project.
- [CLIProxyAPI v8.1.13](https://github.com/router-for-me/CLIProxyAPI/tree/v8.1.13) and [CPA Combo Access](https://github.com/kazimshah39/cpa-plugin-combo-access): server-owned request metadata and model-only changes during fallback.
- [OpenAI Codex](https://github.com/openai/codex): background reference for stream startup and transport timeouts, not a dependency.

Local checkouts belong in ignored `/references/`. MIT licensed.
