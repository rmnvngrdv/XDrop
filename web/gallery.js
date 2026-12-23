'use strict';

const libraryDialog = $('#galleryDialog'), mediaGrid = $('#mediaGrid');
const galleryQuery = $('#galleryQuery'), galleryType = $('#galleryType');
const recentCards = new Map();
const galleryPager = pager('gallery', turnGallery, [24,48,96], true);
let galleryView = '', galleryScope = '', scanSequence = 0, pageSequence = 0;
let filterTimer, pollTimer, thumbTimer, galleryRevision = 0, currentPage = null;
let taggedItem, favoritesOnly = false, generalPlace = null;

// Native lazy loading may queue several screenfuls. Limit work to the
// scrolling grid and a small margin so a page change can release it quickly.
const thumbnails = new IntersectionObserver(entries=>{
  for (const {target:img,isIntersecting} of entries) {
    if (!isIntersecting || !img.dataset.src || !mediaGrid.contains(img)) continue;
    thumbnails.unobserve(img);
    img.src=img.dataset.src;
    delete img.dataset.src;
  }
}, {root:mediaGrid,rootMargin:'80px 0px'});
function stopThumbnails() {
  clearTimeout(thumbTimer);
  thumbnails.disconnect();
  for (const img of mediaGrid.querySelectorAll('img[src]')) {
    if (img.complete) continue;
    img.dataset.src=img.getAttribute('src');
    img.removeAttribute('src');
  }
}

