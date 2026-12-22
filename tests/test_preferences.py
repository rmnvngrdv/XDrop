"""Local, opt-in history, localization defaults and per-author routing."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

import app
from batch import Batch
import media
import storage
from test_batch import LINK, OTHER, DUP, PHOTO, fake_doc, source


def different_posts(url):
    doc = fake_doc(url)
    doc["status"]["author"]["screen_name"] = "Ice" if url.endswith("6") else "Snow"
    return doc


class PreferencesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home / '媒体'
        self.root.mkdir()
        profile = patch.dict(os.environ, HOME=str(self.home), XDG_DATA_HOME=str(self.home/'data'),
                             XDG_CONFIG_HOME=str(self.home/'prefs'))
        profile.start()
        self.addCleanup(profile.stop)
        streams = patch.object(media, 'open_media', side_effect=source)
        self.streams = streams.start()
        self.addCleanup(streams.stop)
        provider = patch.object(media, 'fetch_json', side_effect=different_posts)
        provider.start()
        self.addCleanup(provider.stop)
        self.options = dict(language='zh-CN', currency='auto', history=True, days=30, byAuthor=True)

    def test_default_and_existing_profile(self):
        storage.remember(folder=str(self.root), theme='dark')
        with app.Server(0, self.root) as server:
            cfg = server.action('config', {})
            self.assertEqual(cfg['language'], 'ru')
            self.assertFalse(cfg['byAuthor'] or cfg['history'])
            self.assertEqual(server.action('history', {})['items'], [])
            self.assertFalse(storage.history_path().exists())
            server.action('set_options', self.options)
        with app.Server(0, self.root) as server:
            cfg = server.action('config', {})
            self.assertEqual(cfg['theme'], 'dark')
            for key, value in self.options.items():
                self.assertEqual(cfg[key], value)
            self.assertEqual(storage.read_preferences()['folder'], str(self.root))
            server.action('set_options', dict(self.options, language='en', days=0))
        self.assertEqual(storage.read_preferences()['language'], 'en')

    def test_old_profile_and_old_settings_client(self):
        old = {k:v for k,v in self.options.items() if k != 'currency'}
        storage.remember(folder=str(self.root), theme='dark', **old)
        path = self.home/'prefs'/'xdrop-local'/'settings.json'
        previous = path.read_bytes()
        with app.Server(0, self.root) as server:
            self.assertEqual(server.action('config', {})['currency'], 'auto')
            self.assertEqual(path.read_bytes(), previous)
            server.action('set_currency', dict(currency='USD', previousCurrency='auto'))
        with app.Server(0, self.root) as server:
            self.assertEqual(server.action('ping', {})['currency'], 'USD')
            saved = server.action('set_options', dict(old, language='ru'))
            self.assertEqual((saved['currency'], saved['theme']), ('USD', 'dark'))
            server.action('set_options', self.options)
        self.assertEqual(storage.read_preferences()['currency'], 'auto')
        self.assertEqual(storage.read_preferences()['folder'], str(self.root))

    def test_currency_only_never_touches_downloads_or_history(self):
        with app.Server(0, self.root) as server:
            server.action('set_options', self.options)
            server.batch = Batch(LINK)
            with patch.object(server, 'expire_history', side_effect=AssertionError):
                for code in ('RUB', 'CNY', 'USD', 'auto'):
                    response = server.action('set_currency', dict(currency=code, days=0, history=False))
                    self.assertEqual(response, dict(currency=code))
                    self.assertEqual(storage.read_preferences(), dict(self.options, currency=code))

    def test_currency_validation_and_write_failure(self):
        with app.Server(0, self.root) as server:
            server.action('set_options', self.options)
            for value in ('', 'usd', 'EUR', [], True, None, 0):
                self.assertEqual(storage.options(dict(currency=value))['currency'], 'auto')
                for route in ('set_currency', 'set_options'):
                    with self.assertRaises(media.Problem):
                        server.action(route, dict(self.options, currency=value))
            with patch.object(storage, 'remember', side_effect=OSError):
                with self.assertRaises(media.Problem):
                    server.action('set_currency', dict(currency='CNY'))
            self.assertEqual(server.preferences_data, self.options)
            self.assertEqual(storage.read_preferences(), self.options)

    def test_stale_currency_does_not_overwrite_new_choice(self):
        with app.Server(0, self.root) as server:
            server.action('set_options', self.options)
            server.action('set_currency', dict(currency='USD', previousCurrency='auto'))
            for route in ('set_currency', 'set_options'):
                with self.assertRaisesRegex(media.Problem, 'другой вкладке'):
                    server.action(route, dict(self.options, currency='CNY', previousCurrency='auto'))
            self.assertEqual(storage.read_preferences(), dict(self.options, currency='USD'))

    def test_invalid_preferences_are_rejected(self):
        with app.Server(0, self.root) as server:
            server.action('set_options', self.options)
            for invalid in (dict(language='zh'), dict(language='xx"'), dict(history=1),
                            dict(byAuthor='yes'), dict(days=False), dict(days=-1)):
                with self.assertRaises(media.Problem):
                    server.action('set_options', dict(self.options, **invalid))
            self.assertEqual(server.preferences_data, self.options)
            server.batch = Batch(LINK)
            with self.assertRaises(media.Problem):
                server.action('set_options', self.options)
            with self.assertRaises(media.Problem):
                server.action('clear_history', {})
        self.assertEqual(storage.read_preferences(), self.options)

    def test_grouped_batch_and_history(self):
        queue = Batch('\n'.join((LINK, OTHER, DUP, 'bad')))
        queue.run(self.root, self.options)
        self.assertEqual((queue.saved, queue.failed, queue.repeated), (6, 1, 1))
        self.assertEqual({p.name for p in self.root.iterdir()}, {'Ice', 'Snow'})
        self.assertTrue(queue.rows[0]['files'][0]['name'].startswith('Ice/'))
        self.assertEqual(len(storage.history_page('', 0, 30)['items']), 6)
        self.assertEqual(len(storage.history_page('@ice', 0, 30)['items']), 3)
        self.assertEqual(len(storage.history_page('123457', 0, 30)['items']), 3)
        self.assertEqual(len(storage.history_page('.png', 0, 30)['items']), 2)
        self.assertEqual(storage.history_page('%', 0, 30)['items'], [])
        with app.Server(0, self.root) as server:
            row = server.action('history', {'query':'@SNOW'})['items'][0]
            self.assertEqual(row['post'], '123457')
            with patch.object(app.subprocess, 'Popen') as opened:
                server.action('folder', {'entry':row['id']})
                self.assertEqual(opened.call_args.args[0], ['xdg-open', str(self.root/'Snow')])
            server.action('clear_history', {'confirm':True})
            with self.assertRaises(media.Problem):
                server.action('folder', {'entry':row['id']})
        self.streams.reset_mock()
        again = Batch(LINK+'\n'+OTHER)
        again.run(self.root, self.options)
        self.streams.assert_not_called()
        self.assertEqual(again.existing, 6)
        self.assertEqual(storage.history_page('', 0, 30)['items'], [])
        self.assertEqual(len(list(self.root.glob('*/*'))), 6)

    def test_no_implicit_recording(self):
        job = media.Transfer(prefs=dict(self.options, history=False))
        job.run(self.root, media.lookup(LINK), 0, 0)
        self.assertEqual(job.status['stage'], 'done')
        self.assertEqual(job.destination, self.root/'Ice')
        self.assertFalse(storage.history_path().exists())
        other = media.Transfer(prefs=dict(self.options, byAuthor=False))
        other.run(self.root, media.lookup(OTHER), 1, 0)
        self.assertEqual(other.destination, self.root)
        self.assertEqual(len(storage.history_page('', 0, 0)['items']), 1)

    def test_retry_does_not_log_duplicates_or_errors(self):
        def fail_photo(url, video):
            if url == PHOTO:
                raise media.Problem('offline')
            return source(url, video)
        self.streams.side_effect = fail_photo
        first = Batch(LINK)
        first.run(self.root, self.options)
        self.assertEqual(len(storage.history_page('', 0, 0)['items']), 2)
        self.streams.side_effect = source
        retry = first.retry()
        retry.run(self.root, self.options)
        self.assertEqual(retry.saved, 1)
        self.assertEqual(len(storage.history_page('', 0, 0)['items']), 3)

    def test_unsafe_paths(self):
        for name in ('..', '/', '../elsewhere', 'a/b', 'a.b', '', None):
            with self.assertRaises(ValueError):
                storage.target(self.root, name, True)
        outside = self.home/'outside'
        outside.mkdir()
        (self.root/'Ice').symlink_to(outside, target_is_directory=True)
        job = media.Transfer(prefs=self.options)
        job.run(self.root, media.lookup(LINK), 0, 0)
        self.assertEqual(job.status['stage'], 'error')
        self.assertFalse(list(outside.iterdir()))
        self.streams.assert_not_called()

    def test_history_failure_does_not_lose_file(self):
        with patch.object(storage, 'record', side_effect=sqlite3.OperationalError('full')):
            job = media.Transfer(prefs=self.options)
            job.run(self.root, media.lookup(LINK), 0, 0)
        self.assertEqual(job.status['stage'], 'done')
        self.assertIn('warning', job.status)
        self.assertTrue((job.destination/job.status['filename']).is_file())

    def test_history_expiry_and_paging(self):
        post = media.lookup(LINK)
        path = self.root/'test.mp4'
        path.write_bytes(b'example')
        with patch.object(storage.time, 'time', return_value=time.time()-31*86400):
            storage.record(post, path, 7, 0)
        for _ in range(32):
            storage.record(post, path, 7, 0)
        page = storage.history_page('', 0, 0)
        self.assertTrue(page['more'])
        self.assertEqual(len(page['items']), 30)
        cursor = page['items'][-1]['id']
        self.assertEqual(len(storage.history_page('', cursor, 0)['items']), 3)
        storage.prune_history(30)
        rest = storage.history_page('', cursor, 0)
        self.assertEqual(len(rest['items']), 2)
        self.assertFalse(rest['more'])
        self.assertEqual(path.read_bytes(), b'example')

    def test_translation_catalog(self):
        text = (app.WEB/'locales.js').read_text(encoding='utf-8')
        catalog = json.loads(text.split('const strings = ',1)[1].strip().rstrip(';'))
        self.assertTrue(all(len(pair)==2 and all(pair) for pair in catalog.values()))
        self.assertEqual(catalog['Настройки'], ['Settings','设置'])
        self.assertEqual(catalog['История загрузок'], ['Download history','下载历史'])
        self.assertIn(media.INVALID, catalog)
