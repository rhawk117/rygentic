#!/usr/bin/env bash
# Runs the eval cases of this plugin. Options go to `claude plugin eval`, for example:
#   evals/run.sh --case denied-edits --runs 1 --max-cost-usd 5
#
# Commands in an eval run cannot read the home folder, where uv keeps Python and its cache, or
# the packages that src/ links to. So this script first puts a copy of the plugin and a ready
# Python environment in a folder outside the home folder, and a small stand-in for uv on PATH.
set -euo pipefail

evals=$(cd -- "$(dirname -- "$0")" && pwd -P)
plugin=$(dirname -- "$evals")
tools=${TMPDIR:-/tmp}/rygentic-cookbook-evals
export UV_PYTHON_INSTALL_DIR="$tools/python"

mkdir -p "$tools/bin"
rm -rf "$tools/plugin"
cp -rL "$plugin" "$tools/plugin"
uv python install --quiet --no-bin 3.15
uv venv --quiet --allow-existing --managed-python --python 3.15 "$tools/venv"
uv pip install --quiet --python "$tools/venv/bin/python" --link-mode copy \
  --requirements "$plugin/requirements-rygentic-usagetool.txt"

cat >"$tools/bin/uv" <<EOF
#!/usr/bin/env bash
while [ "\$#" -gt 0 ] && [ "\$1" != python ]; do shift; done
[ "\$#" -gt 0 ] || { echo 'this stand-in for uv only runs python' >&2; exit 2; }
exec "$tools/venv/bin/\$1" "\${@:2}"
EOF
cat >"$tools/bin/make-archive" <<EOF
#!/usr/bin/env bash
exec "$tools/venv/bin/python" "$tools/plugin/evals/fixtures/build.py" "\$@"
EOF
chmod +x "$tools/bin/uv" "$tools/bin/make-archive"

PATH="$tools/bin:$PATH" exec claude plugin eval "$tools/plugin" \
  --scaffold --no-publish --output-dir "$evals/results/$(date -u +%Y%m%dT%H%M%S)" "$@"
