import unittest
from unittest.mock import patch
import tempfile
from pathlib import Path
from batch import Batch
import media
from test_batch import LINK, OTHER, source, fake_doc, PHOTO


class Filters(unittest.TestCase):
    def test_photo_only(self):
        with tempfile.TemporaryDirectory() as d, patch.dict('os.environ', XDG_DATA_HOME=d), \
                patch.object(media, 'fetch_json', side_effect=fake_doc), \
                patch.object(media, 'open_media', side_effect=source) as stream:
            queue = Batch(LINK, True, ['photo'])
            queue.run(Path(d))
            stream.assert_called_once_with(PHOTO, False)
            self.assertEqual(queue.filtered, 2)
            self.assertEqual(queue.saved, 1)
            self.assertFalse(queue.gif)

    def test_retry_retains_choice(self):
        batch = Batch("invalid", False, ["photo", "video"])
        batch.run(Path("."))
        self.assertEqual(batch.retry().kinds, batch.kinds)
        for bad in [[], "video", ["audio"]]:
            self.assertRaises(media.Problem, Batch, LINK, False, bad)
