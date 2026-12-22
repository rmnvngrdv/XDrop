"""Offline batch tests, including a real HTTP server with synthetic media."""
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
from batch import Batch
import media

LINK = "https://x.com/Example/status/123456?s=20"
DUP = "https://mobile.twitter.com/i/web/status/123456/photo/1?ref=mobile"
OTHER = "https://twitter.com/Example/status/123457"
LOW = "https://video.twimg.com/m/640x360/low.mp4"
HIGH = "https://video.twimg.com/m/1920x1080/high.mp4"
BEST = "https://video.twimg.com/m/1920x1080/best.mp4"
GIF = "https://video.twimg.com/tweet_video/demo.mp4"
PHOTO = "https://pbs.twimg.com/media/photo?format=png&name=orig"
MEDIA = [
    dict(type="video", formats=[dict(url=LOW,bitrate=110),dict(url=HIGH,bitrate=200),
                                dict(url=BEST,bitrate=600)]),
    dict(type="photo",url="https://pbs.twimg.com/media/photo.png?name=small"),
    dict(type="gif",url=GIF,width=320,height=568)
]


def fake_doc(url):
    return {"status":{"id":url.split("/")[-1],"author":{"screen_name":"Example"},
                      "media":{"all":MEDIA}}}


def source(url, video):
    data = b"\x00\x00\x00\x18ftypisom" if video else b"\x89PNG\r\n\x1a\n"
    stream = io.BytesIO(data)
    stream.headers = {"Content-Length":str(len(data))}
    return stream


