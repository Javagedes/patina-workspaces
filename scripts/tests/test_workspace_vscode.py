"""Tests for maintaining the local VS Code workspace configuration."""

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

SCRIPT = Path(__file__).resolve().parents[1] / "workspace_vscode.py"
sys.path.insert(0, str(SCRIPT.parent))
import workspace_vscode


class WorkspaceVscodeTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def init_qemu(self, workspace_name):
        qemu = self.root / workspace_name / "patina-qemu"
        qemu.mkdir(parents=True)
        subprocess.run(["git", "-C", str(qemu), "init", "-q"], check=True)
        return qemu

    def parse_jsonc(self, path):
        text = path.read_text(encoding="utf-8")
        # Test fixtures use comments and trailing commas, as VS Code permits.
        text = "\n".join(line.split("//", 1)[0] for line in text.splitlines())
        text = re.sub(r",(\s*[}\]])", r"\1", text)
        return json.loads(text)

    def test_creates_workspace_file_with_parent_first_and_submodule_ignores(self):
        self.init_qemu("ws-sdk")

        count = workspace_vscode.register_workspace(self.root, "ws-sdk")
        config = self.parse_jsonc(self.root / "patina.code-workspace")

        self.assertEqual(config["folders"], [{"path": "."}, {"path": "ws-sdk"}])
        self.assertEqual(config["settings"]["scm.repositories.sortOrder"], "path")
        ignores = config["settings"]["git.ignoredRepositories"]
        self.assertEqual(ignores, list(workspace_vscode.QEMU_SUBMODULE_PATHS))
        self.assertEqual(count, 32)

    def test_merges_ignore_paths_and_registers_workspace_idempotently(self):
        self.init_qemu("ws-next")
        path = self.root / "patina.code-workspace"
        path.write_text(
            """{
    // Keep existing folder order and user settings.
    "folders": [
        { "path": "." },
        { "path": "ws-old" },
    ],
    "settings": {
        "scm.repositories.sortOrder": "path",
        "git.ignoredRepositories": [
            "patina-qemu/Common/MU",
        ],
    },
}
""",
            encoding="utf-8",
        )

        workspace_vscode.register_workspace(self.root, "ws-next")
        first = self.parse_jsonc(path)
        workspace_vscode.register_workspace(self.root, "ws-next")
        second = self.parse_jsonc(path)

        self.assertEqual(
            first["folders"],
            [{"path": "."}, {"path": "ws-old"}, {"path": "ws-next"}],
        )
        self.assertEqual(first, second)
        ignores = second["settings"]["git.ignoredRepositories"]
        self.assertEqual(len(ignores), len(set(ignores)))
        self.assertEqual(set(ignores), set(workspace_vscode.QEMU_SUBMODULE_PATHS))

    def test_discovers_new_top_level_qemu_gitlinks(self):
        qemu = self.init_qemu("ws-sdk")
        subprocess.run(
            [
                "git", "-C", str(qemu), "update-index", "--add", "--cacheinfo",
                "160000", "0123456789012345678901234567890123456789", "Vendor/NewModule",
            ],
            check=True,
        )

        count = workspace_vscode.register_workspace(self.root, "ws-sdk")
        ignores = self.parse_jsonc(self.root / "patina.code-workspace")[
            "settings"
        ]["git.ignoredRepositories"]
        self.assertIn("patina-qemu/Vendor/NewModule", ignores)
        self.assertEqual(count, 33)

    def test_deduplicates_declared_gitlinks_already_in_the_recursive_inventory(self):
        qemu = self.init_qemu("ws-sdk")
        subprocess.run(
            [
                "git", "-C", str(qemu), "update-index", "--add", "--cacheinfo",
                "160000", "0123456789012345678901234567890123456789", "Common/MU",
            ],
            check=True,
        )
        (self.root / "patina.code-workspace").write_text(
            '{"folders":[{"path":"."}],"settings":{"git.ignoredRepositories":[]}}',
            encoding="utf-8",
        )

        workspace_vscode.register_workspace(self.root, "ws-sdk")
        ignores = self.parse_jsonc(self.root / "patina.code-workspace")[
            "settings"
        ]["git.ignoredRepositories"]
        self.assertEqual(ignores.count("patina-qemu/Common/MU"), 1)

    def test_adds_missing_workspace_file_properties_without_reordering(self):
        self.init_qemu("ws-new")
        path = self.root / "patina.code-workspace"
        path.write_text('{\n    "settings": { "custom.setting": true, },\n}\n', encoding="utf-8")

        workspace_vscode.register_workspace(self.root, "ws-new")
        config = self.parse_jsonc(path)

        self.assertEqual(config["folders"], [{"path": "."}, {"path": "ws-new"}])
        self.assertEqual(config["settings"]["custom.setting"], True)
        self.assertEqual(config["settings"]["scm.repositories.sortOrder"], "path")
        self.assertIn("git.ignoredRepositories", config["settings"])


if __name__ == "__main__":
    unittest.main()
