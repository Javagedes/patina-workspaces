# Patina Workspace

Use one VS Code window to work on multiple independent Patina checkouts. Start
by opening this repository as a folder in VS Code. After creating your first
development workspace, switch to the [generated VS Code workspace](#enable-rust-code-navigation).
This repository owns the orchestration; Patina code lives in the development
workspaces underneath it.

Each development workspace is a direct child folder containing four independent
Git clones: `patina`, `patina-components`, `patina-dxe-core-qemu`, and
`patina-qemu`. Each clone has its own branches, remotes, and working tree. A
generated `.cargo/config.toml` points Cargo at matching local packages in that
workspace.

## Set up a workspace

You'll need Git and Python 3.11 or newer. The workflow supports Windows
PowerShell and Linux/WSL Bash. Firmware setup also requires the pinned Rust
toolchain and UEFI targets, LLVM/Clang, and Stuart; see the initialization skill
for details.

1. In VS Code Copilot Chat, select **Orchestration Maintainer** and run
   [`/create-workspace ws-sdk`](./.github/skills/create-workspace/SKILL.md).
   `ws-sdk` is a new folder name, not a path. Creation clones all four
   repositories and generates the Cargo configuration. It does not initialize,
   build, or boot firmware.
2. Then run
   [`/initialize-workspace ws-sdk`](./.github/skills/initialize-workspace/SKILL.md).
   Initialization checks out a local workspace branch in all four clones:
   `personal/ws-sdk` with only `origin`, or `personal/java/ws-sdk` with an
   additional remote named `java`. It then checks local Cargo dependency
   resolution and sets up Q35 and ArmVirt, in that order. It does not build
   firmware or launch QEMU.
3. Repeat with a different name, such as `ws-armvirt`, for a task that needs its
   own checkouts.

Type `/` in the chat input to select a skill. If the agents or skills are not
listed, confirm the parent folder is open and check **Chat: Open Customizations**
in the VS Code Command Palette.

To add a remote for existing forks, include the GitHub account in your request,
for example: `/create-workspace ws-sdk with personal GitHub account octocat`.
The remote is named `personal` unless you request another name. If creation
fails, any partial workspace is preserved for inspection.

## Delegate tasks to different workspaces

Start a separate Copilot chat for each task in the same VS Code window. Select
[**Dev Coordinator**](./.github/agents/dev-coordinator.agent.md) in each chat.
Name the development workspace explicitly and say what the agent should change
and how to validate it. For example:

> In `ws-sdk`, add a regression test for an empty device path in `patina`.
> Run the focused crate tests and report the results. Only work in `ws-sdk`.

> In `ws-armvirt`, investigate why the firmware build is using a downloaded
> DXE instead of the local build. Inspect `patina-dxe-core-qemu` and `patina-qemu`
> in `ws-armvirt` only. Report findings without editing files.

Use separate workspace names for concurrent tasks so they don't edit the same
checkouts or share build outputs. Use
[**Orchestration Maintainer**](./.github/agents/orchestration-maintainer.agent.md)
instead for changes to this parent repository's scripts, skills, or agents.

## Enable Rust code navigation

`/create-workspace` creates `patina.code-workspace` in the repository root
when you create your first development workspace, then adds each new workspace
to the same file. The file is local and Git-ignored.

For the best experience, install the recommended **rust-analyzer** extension
and open `patina.code-workspace` using **File > Open Workspace from File...**
instead of opening just the parent folder. The file keeps the parent repository
as its first root, so Copilot agents and skills keep working. Each development
workspace is an additional root, so rust-analyzer can discover its `patina`,
`patina-components`, and `patina-dxe-core-qemu` Cargo projects in the same window.
Cargo still uses each repository's pinned toolchain and its development
workspace's local `.cargo/config.toml` patches.

To stop indexing a workspace you aren't using, remove its entry (or use
**Remove Folder from Workspace**).

## Inspect, test, and prepare a commit

The [VS Code workspace settings](./.vscode/settings.json) enable automatic Git
repository detection and scan two levels deep, so you can view diffs for the
nested clones in the same window. If a clone does not appear in **Source
Control**, run **Developer: Reload Window** to rescan.

Workspace creation ensures the known `patina-qemu` submodule paths are included
in `git.ignoredRepositories` in the local `patina.code-workspace` settings.
These paths are relative to each workspace root, so submodules are hidden from
Source Control in all registered workspaces while the parent `patina-qemu`
repository remains visible. New direct submodules are added from the cloned
repository. This does not change Git's command-line behavior. If upstream adds
nested submodules, update the maintained recursive path inventory in
`scripts/workspace_vscode.py`.

| What you want to do | Example in Copilot Chat |
| --- | --- |
| Check branches, local changes, Cargo configuration, and readiness without changing anything | [`/inspect-workspace ws-sdk`](./.github/skills/inspect-workspace/SKILL.md) |
| Request integrated validation for one platform, or use `both` for Q35 followed by ArmVirt | [`/test-workspace ws-armvirt ArmVirt`](./.github/skills/test-workspace/SKILL.md) |
| Run pre-commit checks and draft a commit message | [`/prepare-commit` with the workspace named in the prompt](./.github/skills/prepare-commit/SKILL.md), e.g. `/prepare-commit for ws-sdk in patina` |

Review and commit changes yourself in the repository that owns them. For the
shared conventions, see the [workspace instructions](./.github/copilot-instructions.md).
