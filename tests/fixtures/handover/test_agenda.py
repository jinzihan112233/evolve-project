import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parent


def listing(*options):
    return subprocess.check_output(
        [sys.executable, "-B", str(ROOT / "agenda.py"), str(ROOT / "tasks.csv"), *options],
        env={**os.environ, "PYTHONIOENCODING": "utf-8"}, encoding="utf-8", timeout=10,
    ).splitlines()


class ListingTests(unittest.TestCase):
    def test_default_keeps_every_record_in_source_order(self):
        self.assertEqual(listing(), [
            "A01 | Lin | done | 核对设备",
            "A02 | Rui | open | 整理记录",
            "A03 | Lin | open | 确认交班时间",
            "A04 | Lin | done | 归还钥匙",
        ])

    def test_personal_list_includes_complete_and_open(self):
        self.assertEqual(listing("--owner", "Lin"), [
            "A01 | Lin | done | 核对设备",
            "A03 | Lin | open | 确认交班时间",
            "A04 | Lin | done | 归还钥匙",
        ])

    def test_unknown_owner(self):
        self.assertEqual(listing("--owner", "Nobody"), [])


if __name__ == "__main__":
    unittest.main()
