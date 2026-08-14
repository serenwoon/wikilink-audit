"""기준 1·9·10·16 — 사유 열거형, 외부 의존성, 쓰기 경로, 파이썬 하한."""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

from linkaudit.resolve import REASONS

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = (ROOT / "linkaudit", ROOT / "tools")

FROZEN_REASONS = (
    "resolved",
    "missing_file",
    "missing_heading",
    "missing_block",
    "ambiguous",
    "placeholder",
)

# 표준 라이브러리만 쓴다. 마지막 둘은 이 저장소 안의 패키지다.
ALLOWED_IMPORTS = {
    "__future__",
    "argparse",
    "csv",
    "hashlib",
    "io",
    "json",
    "os",
    "pathlib",
    "re",
    "sys",
    "time",
    "typing",
    "unicodedata",
    "linkaudit",
    "tools",
}

READ_ONLY_MODULES = (
    "parse.py",
    "index.py",
    "headings.py",
    "resolve.py",
    "manifest.py",
    "report.py",
)

BANNED_CALLS = {
    "mkdir",
    "makedirs",
    "touch",
    "unlink",
    "rmdir",
    "rmtree",
    "copy",
    "copy2",
    "copyfile",
    "copytree",
    "move",
}


def _sources():
    for package in PACKAGES:
        for path in sorted(package.rglob("*.py")):
            yield path, ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _call_name(node):
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    return getattr(func, "id", None)


def _is_write_open(node):
    if _call_name(node) != "open":
        return False
    mode = None
    if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant):
        mode = node.args[1].value
    for keyword in node.keywords:
        if keyword.arg == "mode" and isinstance(keyword.value, ast.Constant):
            mode = keyword.value.value
    if not isinstance(mode, str):
        return False
    return any(ch in mode for ch in "wax+")


class ReasonsFrozen(unittest.TestCase):
    def test_reason_tuple_is_exactly_six(self):
        self.assertEqual(REASONS, FROZEN_REASONS)
        self.assertEqual(len(REASONS), 6)

    def test_no_unknown_bucket(self):
        for name in ("unknown", "other", "기타", "unclassified"):
            self.assertNotIn(name, REASONS)


class Dependencies(unittest.TestCase):
    def test_imports_are_stdlib_only(self):
        for path, tree in _sources():
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertIn(top, ALLOWED_IMPORTS, "{} → {}".format(path, top))
                elif isinstance(node, ast.ImportFrom):
                    if node.level:
                        continue
                    top = (node.module or "").split(".")[0]
                    self.assertIn(top, ALLOWED_IMPORTS, "{} → {}".format(path, top))


class ReadOnlyModules(unittest.TestCase):
    def test_six_modules_have_no_write_path(self):
        for name in READ_ONLY_MODULES:
            path = ROOT / "linkaudit" / name
            self.assertTrue(path.is_file(), "{} 가 없다".format(name))
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotEqual(alias.name.split(".")[0], "shutil", name)
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    self.assertNotEqual((node.module or "").split(".")[0], "shutil", name)
                elif isinstance(node, ast.Call):
                    self.assertFalse(_is_write_open(node), "{} 에 쓰기 open".format(name))
                    called = _call_name(node)
                    self.assertNotIn(called, BANNED_CALLS, "{} 에 {}".format(name, called))
                elif isinstance(node, ast.Attribute):
                    self.assertFalse(
                        node.attr.startswith("write_"),
                        "{} 에 {}".format(name, node.attr),
                    )
                elif isinstance(node, ast.Name):
                    self.assertFalse(
                        node.id.startswith("write_"),
                        "{} 에 {}".format(name, node.id),
                    )

    def test_out_is_the_only_writer(self):
        source = (ROOT / "linkaudit" / "out.py").read_text(encoding="utf-8")
        self.assertIn("def write_text(", source)


class PythonFloor(unittest.TestCase):
    def test_version(self):
        self.assertGreaterEqual(sys.version_info[:2], (3, 9))


if __name__ == "__main__":
    unittest.main()
