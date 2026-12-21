"""Maintain the local VS Code workspace used by Patina development workspaces."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path


# Keep the recursive inventory aligned with the upstream patina-qemu gitlinks.
QEMU_SUBMODULE_PATHS = (
    "patina-qemu/Common/MU",
    "patina-qemu/Common/PATINA_EDK2",
    "patina-qemu/Features/FFA",
    "patina-qemu/Features/MM_SUPV",
    "patina-qemu/Features/MM_SUPV/SeaPkg/Library/MbedTlsLib/mbedtls",
    "patina-qemu/Features/MM_SUPV/SeaPkg/Library/MbedTlsLib/mbedtls/framework",
    "patina-qemu/MU_BASECORE",
    "patina-qemu/MU_BASECORE/BaseTools/Source/C/BrotliCompress/brotli",
    "patina-qemu/MU_BASECORE/MdeModulePkg/Library/BrotliCustomDecompressLib/brotli",
    "patina-qemu/MU_BASECORE/MdeModulePkg/Universal/RegularExpressionDxe/oniguruma",
    "patina-qemu/MU_BASECORE/MdePkg/Library/BaseFdtLib/libfdt",
    "patina-qemu/MU_BASECORE/MdePkg/Library/MipiSysTLib/mipisyst",
    "patina-qemu/MU_BASECORE/MdePkg/Library/MipiSysTLib/mipisyst/external/googletest",
    "patina-qemu/MU_BASECORE/MdePkg/Library/MipiSysTLib/mipisyst/external/pugixml",
    "patina-qemu/MU_BASECORE/SecurityPkg/DeviceSecurity/SpdmLib/libspdm",
    "patina-qemu/MU_BASECORE/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/mbedtlslib/mbedtls",
    "patina-qemu/MU_BASECORE/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl",
    "patina-qemu/MU_BASECORE/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/unit_test/cmockalib/cmocka",
    "patina-qemu/MU_BASECORE/UnitTestFrameworkPkg/Library/CmockaLib/cmocka",
    "patina-qemu/MU_BASECORE/UnitTestFrameworkPkg/Library/GoogleTestLib/googletest",
    "patina-qemu/MU_BASECORE/UnitTestFrameworkPkg/Library/SubhookLib/subhook",
    "patina-qemu/Silicon/Arm/HAF",
    "patina-qemu/Silicon/Arm/HAF/prebuilts",
    "patina-qemu/Silicon/Arm/HAF/project/reference",
    "patina-qemu/Silicon/Arm/HAF/third_party/dtc",
    "patina-qemu/Silicon/Arm/HAF/third_party/googletest",
    "patina-qemu/Silicon/Arm/HAF/third_party/shrinkwrap",
    "patina-qemu/Silicon/Arm/TFA",
    "patina-qemu/Silicon/Arm/TFA/contrib/libeventlog",
    "patina-qemu/Silicon/Arm/TFA/contrib/libtl",
    "patina-qemu/Silicon/Arm/TFA/contrib/libtpm",
    "patina-qemu/Silicon/Arm/TFA/contrib/mbed-tls",
)


class WorkspaceFileError(Exception):
    """Raised when the VS Code workspace file cannot be safely updated."""


def _skip_trivia(text: str, position: int) -> int:
    while position < len(text):
        if text[position].isspace():
            position += 1
        elif text.startswith("//", position):
            newline = text.find("\n", position + 2)
            position = len(text) if newline == -1 else newline + 1
        elif text.startswith("/*", position):
            end = text.find("*/", position + 2)
            if end == -1:
                raise WorkspaceFileError("Unterminated comment in patina.code-workspace")
            position = end + 2
        else:
            break
    return position


def _skip_string(text: str, position: int) -> int:
    position += 1
    while position < len(text):
        if text[position] == "\\":
            position += 2
        elif text[position] == '"':
            return position + 1
        else:
            position += 1
    raise WorkspaceFileError("Unterminated string in patina.code-workspace")


def _skip_container(text: str, position: int) -> int:
    stack = [text[position]]
    position += 1
    while position < len(text) and stack:
        position = _skip_trivia(text, position)
        if position >= len(text):
            break
        char = text[position]
        if char == '"':
            position = _skip_string(text, position)
        elif char in "[{":
            stack.append(char)
            position += 1
        elif char in "]}":
            expected = "[" if char == "]" else "{"
            if stack[-1] != expected:
                raise WorkspaceFileError("Mismatched delimiters in patina.code-workspace")
            stack.pop()
            position += 1
        else:
            position += 1
    if stack:
        raise WorkspaceFileError("Unclosed container in patina.code-workspace")
    return position


def _skip_value(text: str, position: int) -> int:
    position = _skip_trivia(text, position)
    if position >= len(text):
        raise WorkspaceFileError("Missing value in patina.code-workspace")
    if text[position] == '"':
        return _skip_string(text, position)
    if text[position] in "[{":
        return _skip_container(text, position)
    end = position
    while end < len(text) and text[end] not in ",]}":
        end += 1
    return end


def _find_member(text: str, object_start: int, name: str) -> tuple[int, int] | None:
    if text[object_start] != "{":
        raise WorkspaceFileError(f"Expected an object for '{name}'")
    position = object_start + 1
    while True:
        position = _skip_trivia(text, position)
        if position >= len(text) or text[position] == "}":
            return None
        if text[position] != '"':
            raise WorkspaceFileError("Expected a quoted object key in patina.code-workspace")
        key_end = _skip_string(text, position)
        key = json.loads(text[position:key_end])
        position = _skip_trivia(text, key_end)
        if position >= len(text) or text[position] != ":":
            raise WorkspaceFileError(f"Expected ':' after '{key}'")
        value_start = _skip_trivia(text, position + 1)
        value_end = _skip_value(text, value_start)
        if key == name:
            return value_start, value_end
        position = _skip_trivia(text, value_end)
        if position < len(text) and text[position] == ",":
            position += 1
        elif position < len(text) and text[position] == "}":
            return None
        else:
            raise WorkspaceFileError(f"Expected ',' after '{key}'")


def _root_member(text: str, name: str) -> tuple[int, int] | None:
    position = _skip_trivia(text, 0)
    if position >= len(text) or text[position] != "{":
        raise WorkspaceFileError("patina.code-workspace must contain a JSON object")
    return _find_member(text, position, name)


def _array_values(text: str, array_start: int) -> list[tuple[object, int, int]]:
    if text[array_start] != "[":
        raise WorkspaceFileError("Expected an array in patina.code-workspace")
    values = []
    position = array_start + 1
    while True:
        position = _skip_trivia(text, position)
        if position >= len(text):
            raise WorkspaceFileError("Unclosed array in patina.code-workspace")
        if text[position] == "]":
            return values
        end = _skip_value(text, position)
        if text[position] == "{":
            path_member = _find_member(text, position, "path")
            value = {}
            if path_member is not None:
                path_start, path_end = path_member
                try:
                    value["path"] = json.loads(text[path_start:path_end])
                except json.JSONDecodeError as error:
                    raise WorkspaceFileError(
                        "Invalid folder path in patina.code-workspace"
                    ) from error
        else:
            try:
                value = json.loads(text[position:end])
            except json.JSONDecodeError as error:
                raise WorkspaceFileError("Invalid value in patina.code-workspace array") from error
        values.append((value, position, end))
        position = _skip_trivia(text, end)
        if position < len(text) and text[position] == ",":
            position += 1
        elif position < len(text) and text[position] == "]":
            return values
        else:
            raise WorkspaceFileError("Expected ',' in patina.code-workspace array")


def _insert_array_values(text: str, array_start: int, values: list[object], indent: str) -> str:
    existing = _array_values(text, array_start)
    close = _skip_container(text, array_start) - 1
    existing_values = [item[0] for item in existing]
    additions = []
    for value in values:
        if value not in existing_values and value not in additions:
            additions.append(value)
    if not additions:
        return text

    encoded = [
        json.dumps(value, ensure_ascii=False, separators=(", ", ": "))
        for value in additions
    ]
    if not existing:
        insertion = "\n" + ",\n".join(indent + value for value in encoded) + "\n"
        return text[: array_start + 1] + insertion + text[close:]

    last_end = existing[-1][2]
    separator = _skip_trivia(text, last_end)
    has_trailing_comma = separator < close and text[separator] == ","
    if has_trailing_comma:
        insertion_at = separator + 1
        insertion = "\n" + ",\n".join(indent + value for value in encoded) + ","
    else:
        insertion_at = last_end
        insertion = ",\n" + ",\n".join(indent + value for value in encoded)
    return text[:insertion_at] + insertion + text[insertion_at:]


def _insert_member(text: str, object_start: int, name: str, value: str, indent: str) -> str:
    close = _skip_container(text, object_start) - 1
    members = []
    position = object_start + 1
    while True:
        position = _skip_trivia(text, position)
        if position >= close or text[position] == "}":
            break
        key_end = _skip_string(text, position)
        key = json.loads(text[position:key_end])
        colon = _skip_trivia(text, key_end)
        value_start = _skip_trivia(text, colon + 1)
        value_end = _skip_value(text, value_start)
        members.append((key, value_end))
        position = _skip_trivia(text, value_end)
        if position < close and text[position] == ",":
            position += 1
    if any(key == name for key, _ in members):
        return text
    if members:
        last_end = members[-1][1]
        separator = _skip_trivia(text, last_end)
        has_trailing_comma = separator < close and text[separator] == ","
        insertion_at = separator + 1 if has_trailing_comma else last_end
        prefix = "" if has_trailing_comma else ","
    else:
        insertion_at = close
        prefix = ""
    insertion = f'{prefix}\n{indent}{json.dumps(name)}: {value},'
    return text[:insertion_at] + insertion + text[insertion_at:]


def _add_gitlinks(repository: Path, paths: list[str]) -> None:
    result = subprocess.run(
        ["git", "-C", str(repository), "ls-files", "--stage", "-z"],
        check=True,
        stdout=subprocess.PIPE,
    )
    prefix = "patina-qemu/"
    for entry in result.stdout.split(b"\0"):
        if entry.startswith(b"160000 "):
            relative = entry.split(b"\t", 1)[1]
            paths.append(prefix + relative.decode("utf-8").replace("\\", "/"))


def register_workspace(root: Path, workspace_name: str) -> int:
    path = root / "patina.code-workspace"
    ignored_values = list(QEMU_SUBMODULE_PATHS)
    qemu = root / workspace_name / "patina-qemu"
    if qemu.is_dir():
        _add_gitlinks(qemu, ignored_values)
    if not path.exists():
        document = {
            "folders": [{"path": "."}, {"path": workspace_name}],
            "settings": {
                "scm.repositories.sortOrder": "path",
                "git.ignoredRepositories": list(dict.fromkeys(ignored_values)),
            },
        }
        path.write_text(json.dumps(document, indent=4) + "\n", encoding="utf-8")
        return len(set(ignored_values))

    text = path.read_text(encoding="utf-8")
    folders_property = _root_member(text, "folders")
    settings_property = _root_member(text, "settings")
    if folders_property is None:
        text = _insert_member(
            text,
            _skip_trivia(text, 0),
            "folders",
            '[{ "path": "." }]',
            "    ",
        )
        folders_property = _root_member(text, "folders")
    if settings_property is None:
        text = _insert_member(
            text,
            _skip_trivia(text, 0),
            "settings",
            '{"scm.repositories.sortOrder": "path"}',
            "    ",
        )
        settings_property = _root_member(text, "settings")

    if folders_property is None or settings_property is None:
        raise WorkspaceFileError(
            "Could not add folders or settings to patina.code-workspace"
        )
    folders_start, _ = folders_property
    folders = _array_values(text, folders_start)
    if any(
        isinstance(value, dict) and value.get("path") == workspace_name
        for value, _, _ in folders
    ):
        folder_paths = []
    else:
        folder_paths = [{"path": workspace_name}]
    text = _insert_array_values(text, folders_start, folder_paths, "        ")

    settings_property = _root_member(text, "settings")
    if settings_property is None:
        raise WorkspaceFileError("Could not add settings to patina.code-workspace")
    settings_start, _ = settings_property
    sort_order = _find_member(text, settings_start, "scm.repositories.sortOrder")
    if sort_order is None:
        text = _insert_member(
            text,
            settings_start,
            "scm.repositories.sortOrder",
            '"path"',
            "        ",
        )
        current_settings = _root_member(text, "settings")
        if current_settings is None:
            raise WorkspaceFileError(
                "Could not add settings to patina.code-workspace"
            )
        settings_start, _ = current_settings
    ignored_property = _find_member(text, settings_start, "git.ignoredRepositories")
    if ignored_property is None:
        text = _insert_member(
            text,
            settings_start,
            "git.ignoredRepositories",
            "[]",
            "        ",
        )
        current_settings = _root_member(text, "settings")
        if current_settings is None:
            raise WorkspaceFileError(
                "Could not add settings to patina.code-workspace"
            )
        settings_start, _ = current_settings
        ignored_property = _find_member(text, settings_start, "git.ignoredRepositories")
    if ignored_property is None:
        raise WorkspaceFileError(
            "Could not add git.ignoredRepositories to patina.code-workspace"
        )

    ignored_start, _ = ignored_property
    text = _insert_array_values(text, ignored_start, ignored_values, "            ")
    path.write_text(text, encoding="utf-8")
    return len(set(ignored_values))


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Register a Patina workspace and hide patina-qemu submodules "
            "from Source Control."
        )
    )
    parser.add_argument(
        "workspace",
        help="Name of the direct-child development workspace.",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.workspace):
        parser.error("workspace must be a single directory name")
    if not (root / args.workspace).is_dir():
        parser.error(f"workspace does not exist: {root / args.workspace}")
    try:
        ignore_count = register_workspace(root, args.workspace)
    except (OSError, WorkspaceFileError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Could not update patina.code-workspace: {error}\n")
    print(
        f"Registered {args.workspace} in {root / 'patina.code-workspace'} "
        f"({ignore_count} patina-qemu submodule paths ignored)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
