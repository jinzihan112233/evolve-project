import tempfile
import unittest
from pathlib import Path

import recipe


class SheetTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / '牛奶 餐包.csv'
        self.path.write_text('原料,单位,用量\n酵母,g,0.1\n牛奶,ml,70\n', encoding='utf-8')

    def test_scale_and_read_back(self):
        target = self.path.with_name('今早.csv')
        recipe.save(target, recipe.scale(recipe.load(self.path), '3'))
        self.assertEqual([str(row[2]) for row in recipe.load(target)], ['0.3', '210'])

    def test_refuse_invalid_quantity(self):
        self.path.write_text('原料,单位,用量\n酵母,g,-1\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            recipe.load(self.path)

    def test_never_replace(self):
        with self.assertRaises(FileExistsError):
            recipe.save(self.path, recipe.load(self.path))
