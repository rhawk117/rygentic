#!/usr/bin/env bash
set -euo pipefail

readonly LOGGING_UTILS="./scripts/log.sh"
readonly MARKETPLACE_MANIFEST=".claude-plugin/marketplace.json"
readonly SUBMODULE_MODE="160000"

violations=0

main() {
  setup_environment
  check_marketplace_entries
  check_plugin_directories
  check_plugin_manifests
  check_submodule_pins

  ((violations == 0))
}

setup_environment() {
  local repository_root
  repository_root=$(git rev-parse --show-toplevel)
  cd "$repository_root"

  # shellcheck disable=SC1090
  source "$LOGGING_UTILS"

  export LC_ALL=C GIT_TERMINAL_PROMPT=0
}

violation() {
  log::error "$*"
  violations=$((violations + 1))
}

listed_plugins() {
  jq -r '.plugins[].name' "$MARKETPLACE_MANIFEST" | sort
}

tracked_plugins() {
  git ls-files plugins | cut -d/ -f2 | sort -u
}

check_marketplace_entries() {
  local problems problem
  problems=$(jq -r '
    .plugins[]
    | (select(.source != "./plugins/\(.name)") | "\(.name): source must be ./plugins/\(.name)."),
      (select(has("version")) | "\(.name): remove version from the marketplace entry; plugin.json sets it.")
  ' "$MARKETPLACE_MANIFEST")

  while IFS= read -r problem; do
    [[ -z "$problem" ]] || violation "$problem"
  done <<<"$problems"
}

check_plugin_directories() {
  local listed tracked name
  listed=$(listed_plugins)
  tracked=$(tracked_plugins)

  while IFS= read -r name; do
    [[ -z "$name" ]] || violation "$name: listed in $MARKETPLACE_MANIFEST but plugins/$name is not tracked."
  done < <(comm -23 <(printf '%s\n' "$listed") <(printf '%s\n' "$tracked"))

  while IFS= read -r name; do
    [[ -z "$name" ]] || violation "$name: plugins/$name has no entry in $MARKETPLACE_MANIFEST."
  done < <(comm -13 <(printf '%s\n' "$listed") <(printf '%s\n' "$tracked"))
}

# A submodule that is not checked out has no manifest to read, so it is skipped here.
check_plugin_manifests() {
  local tracked name manifest
  tracked=$(tracked_plugins)

  while IFS= read -r name; do
    manifest="plugins/$name/.claude-plugin/plugin.json"
    [[ -f "$manifest" ]] || continue

    jq -e --arg name "$name" '.name == $name' "$manifest" >/dev/null ||
      violation "$name: the name in $manifest must match its directory."
    jq -e '.version | strings' "$manifest" >/dev/null ||
      violation "$name: $manifest must set a version."
  done <<<"$tracked"
}

check_submodule_pins() {
  local index mode commit path
  index=$(git ls-files --stage plugins)

  while read -r mode commit _ path; do
    [[ "$mode" != "$SUBMODULE_MODE" ]] || check_submodule_pin "$path" "$commit"
  done <<<"$index"
}

check_submodule_pin() {
  local path=$1 commit=$2 url tags
  url=$(git config --file .gitmodules "submodule.$path.url" || true)

  if [[ "$url" != https://* ]]; then
    violation "$path: the submodule URL must use https:// (found '$url')."
    return
  fi

  if ! tags=$(git ls-remote --tags "$url"); then
    violation "$path: could not read the tags of $url."
    return
  fi

  # An annotated tag lists its commit on the peeled ref, which ends in ^{}.
  grep -Eq "^${commit}[[:space:]]refs/tags/v[0-9]+\.[0-9]+\.[0-9]+(\^\{\})?$" <<<"$tags" ||
    violation "$path: ${commit:0:7} is not a vX.Y.Z release tag of $url."
}

main "$@"
