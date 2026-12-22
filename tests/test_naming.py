import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import naming
import storage


class Naming(unittest.TestCase):
    def test_tokens(self):
        args = ("Ice", "12345", 1, "video", 1280, 720, "mp4")
        self.assertEqual(naming.stem("", True, *args), "12345_02_1280x720")
        self.assertEqual(naming.stem("", False, *args), "Ice_12345_02_1280x720")
        self.assertEqual(naming.stem("猫_{num}_{type}_{author}", True, *args), "猫_02_video_Ice")
        self.assertLessEqual(len(naming.stem("猫"*100, True, *args).encode()), 220)

    def test_reject_paths(self):
        for invalid in ["../unsafe", "/bad", "{author.name}", ".config", "{foo}", None, " "]:
            self.assertRaises(ValueError, naming.validate, invalid)

    def test_export_all_pages_and_filter(self):
        with tempfile.TemporaryDirectory() as d, patch.dict("os.environ", XDG_DATA_HOME=d):
            for _ in range(32):
                storage.record(dict(handle="Test", ident="123"), Path(d)/"=demo,测试.png", 456, 0)
            self.assertEqual(len(storage.export_history("wrong", 0).splitlines()), 1)
            rows = list(csv.reader(io.StringIO(storage.export_history("test", 0))))
            self.assertEqual(len(rows), 33)
            self.assertEqual(rows[1][3], "'=demo,测试.png")
