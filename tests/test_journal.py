import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "evolve-project" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import journal


class JournalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="two roots 空 ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "main"
        self.root.mkdir()
        self.db = journal.Store(self.root)

    def test_empty_is_read_only_and_invalid_transactions_do_not_publish(self):
        self.assertEqual(self.db.read()["rev"], 0)
        self.assertEqual(list(self.root.iterdir()), [])
        with self.assertRaises(RuntimeError), self.db.write() as state:
            state["notes"] = ["never committed"]
            raise RuntimeError()
        self.assertNotIn("notes", self.db.read())

    def test_recovery_needs_explicit_verification(self):
        with self.db.write() as state:
            state["goal"] = "one"
        with self.db.write() as state:
            state["goal"] = "two"
        self.db.file.write_bytes(b"{")
        with self.assertRaises(ValueError):
            self.db.read()
        self.assertEqual(self.db.backup()["goal"], "two")
        with self.assertRaises(ValueError), self.db.write():
            pass
        with self.assertRaises(ValueError):
            self.db.repair(1)
        self.db.repair(2)
        self.assertEqual(self.db.read()["goal"], "two")
        self.assertTrue(self.db.read()["recovery_required"])

    def test_moved_record_and_edited_record_are_not_live_authority(self):
        with self.db.write() as state:
            state["notes"] = []
        second = self.root.with_name("copy")
        shutil.copytree(self.root, second)
        with self.assertRaises(ValueError):
            journal.Store(second).read()
        payload = json.loads(self.db.file.read_text(encoding="utf-8"))
        payload["state"]["notes"] = ["changed"]
        self.db.file.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.db.read()

    def test_scope_changed_and_escape(self):
        (self.root / "你好.txt").write_text("old")
        baseline = journal.snapshot(self.root, ["你好.txt", "new.txt"])
        self.assertFalse(journal.drift(self.root, baseline))
        self.assertEqual(journal.snapshot(self.root, [r".\new.txt"]), {"new.txt": None})
        (self.root / "你好.txt").write_text("new")
        self.assertEqual(journal.drift(self.root, baseline), ["你好.txt"])
        for bad in [
            "../out",
            ".git/config",
            ".evolve/state.json",
            ".",
            "/file",
            "C:/file",
            "dir/../../file",
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                journal.snapshot(self.root, [bad])

    def test_process_lock_releases_after_failure(self):
        child = [
            sys.executable,
            "-B",
            "-c",
            'from pathlib import Path; import journal,sys; d=journal.Store(Path(sys.argv[1]));\nwith d.write() as s: s["x"]=1',
            str(self.root),
        ]
        with self.db.write():
            attempt = subprocess.run(child, cwd=SCRIPTS, capture_output=True, timeout=10)
            self.assertNotEqual(attempt.returncode, 0)
            self.assertIn(b"busy", attempt.stderr)
        subprocess.run(child, cwd=SCRIPTS, check=True, timeout=10)
        self.assertEqual(self.db.read()["x"], 1)

    @unittest.skipUnless(shutil.which("git"), "Git unavailable")
    def test_project_identity_survives_git_initialization(self):
        key = self.db.read()["project_id"]
        with self.db.write() as state:
            state["notes"] = ["before init"]
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.assertEqual(journal.Store(self.root).read()["project_id"], key)

    def test_state_link_rejected(self):
        elsewhere = self.root.with_name("elsewhere")
        elsewhere.mkdir()
        try:
            (self.root / ".evolve").symlink_to(elsewhere, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                self.skipTest("symbolic links unavailable")
            # Windows junctions work even when ordinary symbolic links are unavailable.
            subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    "$ErrorActionPreference='Stop'; New-Item -ItemType Junction -Path $env:LINKDIR -Target $env:TARGETDIR | Out-Null",
                ],
                env={**os.environ, "LINKDIR": str(self.root / ".evolve"), "TARGETDIR": str(elsewhere)},
                timeout=20,
                check=True,
            )
            self.addCleanup(os.rmdir, self.root / ".evolve")
        with self.assertRaises(ValueError), self.db.write():
            pass
        self.assertEqual(list(elsewhere.iterdir()), [])
