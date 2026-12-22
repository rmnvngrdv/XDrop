"""Offline v2 fixtures. Only reserved hostnames and synthetic credentials."""
from copy import deepcopy
from decimal import Decimal
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock

import app
import proxymania as pm
import proxy_formats as fmt
import routing

KEY = 'local-sample-key'
PLAN = dict(type='ipv4shared', country='s4', iso='NL', count_min=1,
            count_max=50, available=20, periods=[30,60,90])
BUY = dict(action='buy', count=2, period=30, plan='ipv4shared/s4', protocol='socks5')


def proxy(n):
    return dict(id=n, order_id=71, type='ipv4shared', country='s4', status='active',
                expire='2027-01-18 22:32:00', http='ams{}.example.org:8080'.format(n),
                socks='ams{}.example.org:1080'.format(n), username='synthetic-user', password='synthetic:password',
                ip_auth=False, ip_auth_addr=None, ip_auth_support='order', renew_support=True,
                change_ip_url='private-url', secret='private-field', comment='')


class Provider:
    def __init__(self):
        self.items = [proxy(1), proxy(2)]
        self.catalog = [PLAN.copy()]
        self.calls = []
        self.price = Decimal('75.50')
        self.balance = Decimal('1240.00')
        self.overrides = {}

    def send(self, key, method, params, body):
        assert key == KEY
        self.calls.append((method, params, body))
        if method in self.overrides:
            result = self.overrides[method]
            if isinstance(result, Exception):
                raise result
            return result
        data = dict(status='ok')
        if method == 'get_balance':
            data['balance'] = self.balance
        elif method == 'get_catalog':
            data['items'] = self.catalog
        elif method == 'get_proxies':
            data.update(items=self.items, total=len(self.items))
        elif method == 'get_price':
            data.update(params, sum=self.price*params['count'])
        elif method in ('buy_proxies','renew','get_order'):
            data.update(state='completed', order_id=99, request_id=params['request_id'],
                        kind='renew' if method=='renew' else 'buy', sum=151, proxies=self.items)
        elif method == 'check_proxies':
            data['items'] = [dict(id=int(i), alive=True, ip='192.0.2.1', time=83)
                             for i in params['proxy_ids'].split(',')]
        elif method not in ('set_comment', 'set_ipauth'):
            raise AssertionError(method)
        return deepcopy(data)


class TransportTests(unittest.TestCase):
    def test_fixed_tls_no_redirect_or_env_proxy(self):
        with patch.object(pm.http.client, 'HTTPSConnection') as tls:
            conn = tls.return_value
            response = conn.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = b'{"status":"ok","balance":194.15}'
            result = pm.request(KEY,'get_balance',{},None)
            self.assertEqual(result['balance'], Decimal('194.15'))
            tls.assert_called_once_with('proxymania.dev',timeout=20)
            self.assertEqual(conn.request.call_args.args[:2], ('GET','/api/v2/get_balance/'+KEY))
            response.status = 302
            self.assertRaises(pm.Issue,pm.request,KEY,'get_balance',{},None)
            self.assertEqual(tls.call_count,2)
            self.assertRaises(pm.Issue,pm.request,KEY,'not_a_method',{},None)

    def test_post_schema(self):
        with patch.object(pm.http.client,'HTTPSConnection') as tls:
            conn = tls.return_value
            res = conn.getresponse.return_value.__enter__.return_value
            res.status = 200
            res.read.return_value = b'{"status":"ok"}'
            pm.request(KEY,'renew',dict(period=30),dict(proxy_ids=[12,13]))
            verb,path,body,headers = conn.request.call_args.args
            self.assertEqual(verb,'POST')
            self.assertTrue(path.endswith('?period=30'))
            self.assertEqual(json.loads(body),dict(proxy_ids=[12,13]))
            self.assertEqual(headers['Content-Type'],'application/json')

    def test_transport_redaction_and_limits(self):
        with patch.object(pm.http.client,'HTTPSConnection') as tls:
            conn = tls.return_value
            res = conn.getresponse.return_value.__enter__.return_value
            res.status = 429
            res.getheader.return_value = '35'
            self.assertEqual(pm.request(KEY,'get_balance',{},None)['retry_after'],35)
            res.status = 403
            self.assertRaisesRegex(pm.Issue,pm.ACCESS,pm.request,KEY,'get_balance',{},None)
            conn.request.side_effect = OSError(KEY)
            with self.assertRaises(pm.Issue) as err:
                pm.request(KEY,'get_balance',{},None)
            self.assertNotIn(KEY,str(err.exception))


class AccountTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict(os.environ,XDG_CONFIG_HOME=folder.name,XDG_DATA_HOME=folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.provider = Provider()
        self.pool = routing.Pool()
        self.panel = pm.Panel(self.pool, self.provider.send)
        self.snapshot = self.call('connect', key=KEY)
        self.ids = [r['ref'] for r in self.snapshot['rows']]

    def call(self,op,**kw):
        return self.panel.command(dict(op=op, revision=self.panel.revision, **kw))

    def quote(self,**params):
        return self.call('prepare',**params)['preview']

    def execute(self, q):
        return self.call('execute',confirm=True,token=q['token'])

    def test_no_secrets_in_state_disk_or_errors(self):
        self.assertEqual(self.snapshot['rows'][0]['iso'],'NL')
        self.assertEqual(self.snapshot['balance'],'1240.00')
        self.assertEqual(len(self.provider.calls),3)
        self.execute(self.quote(**BUY))
        for bad in (KEY,'synthetic-user','synthetic:password','private-url','private-field'):
            self.assertNotIn(bad,json.dumps(self.call('state')))
            for f in self.root.rglob('*'):
                if f.is_file():
                    self.assertNotIn(bad.encode(),f.read_bytes())
        self.provider.overrides['get_balance']=dict(status='error',code=KEY)
        self.assertRaisesRegex(pm.Issue,pm.REFUSED,self.call,'refresh')
        self.assertFalse(self.call('disconnect')['connected'])
        self.assertFalse(self.panel.key or self.panel.raw or self.panel.quote)

    def test_wrong_key_never_installs_a_session(self):
        self.call('disconnect')
        self.provider.overrides['get_balance']=dict(status='error',code='wrong key')
        self.assertRaisesRegex(pm.Issue,pm.ACCESS,self.call,'connect',key=KEY)
        self.assertFalse(self.panel.key)

    def sync(self,**kw):
        return self.call('sync',ids=self.ids,protocol='socks5',confirm=True,**kw)

    def test_manual_sync_is_stable_and_preserves_mode(self):
        self.sync(poolRevision=self.pool.revision)
        self.assertEqual(len(self.pool.rows),2)
        key = next(iter(self.pool.rows))
        self.assertEqual(self.pool.rows[key]['port'],1080)
        self.assertEqual(self.pool.rows[key]['network'],'shared')
        self.pool.commit(self.pool.rows,'fixed','',key,False)
        self.provider.items[0]['socks']='new.example.org:1081'
        self.call('refresh')
        self.assertRaises(fmt.Invalid,self.sync,poolRevision='stale')
        self.sync(poolRevision=self.pool.revision)
        self.assertEqual(len(self.pool.rows),2)
        self.assertEqual(self.pool.choose()[1],key)
        self.assertEqual(self.pool.rows[key]['address'],'new.example.org')

    def test_invalid_endpoint_no_partial_sync(self):
        self.provider.items[1]['http']='127.0.0.1:8000'
        self.call('refresh')
        self.assertRaises(pm.Issue,self.call,'sync',ids=self.ids,protocol='http',
                          confirm=True,poolRevision=self.pool.revision)
        self.assertFalse(self.pool.rows)

    def test_duplicate_provider_ids(self):
        self.provider.items[1].update(id=1,type='ipv6',country='VN')
        state=self.call('refresh')
        self.assertEqual(state['rows'][1]['ref'],'ipv6:1')
        self.assertRaises(pm.Issue,self.call,'check',ids=['ipv6:1',self.ids[0]])

    def test_check_budgets_and_retry_after(self):
        self.provider.items = [proxy(x+1) for x in range(11)]
        ids=[r['ref'] for r in self.call('refresh')['rows']]
        self.assertRaises(pm.Issue,self.call,'check',ids=ids)
        for _ in range(6):
            row=self.call('check',ids=ids[:10])['rows'][0]
            self.assertEqual(row['check']['ms'],'83')
        self.assertRaisesRegex(pm.Issue,pm.WAIT,self.call,'check',ids=ids[:1])
        self.assertFalse(self.pool.history)

    def test_error_with_http_200(self):
        self.provider.overrides['check_proxies']=dict(status='error',code='check limit',retry_after=40)
        self.assertRaisesRegex(pm.Issue,pm.WAIT,self.call,'check',ids=self.ids)
        count=len(self.provider.calls)
        self.assertRaises(pm.Issue,self.call,'refresh')
        self.assertEqual(len(self.provider.calls),count)

    def test_purchase_uses_exact_quote_once(self):
        q = self.quote(**BUY)
        self.assertEqual((q['total'],q['left']),('151.00','1089.00'))
        self.assertRaises(pm.Issue,self.call,'execute',token=q['token'])
        self.assertRaises(pm.Issue,self.call,'execute',token='other',confirm=True)
        self.assertNotIn('buy_proxies',[c[0] for c in self.provider.calls])
        out=self.execute(q)
        self.assertEqual(out['order']['state'],'completed')
        self.assertRaises(pm.Issue,self.execute,q)
        calls=[c for c in self.provider.calls if c[0]=='buy_proxies']
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0][1]['request_id'],out['order']['request'])
        self.assertEqual(calls[0][1]['country'],'s4')
        self.assertEqual(calls[0][1]['protocol'],'socks5')

    def test_expired_price_and_balance(self):
        q=self.quote(**BUY)
        self.provider.price=Decimal(80)
        self.assertRaisesRegex(pm.Issue,pm.STALE,self.execute,q)
        q=self.quote(**BUY)
        with patch.object(pm.time,'monotonic',return_value=10**14):
            self.assertRaises(pm.Issue,self.execute,q)
        self.provider.balance=Decimal('0.01')
        self.assertRaisesRegex(pm.Issue,pm.FUNDS,self.quote,**BUY)
        self.assertNotIn('buy_proxies',[c[0] for c in self.provider.calls])

    def test_processing_survives_restart_without_retry(self):
        for error in [pm.Issue(pm.OFFLINE),dict(status='error',code='order review')]:
            q=self.quote(**BUY)
            self.provider.overrides['buy_proxies']=error
            self.assertRaisesRegex(pm.Issue,pm.UNKNOWN,self.execute,q)
            self.panel=pm.Panel(self.pool,self.provider.send)
            last=self.call('connect',key=KEY)['order']
            self.assertEqual(last['state'],'unknown')
            self.assertRaisesRegex(pm.Issue,pm.PENDING,self.quote,**BUY)
            result=self.call('lookup',request=last['request'])
            self.assertEqual(result['order']['state'],'completed')
        self.assertEqual(len([c for c in self.provider.calls if c[0]=='buy_proxies']),2)

    def test_unknown_payment_requires_lookup_before_manual_resolution(self):
        self.provider.overrides['buy_proxies']=pm.Issue(pm.OFFLINE)
        self.assertRaises(pm.Issue,self.execute,self.quote(**BUY))
        rid=self.call('state')['order']['request']
        self.assertIsNone(self.call('state')['balance'])
        self.assertRaises(pm.Issue,self.call,'acknowledge',request=rid,confirm=True)
        self.provider.overrides['get_order']=pm.Issue(pm.OFFLINE)
        self.assertRaises(pm.Issue,self.call,'lookup',request=rid)
        self.assertRaises(pm.Issue,self.call,'acknowledge',request=rid,confirm=True)
        self.provider.overrides['get_order']=dict(status='error',code='order not found')
        self.assertEqual(self.call('lookup',request=rid)['order']['state'],'missing')
        self.assertRaises(pm.Issue,self.quote,**BUY)
        self.assertRaises(pm.Issue,self.call,'acknowledge',request=rid)
        self.call('acknowledge',request=rid,confirm=True)
        self.quote(**BUY)
        self.assertEqual(sum(m=='buy_proxies' for m,_,_ in self.provider.calls),1)

    def test_binding_changed_outside_preview(self):
        q=self.quote(action='bind',ip='1.1.1.1',ids=self.ids[:1])
        self.provider.items.append(proxy(3))
        self.assertRaisesRegex(pm.Issue,pm.STALE,self.execute,q)
        self.assertNotIn('set_ipauth',[c[0] for c in self.provider.calls])

    def test_journal_failure_prevents_payment(self):
        q=self.quote(**BUY)
        with patch.object(self.panel.orders,'save',side_effect=pm.Issue(pm.LOCAL)):
            self.assertRaisesRegex(pm.Issue,pm.LOCAL,self.execute,q)
        self.assertNotIn('buy_proxies',[c[0] for c in self.provider.calls])

    def test_partial_renewal(self):
        self.provider.overrides['renew']=dict(status='ok',kind='renew',state='partial',order_id=110,
                                               renewed=[1], failed=[dict(id=2)],sum=77)
        q=self.quote(action='renew',ids=self.ids,period=30)
        out=self.execute(q)['order']
        _,params,body=self.provider.calls[-1]
        self.assertNotIn('count',params)
        self.assertEqual(body['proxy_ids'],[1,2])
        self.assertEqual(out['failed'],[2])
        self.assertEqual(out['charged'],'77')
        self.assertRaises(pm.Issue,self.quote,**BUY)

    def test_order_binding_scope_and_comment(self):
        q=self.quote(action='bind',ip='1.1.1.1',ids=self.ids[:1])
        self.assertEqual(q['body']['proxy_ids'],[1,2])
        self.execute(q)
        self.assertEqual(self.provider.calls[-4][0],'set_ipauth')
        self.assertRaises(fmt.Invalid,self.quote,action='bind',ip='127.0.0.1',ids=self.ids)
        self.provider.items[0]['order_id']=None
        self.call('refresh')
        self.assertRaises(pm.Issue,self.quote,action='bind',ip='',ids=self.ids[:1])
        q=self.quote(action='comment',comment='',ids=self.ids)
        self.execute(q)
        self.assertEqual(self.provider.calls[-4][1]['comment'],'')

    def test_mobile_city_and_stock_validation(self):
        self.provider.catalog=[dict(PLAN,type='mobile',country='VN',iso='VN',
                                    cities=[dict(id=17,operator_id=12,name='Hue',available=2)],
                                    operators=[dict(id=12,name='Carrier')])]
        self.call('refresh')
        self.assertRaises(pm.Issue,self.quote,**dict(BUY,plan='mobile/VN',city=19))
        q=self.quote(**dict(BUY,plan='mobile/VN',city=17))
        self.assertEqual(q['args']['operator_id'],12)

    def test_local_command_with_download_running(self):
        with app.Server(0,self.root) as srv, patch.object(srv,'active',return_value=[MagicMock()]):
            srv.provider.send=self.provider.send
            state=srv.action('proxymania',dict(op='connect',key=KEY))
            self.assertTrue(state['connected'])
            with self.assertRaises(app.media.Problem):
                srv.action('proxymania',dict(op='sync',revision=state['revision']))


