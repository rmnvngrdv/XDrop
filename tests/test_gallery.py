import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import media
import gallery
from batch import Batch
from test_batch import LINK, fake_doc, source


class LocalGallery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "Downloads"
        ctx = patch.dict(os.environ, XDG_DATA_HOME=temp.name)
        ctx.start()
        self.addCleanup(ctx.stop)
        with patch.object(media, "fetch_json", side_effect=fake_doc), patch.object(media, "open_media", side_effect=source):
            Batch(LINK).run(self.root)
        self.gallery = gallery.Gallery()

    def test_only_indexed(self):
        (self.root/"private.jpg").write_bytes(b"private")
        rows = self.gallery.scan(self.root)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all("private" not in row['name'] for row in rows))
        self.assertRaises(ValueError, self.gallery.entry, self.root, "../private.jpg")
        self.assertRaises(ValueError, self.gallery.entry, self.root.parent, rows[0]['id'])

    def test_modified_files_and_links(self):
        row = self.gallery.scan(self.root)[0]
        with self.gallery.open(self.root, row['id']) as (stream, length, mime):
            self.assertEqual(len(stream.read()), length)
        path = self.root / row['name']
        path.write_bytes(b"x"*length)
        self.assertRaises(ValueError, self.gallery.entry, self.root, row['id'])
        self.assertEqual(len(self.gallery.scan(self.root)), 2)
        path.unlink()
        path.symlink_to(next(p for p in self.root.iterdir() if p.is_file()))
        self.assertEqual(len(self.gallery.scan(self.root)), 2)

    def test_seek(self):
        self.assertEqual(gallery.byte_range('bytes=-10', 100), (90,99))
        self.assertEqual(gallery.byte_range('bytes=10-19', 100), (10,19))
        self.assertEqual(gallery.byte_range('bytes=3-', 100), (3,99))
        for value in ('bytes=80-1', 'bytes=100-', 'bytes=', 'bytes=0-1,3-4'):
            self.assertRaises(ValueError, gallery.byte_range, value, 100)

    def test_star_tags_restart_and_clear(self):
        row = self.gallery.scan(self.root)[0]
        record = self.gallery.entry(self.root, row["id"])
        gallery.update(record, dict(favorite=True))
        tags = [" Зима ", "зима", "冬天", "snow"]
        saved = gallery.update(record, dict(tags=tags))
        self.assertEqual(saved, dict(favorite=True, tags=["Зима", "冬天", "snow"]))
        new = gallery.Gallery()
        restored = next(r for r in new.scan(self.root) if r["name"]==row["name"])
        self.assertTrue(restored["favorite"])
        self.assertEqual(restored["tags"], saved["tags"])
        gallery.update(record, dict(favorite=False, tags=[]))
        self.assertFalse(gallery.annotations())

    def test_invalid_tags(self):
        item = self.gallery.scan(self.root)[0]
        record = self.gallery.entry(self.root, item['id'])
        for invalid in ({"tags":["a"*41]}, {"favorite":1}, {"tags":[str(n) for n in range(13)]}):
            self.assertRaises(ValueError, gallery.update, record, invalid)
