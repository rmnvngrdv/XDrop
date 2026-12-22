"""Local storage and exactly which requests a retry sends, without external requests."""
import os
from concurrent.futures import ThreadPoolExecutor
import threading
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import app
from batch import Batch
import media
import storage
from test_batch import LINK, DUP, OTHER, PHOTO, fake_doc, source


class TestUpdates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.folder = self.root / 'Медиа из X'
        env = patch.dict(os.environ, HOME=str(self.root), XDG_DATA_HOME=str(self.root/'data'),
                         XDG_CONFIG_HOME=str(self.root/'config'))
        env.start()
        self.addCleanup(env.stop)
        meta = patch.object(media, 'fetch_json', side_effect=fake_doc)
        self.meta = meta.start()
        self.addCleanup(meta.stop)
        streams = patch.object(media, 'open_media', side_effect=source)
        self.streams = streams.start()
        self.addCleanup(streams.stop)

    def download(self, folder=None, quality=0):
        job = media.Transfer()
        job.run(folder or self.folder, media.lookup(LINK), 0, quality)
        return job.status

    def test_matches_across_sessions_and_modes(self):
        first = self.download()
        self.assertEqual(first['stage'], 'done')
        queue = Batch(DUP)
        queue.run(self.folder)
        self.assertEqual((queue.existing, queue.saved, queue.failed), (1, 2, 0))
        self.assertEqual(self.streams.call_count, 3)
        self.streams.reset_mock()
        fresh = Batch(LINK)
        fresh.run(self.folder)
        self.assertEqual((fresh.existing, fresh.saved, fresh.size), (3, 0, 0))
        self.assertEqual(self.download()['stage'], 'existing')
        self.streams.assert_not_called()
        self.assertEqual(len(list(self.folder.iterdir())), 3)

    def test_distinct_folders_and_qualities(self):
        self.assertEqual(self.download()['stage'], 'done')
        self.assertEqual(self.download(quality=1)['stage'], 'done')
        self.assertEqual(self.download(self.root/'elsewhere')['stage'], 'done')
        self.assertEqual(self.download(quality=1)['stage'], 'existing')
        self.assertEqual(self.streams.call_count, 3)

    def test_damaged_and_missing(self):
        path = self.folder / self.download()['filename']
        damaged = b"z" * path.stat().st_size
        path.write_bytes(damaged)
        new = self.download()
        self.assertEqual(new['stage'], 'done')
        copy = self.folder / new['filename']
        self.assertNotEqual(copy, path)
        self.assertEqual(path.read_bytes(), damaged)
        self.assertEqual(self.download()['stage'], 'existing')
        copy.unlink()
        self.assertEqual(self.download()['stage'], 'done')
        self.assertEqual(self.streams.call_count, 3)
        self.assertEqual(path.read_bytes(), damaged)

    def test_old_version_without_index(self):
        original = self.download()
        (self.root/'data/xdrop-local/files.sqlite3').unlink()
        self.assertEqual(self.download()['filename'], original['filename'])
        self.assertEqual(self.download()['stage'], 'existing')
        self.assertEqual(self.streams.call_count, 2)
        self.assertEqual(len(list(self.folder.iterdir())), 1)

    def test_two_concurrent_requests_publish_one_file(self):
        barrier = threading.Barrier(2, timeout=5)

        def wait_for_both(url, video):
            barrier.wait()
            return source(url, video)

        self.streams.side_effect = wait_for_both
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(self.download) for _ in range(2)]
            results = [future.result(timeout=10) for future in jobs]
        self.assertEqual(sorted(result["stage"] for result in results), ["done","existing"])
        self.assertEqual(len(list(self.folder.iterdir())), 1)

    def test_fallback_without_writable_index(self):
        (self.root/'data').write_text("unavailable")
        self.assertEqual(self.download()['stage'], 'done')
        self.assertEqual(self.download()['stage'], 'existing')
        self.assertEqual(len(list(self.folder.iterdir())), 1)

    def test_query_tags_and_formats(self):
        post = media.lookup(LINK)
        item = post['items'][2]
        option = item['options'][0]
        key = storage.variant_key(post, item, option, None)
        new = dict(option, url=option['url']+'?tag=42')
        self.assertEqual(key, storage.variant_key(post, item, new, None))
        self.assertNotEqual(key, storage.variant_key(post, item, option, 'gif'))

    def test_partial_failure_multiple_rounds(self):
        misses = 0

        def intermittent(url, video):
            nonlocal misses
            if url == PHOTO:
                misses += 1
                if misses in (1, 3):
                    raise media.Problem("Прервано")
            return source(url, video)

        self.streams.side_effect = intermittent
        first = Batch(LINK+'\n\n'+DUP+'\n'+OTHER)
        first.run(self.folder)
        self.assertEqual((first.saved, first.failed, first.repeated), (5, 1, 1))
        for expected in [1, 0]:
            again = first.retry()
            self.assertEqual(again.text, LINK)
            self.meta.reset_mock()
            self.streams.reset_mock()
            again.run(self.folder)
            self.assertEqual(again.failed, expected)
            self.assertEqual(again.rows[0]['previous'], 2)
            self.assertEqual(self.meta.call_count, 1)
            self.streams.assert_called_once_with(PHOTO, False)
            first = again
        self.assertEqual(len(list(self.folder.iterdir())), 6)
        with self.assertRaises(media.Problem):
            first.retry()

    def test_stop_does_not_retry(self):
        job = Batch(LINK+'\n'+OTHER)
        with self.assertRaises(media.Problem):
            job.retry()
        job.stop.set()
        job.run(self.folder)
        with self.assertRaises(media.Problem):
            job.retry()

    def test_picker_and_preferences(self):
        self.assertTrue(storage.browse('~/Медиа из X')['create'])
        self.assertFalse(self.folder.exists())
        self.assertEqual(storage.choose('~/Медиа из X'), self.folder)
        (self.folder/'Папка 1').mkdir()
        (self.folder/'.hidden').mkdir()
        (self.folder/'test.txt').write_text('hello')
        data = storage.browse(str(self.folder))
        self.assertEqual(data['folders'], ['Папка 1'])
        self.assertEqual(data['parent'], str(self.root))
        with app.Server(0, self.root) as server:
            server.action('set_theme', {'theme':'dark'})
            server.action('set_folder', {'path':'~/Медиа из X'})
            self.assertEqual(server.config()['folder'], str(self.folder))
            for wrong in [None, 'relative', '', str(self.folder/'test.txt')]:
                with self.assertRaises(media.Problem):
                    server.action('set_folder', {'path':wrong})
            with self.assertRaises(media.Problem):
                server.action('set_theme', {'theme':'<invalid>'})
            with self.assertRaises(media.Problem):
                server.action('batch', {'text':LINK,'folder':str(self.root)})
            server.batch = Batch(LINK)
            with self.assertRaises(media.Problem):
                server.action('set_folder', {'path':str(self.root)})
        self.assertEqual(storage.read_preferences(), dict(theme='dark', folder=str(self.folder)))
        with app.Server(0, self.folder) as server:
            self.assertEqual(server.config()['theme'], 'dark')

    def test_report_keeps_its_own_folder(self):
        with app.Server(0, self.folder) as server:
            server.batch = Batch(LINK)
            server.batch.run(self.folder)
            server.batch_key = 'report'
            server.action('set_folder', {'path':'~/Новая папка'})
            with patch.object(app.subprocess, 'Popen') as opened:
                server.action('folder', {'report':'report'})
                self.assertEqual(opened.call_args.args[0], ['xdg-open', str(self.folder)])
                with self.assertRaises(media.Problem):
                    server.action('folder', {'report':'obsolete'})
                with self.assertRaises(media.Problem):
                    server.action('batch_retry', {'job':'obsolete'})
