"""Offline regression tests. Run python3 -m unittest discover -s tests -v."""
import http.client
import io
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import app
import media

LINK = 'https://x.com/Example/status/123456?s=20'
VIDEO = 'https://video.twimg.com/ext_tw_video/123/vid/'
PHOTO = {'type':'photo', 'url':'https://pbs.twimg.com/media/foto.png?name=large',
         'width':1200, 'height':800}
ANIMATION = {'type':'animated_gif', 'url':'https://video.twimg.com/tweet_video/sample.mp4',
             'width':320, 'height':568}
SAMPLE = {'type':'video', 'duration':12.1, 'formats':[
    {'url':VIDEO+'1.m3u8'}, {'url':VIDEO+'640x360/a.mp4'},
    {'url':VIDEO+'1920x1080/b.mp4?tag=29','bitrate':400},
    {'url':VIDEO+'1920x1080/c.mp4','bitrate':200}]}
DOC = {'status':{'id':'123456','author':{'screen_name':'Example','name':'Example Name'},
                 'media':{'all':[PHOTO,ANIMATION,SAMPLE]}}}


class TestParser(unittest.TestCase):
    def test_links(self):
        for link in (LINK, 'twitter.com/i/web/status/123456',
                     'https://mobile.twitter.com/X/status/123456/photo/1?u=2',
                     'https://www.x.com/i/status/123456/video/2',
                     'https://twitter.com/statuses/123456'):
            self.assertEqual(media.post_id(link), '123456')

    def test_rejects_non_posts(self):
        for link in ('', None, 'X', 'x.com/user', 'x.com@other.com/a/status/123',
                     'https://x.com.invalid/e/status/1','file:///tmp/file',
                     'https://x.com:111/user/status/12', 'https://x.com/u/status/1/path'):
            with self.assertRaises(media.Problem):
                media.post_id(link)

    def test_photo_gif_video_order(self):
        with patch.object(media,'fetch_json',return_value=DOC) as fetch:
            data = media.lookup(LINK)
        fetch.assert_called_once_with('https://api.fxtwitter.com/2/status/123456')
        photo, gif, video = data['items']
        self.assertEqual(photo['options'][0]['url'],'https://pbs.twimg.com/media/foto?format=png&name=orig')
        self.assertEqual(gif['kind'],'gif')
        self.assertEqual([q['width'] for q in video['options']], [1920,640])
        self.assertEqual(video['options'][0]['bitrate'],400)
        self.assertNotIn('twimg.com',json.dumps(app.public_data('key',data)))

    def test_vx_fallback(self):
        vx = dict(tweetID='123456',user_screen_name='test',media_extended=[
                dict(type='gif',url=ANIMATION['url'],size=dict(height=568,width=320))])
        with patch.object(media,'fetch_json',side_effect=[TimeoutError(),vx]):
            data = media.lookup(LINK)
        self.assertEqual(data['service'],'VxTwitter')
        self.assertEqual(data['items'][0]['options'][0]['width'],320)

    def test_missing_or_private_post(self):
        for record in ({'status':{'id':'123456','media':{}}},
                       {'status':{'id':'123456','author':{'protected':True}}},
                       {'code':429}, {'status':{'id':'bad'}}):
            with patch.object(media,'fetch_json',return_value=record), patch.object(threading.Event,'wait',return_value=False):
                with self.assertRaises(media.Problem):
                    media.lookup(LINK)

    def test_media_restrictions(self):
        for url in ('file:///tmp/1.mp4','https://other.invalid/demo.mp4',
                    'https://video.twimg.com:3333/video.mp4', 'https://video.twimg.com@host/video.mp4'):
            self.assertIsNone(media.parse_item({'url':url,'type':'video'}))
        with self.assertRaises(media.Problem):
            media.check_signature(b'<html>error</html>',True)
        with self.assertRaises(media.Problem):
            media.check_signature(b'<svg>',False)


