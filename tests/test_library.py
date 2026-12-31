"""Offline acceptance of incremental gallery scans and portable annotations."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import app
import collection
import gallery
import media
import storage


class Fixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home / 'Локальные 文件'
        self.root.mkdir()
        self.env = patch.dict(os.environ, HOME=temp.name, XDG_CONFIG_HOME=temp.name,
                              XDG_DATA_HOME=str(self.home/'source'))
        self.env.start()
        self.addCleanup(self.env.stop)
        self.view = gallery.Gallery()
        self.addCleanup(self.view.shutdown)

    def seed(self, count):
        with storage.Matches(self.root, 'demo', lambda: None).db() as db:
            for i in range(count):
                path = self.root / ('sample-%03d.jpg' % i if i % 2 else 'Demo/снег-%03d.mp4' % i)
                path.parent.mkdir(exist_ok=True)
                payload = ('fixture %d' % i).encode()
                path.write_bytes(payload)
                os.utime(path, (1000+i, 1000+i))
                db.execute("INSERT INTO files VALUES (?,?,?,?)", (str(i), path.name, len(payload),
                                                                   hashlib.sha256(payload).hexdigest()))

    def command(self, op, **args):
        return self.view.command(self.root, dict(op=op, **args))

    def ready(self):
        data = self.command('start')
        self.assertTrue(self.view.current.finished.wait(5))
        return data['view']


class LibraryTest(Fixture):
    def test_inventory_preserves_media_suffix_and_link_rules(self):
        names = ['.jpg', '...Mp4', 'plain', '.hidden.PNG', '..x.GiF', '雪.WebP',
                 'movie.mp4.part', 'music.Mp3', 'photo.jpg.', 'file.jpeg', 'clip.MP4']
        for name in names:
            (self.root/name).write_bytes(b'fixture')
        (self.root/'alias.jpg').symlink_to(self.root/'.hidden.PNG')
        (self.root/'nested.jpg').mkdir()
        expected = {name for name in names if os.path.splitext(name)[1].lower() in gallery.MIME}
        directory = gallery.Directory(self.root, storage.destination_id(self.root))
        self.addCleanup(directory.close)
        for strict in (False, True):
            with self.subTest(strict=strict):
                rows = directory.candidates(lambda: None, strict=strict)
                self.assertEqual({name for _, name, _ in rows}, expected)

    def test_mixed_timestamp_ties_across_pages_skip_unverified_files(self):
        self.seed(77)
        expected = []
        for path in self.root.rglob('*.*'):
            i = int(path.stem.split('-')[-1])
            stamp = 1000000000000 + (i % 5) * 1000000
            if i in (4, 29, 74):
                # The newest tied group includes same-size replacements.
                path.write_bytes(b'!' * path.stat().st_size)
            os.utime(path, ns=(stamp, stamp))
            if i not in (4, 29, 74):
                author = '' if path.parent == self.root else path.parent.name
                expected.append((-path.stat().st_mtime_ns, author, path.name))
        order = [(author, name) for _, author, name in sorted(expected)]
        view = self.ready()
        for limit in (24, 48, 96):
            seen = []
            for offset in range(0, len(order), limit):
                page = self.command('page', view=view, offset=offset, limit=limit)
                self.assertEqual((page['expected'], page['checked'], page['total']), (77, 77, 74))
                seen.extend((row['author'], row['name']) for row in page['items'])
            self.assertEqual(seen, order)

    def test_paged_order_filter_and_cache(self):
        self.seed(53)
        with patch.object(gallery, 'verified_digest', wraps=gallery.verified_digest) as digest:
            view = self.ready()
            first = self.command('page', view=view)
            self.assertTrue(first['done'] and first['more'])
            self.assertEqual(len(first['items']), 24)
            self.assertEqual(first['items'][0]['stamp'], 1052)
            second = self.command('page', view=view, offset=24)
            last = self.command('page', view=view, offset=48)
            self.assertFalse(last['more'])
            rows = first['items'] + second['items'] + last['items']
            self.assertEqual([x['stamp'] for x in rows], list(range(1052, 999, -1)))
            self.assertEqual(self.command('page', view=view, query='@demo', kind='video')['total'], 27)
            self.assertEqual(self.command('page', view=view, query='СНЕГ-000')['total'], 1)
            self.assertEqual(self.command('page', view=view, query='absent')['total'], 0)
            self.assertEqual(self.command('page', view=view, query='#冬天')['items'], [])
            self.view.annotate(self.root, dict(id=rows[-1]['id'], tags=['ЗИМА', '冬天'], favorite=True))
            for q in ('#зима', '#冬天', 'имА'):
                self.assertEqual(self.command('page', view=view, query=q, favorites=True)['total'], 1)
            self.assertEqual(self.command('page', view=view, query='#зим')['total'], 0)
            self.command('close', view=view)
            self.ready()
            self.assertEqual(digest.call_count, 53)

    def test_progress_shared_by_tabs_and_cancellation(self):
        self.seed(51)
        pending = threading.Event()
        release = threading.Event()
        original = gallery.Directory.open

        def pause_after_open(directory, author, name):
            fd = original(directory, author, name)
            if opened.call_count == 25:
                pending.set()
                release.wait(5)
            return fd

        with patch.object(gallery.Directory, 'open', autospec=True, side_effect=pause_after_open) as opened:
            try:
                first = self.command('start')['view']
                self.assertTrue(pending.wait(3))
                second = self.command('start')['view']
                self.assertNotEqual(first, second)
                job = self.view.current
                self.assertTrue(job.first_page.is_set())
                self.assertFalse(job.finished.is_set())
                self.command('close', view=first)
                rows = self.command('page', view=second)
                self.assertFalse(rows['done'])
                self.assertEqual(len(rows['items']), 24)
                self.assertFalse(job.stop.is_set())
                self.command('close', view=second)
                self.assertTrue(job.stop.is_set())
            finally:
                release.set()
            self.assertTrue(job.finished.wait(3))
            self.assertEqual(opened.call_count, 25)
            self.assertEqual(len(job.rows), 24)
        self.assertEqual(len(self.view.scan(self.root)), 51)

    def test_short_scan_releases_first_page_waiters(self):
        for n in (0, 7):
            self.seed(n)
            view = self.ready()
            self.assertTrue(self.view.current.first_page.is_set())
            page = self.command('page', view=view)
            self.assertTrue(page['done'])
            self.assertEqual(len(page['items']), n)
            self.command('close', view=view)

    def test_invalid_page_and_stale_views(self):
        self.seed(2)
        view = self.ready()
        for bad in (dict(offset=True), dict(offset=-1), dict(kind='exe'), dict(favorites=1),
                    dict(query=[]), dict(query='a'*257)):
            with self.assertRaises(ValueError):
                self.command('page', view=view, **bad)
        self.view.reset()
        with self.assertRaises(ValueError):
            self.command('page', view=view)

    def test_page_sizes_and_partial_tail(self):
        self.seed(103)
        view = self.ready()
        for limit in (24, 48, 96):
            page = self.command('page', view=view, limit=limit)
            self.assertEqual(len(page['items']), limit)
            self.assertEqual(page['limit'], limit)
            self.assertTrue(page['more'])
            last = self.command('page', view=view, offset=96, limit=limit)
            self.assertEqual(len(last['items']), 7)
            self.assertFalse(last['more'])
            self.assertEqual(self.command('page', view=view, offset=105, limit=limit)['items'], [])
        for limit in (None, True, 24.0, -1, 0, 25, 99, '48', [], {}):
            self.assertRaises(ValueError, self.command, 'page', view=view, limit=limit)
        for bad in (dict(anchor=[]), dict(anchor='a'), dict(step=True), dict(step=1), dict(step=-2),
                    dict(offset=1.5), dict(offset=2**63), dict(progress=1)):
            self.assertRaises(ValueError, self.command, 'page', view=view, **bad)

    def test_anchor_reopen_between_sizes_and_removal(self):
        self.seed(57)
        view = self.ready()
        row = self.command('page', view=view, offset=47)['items'][0]
        marker = row['marker']
        self.assertRegex(marker, '^[a-f0-9]{32}$')
        self.assertNotEqual(row['id'], marker)
        self.assertRaises(ValueError, self.view.entry, self.root, marker)
        self.command('close', view=view)
        # A newer file moves the same item onto the next page.
        path = self.root/'Demo/снег-000.mp4'
        os.utime(path, (5000, 5000))
        view = self.ready()
        page = self.command('page', view=view, limit=48, anchor=marker)
        self.assertTrue(page['anchored'])
        self.assertEqual((page['offset'], page['index']), (48, 48))
        same = page['items'][0]
        self.assertEqual(same['marker'], marker)
        self.assertNotEqual(same['id'], row['id'])
        self.assertRaises(ValueError, self.view.entry, self.root, row['id'])
        self.command('close', view=view)
        (self.root/row['name']).unlink()
        view = self.ready()
        after = self.command('page', view=view, anchor=marker)
        self.assertFalse(after['anchored'])
        self.assertEqual(after['items'][0]['name'], page['items'][1]['name'])
        self.assertEqual(self.command('page', view=view, anchor=marker, step=-1)['index'], 47)
        self.assertEqual(self.command('page', view=view, anchor=marker, step=1)['index'], 48)

    def test_anchor_follows_a_file_with_a_new_timestamp(self):
        self.seed(57)
        view = self.ready()
        row = self.command('page', view=view, offset=25)['items'][0]
        path = self.root / row['author'] / row['name']
        for stamp, index in ((8000, 0), (100, 56)):
            self.command('close', view=view)
            os.utime(path, (stamp, stamp))
            view = self.ready()
            page = self.command('page', view=view, offset=24, anchor=row['marker'])
            self.assertTrue(page['anchored'])
            self.assertEqual((page['offset'], page['index']), (index // 24 * 24, index))
            found = page['items'][index - page['offset']]
            self.assertEqual(found['name'], row['name'])
            self.assertNotEqual(found['id'], row['id'])
        self.command('close', view=view)
        path.unlink()
        view = self.ready()
        page = self.command('page', view=view, offset=48, anchor=row['marker'])
        self.assertFalse(page['anchored'])
        self.assertEqual((page['offset'], page['index']), (48, 56))
        self.assertEqual(page['items'][-1]['name'], 'снег-000.mp4')

    def test_evicted_anchor_waits_for_the_verified_order(self):
        self.seed(53)
        view = self.ready()
        row = self.command('page', view=view, offset=49)['items'][0]
        positions = self.view.positions
        positions.recent.pop(row['marker'])
        rows = self.view.current.rows
        self.assertEqual(positions.locate(rows[:24], row['marker'], 0, False), (0, False, True))
        page = self.command('page', view=view, anchor=row['marker'])
        self.assertTrue(page['anchored'])
        self.assertEqual((page['offset'], page['index']), (48, 49))
        self.assertEqual(page['items'][1]['name'], row['name'])

    def test_deterministic_ties_and_folder_scope(self):
        self.seed(52)
        for path in self.root.rglob('*.*'):
            os.utime(path, (100, 100))
        start = self.command('start')
        self.assertTrue(self.view.current.finished.wait(5))
        page = self.command('page', view=start['view'], limit=96)
        names = [(x['author'], x['name']) for x in page['items']]
        self.assertEqual(names, sorted(names))
        again = self.command('start', refresh=True)
        self.assertEqual(again['scope'], start['scope'])
        self.assertTrue(self.view.current.finished.wait(5))
        marker = page['items'][-1]['marker']
        last = self.command('page', view=again['view'], anchor=marker, step=1)
        self.assertEqual(last['index'], 52)
        self.view.reset()
        fresh = self.command('start')
        self.assertNotEqual(fresh['scope'], start['scope'])
        self.assertTrue(self.view.current.finished.wait(5))
        lost = self.command('page', view=fresh['view'], anchor=marker, offset=24)
        self.assertFalse(lost['anchored'])
        self.assertEqual(lost['offset'], 24)
        self.assertNotIn(marker, json.dumps(lost))

    def test_anchor_resolves_inside_current_filter(self):
        self.seed(52)
        view = self.ready()
        rows = self.command('page', view=view, limit=96)['items']
        for item in rows[:25]:
            self.view.annotate(self.root, dict(id=item['id'], favorite=True))
        last = rows[24]
        self.view.annotate(self.root, dict(id=last['id'], favorite=False))
        page = self.command('page', view=view, favorites=True, offset=24, anchor=last['marker'])
        self.assertFalse(page['anchored'])
        self.assertEqual((page['offset'], page['index']), (0, 24))
        self.assertEqual(page['items'][-1]['id'], rows[23]['id'])

    def test_replaced_file_rejected_even_for_an_old_token(self):
        self.seed(2)
        first = self.view.scan(self.root)[0]
        path = self.root / first['name']
        path.write_bytes(b'!'*first['size'])
        with self.assertRaises(ValueError):
            with self.view.open(self.root, first['id']):
                self.fail('unexpected open')
        self.assertEqual(len(self.view.scan(self.root)), 1)
        self.assertRaises(ValueError, self.view.entry, self.root, first['id'])

    def test_close_releases_cards_and_lease_recovers_a_lost_tab(self):
        self.seed(30)
        one = self.ready()
        two = self.command('start')['view']
        job = self.view.current
        item = self.command('page', view=one)['items'][0]
        self.view.annotate(self.root, dict(id=item['id'], favorite=True))
        self.assertEqual(self.command('sync', view=two), dict(revision=1))
        self.command('close', view=one)
        self.assertEqual(self.command('sync', view=one), dict(stale=True))
        self.assertEqual(self.view.entry(self.root, item['id'])['path'].name, item['name'])
        job.views[two] = time.monotonic() - gallery.VIEW_TIMEOUT - 1
        self.view.expire()
        self.assertIsNone(self.view.current)
        self.assertEqual(len(self.view.verified), 30)
        self.assertRaises(ValueError, self.view.entry, self.root, item['id'])
        with patch.object(gallery, 'verified_digest', side_effect=AssertionError):
            current = self.ready()
            self.assertEqual(self.command('page', view=current, favorites=True)['total'], 1)
        self.assertTrue(self.command('start', refresh=True)['view'])
        self.assertEqual(self.command('sync', view=current), dict(stale=True))
        self.view.shutdown()

    def test_bounded_filters_and_author_handles(self):
        self.seed(55)
        for i in range(55):
            folder = self.root/('Demo%d' % i)
            folder.mkdir()
            path = next(self.root.rglob('*%03d.*' % i))
            path.rename(folder/path.name)
        view = self.ready()
        self.assertEqual(self.command('page', view=view)['total'], 55)
        for i in range(50):
            self.command('page', view=view, query='@demo%d' % i)
        self.assertLessEqual(len(self.view.current.filters), 4)
        self.assertEqual(self.command('page', view=view, query='@demo54')['total'], 1)
        self.assertEqual(self.command('page', view=view, offset=48)['total'], 55)

    def test_read_only_and_corrupt_index(self):
        self.seed(2)
        db = gallery.collection_path().parent/'files.sqlite3'
        before = db.read_bytes()
        db.chmod(0o400)
        self.assertEqual(len(self.view.scan(self.root)), 2)
        self.assertEqual(db.read_bytes(), before)
        db.chmod(0o600)
        db.write_bytes(b'broken index')
        self.assertRaises(OSError, self.view.scan, self.root)
        self.assertEqual(db.read_bytes(), b'broken index')
        db.unlink()
        self.assertEqual(self.view.scan(self.root), [])
        self.assertFalse(db.exists())

    def test_corrupt_marks_fail_closed(self):
        self.seed(1)
        with sqlite3.connect(str(gallery.collection_path())) as db:
            db.execute(gallery.MARKS)
            db.execute("INSERT INTO marks VALUES ('test', 1, '[null]')")
        self.assertRaises(OSError, self.view.scan, self.root)
        self.assertRaises(ValueError, gallery.annotations)
        self.assertEqual(len(list(self.root.rglob('*.mp4'))), 1)

    def test_folder_changes_invalidate_views_and_previews(self):
        self.seed(2)
        with app.Server(0, self.root) as server:
            view = server.action('gallery', dict(op='start'))['view']
            self.assertTrue(server.gallery.current.finished.wait(3))
            page = server.action('gallery', dict(op='page', view=view))
            token = page['items'][0]['id']
            doc = server.action('collection', dict(op='export', view=view, revision=0))
            items = doc.pop('items')
            session = server.action('collection', dict(op='begin', view=view, **doc))['session']
            server.action('collection', dict(op='append', session=session, items=items, offset=0))
            server.action('collection', dict(op='preview', session=session))
            server.collections.worker.join(3)
            self.assertEqual(server.collections.task.phase, 'preview')
            new = self.home/'New destination'
            server.action('set_folder', dict(path=str(new)))
            self.assertTrue(server.action('ping', dict(galleryView=view))['gallery']['stale'])
            self.assertRaises(ValueError, server.gallery.entry, self.root, token)
            self.assertRaises(media.Problem, server.action, 'collection',
                              dict(op='confirm', session=session, confirm=True))
            self.assertFalse(gallery.collection_path().exists())
            new.rename(self.home/'removed')
            self.assertRaises(media.Problem, server.action, 'gallery', dict(op='start'))
            self.assertFalse(new.exists())
            new.mkdir()
            self.assertRaises(media.Problem, server.action, 'gallery', dict(op='start'))

    def test_http_gallery_and_legacy(self):
        self.seed(30)
        with app.Server(0, self.root) as server:
            threading.Thread(target=server.serve_forever, args=(.01,), daemon=True).start()
            try:
                def post(route, body, status, token=None, declared=None):
                    conn = http.client.HTTPConnection(*server.server_address, timeout=5)
                    try:
                        headers = {'Content-Type':'application/json'}
                        if token:
                            headers['X-XDrop-Token'] = token
                        if declared is not None:
                            # Rejection must occur from the header before reading the body.
                            headers['Content-Length'] = str(declared)
                        conn.request('POST', '/api/'+route, None if declared else json.dumps(body), headers)
                        reply = conn.getresponse()
                        self.assertEqual(reply.status, status)
                        return json.loads(reply.read())
                    finally:
                        conn.close()

                for route in ('gallery', 'annotate', 'collection'):
                    post(route, dict(op='start'), 403)
                self.assertEqual(len(post('gallery', {}, 200, server.csrf)['items']), 30)
                first = post('gallery', dict(op='start'), 200, server.csrf)
                self.assertTrue(server.gallery.current.finished.wait(3))
                page = post('gallery', dict(op='page', view=first['view']), 200, server.csrf)
                self.assertEqual(len(page['items']), 24)
                post('gallery', dict(op='page', view=first['view'], limit=96), 403)
                post('gallery', dict(op='page', view=first['view'], limit=48.0), 400, server.csrf)
                full = post('gallery', dict(op='page', view=first['view'], limit=48), 200, server.csrf)
                self.assertEqual(len(full['items']), 30)
                self.assertNotIn(str(self.root), json.dumps(full, ensure_ascii=False))
                self.assertNotIn(str(self.root), json.dumps(page, ensure_ascii=False))
                self.assertFalse(any('digest' in row for row in page['items']))
                post('gallery', dict(op='page', view=first['view'], offset=-1), 400, server.csrf)
                manifest = post('collection', dict(op='export', view=first['view'], revision=0), 200, server.csrf)
                self.assertEqual(len(manifest['items']), 30)
                post('collection', {}, 413, server.csrf, 2 * 1024 * 1024 + 1)
                post('gallery', {}, 413, server.csrf, 16385)
                items = manifest.pop('items')
                ticket = post('collection', dict(op='begin', view=first['view'], **manifest), 200, server.csrf)
                session = ticket['session']
                post('collection', dict(op='append', session=session, items=items, offset=0), 200, server.csrf)
                post('collection', dict(op='preview', session=session), 200, server.csrf)
                server.collections.worker.join(3)
                preview = post('collection', dict(op='status', session=session), 200, server.csrf)
                self.assertEqual(preview['report']['matched'], 30)
                commit = dict(op='confirm', session=session, confirm=True)
                post('collection', commit, 403)
                self.assertFalse(gallery.collection_path().exists())
                post('collection', commit, 200, server.csrf)
                server.collections.worker.join(3)
                result = post('collection', dict(op='status', session=session), 200, server.csrf)
                self.assertEqual(result['phase'], 'done')
                self.assertEqual(len(gallery.restored_rows()), 30)
            finally:
                server.shutdown()


class TransferTest(Fixture):
    def setUp(self):
        super().setUp()
        self.exchange = collection.Exchange(self.view)
        self.addCleanup(self.exchange.shutdown)

    def transfer(self, op, **args):
        return self.exchange.command(self.root, dict(op=op, **args))

    def export(self, count=3):
        self.seed(count)
        view = self.ready()
        self.source = self.root
        first = self.command('page', view=view)['items'][0]
        self.marked = first['name']
        self.view.annotate(self.root, dict(id=first['id'], tags=['Зима', '冬天'], favorite=True))
        data = self.transfer('export', view=view, revision=1)
        while len(data['items']) < data['total']:
            page = self.transfer('export', view=view, revision=1, offset=len(data['items']))
            data['items'].extend(page['items'])
        self.assertEqual(len(data['items']), count)
        return data

    def target(self):
        self.root = self.home/'New folder'/'媒体'
        shutil.copytree(self.source, self.root)
        self.view.reset()
        os.environ['XDG_DATA_HOME'] = str(self.home/'target')
        self.assertEqual(self.view.scan(self.root), [])

    def begin(self, data):
        header = {k:v for k,v in data.items() if k != 'items'}
        self.active_view = self.ready()
        self.session = self.transfer('begin', view=self.active_view, **header)['session']

    def request(self, op, **kwargs):
        return self.transfer(op, session=self.session, **kwargs)

    def await_task(self):
        self.exchange.worker.join(5)
        self.assertFalse(self.exchange.worker.is_alive())
        return self.request('status')

    def preview(self, data):
        self.begin(data)
        for offset in range(0, data['total'], collection.CHUNK):
            self.request('append', offset=offset, items=data['items'][offset:offset+collection.CHUNK])
        self.request('preview')
        status = self.await_task()
        self.assertEqual(status['phase'], 'preview')
        return status['report']

    def confirm(self):
        self.request('confirm', confirm=True)
        status = self.await_task()
        self.assertEqual(status['phase'], 'done')
        return status['report']

    def test_transfer_clean_profile_renamed_and_repeat(self):
        data = self.export(261)
        text = json.dumps(data, ensure_ascii=False)
        for private in (str(self.source), 'Demo', 'снег', 'sample-', 'http', 'author', 'filename', 'token'):
            self.assertNotIn(private, text)
        self.assertIn('冬天', text)
        self.target()
        original = next(self.root.rglob(self.marked))
        original.rename(self.root/'新ое имя.mp4')
        (self.root/'private.jpg').write_bytes(b'other')
        self.assertEqual(self.preview(data), dict(matched=261, conflicts=0, ambiguous=0, missing=0, changes=1))
        self.assertFalse(gallery.collection_path().exists())
        self.confirm()
        self.assertFalse((gallery.collection_path().parent/'files.sqlite3').exists())
        fresh = gallery.Gallery()
        self.addCleanup(fresh.shutdown)
        rows = fresh.scan(self.root)
        self.assertEqual(len(rows), 261)
        saved = next(x for x in rows if x['favorite'])
        self.assertEqual(saved['tags'], ['Зима', '冬天'])
        self.assertEqual(saved['name'], '新ое имя.mp4')
        with fresh.open(self.root, saved['id']) as (file, _, _):
            self.assertEqual(file.read(), b'fixture 260')
        self.assertEqual(self.preview(data)['changes'], 0)
        self.confirm()
        self.assertEqual(len(gallery.restored_rows()), 261)
        self.assertEqual(len(gallery.annotations()), 1)
        self.assertTrue((self.root/'private.jpg').is_file())

    def test_absent_corrupt_and_symlink(self):
        data = self.export(5)
        self.target()
        (self.root/'sample-001.jpg').write_bytes(b'fixture 9')
        (self.root/'sample-003.jpg').unlink()
        shutil.rmtree(self.root/'Demo')
        (self.root/'Demo').symlink_to(self.source/'Demo', target_is_directory=True)
        report = self.preview(data)
        self.assertEqual((report['missing'], report['matched']), (5,0))
        self.assertRaises(ValueError, self.request, 'confirm', confirm=True)
        self.request('cancel')
        self.assertFalse(gallery.collection_path().exists())

    def test_ambiguous_copy_and_exact_precedence(self):
        data = self.export(1)
        self.target()
        first = self.root/'Demo'/self.marked
        copy = self.root/'copy.mp4'
        shutil.copyfile(first, copy)
        first.rename(self.root/'other.mp4')
        self.assertEqual(self.preview(data)['ambiguous'], 1)
        self.request('cancel')
        (self.root/'other.mp4').rename(first)
        self.assertEqual(self.preview(data)['matched'], 1)
        self.confirm()
        self.assertEqual([x['name'] for x in self.view.scan(self.root)], [self.marked])

    def test_content_copies_keep_separate_marks(self):
        self.seed(1)
        copy = self.root/'other.mp4'
        shutil.copyfile(self.root/'Demo'/'снег-000.mp4', copy)
        with storage.Matches(self.root, 'demo', lambda: None).db() as db:
            db.execute("INSERT INTO files SELECT 'other',?,size,digest FROM files WHERE key='0'", (copy.name,))
        self.source = self.root
        view = self.ready()
        for row in self.command('page', view=view)['items']:
            self.view.annotate(self.root, dict(id=row['id'], tags=['A' if row['name']==copy.name else 'B']))
        data = self.transfer('export', view=view, revision=2)
        self.target()
        self.preview(data)
        self.confirm()
        pairs = {row['name']:row['tags'] for row in self.view.scan(self.root)}
        self.assertEqual(pairs, {'other.mp4':['A'], 'снег-000.mp4':['B']})

    def test_merge_and_overflow_do_not_erase_local_marks(self):
        data = self.export(2)
        self.target()
        self.preview(data)
        self.confirm()
        row = self.view.scan(self.root)[0]
        self.view.annotate(self.root, dict(id=row['id'], tags=['зима', 'local'], favorite=False))
        self.assertEqual(self.preview(data)['changes'], 1)
        self.confirm()
        row = self.view.scan(self.root)[0]
        self.assertEqual(row['tags'], ['зима', 'local', '冬天'])
        self.assertTrue(row['favorite'])
        tags = [str(n) for n in range(12)]
        self.view.annotate(self.root, dict(id=row['id'], tags=tags, favorite=False))
        self.assertEqual(self.preview(data)['conflicts'], 1)
        self.confirm()
        current = self.view.scan(self.root)[0]
        self.assertEqual(current['tags'], tags)
        self.assertFalse(current['favorite'])

    def test_required_confirmation_and_revalidation(self):
        data = self.export()
        self.target()
        self.preview(data)
        for val in (False, 1, None):
            self.assertRaises(ValueError, self.request, 'confirm', confirm=val)
        self.assertRaises(media.Problem, self.transfer, 'confirm', session='wrong', confirm=True)
        self.assertFalse(gallery.collection_path().exists())
        (self.root/'sample-001.jpg').write_bytes(b'fixture 7')
        self.assertRaises(media.Problem, self.confirm)
        self.assertFalse(gallery.collection_path().exists())

    def test_stale_folder_and_concurrent_annotation(self):
        data = self.export()
        self.target()
        self.preview(data)
        self.confirm()
        self.preview(data)
        row = self.command('page', view=self.active_view)['items'][0]
        self.view.annotate(self.root, dict(id=row['id'], tags=['local only']))
        self.assertRaises(media.Problem, self.confirm)
        self.assertEqual(self.view.scan(self.root)[0]['tags'], ['local only'])
        self.preview(data)
        self.root.rename(self.home/'old')
        self.root.mkdir()
        self.assertRaises(media.Problem, self.confirm)

    def test_malformed_headers_chunks_and_expiration(self):
        data = self.export()
        self.target()
        for key, value in (('format', 'other'), ('version', True), ('version', 2),
                           ('total', 0), ('total', 100001), ('salt', 'bad'), ('path', '../media')):
            self.assertRaises(ValueError, self.begin, dict(data, **{key:value}))
        self.begin(data)
        self.assertRaises(media.Problem, self.begin, data)
        first = data['items'][0]
        for bad in (dict(size=-1), dict(size=True), dict(tags=['bad\n']), dict(tags=['a']*13),
                    dict(pathId='bad'), dict(sha256='x'*64), dict(favorite=1), dict(path='../x')):
            self.assertRaises(ValueError, self.request, 'append', offset=0, items=[dict(first, **bad)])
        self.assertRaises(ValueError, self.request, 'append', offset=1, items=[first])
        self.assertRaises(ValueError, self.request, 'append', offset=0, items=[first, first])
        self.request('append', offset=0, items=[first])
        self.assertRaises(ValueError, self.request, 'append', offset=1, items=[first])
        self.assertRaises(ValueError, self.request, 'preview')
        self.exchange.task.touched = time.monotonic() - 901
        self.assertRaises(media.Problem, self.request, 'status')
        self.assertFalse(gallery.collection_path().exists())

    def test_disk_failure_rolls_back_both_tables(self):
        data = self.export(7)
        self.target()
        self.preview(data)
        with patch.object(gallery, 'save_note', side_effect=sqlite3.OperationalError('disk full')):
            self.assertRaises(media.Problem, self.confirm)
        self.assertFalse(gallery.collection_path().exists())
        self.assertEqual(gallery.annotations(), {})
        self.assertEqual(gallery.restored_rows(), {})
        self.assertEqual(self.view.scan(self.root), [])
        self.preview(data)
        self.confirm()
        self.assertEqual(len(gallery.restored_rows()), 7)

    def test_new_copy_after_preview_prevents_ambiguous_write(self):
        data = self.export(1)
        self.target()
        original = self.root/'Demo'/self.marked
        original.rename(self.root/'first.mp4')
        self.assertEqual(self.preview(data)['matched'], 1)
        shutil.copyfile(self.root/'first.mp4', self.root/'second.mp4')
        self.assertRaises(media.Problem, self.confirm)
        self.assertFalse(gallery.collection_path().exists())

    def test_incomplete_inventory_cannot_restore_the_wrong_copy(self):
        data = self.export(1)
        self.target()
        hidden = self.root/'Demo'
        shutil.copyfile(hidden/self.marked, self.root/'other.mp4')
        parent = gallery.Directory.parent
        def deny(directory, author):
            if author == 'Demo':
                raise PermissionError()
            return parent(directory, author)
        with patch.object(gallery.Directory, 'parent', deny):
            self.assertRaises(media.Problem, self.preview, data)
        self.assertFalse(gallery.collection_path().exists())

    def test_export_rejects_stale_pages(self):
        data = self.export(260)
        self.view.reset()
        view = self.ready()
        first = self.command('page', view=view)['items'][0]
        page = self.transfer('export', view=view, revision=0)
        self.assertNotEqual(data['salt'], page['salt'])
        self.assertEqual(len(page['items']), 256)
        self.view.annotate(self.root, dict(id=first['id'], tags=['local']))
        self.assertRaises(media.Problem, self.transfer, 'export', view=view, revision=0, offset=256)
        next(self.root.rglob(first['name'])).write_bytes(b'changed')
        self.assertRaises(media.Problem, self.transfer, 'export', view=view, revision=1)

    def test_cancel_during_transaction_rolls_back(self):
        data = self.export(5)
        self.target()
        self.preview(data)
        waiting = threading.Event()
        resume = threading.Event()
        original = gallery.save_note
        def block(*args):
            original(*args)
            waiting.set()
            resume.wait(5)
        with patch.object(gallery, 'save_note', side_effect=block):
            try:
                self.request('confirm', confirm=True)
                self.assertTrue(waiting.wait(3))
                self.assertTrue(self.exchange.writing())
                self.assertRaises(media.Problem, self.exchange.discard)
                self.request('cancel')
            finally:
                resume.set()
            self.assertEqual(self.await_task()['phase'], 'cancelled')
        self.assertFalse(gallery.collection_path().exists())
        self.assertFalse(gallery.annotations())
        self.assertFalse(gallery.restored_rows())

    def test_existing_database_survives_failed_import_byte_for_byte(self):
        data = self.export(5)
        self.target()
        self.preview(data)
        self.confirm()
        data['items'][0]['tags'].append('extra tag')
        self.assertEqual(self.preview(data)['changes'], 1)
        path = gallery.collection_path()
        before = path.read_bytes()
        original = gallery.save_note
        def fail(*args):
            original(*args)
            raise sqlite3.OperationalError('disk full')
        with patch.object(gallery, 'save_note', side_effect=fail):
            self.assertRaises(media.Problem, self.confirm)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.view.scan(self.root)[0]['tags'], ['Зима', '冬天'])

    def test_early_cancel_during_hash_never_opens_a_writer(self):
        data = self.export(4)
        self.target()
        self.begin(data)
        self.request('append', offset=0, items=data['items'])
        waiting, release = threading.Event(), threading.Event()
        original = gallery.verified_digest
        def block(*args):
            waiting.set()
            release.wait(5)
            return original(*args)
        with patch.object(gallery, 'verified_digest', side_effect=block):
            try:
                self.request('preview')
                self.assertTrue(waiting.wait(3))
                self.request('cancel')
            finally:
                release.set()
            self.assertEqual(self.await_task()['phase'], 'cancelled')
        self.assertFalse(gallery.collection_path().exists())
        self.assertEqual(self.preview(data)['matched'], 4)

    def test_over_limit_and_stale_view(self):
        data = self.export(5)
        view = self.ready()
        self.view.reset()
        with self.assertRaisesRegex(media.Problem, 'Обновите галерею'):
            self.transfer('export', view=view, revision=1)
        view = self.ready()
        with patch.object(collection, 'MAX_ITEMS', 4):
            self.assertRaises(media.Problem, self.transfer, 'export', view=view, revision=0)
        self.target()
        self.begin(data)
        self.request('append', items=data['items'], offset=0)
        with patch.object(collection, 'MAX_ITEMS', 4):
            self.request('preview')
            self.assertRaises(media.Problem, self.await_task)
        self.assertFalse(gallery.collection_path().exists())

    def test_no_extra_hashes_after_import_or_repeat(self):
        data = self.export(28)
        self.target()
        with patch.object(gallery, 'verified_digest', wraps=gallery.verified_digest) as read:
            self.preview(data)
            self.confirm()
            self.assertEqual(len(self.view.scan(self.root)), 28)
            self.preview(data)
            self.confirm()
            self.assertEqual(len(self.view.scan(self.root)), 28)
            self.assertEqual(read.call_count, 28)

    def test_parallel_first_writer_cannot_be_overwritten(self):
        self.seed(1)
        with self.assertRaises(FileExistsError):
            with gallery.writer() as first:
                gallery.save_note(first, 'first', dict(favorite=True, tags=[]))
                with gallery.writer() as second:
                    gallery.save_note(second, 'second', dict(favorite=False, tags=['saved']))
        self.assertEqual(gallery.annotations(), {'second':dict(favorite=False, tags=['saved'])})
        self.assertFalse(list(gallery.collection_path().parent.glob('.collection-*')))
