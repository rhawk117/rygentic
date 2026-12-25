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
requirements="$root/requirements-$tool.txt"
[ -f "$requirements" ] || requirements="$root/requirements.txt"
exec uv tool run --python '>=3.15' --with-requirements "$requirements" \
  python -P -m "$module.main" "$@"
