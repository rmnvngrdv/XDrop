'use strict';

const themeButton = $('#theme'), folderDialog = $('#folderDialog'), pathInput = $('#manualPath');
let parentDir = '', browseSeq = 0;
function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  themeButton.title = theme === 'dark' ? t('Светлая тема') : t('Тёмная тема');
  themeButton.setAttribute('aria-label',themeButton.title);
}
setTheme(document.documentElement.dataset.theme);
themeButton.onclick = async () => {
  themeButton.disabled = true;
  const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  try {
    config.theme = (await api('set_theme',{theme})).theme;
    setTheme(config.theme);
    feedback.resolve($('#operationProblem'),'theme');
  }
  catch (e) { say(e.message,'error','theme'); }
  finally { themeButton.disabled = false; }
};
function displayFolder(path) {
  const changed = config.folder && config.folder !== path;
  config.folder = path;
  if (changed) forgetGallery();
  $('#destinationPath').textContent = $('#folderPath').textContent = path;
  $('#destination').hidden = false;
  $('nav .folderBtn').title = path;
  $('#openDestination').title = t('Открыть ') + path;
  if (changed && !running) {
    for (const c of cards) {
      c.feedback.replaceChildren();
      c.saved = null;
      c.feedback.title = '';
      setSave(c,t('Скачать'),'down');
    }
  }
  showReportFolder();
  showLayout();
}
function showReportFolder() {
  const note = $('#reportFolder');
  note.hidden = !reportPath || (config.folder === reportPath && config.byAuthor === lastReport?.byAuthor);
  note.textContent = reportPath ? t('Папка этого отчёта — ') + reportPath + (lastReport?.byAuthor ? ' · ' + t('По папкам авторов') : '') : '';
  $('#batchFolder').title = reportPath;
}
function folderProblem(message = '') {
  for (const field of [pathInput,$('#childName')]) fieldProblem(field,'#folderError');
  if (message) {
    const field = $('#newDirRow').hidden || !pathInput.value ? pathInput : $('#childName');
    fieldProblem(field,'#folderError',message);
    field.focus();
  }
}
function addFolder(show) {
  $('#newDirRow').hidden = !show;
  $('#childName').value = '';
  $('#applyFolder').textContent = show ? t('Создать и выбрать') : t('Выбрать папку');
  folderProblem();
  if (show) $('#childName').focus();
}
async function browse(path) {
  const turn = ++browseSeq;
  addFolder(false);
  const list = $('#dirList');
  list.textContent = t('Открываю…');
  pathInput.value = path || '';
  $('#applyFolder').disabled = true;
  $('#upDir').disabled = true;
  try {
    const data = await api('browse',{path});
    if (turn !== browseSeq) return;
    parentDir = data.parent;
    $('#upDir').disabled = data.path === parentDir;
    pathInput.value = data.path;
    list.replaceChildren();
    if (data.create) list.textContent = t('Папка будет создана после подтверждения.');
    else if (!data.folders.length) list.textContent = t('Вложенных папок нет');
    const children = document.createDocumentFragment();
    for (const name of data.folders) {
      const btn = document.createElement('button');
      btn.className = 'plain dir';
      const title = document.createElement('span');
      title.textContent = name;
      btn.append($('#openDestination svg').cloneNode(true),title);
      btn.onclick = () => browse(data.path.replace(/\/$/,'') + '/' + name);
      children.append(btn);
    }
    list.append(children);
    list.scrollTop = 0;
    pathInput.scrollLeft = pathInput.scrollWidth;
  } catch (e) {
    if (turn === browseSeq) { list.replaceChildren(); folderProblem(e.message); }
  } finally {
    if (turn === browseSeq) $('#applyFolder').disabled = false;
  }
}
$('#changeFolder').onclick = () => {
  if (running || quitting) return;
  folderDialog.showModal();
  browse(config.folder);
};
$('#toHome').onclick = () => browse(config.home);
$('#toDefault').onclick = () => browse(config.defaultFolder);
$('#goDir').onclick = () => browse(pathInput.value);
$('#upDir').onclick = () => browse(parentDir);
$('#newDir').onclick = () => addFolder(true);
$('#cancelDir').onclick = () => addFolder(false);
$('#cancelFolder').onclick = () => folderDialog.close();
pathInput.onkeydown = e => { if (e.key === 'Enter') {e.preventDefault(); browse(pathInput.value);} };
pathInput.oninput = () => {
  ++browseSeq;
  $('#applyFolder').disabled = false;
  $('#upDir').disabled = true;
  $('#dirList').textContent = t('Нажмите Enter, чтобы открыть папку. Новый путь можно сохранить сразу.');
  folderProblem();
};
$('#childName').oninput = () => {
  const name=$('#childName').value.trim();
  if (name && name!=='.' && name!=='..' && !name.includes('/')) folderProblem();
};
$('#childName').onkeydown = e => { if (e.key==='Enter' && !e.isComposing) { e.preventDefault(); $('#applyFolder').click(); } };
$('#applyFolder').onclick = async () => {
  let path = pathInput.value;
  if (!$('#newDirRow').hidden) {
    const child = $('#childName').value.trim();
    if (!child || child === '.' || child === '..' || child.includes('/')) {
      folderProblem(t('Введите название папки без косой черты.'));
      return;
    }
    if (!path) {folderProblem(t('Укажите родительскую папку.'));return;}
    path = path.replace(/\/$/,'') + '/' + child;
  }
  $('#applyFolder').disabled = true;
  try {
    const response = await api('set_folder',{path});
    displayFolder(response.folder);
    folderDialog.close();
    say(t('Папка выбрана.'),'success','folder');
  } catch (e) { folderProblem(e.message); }
  finally { $('#applyFolder').disabled = false; }
};