function filters() {
  return {query:galleryQuery.value, kind:galleryType.value, favorites:favoritesOnly};
}
function filtersMatch(place) {
  return place.query===galleryQuery.value && place.kind===galleryType.value && place.favorites===favoritesOnly;
}
function filtered(place) {
  return !!(place.query.trim() || place.kind || place.favorites);
}
function initialPlace() {
  return {offset:0, limit:24, query:'', kind:'', favorites:false, anchor:'', top:0};
}
// Retain only filters and an opaque ordering hint when a dialog closes.
let galleryPlace = initialPlace();
function setFilters(place) {
  galleryQuery.value = place.query;
  galleryType.value = place.kind;
  favoritesOnly = place.favorites;
  $('#starsOnly').setAttribute('aria-pressed',String(favoritesOnly));
}
function position(tile) {
  if (!currentPage || !mediaGrid.clientHeight) return galleryPlace;
  const top = mediaGrid.getBoundingClientRect().top;
  tile ||= Array.from(mediaGrid.children).find(el=>el.dataset.marker && el.getBoundingClientRect().bottom>top);
  return {...galleryPlace,anchor:tile?.dataset.marker || '',top:tile ? tile.getBoundingClientRect().top-top : 0};
}
mediaGrid.onscroll = () => { galleryPlace = position(); };
function placeTile(tile, top) {
  if (!tile) return;
  const bounds = mediaGrid.getBoundingClientRect();
  const rect = tile.getBoundingClientRect();
  if (top!==undefined) mediaGrid.scrollTop += rect.top - bounds.top - top;
  else if (rect.top<bounds.top || rect.bottom>bounds.bottom) {
    mediaGrid.scrollTop += rect.top - bounds.top - Math.max(0,(bounds.height-rect.height)/2);
  }
}
function tileByMarker(marker) {
  return marker ? mediaGrid.querySelector('[data-marker="'+marker+'"]') : null;
}
async function annotate(item, fields) {
  const view = galleryView;
  const saved = await api('annotate',{id:item.id,...fields});
  if (!view || view!==galleryView) return;
  if (saved.revision<galleryRevision) return;
  Object.assign(item,saved);
  recentCards.delete(item.id);
  if (!filtersMatch(galleryPlace)) return filterGallery();
  if (!tileByMarker(item.marker) && !viewed) return checkGallery();
  const target={...position(tileByMarker(item.marker)),anchor:item.marker};
  await loadGallery(target,{focus:fields.tags ? '.editTags' : '.star'});
}
function editTags(item) {
  taggedItem = item;
  $('#tagText').value = item.tags.join(', ');
  $('#tagFile').textContent = item.name;
  fieldProblem($('#tagText'),'#tagError');
  $('#tagDialog').showModal();
  $('#tagText').focus();
}
$('#tagCancel').onclick = () => $('#tagDialog').close();
$('#tagText').oninput = () => {
  const values=$('#tagText').value.split(/[,，]/).map(s=>s.trim()).filter(Boolean);
  if (values.length<=12 && values.every(value=>Array.from(value).length<=40)) fieldProblem($('#tagText'),'#tagError');
};
$('#tagText').onkeydown = e => {
  if (e.key === 'Enter' && !e.isComposing) $('#saveTags').click();
};
$('#saveTags').onclick = async () => {
  const tags = $('#tagText').value.split(/[,，]/).map(x=>x.trim()).filter(Boolean);
  $('#saveTags').disabled = true;
  try {
    const item=taggedItem;
    await annotate(item,{tags});
    if (item!==taggedItem) return;
    $('#tagDialog').close();
    const neighbor=currentPage && mediaGrid.querySelectorAll('.tile')[Math.min(currentPage.items.length-1,
      currentPage.index-currentPage.offset)];
    ((tileByMarker(item.marker) || neighbor)?.querySelector('.editTags') || galleryQuery).focus({preventScroll:true});
  } catch(e) {
    if ($('#tagDialog').open) {
      fieldProblem($('#tagText'),'#tagError',e.message);
      $('#tagText').focus();
    }
  }
  finally { $('#saveTags').disabled = false; }
};
$('#starsOnly').onclick = () => {
  favoritesOnly = !favoritesOnly;
  $('#starsOnly').setAttribute('aria-pressed',String(favoritesOnly));
  filterGallery();
};
function localCard(item) {
  // Reuse recent thumbnails when toggling filters, within this scan only.
  const key = JSON.stringify([item.favorite,item.tags]);
  const cached = recentCards.get(item.id);
  if (cached?.key === key) return cached.box;
  const box = document.createElement('section');
  box.className = 'tile';
  box.dataset.id = item.id;
  box.dataset.marker = item.marker;
  const cover = document.createElement('button');
  cover.className = 'cover';
  cover.title = item.name;
  cover.setAttribute('aria-label',item.name);
  cover.onclick = () => localPreview(item);
  cover.append(svgIcon(item.kind === 'video' ? 'play' : 'mediaFile'));
  if (item.kind !== 'audio' && (item.kind!=='video' || config.ffmpeg)) {
    const img = document.createElement('img');
    img.alt = '';
    img.onerror = () => {
      if (img.hasAttribute('src') && img.complete && !img.naturalWidth) img.remove();
    };
    img.dataset.src = '/local/thumb/'+item.id;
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
    catch(e) { galleryProblem(e); }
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
    } catch(e) { galleryProblem(e); }
    finally { star.disabled = false; }
  };
  box.append(cover,star,meta);
  if (item.tags.length) {
    const tags = document.createElement('div');
    tags.className = 'tagList';
    for (const name of item.tags) {
      const tag = document.createElement('button');
      tag.textContent = name;
      tag.onclick = () => { $('#galleryQuery').value = '#'+name; filterGallery(); };
      tags.append(tag);
    }
    box.append(tags);
  }
  recentCards.set(item.id,{key,box});
  if (recentCards.size > 96) recentCards.delete(recentCards.keys().next().value);
  return box;
}

