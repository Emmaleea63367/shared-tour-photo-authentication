"""核对原始图块的格式和指纹。"""
import hashlib
from pathlib import Path
import unittest

from materials import read_collection


class AssetTests(unittest.TestCase):
    def test_recorded_assets_match_bytes(self):
        folder = Path(__file__).resolve().parents[1] / "images"
        for row in read_collection("assets"):
            image = (folder / (row["id"] + ".png")).read_bytes()
            self.assertTrue(image.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertEqual(hashlib.sha256(image).hexdigest(), row["file_digest"])
