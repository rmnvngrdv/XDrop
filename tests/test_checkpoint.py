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

    def wait_until(self, predicate, stage='queue transition'):
        # A worker may commit both the download index and the checkpoint.
        # Bound the wait by elapsed time, allowing for SQLite's busy timeout.
        deadline = time.monotonic() + 10
        while not predicate():
            if time.monotonic() >= deadline:
                self.fail('Timed out waiting for ' + stage)
            time.sleep(.01)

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

    def test_retry_uses_the_report_snapshot_and_respects_history_opt_out(self):
        with app.Server(0, self.folder) as server:
            server.preferences_data = dict(storage.DEFAULTS, template='first_{id}', history=True)
            with patch.object(media, 'lookup', side_effect=media.Problem('offline')):
                job = server.action('batch', dict(text=LINK, kinds=['photo'], persist=True))
                self.wait_until(lambda: not server.batch.active, 'the initial failed lookup')
            self.assertEqual(server.batch.failed, 1)
            self.assertIsNone(checkpoint.pending())
            server.preferences_data = dict(storage.DEFAULTS, template='later_{id}', history=False)
            other = dict(text=OTHER, kinds=['video'], gif=True, persist=False)
            retry = server.action('batch_retry', dict(job, **other))
            self.wait_until(lambda: not server.batch.active, 'the retried download and checkpoint')
            data = server.action('batch_status', dict(retry, input=True))
            self.assertEqual(data['text'], LINK)
            self.assertTrue(data['durable'])
            self.assertFalse(data['gif'])
            self.assertEqual(data['kinds'], ['photo'])
            self.assertFalse(server.batch.prefs['history'])
            self.assertFalse(storage.history_page('', 0, 0)['items'])
            self.assertEqual(server.batch.prefs['template'], 'first_{id}')
            self.assertEqual(data['saved'], 1)
            self.assertTrue(data['rows'][0]['files'][0]['name'].startswith('first_'))
            self.assertIsNone(checkpoint.pending())

    def test_retry_cannot_silently_switch_to_another_destination(self):
        with app.Server(0, self.folder) as server:
            job = server.action('batch', dict(text='invalid', persist=False))
            self.wait_until(lambda: not server.batch.active)
            server.action('set_folder', dict(path=str(self.folder/'different')))
            with self.assertRaises(media.Problem):
                server.action('batch_retry', job)
            self.assertEqual(server.batch_key, job['job'])
            self.assertFalse(server.batch.active)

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
