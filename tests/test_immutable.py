"""기준 13·14·15 — 볼트 불변, 매니페스트 불일치, 픽스처 스캔 시간."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from . import helpers

ROOT = helpers.ROOT


def digest_tree(root: Path):
    table = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            table[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return table


def run(*args, **kwargs):
    return subprocess.run(
        [sys.executable, "-m", "linkaudit"] + list(args),
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **kwargs
    )


class VaultStaysPut(unittest.TestCase):
    def test_scan_does_not_touch_the_vault(self):
        before = digest_tree(helpers.VAULT)
        self.assertTrue(before)
        with tempfile.TemporaryDirectory() as tmp:
            proc = run(
                "scan",
                str(helpers.VAULT),
                "--json",
                str(Path(tmp) / "a" / "scan.json"),
                "--text",
                str(Path(tmp) / "a" / "scan.txt"),
                "--stats",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(digest_tree(helpers.VAULT), before)


class FixtureScanIsFast(unittest.TestCase):
    def test_under_ten_seconds(self):
        with tempfile.TemporaryDirectory() as tmp:
            started = time.perf_counter()
            proc = run(
                "scan",
                str(helpers.VAULT),
                "--json",
                str(Path(tmp) / "scan.json"),
                "--text",
                str(Path(tmp) / "scan.txt"),
                "--stats",
            )
            elapsed = time.perf_counter() - started
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertLess(elapsed, 10.0, "픽스처 스캔이 {:.1f}초 걸렸다".format(elapsed))


class ManifestGuard(unittest.TestCase):
    def test_matching_manifest_passes_and_edited_vault_exits_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "vault"
            shutil.copytree(helpers.VAULT, copy)
            man = Path(tmp) / "state" / "manifest.txt"

            built = run("manifest", str(copy), "--out", str(man))
            self.assertEqual(built.returncode, 0, built.stderr)
            self.assertTrue(man.is_file())

            clean = run(
                "scan",
                str(copy),
                "--json",
                str(Path(tmp) / "clean.json"),
                "--text",
                str(Path(tmp) / "clean.txt"),
                "--manifest",
                str(man),
            )
            self.assertEqual(clean.returncode, 0, clean.stderr)

            edited = copy / "index.md"
            edited.write_text(
                edited.read_text(encoding="utf-8") + "\n[[새로 붙인 링크]]\n",
                encoding="utf-8",
            )
            drifted = run(
                "scan",
                str(copy),
                "--json",
                str(Path(tmp) / "drift.json"),
                "--text",
                str(Path(tmp) / "drift.txt"),
                "--manifest",
                str(man),
            )
            self.assertEqual(drifted.returncode, 2, drifted.stderr)
            self.assertIn("매니페스트 불일치", drifted.stderr)
            self.assertFalse((Path(tmp) / "drift.json").exists())

    def test_new_file_is_also_a_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "vault"
            shutil.copytree(helpers.VAULT, copy)
            man = Path(tmp) / "manifest.txt"
            self.assertEqual(run("manifest", str(copy), "--out", str(man)).returncode, 0)
            (copy / "새 노트.md").write_text("# 새 노트\n", encoding="utf-8")
            drifted = run(
                "scan",
                str(copy),
                "--json",
                str(Path(tmp) / "d.json"),
                "--text",
                str(Path(tmp) / "d.txt"),
                "--manifest",
                str(man),
            )
            self.assertEqual(drifted.returncode, 2, drifted.stderr)


if __name__ == "__main__":
    unittest.main()
