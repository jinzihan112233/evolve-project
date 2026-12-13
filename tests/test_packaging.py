import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location(
    "package_skill", Path(__file__).resolve().parents[1] / "tools" / "package_skill.py"
)
package = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(package)


class PackageTests(unittest.TestCase):
    def test_reproducible_install_only(self):
        with tempfile.TemporaryDirectory() as folder:
            d = Path(folder).resolve()
            a = package.build(d / "one")
            b = package.build(d / "two")
            self.assertEqual(a["sha256"], b["sha256"])
            self.assertEqual(
                set(package.check_files(package.SOURCE)),
                {
                    p.relative_to(package.ROOT).as_posix()
                    for p in package.SOURCE.rglob("*")
                    if p.is_file() and "__pycache__" not in p.parts
                },
            )

    def test_rejected_broken_reference(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve() / "skill"
            shutil.copytree(package.SOURCE, root)
            with (root / "SKILL.md").open("a", encoding="utf8") as md:
                md.write("[no](not-real.md)")
            with self.assertRaises(ValueError):
                package.check_files(root)