function scanProgress(busy, data={}) {
  libraryDialog.dataset.scanning = String(busy);
  $('#galleryScan').hidden = !busy;
  $('#refreshMedia').disabled = busy;
  $('#importCollection').disabled = busy || !galleryView || !currentPage;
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
function galleryProblem(error, retry, folder=false) {
  problem('#galleryProblem', error?.message);
  $('#galleryRetry').hidden = !retry;
  $('#galleryRetry').onclick = retry || null;
  $('#galleryFolder').hidden = !folder || $('#changeFolder').disabled;
}
$('#galleryFolder').onclick = () => {
  libraryDialog.close();
  $('#changeFolder').click();
};
function emptyGallery(data) {
  const hint = document.createElement('p');
  hint.setAttribute('role','status');
  hint.textContent = !data.done ? t('Проверяю файлы…') :
    !data.available ? t('В выбранной папке пока нет файлов, сохранённых через XDrop.') :
    galleryPlace.favorites && !galleryPlace.query.trim() && !galleryPlace.kind ?
      t('В избранном пока пусто. Нажмите на звезду на карточке файла.') : t('Ничего не найдено');
  if (data.done && filtered(galleryPlace)) {
    const clear = document.createElement('button');
    clear.className='plain';
    clear.textContent=t('Сбросить фильтры');
    clear.onclick=()=>{setFilters(initialPlace());filterGallery();galleryQuery.focus();};
    hint.append(document.createElement('br'),clear);
  }
  return hint;
}
function paintGallery(data, target, focus='') {
  const active = document.activeElement;
  const tile = active.closest('.tile');
  const same = currentPage && currentPage.items.length===data.items.length &&
    currentPage.items.every((item,i)=>item.id===data.items[i].id) && data.revision===galleryRevision;
  galleryRevision = data.revision;
  currentPage = data;
  mediaGrid.inert=false;
  galleryPlace = {...target, offset:data.offset, limit:data.limit};
  if (!same || !data.items.length) {
    stopThumbnails();
    if (data.items.length) mediaGrid.replaceChildren(...data.items.map(localCard));
    else mediaGrid.replaceChildren(emptyGallery(data));
    // Let rapid navigation settle before competing with the page request
    // for connection slots or running a decoder for a discarded page.
    thumbTimer=setTimeout(()=>{
      for (const img of mediaGrid.querySelectorAll('img[data-src]')) thumbnails.observe(img);
    },100);
  }
  if (target.anchor) {
    const selected = tileByMarker(target.anchor) ||
      mediaGrid.querySelectorAll('.tile')[Math.min(data.items.length-1, data.index-data.offset)];
    placeTile(selected,target.top);
    if (focus && !document.querySelector('dialog[open]:not(#galleryDialog)')) {
      (selected?.querySelector(focus) || galleryQuery).focus({preventScroll:true});
    } else if (tile && !active.isConnected) {
      (tileByMarker(tile.dataset.marker)?.querySelector('.cover') || selected?.querySelector('.cover') ||
        galleryQuery).focus({preventScroll:true});
    } else if (tile && document.activeElement===document.body) active.focus({preventScroll:true});
  } else mediaGrid.scrollTop = 0;
  galleryPlace = position();
}
function updateGalleryCounts(data) {
  const badge=$('#totalLocal');
  const count=fileCount(data.total);
  badge.textContent=count+(data.done ? '' : '+');
  badge.dataset.short=data.total+(data.done ? '' : '+');
  badge.title=data.done ? count : t('Найдено среди проверенных файлов')+' · '+count;
  scanProgress(!data.done,data);
  if (!data.pending) galleryPager.show(data);
  updateViewerCount();
}
function cancelGalleryRequests() {
  clearTimeout(filterTimer);
  clearTimeout(pollTimer);
  ++pageSequence;
}
function pollGallery(data, target, options) {
  if (data.done) return;
  const full = currentPage?.items.length===target.limit;
  const delay = data.pending || !full || data.expected && data.checked>=data.expected*.9 ? 40 : 200;
  pollTimer = setTimeout(()=> {
    if (data.pending) loadGallery(target,options);
    else loadGallery(position(),{poll:true,progress:full});
  },delay);
}
async function loadGallery(target, options={}) {
  cancelGalleryRequests();
  if (!galleryView) return false;
  const seq = pageSequence;
  const {offset,limit,anchor,query,kind,favorites} = target;
  const {progress=false,poll=false,focus='',step=0} = options;
  if (!poll) {
    galleryProblem();
    mediaGrid.setAttribute('aria-busy','true');
  }
  try {
    const data = await api('gallery', {op:'page',view:galleryView,offset,limit,anchor,step,
      query,kind,favorites,progress});
    if (seq!==pageSequence || !libraryDialog.open) return false;
    if (data.revision<galleryRevision) return loadGallery(target,options);
    if (data.pending) {
      updateGalleryCounts(data);
      pollGallery(data,target,options);
      return false;
    }
    if (poll && currentPage && galleryRevision!==data.revision) return loadGallery(position());
    if (progress) {
      Object.assign(currentPage,{done:data.done,total:data.total,available:data.available});
    } else {
      paintGallery(data, poll ? position() : target, focus);
    }
    updateGalleryCounts(data);
    mediaGrid.removeAttribute('aria-busy');
    pollGallery(data,target,options);
    return true;
  } catch(e) {
    if (seq!==pageSequence) return false;
    mediaGrid.removeAttribute('aria-busy');
    if (e.message===t('Обновите галерею и попробуйте ещё раз.') ||
        e.message===t('Не удалось открыть галерею. Проверьте папку загрузок.')) {
      if ($('#preview').open) $('#preview').close();
      if ($('#tagDialog').open) $('#tagDialog').close();
      stopGallery();
      scanProgress(false);
      $('#totalLocal').textContent='';
      galleryProblem(e,()=>scanGallery(true),true);
      return false;
    }
    if (!currentPage || poll) scanProgress(false);
    if (!currentPage && mediaGrid.inert) {
      mediaGrid.inert=false;
      mediaGrid.replaceChildren();
    }
    galleryProblem(e,()=>loadGallery(target,options),!currentPage);
    return false;
  }
}
function turnGallery(offset, limit, resizing) {
  // The old pager remains usable while a filter is settling. Its offsets
  // apply to the old results only. Keep the new filter and requested size.
  if (!filtersMatch(galleryPlace)) return filterGallery(limit);
  const target = resizing ? position() : {...galleryPlace,offset,anchor:'',top:0};
  return loadGallery({...target,limit});
}
function filterTarget() {
  const next=filters();
  const previous=position();
  if (filtersMatch(previous)) return previous;
  if (!filtered(previous) && filtered(next)) generalPlace=previous;
  const saved=!filtered(next) && filtered(previous) && generalPlace;
  return {...initialPlace(),...(saved || {}),limit:previous.limit,...next};
}
function filterGallery(limit) {
  const target=filterTarget();
  if (limit) target.limit=limit;
  galleryPager.reset(true);
  if (!galleryView) {
    galleryPlace=target;
    return;
  }
  return loadGallery(target);
}
function releaseView(view,keepalive=false) {
  if (view && !stopped) api('gallery',{op:'close',view},keepalive).catch(()=>{});
}
function stopGallery(keepalive=false, keepGrid=false) {
  cancelGalleryRequests();
  stopThumbnails();
  ++scanSequence;
  releaseView(galleryView,keepalive);
  galleryView = '';
  currentPage = taggedItem = null;
  recentCards.clear();
  mediaGrid.inert=keepGrid;
  if (!keepGrid) mediaGrid.replaceChildren();
  mediaGrid.removeAttribute('aria-busy');
  $('#galleryPager').hidden=true;
  galleryProblem();
  closeGalleryMenu(false);
}
function clearPlace() {
  galleryPlace = initialPlace();
  generalPlace = null;
  setFilters(galleryPlace);
  galleryPager.reset();
}
function forgetGallery() {
  if (libraryDialog.open) stopGallery();
  clearPlace();
  galleryScope='';
  if (libraryDialog.open) {
    if ($('#preview').open) $('#preview').close();
    if ($('#tagDialog').open) $('#tagDialog').close();
    scanGallery();
  }
}
async function scanGallery(refresh=false) {
  if (currentPage) galleryPlace=filterTarget();
  stopGallery(false,refresh && !!currentPage);
  const seq = scanSequence;
  galleryPager.reset();
  galleryRevision = 0;
  delete $('#totalLocal').dataset.short;
  $('#totalLocal').textContent = t('Открываю…');
  scanProgress(true);
  try {
    const data = await api('gallery',{op:'start',refresh});
    if (seq!==scanSequence || !libraryDialog.open) return releaseView(data.view);
    if (galleryScope && galleryScope!==data.scope) {
      clearPlace();
      mediaGrid.replaceChildren();
    } else galleryPlace=filterTarget();
    galleryScope=data.scope;
    galleryView=data.view;
    setFilters(galleryPlace);
    await loadGallery(galleryPlace);
  } catch(e) {
    if (seq!==scanSequence) return;
    mediaGrid.inert=false;
    mediaGrid.replaceChildren();
    scanProgress(false);
    $('#totalLocal').textContent='';
    galleryProblem(e,()=>scanGallery(true),true);
  }
}
// Other tabs can change marks, replace the scan or select a different folder.
function syncGallery(view, state) {
  if (!view || view!==galleryView || !state || !libraryDialog.open) return;
  if (state.stale) {
    if ($('#preview').open) $('#preview').close();
    if ($('#tagDialog').open) $('#tagDialog').close();
    return scanGallery();
  }
  if (state.revision<=galleryRevision || mediaGrid.hasAttribute('aria-busy') || !filtersMatch(galleryPlace)) return;
  if (viewed) refreshViewed();
  else if (!document.querySelector('dialog[open]:not(#galleryDialog)')) loadGallery(position());
}
async function checkGallery() {
  const view=galleryView;
  if (!view || document.hidden) return;
  try { syncGallery(view,await api('gallery',{op:'sync',view})); }
  catch(e) { if (view===galleryView) galleryProblem(e,checkGallery); }
}
window.addEventListener('focus',checkGallery);
document.addEventListener('visibilitychange',checkGallery);
window.addEventListener('pagehide',()=>stopGallery(true));
window.addEventListener('pageshow',e=>{
  if (e.persisted && libraryDialog.open) scanGallery();
});
$('#galleryBtn').onclick = () => {
  libraryDialog.showModal();
  galleryQuery.focus({preventScroll:true});
  scanGallery();
};
libraryDialog.onclose = () => {
  if (libraryDialog.open) return;
  // The dialog may close before the search debounce fires.
  galleryPlace=filterTarget();
  stopGallery();
  galleryPager.reset();
};
galleryQuery.oninput = e => {
  cancelGalleryRequests();
  if (!e.isComposing) filterTimer=setTimeout(filterGallery,120);
};
galleryQuery.oncompositionend=()=>{
  cancelGalleryRequests();
  filterTimer=setTimeout(filterGallery,120);
};
galleryType.onchange = () => filterGallery();
$('#refreshMedia').onclick = () => scanGallery(true);

const galleryMenu = $('#galleryMenu');
function closeGalleryMenu(focus=true) {
  if (galleryMenu.getAttribute('aria-expanded')!=='true') return;
  galleryMenu.setAttribute('aria-expanded','false');
  if (focus) galleryMenu.focus({preventScroll:true});
}
galleryMenu.onclick = () => {
  if (galleryMenu.getAttribute('aria-expanded')==='true') closeGalleryMenu();
  else galleryMenu.setAttribute('aria-expanded','true');
};
libraryDialog.addEventListener('keydown',e=>{
  if (e.key==='Escape' && galleryMenu.getAttribute('aria-expanded')==='true') {
    e.preventDefault();
    closeGalleryMenu();
  }
});
for (const event of ['focusin','click']) libraryDialog.addEventListener(event,e=>{
  if (!e.target.closest('#galleryMenu,#galleryActions')) closeGalleryMenu(false);
});
$('#galleryReset').onclick = () => {
  closeGalleryMenu();
  clearPlace();
  galleryQuery.focus({preventScroll:true});
  if (galleryView) loadGallery(galleryPlace);
  else scanGallery(true);
};
