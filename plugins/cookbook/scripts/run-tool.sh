#!/bin/sh
set -eu

tool=$(basename -- "$0")
if ! command -v uv >/dev/null 2>&1; then
  echo "$tool: uv is not on PATH; see https://docs.astral.sh/uv/" >&2
  exit 127
fi
root=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd -P)
module=$(printf '%s' "$tool" | tr '-' '_')
PYTHONPATH="$root/src"
export PYTHONPATH
exec uv tool run --python '>=3.14' --with-requirements "$root/requirements.txt" \
  python -P -m "$module.main" "$@"
