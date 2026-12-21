#!/bin/bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
out="${1:-$here/release}"
bin="$here/dist/finito"
[ -x "$bin" ] || { echo "missing $bin" >&2; exit 1; }
version="$("$bin" --version 2>/dev/null || true)"
[ -n "$version" ] || version="Finito unknown"
mkdir -p "$out"
cp "$bin" "$out/finito"
cp "$here/config/finito.conf.example" "$out/finito.conf.example"
cp "$here/contrib/finito.service" "$out/finito.service"
cp "$here/README.md" "$out/README.md"
cp "$here/PERFORMANCE.md" "$out/PERFORMANCE.md"
(cd "$out" && sha256sum finito finito.conf.example finito.service README.md PERFORMANCE.md > SHA256SUMS)
printf '%s\n' "$version" > "$out/VERSION"
echo "release written to $out ($version)"
