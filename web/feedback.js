'use strict';

// At most one transient outcome per scope. Persistent warnings are separate
// because unrelated successes must never clear them.
const feedback = (() => {
  const active=new Map();
  const durations={success:4000,info:5000};
  const dialogs=[];
  let pointer=null;
  function hovered(host) {
    return !!pointer && host.contains(document.elementFromPoint(pointer.x,pointer.y));
  }
  function clear(host, refocus=false) {
    const item=active.get(host);
    if (!item) return;
    clearTimeout(item.timer);
    active.delete(host);
    host.hidden=true;
    host.replaceChildren();
    host.classList.remove('bad');
    if (host===$('#operationProblem')) layoutAlerts();
    if (refocus && item.origin?.isConnected && !item.origin.disabled) {
      item.origin.focus({preventScroll:true});
    }
  }
  function tick(host) {
    const item=active.get(host);
    if (!item || !item.duration) return;
    if (item.timer) {
      clearTimeout(item.timer);
      item.timer=0;
      item.left-=performance.now()-item.start;
    }
    const modal=dialogs.at(-1) || null;
    item.hover=hovered(host);
    if (document.hidden || item.hover || host.contains(document.activeElement) ||
        host.closest('dialog')!==modal) return;
    item.start=performance.now();
    item.timer=setTimeout(()=>{
      if (active.get(host)===item) clear(host);
    },Math.max(0,item.left));
  }
  function update() {
    avoidFocus();
    for (const host of active.keys()) tick(host);
  }
  function avoidFocus() {
    const bar=$('#alerts');
    const focused=document.activeElement;
    if (bar.contains(focused)) return;
    bar.classList.remove('atBottom');
    if (!focused || focused===document.body || focused.closest('dialog')) return;
    const rect=focused.getBoundingClientRect(), bounds=bar.getBoundingClientRect();
    if (rect.left<bounds.right && rect.right>bounds.left && rect.top<bounds.bottom && rect.bottom>bounds.top) {
      bar.classList.add('atBottom');
    }
  }
  // Moving the stack can put a message under or away from a stationary pointer.
  function layoutAlerts() {
    avoidFocus();
    const item=active.get(notice);
    if (item && item.hover!==hovered(notice)) tick(notice);
  }
  const watch=new MutationObserver(records=>{
    for (const {target} of records) {
      const index=dialogs.indexOf(target);
      if (index>=0) dialogs.splice(index,1);
      if (target.open) dialogs.push(target);
      else for (const host of active.keys()) {
        if (host.closest('dialog')===target) clear(host);
      }
    }
    update();
  });
  for (const box of document.querySelectorAll('dialog')) watch.observe(box,{attributes:true,attributeFilter:['open']});
  document.addEventListener('visibilitychange',update);
  // Closing a top-layer dialog can change :hover without a matching
  // mouseenter/leave on the previously inert element underneath.
  function pointerAt(event) {
    pointer=event && event.pointerType!=='touch' ? {x:event.clientX,y:event.clientY} : null;
    for (const [host,item] of active) {
      if (item.hover!==hovered(host)) tick(host);
    }
  }
  document.addEventListener('pointermove',pointerAt,{passive:true});
  document.addEventListener('pointerdown',pointerAt,{passive:true});
  document.addEventListener('pointerleave',()=>pointerAt(null));
  document.addEventListener('focusin',layoutAlerts);
  window.addEventListener('resize',layoutAlerts);
  window.addEventListener('scroll',layoutAlerts,{passive:true});
  $('#alerts').addEventListener('scroll',layoutAlerts,{passive:true});
  for (const host of [notice,$('#operationProblem'),$('#pxMsg'),$('#pmMessage'),$('#historyMessage')]) {
    host.classList.add('message');
    host.addEventListener('focusin',()=>tick(host));
    host.addEventListener('focusout',()=>queueMicrotask(()=>tick(host)));
  }
  function show(host, text='', kind='error', key='outcome') {
    if (stopped) return;
    const old=active.get(host);
    if (!text) return clear(host);
    const dialog=host.closest('dialog');
    if (dialog && !dialog.open) return;
    if (old && old.key===key && old.kind===kind && old.text===text) return;
    const origin=host.contains(document.activeElement) ? old?.origin : document.activeElement;
    clear(host);
    const postError=host===notice && key==='lookup' && kind==='error';
    const duration=postError ? 7000 : durations[kind] || 0;
    const item={key,text,kind,origin,duration,left:duration,timer:0,hover:false};
    active.set(host,item);
    const error=kind==='error';
    const label=document.createElement('span');
    label.setAttribute('role',error ? 'alert' : 'status');
    label.textContent=text;
    host.classList.toggle('bad',error);
    host.dataset.kind=kind;
    host.append(svgIcon(error ? 'help' : kind==='success' ? 'ok' : 'mediaFile'),label);
    if (kind!=='progress') {
      const close=actionButton(document.createElement('button'),t('Закрыть'),'close');
      close.type='button';
      close.onclick=()=>clear(host,true);
      host.append(close);
    }
    host.hidden=false;
    layoutAlerts();
    tick(host);
  }
  function warning(id,text='') {
    const host=$(id);
    if (host.textContent===text) return;
    host.textContent=text;
    host.hidden=!text;
    layoutAlerts();
  }
  function resolve(host,key) {
    if (active.get(host)?.key===key) clear(host);
  }
  return {show,clear,warning,resolve};
})();
function say(text='', kind='error', key='home') {
  const failure=$('#operationProblem');
  if (text && kind==='error') return feedback.show(failure,text,kind,key);
  if (!text || kind==='success') feedback.resolve(failure,key);
  feedback.show(notice,text,kind,key);
}
function problem(id, text='') {
  const el=$(id);
  if (el.textContent!==text) el.textContent=text;
  el.hidden=!text;
}
function fieldProblem(field, id, text='') {
  const node=$(id);
  const links=new Set((field.getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean));
  if (text) {
    field.setAttribute('aria-invalid','true');
    links.add(node.id);
  } else {
    field.removeAttribute('aria-invalid');
    links.delete(node.id);
  }
  if (links.size) field.setAttribute('aria-describedby',[...links].join(' '));
  else field.removeAttribute('aria-describedby');
  problem(id,text);
}
