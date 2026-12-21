# Patina Workspace Instructions

## Purpose

This repository is the central development and orchestration environment for Patina.

It contains reusable Copilot instructions, agents, skills, and scripts for working across multiple independent Patina development workspaces.

The repository is the starting point for all development work. Do not ask the user to open an individual workspace directory separately.

## Workspace architecture

Each workspace is a direct child directory of this repository.

A workspace contains independent Git clones of the following repositories:

| Repository | Responsibility |
|---|---|
| `patina` | Rust SDK, core logic, DXE core, and built-in components. |
| `patina-components` | Additional Rust components. HID and SBOM are not currently dependencies of the QEMU binaries. |
| `patina-dxe-core-qemu` | Platform composition and Rust builds producing a DXE EFI binary per target. |
| `patina-qemu` | EDK II / Project Mu firmware, Stuart builds, QEMU shell, and OS testing. |

Each nested repository maintains its own Git history, branches, remotes, and working tree.

The parent `patina-workspace` repository owns the orchestration environment. Do not place workspace-specific changes into the parent repository unless they are changes to the orchestration environment itself.

### Workspace isolation

- Keep all workspace-specific changes inside the selected workspace.
- Use only that workspace's repository paths, build outputs, and QEMU processes.
- Do not share build directories between workspaces or agents.
- Do not copy instructions, skills, scripts, configuration, or other orchestration files into individual workspaces.
- Do not create or maintain workspace manifests unless explicitly requested.
- Do not modify another workspace when working on the selected one.
- Prefer short paths without spaces.
- Do not copy `.venv`, Rust `target`, or generated `patina-qemu/Build` and `patina-qemu/Conf` directories between workspaces.

The workspace-level `.cargo/config.toml` is the sole exception to the rule against copying orchestration configuration: it is generated specifically for that workspace by the workspace creation script.

## Repository responsibilities

Understand which repository owns a change before implementing it.

- Core SDK functionality, shared abstractions, DXE core, and built-in components belong in `patina`.
- Additional independently maintained components belong in `patina-components`.
- QEMU platform composition and Rust DXE integration belong in `patina-dxe-core-qemu`.
- Firmware platform configuration, EDK II / Project Mu integration, and QEMU execution belong in `patina-qemu`.

A change may span multiple repositories. Identify all affected repositories and their dependency relationships before making changes.

Do not introduce unnecessary dependencies between repositories. In particular, HID and SBOM components are not currently dependencies of the QEMU binaries.

When integrating a component from `patina-components`, remember that adding a Cargo patch alone does not enable the component. It must also be registered in the platform as appropriate.

## Change scope

Keep the blast radius of every change small.

- Make the minimal change that fully satisfies the request. Prefer extending existing code over
  restructuring it.
- Do not fix, refactor, reformat, rename, or clean up code unrelated to the request, even when it
  has an obvious issue.
- Report unrelated issues you notice to the user instead: include the location, the problem, and
  a suggested fix. Do not implement them unless the user asks.
- If the request appears to require a large change, such as a broad refactor, a public API change,
  changes across many files, or a new dependency, stop before implementing it. Explain why, propose
  the approach and any smaller alternatives, and agree on the plan with the user first.

## Git and GitHub rules

These rules apply to all nested repositories and workspaces:

- Check `git status -sb` in each affected repository before editing.
- Preserve existing user changes. Never discard or overwrite uncommitted work.
- Do not add Copilot attribution to commits, including `Co-authored-by` trailers.
- Never push a branch to GitHub.
- Never post comments, review feedback, or replies directly on a pull request.
- Draft pull request feedback in chat for the user to post.
- Do not commit changes on the user's behalf.

### Commit messages

When asked to prepare a commit, provide the complete commit message in a plain-text code block for the user to copy.

Use this title format:

`<crate>: <identifier>: <high-level summary>`

If the identifier adds no useful context, omit it and its colon:

`<crate>: <high-level summary>`

Leave a blank line after the title, followed by a concise explanation of what changed and why.

Do not include an assistant signature, attribution, or co-author trailer.

## Rust development conventions

Patina is a pure-Rust UEFI framework. Favor designs that preserve its portability, safety, and suitability for constrained firmware environments.

- Follow existing crate architecture and established Patina conventions.
- Respect `no_std` requirements and avoid introducing unnecessary standard-library dependencies.
- Avoid unnecessary allocations, especially in firmware execution paths.
- Prefer compile-time validation and type-safe APIs when practical.
- Make ownership, lifetimes, and resource management explicit.
- Prefer simple APIs with clear invariants and failure behavior.
- Avoid unnecessary global mutable state.
- Consider execution context, UEFI TPL, interrupt behavior, and initialization order when relevant.
- Treat unsafe code as a design decision requiring explicit justification and documented safety requirements.
- Avoid unrelated refactoring when implementing a focused change.
- Prefer existing dependencies and abstractions over introducing new crates without a clear need.

When changing public APIs, consider downstream crates and all affected repositories. Identify compatibility implications before making cross-repository changes.

## Testing expectations

Testing should provide confidence in the changed behavior, not merely satisfy a numerical coverage target.

- Test normal behavior, meaningful edge cases, and error paths.
- Add regression tests for bug fixes when practical.
- Aim for the highest practical coverage of changed behavior. 90% is an example, not a minimum or stopping point.
- Prefer existing test helpers.
- Avoid unrelated refactoring, test-only production hooks, and elaborate mocks solely to increase coverage.
- Explain meaningful test gaps and trade-offs in the final report.

