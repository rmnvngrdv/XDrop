'use strict';

(() => {
  const box = $('#pm'), el = n => $('#pm'+n);
  const selected = new Set(), names = {ipv4:'IPv4',ipv4shared:'IPv4 Shared',ipv6:'IPv6',isp:'ISP',mobile:'Mobile',mtproto:'MTProto'};
  const pages=pager('pm',render);
  let clock, limitStart=0;
  let state, visible = [], pending, busy = false, shopping = false;
  const call = (op, fields = {}) => api('proxymania',{op,revision:state?.revision,...fields});
  const amounts = () => accountMoney(lang,state.rates,config.currency);
  const money = n => amounts().both(n);
  const sourceName = r => r.source==='cbr' ? t('Банк России') : t('Свой курс');
  const rateText = fx => '1 '+fx.currency+' ≈ '+Number(fx.rate.rub).toLocaleString(lang,{maximumFractionDigits:6})+' RUB';
  const dateText = r => sourceName(r)+' · '+r.date;
  function editor(source) {
    const bank=source==='cbr';
    if (bank) fieldProblem(el('Rate'),'#pmRateError');
    el('Bank').setAttribute('aria-pressed',String(bank));
    el('Manual').setAttribute('aria-pressed',String(!bank));
    el('BankBox').hidden=!bank;
    el('ManualBox').hidden=bank;
  }
  function displayBalance(preserve=false) {
    // Refreshing the balance should not discard a rate being typed.
    const editing=preserve && !el('ManualBox').hidden && el('Rate').value!==el('Rate').defaultValue;
    const fx=amounts();
    const converted=fx.estimate(state.balance);
    const original=fx.original(state.balance);
    el('Balance').textContent=converted || original;
    el('Original').hidden=!converted;
    el('Original').textContent=converted ? original : '';
    const when=state.balanceAt && new Date(state.balanceAt*1000).toLocaleString(lang);
    const status=original==='—' ? t('Баланс недоступен') :
      Number(state.balance)===0 ? t('API вернул нулевой баланс') : t('Баланс по API');
    el('AsOf').textContent=status+(when ? ' · '+when : '');
    currencyOptions(el('Currency'),lang,config.currency);
    const alt=state.alternates?.[fx.currency];
    el('Fx').hidden=fx.currency==='RUB';
    el('FxSummary').textContent=fx.rate ? rateText(fx) : t('Курс не задан');
    el('FxDate').textContent=fx.rate ? dateText(fx.rate) : t('Укажите курс для расчёта в')+' '+fx.currency;
    el('Unit').textContent='1 '+fx.currency+' =';
    const manual=fx.rate?.source==='manual' ? fx.rate : alt?.source==='manual' ? alt : null;
    el('Rate').defaultValue=manual?.rub || '';
    if (!editing) {
      el('Rate').value=el('Rate').defaultValue;
      fieldProblem(el('Rate'),'#pmRateError');
    }
    el('Fetch').textContent=fx.rate?.source==='cbr' ? t('Обновить курс') : t('Получить курс');
    el('ClearRate').hidden=!fx.rate && !alt;
    el('ClearRate').title=(fx.rate && alt ? t('Сбросить оба курса для') : t('Сбросить курс для'))+' '+fx.currency;
    editor(editing ? 'manual' : fx.rate?.source || (alt?.source==='cbr' ? 'manual' : 'cbr'));
  }
  const planName = type => names[type] || type;
  const flag = iso => [...iso].map(c => String.fromCodePoint(c.charCodeAt(0)+127397)).join('');
  const place = r => (r.iso ? flag(r.iso)+' '+r.iso : r.country)+(r.iso && r.iso!==r.country ? ' · '+r.country : '');
  const soon = r => r.active && Date.parse(r.expire.replace(' ','T')+'+03:00') <= Date.now()+7*86400000;
  const rows = () => state.rows.filter(r => selected.has(r.ref));
  const unlocked = () => !state.order || ['failed','completed','acknowledged'].includes(state.order.state);
  function node(tag, value, cls='') {
    const n = document.createElement(tag);
    n.className = cls;
    n.textContent = value;
    return n;
  }
  function options(name, values, label=String) {
    el(name).replaceChildren(...values.map(v => new Option(label(v),v)));
  }
  function message(value='', error=false, kind='success') {
    feedback.show(el('Message'),value,error ? 'error' : kind,'account');
  }
  function limits() {
    clearInterval(clock);
    el('Wait').hidden=true;
    if (!box.open || !state?.connected) return;
    const elapsed=Math.floor((performance.now()-limitStart)/1000);
    const count=el('Action').value==='check' ? selected.size : 0;
    const times=state.checks || [];
    const excess=times.length+count-60;
    const bucket=count<=10 && excess>0 ? times[excess-1] : 0;
    const wait=Math.max(0, state.wait-elapsed);
    const checks= Math.max(0,bucket-elapsed);
    for (const id of ['Refresh','Read','Quote','Lookup','Execute','Run']) {
      const network=id!=='Run' || el('Action').value!=='sync';
      const blocked=network && (wait>0 || (id==='Run' && checks>0));
      el(id).toggleAttribute('data-wait',blocked);
      el(id).setAttribute('aria-disabled',String(blocked || el(id).disabled));
    }
    const seconds=wait || checks;
    if (!seconds) return;
    el('Wait').textContent=(wait ? t('Пауза ProxyMania') : t('Следующая проверка'))+' · '+seconds+' '+t('сек.');
    el('Wait').hidden=false;
    clock=setInterval(limits,1000);
  }
  function task(name, action, loading) {
    el(name).onclick = async () => {
      if (busy || el(name).hasAttribute('data-wait')) return;
      busy = true;
      box.setAttribute('aria-busy','true');
      box.querySelectorAll('#pmLogin,#pmAccount,#pmConfirm,#pmSavedKey').forEach(panel => { panel.inert = true; });
      message(loading ? loading() : t('Запрос к ProxyMania…'),false,'progress');
      try {
        const response = await action();
        message(response || '');
      } catch (e) {
        try {
          if (box.open && name==='Read' && state?.connected) {
            state.balance = state.balanceAt = null;
            displayBalance(true);
            const current=await call('state');
            if (box.open && current.connected && state?.revision===current.revision) {
              state.wait=current.wait;
              state.checks=current.checks;
              limitStart=performance.now();
              limits();
            } else show(current);
          } else if (box.open) show(await call('state'));
        } catch { el('Confirm').hidden = true; }
        if (name==='Forget' && e.message===t('Не удалось удалить ключ. Разблокируйте связку и повторите попытку.'))
          el('Unlink').hidden=false;
        if (!(e.message===t('Достигнут лимит проверок. Повторите позже.') && !el('Wait').hidden))
          message(e.message,true);
        else message();
      } finally {
        box.removeAttribute('aria-busy');
        box.querySelectorAll('[inert]').forEach(panel => { panel.inert = false; });
        busy = false;
        if (box.open && (document.activeElement===document.body || document.activeElement===box)) {
          const target=!el('Confirm').hidden ? el('Back') : !el('Login').hidden ? el('Key') :
            el(name).getClientRects().length && !el(name).disabled ? el(name) : el('Currency');
          target.focus({preventScroll:true});
        }
      }
    };
  }
  function receipt() {
    const o = state.order;
    el('Order').hidden = !o;
    if (!o) return;
    const labels = {completed:t('Выполнен'),processing:t('В обработке'),failed:t('Отклонён'),
      partial:t('Выполнен частично'),review:t('Проверяет поддержка'),missing:t('Заказ не найден. Сверьте списания в кабинете.'),unknown:t('Результат неизвестен'),acknowledged:t('Проверено в кабинете')};
    const lines = [node('b',t('Последний заказ')+' · '+labels[o.state]+(o.order ? ' #'+o.order : '')),
      node('small',o.request)];
    if (o.charged != null) lines.push(node('span',t('Списано')+' '+money(o.charged)));
    for (const [k,label] of [['renewed',t('Продлены')],['failed',t('Не продлены')],['review',t('На проверке')]])
      if (o[k]?.length) lines.push(node('small',label+' · '+o[k].join(', ')));
    if (!unlocked()) lines.push(node('small',t('Сначала проверьте предыдущий заказ. Повторная оплата заблокирована.')));
    el('Receipt').replaceChildren(...lines);
    el('Ack').hidden = !['missing','partial'].includes(o.state);
  }
  function tab(shop) {
    shopping = shop;
    el('Inventory').hidden = shop;
    el('Catalog').hidden = !shop;
    el('Shop').setAttribute('aria-pressed',String(shop));
    el('Mine').setAttribute('aria-pressed',String(!shop));
  }
  function keyHint() {
    el('KeyHint').textContent = state.keySaved ? t('Введённый вручную ключ действует только до выхода. Сохранённый ключ останется прежним.') :
      state.keyDamaged ? t('Проверьте файл proxymania-key.json в папке настроек. Сохранение отключено.') :
      !state.keyring ? t('Для сохранения ключа установите libsecret-tools.') :
      el('Remember').checked ? t('При следующем запуске XDrop подключится, когда вы откроете ProxyMania.') :
      t('По умолчанию ключ хранится только до отключения или выхода.');
  }
  el('Remember').onchange=keyHint;
  function show(data) {
    if (!box.open) return;
    const preserve=state?.connected && data.connected;
    const country=preserve ? el('Country').value : '';
    const scroll=preserve ? box.scrollTop : 0;
    state = data;
    limitStart=performance.now();
    pending = null;
    el('Confirm').hidden = true;
    el('Disconnect').hidden = el('Account').hidden = !state.connected;
    el('Login').hidden = state.connected;
    el('SavedKey').hidden = !state.keySaved;
    el('Unlink').hidden = true;
    el('Resume').hidden = state.connected;
    el('Remember').checked = false;
    el('RememberLabel').hidden = state.keySaved;
    el('Remember').disabled = !state.keyring || state.keySaved;
    keyHint();
    if (!state.connected) {
      clearFields();
      return;
    }
    if (!preserve) {
      selected.clear();
      pages.reset();
      el('Filter').value='active';
    }
    displayBalance(preserve);
    el('Active').textContent = state.rows.filter(r => r.active).length;
    el('Soon').textContent = state.rows.filter(soon).length;
    receipt();
    options('Country',['',...new Set(state.rows.map(r => r.iso || r.country))],
      iso => iso ? (/^[A-Z]{2}$/.test(iso) ? flag(iso)+' ' : '')+iso : t('Все страны'));
    if ([...el('Country').options].some(o=>o.value===country)) el('Country').value=country;
    options('Plan',[...new Set(state.plans.map(p=>p.type))],planName);
    el('Shop').disabled = !state.plans.length;
    tab(false);
    places();
    render();
    box.scrollTop=scroll;
  }
  function places() {
    const plans = state.plans.filter(p => p.type === el('Plan').value);
    const names=Intl.DisplayNames && new Intl.DisplayNames([lang],{type:'region'});
    el('Place').replaceChildren(...plans.map(p => {
      const country=p.iso && names ? names.of(p.iso) : '';
      return new Option([place(p),country].filter(Boolean).join(' · '),p.key);
    }));
    offer();
  }
  const offerPlan = () => state.plans.find(p=>p.key===el('Place').value);
  function offer() {
    const p = offerPlan();
    if (!p) return;
    options('Days',p.periods);
    el('City').replaceChildren(...p.cities.map(c=>new Option(c.name,c.id)));
    el('CityLabel').hidden = !p.cities.length;
    el('Count').min = el('Count').value = p.minimum;
    stock();
  }
  function stock() {
    const p = offerPlan();
    const available = p.cities.find(c=>c.id===Number(el('City').value))?.available ?? p.available;
    const max = Math.min(available,p.maximum);
    el('Count').max = max;
    el('Stock').textContent = unlocked() ? t('В наличии')+' '+available+' · '+t('Минимум')+' '+p.minimum :
      t('Сначала проверьте предыдущий заказ. Повторная оплата заблокирована.');
    el('Quote').disabled = !unlocked() || p.minimum>max || !p.periods.length;
    limits();
  }
  function selection() {
    const n = visible.filter(r=>selected.has(r.ref)).length;
    el('All').checked = n>0 && n===visible.length;
    el('All').indeterminate = n>0 && n<visible.length;
    el('All').disabled = !visible.length;
    el('Selected').textContent = t('Выбрано')+' '+selected.size;
    const a=el('Action').value, list=rows();
    const mixed=new Set(list.map(r=>r.type)).size>1;
    const mobile=list[0]?.type==='mobile';
    const period=el('Period').value;
    options('Period', mobile ? [30,90,360] : [30,60,90,180,360], n=>n+' '+t('дн.'));
    if (Array.from(el('Period').options).some(o=>o.value===period)) el('Period').value=period;
    for (const [id,mode] of [['Protocol','sync'],['Binding','bind'],['Period','renew'],['Comment','comment']])
      el(id).hidden = a!==mode;
    el('IP').hidden = a!=='bind' || el('Binding').value==='off';
    let invalid = list.length>1000 || (mixed && a!=='sync');
    let hint = '';
    if (a==='sync') {
      invalid ||= list.some(r=>!r.gateways[el('Protocol').value]);
      hint = state.saved ? t('Данные выбранных прокси попадут в связку ключей.') : t('Прокси будут доступны до выхода из XDrop.');
    } else if (a==='check') {
      invalid ||= list.length>10;
      hint=t('До 10 прокси одного типа. Проверка выполняется со стороны ProxyMania.');
    } else if (a==='renew') {
      invalid ||= !unlocked() || list.some(r=>!r.renew || r.plan!==list[0].plan);
      hint=t('Для продления выберите один тариф и одну страну.');
    } else if (a==='bind') {
      invalid ||= list.some(r=>!r.active || !r.binding || (r.binding==='order' && !r.order));
      hint=t('Привязка может затронуть весь заказ. Проверьте список перед подтверждением.');
    }
    el('Hint').textContent = list.length>1000 ? t('Выберите не более 1000 адресов за одну операцию.') : invalid ? t('Операция недоступна для выбранных прокси.')+' '+hint : hint;
    el('Run').disabled = !list.length || invalid;
    limits();
  }
  function render() {
    const filter=el('Filter').value, country=el('Country').value;
    const found=state.rows.filter(r=>(!country || country===(r.iso || r.country)) &&
      (filter==='all' || (filter==='soon' ? soon(r) : r.active===(filter==='active'))));
    if (selected.size) {
      const valid=new Set(found.map(r=>r.ref));
      for (const id of selected) if (!valid.has(id)) selected.delete(id);
    }
    visible=pages.slice(found);
    el('Rows').replaceChildren();
    for (const r of visible) {
      const item=node('label','','pmRow');
      const check=node('input','');
      check.type='checkbox';
      check.checked=selected.has(r.ref);
      check.onchange=()=>{ if (check.checked) selected.add(r.ref); else selected.delete(r.ref); selection(); };
      const main=node('div','');
      main.append(node('b',place(r)+' · '+planName(r.type)),node('small','#'+r.id+(r.comment ? ' · '+r.comment : '')));
      const endpoints=node('div','');
      if (r.gateways.socks5) endpoints.append(node('span','SOCKS5 · '+r.gateways.socks5));
      if (r.gateways.http) endpoints.append(node('small','HTTP · '+r.gateways.http));
      if (r.bound) endpoints.append(node('small','IP · '+(r.ip || '✓')));
      const expiry=node('div','');
      expiry.append(node('b',r.active ? (soon(r) ? t('Скоро истекает') : t('Активен')) : t('Истёк'), soon(r)||!r.active ? 'bad' : 'good'),
        node('small',r.expire.slice(0,16)+' UTC+3'));
      const test=node('div','');
      const c=r.check;
      if (c) {
        const failed = c.reason==='not supported' ? t('Не поддерживается') : t('Нет ответа');
        test.append(node('b', c.alive ? (c.ms ? c.ms+' '+t('мс') : t('Доступен')) : failed, c.alive?'good':'bad'),
          node('small',c.ip));
      } else test.append(node('small',t('Без проверки')));
      item.append(check,main,endpoints,expiry,test);
      el('Rows').append(item);
    }
    if (!visible.length) el('Rows').append(node('p',t('Нет совпадений.'),'pmEmpty'));
    selection();
  }
  function review({preview,balanceAt,rates,alternates}) {
    if (!box.open || !state?.connected) return;
    if (preview.balance != null) {
      Object.assign(state,{balance:preview.balance,balanceAt,rates,alternates});
      displayBalance();
      receipt();
    }
    const readOnly=!preview.token;
    pending=readOnly ? null : preview;
    el('Agree').parentElement.hidden=el('Execute').hidden=readOnly;
    const {action,args,body}=preview;
    const pay=['buy','renew'].includes(action);
    el('SavedKey').hidden=el('Account').hidden=true;
    el('Confirm').hidden=false;
    el('Agree').checked=false;
    el('Execute').disabled=true;
    limits();
    el('Execute').textContent=pay ? t('Подтвердить списание') : t('Подтвердить');
    el('Caption').textContent=({buy:t('Купить прокси'),renew:t('Продлить'),bind:t('Привязка IP'),comment:t('Комментарий')})[action];
    if (readOnly) el('Caption').textContent=t('Расчёт стоимости');
    const details=el('Details');
    details.replaceChildren();
    const add=(name,value)=>details.append(node('dt',name),node('dd',value));
    add(t('Тариф'),planName(args.type));
    if (body) add(t('Затронутые прокси'),body.proxy_ids.map(n=>'#'+n).join(', '));
    let warning='';
    if (pay) {
      const p=state.plans.find(r=>r.type===args.type && r.country===args.country);
      add(t('Страна'),place(p));
      if (args.city_id) add(t('Оператор и город'),p.cities.find(c=>c.id===args.city_id).name);
      add(t('Количество'),args.count);
      add(t('Срок в днях'),action==='renew' && args.type==='mobile' && args.period===360 ? 365 : args.period);
      if (action==='buy') add(t('Протокол'),args.protocol==='https' ? 'HTTP(S)' : 'SOCKS5');
      add(t('Баланс'),money(preview.balance));
      add(action==='renew' ? t('Оценка продления') : readOnly ? t('Стоимость заказа') : t('Разовое списание'),money(preview.total));
      if (readOnly) add(t('Не хватает на счёте'),money(preview.shortfall));
      else add(t('Ожидаемый остаток'),money(preview.left));
      const fx=amounts();
      if (fx.rate) {
        add(t('Справочный курс'),rateText(fx));
        details.lastElementChild.append(node('small',dateText(fx.rate)));
      }
      warning=action==='buy' ? t('Разовая покупка с баланса ProxyMania. Автопродления нет.') :
        t('Показана цена новой покупки. Итог продления может отличаться. Подтверждение разрешает разовое списание по тарифу провайдера.');
      if (readOnly) {
        warning=t('Это только расчёт. Для оплаты в XDrop не хватает средств на счёте ProxyMania. Карту можно использовать на сайте.');
        if (action==='renew') warning+=' '+t('Цена продления может отличаться.');
      }
      if (fx.rate && !readOnly) warning+=' '+t('Списание в рублях. Пересчёт приведён для ориентира.');
    } else if (action==='comment') add(t('Комментарий'),args.comment || t('Удалить'));
    else {
      add(t('Привязка IP'),body.ip || t('Снять привязку'));
      warning=t('Привязка разрешает доступ с указанного IP без пароля. После изменения заново добавьте обновлённые адреса в XDrop.');
    }
    el('Warning').textContent=warning;
    box.scrollTop=0;
    el('Back').focus();
  }
  task('Open',async()=>{
    el('SavedKey').hidden=el('Login').hidden=el('Confirm').hidden=el('Account').hidden=el('Disconnect').hidden=true;
    box.showModal();
    config.currency=(await api('ping')).currency;
    if (box.open) show(await call('open'));
  });
  el('Key').onkeydown=e=>{
    if (e.key==='Enter' && !e.isComposing && el('Key').value.trim()) {
      e.preventDefault();
      el('Connect').click();
    }
  };
  task('Connect',async()=>{
    const key=el('Key').value.trim();
    el('Key').value='';
    const out=await call('connect',{key,remember:el('Remember').checked});
    show(out);
    if (out.keyWarning) throw Error(t(out.keyWarning));
  });
  task('Resume',async()=>show(await call('resume',{keyRevision:state.keyRevision})));
  task('Forget',async()=>{
    if (confirm(t('Удалить ключ ProxyMania из системной связки и отключить кабинет? Добавленные прокси останутся в XDrop.')))
      show(await call('forget',{keyRevision:state.keyRevision,confirm:true}));
  });
  task('Unlink',async()=>{
    if (!confirm(t('Отключить кабинет и удалить только привязку? Ключ может остаться в связке. Удалите запись XDrop ProxyMania вручную.'))) return;
    show(await call('unlink',{keyRevision:state.keyRevision,confirm:true}));
    return t('Запись могла остаться в связке. Проверьте XDrop ProxyMania в менеджере паролей.');
  });
  task('Disconnect',async()=>show(await call('disconnect')));
  task('Refresh',async()=>show(await call('refresh')));
  task('Read',async()=>{
    const result=await call('balance');
    if (!box.open || !state?.connected) return;
    Object.assign(state,result);
    limitStart=performance.now();
    displayBalance(true);
    limits();
    return t('Баланс обновлён.');
  });
  // Editing or restoring display rates never sends credentials, reads the balance
  // or rebuilds the list. Only an explicit press of Fetch may contact the bank.
  async function changeDisplay(control, action, loading='') {
    if (busy || !state?.connected || !box.open) return;
    const session=state;
    busy=true;
    box.setAttribute('aria-busy','true');
    el('Account').inert=true;
    el('SavedKey').inert=true;
    el('Disconnect').disabled=true;
    message(loading,false,'progress');
    try {
      await action();
      if (state!==session || !box.open) return;
      displayBalance();
      receipt();
      message();
    } catch (e) {
      if (state!==session || !box.open) return;
      if (control==='Currency') {
        try { config.currency=(await api('ping')).currency; } catch {}
        if (state!==session || !box.open) return;
        displayBalance();
        receipt();
      }
      message(e.message,true);
    } finally {
      el('Account').inert=el('SavedKey').inert=el('Disconnect').disabled=false;
      box.removeAttribute('aria-busy');
      busy=false;
      if (box.open && state===session) {
        const focus=el(control);
        (focus.getClientRects().length ? focus : el('Currency')).focus({preventScroll:true});
      }
    }
  }
  el('Currency').onchange=()=>changeDisplay('Currency',async()=>{
    const result=await api('set_currency',{currency:el('Currency').value,previousCurrency:config.currency});
    config.currency=result.currency;
  });
  function changeRate(control,source,value) {
    const {currency}=amounts();
    const session=state;
    return changeDisplay(control,async()=>{
      const result=await call('rate',{currency,source,value,confirm:true});
      Object.assign(session,result);
    },source==='cbr' ? t('Запрос курса к Банку России…') : '');
  }
  for (const [id,source] of [['Bank','cbr'],['Manual','manual']]) {
    el(id).onclick=()=>{
      const fx=amounts();
      if (state.alternates?.[fx.currency]?.source===source) {
        changeRate(id,'saved',source);
      } else {
        message();
        editor(source);
        if (source==='manual') el('Rate').focus();
      }
    };
  }
  function validRate() {
    const raw=el('Rate').value.trim().replace(',','.');
    return /^[0-9]{1,5}(\.[0-9]{1,6})?$/.test(raw) && Number(raw)>=.1 && Number(raw)<=10000;
  }
  el('Rate').oninput=()=>{
    if (validRate()) fieldProblem(el('Rate'),'#pmRateError');
  };
  el('SetRate').onclick=()=>{
    if (!validRate()) {
      fieldProblem(el('Rate'),'#pmRateError',t('Введите курс от 0,1 до 10 000 ₽ с точностью до шести знаков.'));
      el('Rate').focus();
      return;
    }
    fieldProblem(el('Rate'),'#pmRateError');
    changeRate('Rate','manual',el('Rate').value.trim());
  };
  el('Fetch').onclick=()=>changeRate('Fetch','cbr');
  el('ClearRate').onclick=()=>{
    if (confirm(el('ClearRate').title+'?')) changeRate('Currency','clear');
  };
  el('Rate').onkeydown=e=>{
    if (e.key==='Enter' && !e.isComposing) {
      e.preventDefault();
      el('SetRate').click();
    }
  };
  task('Lookup',async()=>show(await call('lookup',{request:state.order.request})));
  task('Ack',async()=>{
    if (confirm(t('Вы сверили результат в кабинете ProxyMania? Разблокировать новые оплаты?')))
      show(await call('acknowledge',{request:state.order.request,confirm:true}));
  });
  task('Quote',async()=>{
    const data={action:'buy',plan:el('Place').value,count:Number(el('Count').value),
      period:Number(el('Days').value),protocol:el('BuyProto').value,city:Number(el('City').value)};
    if (!el('Count').checkValidity()) throw Error(t('Проверьте параметры операции.'));
    review(await call('prepare',{...data,estimateIfShort:true}));
  });
  task('Run',async()=>{
    const ids=[...selected], action=el('Action').value;
    if (action==='sync') {
      const protocol=el('Protocol').value;
      if (!confirm(t('Добавить или обновить выбранные адреса в XDrop?')+' '+ids.length+' · '+protocol.toUpperCase())) return;
      const out=await call('sync',{ids,protocol,confirm:true,poolRevision:state.poolRevision});
      $('#px').dispatchEvent(new Event('provider-sync'));
      selected.clear();
      show(out);
      return out.cleanupWarning ? t('Предыдущая запись могла остаться в связке ключей. Удалите её вручную.') :
        t('Синхронизировано')+' '+out.synced;
    }
    if (action==='check') {
      const result=await call('check',{ids,delta:true});
      if (!box.open || state?.revision !== result.revision) return;
      for (const r of rows()) r.check=result.updates[r.ref] || null;
      state.checks=result.checks;
      state.wait=result.wait;
      limitStart=performance.now();
      render();
      return t('Проверка завершена.');
    }
    const data={action,ids,period:Number(el('Period').value),comment:el('Comment').value,
      ip:el('Binding').value==='off' ? '' : el('IP').value.trim()};
    if (action==='bind' && el('Binding').value==='on' && !data.ip) throw Error(t('Проверьте параметры операции.'));
    review(await call('prepare',{...data,estimateIfShort:true}));
  });
  el('Agree').onchange=()=>{ el('Execute').disabled=!el('Agree').checked; limits(); };
  el('Back').onclick=()=>{
    pending=null;
    el('Confirm').hidden=true;
    el('Account').hidden=false;
    el('SavedKey').hidden=!state.keySaved;
    tab(shopping);
  };
  task('Execute',async()=>{
    if (!pending || !el('Agree').checked) return;
    const token=pending.token;
    pending=null;
    el('Execute').disabled=true;
    limits();
    const out=await call('execute',{token,confirm:true});
    selected.clear();
    show(out);
    if (out.submitted) return t('Заказ отправлен. Обновите баланс и список прокси.');
    return t('Изменения сохранены.');
  });
  el('Mine').onclick=()=>tab(false);
  el('Shop').onclick=()=>tab(true);
  el('Plan').onchange=places;
  el('Place').onchange=offer;
  el('City').onchange=stock;
  for (const name of ['Country','Filter']) el(name).onchange=()=>{pages.reset();selected.clear();render();};
  for (const name of ['Action','Protocol','Binding']) el(name).onchange=selection;
  el('All').onchange=()=>{
    for (const r of visible) el('All').checked ? selected.add(r.ref) : selected.delete(r.ref);
    render();
  };
  function clearFields() {
    fieldProblem(el('Rate'),'#pmRateError');
    el('Rate').defaultValue='';
    for (const name of ['Key','IP','Comment','Rate']) el(name).value='';
    for (const name of ['Rows','Receipt','Details','Balance','Original','AsOf','FxSummary','FxDate','Soon','Active','Country','Place','City','Stock','Selected','Wait']) el(name).replaceChildren();
    clearInterval(clock);
    el('Wait').hidden=true;
    for (const b of box.querySelectorAll('[data-wait]')) b.removeAttribute('data-wait');
    pages.reset();
    el('Pager').hidden=true;
    visible=[];
    selected.clear();
    pending=null;
  }
  box.addEventListener('close',()=>{
    if (box.open) return;
    clearFields();
    state=null;
    if ($('#px').open && document.activeElement===document.body) el('Open').focus({preventScroll:true});
  });
})();
