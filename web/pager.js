'use strict';

// Page offsets are zero-based. The UI always uses one-based numbers.
function pager(prefix, refresh, choices=[6,10,25,50,100]) {
  const box = $('#'+prefix+'Pager');
  let page=0, size=choices[0], count=0, last='', total=0;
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
  range.setAttribute('aria-live','polite');
  sizeSelect.id=prefix+'Size';
  for (const n of choices) sizeSelect.add(new Option(String(n),n));
  field.id=prefix+'Jump';
  jumpLabel.htmlFor=field.id;
  submit.textContent='↵';
  submit.type='button';
  sizeLabel.append(sizeText,sizeSelect);
  jump.append(jumpLabel,field,submit);
  field.type='text';
  field.enterKeyHint='go';
  field.inputMode='numeric';
  field.autocomplete='off';
  field.maxLength=6;
  function go(to, focus) {
    const next=Math.max(0, Math.min(to,count-1));
    if (next!==page || focus===sizeSelect) {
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
    field.value=String(page+1);
    if (focus) (focus.isConnected && !focus.disabled ? focus :
      group.querySelector('[aria-current]'))?.focus({preventScroll:true});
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
    const first=page*size;
    size=Number(sizeSelect.value);
    count=Math.ceil(total/size);
    go(Math.floor(first/size),sizeSelect);
  };
  // Keep the field active for pointer submission on browsers that blur
  // inputs before dispatching the click.
  submit.onmousedown=e=>e.preventDefault();
  function jumpToPage() {
    if (/^[0-9]+$/.test(field.value)) go(Number(field.value)-1,field);
    else field.value=String(page+1);
    field.select();
  }
  submit.onclick=jumpToPage;
  field.onfocus=()=>field.select();
  field.onkeydown=e=>{
    if (e.key==='Escape') {
      e.preventDefault();
      e.stopPropagation();
      field.value=String(page+1);
      field.blur();
    } else if (e.key==='Enter') {
      e.preventDefault();
      jumpToPage();
    }
  };
  jump.onfocusout=e=>{
    if (!jump.contains(e.relatedTarget)) field.value=String(page+1);
  };
  meta.append(range,sizeLabel);
  controls.append(prev,group,next);
  box.append(meta,controls,jump);
  box.setAttribute('role','group');
  let buttonsKey='';
  function paint() {
    const key=[lang,page,size,total].join('/');
    if (last===key) return;
    last=key;
    box.hidden=total<=choices[0];
    const label=t('Страница');
    box.setAttribute('aria-label',t('Навигация по страницам'));
    range.textContent=(page*size+1)+'–'+Math.min(total,(page+1)*size)+' / '+total;
    sizeText.data=t('На странице');
    jumpLabel.textContent=t('Перейти');
    submit.setAttribute('aria-label',t('Перейти'));
    jump.hidden=count<2;
    field.setAttribute('aria-label',t('Номер страницы · Enter для перехода'));
    field.title=t('Номер страницы · Enter для перехода');
    if (!jump.contains(document.activeElement)) field.value=String(page+1);
    const layout=[lang,page,count].join('/');
    if (layout===buttonsKey) return;
    buttonsKey=layout;
    prev.disabled=page===0;
    next.disabled=page>=count-1;
    prev.setAttribute('aria-label',t('Предыдущая страница'));
    next.setAttribute('aria-label',t('Следующая страница'));
    const numbers=[];
    for (let i=0;i<count;) {
      const b=button(i+1,i,label+' '+(i+1));
      if (i===page) b.setAttribute('aria-current','page');
      numbers.push(b);
      i++;
      if (count<=7) continue;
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
    group.replaceChildren(...numbers);
  }
  return {
    reset(){page=0;last='';},
    slice(rows) {
      total=rows.length;
      count=Math.ceil(total/size);
      page=Math.max(0,Math.min(page,count-1));
      paint();
      return rows.slice(page*size,(page+1)*size);
    }
  };
}
