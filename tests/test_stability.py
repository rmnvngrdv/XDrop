"""Offline recovery, privacy and interruption tests for the 2.2.2 release candidate."""
from concurrent.futures import ThreadPoolExecutor
import errno
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import app
from batch import Batch
import checkpoint
import gallery
import media
import proxymania as pm
import proxy_net
import routing
import storage
from test_batch import LINK, fake_doc, source
from test_proxymania import KEY, Provider, BUY


class Stability(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name)
        self.folder = self.parent / '媒体'
        self.folder.mkdir()
        env = patch.dict(os.environ, XDG_CONFIG_HOME=tmp.name, XDG_DATA_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.pool = routing.Pool()
        self.provider = Provider()
        self.panel = pm.Panel(self.pool, self.provider.send)
        self.state = self.panel.command(dict(op='connect', key=KEY))

    def call(self, op, **args):
        return self.panel.command(dict(op=op, revision=self.state['revision'], **args))

    def test_limit_rejects_locally_without_spending_check_slots(self):
        ids = [self.state['rows'][0]['ref']]
        self.provider.overrides['check_proxies'] = dict(status='error', code='check limit', retry_after=45)
        with patch.object(pm.time, 'monotonic', return_value=100) as clock:
            for _ in range(7):
                self.assertRaisesRegex(pm.Issue, pm.WAIT, self.call, 'check', ids=ids)
            self.assertEqual(self.panel.limits(), dict(wait=45, checks=[60]))
            self.assertEqual(sum(m == 'check_proxies' for m, _, _ in self.provider.calls), 1)
            clock.return_value = 145
            self.provider.overrides.clear()
            self.call('check', ids=ids)
            self.assertEqual(self.panel.limits(), dict(wait=0, checks=[15, 60]))
            clock.return_value = 205
            self.assertFalse(self.panel.limits()['checks'])

    def test_invalid_second_row_does_not_change_first(self):
        self.provider.overrides['check_proxies'] = dict(status='ok', items=[
            dict(id=1, alive=True), dict(id=2, alive='wrong')])
        self.assertRaises(pm.Issue, self.call, 'check', ids=list(self.panel.rows))
        self.assertFalse(any('check' in r for r in self.panel.rows.values()))

    def test_two_instances_only_one_payment(self):
        other = pm.Panel(routing.Pool(), self.provider.send)
        other.command(dict(op='connect', key=KEY))
        def prepare(panel):
            return panel.command(dict(op='prepare', revision=panel.revision, **BUY))['preview']['token']
        plans = [(p, prepare(p)) for p in (self.panel, other)]
        start = threading.Barrier(2)
        def submit(pair):
            panel, token = pair
            start.wait(timeout=3)
            try:
                return panel.command(dict(op='execute', token=token, revision=panel.revision, confirm=True))['submitted']
            except pm.Issue:
                return False
        with ThreadPoolExecutor(2) as workers:
            self.assertEqual(sum(workers.map(submit, plans)), 1)
        self.assertEqual(sum(m == 'buy_proxies' for m, _, _ in self.provider.calls), 1)

    def test_exiting_app_declines_account_actions(self):
        with app.Server(0, self.folder) as srv:
            srv.stopping = True
            srv.provider.send = self.provider.send
            self.assertRaises(media.Problem, srv.action, 'proxymania', dict(op='connect', key=KEY))
            self.assertFalse(srv.provider.key)

    def test_route_summary_uses_no_secrets_and_detects_an_empty_region(self):
        with app.Server(0, self.folder) as srv:
            pool = srv.pool
            pool.command(dict(op='import', text='one.example.org:1080:demo:dummy',
                              country='NL', revision=pool.revision))
            pool.command(dict(op='import', text='two.example.org:1080',
                              country='VN', revision=pool.revision))
            pool.command(dict(op='set', mode='round', region='NL', revision=pool.revision))
            summary = dict(mode='round', region='NL', locked=False)
            self.assertEqual(srv.config()['route'], summary)
            pool.command(dict(op='delete', ids=[next(iter(pool.rows))], confirm=True, revision=pool.revision))
            self.assertEqual(srv.action('ping', {})['route'], dict(summary, locked=True))
            self.assertRaises(routing.fmt.Invalid, pool.choose)

    def test_batch_throttle_does_not_count_normal_pacing(self):
        now = [101.0]
        queue = Batch(LINK)
        queue.pool = self.pool
        budget = self.pool.budget = routing.Budget(lambda: now[0])
        self.assertTrue(budget.take(queue.stop))
        self.assertEqual(queue.snapshot()['retryIn'], 0)
        budget.defer(66)
        now[0] += 2.1
        budget.defer(2)
        self.assertEqual(queue.snapshot()['retryIn'], 64)
        now[0] += 64
        self.assertEqual(queue.snapshot()['retryIn'], 0)

    def test_renamed_destination_not_recreated(self):
        with app.Server(0, self.folder) as srv:
            self.folder.rename(self.parent/'moved')
            self.assertRaisesRegex(media.Problem, storage.MISSING_FOLDER, srv.launch_batch, Batch(LINK))
            self.assertRaises(media.Problem, srv.action, 'folder', {})
            self.assertFalse(self.folder.exists())

    def test_changed_drive_needs_consent_after_restart(self):
        queue = Batch(LINK)
        queue.destination_id = storage.destination_id(self.folder)
        lease = checkpoint.Checkpoint()
        lease.start(queue, self.folder, storage.DEFAULTS)
        lease.close()
        self.folder.rename(self.parent/'old')
        self.folder.mkdir()
        with app.Server(0, self.folder) as srv, patch.object(media, 'fetch_json', fake_doc), \
                patch.object(media, 'open_media', source):
            self.assertRaisesRegex(media.Problem, storage.CHANGED_FOLDER, srv.action, 'batch_restore', {})
            self.assertFalse(list(self.folder.iterdir()))
            srv.action('batch_restore', dict(allowFolder=True))
            for _ in range(300):
                if not srv.batch.active:
                    break
                time.sleep(.01)
            self.assertEqual(srv.batch.saved, 3)

    def test_checkpoint_gap_or_bad_header_never_skips_a_row(self):
        for header in ['[]', '{"total":3,"folder":"/tmp"}']:
            lease = checkpoint.Checkpoint()
            try:
                with sqlite3.connect(str(lease.path)) as db:
                    db.execute('CREATE TABLE queue(n INTEGER PRIMARY KEY, payload TEXT)')
                    db.executemany('INSERT INTO queue VALUES (?,?)', [(0, header), (2, '{}')])
                db.close()
                self.assertEqual(checkpoint.pending(), dict(damaged=True))
                self.assertRaises(ValueError, lease.load)
            finally:
                lease.close(remove=True)

    def transfer(self, convert=None, history=False):
        with patch.object(media, 'fetch_json', fake_doc), patch.object(media, 'open_media', source):
            job = media.Transfer(prefs=dict(storage.DEFAULTS, history=history))
            job.run(self.folder, media.lookup(LINK), 0, 0, convert)
            return job.status

    def test_disk_full_and_ffmpeg_exit_leave_no_fragments(self):
        original = self.folder / 'existing.mp4'
        original.write_bytes(b'old')
        with patch.object(media, 'publish', side_effect=OSError(errno.ENOSPC, 'full')):
            self.assertIn('места', self.transfer()['message'])
        with patch.object(media, 'FFMPEG', '/bin/false'):
            self.assertEqual(self.transfer('mp3')['stage'], 'error')
        self.assertEqual(list(self.folder.iterdir()), [original])
        self.assertEqual(original.read_bytes(), b'old')

    def test_corrupt_history_keeps_media(self):
        storage.history_path().write_bytes(b'damaged history')
        status = self.transfer(history=True)
        self.assertIn('warning', status)
        self.assertTrue((self.folder/status['filename']).is_file())
        self.assertEqual(self.transfer(history=True)['stage'], 'existing')

    def test_stalled_curl_read_interrupts_and_reaps_process(self):
        stop = threading.Event()
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        with patch.object(proxy_net.shutil, 'which', return_value='/fixture/curl'), \
                patch.object(proxy_net.fmt, 'resolve', return_value='127.0.0.1'), \
                patch.object(proxy_net.subprocess, 'Popen', return_value=child):
            timer = threading.Timer(.1, stop.set)
            timer.start()
            try:
                with ThreadPoolExecutor(1) as executor:
                    future = executor.submit(proxy_net.Stream, dict(protocol='socks5', port=1080,
                        address='fixture.example.org', login=''), 'https://example.org/', {}, 5, False, stop)
                    self.assertRaises(InterruptedError, future.result, 3)
                self.assertIsNotNone(child.poll())
                self.assertTrue(child.stdout.closed)
            finally:
                timer.cancel()
                proxy_net.finish(child)

    def test_thumbnail_cache_stays_bounded(self):
        view = gallery.Gallery()
        with patch.object(gallery, 'thumbnail', return_value=b'x'*1024**2):
            for i in range(12):
                with tempfile.TemporaryFile() as f:
                    f.write(bytes(i))
                    f.flush()
                    view.thumb(f, 'video/mp4')
        self.assertLessEqual(view.cache_bytes, 8*1024**2)
        self.assertLessEqual(len(view.cache), 8)

    def test_5000_proxies_roundtrip_and_bounded_check(self):
        raw = '\n'.join('p%s.example.org:1080:user:sample' % n for n in range(5000))
        result = self.pool.command(dict(op='import', revision=self.pool.revision, text=raw))
        self.assertEqual(len(result['rows']), 5000)
        keys = list(self.pool.rows)
        exported = self.pool.command(dict(op='export', ids=keys, confirm=True,
                                         revision=self.pool.revision))['value']
        self.assertEqual(exported.strip(), raw)
        for extra in ('one.example.org:1080', raw+'\none.example.org:1080'):
            self.assertRaisesRegex(routing.fmt.Invalid, '5000', self.pool.command,
                                   dict(op='import', revision=self.pool.revision, text=extra))
        self.assertEqual(keys, list(self.pool.rows))
        with patch.object(proxy_net, 'Stream', return_value=io.BytesIO()) as transport:
            self.assertRaises(routing.fmt.Invalid, self.pool.command,
                              dict(op='check', id=keys[0], delta=True, revision='stale'))
            transport.assert_not_called()
            change = self.pool.command(dict(op='check', id=keys[-1], delta=True, revision=self.pool.revision))
        self.assertEqual(change['row']['id'], keys[-1])
        self.assertLess(len(json.dumps(change)), 512)
        self.assertNotIn('sample', json.dumps(change))

    def test_provider_delta_includes_only_checked_ids(self):
        selected = list(self.panel.rows)[:1]
        change = self.call('check', ids=selected, delta=True)
        self.assertEqual(list(change['updates']), selected)
        self.assertNotIn('rows', change)
        self.assertNotIn('plans', change)
        self.assertTrue(change['updates'][selected[0]]['alive'])
        self.assertLess(len(json.dumps(change)), 512)
        self.assertNotIn(KEY, json.dumps(change))

    def test_deep_history_and_unicode_export(self):
        with storage.journal(0) as db:
            db.executemany("INSERT INTO downloads VALUES (?,0,'Test','1','/demo','ЗИМА.jpg',1)",
                           [(n,) for n in range(1, 202)])
        self.assertEqual(storage.history_page('', 50, 0)['items'][0]['id'], 49)
        page = storage.history_page('зима', 30, 0)
        self.assertFalse(page['more'])
        self.assertEqual(len(page['items']), 29)
        self.assertEqual(storage.export_history('зима', 0).count('ЗИМА.jpg'), 201)
