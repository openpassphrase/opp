#!/usr/bin/env bash
# Build an installable OpenPassPhrase wheel into ./dist
#
# Usage: scripts/build_wheel.sh [python]
#
# The wheel declares its dependencies (taken from requirements.txt), so on
# the target server a plain `pip install <wheel>` is enough. Gunicorn is not
# a dependency of the app; install it separately where it is needed.

set -euo pipefail

PYTHON="${1:-python3}"
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if ! "$PYTHON" -c "import build" 2>/dev/null; then
    echo "The 'build' package is required: $PYTHON -m pip install build" >&2
    exit 1
fi

if command -v git >/dev/null && git rev-parse --git-dir >/dev/null 2>&1; then
    if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
        echo "WARNING: uncommitted changes; the wheel will not match a commit." >&2
    fi
    echo "Building from commit $(git rev-parse --short HEAD)"
fi

# Start clean so old wheels and stale build output can't leak into the result
rm -rf build ./*.egg-info dist/*.whl

"$PYTHON" -m build --wheel --outdir dist .

echo
echo "Built:"
for wheel in dist/*.whl; do
    echo "  $wheel"
    sha256sum "$wheel"
done
