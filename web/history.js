'use strict';

let historyRequest = 0, cursor = 0, pendingSearch;
function historyRow(row) {
  const box = document.createElement('div'), symbol = document.createElement('div');
  box.className = 'record';
  symbol.className = 'symbol';
  symbol.append(svgIcon('mediaFile'));
  const info = document.createElement('div'), name = document.createElement('strong');
  info.className = 'info';
  name.textContent = row.name;
  const note = document.createElement('small');
  const date = new Date(row.stamp*1000).toLocaleString(lang,{dateStyle:'medium',timeStyle:'short'});
  note.textContent = '@' + row.author + ' · ' + bytes(row.size) + ' · ' + date;
  const path = document.createElement('small');
  path.textContent = row.folder;
  info.append(name,note,path);
  const actions = document.createElement('div');
  actions.className = 'actions';
  const open = actionButton(document.createElement('button'), t('Открыть папку'), 'folder');
  open.onclick = async () => {
    problem('#historyError');
    try { await api('folder',{entry:row.id}); } catch(e) { problem('#historyError',e.message); }
  };
  const link = actionButton(document.createElement('a'), t('Открыть в X'),'external');
  link.href = 'https://x.com/i/status/' + encodeURIComponent(row.post);
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  actions.append(open,link);
  box.append(symbol,info,actions);
  return box;
}
async function historyPage(more = false) {
  const seq = ++historyRequest, query = $('#historyQuery').value.trim();
  const list = $('#entries');
  problem('#historyError');
  $('#retryHistory').hidden=true;
  $('#moreHistory').disabled = true;
  list.setAttribute('aria-busy','true');
  $('#exportCsv').disabled = $('#clearHistory').disabled = true;
  try {
    const result = await api('history',{query,before:more ? cursor : 0});
    if (seq !== historyRequest) return;
    if (!more) {
      cursor = 0;
      list.replaceChildren();
      list.scrollTop = 0;
    }
    const start=list.childElementCount;
    for (const row of result.items) {
      list.append(historyRow(row));
      cursor = row.id;
    }
    if (!list.childElementCount) {
      const empty = document.createElement('p');
      empty.textContent = query ? t('Ничего не найдено') : config.history ?
        t('Здесь появятся новые скачанные файлы.') : t('Включите историю в настройках, чтобы видеть здесь новые загрузки.');
      list.append(empty);
      if (query) {
        const clear=document.createElement('button');
        clear.className='plain';
        clear.textContent=t('Сбросить фильтры');
        clear.onclick=()=>{ $('#historyQuery').value=''; $('#historyQuery').focus(); historyPage(); };
        empty.append(document.createElement('br'),clear);
      }
    }
    $('#exportCsv').disabled = !cursor;
    $('#clearHistory').disabled = !cursor && !query;
    $('#moreHistory').hidden = !result.more;
    if (more && result.items.length) {
      const first=list.children[start];
      first.tabIndex=-1;
      first.focus({preventScroll:true});
      first.scrollIntoView({block:'nearest'});
    }
  } catch(e) {
    if (seq !== historyRequest) return;
    problem('#historyError',e.message);
    $('#moreHistory').hidden = true;
    $('#retryHistory').hidden=false;
    $('#retryHistory').onclick=()=>historyPage(more);
  } finally {
    if (seq===historyRequest) {
      list.removeAttribute('aria-busy');
      $('#moreHistory').disabled=false;
    }
  }
}
$('#historyBtn').onclick = () => {
  $('#historyMode').textContent = (config.history ? t('Запись включена') : t('Запись выключена')) +
    ' · ' + (config.days ? t('30 дней') : t('До очистки'));
  $('#historyQuery').value = '';
  journal.showModal();
  $('#historyQuery').focus();
  historyPage();
};
$('#historyQuery').oninput = e => {
  clearTimeout(pendingSearch);
  ++historyRequest;
  $('#moreHistory').hidden = true;
  $('#retryHistory').hidden = true;
  if (!e.isComposing) pendingSearch = setTimeout(()=>historyPage(),180);
};
$('#historyQuery').oncompositionend = $('#historyQuery').oninput;
journal.onclose = () => {
  clearTimeout(pendingSearch);
  ++historyRequest;
  $('#entries').replaceChildren();
  $('#historyQuery').value = '';
};
$('#configureHistory').onclick = () => { journal.close(); openSettings(); };
$('#moreHistory').onclick = () => historyPage(true);
$('#exportCsv').onclick = async () => {
  const button = $('#exportCsv');
  button.disabled = true;
  try {
    const data = await api('export_history',{query:$('#historyQuery').value.trim()});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob(['\uFEFF',data.csv],{type:'text/csv;charset=utf-8'}));
    a.download = 'XDrop-history.csv';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
    feedback.show($('#historyMessage'),t('CSV готов.'),'success','export');
  } catch(e) { problem('#historyError',e.message); }
  finally { button.disabled = false; }
};
$('#clearHistory').onclick = () => $('#confirmDialog').showModal();
$('#cancelClear').onclick = () => $('#confirmDialog').close();
$('#confirmClear').onclick = async () => {
  $('#confirmClear').disabled = true;
  try {
    await api('clear_history',{confirm:true});
    $('#historyQuery').value = '';
    await historyPage();
    feedback.show($('#historyMessage'),t('История очищена.'),'success','clear');
  } catch(e) { problem('#historyError',e.message); }
  finally { $('#confirmDialog').close(); $('#confirmClear').disabled = false; }
};
