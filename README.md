# CPA Headroom

A native CLIProxyAPI plugin that compresses eligible user messages and tool results with a separate [Headroom](https://github.com/headroomlabs-ai/headroom) service. It compresses once and reuses the result across matching [Combo Access](https://github.com/kazimshah39/cpa-plugin-combo-access) fallbacks. If the service fails or times out, the original request continues. CPA still owns authentication, model selection, and streaming.

For example, with `Opus → Codex → backup`, the inbound `Opus` request is compressed before routing. Both candidates receive the same compressed conversation. Direct requests can also be compressed.

## Install

Native packages are tested with **CLIProxyAPI v8.1.13**. Intel Mac packages are also tested with **v8.1.19**. Check the [release assets](https://github.com/kazimshah39/cpa-headroom/releases/latest) for your OS and architecture. Linux release builds target glibc 2.28+. A separate Headroom service with `/v1/compress` and `lossy_inline` support is required. The release does not bundle or run that service. Combo Access is optional.

### Plugin Store

Search for **CPA Headroom** in **Plugins → Plugin Store**. If it is not listed by your configured registries, add this public project source and refresh the store:

```yaml
plugins:
  enabled: true
  store-sources:
    - https://raw.githubusercontent.com/kazimshah39/cpa-headroom/main/registry.json
```

In Oh My CPA, add that URL under **Settings → Plugins → Plugin Store**. Use only one listing to install the plugin. Then configure the Headroom service as shown below.

### Manual install

Download the ZIP for your OS and CPU and `checksums.txt` from [GitHub Releases](https://github.com/kazimshah39/cpa-headroom/releases). Verify the ZIP's SHA-256 against its line in `checksums.txt`.

| OS in the ZIP name | Library | CPU labels |
| --- | --- | --- |
| `linux` | `cpa-headroom.so` | `amd64` (x86-64), `arm64` (AArch64) |
| `darwin` (macOS) | `cpa-headroom.dylib` | `amd64` (Intel), `arm64` (Apple silicon) |
| `windows` | `cpa-headroom.dll` | `amd64` (x86-64), `arm64` |

Extract the library and put it under CPA's configured `plugins/<os>/<arch>/` directory as `cpa-headroom-v<release-version>.<extension>`. Never overwrite a loaded library. Disable any older Headroom interceptor before enabling this one to avoid compressing requests twice. On macOS, restart CPA to install, update, or disable the plugin. Choose the archive that matches the architecture of the CPA process.

## Configure

Add or merge the following under `plugins.configs`. To keep the default endpoint, start the separate Headroom service on `127.0.0.1:8787` first.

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

On a CPU-only Headroom v0.45.0 service, ONNX prose compression can outlast CPA’s 10-second deadline even without a queue. If logs show `Headroom timed out waiting for headers`, test setting `HEADROOM_KOMPRESS_TIME_BUDGET_SECONDS=1.5`, `HEADROOM_KOMPRESS_EXECUTION_TIMEOUT_MS=50`, and `HEADROOM_COMPRESSION_DEADLINE_MS=4000` on the **separate Headroom service**, then restart that service. These settings limit time spent on a Kompress pass, waiting for a busy ONNX slot, and doing Kompress work across one request. They are not a hard deadline for the whole HTTP call. Long prose may be left unchanged; fast log and structured-text compression can still run. Keep the CPA timeout as a backstop rather than raising it. For a real-engine comparison on isolated local ports, use `python3 tests/engine_latency.py DEFAULT_PORT BUDGETED_PORT`.

If the service needs a token, set `token_env` to the name of the environment variable containing it, not the token. Set `service_url` only if the service's health and stats use a different base URL. Use a trusted service endpoint: it receives the selected text to compress. Keep `stats_path` when updating if you want to retain history. If you need to roll back, disable the plugin or restore its previous version without changing unrelated settings.

## Dashboard and privacy

Open **Headroom** from Management Center or Oh My CPA, or open `/v0/resource/plugins/cpa-headroom/stats` on the native CPA origin. The page reuses a remembered same-origin Management Center login or the current Oh My CPA session. Only the dashboard shell is public; CPA management authentication protects its statistics. A direct native visit without a remembered login can use a management key in memory for that page. The dashboard separates CPA-only compression figures from totals reported by the separate Headroom service. Those service totals refresh in the background, so a busy compressor does not hold the dashboard request open.

Compression can change wording. Disable this plugin for workflows that require exact input, or set `compress_user_messages: false` to compress tool results only. The plugin does not send system instructions, tool IDs, or images to the compressor; requests above 32 MiB bypass compression. The plugin's stats and deduplication records do not contain request text, credentials, or headers. Deduplication requires CPA-owned dispatch metadata and the same trace, request format, and body (apart from the top-level model). The fingerprints are bounded and expire; a changed or unmatched request is handled normally.

## Build and test

Requires Go 1.26, a C compiler, Python 3.11+, and Node for the dashboard checks. The release build uses Zig 0.15.2 with `CC='zig cc -target x86_64-linux-gnu.2.28'`. The release workflow builds and tests the ZIPs on matching native GitHub runners. No `references/` checkout is needed.

On Intel Macs, build with the isolated Go 1.26.10 toolchain from `bash scripts/prepare-intel-mac-go.sh /absolute/path/to/new-toolchain`, then prepend that directory's `bin` to `PATH` for `scripts/build.sh`. Headroom reserves its own pthread slot instead of sharing the fixed slots used by stock CPA and Combo Access. The build does not patch CPA or require runtime flags. It uses cooperative scheduling instead of changing the host's `SIGURG` handler. The release check covers the published Combo Access fixture in the same stock CPA process; it does not certify unrelated plugins that might share each other's runtime slots.

```sh
go test -race ./...
go vet ./...
node tests/dashboard_auth.js
sh scripts/build.sh
(cd dist && sha256sum -c checksums.txt)
python3 scripts/fetch-test-dependencies.py linux/amd64 /tmp/cpa-headroom-fixtures
CPA_TEST_HOST=/tmp/cpa-headroom-fixtures/cli-proxy-api \
CPA_TEST_COMBO_ARTIFACT=/tmp/cpa-headroom-fixtures/cpa-combo-access-v0.1.13.so \
python3 tests/integration.py
```

The tests use temporary settings, fresh test keys, and loopback mock services. They cover non-streaming and streaming Chat Completions, streaming Responses, fallback, fail-open compression, and stats persistence. Other protocols and WebSockets are not part of the release checks. To test a published store install instead of the local library, set `CPA_TEST_STORE_SOURCE` to the registry URL, or `official` for CPA's built-in store.

## License and credits

MIT. See [LICENSE](LICENSE) for the retained copyright notices. This standalone plugin incorporates MIT-licensed code from [cliproxyapi-headroom](https://github.com/frankyw/cliproxyapi-headroom). It uses the [Headroom service](https://github.com/headroomlabs-ai/headroom) compression contract and the [CLIProxyAPI plugin ABI](https://github.com/router-for-me/CLIProxyAPI/tree/v8.1.13). The [licenses](licenses/) directory and release archives include the notices for Go and YAML v3.
