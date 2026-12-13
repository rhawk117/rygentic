#!/usr/bin/env bash

set -euo pipefail

readonly PACKAGE_NAME="${PACKAGE_NAME:-rygentic}"
readonly LOGGING_UTILS="./scripts/log.sh"
readonly MARKETPLACE_MANIFEST=".claude-plugin/marketplace.json"
readonly RELEASE_BOT_USERNAME="github-actions[bot]"
readonly RELEASE_BOT_EMAIL="41898282+github-actions[bot]@users.noreply.github.com"

release_version=""
release_tag=""

# Tags the version already on main. Version bumps reach main through a pull request.
main() {
  setup_environment
  validate_release_context
  read_release_version
  tag_release
  write_release_outputs
}

panic() {
  log::error "$*"
  exit 1
}

setup_environment() {
  local repository_root
  repository_root=$(git rev-parse --show-toplevel)
  cd "$repository_root"

  # shellcheck disable=SC1090
  source "$LOGGING_UTILS"
}

validate_release_context() {
  [[ "${GITHUB_EVENT_NAME:-}" == workflow_dispatch ]] || panic "Releases require workflow_dispatch."

  [[ "${GITHUB_REF:-}" == refs/heads/main ]] || panic "Releases must originate from main."

  [[ "${REPOSITORY_IS_FORK:-true}" == false ]] || panic "Releases are disabled in forks."
}

read_release_version() {
  log::step "Read Release Version"

  release_version=$(uv version --package "$PACKAGE_NAME" --short --color never)
  release_tag="v${release_version}"

  local manifest_version
  manifest_version=$(jq -er '.version | strings' "$MARKETPLACE_MANIFEST")

  [[ "$manifest_version" == "$release_version" ]] ||
    panic "Marketplace manifest and package versions differ."

  log::step_end
}

# Running again on the same commit finds the tag and carries on, so a failed release can be retried.
tag_release() {
  log::step "Tag Release ($release_tag)"

  local release_commit tagged_commit
  release_commit=$(git rev-parse HEAD)

  if git show-ref --verify --quiet "refs/tags/$release_tag"; then
    tagged_commit=$(git rev-parse "refs/tags/$release_tag^{commit}")
    [[ "$tagged_commit" == "$release_commit" ]] ||
      panic "$release_tag is already released from ${tagged_commit:0:7}. Merge a version bump into main first."
    log::info "Tag already exists: $release_tag"
  else
    git config user.name "${RELEASE_BOT_USERNAME}"
    git config user.email "${RELEASE_BOT_EMAIL}"
    git tag -a "$release_tag" -m "Release $release_tag"
    git push origin "refs/tags/$release_tag:refs/tags/$release_tag"
  fi

  log::step_end
}

write_release_outputs() {
  {
    printf 'version=%s\n' "$release_version"
    printf 'tag=%s\n' "$release_tag"
  } >>"${GITHUB_OUTPUT:?GITHUB_OUTPUT is required}"
}

main "$@"
