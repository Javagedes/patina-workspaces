---
name: inspect-workspace
description: Inspect a Patina development workspace, its repositories, Cargo configuration, and local development state.
argument-hint: "<workspace name>"
disable-model-invocation: true
---

# Inspect Workspace

Inspect an individual Patina development workspace and report its structure, repository state, Cargo configuration, and development readiness.

This skill is strictly read-only. Do not modify files, initialize environments, update dependencies, or change Git state.

## Arguments

Accept one required argument:

- `<workspace name>`: Name of the development workspace directory under the top-level `patina-workspace` repository.

Do not accept an arbitrary filesystem path.

## 1. Validate workspace structure

Verify that the requested workspace exists and contains these four repositories:

- `patina`
- `patina-components`
- `patina-dxe-core-qemu`
- `patina-qemu`

Verify that each repository is a Git working tree.

Report missing repositories or unexpected directory structure.

The workspace should also contain:

```text
<workspace>/
└── .cargo/
    └── config.toml
```

Do not expect or require manifests, copied instructions, skills, scripts, or agent files inside an individual workspace.

Do not create missing directories or clone missing repositories.

## 2. Inspect Git state

For each repository:

- Run `git status -sb`.
- Identify the current branch.
- Identify configured remotes.
- Report staged, unstaged, and untracked changes.
- Report whether the working tree is clean.

Preserve all existing changes.

Do not stage, discard, reset, clean, or otherwise modify any repository.

## 3. Inspect Cargo configuration

Inspect the workspace-level configuration:

```text
<workspace>/.cargo/config.toml
```

From the `patina-workspace` repository root, run:

```bash
python scripts/workspace-config.py validate "<workspace-name>"
```

The shared helper performs read-only validation of the generated configuration.

Report:

- Whether the configuration exists and is valid.
- Number of discovered local packages.
- Number of discovered dependencies.
- Number of configured and expected patches.
- Missing, unexpected, duplicate, or broken patches.
- Paths that escape the selected development workspace.

Do not modify or regenerate Cargo configuration.

Do not duplicate package-discovery or patch-validation logic in this skill.

## 4. Inspect Rust toolchain

Inspect:

```text
patina-dxe-core-qemu/rust-toolchain.toml
```

Report:

- Pinned Rust toolchain.
- Configured components.
- Configured targets.
- Whether the pinned toolchain is available.
- Whether the required UEFI targets are installed.

Required targets:

- `x86_64-unknown-uefi`
- `aarch64-unknown-uefi`

Do not install or update toolchains.

## 5. Inspect development environment

Inspect the existing environment without initializing or changing it.

Check, where practical:

- Whether `.venv` exists under `patina-qemu`.
- Whether the required Python dependencies appear to be installed.
- Whether Cargo and Rust tools are available.
- Whether Stuart is available.
- Whether LLVM and Clang tools are available.
- Whether QEMU is available.

Do not assume that tool availability means the integrated firmware workflow is supported on the current operating system.

Distinguish missing tools from platform-specific limitations. Do not attempt unsupported Stuart or QEMU workflows.

## 6. Assess workspace readiness

Summarize readiness in these areas:

- Workspace structure
- Git repository state
- Cargo configuration
- Local dependency patches
- Rust toolchain
- Python environment
- Firmware build tooling
- QEMU availability

Use these statuses:

- **Ready**: Inspected requirements are present and appear valid.
- **Warning**: Something is unusual, incomplete, or requires confirmation, but does not necessarily prevent development.
- **Blocked**: A required repository, configuration, or tool is missing or invalid.
- **Not checked**: The requirement could not be verified.

Do not label the entire workspace ready if a required area is blocked.

## Output

Provide a concise report organized by workspace-level configuration and repository.

Include:

1. Workspace path and structural validation.
2. Git branch, remotes, and working-tree status for each repository.
3. Cargo configuration location and validity.
4. Discovered local package count.
5. Discovered local dependency count.
6. Patch count and validation results.
7. Missing, unexpected, duplicate, or broken patches.
8. Rust toolchain information.
9. Development environment and tool availability.
10. Overall readiness and actionable issues.

Clearly distinguish existing user modifications from workspace setup problems.

Do not make changes as part of this skill.