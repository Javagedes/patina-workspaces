#!/usr/bin/env python3
"""Generate and validate workspace-local Cargo dependency patches."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tomllib
from pathlib import Path
from typing import Any

PATCH_REPOSITORIES = (
    "patina",
    "patina-components",
)

DEPENDENCY_REPOSITORIES = (
    "patina",
    "patina-components",
    "patina-dxe-core-qemu",
)

DEPENDENCY_TABLE_NAMES = {
    "dependencies",
    "dev-dependencies",
    "build-dependencies",
}


class WorkspaceConfigError(Exception):
    """Raised when workspace Cargo configuration cannot be processed."""


def repository_root() -> Path:
    return Path(__file__).resolve().parents[1]


def resolve_workspace(value: str) -> Path:
    """Resolve a workspace path and ensure it is a direct child of the repo."""

    root = repository_root().resolve()
    supplied = Path(value)

    if supplied.is_absolute():
        workspace = supplied.resolve()
    else:
        workspace = (root / supplied).resolve()

    if workspace == root or workspace.parent != root:
        raise WorkspaceConfigError(
            f"Workspace must be a direct child of {root}: {value}"
        )

    if not workspace.is_dir():
        raise WorkspaceConfigError(f"Workspace does not exist: {workspace}")

    return workspace


def require_repositories(workspace: Path, repositories: tuple[str, ...]) -> None:
    missing = [
        name for name in repositories
        if not (workspace / name).is_dir()
    ]

    if missing:
        raise WorkspaceConfigError(
            "Workspace is missing required repositories: "
            + ", ".join(missing)
        )


def cargo_manifests(repository: Path) -> list[Path]:
    """Find Cargo manifests while excluding generated and Git directories."""

    excluded = {".git", "target"}

    manifests = []

    for manifest in repository.rglob("Cargo.toml"):
        if any(part in excluded for part in manifest.relative_to(repository).parts):
            continue

        if manifest.is_file():
            manifests.append(manifest)

    return sorted(manifests)


def read_manifest(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as file:
            return tomllib.load(file)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise WorkspaceConfigError(
            f"Unable to read Cargo manifest {path}: {error}"
        ) from error


def discover_local_packages(workspace: Path) -> dict[str, Path]:
    """Return package names and their manifest directories."""

    packages: dict[str, Path] = {}

    for repository_name in PATCH_REPOSITORIES:
        repository = workspace / repository_name

        if not repository.is_dir():
            raise WorkspaceConfigError(
                f"Missing repository: {repository}"
            )

        for manifest_path in cargo_manifests(repository):
            manifest = read_manifest(manifest_path)
            package = manifest.get("package")

            if not isinstance(package, dict):
                continue

            package_name = package.get("name")

            if not isinstance(package_name, str) or not package_name:
                raise WorkspaceConfigError(
                    f"Missing or invalid [package].name in {manifest_path}"
                )

            package_directory = manifest_path.parent.resolve()

            if package_name in packages:
                raise WorkspaceConfigError(
                    f"Duplicate Cargo package name '{package_name}': "
                    f"{packages[package_name]} and {package_directory}"
                )

            packages[package_name] = package_directory

    return packages


def find_workspace_dependency_manifest(
    manifest_path: Path,
    repository_root: Path,
) -> Path | None:
    """Find the Cargo workspace root manifest for a package."""

    manifest = read_manifest(manifest_path)
    package = manifest.get("package")

    if isinstance(package, dict) and "workspace" in package:
        workspace_path = package["workspace"]

        if not isinstance(workspace_path, str) or not workspace_path:
            raise WorkspaceConfigError(
                f"Invalid [package].workspace in {manifest_path}"
            )

        workspace_manifest_path = (
            manifest_path.parent / workspace_path / "Cargo.toml"
        ).resolve()

        if not workspace_manifest_path.is_file():
            raise WorkspaceConfigError(
                f"Workspace manifest does not exist: {workspace_manifest_path}"
            )

        workspace_manifest = read_manifest(workspace_manifest_path)

        if not isinstance(workspace_manifest.get("workspace"), dict):
            raise WorkspaceConfigError(
                f"Missing [workspace] in {workspace_manifest_path}"
            )

        return workspace_manifest_path

    current = manifest_path.parent.resolve()
    repository_root = repository_root.resolve()

    while current == repository_root or repository_root in current.parents:
        candidate = current / "Cargo.toml"

        if candidate.is_file():
            manifest = read_manifest(candidate)

            if isinstance(manifest.get("workspace"), dict):
                return candidate

        if current == repository_root:
            break

        current = current.parent

    return None


def resolve_dependency_spec(
    alias: str,
    specification: Any,
    manifest_path: Path,
    repository_root: Path,
) -> tuple[str, bool] | None:
    """
    Return (actual package name, should patch).

    Dependencies using an explicit path, Git source, or alternate registry
    do not need a crates.io patch.
    """

    if isinstance(specification, str):
        return alias, True

    if not isinstance(specification, dict):
        raise WorkspaceConfigError(
            f"Invalid dependency declaration '{alias}' in {manifest_path}"
        )

    if specification.get("workspace") is True:
        workspace_manifest_path = find_workspace_dependency_manifest(
            manifest_path,
            repository_root,
        )

        if workspace_manifest_path is None:
            raise WorkspaceConfigError(
                f"Dependency '{alias}' in {manifest_path} uses "
                "workspace = true, but no workspace root was found"
            )

        workspace_manifest = read_manifest(workspace_manifest_path)
        workspace_section = workspace_manifest.get("workspace", {})
        workspace_dependencies = workspace_section.get("dependencies", {})

        if not isinstance(workspace_dependencies, dict):
            raise WorkspaceConfigError(
                f"Invalid [workspace.dependencies] in "
                f"{workspace_manifest_path}"
            )

        if alias not in workspace_dependencies:
            raise WorkspaceConfigError(
                f"Dependency '{alias}' in {manifest_path} is not declared "
                f"in [workspace.dependencies] at {workspace_manifest_path}"
            )

        specification = workspace_dependencies[alias]

        if isinstance(specification, str):
            return alias, True

        if not isinstance(specification, dict):
            raise WorkspaceConfigError(
                f"Invalid workspace dependency '{alias}' in "
                f"{workspace_manifest_path}"
            )

    package_name = specification.get("package", alias)

    if not isinstance(package_name, str) or not package_name:
        raise WorkspaceConfigError(
            f"Invalid package name for dependency '{alias}' in {manifest_path}"
        )

    if (
        "path" in specification
        or "git" in specification
        or "registry-index" in specification
        or (
            "registry" in specification
            and specification["registry"] != "crates-io"
        )
    ):
        return package_name, False

    return package_name, True


def dependency_tables(manifest: Any):
    """Yield package and target dependency tables from a Cargo manifest."""

    if not isinstance(manifest, dict):
        return

    for name in DEPENDENCY_TABLE_NAMES:
        child = manifest.get(name)
        if isinstance(child, dict):
            yield child

    targets = manifest.get("target")
    if isinstance(targets, dict):
        for target in targets.values():
            if not isinstance(target, dict):
                continue

            for name in DEPENDENCY_TABLE_NAMES:
                child = target.get(name)
                if isinstance(child, dict):
                    yield child

def discover_crates_io_dependencies(workspace: Path) -> set[str]:
    """Find crates.io dependencies referenced by the relevant repositories."""

    dependencies: set[str] = set()

    for repository_name in DEPENDENCY_REPOSITORIES:
        repository = workspace / repository_name

        if not repository.is_dir():
            raise WorkspaceConfigError(
                f"Missing repository: {repository}"
            )

        for manifest_path in cargo_manifests(repository):
            manifest = read_manifest(manifest_path)

            for table in dependency_tables(manifest):
                for alias, specification in table.items():
                    result = resolve_dependency_spec(
                        alias,
                        specification,
                        manifest_path,
                        repository,
                    )

                    if result is None:
                        continue

                    package_name, should_patch = result

                    if should_patch:
                        dependencies.add(package_name)

    return dependencies


def discover_workspace_state(
    workspace: Path,
) -> tuple[dict[str, Path], set[str], dict[str, Path]]:
    """Discover local packages, dependencies, and expected patches."""

    packages = discover_local_packages(workspace)
    dependencies = discover_crates_io_dependencies(workspace)

    patches = {
        name: packages[name]
        for name in sorted(packages.keys() & dependencies)
    }

    return packages, dependencies, patches


def expected_patches(workspace: Path) -> dict[str, Path]:
    """Return local packages that are also crates.io dependencies."""

    _, _, patches = discover_workspace_state(workspace)
    return patches



def toml_string(value: str) -> str:
    """Encode a string as a TOML-compatible basic string."""

    return json.dumps(value, ensure_ascii=False)



def generate(workspace: Path) -> int:
    """Generate .cargo/config.toml without overwriting an existing file."""

    require_repositories(workspace, DEPENDENCY_REPOSITORIES)

    config_directory = workspace / ".cargo"
    config_path = config_directory / "config.toml"

    if config_path.exists():
        raise WorkspaceConfigError(
            f"Cargo config already exists: {config_path}. "
            "Inspect it before replacing it."
        )

    packages, dependencies, patches = discover_workspace_state(workspace)

    config_directory.mkdir(parents=True, exist_ok=True)

    lines = [
        "# Generated by scripts/workspace-config.py.",
        "# Do not edit manually; regenerate from the parent workspace repository.",
        "",
        "[patch.crates-io]",
    ]

    for package_name, package_directory in patches.items():
        relative_path = Path(
            os.path.relpath(package_directory, workspace)
        ).as_posix()

        lines.append(
            f"{toml_string(package_name)} = "
            f"{{ path = {toml_string(relative_path)} }}"
        )

    lines.append("")

    config_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"Generated: {config_path}")
    print(f"Discovered local packages: {len(packages)}")
    print(f"Discovered crates.io dependencies: {len(dependencies)}")
    print(f"Generated patches: {len(patches)}")

    return len(patches)


def validate(workspace: Path) -> int:
    """Validate the existing Cargo config without modifying it."""

    require_repositories(workspace, DEPENDENCY_REPOSITORIES)

    config_path = workspace / ".cargo" / "config.toml"

    if not config_path.is_file():
        raise WorkspaceConfigError(
            f"Cargo config does not exist: {config_path}"
        )

    config = read_manifest(config_path)

    patch_section = config.get("patch", {})

    if not isinstance(patch_section, dict):
        raise WorkspaceConfigError(
            f"Invalid [patch] section in {config_path}"
        )

    actual_patches = patch_section.get("crates-io", {})

    if not isinstance(actual_patches, dict):
        raise WorkspaceConfigError(
            f"Invalid [patch.crates-io] section in {config_path}"
        )

    packages, dependencies, expected = discover_workspace_state(workspace)

    actual_names = set(actual_patches)
    expected_names = set(expected)

    missing = sorted(expected_names - actual_names)
    unexpected = sorted(actual_names - expected_names)

    errors: list[str] = []

    if missing:
        errors.append("Missing patches: " + ", ".join(missing))

    if unexpected:
        errors.append("Unexpected patches: " + ", ".join(unexpected))

    for package_name in sorted(actual_names & expected_names):
        entry = actual_patches[package_name]

        if not isinstance(entry, dict):
            errors.append(
                f"Patch '{package_name}' must be a table containing a path"
            )
            continue

        patch_path = entry.get("path")

        if not isinstance(patch_path, str) or not patch_path:
            errors.append(
                f"Patch '{package_name}' is missing a valid path"
            )
            continue

        resolved_path = (workspace / patch_path).resolve()
        expected_path = expected[package_name].resolve()

        if resolved_path != expected_path:
            errors.append(
                f"Patch '{package_name}' points to {resolved_path}; "
                f"expected {expected_path}"
            )

    print(f"Cargo configuration: {config_path}")
    print(f"Discovered local packages: {len(packages)}")
    print(f"Discovered crates.io dependencies: {len(dependencies)}")
    print(f"Configured patches: {len(actual_patches)}")
    print(f"Expected patches: {len(expected)}")

    if errors:
        raise WorkspaceConfigError(
            "Cargo configuration validation failed:\n- "
            + "\n- ".join(errors)
        )

    print("Cargo configuration is valid.")

    return len(expected)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate or validate a Patina workspace Cargo config."
    )

    parser.add_argument(
        "command",
        choices=("generate", "validate"),
        help="Generate a new config or validate an existing config.",
    )

    parser.add_argument(
        "workspace",
        help="Workspace name or absolute workspace path.",
    )

    args = parser.parse_args()

    try:
        workspace = resolve_workspace(args.workspace)

        if args.command == "generate":
            generate(workspace)
        else:
            validate(workspace)

        return 0

    except WorkspaceConfigError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
