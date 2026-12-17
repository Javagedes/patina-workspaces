---
name: prepare-commit
description: Run pre-commit checks for affected Patina repositories and prepare a commit message.
argument-hint: "[optional repository or crate]"
disable-model-invocation: true
---

# Prepare Commit

Prepare completed changes for the user to commit. Run the required checks in every affected Rust repository and draft a commit message.

## Inputs

- Optional repository or crate to narrow the scope.
- If omitted, determine the affected repositories from the current changes.

## Rules

- Never create a commit.
- Never push changes.
- Never discard or overwrite user changes.
- Do not add Copilot attribution or co-author trailers.
- Do not include unrelated changes in the proposed commit message.
- Do not claim checks passed unless they were actually executed.

## Procedure

### 1. Inspect changes

1. Identify the workspace containing the changes.
2. Inspect `git status -sb` in each affected repository.
3. Inspect the diff, including staged and unstaged changes.
4. Identify the intended scope of the commit.
5. Determine which Rust repositories are affected.

If the intended commit scope is unclear, ask the user before proceeding.

Do not stage, unstage, or modify files as part of this skill.

### 2. Run required checks

Run the following checks from each affected Rust repository's root, in order:

1. `cargo make coverage`
2. `cargo make fmt`
3. `cargo make clippy`
4. `cargo make cspell`
5. `cargo make test-mdbook` if that repository's mdBook was changed.

For changes in `patina` or `patina-components`, also run focused crate tests when applicable:

```bash
cargo make test -p <crate>
cargo make coverage -p <crate>
```

Inspect coverage of changed code and add practical tests for uncovered behavior when appropriate.

Resolve failures where possible. If a failure cannot be resolved without unrelated changes or a broader design decision, report it as a blocker.

Do not skip remaining checks silently. Report which checks ran, which failed, and which were not run.

### 3. Review the proposed commit scope

Before drafting the message:

- Confirm the diff contains only changes relevant to the intended commit.
- Identify unrelated modifications and report them separately.
- Check that generated files and local setup state are not accidentally included.
- In particular, do not include local Cargo.lock setup changes resulting from workspace dependency initialization with feature work.

Do not modify the Git index.

### 4. Draft the commit message

Use the following title format:

`<crate>: <identifier>: <high-level summary>`

If the identifier adds no useful context, omit it and its colon:

`<crate>: <high-level summary>`

Leave a blank line after the title, followed by a concise explanation of what changed and why.

Provide the complete message in a plain-text code block so the user can copy it.

Do not include an assistant signature, attribution, or co-author trailer.

### 5. Report results

Summarize:

- Affected repositories.
- Intended commit scope.
- Checks executed and their results.
- Any unresolved failures or blockers.
- Any unrelated changes that should remain outside the commit.
- The proposed commit message.

The user performs the commit manually.
