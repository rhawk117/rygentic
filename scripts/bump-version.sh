#!/usr/bin/env bash
set -euo pipefail

readonly LOGGING_UTILS="./scripts/log.sh"
readonly MARKETPLACE_MANIFEST=".claude-plugin/marketplace.json"

main() {
  local repository_root bump=${1:-} version
  repository_root=$(git rev-parse --show-toplevel)
  cd "$repository_root"

  # shellcheck disable=SC1090
  source "$LOGGING_UTILS"

  case "$bump" in
    major | minor | patch) ;;
    *)
      log::error "usage: scripts/bump-version.sh major|minor|patch"
      return 2
      ;;
  esac

  uv version --bump "$bump" --no-sync
  version=$(uv version --short --color never)

  jq --arg version "$version" '.version = $version' "$MARKETPLACE_MANIFEST" >"${MARKETPLACE_MANIFEST}.tmp"
  mv "${MARKETPLACE_MANIFEST}.tmp" "$MARKETPLACE_MANIFEST"

  bash scripts/check-version.sh
  log::success "Set the marketplace version to $version."
}

main "$@"
