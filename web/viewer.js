'use strict';

// The post preview shares the player, but only indexed files have neighbors.
const viewer = $('#preview'), viewerTools = $('#localTools');
const viewerPrev = $('#viewerPrev'), viewerNext = $('#viewerNext'), viewerStar = $('#viewerStar');
let viewed = null;
function showLocalFile(state, autoplay) {
  const item = state.item;
  clearPlayer();
  const player = $('#player');
  const el = document.createElement(item.kind==='video' ? 'video' : item.kind==='audio' ? 'audio' : 'img');
  if (el.tagName==='IMG') el.alt=item.name;
  else {
    el.controls=true;
    el.playsInline=true;
    el.autoplay=autoplay;
    el.preload='metadata';
  }
  el.onerror=()=>{
    if (viewed!==state || el.parentNode!==player) return;
    const note=document.createElement('p');
    note.textContent=t('Предпросмотр недоступен. Попробуйте открыть файл в папке.');
    clearPlayer();
    player.replaceChildren(note);
  };
  $('#viewerName').textContent=$('#viewerName').title=item.name;
  player.replaceChildren(el);
  el.src='/local/view/'+item.id;
}
function updateViewerCount() {
  if (!viewed || !currentPage) return;
  const {item,index,removed} = viewed;
  const count = currentPage.total.toLocaleString(lang)+(currentPage.done ? '' : '+');
  $('#viewerPosition').textContent = removed ?
    (galleryPlace.favorites && !item.favorite ? t('Больше не в избранном') : t('Вне текущей выборки')) :
    (index+1).toLocaleString(lang)+' / '+count;
  viewerPrev.disabled = index<=0;
  viewerNext.disabled = index+(removed ? 0 : 1)>=currentPage.total;
  viewerStar.setAttribute('aria-pressed',String(item.favorite));
}
function localPreview(item) {
  if (!currentPage || mediaGrid.hasAttribute('aria-busy')) return;
  const i=currentPage.items.findIndex(row=>row.id===item.id);
  if (i<0) return;
  viewed = {item, index:currentPage.offset+i, view:galleryView, busy:false, removed:false};
  problem('#viewerProblem');
  viewerTools.hidden=false;
  viewer.classList.add('local');
  showLocalFile(viewed,true);
  updateViewerCount();
  viewer.showModal();
}
async function refreshViewed() {
  const state=viewed;
  if (!state || state.busy || state.view!==galleryView) return;
  state.busy=true;
  try {
    const ok=await loadGallery({...galleryPlace,anchor:state.item.marker,top:undefined});
    if (!ok || viewed!==state || !viewer.open || galleryView!==state.view) return;
    const {index,offset,items,anchored}=currentPage;
    state.index=index;
    state.removed=!anchored;
    if (anchored) state.item=items[index-offset];
    else if (galleryPlace.favorites && !galleryPlace.query.trim()) state.item.favorite=false;
    updateViewerCount();
  } finally { state.busy=false; }
}
async function viewerAction(step) {
  const state=viewed;
  if (!state || state.busy || state.view!==galleryView) return;
  const active=document.activeElement;
  state.busy=true;
  viewerTools.setAttribute('aria-busy','true');
  problem('#viewerProblem');
  try {
    if (step) {
      // Resolve against the latest filtered order, including a removed favorite.
      const target = {...galleryPlace,anchor:state.item.marker,top:undefined};
      const ok = await loadGallery(target,{step});
      if (state!==viewed || !viewer.open || state.view!==galleryView) return;
      if (!ok) throw new Error($('#galleryProblem').textContent || t('Обновите галерею и попробуйте ещё раз.'));
      const {items,offset,index}=currentPage;
      const item=items[index-offset];
      if (item) {
        state.item=item;
        state.index=index;
        state.removed=false;
        showLocalFile(state,false);
      }
    } else {
      await annotate(state.item,{favorite:!state.item.favorite});
      if (state!==viewed || !viewer.open || state.view!==galleryView) return;
      state.removed = !currentPage.anchored;
      state.index=currentPage.index;
    }
  } catch(e) {
    if (state===viewed) problem('#viewerProblem',e.message);
  } finally {
    if (state===viewed) {
      state.busy=false;
      viewerTools.removeAttribute('aria-busy');
      updateViewerCount();
      if (active.disabled && viewer.open) viewer.querySelector('.dismiss').focus({preventScroll:true});
    }
  }
}
viewerPrev.onclick=()=>viewerAction(-1);
viewerNext.onclick=()=>viewerAction(1);
viewerStar.onclick=()=>viewerAction(0);
viewer.addEventListener('keydown',e=>{
  if (!viewed || e.isComposing || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey ||
      e.target.closest('video,audio,input,textarea,select,[contenteditable]')) return;
  if (e.key==='ArrowLeft' || e.key==='ArrowRight') {
    e.preventDefault();
    (e.key==='ArrowLeft' ? viewerPrev : viewerNext).click();
  }
});
viewer.addEventListener('close',()=>{
  if (!viewed || viewer.open) return;
  const state=viewed;
  viewed=null;
  viewer.classList.remove('local');
  viewerTools.hidden=true;
  viewerTools.removeAttribute('aria-busy');
  $('#viewerName').textContent=$('#viewerName').title='';
  if (!currentPage || !libraryDialog.open || galleryView!==state.view) return;
  if (state.busy) {
    cancelGalleryRequests();
    mediaGrid.removeAttribute('aria-busy');
    loadGallery(position());
  }
  const i=Math.min(state.index-currentPage.offset,currentPage.items.length-1);
  const tile=tileByMarker(state.item.marker) || mediaGrid.querySelectorAll('.tile')[i];
  placeTile(tile);
  (tile?.querySelector('.cover') || galleryQuery).focus({preventScroll:true});
  galleryPlace=position();
  checkGallery();
});
