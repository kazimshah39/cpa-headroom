#!/usr/bin/env bash
# Use an isolated toolchain so the native test host keeps its stock Go runtime.
# The TLS-slot workaround is documented by cpa-codex-weight-balancer v0.7.2.
set -euo pipefail
if [[ $(go env GOHOSTOS)/$(go env GOHOSTARCH) != darwin/amd64 ]]; then
  echo 'Run this script on an Intel Mac.' >&2
  exit 1
fi
stock=$(go env GOROOT)
target=${1:?Pass a new directory for the plugin-only Go toolchain}
mkdir "$target"
cp -R "$stock/." "$target/"
chmod -R u+w "$target"
python3 - "$target" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1])
# Give the plugin a different Go TLS slot than the host (GS:0x30).
for filename, before, after in (
    ('src/cmd/link/internal/ld/sym.go', 'ctxt.Tlsoffset = 0x30', 'ctxt.Tlsoffset = 0x58'),
    ('src/runtime/sys_darwin_amd64.s', 'MOVQ\tDX, 0x30(GS)', 'MOVQ\tDX, 0x58(GS)'),
):
    file = root / filename
    text = file.read_text()
    if text.count(before) != 1:
        raise RuntimeError(f'Go changed the Intel Mac TLS layout: {filename}')
    file.write_text(text.replace(before, after))
PY
(cd "$target/src" && env -u GOROOT GOROOT_BOOTSTRAP="$stock" GOTOOLCHAIN=local ./make.bash)
printf '%s\n' "$target/bin" >> "${GITHUB_PATH:?Run on a GitHub Actions Intel Mac runner}"
