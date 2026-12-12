#!/usr/bin/env bash
set -euo pipefail

readonly LOGGING_UTILS="./scripts/log.sh"
readonly CLAUDE_CODE_PACKAGE="@anthropic-ai/claude-code@stable"
readonly MARKETPLACE_MANIFEST=".claude-plugin/marketplace.json"
readonly SUMMARY_FILE="${GITHUB_STEP_SUMMARY:-/dev/stdout}"

marketplace_name=""
plugin_ids=()

main() {
  setup_environment
  install_claude_code
  read_marketplace
  validate_marketplace
  load_plugins
  write_summary
  require_clean_load
}

setup_environment() {
  local repository_root
  repository_root=$(git rev-parse --show-toplevel)
  cd "$repository_root"

  # shellcheck disable=SC1090
  source "$LOGGING_UTILS"

  CLAUDE_CONFIG_DIR=$(mktemp -d)
  export CLAUDE_CONFIG_DIR NO_COLOR=1
  trap 'rm -rf "$CLAUDE_CONFIG_DIR"' EXIT
}

install_claude_code() {
  log::step "Install Claude Code CLI"
  npm install -g "$CLAUDE_CODE_PACKAGE"
  log::step_end
}

read_marketplace() {
  local ids
  marketplace_name=$(jq -er '.name' "$MARKETPLACE_MANIFEST")
  ids=$(jq -r '.name as $marketplace | .plugins[] | "\(.name)@\($marketplace)"' "$MARKETPLACE_MANIFEST")

  if [[ -n "$ids" ]]; then
    mapfile -t plugin_ids <<<"$ids"
  fi
}

validate_marketplace() {
  local -a options=(--strict)

  log::step "Validate Marketplace"

  if ((${#plugin_ids[@]} == 0)); then
    log::warn "The marketplace has no plugins yet; validating without --strict."
    options=()
  fi

  claude plugin validate "${options[@]}" .
  log::step_end
}

load_plugins() {
  local plugin_id

  log::step "Load Plugins"
  claude plugin marketplace add "$PWD"

  for plugin_id in "${plugin_ids[@]}"; do
    claude plugin install "$plugin_id"
  done

  log::step_end
}

list_load_errors() {
  claude plugin list --json |
    jq -r --arg marketplace "@$marketplace_name" \
      '.[] | select(.id | endswith($marketplace)) | .id as $id | .errors[]? | "\($id): \(.)"'
}

write_plugin_summary() {
  local plugin_id=$1 details
  details=$(claude plugin details "$plugin_id")

  # shellcheck disable=SC2016
  printf '### %s\n\n```text\n%s\n```\n\n' "$plugin_id" "$details"
}

write_summary() {
  local version claude_version plugin_id
  version=$(jq -er '.version' "$MARKETPLACE_MANIFEST")
  claude_version=$(claude --version)

  {
    printf '## Marketplace: %s %s\n\n' "$marketplace_name" "$version"
    printf 'Loaded %d plugin(s) with %s.\n\n' "${#plugin_ids[@]}" "$claude_version"

    for plugin_id in "${plugin_ids[@]}"; do
      write_plugin_summary "$plugin_id"
    done
  } >>"$SUMMARY_FILE"
}

require_clean_load() {
  local errors
  errors=$(list_load_errors)

  if [[ -z "$errors" ]]; then
    log::success "Every plugin loaded without errors."
    return
  fi

  printf '### Load errors\n\n%s\n' "$errors" >>"$SUMMARY_FILE"
  log::error "Plugins loaded with errors: ${errors//$'\n'/; }"
  return 1
}

main "$@"
