#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
repo=${REPOSITORY_URL:-}
if [ -z "$repo" ] && [ -n "${GITHUB_REPOSITORY:-}" ]; then
  repo="https://github.com/$GITHUB_REPOSITORY"
fi
author=${PLUGIN_AUTHOR:-${GITHUB_REPOSITORY_OWNER:-}}
metadata=
if [ -n "$repo" ]; then metadata="$metadata -X main.repository=$repo"; fi
if [ -n "$author" ]; then metadata="$metadata -X main.author=$author"; fi
case "$(go env GOOS)" in
  linux) ext=so;;
  darwin) ext=dylib;;
  windows) ext=dll;;
  *) echo 'Unsupported operating system' >&2; exit 1;;
esac
mkdir -p dist
CGO_ENABLED=1 go build -mod=readonly -buildmode=c-shared -trimpath -ldflags="-s -w$metadata" -o "dist/cpa-headroom.$ext" .
python3 scripts/package.py
