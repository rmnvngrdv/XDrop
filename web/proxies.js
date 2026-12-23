'use strict';

(() => {
  const box = $('#px'), el = name => $('#px' + name);
  const regions = 'AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW'.split(' ');
  const protocols = {socks5:'SOCKS5', http:'HTTP CONNECT', https:'HTTPS (TLS)', vless:'VLESS · Xray'};
  const networks = {'':'—', shared:'Shared', datacenter:'Datacenter', '4G':'4G', '5G':'5G'};
  const selected = new Set(), pages = pager('px',render);
  let state, pending, visible = [], sampleCursor = 0, exportIds = [];
  const call = (op, extra = {}) => api('proxies', {op, revision:state?.revision, ...extra});
  function message(text = '', error = false, kind='success') {
    feedback.show(el('Msg'),text,error ? 'error' : kind,'proxy');
  }
  function task(button, action) {
    button.onclick = async () => {
      // The modal makes its opener inert. Leave it focusable for close.
      if (button!==el('Btn')) button.disabled = true;
      message();
      try { await action(); }
      catch (e) { message(e.message, true); }
      finally {
        button.disabled = false;
        if (document.activeElement===document.body && button.isConnected && button.getClientRects().length) {
          button.focus({preventScroll:true});
        }
      }
    };
  }
  function node(tag, value = '', className = '') {
    const n = document.createElement(tag);
    n.className = className;
    n.textContent = value;
    return n;
  }
  function action(symbol, label, fn) {
    const b = node('button', '', 'plain icon');
    b.title = label;
    b.setAttribute('aria-label', label);
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    const use = document.createElementNS(svg.namespaceURI, 'use');
    use.setAttribute('href', '#px' + symbol);
    svg.append(use);
    b.append(svg);
    task(b, fn);
    return b;
  }
  function options(name, entries) {
    for (const [value, text] of Object.entries(entries)) el(name).add(new Option(text, value));
  }
  for (const name of ['Protocol', 'Proto']) options(name, protocols);
  options('Network', Object.fromEntries(Object.entries(networks).slice(1)));
  options('Net', networks);
  const flag = code => code ? [...code].map(c => String.fromCodePoint(c.charCodeAt(0)+127397)).join('') + ' ' + code : '—';
  const address = r => r.address + ':' + r.port;
  function countries(name, codes, all) {
    const select = el(name), value = select.value;
    const names = Intl.DisplayNames && new Intl.DisplayNames([lang], {type:'region'});
    const label = c => names ? names.of(c) : c;
    select.replaceChildren(new Option(all ? t('Все страны') : t('Не указана'), ''));
    if (name === 'Country' && codes.includes('')) select.add(new Option(t('Не указана'), '?'));
    for (const code of codes.filter(Boolean).sort((a,b) => label(a).localeCompare(label(b),lang)))
      select.add(new Option(flag(code)+' · '+label(code),code));
    select.value = value;
    if (select.selectedIndex === -1) select.selectedIndex = 0;
  }
  function mode() {
    if (el('Mode').value === 'fixed' && !el('Fixed').options.length) {
      el('Fixed').replaceChildren(...state.rows.map(r => new Option(
        flag(r.country)+' · '+address(r)+' · '+protocols[r.protocol], r.id)));
      if (state.fixed) el('Fixed').value = state.fixed;
    }
    el('FixedWrap').hidden = el('Mode').value !== 'fixed';
    el('RegionWrap').hidden = el('Mode').value !== 'round';
    el('Pace').hidden = el('Mode').value !== 'direct';
  }
  el('Mode').onchange = mode;
  function load(data) {
    state = data;
    selected.clear();
    el('Count').textContent = state.rows.length;
    const codes = [...new Set(state.rows.map(r => r.country))];
    for (const name of ['Region','Country']) countries(name,codes,true);
    el('Fixed').replaceChildren();
    el('Mode').value = state.mode;
    if (state.region && !codes.includes(state.region))
      el('Region').add(new Option(flag(state.region),state.region));
    el('Region').value = state.region;
    el('Remember').disabled = !state.keyring || state.locked;
    el('Remember').checked = state.remember;
    el('Storage').textContent = !state.keyring ? t('Только до выхода. Для сохранения установите libsecret-tools.') :
      state.remember ? t('Список хранится в связке ключей.') : t('Список будет удалён при выходе из XDrop.');
    el('Deps').textContent = !state.curl ? t('Для подключения через прокси установите curl.') :
      !state.xray && state.rows.some(r => r.protocol === 'vless') ? t('Для VLESS установите Xray-core и проверьте профиль TLS.') : '';
    el('Unlock').hidden = el('Reset').hidden = !state.locked;
    el('Import').hidden = el('Policy').hidden = state.locked;
    if (state.locked) message(t('Связка ключей недоступна. Разблокируйте её или используйте хранение до выхода.'),true);
    routeBadge(state);
    mode();
    render();
  }
  const status = r => r.cooldown ? 'error' : !r.last ? 'unknown' : r.last[1] ? 'ok' : 'error';
  function selection() {
    const count = visible.filter(r => selected.has(r.id)).length;
    el('All').checked = count > 0 && count === visible.length;
    el('All').indeterminate = count > 0 && count !== visible.length;
    el('All').disabled = !visible.length;
    el('Delete').hidden = !selected.size;
    el('Export').disabled = !state.rows.length;
    el('Sel').textContent = selected.size || '';
  }
  async function check(id, quiet=false) {
    if (!quiet) message(t('Проверяю соединение…'),false,'progress');
    const next = await call('check',{id,delta:true});
    if (state.revision !== next.revision) return;
    const r = state.rows.find(v => v.id === id);
    if (!r) return;
    const old = status(r);
    Object.assign(r,next.row);
    if (!box.open || el('List').hidden) return;
    const index = visible.indexOf(r);
    if (el('Status').value && old !== status(r)) render();
    else if (index >= 0) {
      const current = el('Rows').children[index];
      current.querySelector('.pxInfo').replaceWith(checkInfo(r));
    }
    if (!quiet) message(next.message ? t(next.message) : t('Проверка завершена.'), !!next.message);
  }
  function checkInfo(r) {
    const info = node('div','','pxInfo '+status(r));
    info.append(node('b',status(r) === 'error' ? t('Ошибка') : !r.last ? t('Без проверки') : r.last[2]+' '+t('мс')));
    if (r.last) {
      const date = new Date(r.last[0]*1000).toLocaleString(lang);
      info.title = date;
      info.append(node('small',t('24 ч')+' '+r.day.join('/')+' · '+t('7 д')+' '+r.week.join('/')));
      info.append(node('small', date));
    }
    return info;
  }
  function row(r) {
    const item = node('div','','pxGrid pxRow'), checkBox = node('input');
    checkBox.type = 'checkbox';
    checkBox.checked = selected.has(r.id);
    checkBox.setAttribute('aria-label',address(r));
    checkBox.onchange = () => {
      if (checkBox.checked) selected.add(r.id); else selected.delete(r.id);
      selection();
    };
    const host = node('div',r.address,'pxHost');
    host.append(node('small',String(r.port)+(r.network ? ' · '+networks[r.network] : '')));
    const masked = r.auth ? '••••••' : '—';
    const pw = node('span',masked,'pxMasked');
    const info = checkInfo(r);
    const actions = node('div','','pxTools');
    actions.append(action('Test',t('Проверить соединение'),() => check(r.id)));
    if (r.auth) {
      const reveal = action('Eye',t('Показать пароль на 10 секунд'),async () => {
        if (pw.textContent !== masked) { hide(pw); return; }
        const {value} = await call('reveal',{id:r.id});
        if (!box.open || $('#pm').open || el('List').hidden || !pw.isConnected || document.hidden) return;
        pw.textContent = value;
        revealed.set(pw,setTimeout(()=>hide(pw),10000));
      });
      actions.append(reveal);
    }
    actions.append(action('Copy',t('Копировать строку с паролем'),async () => {
      const {value} = await call('copy',{id:r.id});
      if (!box.open || el('List').hidden || !item.isConnected || document.hidden) return;
      try { await navigator.clipboard.writeText(value); }
      catch { throw new Error(t('Нет доступа к буферу обмена.')); }
      message(t('Строка скопирована. Учитывайте историю буфера обмена.'),false,'info');
    }));
    item.append(checkBox,node('span',flag(r.country),'pxFlag'),host,node('span',protocols[r.protocol],'pxProto'),pw,info,actions);
    return item;
  }
  const revealed=new Map();
  function hide(pw) {
    clearTimeout(revealed.get(pw));
    pw.textContent='••••••';
    revealed.delete(pw);
  }
  function maskPasswords() { revealed.forEach((_,pw)=>hide(pw)); }
  document.addEventListener('visibilitychange',()=>{ if (document.hidden) maskPasswords(); });
  el('List').querySelector('#pmOpen').addEventListener('click',maskPasswords);
  function render() {
    maskPasswords();
    const rows = state.rows.filter(r => (!el('Country').value || el('Country').value === (r.country || '?')) &&
      (!el('Protocol').value || el('Protocol').value === r.protocol) &&
      (!el('Status').value || el('Status').value === status(r)) &&
      (!el('Network').value || el('Network').value === r.network));
    if (selected.size && el('Status').value) {
      const matches=new Set(rows.map(r=>r.id));
      for (const id of selected) if (!matches.has(id)) selected.delete(id);
    }
    visible=pages.slice(rows);
    el('Rows').replaceChildren(...visible.map(row));
    if (!rows.length) el('Rows').append(node('p',state.rows.length ? t('Нет совпадений.') : t('Добавьте прокси из TXT или CSV. Пока используется выбранный режим подключения.'),'pxEmpty'));
    selection();
  }
  for (const name of ['Country','Protocol','Status','Network']) el(name).onchange = () => {
    selected.clear(); pages.reset(); render();
  };
  el('All').onchange = () => {
    for (const r of visible) el('All').checked ? selected.add(r.id) : selected.delete(r.id);
    render();
  };
  function clearDraft() {
    pending = null;
    fieldProblem(el('Text'),'#pxTextError');
    el('Sample').replaceChildren();
    el('Commit').disabled = true;
  }
  function editor(kind) {
    if (kind) maskPasswords();
    clearDraft();
    message();
    el('Text').value = el('Upload').value = '';
    el('List').hidden = !!kind;
    el('Editor').hidden = !kind;
    el('In').hidden = kind !== 'import';
    el('Out').hidden = kind !== 'export';
    el('Title').textContent = kind === 'import' ? t('Импорт') : kind === 'export' ? t('Экспорт') : t('Прокси');
    if (!kind && state) el('Count').textContent = state.rows.length;
    if (kind) {
      el('File').value = kind === 'export' ? 'csv' : 'txt';
      el('Format').value = 'standard';
      el('Method').value = 'merge';
      el('Back').focus();
    }
    format();
  }
  function format() {
    const csv = el('File').value === 'csv';
    el('Csv').hidden = !csv;
    el('FormatBox').hidden = csv;
    el('Template').hidden = csv || el('Format').value !== 'custom';
    el('Omit').hidden = csv || !(el('Format').value === 'plain' ||
      (el('Format').value === 'custom' && !el('Custom').value.includes('{login}')));
  }
  el('Editor').oninput = () => { message(); clearDraft(); format(); };
  el('Back').onclick = () => { editor(''); el('Import').focus(); };
  el('Import').onclick = () => { countries('Area',regions,false); editor('import'); };
  el('Export').onclick = () => {
    exportIds = selected.size ? [...selected] : state.rows.map(r => r.id);
    editor('export');
    el('Count').textContent = exportIds.length;
  };
  el('Pick').onclick = () => el('Upload').click();
  el('Upload').onchange = async e => {
    const file = e.target.files[0];
    if (!file) return;
    el('Text').value = '';
    try {
      if (!/\.(txt|csv)$/i.test(file.name) || file.size > 1048576) throw Error();
      const text = new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
      if (e.target.files[0] !== file || !box.open) return;
      el('File').value = file.name.toLowerCase().endsWith('.csv') ? 'csv' : 'txt';
      el('Text').value = text;
      format();
      message();
    } catch { message(t('Выберите TXT или CSV в UTF-8 до 1 МиБ.'),true); }
  };
  function output() {
    return {file:el('File').value, format:el('Format').value, custom:el('Custom').value};
  }
  task(el('Preview'),async () => {
    clearDraft();
    if (!el('Text').value.trim()) {
      fieldProblem(el('Text'),'#pxTextError',t('Вставьте список прокси или выберите файл.'));
      el('Text').focus();
      return;
    }
    const draft = {...output(), text:el('Text').value, country:el('Area').value, protocol:el('Proto').value,
      network:el('Net').value, method:el('Method').value, remember:el('Remember').checked};
    pending = draft;
    const result = await call('preview',draft);
    if (pending !== draft) return;
    pending.revision = result.revision;
    const sample = el('Sample');
    sample.append(node('b',t('Верных строк')+' '+result.valid+' · '+t('Дубли')+' '+result.duplicates.length+' · '+t('Всего после импорта')+' '+result.total));
    if (result.errors.length) {
      fieldProblem(el('Text'),'#pxTextError',t('Ошибка в строках')+' '+result.errors.slice(0,20).join(', '));
      el('Text').focus();
    }
    if (result.duplicates.length) sample.append(node('div',t('Дубли')+' · '+result.duplicates.slice(0,20).join(', ')));
    for (const r of result.sample) sample.append(node('div',[r.line,flag(r.country),address(r),protocols[r.protocol],r.auth ? '••••••' : '—'].join('   ')));
    el('Commit').disabled = !result.valid || !!result.errors.length;
    if (!result.errors.length) sample.scrollIntoView({block:'nearest'});
  });
  async function update(op, fields) {
    const scroll=el('List').hidden ? 0 : box.scrollTop;
    const data = await call(op,fields);
    if (!box.open) { routeBadge(data); return; }
    editor('');
    load(data);
    box.scrollTop=scroll;
    if (op==='import') el('Import').focus({preventScroll:true});
    if (post && !running && !looking) reset();
    if (data.cleanupWarning) message(t('Предыдущая запись могла остаться в связке ключей. Удалите её вручную.'),true);
    else message(t('Изменения сохранены.'));
  }
  el('Commit').onclick = async () => {
    if (!pending || (pending.method === 'replace' && !confirm(t('Заменить все прокси выбранной страны?')))) return;
    el('Commit').disabled = true;
    try { await update('import',{...pending,confirm:true}); }
    catch (e) { message(e.message,true); el('Commit').disabled = !pending; }
  };
  task(el('Download'),async () => {
    if (!confirm(t('Сохранить открытые пароли и профили в файл?'))) return;
    const {value} = await call('export',{...output(),ids:exportIds,confirm:true,omit:!el('Omit').hidden});
    if (!box.open || el('Out').hidden) return;
    const link = node('a');
    link.download = 'xdrop-proxies.'+el('File').value;
    link.href = URL.createObjectURL(new Blob([value],{type:'text/plain;charset=utf-8'}));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href),30000);
    editor('');
    el('Count').textContent = state.rows.length;
  });
  task(el('Delete'),async () => {
    if (confirm(t('Удалить выбранные прокси?'))) await update('delete',{ids:[...selected],confirm:true});
  });
  task(el('Set'),async () => {
    if (state.mode !== 'direct' && el('Mode').value === 'direct' && !confirm(t('Перейти на прямое подключение?'))) return;
    await update('set',{mode:el('Mode').value, fixed:el('Fixed').value,
      region:el('Region').value, remember:el('Remember').checked});
  });
  task(el('Unlock'),() => update('unlock',{}));
  task(el('Reset'),async () => {
    if (confirm(t('Сбросить список и перейти на прямое подключение?'))) await update('reset',{confirm:true});
  });
  let openRequest=0;
  task(el('Btn'), async () => {
    const request=++openRequest;
    editor('');
    box.showModal();

    el('Count').textContent = '…';
    el('List').hidden = true;
    const data = await call('list');
    if (request!==openRequest || !box.open) return;
    load(data);
    el('List').hidden = false;
    box.scrollTop=savedScroll;
  });
  box.addEventListener('provider-sync', async () => {
    try {
      const data=await call('list');
      if (box.open) load(data);
      if (post && !running && !looking) reset();
    } catch (e) { message(e.message, true); }
  });
  let savedScroll=0;
  box.addEventListener('scroll',()=>{
    if (box.open && !el('List').hidden) savedScroll=box.scrollTop;
  });
  box.addEventListener('close', () => {
    if (box.open) return;
    ++openRequest;
    maskPasswords();
    clearDraft();
    el('Text').value = el('Upload').value = '';
    el('Rows').replaceChildren();
    el('Fixed').replaceChildren();
    visible=[];
    selected.clear();
    exportIds=[];
    message();
    if (document.activeElement===document.body) el('Btn').focus({preventScroll:true});
  });
  setInterval(async () => {
    if (stopped || quitting || !el('Auto').checked || !state?.rows.length) return;
    const r = state.rows[sampleCursor++ % state.rows.length];
    try {
      await check(r.id,true);
    } catch { /* No automatic retries. */ }
  }, 900000);
})();
