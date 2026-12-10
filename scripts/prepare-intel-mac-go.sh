#!/usr/bin/env bash
# Use a plugin-only toolchain. Never modify system Go or the stock CPA host.
set -euo pipefail
cd "$(dirname "$0")"
export GOTOOLCHAIN=local
if [[ $(go env GOHOSTOS)/$(go env GOHOSTARCH) != darwin/amd64 || $(go env GOVERSION) != go1.26.10 ]]; then
  echo 'The Intel Mac patch requires native Go 1.26.10 on an Intel Mac.' >&2
  exit 1
fi
stock=$(go env GOROOT)
target=${1:?Pass a new absolute directory for the plugin-only Go toolchain}
[[ "$target" = /* ]] || { echo 'Use an absolute directory.' >&2; exit 1; }
mkdir "$target"
cp -R "$stock/." "$target/"
chmod -R u+w "$target"
# Exact pinned source; don't accept fuzzy or reversed patch application.
patch_file="$PWD/go-darwin-amd64-pthread-tls.patch"
(cd "$target" && git apply --check "$patch_file" && git apply "$patch_file")
(cd "$target/src" && env -u GOROOT -u GOEXPERIMENT GOROOT_BOOTSTRAP="$stock" bash ./make.bash)
