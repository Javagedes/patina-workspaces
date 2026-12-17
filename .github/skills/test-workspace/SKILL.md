---
name: test-workspace
description: Run Rust checks, build Patina DXE firmware, and verify it in QEMU.
argument-hint: "<workspace name> [Q35|ArmVirt|both] [optional crate or test scope]"
disable-model-invocation: true
---

# Test Workspace

Run the appropriate Rust checks and, when requested by the task scope, build and verify the integrated Patina firmware in QEMU.

## Inputs

- Workspace name: the direct child directory of the parent `patina-workspace` repository.
- Platform: `Q35`, `ArmVirt`, or `both`.
- Optional scope: a specific repository, crate, or focused test target.

If the platform is omitted and an integrated firmware build is needed, ask the user which platform to test.

If the user requests both platforms, complete the full testing sequence for one platform before starting the other.

## Rules

- Run from the parent `patina-workspace` repository. Do not ask the user to open the nested workspace separately.
- Resolve the workspace as a direct child of the parent repository.
- Detect the operating system and available shell. Use native commands and syntax for that environment.
- Support Windows PowerShell and Linux/WSL Bash.
- Prefer Python for cross-platform filesystem operations when shell-specific behavior is unnecessary.
- Operate only on the selected workspace and its build outputs.
- Check `git status -sb` in each affected repository before testing.
- Do not discard, overwrite, or clean user changes.
- Use only this workspace's paths, build outputs, and QEMU processes.
- Run one platform at a time within a workspace.
- Stop after a failed command. Never flash or boot an old image after a failed build.
- Do not report success based only on a successful compile.

## Procedure

### 1. Inspect the workspace

1. Resolve the selected workspace directory.
2. Confirm the expected repositories exist:
   - `patina`
   - `patina-components`
   - `patina-dxe-core-qemu`
   - `patina-qemu`
3. Run `git status -sb` in each affected repository.
4. Identify which repositories and crates are affected by the changes.
5. Preserve existing working-tree changes.

### 2. Run Rust tests and quality checks

Run the following checks from each affected Rust repository's root. Focused checks during development do not replace these full runs before committing.

Run in this order:

1. Coverage:

   ```bash
   cargo make coverage
   ```

   Inspect coverage of the changed code. Add practical tests for uncovered behavior and rerun coverage if tests are added.

2. Formatting:

   ```bash
   cargo make fmt
   ```

3. Clippy:

   ```bash
   cargo make clippy
   ```

4. Spelling:

   ```bash
   cargo make cspell
   ```

5. If the repository's mdBook was changed:

   ```bash
   cargo make test-mdbook
   ```

Resolve failures before committing, or report blockers.

#### Focused crate tests

For changes in `patina` or `patina-components`:

- Add or update focused tests for normal behavior, meaningful edge cases, and error paths.
- For bug fixes, include a regression test when practical.
- Put `#[cfg_attr(coverage, coverage(off))]` immediately after `#[cfg(test)]` on every `mod tests` so coverage measures production code rather than tests.
- From the affected repository, run:

  ```bash
  cargo make test -p <crate>
  cargo make coverage -p <crate>
  ```

- Prefer existing test helpers.
- Do not refactor unrelated code, complicate production APIs, add test-only hooks, or build elaborate mocks just to raise the coverage percentage.
- If a remaining case would require those trade-offs, report the gap and reasoning.

Aim for the highest practical coverage of changed behavior. 90% is an example, not a minimum or stopping point.

### 3. Select the integrated firmware platform

| Platform | Package | Cargo task | Rust target | Architecture |
|---|---|---|---|---|
| Q35 | `QemuQ35Pkg` | `q35` | `x86_64-unknown-uefi` | `x64` |
| ArmVirt | `QemuArmVirtPkg` | `armvirt` | `aarch64-unknown-uefi` | `aarch64` |

Use the selected platform consistently for the Rust build, Stuart firmware build, and flash.

If testing both platforms, complete the entire build and verification sequence for Q35 before starting ArmVirt.

### 4. Verify local Rust dependency wiring

Before building the integrated DXE image, verify that local Patina dependencies resolve to this workspace.

Run from `patina-dxe-core-qemu`:

For Q35:

```bash
cargo tree --locked --target x86_64-unknown-uefi --features "x64,build_debugger" -e normal,build --prefix none
```

For ArmVirt:

```bash
cargo tree --locked --target aarch64-unknown-uefi --features "aarch64,build_debugger" -e normal,build --prefix none
```

Expect paths under this workspace for all available Patina crates (14 per standard build, 15 with samples at setup). `patina_paging` and x64's `patina_mtrr` are external.

