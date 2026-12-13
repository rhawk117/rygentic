# Contributing

## Setup

You need [uv](https://docs.astral.sh/uv/) and `jq`. The setup script checks out the plugin submodules, installs the git hooks and syncs the dependencies:

```bash
bash scripts/setup.sh
```

Run the checks before you open a pull request:

```bash
uv run prek run --all-files
uv run pytest
```

Pull requests go to `develop`. Users install from `main`, so a change reaches them when `develop` is merged into `main`.

## Plugins

Every plugin is at `plugins/<name>`. The directory, the `name` in `plugin.json` and the `name` in `.claude-plugin/marketplace.json` are all the same.

| Kind | Use it for | What `plugins/<name>` is |
| :- | :- | :- |
| External | A plugin with its own repository and releases | A git submodule, checked out at a release tag |
| In-repo | A small plugin that does not need its own release cycle | A regular directory |

Both kinds have the same marketplace entry:

```json
{
  "name": "terraform-harness",
  "source": "./plugins/terraform-harness",
  "description": "What the plugin does, in one sentence.",
  "category": "development"
}
```

The entry has no `version`. Claude Code reads the version from `plugin.json`, and users only get an update when it changes, so every change to a plugin needs a new version there.

`scripts/check-plugins.sh` enforces these rules in the git hooks and in CI. It reads each submodule's tags over the network.

### Add an external plugin

The plugin's repository must be public, use SHA-1 object IDs like this one, and tag its releases `vX.Y.Z` on its default branch.

1. Add the submodule over HTTPS and check out the release:

   ```bash
   git submodule add https://github.com/<owner>/<repo>.git plugins/<name>
   git -C plugins/<name> checkout v1.2.3
   git add plugins/<name>
   ```

2. Add the marketplace entry.

3. Add `plugins/<name>` to `extend-exclude` in `ruff.toml` and `exclude` in `ty.toml`. The plugin is linted and tested in its own repository.

4. Add the plugin to the table in `README.md`.

### Add an in-repo plugin

Create `plugins/<name>/.claude-plugin/plugin.json` with a `name` and a `version`, then add the marketplace entry and the row in `README.md`.

### Update an external plugin

Dependabot checks the submodules every weekday and opens a pull request into `develop` when a plugin has a new release. It ignores commits that are not tagged. The pull request only moves the submodule, and nothing else needs to change.

Dependabot reads its configuration from `main`, so changes to `.github/dependabot.yml` take effect once they are merged there.

## Marketplace versions

The marketplace has its own version, separate from the versions of its plugins. It is in `pyproject.toml`, `uv.lock` and `marketplace.json`, and `scripts/bump-version.sh` sets all three. Choose the bump by the largest change since the last release:

| Bump | When |
| :- | :- |
| Patch | An existing plugin has a new version, including a new major version of that plugin |
| Minor | A plugin was added |
| Major | An existing install breaks: a plugin was removed or renamed, the marketplace was renamed, or the minimum Claude Code version went up |

When you remove or rename a plugin, add it to the [`renames`](https://code.claude.com/docs/en/plugins/host-marketplace#rename-or-remove-a-plugin) map in `marketplace.json` so that existing installs are migrated.

### Release the marketplace

`main` and `develop` only accept pull requests, so the version bump goes through one too.

1. On a branch from `develop`, set the version, commit the three files and open a pull request into `develop`:

   ```bash
   bash scripts/bump-version.sh minor
   ```

2. Open a pull request from `develop` into `main` and merge it with a merge commit.

3. Run the Release workflow on `main`. It tags the version and publishes the GitHub release:

   ```bash
   gh workflow run cd.yml --ref main
   ```

If the workflow fails, run it again before anything else is merged into `main`.