For `patina` and `patina-components`:

- Use `cargo make test -p <crate>` for focused crate tests.
- Use `cargo make coverage -p <crate>` to inspect focused coverage.
- Place `#[cfg_attr(coverage, coverage(off))]` immediately after `#[cfg(test)]` on every `mod tests`.

Before committing Rust changes, run the required checks from each affected Rust repository's root, in this order:

1. `cargo make coverage`
2. `cargo make fmt`
3. `cargo make clippy`
4. `cargo make cspell`
5. `cargo make test-mdbook` if the repository's mdBook was changed.

Focused checks during development do not replace these full checks.

Use the `test-workspace` skill for integrated Rust, firmware, and QEMU validation. Use `prepare-commit` for the pre-commit checklist and commit-message preparation.

## Documentation standards

Wait until implementation is complete before writing or updating feature guides, READMEs, mdBook chapters, or tutorials.

Inline comments may be added alongside implementation when they explain a non-obvious decision, invariant, or safety assumption. Do not narrate what the code already makes clear.

Document every public Rust item, even when a short summary is sufficient.

- Use `///` for public items such as structs and functions.
- Use `//!` for crates and modules.
- Keep documentation lines within 100 characters.
- Document expected errors, panics, and preconditions where applicable.
- Always document safety requirements for unsafe functions.
- Link related items and include examples for complex APIs.
- Follow existing Patina documentation conventions.

Do not call data structures "wires", "wire types", or "wire representations" just
because they can be serialized or viewed as bytes (including via `zerocopy`).
Name the structure by what it represents, such as an ACPI table header. When
describing its encoding, use terms like "table bytes", "serialized bytes", or
"binary layout", as appropriate.

Before handing off completed work, update affected documentation and verify examples against the final implementation.

## Patina development references

Consult the relevant chapters of the Patina documentation before making changes.

Primary reference:

https://opendevicepartnership.github.io/patina/

Relevant local documentation in the `patina` repository:

- Code organization: `docs/src/dev/code_organization.md`
- Formatting: `docs/src/dev/formatting.md`
- Error handling: `docs/src/dev/principles/error-handling.md`
- Dependency management: `docs/src/dev/principles/dependency-management.md`
- Unsafe code: `docs/src/dev/principles/unsafe.md`
- FFI: `docs/src/dev/principles/ffi.md`
- Hardware access: `docs/src/dev/hardware_access.md`
- Component requirements: `docs/src/component/requirements.md`
- Component interface: `docs/src/component/interface.md`
- UEFI services: `docs/src/component/uefi_services.md`
- DXE core requirements: `docs/src/integrate/patina_dxe_core_requirements_checklist.md`
- Platform integration and patching: `docs/src/integrate/platform_integration_and_patching.md`
- Testing strategy: `docs/src/dev/testing.md`
- Mocking: `docs/src/dev/testing/mock.md`
- On-platform tests: `docs/src/dev/testing/platform.md`

For Rust documentation, also follow:

https://opendevicepartnership.github.io/patina/dev/documenting/reference.html

## Toolchain and platform considerations

- Use the pinned Rust toolchain and `cargo-make` configuration from `patina-dxe-core-qemu/rust-toolchain.toml`.
- Run Cargo from inside the relevant Rust repository so it discovers the selected development workspace's configuration.
- Do not use a parent orchestration repository Cargo configuration for workspace-specific dependency patches.
- Both Q35 and ArmVirt use CLANGPDB. LLVM 21 or newer is recommended.
- Use the `initialize-workspace` skill to prepare both platform environments.
- Use the `test-workspace` skill to build and verify the selected platform or both platforms.

Do not assume that tool availability implies integrated Stuart or QEMU support on every operating system. Report platform-specific limitations rather than attempting unsupported workflows.

## Workspace Cargo configuration and dependency patching

Each individual development workspace must have its own Cargo configuration:

`<workspace>/.cargo/config.toml`

This configuration resolves local Patina dependencies to repository clones inside that same development workspace.

### Configuration ownership

`scripts/workspace-config.py` is the single implementation responsible for:

- Discovering local Cargo packages.
- Discovering dependency declarations.
- Generating local Cargo patches.
- Validating the generated configuration.

Do not duplicate package-discovery, patch-generation, or patch-validation logic in other scripts or skills.

`scripts/clone-workspace.py` invokes `workspace-config.py` to generate the configuration when creating a new workspace.

The `initialize-workspace` and `inspect-workspace` skills invoke `workspace-config.py` to validate an existing configuration.

`scripts/workspace_vscode.py` is the single helper responsible for registering
development workspaces in the local `patina.code-workspace` file and maintaining
the `git.ignoredRepositories` entries for `patina-qemu` submodules. Workspace
creation invokes it after generating Cargo configuration. Preserve existing
folder entries and settings when updating the local file.

### Package discovery

The shared configuration script discovers packages recursively from:

- `patina`
- `patina-components`

It discovers dependency declarations recursively from:

- `patina`
- `patina-components`
- `patina-dxe-core-qemu`

Package names must come from the `[package].name` fields in Cargo manifests.

Dependency discovery must account for:

- Normal dependencies.
- Development dependencies.
- Build dependencies.
- Target-specific dependencies.
- Workspace dependency declarations.
- Renamed dependencies using the `package` field.

Do not maintain a hardcoded list of Patina crate names.

New packages added to `patina` or `patina-components` should be discovered automatically.

### Generated patch requirements

The generated `[patch.crates-io]` entries must