If `--locked` fails, the DXE tree still selects registry versions, or a DXE patch is unused, check compatibility and refresh only the affected packages. See `initialize-workspace` for the documented package update command.

### 5. Build the Rust DXE and firmware

Build the Rust DXE first, from `patina-dxe-core-qemu`:

```bash
cargo make <cargo-task>
```

The expected EFI output is:

```text
target/<rust-target>/debug/qemu_<task>_dxe_core.efi
```

Confirm that the expected EFI file exists before proceeding.

Then build the firmware from `patina-qemu`, passing the absolute path to the locally built EFI:

```bash
stuart_build -c <platform-build-file> "BLD_*_DXE_CORE_BINARY_OVERRIDE=<absolute-efi-path>"
```

**Always pass the override to firmware builds.** Without it, the platform FDF defaults to a downloaded DXE rather than the local Rust build.

- Rebuild both stages after Rust edits.
- Firmware-only edits require only the Stuart build, using the same override.
- For incremental cache rename errors on Windows, set `CARGO_INCREMENTAL=0` before the Rust build.

For release builds:

- Use `cargo make <cargo-task>-release`.
- Use the release EFI directory.
- Set `TARGET=RELEASE` for both Stuart build and flash.

### 6. Verify the local EFI is embedded in the firmware

From `patina-qemu`, inspect the generated DXE firmware volume and verify that it contains the exact bytes of the local EFI.

Use a cross-platform Python check rather than shell-specific binary utilities:

```python
from pathlib import Path
import sys

firmware_volume = Path(sys.argv[1]).read_bytes()
efi_image = Path(sys.argv[2]).read_bytes()

offset = firmware_volume.find(efi_image)
if offset < 0:
    raise SystemExit("Local DXE not found in firmware volume")

print(f"EFI offset: {offset}")
```

Run it with the selected firmware volume and EFI paths. Stop if the local EFI is not present.

### 7. Boot and verify QEMU

Run the headless QEMU shell smoke test from `patina-qemu`:

```bash
stuart_build -c <platform-build-file> --flashonly QEMU_HEADLESS=TRUE SHUTDOWN_AFTER_RUN=TRUE
```

Check the Stuart command's exit status immediately. Stop on failure.

Inspect the current run's log for:

- Shell image loading.
- `ResetType Shutdown`.
- `PROGRESS - Success`.

Check for shell execution and a successful exit, not just a successful compile.

#### Direct shell execution proof

For direct proof of shell command execution:

1. Create a one-line ASCII file at `Build/check-shell.nsh` containing:

   ```text
   ver > shellver.txt
   ```

2. Add `STARTUP_NSH=Build/check-shell.nsh` to the flash command.

3. Confirm the current run logged a write to `shellver.txt`.

4. Extract the guest result using the platform's `FileExtract.exe` utility:

   ```text
   Platforms/<package>/Binaries/mu-disc-utils-bin_extdep/FileExtract.exe
   ```

5. Read the extracted `shellver.txt` and confirm the expected shell version.

The documented standard DEBUG builds reported `UEFI Interactive Shell v2.2` and `UEFI v2.70` at setup.

### 8. Additional build and boot guidance

- Add `--FlashRom` to the firmware build command to build and launch QEMU in one step.
- `stuart_build -c <platform-build-file> --flashonly` launches the existing image interactively without rebuilding. It cannot pick up a new EFI.
- Use `reset -s` in the interactive shell to exit.
- Do not leave QEMU running.
- Avoid shared debug ports; select unique ports per workspace when debugging.

#### Samples

Samples are opt-in. Use:

```bash
cargo make <cargo-task> -- --features samples
```

Only enable samples when testing sample work.

Both sample-enabled builds accepted shell commands, but neither mapped the virtual FAT drive, so `startup.nsh` and automatic shutdown did not work. Q35 also showed a blank display.

The MediaWatcher sample manages every Block I/O controller. Rebuild both stages without `samples` for normal shell, filesystem, or OS testing.

### 9. Report results

Summarize:

- Operating system and shell.
- Repositories and crates tested.
- Rust tests, coverage, formatting, Clippy, spelling, and mdBook results as applicable.
- Selected platform(s) and build configuration.
- Whether the local DXE was verified inside each firmware volume.
- Whether QEMU booted and the shell smoke test succeeded for each platform.
- Any failures, coverage gaps, or blockers.

Report Q35 and ArmVirt results independently.

Do not report an integrated test as successful unless the local DXE was verified in the firmware volume and the QEMU shell verification completed successfully for that platform.
