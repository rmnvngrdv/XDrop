import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import app
import checkpoint
import media
import storage
from batch import Batch
from test_batch import LINK, OTHER, source, fake_doc


class Checkpoints(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        for ctx in [patch.dict('os.environ', XDG_DATA_HOME=temp.name, XDG_CONFIG_HOME=temp.name),
                    patch.object(media, 'fetch_json', side_effect=fake_doc),
                    patch.object(media, 'open_media', side_effect=source)]:
            ctx.start()
            self.addCleanup(ctx.stop)

    def wait_until(self, predicate):
        for _ in range(250):
            if predicate():
                return
            time.sleep(.01)
        self.fail('queue timed out')

    def test_resume_and_discard(self):
        b = Batch(LINK+'\n'+OTHER, kinds=['photo'])
        lease = checkpoint.Checkpoint()
        lease.start(b, self.folder, storage.DEFAULTS)
        self.assertRaises(media.Problem, checkpoint.Checkpoint)
        first = Batch(LINK, kinds=['photo'])
        first.run(self.folder)
        lease.append(1, first.rows[0])
        lease.close()
        self.assertEqual(checkpoint.pending()['done'], 1)
        with app.Server(0, self.folder) as server:
            with patch.object(media, 'lookup', wraps=media.lookup) as fetch:
                server.action('batch_restore', {})
                self.wait_until(lambda: not server.batch.active)
                self.assertEqual([c.args[0] for c in fetch.call_args_list], [OTHER])
            self.assertEqual(server.batch.saved, 2)
            self.assertEqual(server.batch.filtered, 4)
            self.assertIsNone(checkpoint.pending())
            lease = checkpoint.Checkpoint()
            lease.start(b, self.folder, storage.DEFAULTS)
            lease.close()
            server.action("batch_discard", {})
            self.assertIsNone(checkpoint.pending())
            self.assertEqual(len(list(self.folder.glob('*.png'))), 2)

    def test_display_currency_is_not_a_download_option(self):
        lease = checkpoint.Checkpoint()
        try:
            lease.start(Batch(LINK), self.folder, dict(storage.DEFAULTS, currency='USD'))
            doc, rows = lease.load()
            self.assertNotIn('currency', doc['prefs'])
            self.assertEqual(storage.options(doc['prefs']), storage.DEFAULTS)
        finally:
            lease.close()

    def test_pause_before_first_row(self):
        with app.Server(0, self.folder) as server:
            b = Batch(LINK)
            b.pause_requested.set()
            key = server.launch_batch(b, True)
            self.wait_until(lambda: b.paused)
            self.assertFalse(b.rows)
            self.assertTrue(b.snapshot()['durable'])
            server.action('batch_continue', key)
            self.wait_until(lambda: not b.active)
            self.assertEqual(b.saved, 3)
            self.assertFalse(checkpoint.filename().exists())

    def test_interrupt_keeps_checkpoint(self):
        with app.Server(0, self.folder) as server:
            b = Batch(LINK)
            b.pause_requested.set()
            server.launch_batch(b, True)
            self.wait_until(lambda: b.paused)
            b.suspended = True
            b.stop.set()
            self.wait_until(lambda: not b.active)
        with app.Server(0, self.folder) as server:
            self.assertEqual(server.config()['pending']['total'], 1)
            server.action('batch_restore', {})
            self.wait_until(lambda: not server.batch.active)
            self.assertIsNone(checkpoint.pending())
