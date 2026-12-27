from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageChops

from automatic_stratagems.scan_artwork import badged_icon


class ArtworkTests(unittest.TestCase):
    def test_badge_changes_only_top_right_and_leaves_original_untouched(self):
        path = Path(self.enterContext(TemporaryDirectory())) / 'icon.png'
        Image.new('RGBA', (128, 128), 'blue').save(path)
        before = path.read_bytes()
        with Image.open(path) as source:
            original = source.convert('RGBA')
        result = badged_icon(str(path))
        box = ImageChops.difference(original, result).convert('RGB').getbbox()
        self.assertIsNotNone(box)
        self.assertGreater(box[0], original.width * .65)
        self.assertLess(box[3], original.height * .3)
        self.assertEqual(path.read_bytes(), before)
