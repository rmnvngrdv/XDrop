'use strict';

function appendRow(row, original) {
  const box = document.createElement('details');
  const top = document.createElement('summary');
  const title = document.createElement('strong');
  const info = document.createElement('span');
  const num = document.createElement('b');
  num.textContent = row.line;
  title.textContent = row.handle ? '@' + row.handle : row.ident ? t('Пост ') + row.ident : t('Неверная ссылка');
  const sub = document.createElement('small');
  sub.textContent = row.ident ? 'x.com/i/status/' + row.ident : (original || '').trim().slice(0,120);
  const label = document.createElement('div');
  label.append(title, sub);
  const existing = row.files.filter(f => f.existing).length;
  const fresh = row.files.length - existing;
  let caption = fresh ? fileCount(fresh) : existing ? t('Уже скачано') : row.previous ? t('Уже обработано') : '';
  if (existing && fresh) caption += t(' · Пропущено ') + existing;
  if (row.filtered && !caption && !row.errors.length) caption = t('Нет совпадений');
  if (row.duplicate) {
    box.className = 'duplicate';
    caption = t('Повтор строки ') + row.duplicate;
  } else if (row.cancelled) {
    box.className = 'cancelled';
    caption = caption ? caption + t(' · Стоп') : t('Остановлено');
  } else if (row.errors.length) {
    box.className = 'error';
    box.open = true;
    caption = caption ? caption + t(' · Есть ошибки') : t('Ошибка');
  }
  info.textContent = caption;
  top.append(num, label, info);
  box.append(top);
  const add = (text,cls) => {
    const p = document.createElement('p');
    p.className = cls;
    p.textContent = text;
    box.append(p);
  };
  for (const f of row.files) add((f.existing ? t('Уже в папке · ') : '') + f.name + ' · ' + bytes(f.size),'savedName');
  if (row.filtered) add(t('Исключено фильтром — ') + row.filtered, '');
  if (row.previous) add(t('Пропущено при повторе — ') + row.previous + t('. Эти вложения уже скачаны.'), '');
  if (row.warning) add(errorText(row.warning),'errorText');
  for (const msg of row.errors) add(errorText(msg), 'errorText');
  if (row.duplicate) add(t('Эта ссылка ведёт на тот же пост. Повтор пропущен.'), '');
  if (row.cancelled) add(t('Загрузка остановлена. Готовые файлы остались в папке.'), '');
  if (typeof row.expanded==='boolean') box.open=row.expanded;
  box.ontoggle=()=>{row.expanded=box.open;};
  $('#log').append(box);
}
const reportPages=pager('report',drawReport,[50,100,200]);
let reportStart, reportLang;
function drawReport() {
  const shown=reportPages.slice(reportRows);
  const log=$('#log');
  if (reportStart!==shown[0] || reportLang!==lang) {
    log.replaceChildren();
    reportStart=shown[0];
    reportLang=lang;
  }
  while (log.childElementCount>shown.length) log.lastChild.remove();
  for (let i=log.childElementCount;i<shown.length;i++) appendRow(...shown[i]);
}
function retryText(f) {
  const left=f.retryAt ? Math.max(0,Math.ceil(f.retryAt-Date.now()/1000)) : f.delay;
  return t('Повтор через ') + left + t(' с · попытка ') + f.attempt + '/3';
}
function reportBatch(data) {
  const live = data.active;
  cancelling = cancelling || data.cancelling;
  $('#queueTitle').textContent = live ? (cancelling ? t('Останавливаю…') : t('Скачиваю медиа'))
    : data.cancelled ? t('Загрузка остановлена') : data.failed ? t('Завершено с ошибками') : t('Готово');
  $('#summary').textContent = [
    t('Обработано ') + data.completed + t(' из ') + data.total,
    t('Скачано — ') + fileCount(data.saved) + (data.saved ? ' (' + bytes(data.size) + ')' : ''),
    data.existing ? t('Уже в папке — ') + data.existing : '',
    data.filtered ? t('Исключено фильтром — ') + data.filtered : '',
    data.repeated ? countText(data.repeated, 'повтор', 'повтора', 'повторов') : '',
    data.failed ? countText(data.failed, 'строка с ошибкой', 'строки с ошибками', 'строк с ошибками') : ''
  ].filter(Boolean).join(' · ');
  const bar = $('#queueProgress'), current = data.current;
  bar.max = data.total;
  bar.value = data.completed;
  let desc = '';
  if (live && current.line) {
    desc = t('Строка ') + current.line + ' · ';
    if (!current.item) desc += t('Ищу медиа…');
    else {
      desc += '@' + current.handle + t(' · Файл ') + current.item + t(' из ') + current.count;
      const f = current.file;
      if (f?.stage === 'saving') {
        desc += ' · ' + bytes(f.size) + (f.total ? t(' из ') + bytes(f.total) : '');
      }
      if (f?.stage === 'retry') desc += ' · ' + retryText(f);
      if (f?.stage === 'checking') desc += t(' · Проверяю файл…');
      if (f?.stage === 'converting') desc += t(' · Создаю GIF…');
      const fraction = f?.total ? f.size / f.total : 0;
      bar.value += (current.item - 1 + fraction) / current.count;
    }
  }
  $('#current').textContent = desc;
  $('#pauseBatch').hidden = !live;
  $('#pauseBatch').disabled = cancelling;
  $('#pauseBatch').textContent = data.pausing ? t('Продолжить') : t('Пауза');
  $('#quit').disabled = live && !(data.paused && data.durable);
  if (live && data.pausing && !cancelling) {
    $('#queueTitle').textContent = data.paused ? t('На паузе') : t('Завершаю текущий файл…');
    $('#current').textContent = data.routeError ? t(data.routeError) : data.paused && data.durable ? t('Очередь сохранена. Можно выключить XDrop.') : '';
  }
  if (live && !cancelling && data.retryIn && (!data.paused || data.routeError))
    $('#current').textContent=t('Пауза по запросу сервера')+' · '+data.retryIn+' '+t('сек.');
  feedback.warning('#queueWarning',data.checkpointError && live ?
    t('Не удалось сохранить очередь. Оставьте XDrop открытым.') : '');

  $('#stopBatch').hidden = !live;
  $('#stopBatch').disabled = cancelling;
  $('#batchFolder').hidden = live || !(data.saved || data.existing);
  reportPath = data.folder;
  showReportFolder();
  $('#retryActions').hidden = live || !failedLinks.length;
  $('#retryBatch').hidden = !failedLinks.some(f => f.valid);
  $('#editFailed').textContent = t('Исправить ссылки (') + failedLinks.length + ')';
  $('#afterBatch').hidden = live;
}
function showBatch(job, snapshot, navigate) {
  queueId=reportId=job;
  reportInput=snapshot;
  reportPath='';
  reportRows=[];
  reportPages.reset();
  drawReport();
  lastReport=null;
  failedLinks=[];
  config.pending=null;
  $('#recovery').hidden=$('#retryActions').hidden=$('#reportFolder').hidden=true;
  $('#pauseBatch').hidden=$('#afterBatch').hidden=$('#batchFolder').hidden=true;
  $('#queueTitle').textContent=t('Подготовка списка…');
  $('#summary').textContent=$('#current').textContent='';
  $('#queueProgress').removeAttribute('value');
  $('#stopBatch').hidden=$('#stopBatch').disabled=false;
  $('#resumeStatus').hidden=true;
  if (navigate) pane('queue');
  else showWork();
}
function pausePolling(error) {
  $('#queueTitle').textContent=t('Ход загрузки недоступен');
  $('#current').textContent=error.message;
  $('#resumeStatus').hidden=false;
  $('#pauseBatch').disabled=$('#stopBatch').disabled=true;
  showWork();
}
async function pollBatch() {
  const job=queueId;
  if (!job || stopped) return;
  $('#resumeStatus').hidden=true;
  let original=reportInput?.text.split(/\r?\n/);
  while (job===queueId && !stopped) {
    if (quitting) { await new Promise(resolve=>setTimeout(resolve,120)); continue; }
    const offset=reportRows.length;
    let data;
    try {
      data=await api('batch_status',{job,offset,input:!reportInput});
    } catch(e) {
      if (job!==queueId || stopped) return;
      if (e.message===t('Список больше недоступен. Обновите страницу.')) {
        $('#queueTitle').textContent=t('Ход загрузки недоступен');
        $('#current').textContent=e.message;
        $('#pauseBatch').hidden=$('#stopBatch').hidden=true;
        $('#afterBatch').hidden=!reportInput;
        break;
      }
      // Only an explicit status check resumes polling. Never resubmit the job.
      return pausePolling(e);
    }
    if (job!==queueId || stopped) return;
    if (!reportInput) {
      reportInput={text:data.text,gif:data.gif,kinds:data.kinds,persist:data.durable};
      original=reportInput.text.split(/\r?\n/);
      delete data.text;
    }
    for (const row of data.rows) {
      const link=original[row.line-1];
      reportRows.push([row,link]);
      if (row.errors.length && !row.cancelled) failedLinks.push({link,valid:!!row.ident});
    }
    if (data.rows.length && reportRows.length>=data.completed) drawReport();
    lastReport=data;
    reportBatch(data);
    showWork();
    if (reportRows.length<data.completed) continue;
    if (!data.active) break;
    await new Promise(resolve=>setTimeout(resolve,450));
  }
  if (job===queueId) {
    running=false;
    queueId='';
    sync();
  }
}
$('#resumeStatus').onclick=()=>pollBatch();
async function runBatch(restore='',retry=false) {
  if (running || looking || quitting || stopped) return;
  const revision=editorRevision, turn=navigation;
  const fresh=!restore && !retry;
  const snapshot=fresh ? snapshotEditor() : null;
  running=true;
  cancelling=false;
  say();
  sync();
  try {
    if (!config.folder) await configure();
    if (config.pending && !restore) throw new Error(t('Сначала продолжите или удалите сохранённую очередь.'));
    const request=retry ? {job:reportId} : {...snapshot,folder:config.folder,byAuthor:!!config.byAuthor};
    const job=restore==='pending' ? (await restoreQueue()).job :
      restore || (await api(retry ? 'batch_retry' : 'batch',request)).job;
    const navigate=turn===navigation && revision===editorRevision;
    if (fresh) clearSubmitted(revision);
    showBatch(job,snapshot,navigate);
  } catch(e) {
    running=false;
    say(e.message);
  } finally {
    sync();
  }
  if (queueId) await pollBatch();
}
$('#pauseBatch').onclick = async () => {
  if (!queueId || !lastReport) return;
  $('#pauseBatch').disabled = true;
  try { await api(lastReport.pausing ? 'batch_continue' : 'batch_pause',{job:queueId}); }
  catch(e) { say(e.message); }
};
$('#restoreQueue').onclick = () => runBatch('pending');
$('#discardQueue').onclick = async () => {
  if (!confirm(t('Удалить очередь? Скачанные файлы останутся на месте.'))) return;
  try { await api('batch_discard'); config.pending = null; showRecovery(); }
  catch(e) { say(e.message); }
};
function showRecovery() {
  const pending = config.pending;
  $('#recovery').hidden = !pending;
  if (!pending) return;
  $('#restoreQueue').hidden = !!pending.damaged;
  $('#recoveryInfo').textContent = pending.damaged ? t('Не удалось прочитать очередь.') :
    t('Обработано ') + pending.done + t(' из ') + pending.total + ' · ' + pending.folder;
}
$('#stopBatch').onclick = async () => {
  if (!queueId || cancelling) return;
  cancelling = true;
  $('#stopBatch').disabled = true;
  $('#queueTitle').textContent = t('Останавливаю…');
  try { await api('batch_cancel',{job:queueId}); }
  catch(e) {
    cancelling = false;
    $('#stopBatch').disabled = false;
    say(e.message);
  }
};
$('#retryBatch').onclick = () => runBatch('',true);
$('#editFailed').onclick = () => {
  if (failedLinks.length) replaceEditor(failedLinks.map(f=>f.link).join('\n'),reportInput);
};
$('#editBatch').onclick = () => {
  if (reportInput) replaceEditor(reportInput.text,reportInput);
};
$('#newBatch').onclick = () => replaceEditor('');

async function restoreQueue() {
  const permissions = {};
  for (;;) {
    try { return await api('batch_restore', permissions); }
    catch (e) {
      const field = e.message === t('Продолжить сохранённую очередь напрямую?') ? 'allowDirect' :
        e.message === t('Диск или папка изменились. Продолжить загрузку в новую папку по прежнему пути?') ? 'allowFolder' : '';
      if (!field || permissions[field] || !confirm(e.message)) throw e;
      permissions[field] = true;
    }
  }
}
