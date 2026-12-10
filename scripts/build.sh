#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
repo=${REPOSITORY_URL:-}
if [ -z "$repo" ] && [ -n "${GITHUB_REPOSITORY:-}" ]; then
  repo="https://github.com/$GITHUB_REPOSITORY"
fi
metadata=
if [ -n "$repo" ]; then metadata="$metadata -X main.repository=$repo"; fi
GOOS=$(go env GOOS)
GOARCH=$(go env GOARCH)
export GOOS GOARCH
case "$GOOS" in
  linux) ext=so;;
  darwin)
    ext=dylib
    if [ "$GOARCH" = amd64 ]; then
      export GOEXPERIMENT=cpapthreadtls
      if ! go version >/dev/null; then
        echo 'Use the patched Go toolchain from scripts/prepare-intel-mac-go.sh for Intel macOS.' >&2
        exit 1
      fi
    fi
    ;;
  windows) ext=dll;;
  *) echo 'Unsupported operating system' >&2; exit 1;;
esac
mkdir -p dist
CGO_ENABLED=1 go build -mod=readonly -buildmode=c-shared -trimpath -ldflags="-s -w$metadata" -o "dist/cpa-headroom.$ext" .
python3 scripts/package.py