class TestBatch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "downloads"
        self.folder.mkdir()
        env = patch.dict("os.environ", {"XDG_DATA_HOME": tmp.name, "XDG_CONFIG_HOME": tmp.name})
        env.start()
        self.addCleanup(env.stop)

    def test_best_all_order_and_duplicates(self):
        text = "  " + LINK + "  \r\n \r\n" + DUP + "\n" + OTHER
        batch = Batch(text)
        with patch.object(media,'fetch_json',side_effect=fake_doc) as lookup, \
                patch.object(media,'open_media',side_effect=source) as reads:
            batch.run(self.folder)
        status = batch.snapshot()
        self.assertEqual(status['completed'],3)
        self.assertEqual(status['repeated'],1)
        self.assertEqual([r['line'] for r in status['rows']], [1,3,4])
        self.assertEqual(status['rows'][1]['duplicate'],1)
        self.assertEqual(lookup.call_count,2)
        self.assertEqual([call.args[0] for call in reads.call_args_list],[BEST,PHOTO,GIF]*2)
        self.assertEqual(status['saved'],6)
        self.assertEqual(status['failed'],0)
        self.assertEqual(status['size'],sum(f.stat().st_size for f in self.folder.iterdir()))
        self.assertEqual(len(list(self.folder.glob('*1920x1080.mp4'))),2)
        self.assertNotIn('text',status)
        self.assertEqual(batch.snapshot(2,True)['text'],text)

    def test_continue_after_invalid_unavailable_and_partial(self):
        batch = Batch("bad link\n"+LINK+"\n"+OTHER)
        def lookup(link,stop=None):
            if link==LINK:
                raise media.Problem('unavailable')
            return media.unpack(fake_doc(link),'123457','FxTwitter')
        def unavailable_photo(url,video):
            if url==PHOTO:
                raise media.Problem('photo failed')
            return source(url,video)
        with patch.object(media,'lookup',side_effect=lookup), \
                patch.object(media,'open_media',side_effect=unavailable_photo):
            batch.run(self.folder)
        status = batch.snapshot()
        self.assertEqual(status['failed'],3)
        self.assertEqual(status['completed'],3)
        self.assertEqual(status['saved'],2)
        self.assertEqual(len(status['rows'][2]['files']),2)
        self.assertIn('photo failed',status['rows'][2]['errors'][0])

    def test_optional_gif_only_for_animations(self):
        def convert(original,fmt):
            self.assertEqual(fmt,'gif')
            output=original.with_suffix('.gif')
            output.write_bytes(b'GIF89a')
            return output
        with patch.object(media,'FFMPEG','ffmpeg'), patch.object(media,'fetch_json',side_effect=fake_doc), \
                patch.object(media,'open_media',side_effect=source), \
                patch.object(media.Transfer,'convert',side_effect=convert) as conversion:
            batch=Batch(LINK,True)
            batch.run(self.folder)
        self.assertEqual(conversion.call_count,1)
        self.assertEqual(sorted(f.suffix for f in self.folder.iterdir()),['.gif','.mp4','.png'])

    def test_cancel_during_file(self):
        batch = Batch(LINK+'\n'+OTHER)
        def abort(url,video):
            if url==PHOTO:
                batch.stop.set()
            return source(url,video)
        with patch.object(media,'fetch_json',side_effect=fake_doc) as lookup, \
                patch.object(media,'open_media',side_effect=abort) as reads:
            batch.run(self.folder)
        result=batch.snapshot()
        self.assertTrue(result['cancelled'])
        self.assertFalse(result['active'])
        self.assertEqual(lookup.call_count,1)
        self.assertEqual(reads.call_count,2)
        self.assertEqual(result['saved'],1)
        self.assertEqual(len(list(self.folder.iterdir())),1)
        self.assertTrue(result['rows'][0]['cancelled'])

    def test_long_list(self):
        batch = Batch((LINK+'\n')*320)
        with patch.object(media,'fetch_json',side_effect=fake_doc) as lookup, \
                patch.object(media,'open_media',side_effect=source):
            batch.run(self.folder)
        self.assertEqual(lookup.call_count,1)
        self.assertEqual(batch.snapshot()['repeated'],319)
        self.assertEqual(len(batch.snapshot(0)['rows']),100)
        self.assertEqual(len(batch.snapshot(300)['rows']),20)
        self.assertEqual(batch.snapshot(320)['rows'],[])
        with self.assertRaises(media.Problem):
            batch.snapshot(-1)

    def test_invalid_requests(self):
        for text in ([],None,42,'   \n\t'):
            with self.assertRaises(media.Problem):
                Batch(text)
        with patch.object(media,'FFMPEG',None):
            with self.assertRaises(media.Problem):
                Batch(LINK,True)

    def test_http_restore_cancel_and_shutdown_guard(self):
        server=app.Server(0,self.folder)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever,args=(.01,),daemon=True).start()
        def api(route,data,code=200,token=server.csrf):
            conn=http.client.HTTPConnection(*server.server_address,timeout=3)
            try:
                conn.request('POST','/api/'+route,body=json.dumps(data),
                             headers={'Content-Type':'application/json','X-XDrop-Token':token})
                resp=conn.getresponse()
                self.assertEqual(resp.status,code)
                return json.loads(resp.read())
            finally:
                conn.close()
        ready=threading.Event()
        def pause(link,stop=None):
            ready.set()
            stop.wait(3)
            raise media.Cancelled('cancelled')
        with patch.object(media,'lookup',side_effect=pause):
            data={'text':(LINK+'\n')*600}
            api('batch',data,403,token='wrong')
            job=api('batch',data)
            self.assertTrue(ready.wait(1))
            self.assertEqual(api('config',{})['batch'],job['job'])
            self.assertEqual(api('batch_status',dict(job,input=True))['text'],data['text'])
            api('batch',data,400)
            api('quit',{},400)
            self.assertFalse(server.stopping)
            api('batch_cancel',{'job':'wrong'},400)
            api('batch_cancel',job)
            for _ in range(100):
                state=api('batch_status',job)
                if not state['active']:
                    break
                time.sleep(.01)
            self.assertTrue(state['cancelled'])
            self.assertFalse(state['active'])
            self.assertEqual(state['saved'],0)
            self.assertIsNone(api('config',{})['batch'])
            self.assertTrue(api('quit',{})['ok'])


if __name__ == '__main__':
    unittest.main()