class SavedKeyTests(unittest.TestCase):
    """Simulate the Secret Service command boundary without reading any desktop secrets."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict(os.environ, XDG_CONFIG_HOME=folder.name, XDG_DATA_HOME=folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.store = {}
        self.locked = False
        self.provider = Provider()
        self.pool = routing.Pool()
        self.restart()
        run = patch.object(routing.subprocess, 'run', side_effect=self.secret)
        self.run = run.start()
        self.addCleanup(run.stop)

    def restart(self):
        self.panel = pm.Panel(self.pool, self.provider.send)

    def secret(self, cmd, **kwargs):
        self.assertNotIn(KEY, ' '.join(cmd))
        self.assertEqual(cmd[0], 'secret-tool')
        self.assertEqual(cmd[-4:-2], ['application', 'xdrop-local'])
        self.assertTrue(kwargs['check'])
        self.assertEqual(kwargs['stderr'], routing.subprocess.DEVNULL)
        action, item = cmd[1], tuple(cmd[-2:])
        if self.locked or (action != 'store' and item not in self.store):
            raise routing.subprocess.CalledProcessError(1, cmd, stderr=KEY.encode())
        if action == 'store':
            if item[0] == 'proxymania':
                self.assertEqual(cmd[2], '--label=XDrop ProxyMania')
                self.assertEqual(kwargs['input'], KEY.encode())
            self.store[item] = kwargs['input']
        elif action == 'clear':
            del self.store[item]
        else:
            self.assertEqual(action, 'lookup')
            self.assertEqual(kwargs['input'], b'')
            return MagicMock(stdout=self.store[item]+b'\n')
        return MagicMock(stdout=b'')

    def call(self, op, **fields):
        result = self.panel.command(dict(op=op, revision=self.panel.revision, **fields))
        self.assertNotIn(KEY, json.dumps(result))
        return result

    def save(self):
        return self.call('connect', key=KEY, remember=True)

    def test_explicit_opt_in_only(self):
        self.assertRaises(pm.Issue, self.call, 'connect', key=KEY, remember=1)
        self.assertFalse(self.call('connect', key=KEY)['keySaved'])
        self.restart()
        self.assertFalse(self.call('open')['connected'])
        self.run.assert_not_called()
        self.assertFalse(self.panel.vault.path.exists())

    def test_rejected_key_never_saved(self):
        self.provider.overrides['get_balance'] = dict(status='error', code='wrong key')
        self.assertRaisesRegex(pm.Issue, pm.ACCESS, self.save)
        self.run.assert_not_called()
        self.assertFalse(self.panel.key)

    def test_lazy_restore_after_restart_and_explicit_disconnect(self):
        state = self.save()
        self.assertTrue(state['keySaved'])
        self.assertFalse(state['saved'])
        self.assertEqual(self.panel.vault.path.stat().st_mode & 0o777, 0o600)
        for f in self.root.rglob('*'):
            if f.is_file():
                self.assertNotIn(KEY.encode(), f.read_bytes())
        self.run.reset_mock()
        self.provider.calls.clear()
        self.restart()
        self.assertFalse(self.call('state')['connected'])
        self.assertFalse(self.provider.calls)
        self.run.assert_not_called()
        self.assertTrue(self.call('open')['connected'])
        self.call('open')
        self.assertEqual([r[0] for r in self.provider.calls], ['get_balance', 'get_catalog', 'get_proxies'])
        self.assertTrue(self.call('disconnect')['keySaved'])
        self.assertFalse(self.call('open')['connected'])
        self.run.assert_called_once()
        self.assertTrue(self.call('resume', keyRevision=state['keyRevision'])['connected'])

    def test_separate_proxy_entry_and_confirmed_removal(self):
        state = self.save()
        ref = state['keyRevision']
        slot = self.panel.vault.slot()
        routing.keyring('store', slot, dict(fixture=1))
        self.assertRaises(pm.Issue, self.call, 'forget', keyRevision=ref)
        self.assertRaises(pm.Issue, self.call, 'forget', keyRevision='wrong', confirm=True)
        self.assertEqual(len(self.store), 2)
        out = self.call('forget', keyRevision=ref, confirm=True)
        self.assertFalse(out['connected'] or out['keySaved'] or self.panel.key)
        self.assertEqual(routing.keyring('lookup', slot), dict(fixture=1))
        self.assertEqual(len(self.store), 1)
        self.restart()
        self.assertFalse(self.call('open')['connected'])

    def test_locked_save_warns_without_persisting(self):
        self.locked = True
        out = self.save()
        self.assertTrue(out['connected'])
        self.assertEqual(out['keyWarning'], pm.SAVE_ERROR)
        self.assertFalse(out['keySaved'] or self.store)
        self.assertFalse(self.panel.vault.path.exists())

    def test_missing_tool_and_timeout(self):
        for exc in (FileNotFoundError(), routing.subprocess.TimeoutExpired('secret-tool', 12)):
            self.run.side_effect = exc
            with patch.object(pm.shutil, 'which', return_value=None):
                out = self.save()
                self.assertFalse(out['keyring'])
                self.assertEqual(out['keyWarning'], pm.SAVE_ERROR)
            self.call('disconnect')

    def test_locked_restore_does_not_contact_provider_and_can_retry(self):
        ref = self.save()['keyRevision']
        self.restart()
        self.provider.calls.clear()
        self.locked = True
        self.assertRaisesRegex(pm.Issue, routing.LOCKED, self.call, 'open')
        self.assertFalse(self.provider.calls or self.panel.key)
        self.assertRaisesRegex(pm.Issue, pm.CLEAR_ERROR, self.call, 'forget', keyRevision=ref, confirm=True)
        self.assertTrue(self.call('state')['keySaved'])
        self.locked = False
        self.assertTrue(self.call('resume', keyRevision=ref)['connected'])

    def test_removed_key_allows_explicit_local_reset(self):
        ref = self.save()['keyRevision']
        self.restart()
        self.store.clear()
        self.assertRaises(pm.Issue, self.call, 'open')
        self.assertRaises(pm.Issue, self.call, 'unlink', keyRevision=ref)
        self.assertFalse(self.call('unlink', keyRevision=ref, confirm=True)['keySaved'])
        self.assertTrue(self.save()['keySaved'])

    def test_profile_write_failure_rolls_back(self):
        with patch.object(routing, 'atomic', side_effect=OSError):
            self.assertEqual(self.save()['keyWarning'], pm.SAVE_ERROR)
            self.assertFalse(self.store)
            self.assertFalse(self.panel.vault.path.exists())

    def test_stale_tab_cannot_overwrite_or_forget_replacement(self):
        state = self.save()
        other = pm.Panel(self.pool, self.provider.send)
        self.assertEqual(other.command(dict(op='connect', key=KEY, remember=True))['keyWarning'], pm.SAVE_ERROR)
        self.call('forget', keyRevision=state['keyRevision'], confirm=True)
        replacement = self.save()
        self.assertNotEqual(state['keyRevision'], replacement['keyRevision'])
        self.assertRaises(pm.Issue, other.command, dict(op='forget', keyRevision=state['keyRevision'],
                                                      revision=other.revision, confirm=True))
        self.assertEqual(len(self.store), 1)

    def test_no_payment_replay_on_saved_key_restore(self):
        self.save()
        self.provider.overrides['buy_proxies'] = pm.Issue(pm.OFFLINE)
        quote = self.call('prepare', **BUY)['preview']
        self.assertRaises(pm.Issue, self.call, 'execute', token=quote['token'], confirm=True)
        self.restart()
        self.assertEqual(self.call('open')['order']['state'], 'unknown')
        self.assertRaisesRegex(pm.Issue, pm.PENDING, self.call, 'prepare', **BUY)
        self.assertEqual(sum(m == 'buy_proxies' for m, _, _ in self.provider.calls), 1)

    def test_corrupt_metadata_never_reaches_secret_tool(self):
        path = self.panel.vault.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('"--invalid"')
        self.assertTrue(self.call('open')['keyDamaged'])
        self.assertEqual(self.save()['keyWarning'], pm.SAVE_ERROR)
        self.run.assert_not_called()
