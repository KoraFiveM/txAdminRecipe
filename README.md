# Kora Framework txAdmin Recipe

[![Validate recipe](https://github.com/KoraFiveM/txAdminRecipe/actions/workflows/validate-recipe.yml/badge.svg)](https://github.com/KoraFiveM/txAdminRecipe/actions/workflows/validate-recipe.yml) [![Check resources](https://github.com/KoraFiveM/txAdminRecipe/actions/workflows/check-resources.yml/badge.svg)](https://github.com/KoraFiveM/txAdminRecipe/actions/workflows/check-resources.yml)


The official txAdmin deployment recipe for **Kora Framework**.

## Installation

1. Open txAdmin's deployment wizard.
2. Choose **Remote URL Template**.
3. Paste the following recipe URL:

```text
https://raw.githubusercontent.com/KoraFiveM/txAdminRecipe/main/recipe.yaml
```

4. Supply your Cfx.re license and MariaDB/MySQL connection details.
5. Deploy, review `server.cfg`, and start your server.

## Maintaining the recipe

`recipe.yaml` is **hand-authored and is the source of truth** for which resources make up a Kora server. The installer, the dev stack (`kora_docker_dev`) and the CI checks read it. Nothing is generated; the old catalog sync was removed.

Edit `recipe.yaml`, then run the checks:

```bash
pip install 'PyYAML>=6,<7'
python3 scripts/validate_recipe.py     # syntax, metadata, dependency order, all-optional-blocks-enabled round trip
python3 scripts/check_resources.py     # every referenced repo is public and has its ref (needs network, GITHUB_TOKEN optional)
```

### Resource blocks and the `# @kora` metadata

Every resource is one block: `# @kora` metadata lines directly followed by exactly one `download_github` task. Blocks are separated by one blank line. The order of blocks is the download order and must satisfy `dependsOn`.

```yaml
# @kora id: kora-lib
# @kora kind: core
# @kora group: framework
# @kora dependsOn: [kora-theme]
# @kora description: Shared utility library for Kora resources.
- action: download_github
  src: https://github.com/KoraFiveM/kora_lib
  ref: main
  dest: ./resources/[kora]/kora_lib
```

`optional` and `dev` blocks are fully commented out. Removing the leading `# ` from each task line enables them (the `# @kora` lines stay comments):

```yaml
# @kora id: kora-peds
# @kora kind: optional
# @kora group: peds
# @kora description: Kora android fox add-on peds.
# - action: download_github
#   src: https://github.com/KoraFiveM/kora_peds
#   ref: main
#   dest: ./resources/[kora]/kora_peds
```

| Key | Required | Meaning |
|---|---|---|
| `id` | yes | Unique lower-kebab-case id (`kora-lib`). Matches the docs catalog id. The folder name comes from `dest`. |
| `kind` | yes | `core`: always installed, cannot be unticked. `default`: installed by default, can be unticked. `optional`: off by default. `dev`: dev servers only. `core`/`default` blocks are live; `optional`/`dev` blocks are commented out. |
| `group` | yes | `framework`, `gameplay`, `standalone`, `maps`, `compat`, `bridges`, `peds` or `tools`. Used for sections in the installer UI and docs; folders on disk come from `dest`. |
| `dependsOn` | no | Flow list of ids: `[a, b]`. The installer adds the transitive closure. Listed ids must appear earlier in the file, and a block can only depend on kinds at least as installed-by-default as itself (`core` on `core`, `default` on `core`/`default`, `optional` on anything but `dev`). |
| `conflictsWith` | no | Flow list of ids that must not be enabled together. For optional shims only. |
| `description` | yes | One line, shown in the installer and docs. |
| `requires` | no | Free-text hint (e.g. `third-party, may need its own setup`). The value `private` means the repository is not public: it is only valid on `optional`/`dev` blocks, and `check_resources.py` skips it. A txAdmin deploy fails if you enable such a block without access. |
| `section` | no | Section title shown above this block (put it on the first block of the section). |
| `title` | no | Display name. Default: the id with each word capitalised (`kora-lib` is `Kora Lib`). |
| `docsPath` | no | Folder of the resource repository that holds its Markdown docs. A resource without it has no docs page. It is the default for the block's `release:` lines that carry no `docsPath=`. Resources that moved their docs to `.workspace/docs` set it to `.workspace/docs`. |
| `entryPage` | no | Docs landing page, relative to `docsPath`. Needs `docsPath`. Default `index`. |
| `release` | no, repeatable | One published release, newest first: `<version> <tag or -> <40-hex commit> [docsPath=<path>] [entryPage=<page>]`. The first line is the latest release. The installer pins production servers to the commit and the docs site builds that version's docs from it. A published release's commit is never changed. A `release:` line's `docsPath=` overrides the block `docsPath` for that version, so releases published before the docs moved keep `docsPath=docs` while the block points at `.workspace/docs` for the next release. Always give a release line `docsPath=` when the block value later changes. The task `ref` stays `main`; it is what development servers track. |

This file is the only list of Kora resources, their release pins and their docs sources. There is no separate catalog file.

Rules enforced by `scripts/validate_recipe.py` (every check also runs against the file with **all** optional/dev blocks uncommented):

- unknown `@kora` keys, missing required keys, duplicate keys/ids, unknown `dependsOn`/`conflictsWith` ids: error;
- the task is exactly `download_github` with `src`, `ref`, `dest` (and optionally `subpath`); `dest` is inside `[cfx-default]`, `[default-maps]`, `[compat]`, `[kora]` or `[bridges]`; `src` and `dest` are unique;
- `ref: main` for every `KoraFiveM` repository (third-party repositories keep their own branch);
- no `waste_time` tasks, and every live download belongs to a block;
- `server.cfg` ensures every folder holding a live resource; folders used only by commented blocks need a (commented) `ensure` line;
- `python3 scripts/validate_recipe.py --list-json` prints the parsed blocks as JSON (one shared fixture for the installer's parser).

Add a resource: copy a block, give it a new `id`, put it after its dependencies, run the two scripts. Do not add other task keys to blocks, and keep metadata in comments (txAdmin rejects unknown task keys).

User-facing documentation (installing, enabling optional resources, adding resources) lives in [kora_docs_next](https://github.com/KoraFiveM/kora_docs_next) (`docs/installer/txadmin-recipe.md` and `docs/publishing-resources.md`).

### Enabling optional resources in txAdmin

txAdmin has no selection UI. Before deploying, copy `recipe.yaml`, remove the leading `# ` from the lines of the blocks you want (and any block listed in its `dependsOn`), and use your copy as the Remote URL Template (or paste it into txAdmin's recipe editor). Blocks that list `ensure [bridges]` in their description also need that line uncommented in `server.cfg`. The Kora installer does the same with a picker.

### Folder layout

One layout, shared with the installer: `[cfx-default]`, `[default-maps]`, `[compat]`, `[kora]` (framework, gameplay, standalone resources) and `[bridges]`. Resources start in the order of their fxmanifest `dependency` entries (`kora_theme`, `kora_lib`, `kora_sql`, `kora_core`, `kora_inventory`, then the rest); `server.cfg` only ensures folders.

## Default settings

- OneSync on
- Game build 3751
- 48 slots by txAdmin's default, configurable during deployment
- Kora ACE permissions, plus compatibility ACE permissions for legacy QBCore-style scripts running through the compat layer
- txAdmin imports `kora.sql` to create the selected database only, with no tables; `kora_sql` handles tables on startup.

## Important alpha limitations

- **All referenced repositories must be public** for a public txAdmin deployment.
- The release still needs a full live deployment test before being called production-ready.
- The recipe downloads source repositories from `main` (the latest state). Production installs of the Kora installer pin released versions instead; a txAdmin deploy always gets the current `main`. Source-only resources with UI compilation steps may require prebuilt release packages to work in-game.
- `kora_sql` needs permission to create its tables and will do this at server start.

## Structure deployed on server

```text
server.cfg
permissions.cfg
resources/
  [cfx-default]/
  [default-maps]/
  [compat]/         (only when a compatibility resource is installed; oxmysql and mysql-async
                     need none: kora_lib rewrites their includes to kora_sql)
  [kora]/
    kora_theme/ kora_lib/ kora_sql/ kora_core/ kora_inventory/ ...
  [bridges]/        (only when optional bridge blocks are enabled)
```

## Database setup

The recipe connects using txAdmin's database settings, downloads `kora.sql`, replaces the default database name with `{{dbName}}`, then executes the SQL using `query_database`. The SQL only creates and selects the database; it does not create tables. The database account needs `CREATE DATABASE` privileges if the database does not already exist.

## Expanded server configuration

The root `server.cfg` includes networking, discovery, game build, database, locale, dependency startup order, security guidance, and txAdmin owner principal insertion. Edit `sets locale` for your deployment. Only documented convars are active; optional examples are commented out.

## Configuration documentation

Each active setting and major optional setting in `server.cfg` now has an explanation and a documentation URL. Official FiveM docs cover engine settings; project-specific Kora repository links identify Kora resources. Voice options are commented out because legacy voice convars are not supported on GTAV Enhanced.

- [FiveM server commands](https://docs.fivem.net/docs/server-manual/server-commands/)
- [FiveM server security](https://docs.fivem.net/docs/developers/server-security/)
- [FiveM voice](https://docs.fivem.net/docs/scripting-manual/voice/)
- [txAdmin recipe specification](https://github.com/citizenfx/txAdmin/blob/master/docs/recipe.md)
- [FiveManage documentation](https://docs.fivemanage.com/)


## Server listing metadata (Cfx Portal)

Configure the public server name, project name and description, locale, tags, banners, and icon at https://portal.cfx.re/servers. These listing settings are deliberately **not** configured in `server.cfg`, following the Cfx Portal migration notice.

## GitHub Actions checks

- **Validate recipe:** YAML syntax, `@kora` metadata, dependency order, txAdmin placeholders, SQL database-only creation, Cfx Portal-managed listing settings, duplicate downloads, `server.cfg` ensures, and a round trip that uncomments every optional/dev block and re-checks the result. Runs on pushes and pull requests.
- **Check resource repositories:** Queries the GitHub API for every repository and branch referenced in `recipe.yaml`, including commented-out blocks, and requires them to be public (blocks marked `@kora requires: private` are skipped). Runs when resource-related files change and can also be run manually.

Both workflows are read-only and do not deploy servers, publish releases, or require custom secrets. These checks do not replace an actual txAdmin installation test.

## Licence

See [LICENSE](LICENSE).