async function openFolder(event) {
  const fromReport = event?.currentTarget?.id === 'batchFolder';
  const currentPost = event?.currentTarget?.id === 'openDestination' && config.byAuthor && !result.hidden && post;
  try {
    await api('folder',fromReport ? {report:reportId} : currentPost ? {post:post.key} : {});
    feedback.resolve($('#operationProblem'),'openFolder');
  }
  catch(e) { $('#helpDialog').close(); say(e.message,'error','openFolder'); }
}
document.querySelectorAll('.folderBtn').forEach(button => button.onclick = openFolder);
$('#about').onclick = () => $('#helpDialog').showModal();
$('#quit').onclick = () => {
  $('#quitDraft').hidden=!pendingDraft();
  $('#quitDialog').showModal();
};
for (const d of document.querySelectorAll('dialog')) {
  d.querySelector('.dismiss').onclick = () => d.close();
  d.addEventListener('click', e => {
    const b = d.getBoundingClientRect();
    if (e.target === d && (e.clientX<b.left || e.clientX>b.right || e.clientY<b.top || e.clientY>b.bottom)) d.close();
  });
}
$('#off').onclick = async () => {
  if (quitting || stopped) return;
  quitting = true;
  sync();
  $('#quitDialog').close();
  try {
    const reply = await api('quit');
    if (reply?.ok !== true) throw new Error(t('XDrop не подтвердил выключение.'));
    if (!stopped) lifecycle?.postMessage('quit');
    endSession();
  } catch(e) { say(e.message); }
  finally {
    quitting = false;
    if (!stopped) sync();
  }
};
async function configure() {
  config = await api('config');
  if (lang !== config.language) { lang = config.language; translatePage(); setMode(multi); }
  $('#gifSetting').hidden = !config.ffmpeg || !selectedKinds().includes('gif');
  routeBadge(config.route);
  displayFolder(config.folder);
  setTheme(config.theme);
  showFormats();
  showRecovery();
}
function showFormats() {
  $('#mp3').textContent = config.ffmpeg ?
    t('Анимацию можно сохранить в зацикленном GIF или в компактном MP4. У видео со звуком есть вариант «Только звук · MP3».') :
    t('Для сохранения анимаций в GIF и звука в MP3 установите FFmpeg командой sudo apt install ffmpeg и перезапустите XDrop.');
}
const settingsDialog = $('#settingsDialog'), journal = $('#historyDialog');
function showLayout() {
  $('#sortNote').hidden = !config.byAuthor;
  if (config.byAuthor && !result.hidden && post) {
    const actual = config.folder.replace(/\/$/,'') + '/' + post.handle;
    $('#destinationPath').textContent = actual;
    $('#openDestination').title = t('Открыть ') + actual;
  }
}
function repaint() {
  const scroll = window.scrollY;
  translatePage();
  setMode(multi);
  setTheme(config.theme);
  routeBadge(config.route);
  displayFolder(config.folder);
  showLayout();
  showFormats();
  showRecovery();
  if (post) {
    const previous = cards;
    render();
    cards.forEach((c,i) => {
      const old = previous[i];
      c.select.value = old.select.value;
      c.select.onchange();
      if (old.saved && old.grouped === config.byAuthor) savedFeedback(c,old.saved,old.savedId);
    });
  }
  if (lastReport) {
    drawReport();
    reportBatch(lastReport);
  }
  sync();
  window.scrollTo(0,scroll);
}
const templateValue = () => $('#nameStyle').value === 'custom' ? $('#pattern').value : $('#nameStyle').value;
let previewSeq = 0;
async function nameSample() {
  const seq = ++previewSeq;
  $('#customName').hidden = $('#nameStyle').value !== 'custom';
  const field=$('#pattern');
  const custom=!$('#customName').hidden;
  if (!custom) fieldProblem(field,'#patternError');
  if (custom && !field.value.trim()) {
    $('#namePreview').textContent='—';
    return;
  }
  try {
    const result = await api('name_preview',{template:templateValue(),byAuthor:$('#byAuthor').checked});
    if (seq!==previewSeq) return;
    $('#namePreview').textContent = result.name;
    fieldProblem(field,'#patternError');
  } catch(e) {
    if (seq!==previewSeq) return;
    $('#namePreview').textContent='—';
    if (custom && e.message===t('Используйте только доступные поля и обычное имя файла без пути.')) {
      fieldProblem(field,'#patternError',e.message);
    } else problem('#settingsError',e.message);
  }
}
for (const key of ['author','date','num','id','resolution','type']) {
  const button = document.createElement('button');
  button.className = 'plain';
  button.textContent = '{'+key+'}';
  button.onclick = () => {
    const field = $('#pattern');
    field.setRangeText(button.textContent,field.selectionStart,field.selectionEnd,'end');
    field.focus();
    nameSample();
  };
  $('#tokens').append(button);
}
$('#pattern').oninput = $('#nameStyle').onchange = nameSample;
function settingsNote() {
  nameSample();
  $('#examplePath').textContent = config.folder.replace(/\/$/,'') + ($('#byAuthor').checked ? '/Example' : '') + '/';
  $('#retentionHelp').hidden = config.days !== 0 || $('#days').value !== '30';
}
function currencyOptions(select, locale, value) {
  const auto = t('Авто')+' · '+displayCurrency(locale);
  select.replaceChildren(new Option(auto,'auto'),...['RUB','USD','CNY'].map(code => new Option(code,code)));
  select.value = value || 'auto';
}
$('#language').onchange = () => currencyOptions($('#currency'),$('#language').value,$('#currency').value);
function openSettings() {
  if (running || looking || quitting || !config.folder) return;
  $('#language').value = lang;
  currencyOptions($('#currency'),lang,config.currency);
  $('#historyOn').checked = config.history;
  $('#days').value = String(config.days);
  $('#byAuthor').checked = config.byAuthor;
  const pattern = config.template || '';
  $('#nameStyle').value = Array.from($('#nameStyle').options).some(o=>o.value===pattern) ? pattern : 'custom';
  $('#pattern').value = pattern || '{id}_{num}';
  fieldProblem($('#pattern'),'#patternError');
  settingsNote();
  problem('#settingsError');
  settingsDialog.showModal();
  $('#settingsDialog .dialogBody').scrollTop=0;
}
$('#settingsBtn').onclick = $('#sortNote').onclick = openSettings;
$('#cancelSettings').onclick = () => settingsDialog.close();
$('#byAuthor').onchange = $('#days').onchange = settingsNote;
$('#applySettings').onclick = async () => {
  problem('#settingsError');
  if ($('#nameStyle').value === 'custom' && !templateValue().trim()) {
    fieldProblem($('#pattern'),'#patternError',t('Используйте только доступные поля и обычное имя файла без пути.'));
    $('#pattern').focus();
    return;
  }
  $('#applySettings').disabled = true;
  try {
    config = await api('set_options',{
      currency:$('#currency').value, previousCurrency:config.currency,
      language:$('#language').value, template:templateValue(), byAuthor:$('#byAuthor').checked,
      history:$('#historyOn').checked, days:Number($('#days').value)
    });
    lang = config.language;
    settingsDialog.close();
    repaint();
    say(t('Настройки сохранены.'),'success','settings');
  } catch(e) {
    if (e.message===t('Используйте только доступные поля и обычное имя файла без пути.')) {
      fieldProblem($('#pattern'),'#patternError',e.message);
      $('#pattern').focus();
      return;
    }
    problem('#settingsError',e.message);
    if (e.message===t('Валюта изменена в другой вкладке. Откройте окно заново.')) {
      try {
        config.currency=(await api('ping')).currency;
        currencyOptions($('#currency'),$('#language').value,config.currency);
      } catch (error) { problem('#settingsError',error.message); }
    }
  }
  finally { $('#applySettings').disabled = false; }
};
function svgIcon(id) {
  const el = $('#openDestination svg').cloneNode(true);
  el.querySelector('use').setAttribute('href','#'+id);
  return el;
}
function actionButton(el, title, icon) {
  el.title = title;
  el.setAttribute('aria-label',title);
  el.className = 'plain icon';
  el.append(svgIcon(icon));
  return el;
}
