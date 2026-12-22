"""Read-only account refresh, currency display and optional fixed-origin rate lookup."""
from datetime import date, timedelta
from decimal import Decimal
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import proxymania as pm
import rates
import routing
from test_proxymania import BUY, KEY, Provider


def xml(day=None):
    return ("""<?xml version="1.0" encoding="windows-1251"?>
<ValCurs Date="{}" name="Курсы">
<Valute><CharCode>USD</CharCode><Nominal>1</Nominal><Value>80,0000</Value></Valute>
<Valute><CharCode>CNY</CharCode><Nominal>10</Nominal><Value>105,1230</Value></Valute>
</ValCurs>""".format((day or date.today()).strftime('%d.%m.%Y'))).encode('cp1251')


class BalanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, XDG_CONFIG_HOME=tmp.name, XDG_DATA_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.provider = Provider()
        self.panel = pm.Panel(routing.Pool(), self.provider.send)
        self.panel.command(dict(op='connect', key=KEY))
        self.provider.calls.clear()

    def call(self, op, **args):
        return self.panel.command(dict(op=op, revision=self.panel.revision, **args))

    def test_only_balance_read_when_requested(self):
        rev = self.panel.revision
        for n, expected in [(0,'0.00'), (Decimal('-0.00'),'0.00'), (Decimal('0.01'),'0.01'), (124,'124.00')]:
            self.provider.balance = n
            with patch.object(pm.time, 'time', return_value=2345678):
                out = self.call('balance')
            self.assertEqual((out['balance'], out['balanceAt']), (expected, 2345678))
            self.assertNotIn('rows', out)
            self.assertEqual(self.call('state')['balance'], expected)
        self.assertEqual(self.provider.calls, [('get_balance', {}, None)]*4)
        self.assertEqual(rev, self.panel.revision)

    def test_invalid_is_never_zero_or_previous_value(self):
        for value in (None, '', False, '0', -1, Decimal('0.001'), Decimal('NaN')):
            self.provider.balance = value
            self.assertRaisesRegex(pm.Issue,pm.BAD,self.call,'balance')
            self.assertIsNone(self.call('state')['balance'])
        for bad in [dict(status='ok'), pm.Issue(pm.OFFLINE)]:
            self.provider.overrides['get_balance'] = bad
            self.assertRaises(pm.Issue,self.call,'refresh')
            self.assertIsNone(self.call('state')['balanceAt'])
        self.provider.overrides.clear()
        self.provider.balance = 5
        self.assertEqual(self.call('balance')['balance'], '5.00')

    def test_inventory_failure_does_not_hide_new_balance(self):
        self.provider.overrides['get_proxies'] = pm.Issue(pm.OFFLINE)
        self.provider.balance = 3
        self.assertRaises(pm.Issue,self.call,'refresh')
        self.assertEqual(self.call('state')['balance'], '3.00')

    def test_unfunded_estimate_has_no_confirmation_or_payment(self):
        old = self.call('prepare', **BUY)['preview']['token']
        self.provider.calls.clear()
        for request in [BUY, dict(action='renew',period=30,ids=list(self.panel.rows))]:
            self.provider.balance = 0
            preview = self.call('prepare',estimateIfShort=True,**request)['preview']
            self.assertEqual(preview['shortfall'], '151.00')
            self.assertNotIn('token',preview)
            self.assertNotIn('left',preview)
            self.assertIsNone(self.panel.quote)
            self.provider.balance = 1000
            for token in (None, '', old):
                self.assertRaises(pm.Issue,self.call,'execute',token=token,confirm=True)
            self.assertIsNone(self.panel.orders.read())
        self.assertEqual([x[0] for x in self.provider.calls],['get_price','get_balance']*2)

    def test_estimate_rechecks_funds_and_never_uses_client_amount(self):
        self.provider.balance = Decimal('150.99')
        out = self.call('prepare',estimateIfShort=True,balance=500,total=1,**BUY)
        self.assertEqual(out['preview']['shortfall'],'0.01')
        self.provider.balance = Decimal('151.00')
        out = self.call('prepare',estimateIfShort=True,**BUY)['preview']
        self.assertEqual(out['left'],'0.00')
        self.provider.balance = 0
        self.assertRaisesRegex(pm.Issue,pm.FUNDS,self.call,'execute',token=out['token'],confirm=True)
        self.assertIsNone(self.panel.orders.read())

    def test_rate_actions_are_local_and_do_not_change_price(self):
        with patch.object(rates,'daily',side_effect=AssertionError):
            data = self.call('rate', currency='USD', source='manual', value='80,50', confirm=True)
            self.assertEqual(data['rates']['USD']['rub'], '80.5')
            self.assertEqual(data['rates'], self.call('state')['rates'])
            self.assertFalse(self.provider.calls)
            self.assertNotIn(KEY,rates.path().read_text())
            self.assertNotIn('1240',rates.path().read_text())
            preview = self.call('prepare',**BUY)['preview']
            self.assertEqual([preview[k] for k in ('balance','total','left')], ['1240.00','151.00','1089.00'])
            self.assertEqual(self.call('rate',currency='USD',source='clear',confirm=True)['rates'],{})
            self.provider.balance += 1
            self.assertRaisesRegex(pm.Issue,pm.STALE,self.call,'execute',token=preview['token'],confirm=True)
            self.assertFalse(any(c[0]=='buy_proxies' for c in self.provider.calls))

    def test_rate_requires_opt_in_and_current_session(self):
        with patch.object(rates,'daily',side_effect=AssertionError):
            for args in [{}, {'confirm':1}, {'confirm':True, 'currency':'EUR'}, {'confirm':True,'source':'other'}]:
                self.assertRaises(pm.Issue,self.call,'rate',**dict(dict(currency='USD',source='cbr'), **args))
            for op in ('balance','rate'):
                self.assertRaises(pm.Issue,self.panel.command,dict(op=op, revision='old', currency='USD',source='cbr',confirm=True))
            self.call('disconnect')
            self.assertRaises(pm.Issue,self.call,'rate',currency='USD',source='cbr',confirm=True)
            self.assertFalse(self.provider.calls)

    def test_optional_lookup_fixed_tls_no_secrets(self):
        with patch.object(rates.http.client,'HTTPSConnection') as tls:
            reply = tls.return_value.getresponse.return_value.__enter__.return_value
            reply.status = 200
            reply.read.return_value = xml()
            result = self.call('rate', currency='USD',source='cbr',confirm=True, url='ignored')
            tls.assert_called_once_with('www.cbr.ru',timeout=8)
            tls.return_value.request.assert_called_once_with('GET','/scripts/XML_daily.asp')
            self.assertFalse(self.provider.calls)
            self.assertEqual(result['rates']['CNY']['rub'], '10.5123')
            self.assertEqual(result['rates']['USD']['rub'], '80')
            self.assertEqual(result['rates'], rates.read())
            self.assertNotIn(KEY, json.dumps(result))
            reply.status = 302
            self.assertRaises(pm.Issue,self.call,'rate',currency='USD',source='cbr',confirm=True)
            self.assertEqual(tls.call_count, 2)
            self.assertEqual(result['rates'], rates.read())

    def test_switch_saved_rates_offline_retains_dates(self):
        yesterday = (date.today()-timedelta(days=1)).isoformat()
        old = dict(USD=dict(source='manual', rub='80', date=yesterday))
        routing.atomic(rates.path(), old)
        self.assertEqual(rates.snapshot(), dict(rates=old, alternates={}))
        bank = dict(USD=dict(source='cbr', rub='83.2114', date=date.today().isoformat()))
        with patch.object(rates, 'daily', return_value=bank) as fetch:
            data = self.call('rate', currency='USD', source='cbr', confirm=True)
            self.assertEqual((data['rates'], data['alternates']), (bank, old))
            for source, expected, other in [('manual',old,bank), ('cbr',bank,old)]:
                data = self.call('rate', currency='USD', source='saved', value=source, confirm=True)
                self.assertEqual((data['rates'], data['alternates']), (expected, other))
                self.assertEqual(self.call('state')['alternates'], other)
            fetch.assert_called_once_with()
        self.assertFalse(self.provider.calls)

    def test_independent_currency_sources_and_reset(self):
        rates.update('USD', 'manual', '80')
        rates.update('CNY', 'manual', '10')
        with patch.object(rates.http.client, 'HTTPSConnection') as tls:
            reply = tls.return_value.getresponse.return_value.__enter__.return_value
            reply.status = 200
            reply.read.return_value = xml().replace(b'80,0000', b'83,2114')
            rates.update('USD', 'cbr', None)
            state = rates.snapshot()
            self.assertEqual(state['rates']['CNY']['source'], 'manual')
            self.assertEqual(state['alternates']['CNY']['rub'], '10.5123')
            rates.update('USD', 'manual', '81')
            self.assertEqual(rates.snapshot()['alternates']['USD']['rub'], '83.2114')
            rates.update('CNY', 'saved', 'cbr')
            rates.update('USD', 'clear', None)
            tls.assert_called_once()
        data = rates.snapshot()
        self.assertEqual(set(data['rates']), {'CNY'})
        self.assertEqual(set(data['alternates']), {'CNY'})
        self.assertEqual(data['alternates']['CNY']['rub'], '10')
        self.assertNotIn('USD', rates.path().read_text())

    def test_invalid_or_expired_alternates_never_reselected(self):
        active = rates.update('USD', 'manual', '80')
        stale = (date.today()-timedelta(days=8)).isoformat()
        for row in [None, [], active['USD'], dict(active['USD'], date=stale, source='cbr'),
                    dict(active['USD'], source='cbr', rub='0'), dict(active['USD'], source='unknown')]:
            routing.atomic(rates.path(), dict(active, alternates={'USD':row}))
            before = rates.path().read_bytes()
            self.assertEqual(rates.snapshot(), dict(rates=active, alternates={}))
            with patch.object(rates, 'daily', side_effect=AssertionError):
                for value in ('manual', 'cbr', 'invalid', None):
                    self.assertRaises(rates.RateError, rates.update, 'USD', 'saved', value)
            self.assertEqual(rates.path().read_bytes(), before)

    def test_expired_active_does_not_silently_change_source(self):
        active = rates.update('USD', 'manual', '80')
        stale = (date.today()-timedelta(days=8)).isoformat()
        routing.atomic(rates.path(), dict(USD=dict(active['USD'], date=stale, source='cbr'),
                                         alternates=active))
        self.assertEqual(rates.snapshot(), dict(rates={}, alternates=active))
        self.assertEqual(rates.update('USD', 'saved', 'manual'), active)
        self.assertEqual(rates.snapshot()['alternates'], {})

    def test_invalid_rates_and_cache_expiry(self):
        for bad in (0,True,None,'NaN','0','0.0000001','-1','1e2','10.00.00','10001', ' 1', '1.0000001'):
            self.assertRaises(rates.RateError,rates.update,'USD','manual',bad)
        data = rates.update('USD','manual','88.75')
        data['USD']['date'] = (date.today()-timedelta(days=8)).isoformat()
        routing.atomic(rates.path(), data)
        self.assertEqual(rates.read(),{})
        for corrupt in ['{','[1]', '{"USD":null}', '{"USD":{"date":null}}', ' '*2049]:
            rates.path().write_text(corrupt)
            self.assertEqual(rates.read(),{})

    def test_invalid_feed_preserves_manual_rate(self):
        original = rates.update('CNY','manual','12.50')
        with patch.object(rates.http.client,'HTTPSConnection') as tls:
            reply = tls.return_value.getresponse.return_value.__enter__.return_value
            reply.status = 200
            for raw in [xml(date.today()-timedelta(days=8)),xml(date.today()+timedelta(days=4)),
                        b'?', b'<!DOCTYPE evil>'+xml(), b'a'*(rates.LIMIT+1),
                        xml().replace(b'USD',b'CNY'),xml().replace(b'80,0000',b'0'),
                        xml().replace(b'105,1230',b'NaN'),xml().replace(b'10<',b'0<')]:
                reply.read.return_value = raw
                self.assertRaises(rates.RateError,rates.update,'USD','cbr',None)
                self.assertEqual(original,rates.read())
            reply.read.return_value = xml()
            rates.update('USD','cbr',None)
            self.assertEqual(original['CNY'], rates.read()['CNY'])
