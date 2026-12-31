'use strict';

// Page offsets are zero-based. The UI always uses one-based numbers.
function pager(prefix, refresh, choices=[6,10,25,50,100], remote=false) {
  const box = $('#'+prefix+'Pager');
  let page=0, size=choices[0], count=0, last='', total=0;
  let done=true, edited=false, composing=false, waiting=0, actions=0, navigating=false;
  const make=(tag,cls) => {
    const node=document.createElement(tag);
    node.className=cls;
    return node;
  };
  const meta=make('div','pgMeta'), controls=make('div','pgControls');
  const range=make('span','pgRange'), sizeSelect=make('select','pgSize');
  const sizeLabel=make('label','pgSizeLabel'), jump=make('div','pgJump');
  const jumpLabel=make('label','pgJumpLabel'), submit=make('button','plain pgGo');
  const sizeText=document.createTextNode('');
  const field=make('input','pgInput'), group=make('div','pgNumbers');
  const pages=make('span','pgCount'), hint=make('span','pgHint');
  range.setAttribute('aria-live','polite');
  sizeSelect.id=prefix+'Size';
  for (const n of choices) sizeSelect.add(new Option(String(n),n));
  field.id=prefix+'Jump';
  jumpLabel.htmlFor=field.id;
  submit.textContent='↵';
  submit.type='button';
  sizeLabel.append(sizeText,sizeSelect);
  hint.hidden=true;
  hint.id=prefix+'Hint';
  hint.setAttribute('role','status');
  jump.append(jumpLabel,field,pages,submit);
  field.type='text';
  field.enterKeyHint='go';
  field.inputMode='numeric';
  field.autocomplete='off';
  field.maxLength=16;
  function explain(message='', invalid=false) {
    hint.hidden=!message;
    hint.textContent=message;
    if (message) field.setAttribute('aria-describedby',hint.id);
    else field.removeAttribute('aria-describedby');
    if (invalid) field.setAttribute('aria-invalid','true');
    else field.removeAttribute('aria-invalid');
  }
  function restore() {
    edited=false;
    waiting=0;
    explain();
    field.value=String(page+1);
    jump.hidden=count<2 && done;
    if (remote) controls.hidden=jump.hidden;
  }
  async function go(to, focus) {
    const next=Math.max(0, Math.min(to,count-1));
    if (remote) {
      const request=++actions;
      const value=field.value;
      const resizing=focus===sizeSelect;
      const limit=resizing ? Number(sizeSelect.value) : size;
      sizeSelect.value=String(size);
      // Confirming the still-visible page supersedes an earlier slow jump.
      if (next!==page || resizing || navigating) {
        navigating=true;
        const ok=await refresh(next*size,limit,resizing);
        if (request===actions) navigating=false;
        if (!ok || request!==actions || composing || (edited && value!==field.value)) return;
      }
    } else if (next!==page || focus===sizeSelect) {
      page=next;
      refresh();
      const list=$('#'+prefix+'Rows') || $('#log');
      const dialog=box.closest('dialog');
      const top=dialog ? dialog.getBoundingClientRect().top + 20 : 10;
      if (list.getBoundingClientRect().top < top) {
        if (dialog) dialog.scrollTop+=list.getBoundingClientRect().top-top;
        else box.scrollIntoView({block:'start'});
      }
    }
    restore();
    if (remote && !box.contains(document.activeElement) && document.activeElement!==document.body) return;
    if (focus===field) field.select();
    if (focus) (focus.isConnected && !focus.disabled ? focus :
      group.offsetWidth ? group.querySelector('[aria-current]') || field : field).focus({preventScroll:true});
  }
  function button(value,index,label) {
    const b=make('button','plain');
    b.type='button';
    b.textContent=value;
    b.setAttribute('aria-label',label);
    b.onclick=()=>go(index,b);
    return b;
  }
  const prev=button('‹',0,''), next=button('›',0,'');
  prev.id=prefix+'Prev';
  next.id=prefix+'Next';
  prev.onclick=()=>go(page-1,prev);
  next.onclick=()=>go(page+1,next);
  sizeSelect.onchange=()=>{
    if (remote) return go(page,sizeSelect);
    const first=page*size;
    size=Number(sizeSelect.value);
    count=Math.ceil(total/size);
    go(Math.floor(first/size),sizeSelect);
  };
  // Keep the field active for pointer submission on browsers that blur
  // inputs before dispatching the click.
  submit.onmousedown=e=>e.preventDefault();
  function jumpToPage() {
    if (composing) return;
    const to=Number(field.value);
    const numeric=/^[0-9]+$/.test(field.value) && Number.isSafeInteger(to) && to>0;
    if (!numeric || to>count) {
      waiting=!done && numeric && to>count ? to : 0;
      explain(waiting ? t('Страница ещё не проверена. Повторите переход позже.') :
        t('Введите целый номер страницы от 1 до')+' '+Math.max(1,count)+'.', !waiting);
      field.focus({preventScroll:true});
      field.select();
      return;
    }
    return go(to-1,field);
  }
  submit.onclick=jumpToPage;
  field.onfocus=()=>field.select();
  field.oncompositionstart=()=>{composing=edited=true;};
  field.oncompositionend=()=>{composing=false;};
  field.oninput=()=>{edited=true;waiting=0;explain();};
  field.onkeydown=e=>{
    if (e.isComposing || composing) return;
    if (e.key==='Escape') {
      e.preventDefault();
      e.stopPropagation();
      restore();
      field.select();
    } else if (e.key==='Enter') {
      e.preventDefault();
      jumpToPage();
    }
  };
  jump.onfocusout=e=>{
    if (!remote && !jump.contains(e.relatedTarget)) restore();
  };
  meta.append(range,sizeLabel);
  controls.append(prev,group,next);
  box.append(meta,controls,jump,hint);
  box.setAttribute('role','group');
  let buttonsKey='';
  function paint() {
    const key=[lang,page,size,total,done].join('/');
    if (last===key) return;
    last=key;
    box.hidden=remote ? !total && done : total<=choices[0];
    const label=t('Страница');
    box.setAttribute('aria-label',t('Навигация по страницам'));
    const num=n=>remote ? n.toLocaleString(lang) : String(n);
    const first=total ? page*size+1 : 0;
    const shown=num(first)+'–'+num(Math.min(total,(page+1)*size));
    const text=shown+' / '+num(total)+(done ? '' : '+');
    if (range.textContent!==text) range.textContent=text;
    sizeSelect.value=String(size);
    sizeSelect.setAttribute('aria-label',t('На странице'));
    sizeText.data=t('На странице');
    jumpLabel.textContent=t('Перейти');
    submit.setAttribute('aria-label',t('Перейти'));
    jump.hidden=count<2 && done && !edited;
    if (remote) {
      submit.textContent=t('Перейти');
      pages.textContent='/ '+num(Math.max(1,count))+(done ? '' : '+');
      controls.hidden=jump.hidden;
      if (waiting && (done || waiting<=count)) {
        const valid=waiting<=count;
        explain(valid ? t('Страница готова. Нажмите Enter для перехода.') :
          t('Введите целый номер страницы от 1 до')+' '+count+'.', !valid);
        waiting=0;
      }
    }
    field.setAttribute('aria-label',t('Номер страницы · Enter для перехода'));
    field.title=t('Номер страницы · Enter для перехода');
    if (remote ? !edited && !composing : !jump.contains(document.activeElement)) field.value=String(page+1);
    const layout=[lang,page,count,done].join('/');
    if (layout===buttonsKey) return;
    buttonsKey=layout;
    prev.disabled=page===0;
    next.disabled=page>=count-1;
    prev.setAttribute('aria-label',t('Предыдущая страница'));
    next.setAttribute('aria-label',t('Следующая страница'));
    const numbers=[];
    for (let i=0;i<count;) {
      // The eventual last page is unknown until verification finishes.
      if (!done && i>page+1) break;
      if (!done && i>0 && i<page-1) {
        const dots=make('span','pgDots');
        dots.textContent='…';
        dots.setAttribute('aria-hidden','true');
        numbers.push(dots);
        i=page-1;
      }
      const b=button(i+1,i,label+' '+(i+1));
      if (i===page) b.setAttribute('aria-current','page');
      numbers.push(b);
      i++;
      if (!done || count<=7) continue;
      const left=Math.max(1,Math.min(page-1,count-4));
      const right=Math.min(count-2,Math.max(page+1,3));
      const target=i<left ? left : i>right ? count-1 : i;
      if (target>i) {
        const dots=make('span','pgDots');
        dots.textContent='…';
        dots.setAttribute('aria-hidden','true');
        numbers.push(dots);
        i=target;
      }
    }
    const atNumber=group.contains(document.activeElement);
    group.replaceChildren(...numbers);
    if (atNumber) group.querySelector('[aria-current]')?.focus({preventScroll:true});
  }
  return {
    reset(keepPage=false){
      if (!keepPage) page=0;
      last='';
      navigating=false;
      ++actions;
      restore();
    },
    show(data) {
      total=data.total;
      size=data.limit;
      done=data.done;
      page=Math.floor(data.offset/size);
      count=Math.ceil(total/size);
      paint();
    },
    slice(rows) {
      total=rows.length;
      count=Math.ceil(total/size);
      page=Math.max(0,Math.min(page,count-1));
      paint();
      return rows.slice(page*size,(page+1)*size);
    }
  };
}
