#!/bin/bash
# Build, verify and test the Finito prototype inside the Docker build container.
# Usage: bash verify.sh [query|build|test|integration|all]
set -euo pipefail

step="${1:-all}"
rattle="${RATTLE_REPO:-/work/rattle-repo/rattle}"
binary="$rattle/bazel-bin/prototype/finito/finito"

cd "$rattle"

if [ "$step" = "query" ] || [ "$step" = "all" ]; then
  echo "== bazel query =="
  bazel query "//prototype/..." --output=label
fi

if [ "$step" = "build" ] || [ "$step" = "all" ]; then
  echo "== build core library (proved) =="
  bazel build //prototype/finito_core:finito_core
  echo "== build server binary (proved) =="
  bazel build //prototype/finito:finito
fi

if [ "$step" = "test" ] || [ "$step" = "all" ]; then
  echo "== unit tests (proved) =="
  bazel test --test_output=all //prototype/finito_core:finito_core_test
fi

if [ "$step" = "integration" ] || [ "$step" = "all" ]; then
  echo "== integration tests =="
  python3 "$rattle/prototype/tests/test_finito.py" "$binary"
fi
