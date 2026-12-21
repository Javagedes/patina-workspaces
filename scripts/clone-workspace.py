#!/usr/bin/env python3
"""Create a Patina development workspace by cloning its four repositories."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

UPSTREAM_ORG = "OpenDevicePartnership"

REPOSITORIES = (
    "patina",
    "patina-components",
    "patina-dxe-core-qemu",
    "patina-qemu",
)


class WorkspaceCreationError(Exception):
    """Raised when workspace creation cannot continue."""


def repository_root() -> Path:
    return Path(__file__).resolve().parents[1]


def validate_workspace_name(name: str) -> None:
    if (
        not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name)
        or name in {".", ".."}
    ):
        raise WorkspaceCreationError(
            f"Invalid workspace name: {name}"
        )


def validate_github_org(org: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37})", org):
        raise WorkspaceCreationError(
            f"Invalid GitHub organization name: {org}"
        )


def validate_remote_name(name: str) -> None:
    if (
        not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name)
        or name.endswith(".lock")
    ):
        raise WorkspaceCreationError(
            f"Invalid Git remote name: {name}"
        )


def run_git(args: list[str], cwd: Path | None = None) -> None:
    subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
    )


def clone_repository(
    repository_name: str,
    destination: Path,
    personal_org: str | None,
    remote_name: str,
) -> None:
    upstream_url = (
        f"https://github.com/{UPSTREAM_ORG}/{repository_name}.git"
    )

    print(f"Cloning {repository_name}...")

    run_git([
        "clone",
        upstream_url,
        str(destination),
    ])

    if personal_org is None:
        return

    personal_url = (
        f"https://github.com/{personal_org}/{repository_name}.git"
    )

    print(
        f"Adding remote '{remote_name}' for {repository_name}..."
    )

    run_git([
        "remote",
        "add",
        remote_name,
        personal_url,
    ], cwd=destination)


def generate_workspace_config(workspace: Path) -> None:
    script = repository_root() / "scripts" / "workspace-config.py"

    if not script.is_file():
        raise WorkspaceCreationError(
            f"Workspace configuration script not found: {script}"
        )

    print("Generating workspace Cargo configuration...")

    subprocess.run(
        [
            sys.executable,
            str(script),
            "generate",
            str(workspace),
        ],
        check=True,
    )


def register_vscode_workspace(workspace: Path) -> None:
    script = repository_root() / "scripts" / "workspace_vscode.py"

    if not script.is_file():
        raise WorkspaceCreationError(
            f"VS Code workspace helper not found: {script}"
        )

    print("Registering VS Code workspace...")
    subprocess.run(
        [
            sys.executable,
            str(script),
            workspace.name,
        ],
        check=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create a Patina development workspace."
    )

    parser.add_argument(
        "workspace",
        help="Name of the workspace to create.",
    )

    parser.add_argument(
        "--personal-org",
        help=(
            "Optional GitHub organization containing personal repository "
            "forks. Adds a remote for each cloned repository."
        ),
    )

    parser.add_argument(
        "--remote-name",
        default="personal",
        help="Name of the personal Git remote (default: personal).",
    )

    args = parser.parse_args()

    try:
        validate_workspace_name(args.workspace)

        if args.personal_org:
            validate_github_org(args.personal_org)

        if args.remote_name != "personal" or args.personal_org:
            validate_remote_name(args.remote_name)

        if args.remote_name != "personal" and not args.personal_org:
            raise WorkspaceCreationError(
                "--remote-name requires --personal-org"
            )

        root = repository_root()
        workspace = root / args.workspace

        if workspace.exists():
            raise WorkspaceCreationError(
                f"Workspace path already exists: {workspace}"
            )

        workspace.mkdir(parents=False)

        print(f"Creating workspace: {workspace}")

        for repository_name in REPOSITORIES:
            destination = workspace / repository_name

            clone_repository(
                repository_name=repository_name,
                destination=destination,
                personal_org=args.personal_org,
                remote_name=args.remote_name,
            )

        generate_workspace_config(workspace)
        register_vscode_workspace(workspace)

        print()
        print(f"Workspace created successfully: {workspace}")
        print(f"Repositories cloned: {len(REPOSITORIES)}")

        if args.personal_org:
            print(
                f"Personal remote '{args.remote_name}' added "
                f"for organization '{args.personal_org}'."
            )

        return 0

    except (WorkspaceCreationError, subprocess.CalledProcessError) as error:
        print(f"Error: {error}", file=sys.stderr)
        print(
            "The workspace directory and any successfully cloned "
            "repositories have been preserved.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
