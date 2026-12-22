'use strict';

// Display only. The order and its confirmation token always refer to RUB.
function displayCurrency(locale, preference) {
  if (['RUB','USD','CNY'].includes(preference)) return preference;
  return ({en:'USD', 'zh-CN':'CNY'})[locale] || 'RUB';
}

function accountMoney(locale, rates, preference) {
  const currency = displayCurrency(locale, preference);
  const rate = currency === 'RUB' ? undefined : rates?.[currency];
  const format = code => new Intl.NumberFormat(locale,{style:'currency',currency:code});
  const rub = format('RUB'), local = format(currency);
  const valid = s => typeof s === 'string' && /^\d{1,12}(?:\.\d{1,2})?$/.test(s);
  const original = s => valid(s) ? rub.format(Number(s)) : '—';
  function estimate(s) {
    if (!valid(s) || currency==='RUB') return '';
    if (Number(s)===0) return local.format(0);
    if (!rate) return '';
    // Integer kopecks divided by RUB per unit, rounded once to the nearest cent or fen.
    const [whole, fraction=''] = s.split('.');
    const [units, digits=''] = rate.rub.split('.');
    const scaled = BigInt(whole + fraction.padEnd(2,'0')) * 10n**BigInt(digits.length);
    const divisor = BigInt(units + digits);
    const minor = (2n*scaled + divisor) / (2n*divisor);
    if (minor===0n) return '< '+local.format(.01);
    return '≈ '+local.format(Number(minor)/100);
  }
  function both(s) {
    const converted=estimate(s);
    return original(s)+(converted ? ' · '+converted : '');
  }
  return {currency,rate,original,estimate,both};
}
