"""Exercise packaging contracts and the real process lifecycle using offline media."""
import ast
from html.parser import HTMLParser
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import app
import gallery
import storage
import transport
import version
from test_batch import LINK, OTHER


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.labels = set()
        self.scripts = []
        self.ids = []

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if 'id' in data:
            self.ids.append(data['id'])
        if tag == 'script':
            self.scripts.append(data['src'].lstrip('/'))
        for key in ('placeholder','title','aria-label'):
            if key in data:
                self.handle_data(data[key])

    def handle_data(self, data):
        data = data.strip()
        if re.search('[А-Яа-яЁё]', data) and data != 'Русский':
            self.labels.add(data)


class ReleaseTests(unittest.TestCase):
    def test_browser_contract(self):
        html = Assets()
        html.feed((app.WEB/'index.html').read_text(encoding='utf-8'))
        self.assertEqual(len(html.ids), len(set(html.ids)))
        self.assertEqual(html.scripts[-1], 'start.js')
        for src in html.scripts:
            self.assertIn(src, transport.ASSETS)
            self.assertTrue((app.WEB/src).exists())
        keys = json.loads((app.WEB/'locales.js').read_text().split('const strings = ')[1].strip().rstrip(';'))
        for src in html.scripts:
            if src!='locales.js':
                html.labels.update(re.findall(r"\bt\('([^']+)'\)", (app.WEB/src).read_text()))
        self.assertFalse(html.labels-set(keys), html.labels-set(keys))

    def test_python_38_syntax(self):
        for module in app.WEB.parent.glob("*.py"):
            ast.parse(module.read_text(), feature_version=(3,8))

    def test_thumbnail_cache_and_invalidation(self):
        session = gallery.Gallery()
        with tempfile.TemporaryFile() as src, patch.object(gallery,'thumbnail',return_value=b'data') as render:
            for _ in range(3):
                self.assertEqual(session.thumb(src, 'video/mp4'), b'data')
            render.assert_called_once()
            src.write(b'changed')
            src.flush()
            session.thumb(src, 'video/mp4')
            self.assertEqual(render.call_count, 2)

    def test_unicode_history(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,XDG_DATA_HOME=folder):
            storage.record(dict(ident="123",handle="Test"), Path(folder)/"СНЕГ_冬.jpg",14,0)
            self.assertEqual(len(storage.history_page("снег",0,0)["items"]),1)
            self.assertIn("СНЕГ_冬",storage.export_history("снег",0))

    def test_pause_quit_and_resume_in_new_process(self):
        script = """
import app, media, time
from test_batch import fake_doc, source
def slow(url, video):
    time.sleep(.15)
    return source(url, video)
media.fetch_json = fake_doc
media.open_media = slow
app.main()
"""
        with tempfile.TemporaryDirectory() as home:
            tests = Path(__file__).resolve().parent
            env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=home+"/config", XDG_DATA_HOME=home+"/data",
                       PYTHONPATH=str(tests))
            for first in (True, False):
                proc = subprocess.Popen([sys.executable, '-B', '-c', script, '--no-browser','--port','0',
                                         '--output', home+'/downloads'], cwd=app.WEB.parent,
                                        stdout=subprocess.PIPE,env=env,text=True)
                try:
                    url = proc.stdout.readline().strip()
                    self.assertTrue(url.startswith("http://127.0.0.1:"))
                    port = int(url.split(':')[-1].rstrip('/'))
                    con = http.client.HTTPConnection('127.0.0.1',port,timeout=5)
                    con.request('GET','/')
                    page = con.getresponse().read().decode()
                    con.close()
                    self.assertIn("XDrop "+version.VERSION,page)
                    token = re.search(r'name="xdrop" content="([^"]+)"',page)[1]

                    def api(route, data=None):
                        conn = http.client.HTTPConnection('127.0.0.1',port,timeout=5)
                        try:
                            conn.request('POST','/api/'+route, json.dumps(data or {}),
                                         {'Content-Type':'application/json', 'X-XDrop-Token':token})
                            response = conn.getresponse()
                            doc = json.loads(response.read())
                            self.assertEqual(response.status,200,doc)
                            return doc
                        finally:
                            conn.close()

                    if first:
                        job = api('batch',dict(text=LINK+'\n'+OTHER, persist=True))
                        api('batch_pause',job)
                    else:
                        self.assertEqual(api('config')['pending']['total'],2)
                        job = api('batch_restore')
                    for _ in range(180):
                        state = api('batch_status',job)
                        if state['paused'] or not state['active']:
                            break
                        time.sleep(.03)
                    if first:
                        self.assertTrue(state['paused'] and state['durable'])
                    else:
                        self.assertFalse(state['active'])
                        self.assertEqual(state['saved']+state['existing'],6)
                        self.assertFalse(api('config')['pending'])
                    self.assertTrue(api('quit')['ok'])
                    self.assertEqual(proc.wait(timeout=5),0)
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        proc.wait(timeout=8)
                    proc.stdout.close()
