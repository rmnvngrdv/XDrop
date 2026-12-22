'use strict';

const libraryDialog = $('#galleryDialog');
let localItems = [], visibleCount = 24, scanSequence = 0;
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
  renderedCards.delete(item);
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
    drawGallery(false);
  } catch(e) { problem('#tagError',e.message); }
  finally { $('#saveTags').disabled = false; }
};
$('#starsOnly').onclick = () => {
  favoritesOnly = !favoritesOnly;
  $('#starsOnly').setAttribute('aria-pressed',String(favoritesOnly));
  drawGallery();
};
let renderedCards = new WeakMap();
function localCard(item) {
  if (renderedCards.has(item)) return renderedCards.get(item);
  const box = document.createElement('section');
  box.className = 'tile';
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
      if (favoritesOnly) drawGallery(false);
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
  renderedCards.set(item,box);
  return box;
}
function drawGallery(reset=true) {
  const filter = $('#galleryType').value;
  const query = $('#galleryQuery').value.toLocaleLowerCase().trim();
  const items = localItems.filter(item => (!filter || item.kind===filter) && (!favoritesOnly || item.favorite) &&
    (query.startsWith('#') ? item.tags.some(s => s.toLocaleLowerCase() === query.slice(1)) :
    ('@'+item.author+' '+item.name+' '+item.tags.join(' ')).toLocaleLowerCase().includes(query)));
  const grid = $('#mediaGrid');
  const oldScroll = grid.scrollTop;
  if (reset) { visibleCount = 24; grid.scrollTop = 0; }
  $('#totalLocal').textContent = fileCount(items.length);
  grid.replaceChildren(...items.slice(0,visibleCount).map(localCard));
  if (!reset) grid.scrollTop = oldScroll;
  if (!items.length) {
    const empty = document.createElement('p');
    empty.textContent = localItems.length ? t('Ничего не найдено') : t('В выбранной папке пока нет файлов, сохранённых через XDrop.');
    grid.append(empty);
  }
  $('#galleryMore').hidden = items.length <= visibleCount;
}
async function scanGallery() {
  const seq = ++scanSequence;
  problem('#galleryProblem');
  $('#totalLocal').textContent = t('Открываю…');
  try {
    const data = await api('gallery');
    if (seq !== scanSequence) return;
    localItems = data.items;
    drawGallery();
  } catch(e) { problem('#galleryProblem',e.message); }
}
$('#galleryBtn').onclick = () => {
  libraryDialog.showModal();
  scanGallery();
};
libraryDialog.onclose = () => {
  clearTimeout(filterTimer);
  ++scanSequence;
  localItems = [];
  favoritesOnly = false;
  $('#starsOnly').setAttribute('aria-pressed','false');
  $('#mediaGrid').replaceChildren();
  $('#galleryQuery').value = $('#galleryType').value = '';
};
let filterTimer;
$('#galleryQuery').oninput = () => {
  clearTimeout(filterTimer);
  filterTimer = setTimeout(()=>drawGallery(),120);
};
$('#galleryType').onchange = () => drawGallery();
$('#refreshMedia').onclick = scanGallery;
$('#galleryMore').onclick = () => { visibleCount += 24; drawGallery(false); };
