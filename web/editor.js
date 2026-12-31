'use strict';

// The editor belongs to this tab. The last lookup and the current report
// each own a separate snapshot. Only an explicit submit starts new work.
let editorRevision=0, navigation=0, submittedRevision=-1;
let reportInput=null, transferProgress='';
const homeButton=$('#homeBtn');
function snapshotEditor() {
  return {text:input.value,gif:animation.value==='gif',kinds:selectedKinds(),
    persist:$('#persist').checked};
}
function pendingDraft() {
  const unsent=editorRevision===submittedRevision ? '' : input.value;
  return [draft,unsent].filter(value=>value.trim()).join('\n');
}
function guardDraft(event) {
  if (!pendingDraft()) return;
  event.preventDefault();
  event.returnValue=true;
}
function watchDraft() {
  window.removeEventListener('beforeunload',guardDraft);
  if (pendingDraft()) window.addEventListener('beforeunload',guardDraft);
}
function mayReplace() {
  return !pendingDraft() || confirm(t('Заменить черновик? Несохранённые ссылки будут потеряны.'));
}
function showWork() {
  const home=!form.hidden;
  const report=$('#returnReport'), results=$('#returnResults'), editor=$('#returnEditor');
  editor.hidden=home;
  report.hidden=!reportId || !queue.hidden;
  results.hidden=!post || !result.hidden;
  report.textContent=queueId ? t('К очереди') : t('К отчёту');
  results.textContent=transferProgress ? t('К загрузке') : t('К результатам');
  const status=$('#jobBrief');
  const brief=transferProgress && result.hidden ? transferProgress :
    reportId && queue.hidden ? $('#queueTitle').textContent+
    (lastReport ? ' · '+lastReport.completed+' / '+lastReport.total : '') :
    post && result.hidden ? fileCount(post.items.length) : '';
  if (status.textContent!==brief) status.textContent=brief;
  status.hidden=!brief;
  $('#workLinks').hidden=editor.hidden && report.hidden && results.hidden && !brief;
  const hint=$('#draftHint');
  const note=draft ? (multi ? t('Предыдущий список хранится отдельно. Чтобы объединить списки, смените режим.') :
    t('Предыдущий список сохранён в этой вкладке. Переключитесь на несколько ссылок, чтобы вернуться.')) :
    running ? t('Следующий список можно запустить вручную после завершения загрузки.') :
    post || reportId ? t('Черновик хранится только в этой вкладке. Запустите его вручную.') : '';
  hint.hidden=!home || !note;
  if (hint.textContent!==note) hint.textContent=note;
  if (running && !draft) submit.setAttribute('aria-describedby','draftHint');
  else submit.removeAttribute('aria-describedby');
}
function pane(which, focus=true) {
  if (stopped || quitting || (focus && document.querySelector('dialog[open]'))) return;
  ++navigation;
  const home=which==='home';
  form.hidden=$('#entryHint').hidden=!home;
  result.hidden=which!=='result';
  queue.hidden=which!=='queue';
  document.body.classList.toggle('found',!home);
  if (config.folder) displayFolder(config.folder);
  showWork();
  if (!focus) return;
  window.scrollTo(0,0);
  (home ? input : $('#returnEditor')).focus({preventScroll:true});
}
function returnHome() {
  pane('home');
}
homeButton.onclick=$('#returnEditor').onclick=returnHome;
$('#returnReport').onclick=()=>{if (reportId) pane('queue');};
$('#returnResults').onclick=()=>{if (post) pane('result');};
function replaceEditor(value, options) {
  if (running || !mayReplace()) return;
  manual=true;
  draft='';
  input.value=value;
  if (options) {
    animation.value=options.gif ? 'gif' : 'mp4';
    kinds.forEach(box=>box.checked=options.kinds.includes(box.value));
    $('#persist').checked=options.persist;
  }
  edit();
  returnHome();
  input.setSelectionRange(0,0);
}
function clearSubmitted(revision) {
  if (revision!==editorRevision) return;
  input.value='';
  submittedRevision=-1;
  edit();
}
function markOptionChange() {
  ++editorRevision;
  watchDraft();
  showWork();
}
// Share only a confirmed shutdown event. Each tab keeps its own text.
let lifecycle;
try {
  lifecycle=new BroadcastChannel('xdrop-lifecycle');
  lifecycle.onmessage=event=>{ if (event.data==='quit') endSession(); };
} catch { /* The editor remains available if cross-tab events are blocked. */ }
function endSession() {
  if (stopped) return;
  stopped=true;
  lifecycle?.close();
  for (const card of cards) card.resume?.();
  for (const dialog of document.querySelectorAll('dialog[open]')) dialog.close();
  feedback.clear(notice);
  feedback.clear($('#operationProblem'));
  $('#alerts').hidden=true;
  document.body.className='stopped';
  $('.led').classList.add('offline');
  $('.led + span').textContent=t('Выключено');
  homeButton.disabled=true;
  const remaining=pendingDraft();
  $('#remainingDraft').value=remaining;
  $('#remainingDraft').parentElement.hidden=!remaining;
  $('#endScreen').hidden=false;
  $('#endScreen').focus();
}
animation.addEventListener('change',markOptionChange);
$('#persist').addEventListener('change',markOptionChange);
kinds.forEach(box=>box.addEventListener('change',markOptionChange));
