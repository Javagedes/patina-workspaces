"""Fixture-based tests for workspace-config.py."""

import json
import os
import shutil
import subprocess
import tomllib
import unittest
from contextlib import redirect_stdout
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "workspace-config.py"
SPEC = spec_from_file_location("workspace_config", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise ImportError(f"Cannot load workspace configuration helper: {SCRIPT}")
workspace_config = module_from_spec(SPEC)
SPEC.loader.exec_module(workspace_config)


class WorkspaceConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()
        for repository in ("patina", "patina-components", "patina-dxe-core-qemu"):
            (self.workspace / repository).mkdir()
        self.config = self.workspace / ".cargo" / "config.toml"
        self.output = StringIO()
        self.enterContext(redirect_stdout(self.output))

    def write_toml(self, relative_path: Path, text: str) -> Path:
        path = self.workspace / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dedent(text).lstrip("\n"), encoding="utf-8")
        return path

    def manifest(self, text: str, *directory: str) -> Path:
        return self.write_toml(Path(*directory, "Cargo.toml"), text).parent

    def package(self, name: str, *directory: str, tables: str = "") -> Path:
        header = f'[package]\nname = "{name}"\nversion = "1.0.0"\n'
        package = self.manifest(header + dedent(tables).lstrip("\n"), *directory)
        (package / "src").mkdir(exist_ok=True)
        (package / "src" / "lib.rs").touch()
        return package

    def write_config(self, text: str) -> None:
        self.write_toml(self.config.relative_to(self.workspace), text)

    def write_local_patch(self, path: str) -> None:
        encoded_path = json.dumps(path, ensure_ascii=False)
        self.write_config(
            f"[patch.crates-io]\nlocal-crate = {{ path = {encoded_path} }}\n"
        )

    def add_patchable_package(self) -> Path:
        local = self.package("local-crate", "patina", "crates", "local")
        self.package(
            "platform",
            "patina-dxe-core-qemu",
            tables='[dependencies]\nlocal-crate = "1"\n',
        )
        return local

    def test_discovers_packages_by_manifest_name_in_both_local_repositories(self):
        self.manifest('[workspace]\nmembers = ["crates/first"]\n', "patina")
        first = self.package("sdk", "patina", "crates", "first")
        second = self.package("component", "patina-components", "second")
        self.package("platform", "patina-dxe-core-qemu")

        self.assertEqual(
            workspace_config.discover_local_packages(self.workspace),
            {"sdk": first, "component": second},
        )

    def test_rejects_duplicate_package_names_across_repositories(self):
        first = self.package("repeated", "patina", "first")
        second = self.package("repeated", "patina-components", "second")

        with self.assertRaisesRegex(
            workspace_config.WorkspaceConfigError,
            "Duplicate Cargo package name 'repeated'",
        ) as caught:
            workspace_config.discover_local_packages(self.workspace)
        self.assertIn(str(first), str(caught.exception))
        self.assertIn(str(second), str(caught.exception))

    def test_discovers_direct_optional_aliased_and_target_dependencies(self):
        self.package(
            "sdk",
            "patina",
            tables="""
            [dependencies]
            direct = "1"
            nickname = { package = "real-name", version = "1" }
            opt-in = { version = "1", optional = true }
            [build-dependencies]
            build-tool = "1"
            """,
        )
        self.package(
            "component",
            "patina-components",
            tables="""
            [dev-dependencies]
            test-tool = "1"
            [target.'cfg(unix)'.dependencies]
            unix-only = "1"
            """,
        )
        self.package(
            "platform",
            "patina-dxe-core-qemu",
            tables="""
            [target.x86_64-pc-windows-msvc.build-dependencies]
            windows-build = "1"
            [target.'cfg(target_arch = "aarch64")'.dev-dependencies]
            arm-test = "1"
            """,
        )

        self.assertEqual(
            workspace_config.discover_crates_io_dependencies(self.workspace),
            {
                "direct",
                "real-name",
                "opt-in",
                "build-tool",
                "test-tool",
                "unix-only",
                "windows-build",
                "arm-test",
            },
        )

    def test_discovers_only_inherited_workspace_dependencies(self):
        self.manifest(
            """
            [workspace]
            members = ["member"]
            [workspace.dependencies]
            plain = "1"
            inherited-alias = { package = "actual-package", version = "1" }
            unused = "1"
            """,
            "patina-dxe-core-qemu",
        )
        self.package(
            "member",
            "patina-dxe-core-qemu",
            "member",
            tables="""
            [dependencies]
            plain = { workspace = true }
            [target.'cfg(unix)'.dependencies]
            inherited-alias = { workspace = true, optional = true }
            """,
        )

        self.assertEqual(
            workspace_config.discover_crates_io_dependencies(self.workspace),
            {"plain", "actual-package"},
        )

    def test_inherits_from_explicit_package_workspace_not_ancestor(self):
        self.manifest(
            """
            [workspace]
            exclude = ["alternate-root", "external-member"]
            [workspace.dependencies]
            inherited = { package = "wrong-package", version = "1" }
            """,
            "patina-dxe-core-qemu",
        )
        self.manifest(
            """
            [workspace]
            members = ["../external-member"]
            [workspace.dependencies]
            inherited = { package = "explicit-package", version = "1" }
            """,
            "patina-dxe-core-qemu",
            "alternate-root",
        )
        self.manifest(
            """
            [package]
            name = "external-member"
            version = "1.0.0"
            workspace = "../alternate-root"
            [dependencies]
            inherited = { workspace = true }
            """,
            "patina-dxe-core-qemu",
            "external-member",
        )

        self.assertEqual(
            workspace_config.discover_crates_io_dependencies(self.workspace),
            {"explicit-package"},
        )

    def test_excludes_path_git_and_alternate_registry_dependencies(self):
        self.manifest(
            """
            [workspace]
            members = ["member"]
            [workspace.dependencies]
            inherited-path = { path = "local", version = "1" }
            inherited-git = { git = "https://example.invalid/repo", version = "1" }
            inherited-alternate = { registry = "internal", version = "1" }
            """,
            "patina-dxe-core-qemu",
        )
        self.package(
            "member",
            "patina-dxe-core-qemu",
            "member",
            tables="""
            [dependencies]
            crates-io-dependency = { version = "1" }
            path-alias = { package = "direct-path", path = "../local", version = "1" }
            direct-git = { git = "https://example.invalid/repo", version = "1" }
            direct-alternate = { registry = "internal", version = "1" }
            index-alternate = { registry-index = "https://example.invalid/index", version = "1" }
            inherited-path = { workspace = true }
            inherited-git = { workspace = true }
            inherited-alternate = { workspace = true }
            """,
        )

        self.assertEqual(
            workspace_config.discover_crates_io_dependencies(self.workspace),
            {"crates-io-dependency"},
        )

    def test_includes_an_explicit_crates_io_registry(self):
        self.package(
            "sdk",
            "patina",
            tables='[dependencies]\nregex = { version = "1", registry = "crates-io" }\n',
        )

        self.assertEqual(
            workspace_config.discover_crates_io_dependencies(self.workspace),
            {"regex"},
        )

    def test_ignores_tables_named_dependencies_inside_package_metadata(self):
        self.package(
            "sdk",
            "patina",
            tables="""
            [dependencies]
            real = "1"
            [package.metadata.tool.dependencies]
            metadata-only = "1"
            """,
        )

        self.assertEqual(
            workspace_config.discover_crates_io_dependencies(self.workspace),
            {"real"},
        )

    def test_generation_writes_sorted_patches_for_matches_only(self):
        self.package(
            "z-local",
            "patina",
            "crates",
            "z",
            tables='[dev-dependencies]\nexternal = "1"\n',
        )
        self.package("a-local", "patina-components", "crates", "a")
        self.package("unused-local", "patina-components", "unused")
        self.package(
            "platform",
            "patina-dxe-core-qemu",
            tables="""
            [dependencies]
            z-local = "1"
            external = "1"
            alias = { package = "a-local", version = "1" }
            """,
        )

        self.assertEqual(workspace_config.generate(self.workspace), 2)

        patches = tomllib.loads(self.config.read_text(encoding="utf-8"))["patch"]["crates-io"]
        self.assertEqual(list(patches), ["a-local", "z-local"])
        self.assertEqual(
            patches,
            {
                "a-local": {"path": "patina-components/crates/a"},
                "z-local": {"path": "patina/crates/z"},
            },
        )
        self.assertIn("Discovered local packages: 3\n", self.output.getvalue())
        self.assertIn("Discovered crates.io dependencies: 3\n", self.output.getvalue())
        self.assertIn("Generated patches: 2\n", self.output.getvalue())

    def test_generation_does_not_overwrite_existing_config(self):
        self.write_config("[net]\noffline = true\n")
        before = self.config.read_bytes()

        with self.assertRaisesRegex(
            workspace_config.WorkspaceConfigError, "Cargo config already exists"
        ):
            workspace_config.generate(self.workspace)

        self.assertEqual(self.config.read_bytes(), before)

    def test_generation_writes_empty_patch_table_when_nothing_matches(self):
        self.package("unused", "patina")
        self.package(
            "platform",
            "patina-dxe-core-qemu",
            tables='[dependencies]\nexternal = "1"\n',
        )

        self.assertEqual(workspace_config.generate(self.workspace), 0)
        self.assertEqual(
            tomllib.loads(self.config.read_text(encoding="utf-8")),
            {"patch": {"crates-io": {}}},
        )
        self.assertEqual(workspace_config.validate(self.workspace), 0)

    def test_generation_and_validation_paths_work_with_cargo(self):
        if shutil.which("cargo") is None:
            self.skipTest("Cargo is not installed")
        self.add_patchable_package()

        workspace_config.generate(self.workspace)
        result = subprocess.run(
            ["cargo", "metadata", "--offline", "--format-version", "1"],
            cwd=self.workspace / "patina-dxe-core-qemu",
            capture_output=True,
            check=True,
            text=True,
            timeout=30,
        )
        metadata = json.loads(result.stdout)
        package = next(
            item for item in metadata["packages"] if item["name"] == "local-crate"
        )
        self.assertEqual(
            Path(package["manifest_path"]).resolve(),
            self.workspace / "patina" / "crates" / "local" / "Cargo.toml",
        )
        self.assertEqual(workspace_config.validate(self.workspace), 1)

    def test_validation_accepts_correct_config_without_changing_it(self):
        local = self.add_patchable_package()
        self.write_local_patch(local.relative_to(self.workspace).as_posix())
        os.utime(self.config, (1_600_000_000, 1_600_000_000))
        before = self.config.read_bytes(), self.config.stat().st_mtime_ns

        self.assertEqual(workspace_config.validate(self.workspace), 1)

        self.assertEqual((self.config.read_bytes(), self.config.stat().st_mtime_ns), before)
        self.assertIn("Configured patches: 1\n", self.output.getvalue())
        self.assertIn("Expected patches: 1\n", self.output.getvalue())

    def test_validation_rejects_paths_relative_to_cargo_directory(self):
        self.add_patchable_package()
        self.write_local_patch("../patina/crates/local")

        with self.assertRaisesRegex(workspace_config.WorkspaceConfigError, "points to"):
            workspace_config.validate(self.workspace)

    def test_validation_reports_missing_and_unexpected_patches(self):
        self.add_patchable_package()
        self.write_config('[patch.crates-io]\nunexpected = { path = "patina" }\n')

        with self.assertRaises(workspace_config.WorkspaceConfigError) as caught:
            workspace_config.validate(self.workspace)

        self.assertIn("Missing patches: local-crate", str(caught.exception))
        self.assertIn("Unexpected patches: unexpected", str(caught.exception))

    def test_validation_reports_the_wrong_path(self):
        local = self.add_patchable_package()
        wrong = self.workspace / "patina-components"
        self.write_local_patch(wrong.as_posix())

        with self.assertRaisesRegex(
            workspace_config.WorkspaceConfigError, "Patch 'local-crate' points to"
        ) as caught:
            workspace_config.validate(self.workspace)

        self.assertIn(str(wrong), str(caught.exception))
        self.assertIn(str(local), str(caught.exception))

    def test_validation_rejects_malformed_toml(self):
        self.write_config("[patch.crates-io\n")

        with self.assertRaisesRegex(
            workspace_config.WorkspaceConfigError, "Unable to read Cargo manifest"
        ) as caught:
            workspace_config.validate(self.workspace)

        self.assertIn(str(self.config), str(caught.exception))

    def test_validation_rejects_invalid_patch_entries(self):
        self.add_patchable_package()
        for entry, message in (
            ('"1"', "must be a table containing a path"),
            ('{ git = "https://example.invalid/repo" }', "is missing a valid path"),
            ('{ path = "" }', "is missing a valid path"),
            ('{ path = 1 }', "is missing a valid path"),
        ):
            with self.subTest(entry=entry):
                self.write_config(f"[patch.crates-io]\nlocal-crate = {entry}\n")
                with self.assertRaisesRegex(
                    workspace_config.WorkspaceConfigError, message
                ):
                    workspace_config.validate(self.workspace)

    def test_generation_and_validation_share_workspace_discovery(self):
        self.add_patchable_package()
        with patch.object(
            workspace_config,
            "discover_workspace_state",
            wraps=workspace_config.discover_workspace_state,
        ) as discover:
            workspace_config.generate(self.workspace)
            discover.assert_called_once_with(self.workspace)
            discover.reset_mock()

            self.assertEqual(workspace_config.validate(self.workspace), 1)
            discover.assert_called_once_with(self.workspace)


if __name__ == "__main__":
    unittest.main()
