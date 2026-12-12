#!/usr/bin/env bash
set -euo pipefail

readonly LOGGING_UTILS="./scripts/log.sh"
readonly MARKETPLACE_MANIFEST=".claude-plugin/marketplace.json"

main() {
  local repository_root project_version marketplace_version
  repository_root=$(git rev-parse --show-toplevel)
  cd "$repository_root"

  # shellcheck disable=SC1090
  source "$LOGGING_UTILS"

  project_version=$(uv version --short --color never)
  marketplace_version=$(jq -r '.version // "unset"' "$MARKETPLACE_MANIFEST")

  if [[ "$project_version" != "$marketplace_version" ]]; then
    log::error "pyproject.toml is $project_version but $MARKETPLACE_MANIFEST is $marketplace_version."
    return 1
  fi
}

main "$@"
