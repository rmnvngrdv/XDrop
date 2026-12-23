'use strict';

const libraryDialog = $('#galleryDialog');
const mediaGrid = $('#mediaGrid'), galleryMore = $('#galleryMore');
const recentCards = new Map();
let galleryView = '', shown = 0, wanted = 24, scanSequence = 0, pageSequence = 0;
let filterTimer, pollTimer, galleryRevision = 0;
function localPreview(item) {
  const player = $('#player');
  const el = document.createElement(item.kind === 'video' ? 'video' : item.kind === 'audio' ? 'audio' : 'img');
  if (el.tagName === 'IMG') el.alt = item.name;
  else el.autoplay = el.controls = true;
  el.onerror = () => {
    if (el.parentNode !== player) return;
    const note = document.createElement('p');
    note.textContent = t('Предпросмотр недоступен. Попробуйте открыть файл в папке.');
    player.replaceChildren(note);
  };
  el.src = '/local/view/'+item.id;
  player.replaceChildren(el);
  $('#preview').showModal();
}
let taggedItem, favoritesOnly = false;
async function annotate(item, fields) {
  const saved = await api('annotate',{id:item.id,...fields});
  Object.assign(item,saved);
  recentCards.delete(item.id);
  galleryRevision = saved.revision ?? galleryRevision;
  if (favoritesOnly || $('#galleryQuery').value.trim()) return drawGallery();
  if (fields.tags) {
    const old = mediaGrid.querySelector('[data-id="'+item.id+'"]');
    if (old) old.replaceWith(localCard(item));
  }
}
function editTags(item) {
  taggedItem = item;
  $('#tagText').value = item.tags.join(', ');
  $('#tagFile').textContent = item.name;
  problem('#tagError');
  $('#tagDialog').showModal();
  $('#tagText').focus();
}
$('#tagCancel').onclick = () => $('#tagDialog').close();
$('#tagText').onkeydown = e => {
  if (e.key === 'Enter' && !e.isComposing) $('#saveTags').click();
};
$('#saveTags').onclick = async () => {
  const tags = $('#tagText').value.split(/[,，]/).map(x=>x.trim()).filter(Boolean);
  $('#saveTags').disabled = true;
  try {
    await annotate(taggedItem,{tags});
    $('#tagDialog').close();
  } catch(e) { problem('#tagError',e.message); }
  finally { $('#saveTags').disabled = false; }
};
$('#starsOnly').onclick = () => {
  favoritesOnly = !favoritesOnly;
  $('#starsOnly').setAttribute('aria-pressed',String(favoritesOnly));
  drawGallery();
};
function localCard(item) {
  // Reuse recent thumbnails when toggling filters, within this scan only.
  const key = JSON.stringify([item.favorite,item.tags]);
  const cached = recentCards.get(item.id);
  if (cached?.key === key) return cached.box;
  const box = document.createElement('section');
  box.className = 'tile';
  box.dataset.id = item.id;
  const cover = document.createElement('button');
  cover.className = 'cover';
  cover.title = item.name;
  cover.setAttribute('aria-label',item.name);
  cover.onclick = () => localPreview(item);
  cover.append(svgIcon(item.kind === 'video' ? 'play' : 'mediaFile'));
  if (item.kind !== 'audio') {
    const img = document.createElement('img');
    img.alt = '';
    img.loading = 'lazy';
    img.onerror = () => img.remove();
    img.src = '/local/thumb/'+item.id;
    cover.append(img);
  }
  const ext = document.createElement('span');
  ext.textContent = item.ext;
  cover.append(ext);
  const meta = document.createElement('div');
  meta.className = 'tileMeta';
  const info = document.createElement('div');
  const name = document.createElement('b');
  name.textContent = name.title = item.name;
  const note = document.createElement('small');
  note.textContent = (item.author ? '@'+item.author+' · ' : '') + bytes(item.size);
  info.append(name,note);
  const open = actionButton(document.createElement('button'), t('Открыть папку'),'folder');
  open.onclick = async () => {
    try { await api('folder',{local:item.id}); }
    catch(e) { problem('#galleryProblem',e.message); }
  };
  const edit = actionButton(document.createElement('button'),t('Теги файла'),'tagIcon');
  edit.classList.add('editTags');
  edit.onclick = () => editTags(item);
  meta.append(info,edit,open);
  const star = actionButton(document.createElement('button'), t('Избранное'),'star');
  star.className = 'star';
  star.setAttribute('aria-pressed',String(item.favorite));
  star.onclick = async () => {
    star.disabled = true;
    try {
      await annotate(item,{favorite:!item.favorite});
      star.setAttribute('aria-pressed',String(item.favorite));
    } catch(e) { problem('#galleryProblem',e.message); }
    finally { star.disabled = false; }
  };
  box.append(cover,star,meta);
  if (item.tags.length) {
    const tags = document.createElement('div');
    tags.className = 'tagList';
    for (const name of item.tags) {
      const tag = document.createElement('button');
      tag.textContent = name;
      tag.onclick = () => { $('#galleryQuery').value = '#'+name; drawGallery(); };
      tags.append(tag);
    }
    box.append(tags);
  }
  recentCards.set(item.id,{key,box});
  if (recentCards.size > 72) recentCards.delete(recentCards.keys().next().value);
  return box;
}
function scanProgress(busy, data={}) {
  libraryDialog.dataset.scanning = String(busy);
  $('#galleryScan').hidden = !busy;
  $('#refreshMedia').disabled = busy;
  $('#importCollection').disabled = busy || !galleryView;
  $('#exportCollection').disabled = busy || !data.available;
  if (!busy) return;
  const bar = $('#galleryScan progress');
  if (data.expected) {
    bar.max = data.expected;
    bar.value = data.checked;
  } else bar.removeAttribute('value');
  $('#galleryScan span').textContent = t('Проверяю файлы…') +
    (data.expected ? ' '+data.checked+' / '+data.expected : '');
}
function galleryError(e) {
  scanProgress(false);
  galleryMore.hidden = true;
  $('#totalLocal').textContent = '';
  problem('#galleryProblem', e.message);
}
async function loadGallery(reset=false) {
  clearTimeout(pollTimer);
  if (!galleryView) return;
  const seq = ++pageSequence;
  galleryMore.disabled = true;
  const offset = reset ? 0 : shown;
  try {
    const data = await api('gallery', {op:'page', view:galleryView, offset,
      progress:offset>=wanted, favorites:favoritesOnly,
      kind:$('#galleryType').value, query:$('#galleryQuery').value});
    if (seq !== pageSequence) return;
    if (!reset && shown && data.revision !== galleryRevision) return drawGallery();
    galleryRevision = data.revision;
    if (reset) {
      mediaGrid.replaceChildren();
      mediaGrid.scrollTop = 0;
      shown = 0;
    }
    const items = data.items.slice(0,wanted-shown);
    if (items.length) mediaGrid.append(...items.map(localCard));
    shown += items.length;
    $('#totalLocal').textContent = fileCount(data.total);
    if (!shown && data.done) {
      const empty = document.createElement('p');
      empty.textContent = data.available ? t('Ничего не найдено') :
        t('В выбранной папке пока нет файлов, сохранённых через XDrop.');
      mediaGrid.replaceChildren(empty);
    }
    scanProgress(!data.done,data);
    galleryMore.hidden = shown < wanted || shown >= data.total;
    galleryMore.disabled = false;
    if (!data.done || (shown < data.total && shown < wanted)) {
      const nearEnd = data.expected && data.checked >= data.expected * .9;
      pollTimer = setTimeout(()=>loadGallery(), shown < wanted || nearEnd ? 40 : 200);
    }
  } catch(e) { if (seq === pageSequence) galleryError(e); }
}
function drawGallery() {
  clearTimeout(filterTimer);
  problem('#galleryProblem');
  wanted = 24;
  return loadGallery(true);
}
function releaseView(view,keepalive=false) {
  if (view) api('gallery',{op:'close',view},keepalive).catch(()=>{});
}
function stopGallery(keepalive=false) {
  clearTimeout(filterTimer);
  clearTimeout(pollTimer);
  ++scanSequence;
  ++pageSequence;
  releaseView(galleryView,keepalive);
  galleryView = '';
  recentCards.clear();
  mediaGrid.replaceChildren();
  taggedItem = null;
  shown = 0;
  galleryMore.hidden = true;
}
async function scanGallery(refresh=false) {
  stopGallery();
  const seq = scanSequence;
  problem('#galleryProblem');
  $('#totalLocal').textContent = t('Открываю…');
  scanProgress(true);
  try {
    const data = await api('gallery',{op:'start',refresh});
    if (seq !== scanSequence) return releaseView(data.view);
    galleryView = data.view;
    await drawGallery();
  } catch(e) { if (seq === scanSequence) galleryError(e); }
}
// Other tabs can change marks, replace the scan or select a different folder.
function syncGallery(view, state) {
  if (!view || view !== galleryView || !state || !libraryDialog.open ||
      document.querySelector('dialog[open]:not(#galleryDialog)')) return;
  if (state.stale) scanGallery();
  else if (state.revision > galleryRevision) drawGallery();
}
async function checkGallery() {
  const view = galleryView;
  if (!view || document.hidden) return;
  try { syncGallery(view,await api('gallery',{op:'sync',view})); }
  catch(e) { if (view === galleryView) problem('#galleryProblem', e.message); }
}
window.addEventListener('focus',checkGallery);
document.addEventListener('visibilitychange',checkGallery);
window.addEventListener('pagehide',()=>stopGallery(true));
window.addEventListener('pageshow',e=>{
  if (e.persisted && libraryDialog.open) scanGallery();
});
$('#galleryBtn').onclick = () => {
  libraryDialog.showModal();
  scanGallery();
};
libraryDialog.onclose = () => {
  if (libraryDialog.open) return;
  stopGallery();
  favoritesOnly = false;
  $('#starsOnly').setAttribute('aria-pressed','false');
  $('#galleryQuery').value = $('#galleryType').value = '';
};
$('#galleryQuery').oninput = () => {
  clearTimeout(filterTimer);
  clearTimeout(pollTimer);
  ++pageSequence;
  galleryMore.disabled = true;
  filterTimer = setTimeout(drawGallery,120);
};
$('#galleryType').onchange = () => drawGallery();
$('#refreshMedia').onclick = () => scanGallery(true);
galleryMore.onclick = () => {
  wanted += 24;
  loadGallery();
};