class TestStorage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "downloads"
        self.folder.mkdir()
        env = patch.dict("os.environ", {"XDG_DATA_HOME": tmp.name, "XDG_CONFIG_HOME": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.post = media.unpack(DOC, '123456', 'FxTwitter')

    def download(self, extra=0, stop=False):
        sample = b'\x89PNG\r\n\x1a\n' + b'data'
        stream = io.BytesIO(sample)
        stream.headers = {'Content-Length':str(len(sample)+extra)}
        job = media.Transfer()
        if stop:
            job.stop.set()
        with patch.object(media, 'open_media', return_value=stream):
            job.run(self.folder,self.post,0,0)
        return job.status

    def test_keep_existing(self):
        first = self.download()
        self.assertEqual(first['stage'],'done')
        existing = self.folder / first['filename']
        existing.write_bytes(b'old')
        other = self.download()
        self.assertNotEqual(first['filename'],other['filename'])
        self.assertEqual(existing.read_bytes(),b'old')
        self.assertEqual(len(list(self.folder.iterdir())),2)

    def test_incomplete(self):
        with patch.object(media.Transient, '__init__', lambda self, msg: setattr(self, 'delay', 61)):
            self.assertEqual(self.download(extra=3)['stage'],'error')
        self.assertFalse(list(self.folder.iterdir()))

    def test_cancel(self):
        self.assertEqual(self.download(stop=True)['stage'],'cancelled')
        self.assertFalse(list(self.folder.iterdir()))


class TestServer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict("os.environ", {"XDG_DATA_HOME": tmp.name, "XDG_CONFIG_HOME": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.server = app.Server(0,Path(tmp.name))
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever,args=(.01,),daemon=True).start()

    def call(self, method, path, headers=None, data=None):
        con = http.client.HTTPConnection(*self.server.server_address,timeout=4)
        try:
            con.request(method,path,body=json.dumps(data) if data is not None else None,headers=headers or {})
            response = con.getresponse()
            return response.status,response.read()
        finally:
            con.close()

    def test_loopback(self):
        self.assertEqual(self.server.server_address[0],'127.0.0.1')
        self.assertEqual(self.call('GET','/',{'Host':'example.org'})[0],403)
        self.assertEqual(self.call('GET','/app.py')[0],404)
        status, page = self.call('GET','/')
        self.assertEqual(status,200)
        self.assertIn(self.server.csrf.encode(),page)

    def test_local_requests_only(self):
        route = '/api/config'
        headers = {'Content-Type':'application/json'}
        self.assertEqual(self.call('POST',route,headers,{})[0],403)
        headers['X-XDrop-Token'] = self.server.csrf
        self.assertEqual(self.call('POST',route,headers,{})[0],200)
        headers['Origin']='https://example.org'
        self.assertEqual(self.call('POST',route,headers,{})[0],403)

    def test_private_controls_require_session(self):
        data = dict(path=str(self.server.folder/'new'), theme='dark')
        for route in ('proxymania', 'proxies', 'browse', 'set_folder', 'set_theme', 'set_currency', 'batch_retry', 'set_options', 'history', 'clear_history'):
            for headers in ({}, {'Origin':'https://example.org','X-XDrop-Token':self.server.csrf}):
                headers['Content-Type'] = 'application/json'
                self.assertEqual(self.call('POST','/api/'+route,headers,data)[0],403)
        self.assertFalse(Path(data['path']).exists())
        self.assertEqual(self.server.theme, 'light')

    def test_balance_and_rate_commands_require_session(self):
        from test_proxymania import KEY, Provider
        provider = Provider()
        self.server.provider.send = provider.send
        state = self.server.provider.command(dict(op='connect', key=KEY))
        path = '/api/proxymania'
        for op in ('balance', 'rate'):
            data = dict(op=op, revision=state['revision'], source='manual',
                        currency='CNY', value='10', confirm=True)
            headers = {'Content-Type':'application/json'}
            self.assertEqual(self.call('POST',path,headers,data)[0],403)
            headers['X-XDrop-Token'] = self.server.csrf
            status, body = self.call('POST',path,headers,data)
            self.assertEqual(status,200)
            self.assertNotIn(KEY.encode(),body)
            self.assertIn('rates',json.loads(body))
        self.assertEqual(len(provider.calls),4)

    def test_quit_acknowledgement_precedes_exit(self):
        headers = {'Content-Type':'application/json','X-XDrop-Token':self.server.csrf}
        reply = app.Handler.reply
        states = []

        def watch_reply(handler, *args, **kwargs):
            states.append(handler.server.stopping)
            reply(handler, *args, **kwargs)
            states.append(handler.server.stopping)

        with patch.object(app.Handler, 'reply', watch_reply):
            status, body = self.call('POST','/api/quit',headers,{})
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body),{'ok':True})
        # Acquire the lock after the writer has finished, independent of timing.
        with self.server.lock:
            self.assertEqual(states,[False,False])
            self.assertTrue(self.server.stopping)

    def test_quit_during_transfer_keeps_server_running(self):
        headers = {'Content-Type':'application/json','X-XDrop-Token':self.server.csrf}
        job = media.Transfer()
        self.server.jobs['active'] = job
        status, body = self.call('POST','/api/quit',headers,{})
        self.assertEqual(status,400)
        self.assertIn('загрузку',json.loads(body)['error'])
        self.assertFalse(job.stop.is_set())
        self.assertFalse(self.server.stopping)
        self.assertEqual(self.call('POST','/api/ping',headers,{})[0],200)

    def test_quit_requires_valid_session(self):
        headers = {'Content-Type':'application/json','X-XDrop-Token':'wrong'}
        self.assertEqual(self.call('POST','/api/quit',headers,{})[0],403)
        self.assertFalse(self.server.stopping)

    def test_only_offered_formats(self):
        post = media.unpack(DOC,'123456','FxTwitter')
        self.server.posts['k'] = (time.monotonic(),post)
        for i,q,conv in ((0,0,'mp3'),(0,0,'gif'),(1,0,'abc'),(-1,0,None),(0,9,None)):
            with self.assertRaises(media.Problem):
                self.server.action('save',dict(key='k',i=i,q=q,convert=conv))
        self.assertEqual(len(self.server.jobs),0)


if __name__ == '__main__':
    unittest.main()
