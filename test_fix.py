"""Safety tests with synthetic files only. No installation required."""

import contextlib
import hashlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import astroea_fix as fix


class SafetyTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.target = self.root / fix.RELATIVE
        self.target.parent.mkdir(parents=True)
        self.original = bytes(range(128))
        self.patched = self.original[:16] + fix.TIMING + self.original[61:]
        self.target.write_bytes(self.original)
        self.target.chmod(0o755)
        mocks = patch.multiple(
            fix,
            ORIGINAL=hashlib.sha256(self.original).hexdigest(),
            PATCHED=hashlib.sha256(self.patched).hexdigest(),
            SIZE=len(self.original),
            EDITS=((16, fix.TIMING),),
        )
        mocks.start()
        self.addCleanup(mocks.stop)
        self.backup = fix.backup_for(self.target)

    def invoke(self, command, expected=0):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = fix.main([command, str(self.root)])
        self.assertEqual(code, expected, output.getvalue())
        self.assertFalse(list(self.target.parent.glob(".astroea-*.tmp")))
        return output.getvalue()

    def test_round_trip(self):
        self.assertIn("original", self.invoke("status"))
        self.assertFalse(self.backup.exists())
        self.invoke("apply")
        self.assertEqual(self.target.read_bytes(), self.patched)
        self.assertEqual(self.backup.read_bytes(), self.original)
        self.assertIn("patched", self.invoke("status"))
        self.assertIn("No changes", self.invoke("apply"))
        self.invoke("restore")
        self.assertIn("No changes", self.invoke("restore"))
        self.assertEqual(self.target.read_bytes(), self.original)
        self.assertEqual(self.backup.read_bytes(), self.original)
        if os.name == "posix":
            self.assertEqual(self.target.stat().st_mode & 0o777, 0o755)
        self.invoke("apply")

    def test_unknown_build(self):
        for data in [b"short", self.original[::-1]]:
            self.target.write_bytes(data)
            for command in ["apply", "restore", "status"]:
                self.invoke(command, 1)
            self.assertEqual(self.target.read_bytes(), data)
            self.assertFalse(self.backup.exists())

    def test_bad_backup(self):
        self.backup.write_bytes(self.original[::-1])
        self.invoke("apply", 1)
        self.assertEqual(self.target.read_bytes(), self.original)
        self.target.write_bytes(self.patched)
        self.invoke("restore", 1)
        self.assertEqual(self.target.read_bytes(), self.patched)
        self.assertEqual(self.backup.read_bytes(), self.original[::-1])

    def test_backup_failure(self):
        def disk_full(source, out, patch=False):
            out.write(source.read_bytes()[:10])
            raise OSError(28, "No space left on device")

        with patch.object(fix, "copy_synced", disk_full):
            self.invoke("apply", 1)
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.target.read_bytes(), self.original)

        def wrong_copy(source, out, patch=False):
            out.write(source.read_bytes()[::-1])

        with patch.object(fix, "copy_synced", wrong_copy):
            self.invoke("apply", 1)
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.target.read_bytes(), self.original)
        self.invoke("apply")
        self.assertEqual(self.backup.read_bytes(), self.original)

    def test_missing_backup(self):
        self.target.write_bytes(self.patched)
        self.invoke("restore", 1)
        self.assertEqual(self.target.read_bytes(), self.patched)

    def test_bad_patch(self):
        with patch.object(fix, "EDITS", ((10, b"bad"),)):
            self.invoke("apply", 1)
        self.assertEqual(self.target.read_bytes(), self.original)

    def test_replace_failure(self):
        with patch.object(fix.os, "replace", side_effect=PermissionError("locked")):
            self.invoke("apply", 1)
        self.assertEqual(self.target.read_bytes(), self.original)
        self.assertEqual(self.backup.read_bytes(), self.original)

    @unittest.skipUnless(os.name == "posix", "requires symlink permissions")
    def test_links(self):
        self.backup.symlink_to(self.root / "missing")
        self.invoke("apply", 1)
        self.assertTrue(self.backup.is_symlink())
        self.backup.unlink()
        self.target.rename(self.backup)
        self.target.symlink_to(self.backup)
        self.invoke("apply", 1)
        self.assertTrue(self.target.is_symlink())

    def test_other_filename(self):
        with self.assertRaises(fix.Refusal):
            fix.locate(self.root / "Astro.exe")


if __name__ == "__main__":
    unittest.main()
