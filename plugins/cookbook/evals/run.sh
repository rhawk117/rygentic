#!/usr/bin/env bash
# Runs the eval cases of this plugin. Options go to `claude plugin eval`, for example:
#   evals/run.sh --case denied-edits --runs 1 --max-cost-usd 5
#
# Commands in an eval run can read the plugin and the folders on PATH, and nothing else in the home
# folder or in /tmp. They can write to the run's own temporary folder, but not when that is in /tmp.
# So this script puts everything in one folder under the cache folder: a copy of the plugin with
# its links followed, the temporary folders of the runs, and one folder for PATH that holds a ready
# Python environment and a small stand-in for uv. An eval run does not add the plugin's bin/ to PATH
# as a normal session does, so the script adds it, for the runs without the plugin too.
set -euo pipefail

evals=$(cd -- "$(dirname -- "$0")" && pwd -P)
plugin=$(dirname -- "$evals")
work=${XDG_CACHE_HOME:-$HOME/.cache}/rygentic-cookbook-evals
tools=$work/tools
export UV_PYTHON_INSTALL_DIR="$tools/python"

mkdir -p "$tools" "$work/tmp"
rm -rf "$work/plugin"
cp -rL "$plugin" "$work/plugin"
uv python install --quiet --no-bin 3.15
uv venv --quiet --allow-existing --managed-python --python 3.15 "$tools/venv"
uv pip install --quiet --python "$tools/venv/bin/python" --link-mode copy --compile-bytecode \
  --requirements "$plugin/requirements-rygentic-usagetool.txt"

cat >"$tools/uv" <<EOF
#!/usr/bin/env bash
while [ "\$#" -gt 0 ] && [ "\$1" != python ]; do shift; done
[ "\$#" -gt 0 ] || { echo 'this stand-in for uv only runs python' >&2; exit 2; }
exec "$tools/venv/bin/\$1" "\${@:2}"
EOF
cat >"$tools/make-archive" <<EOF
#!/usr/bin/env bash
exec "$tools/venv/bin/python" "$work/plugin/evals/fixtures/build.py" "\$@"
EOF
chmod +x "$tools/uv" "$tools/make-archive"

export TMPDIR="$work/tmp"
PATH="$tools:$work/plugin/bin:$PATH" exec claude plugin eval "$work/plugin" \
  --scaffold --no-publish --output-dir "$evals/results/$(date -u +%Y%m%dT%H%M%S)" "$@"
