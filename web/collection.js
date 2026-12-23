'use strict';

// Only reviewed, bounded metadata batches go to the local JSON API.
(() => {
  const box = $('#collectionDialog'), choose = $('#collectionInput');
  const accept = $('#collectionConfirm'), cancel = $('#collectionCancel');
  const message = $('#collectionStatus'), meter = $('#collectionMeter');
  const dismiss = box.querySelector('.dismiss');
  const send = (op,fields) => api('collection',{op,...fields});
  let current = null;

  function progress(label, value, total) {
    message.textContent = label;
    meter.hidden = false;
    accept.hidden = true;
    if (total) {
      meter.max = total;
      meter.value = value;
    } else meter.removeAttribute('value');
  }
  function finish(state, text, error='') {
    state.saving = false;
    state.finished = true;
    state.session = '';
    message.textContent = text;
    meter.hidden = accept.hidden = true;
    cancel.disabled = dismiss.disabled = false;
    cancel.textContent = t('Закрыть');
    problem('#collectionError', error);
    cancel.focus();
  }
  function fail(state, e) {
    if (state !== current) return;
    if (state.session) send('cancel',{session:state.session}).catch(()=>{});
    finish(state,'',e.message);
  }
  function release(keepalive=false) {
    const state = current;
    current = null;
    choose.value = '';
    if (state?.session && !state.saving) {
      api('collection',{op:'cancel',session:state.session},keepalive).catch(()=>{});
    }
  }
  function open(mode) {
    // A previous close event can still be queued when the dialog reopens.
    release();
    const exporting = mode === 'export';
    current = {mode,view:galleryView,revision:galleryRevision,session:''};
    $('#collectionTitle').textContent = exporting ? t('Экспорт коллекции') : t('Импорт коллекции');
    $('#exportHint').hidden = !exporting;
    $('#exportTotal').textContent = exporting ? fileCount(currentPage.available) : '';
    $('#importHint').hidden = exporting;
    $('#collectionPrivacy').hidden = !exporting;
    $('#collectionMerge').hidden = $('#collectionStats').hidden = meter.hidden = true;
    message.textContent = '';
    problem('#collectionError');
    cancel.textContent = t('Отмена');
    accept.textContent = exporting ? t('Сохранить JSON') : t('Выбрать JSON');
    accept.hidden = cancel.disabled = dismiss.disabled = false;
    choose.value = '';
    box.showModal();
    accept.focus();
  }
  async function download(state) {
    progress(t('Готовлю коллекцию…'));
    let offset = 0, total;
    const parts = [];
    do {
      const {items,...header} = await send('export',{view:state.view,revision:state.revision,offset});
      if (current !== state || !box.open) return;
      if (!offset) {
        total = header.total;
        parts.push(JSON.stringify(header).slice(0,-1)+',"items":[');
      }
      if (!items.length || header.total !== total) throw new Error(t('Обновите галерею и попробуйте ещё раз.'));
      if (offset) parts.push(',');
      parts.push(JSON.stringify(items).slice(1,-1));
      offset += items.length;
      progress(t('Готовлю коллекцию…'),offset,total);
    } while (offset < total);
    parts.push(']}\n');
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob(parts,{type:'application/json'}));
    link.download = 'xdrop-collection.json';
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
    finish(state,t('JSON готов.')+' '+fileCount(total));
  }
  async function results(state, data) {
    while (state === current) {
      if (data.phase === 'cancelled') {
        finish(state,t('Импорт отменён.'));
        return;
      }
      if (data.phase === 'preview' || data.phase === 'done') {
        const {matched,missing,ambiguous,conflicts,changes} = data.report;
        const done = data.phase === 'done';
        for (const [key,value] of Object.entries({Matched:matched,Missing:missing,
              Ambiguous:ambiguous,Conflicts:conflicts,Changes:changes})) {
          $('#col'+key).textContent = value;
        }
        meter.hidden = true;
        $('#collectionStats').hidden = false;
        $('#importHint').hidden = true;
        $('#collectionMerge').hidden = done || !matched;
        if (done) {
          finish(state,t('Коллекция импортирована.'));
          if (libraryDialog.open) scanGallery(true);
        } else {
          state.preview = true;
          message.textContent = matched ? t('Проверьте результаты перед импортом.') : t('Совпадений нет.');
          accept.textContent = t('Импортировать коллекцию');
          accept.hidden = !matched;
          cancel.focus();
        }
        return;
      }
      if (data.phase === 'checking') {
        progress(t('Проверяю файлы…')+' '+data.processed);
      } else {
        progress(t('Сохраняю коллекцию…'),data.processed,data.report.matched);
        if (data.phase === 'committing') cancel.disabled = true;
      }
      await new Promise(resolve=>setTimeout(resolve,150));
      if (state !== current) return;
      data = await send('status',{session:state.session});
    }
  }
  function validRecord(item) {
    // Limit the data sent to loopback even before server validation.
    return item && Object.keys(item).sort().join() === 'favorite,pathId,sha256,size,tags' &&
      typeof item.favorite === 'boolean' && Number.isSafeInteger(item.size) && item.size >= 0 &&
      typeof item.pathId === 'string' && /^[a-f0-9]{64}$/.test(item.pathId) &&
      typeof item.sha256 === 'string' && /^[a-f0-9]{64}$/.test(item.sha256) &&
      Array.isArray(item.tags) && item.tags.length <= 12 &&
      item.tags.every(tag=>typeof tag === 'string' && tag.length <= 80 && Array.from(tag).length <= 40);
  }
  async function upload(state, file) {
    progress(t('Проверяю JSON…'));
    let manifest;
    try {
      if (!file.size || file.size > 256*1024*1024) throw new Error();
      const bytes = await file.arrayBuffer();
      manifest = JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
      if (!manifest || Object.keys(manifest).sort().join() !== 'format,items,salt,total,version' ||
          manifest.format !== 'xdrop-collection' || manifest.version !== 1 ||
          typeof manifest.salt !== 'string' || !/^[a-f0-9]{32}$/.test(manifest.salt) ||
          !Array.isArray(manifest.items) || manifest.items.length !== manifest.total ||
          !manifest.total || manifest.total > 100000) throw new Error();
    } catch {
      throw new Error(t('Проверьте формат и версию файла коллекции.'));
    }
    if (state !== current) return;
    const {items,...header} = manifest;
    const start = await send('begin',{...header,view:state.view});
    if (state !== current) {
      await send('cancel',{session:start.session});
      return;
    }
    const session = state.session = start.session;
    for (let offset=0;offset<items.length;offset+=256) {
      const part = items.slice(offset,offset+256);
      if (!part.every(validRecord)) throw new Error(t('Проверьте формат и версию файла коллекции.'));
      await send('append',{session,offset,items:part});
      if (state !== current) return;
      progress(t('Проверяю JSON…'), offset+part.length,items.length);
    }
    await results(state,await send('preview',{session}));
  }
  $('#exportCollection').onclick = () => { closeGalleryMenu(); open('export'); };
  $('#importCollection').onclick = () => { closeGalleryMenu(); open('import'); };
  choose.onchange = () => {
    const state = current, file = choose.files[0];
    choose.value = '';
    if (file && state) upload(state,file).catch(e=>fail(state,e));
  };
  accept.onclick = async () => {
    const state = current;
    if (!state || state.finished || state.saving) return;
    try {
      if (state.mode === 'export') {
        await download(state);
      } else if (state.preview) {
        state.saving = dismiss.disabled = true;
        progress(t('Сохраняю коллекцию…'));
        await results(state,await send('confirm',{session:state.session,confirm:true}));
      } else choose.click();
    } catch(e) { fail(state,e); }
  };
  cancel.onclick = async () => {
    if (!current?.saving) {
      release();
      return box.close();
    }
    cancel.disabled = true;
    await send('cancel',{session:current.session}).catch(()=>{});
  };
  box.oncancel = e => {
    if (current?.saving) { e.preventDefault(); cancel.click(); }
    else release();
  };
  box.addEventListener('click',e=>{
    if (current?.saving && e.target === box) e.stopImmediatePropagation();
  },true);
  box.onclose = () => { if (!box.open) release(); };
  window.addEventListener('pagehide',()=>{
    if (!current?.saving) {
      release(true);
      box.close();
    }
  });
})();
