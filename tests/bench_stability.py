"""Offline developer benchmark. Run with python3 -IB tests/bench_stability.py."""
import gc
import io
import json
import os
from pathlib import Path
import resource
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / 'tests')]
import app
import gallery
import media
import proxymania
import proxy_net
import routing
import storage
from batch import Batch
from test_proxymania import KEY, Provider, proxy


def measure(label, operation, repeats=5):
    gc.collect()
    samples = []
    cpu = time.process_time()
    for _ in range(repeats+1):
        start = time.perf_counter()
        result = operation()
        samples.append(1000*(time.perf_counter()-start))
    print('%-26s first %8.2f ms  median %8.2f ms  CPU total %8.2f ms' %
          (label, samples[0], statistics.median(samples[1:]), 1000*(time.process_time()-cpu)))
    return result


def bench(folder):
    def startup():
        with app.Server(0, folder) as server:
            assert server.config()['folder'] == str(folder)

    measure('Server init + config', startup)

    def simulate(link, *args, **kwargs):
        return dict(handle='Test', skipped=0, items=[])

    with patch.object(media, 'routed_lookup', simulate):
        for count in (1000, 10000):
            text = '\n'.join('https://x.com/demo/status/'+str(i+100000) for i in range(count))

            def work():
                batch = Batch(text)
                batch.run(folder)
                assert len(batch.rows) == count and not batch.failed

            measure('Queue %d metadata only' % count, work, 3)

    pool = routing.Pool()
    data = '\n'.join('p%s.example.org:1080' % n for n in range(1000))
    pool.command(dict(op='import', revision=pool.revision, text=data))
    provider = Provider()
    provider.items = [proxy(i+1) for i in range(1000)]
    panel = proxymania.Panel(pool, provider.send)
    state = panel.command(dict(op='connect', key=KEY))
    selected = [state['rows'][0]['ref']]

    def account():
        return json.dumps(panel.command(dict(op='check', revision=state['revision'],
                                             ids=selected, delta=True))).encode()

    def local():
        return json.dumps(pool.command(dict(op='check', revision=pool.revision,
                                            id=next(iter(pool.rows)), delta=True))).encode()

    print('Provider response bytes', len(measure('Provider check 1/1000', account)))
    with patch.object(proxy_net, 'Stream', lambda *a, **k: io.BytesIO()), \
            patch.object(pool.budget, 'take', lambda stop: True):
        print('Local response bytes', len(measure('Local check 1/1000', local)))
    with storage.journal(0) as db:
        db.executemany('INSERT INTO downloads VALUES (?,0,?,?,?,?,1)',
                       ((n, 'Example', str(n), str(folder), 'item-%s.jpg' % n) for n in range(1, 50001)))
    assert measure('History deep page 50k', lambda: storage.history_page('', 100, 0))['more']
    assert not measure('History no match 50k', lambda: storage.history_page('missing', 0, 0))['items']
    entry = folder / '0.jpg'
    entry.write_bytes(b'local sample')
    digest = storage.fingerprint(entry, lambda: None)
    with storage.Matches(folder, 'demo', lambda: None).db() as db:
        for i in range(10000):
            path = folder / ('%s.jpg' % i)
            if i:
                path.write_bytes(b'local sample')
            db.execute('INSERT INTO files VALUES (?,?,?,?)', (str(i), path.name, 12, digest))
    view = gallery.Gallery()
    assert len(measure('Gallery 10k tiny files', lambda: view.scan(folder), 3)) == 10000
    print('Process peak RSS KiB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as temp:
        os.environ.update(XDG_DATA_HOME=temp, XDG_CONFIG_HOME=temp)
        destination = Path(temp) / 'media'
        destination.mkdir()
        bench(destination)
