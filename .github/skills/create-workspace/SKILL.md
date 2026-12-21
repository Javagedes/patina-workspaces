---
name: create-workspace
description: Create a new Patina development workspace with four upstream repository clones and automatically generated local Cargo dependency patches.
argument-hint: "<workspace name> [personal GitHub org] [remote name]"
disable-model-invocation: true
---

# Create a Patina workspace

Create a new Patina development workspace using the supplied name.

Ask for the name if missing.

The workspace must be created as a direct child of the `patina-workspace` repository root. Workspace names must be a single directory name, not a path.

## Optional personal remote

The user may optionally provide a personal GitHub organization or username.

- If provided, add it as an additional remote to each repository.
- The default remote name is `personal`.
- The user may optionally specify a custom remote name.
- If no personal organization is provided, do not add an additional remote.

## Execution

From the `patina-workspace` repository root, invoke:

```bash
python scripts/clone-workspace.py "<workspace-name>"
```

If a personal organization is provided:

```bash
python scripts/clone-workspace.py "<workspace-name>" --personal-org "<personal-org>"
```

If a custom remote name is also provided:

```bash
python scripts/clone-workspace.py "<workspace-name>" --personal-org "<personal-org>" --remote-name "<remote-name>"
```

The script performs all workspace creation and configuration generation. Do not manually clone repositories or generate Cargo configuration.

## Cargo configuration generation

After cloning all four repositories, `clone-workspace.py` invokes the shared `scripts/workspace-config.py` helper to generate:

```text
<workspace>/.cargo/config.toml
```

The helper:

- Discovers Cargo packages recursively in `patina` and `patina-components`.
- Discovers dependency declarations in `patina`, `patina-components`, and `patina-dxe-core-qemu`.
- Generates `[patch.crates-io]` entries for matching local packages.
- Writes patch paths relative to the workspace root, as Cargo expects.

Do not maintain a hardcoded package list or duplicate package-discovery logic.

If configuration generation fails, report the error and preserve the partially created workspace.

## VS Code workspace file

After generating Cargo configuration, `clone-workspace.py` invokes
`scripts/workspace_vscode.py` to add the workspace to the local, Git-ignored
`patina.code-workspace` file. The helper creates the file if missing with `{ "path":
"." }` as the first folder and `"scm.repositories.sortOrder": "path"` in
`settings`. It appends the new workspace without removing or reordering existing
folders, and ensures `git.ignoredRepositories` contains the known recursive
`patina-qemu` submodule paths. New direct submodules discovered in the cloned
`patina-qemu` repository are added as well. These paths hide submodule
repositories from VS Code Source Control across all registered workspaces;
they do not affect command-line Git.

Do not edit `patina.code-workspace` separately after the helper succeeds.

## Requirements

- Never create a workspace outside the repository root.
- Never delete or overwrite an existing workspace.
- Never create forks or push changes.
- Never modify the source repositories.
- Do not copy files, skills, instructions, scripts, or configuration from `patina-workspace` into the individual workspace, except for the generated workspace-level `.cargo/config.toml`.
- Do not manually clone or initialize repositories.
- Do not attempt to clean up partial workspaces automatically.
- On failure, report the error and any partially created workspace.

## On success

Report:

- The workspace name and location.
- The four repositories that were cloned:
  - `patina`
  - `patina-components`
  - `patina-dxe-core-qemu`
  - `patina-qemu`
- Confirmation that `.cargo/config.toml` was generated.
- Confirmation that the workspace was added to `patina.code-workspace`.
- Confirmation that `git.ignoredRepositories` includes the known `patina-qemu` submodule paths.
- The number of local dependency patches generated.
- The additional remote name and organization, if configured.

These are fresh upstream clones, not copies of local branches or edits.

The workspace is managed from the existing `patina-workspace` repository. Do not instruct the user to open the new workspace as a separate VS Code workspace.

Do not build, test, or boot unless explicitly requested.
