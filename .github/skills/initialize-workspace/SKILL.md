---
name: initialize-workspace
description: Initialize a Patina development workspace for both Q35 and ArmVirt development.
argument-hint: "<workspace name>"
disable-model-invocation: true
---

# Initialize a Patina workspace

Initialize an existing Patina development workspace for firmware development.

Initialization always covers both Q35 and ArmVirt. Complete the entire initialization sequence for Q35 before starting ArmVirt.

This skill prepares the development environment and verifies dependency resolution. It does not build firmware, flash images, or launch QEMU.

## Arguments

Accept one required argument:

- `<workspace name>`: Name of the development workspace under the `patina-workspace` repository.

Do not accept arbitrary filesystem paths.

## 1. Validate workspace structure

Verify that the requested workspace exists and contains these four repositories:

- `patina`
- `patina-components`
- `patina-dxe-core-qemu`
- `patina-qemu`

Verify that each repository is a Git working tree.

Run `git status -sb` in each repository and report existing modifications.

Do not discard, overwrite, or modify existing user changes.

### Check out the workspace branch

Run `git remote` in each of the four clones (not their submodules).
If `origin` is the only remote in all four, use `personal/<workspace-name>`.
If all four have the same single additional remote, use
`personal/<remote-name>/<workspace-name>` (for example,
`personal/java/ws-sdk`, or `personal/personal/ws-sdk` for a remote named
`personal`). If the remote lists do not make the choice clear, ask the user
which name to use before changing any branches.

Check the chosen name with `git check-ref-format --branch "<branch>"` and
confirm no clone that needs to switch has staged, unstaged, or untracked
changes before switching any clone. If a switch would affect a dirty clone,
report it and stop. Leave clones already on the target branch as they are.

In each remaining clone, check for the exact local ref with
`git show-ref --verify --quiet "refs/heads/<branch>"`. If it exists, switch
to it without resetting it:

```bash
git switch --no-guess --no-overwrite-ignore "<branch>"
```

If the local branch does not exist, create it from the clone's current `HEAD`:

```bash
git switch --no-overwrite-ignore --no-track -c "<branch>"
```

Do not fetch, push, set upstream tracking, or force a switch. If a Git
command fails, report the affected clone and any switches already completed,
then stop before continuing setup.

## 2. Validate Cargo configuration

Before running Cargo commands, validate the workspace-level configuration:

```text
<workspace>/.cargo/config.toml
```

From the `patina-workspace` repository root, run:

```bash
python scripts/workspace-config.py validate "<workspace-name>"
```

This shared helper independently discovers local packages and dependencies, then verifies:

- All required local package patches exist.
- Patch paths resolve to the correct package manifests.
- Package names match their patch keys.
- No paths escape the selected development workspace.
- No unexpected or broken patches exist.

If validation fails:

- Report the specific errors.
- Do not regenerate or overwrite the configuration.
- Stop initialization until the configuration is corrected.

Do not duplicate package-discovery or patch-validation logic in this skill.

## 3. Verify Rust toolchain

Inspect:

```text
patina-dxe-core-qemu/rust-toolchain.toml
```

Use the pinned toolchain defined by that file.

Verify that the toolchain is installed and that the required targets are available:

- `x86_64-unknown-uefi`
- `aarch64-unknown-uefi`

Do not silently substitute a different toolchain version.

## 4. Verify Cargo dependency resolution

Run the dependency tree checks from the appropriate repository working directory so Cargo discovers the workspace-level configuration.

For Q35:

```bash
cargo tree --locked --target x86_64-unknown-uefi --features "x64,build_debugger" -e normal,build --prefix none
```

For ArmVirt:

```bash
cargo tree --locked --target aarch64-unknown-uefi --features "aarch64,build_debugger" -e normal,build --prefix none
```

Verify that local Patina dependencies resolve to the intended repositories.

If the lockfile is stale and prevents dependency resolution, inspect the failure before updating it.

The following command may be used to update the local DXE lockfile when necessary:

```bash
cargo update -p patina -p patina_adv_logger -p patina_debugger -p patina_dxe_core -p patina_ffs_extractors -p patina_mm -p patina_performance -p patina_samples -p patina_smbios -p patina_stacktrace -p patina_test
```

Treat resulting lockfile changes as local development setup changes, not as an intentional dependency release update.

Report any lockfile modifications.

## 5. Initialize Python environment

From `patina-qemu`, create a virtual environment if one does not already exist:

```bash
python -m venv .venv
```

Activate it.

PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Bash:

```bash
source .venv/bin/activate
```

Install the required Python dependencies:

```bash
python -m pip install -r pip-requirements.txt
```

Do not recreate an existing virtual environment without a specific reason.

## 6. Verify platform build tools

Both platforms use the `CLANGPDB` toolchain.

Verify that the required LLVM and Clang tools are available. LLVM 21 or newer is recommended.

Verify that Stuart is available in the Python environment.

Do not assume that tool availability implies integrated Stuart or QEMU support on the current operating system.

Distinguish missing dependencies from platform-specific limitations. Do not attempt unsupported workflows.

## 7. Initialize Q35

From `patina-qemu`, run:

```bash
stuart_setup -c Platforms/QemuQ35Pkg/PlatformBuild.py
stuart_update -c Platforms/QemuQ35Pkg/PlatformBuild.py
```

Report setup and update results independently.

Do not proceed to ArmVirt until the Q35 initialization sequence has completed.

## 8. Initialize ArmVirt

From `patina-qemu`, run:

```bash
stuart_setup -c Platforms/QemuArmVirtPkg/PlatformBuild.py
stuart_update -c Platforms/QemuArmVirtPkg/PlatformBuild.py
```

Report setup and update results independently.

## 9. Completion criteria

Initialization is successful only when:

- All four repositories are present and on the workspace branch.
- Workspace-level Cargo configuration is valid.
- Local dependency patches resolve correctly.
- Both Rust targets and the pinned toolchain are available.
- Cargo dependency resolution succeeds for both platforms.
- The Python environment and required dependencies are available.
- Q35 Stuart setup and update succeed.
- ArmVirt Stuart setup and update succeed.

Do not claim successful initialization if either platform fails.

## Output

Provide a summary containing:

1. Workspace name and location.
2. Workspace branch name, which clones created or switched to it, and any existing changes.
3. Cargo configuration validation and patch count.
4. Rust toolchain and target availability.
5. Cargo dependency resolution results for both platforms.
6. Python environment status.
7. LLVM, Clang, and Stuart availability.
8. Q35 initialization results.
9. ArmVirt initialization results.
10. Overall initialization status and any outstanding issues.

Do not build firmware, flash images, or launch QEMU as part of initialization.