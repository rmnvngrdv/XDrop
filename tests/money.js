'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const context = vm.createContext({});
vm.runInContext(fs.readFileSync('web/money.js','utf8'),context);
const fx = {USD:{rub:'80'},CNY:{rub:'10.5'}};
const ru = context.accountMoney('ru',fx);
const en = context.accountMoney('en',fx);
const zh = context.accountMoney('zh-CN',fx);
assert.match(ru.both('124.40'),/124,40\s₽/);
assert.equal(en.estimate('1240.00'),'≈ $15.50');
assert.equal(en.estimate('0.40'),'≈ $0.01');
assert.equal(en.estimate('0.01'),'< $0.01');
assert.equal(en.estimate('0.00'),'$0.00');
assert.equal(context.accountMoney('zh-CN',{}).estimate('0.00'),'¥0.00');
assert.equal(zh.estimate('105.00'),'≈ ¥10.00');
assert.equal(zh.estimate('0.01'),'< ¥0.01');
assert.equal(context.accountMoney('en',{}).estimate('10.00'),'');
assert.equal(context.accountMoney('en',{}).estimate('0.00'),'$0.00');
assert.match(en.both('151.00'),/151.00.*≈ \$1.89/);
assert.equal(en.estimate('999999999999.99'),'≈ $12,500,000,000.00');
for (const value of [null,undefined,'',false,'nan','0.001']) assert.equal(en.both(value),'—');
for (const [locale,expected] of [['ru','RUB'], ['en','USD'], ['zh-CN','CNY']]) {
  for (const pref of ['auto','RUB','USD','CNY']) {
    const code = pref==='auto' ? expected : pref;
    const m = context.accountMoney(locale,fx,pref);
    assert.equal(m.currency,code);
    const fmt = new Intl.NumberFormat(locale,{style:'currency',currency:code});
    assert.equal(m.estimate('840.00'),code==='RUB' ? '' : '≈ '+fmt.format(code==='USD' ? 10.5 : 80));
    assert.equal(m.estimate('0.00'),code==='RUB' ? '' : fmt.format(0));
    assert.equal(m.original('840.00'),context.accountMoney(locale,fx,'RUB').original('840.00'));
    assert.equal(context.accountMoney(locale,{},pref).estimate('429.00'),'');
  }
  assert.equal(context.accountMoney(locale,fx,'unknown').currency,expected);
}
assert.match(context.accountMoney('ru',fx,'USD').both('429.00'),/429,00\s₽.*≈ 5,36\s\$/);
assert.equal(context.accountMoney('en',{USD:{rub:'83.2114'}},'USD').estimate('429.00'),'≈ $5.16');
console.log('Verified RUB amounts, USD and CNY estimates, missing inputs and sub-cent rounding');
