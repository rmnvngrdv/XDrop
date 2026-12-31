'use strict';

const $ = s => document.querySelector(s);
let lang = document.documentElement.lang;
let lastReport = null, reportRows = [];
// Only static markup is translated here. Post contents and paths are user data.
const staticText = [];
function collectLabels(root) {
  const nodes = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (nodes.nextNode()) {
    const node = nodes.currentNode, original = node.nodeValue, key = original.trim();
    if (Object.hasOwn(strings,key)) staticText.push(() => { node.nodeValue = original.replace(key, t(key)); });
  }
  for (const el of root.querySelectorAll('[placeholder],[aria-label],[title]')) {
    for (const attr of ['title','aria-label','placeholder']) {
      const key = el.getAttribute(attr);
      if (key && Object.hasOwn(strings,key)) staticText.push(() => el.setAttribute(attr,t(key)));
    }
  }
}
collectLabels(document);
collectLabels($('#fileTemplate').content);
function t(text) {
  const pair = strings[text];
  if (lang === 'ru' || !Array.isArray(pair)) return text;
  return pair[lang === 'en' ? 0 : 1];
}
function errorText(message) {
  const item = /^Вложение (\d+) — (.+)$/.exec(message);
  if (item) return t('Вложение') + ' ' + item[1] + ' — ' + t(item[2]);
  const skipped = /^Недоступных вложений — (\d+)$/.exec(message);
  return skipped ? t('Недоступных вложений — ') + skipped[1] : t(message);
}
function translatePage() {
  document.documentElement.lang = lang;
  for (const update of staticText) update();
}
translatePage();

const token = $('meta[name=xdrop]').content;
const input = $('#url'), form = $('#form'), notice = $('#notice');
const submit = $('#submit'), files = $('#files'), result = $('#results');
const demo = $('#demo'), all = $('#all'), iconRef = el => el.querySelector('use');
let config = {}, post = null, cards = [], looking = false, running = false;
let quitting = false, stopped = false;
let multi = false, manual = false, draft = '', queueId = '', cancelling = false;
let reportId = '', reportPath = '', failedLinks = [];
const mode = $('#mode'), animation = $('#animation'), queue = $('#queue');
const lines = () => input.value.split(/\r?\n/).filter(line => line.trim());
const plurals = new Intl.PluralRules('ru');
function countText(n, one, few, many) {
  if (lang === 'en') return n + ' ' + t(n === 1 ? one : many);
  if (lang === 'zh-CN') return n + t(many);
  const form = plurals.select(n);
  return n + ' ' + (form === 'one' ? one : form === 'few' ? few : many);
}
const fileCount = n => countText(n, 'файл', 'файла', 'файлов');
function setMode(enabled) {
  multi = enabled;
  $('#filters').hidden = !enabled;
  $('#persistRow').hidden = !enabled;
  document.body.classList.toggle('multi', enabled);
  input.rows = enabled ? 5 : 1;
  input.placeholder = enabled ? t('Вставьте по одной ссылке на строку') : t('Ссылка на пост или список ссылок');
  $('#pageTitle').textContent = enabled ? t('Массовая загрузка') : t('Скачать медиа из X');
  $('#subtitle').textContent = enabled
    ? t('По одной ссылке на строку. Все вложения в лучшем доступном качестве.')
    : t('Видео, фото и GIF из открытых постов без входа в аккаунт');
  $('#options').hidden = !enabled;
  demo.hidden = enabled;
  mode.querySelector('span').textContent = enabled ? t('Один пост') : t('Несколько ссылок');
  iconRef(mode).setAttribute('href',enabled ? '#link' : '#list');
  iconRef(submit).setAttribute('href',enabled ? '#down' : '#find');
}

async function api(route, data = {}, keepalive = false) {
  let response;
  try {
    response = await fetch('/api/' + route, {
      method:'POST', headers:{'Content-Type':'application/json','X-XDrop-Token':token},
      body: JSON.stringify(data), cache:'no-store', keepalive
    });
  } catch {
    throw new Error(t('Нет связи с XDrop. Запустите приложение и обновите страницу.'));
  }
  if (response.status === 403) throw new Error(t('Сеанс завершён. Обновите страницу.'));
  let payload;
  try { payload = await response.json(); }
  catch { throw new Error(t('Не удалось получить полный ответ от XDrop. Проверьте, запущено ли приложение.')); }
  if (!response.ok) throw new Error(errorText(payload.error) || t('Не удалось выполнить запрос.'));
  return payload;
}
function routeBadge(route) {
  if (!route) return;
  const {mode,region,locked}=route;
  const blocked=locked || mode==='blocked' ||
    (route.rows && (mode==='fixed' && !route.rows.some(r=>r.id===route.fixed) ||
                    mode==='round' && !route.rows.some(r=>!region || r.country===region)));
  config.route={mode,region,locked:!!blocked};
  const badge=$('#routeBadge');
  const label=blocked ? t('Прокси недоступны') : mode==='round' ?
    t('Ротация')+(region ? ' · '+region : '') : mode==='fixed' ? t('Один прокси') : t('Напрямую');
  badge.querySelector('span').textContent=label;
  badge.hidden=false;
  badge.classList.toggle('blocked',!!blocked);
  $('#pxBtn').classList.toggle('using',mode!=='direct');
  badge.title=$('#pxBtn').title=t('Прокси')+' · '+label;
}
$('#routeBadge').onclick=()=>$('#pxBtn').click();
const kinds = Array.from(document.querySelectorAll('#filters input'));
const selectedKinds = () => kinds.filter(box => box.checked).map(box => box.value);
kinds.forEach(box => box.onchange = () => {
  if (!selectedKinds().length) {
    box.checked = true;
    say(t('Выберите хотя бы один тип медиа.'),'info');
  }
  sync();
});
$('#importTxt').onclick = () => $('#listFile').click();
$('#listFile').onchange = async event => {
  const [file] = event.target.files;
  event.target.value = '';
  if (!file || looking || quitting || stopped) return;
  feedback.resolve($('#operationProblem'),'txt');
  const revision=editorRevision;
  try {
    if (file.size > 1024*1024) throw new Error(t('Список больше 1 МиБ. Разделите его на части.'));
    const value = new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()).trim();
    if (!value || value.includes('\0')) throw new TypeError();
    if (looking || quitting || stopped || revision!==editorRevision) {
      if (!stopped) say(t('Черновик изменился. Повторите импорт TXT.'),'info');
      return;
    }
    const joined = [input.value.trim(),value].filter(Boolean).join('\n');
    if (new Blob([joined]).size > 1024*1024) throw new Error(t('Список больше 1 МиБ. Разделите его на части.'));
    input.value = joined;
    manual = true;
    edit();
    input.focus();
  } catch (e) { say(e instanceof TypeError ? t('Нужен непустой TXT в кодировке UTF-8.') : e.message,'error','txt'); }
};
function sync() {
  const locked = looking || quitting || stopped;
  const busy = locked || running;
  input.readOnly = locked;
  $('#clear').hidden = !input.value;
  $('#pasteBtn').hidden = !!input.value;
  for (const button of [$('#clear'),$('#pasteBtn'),$('#importTxt'),$('#persist'),...kinds,demo,mode,animation]) {
    button.disabled=locked;
  }
  for (const button of [submit,all,$('#settingsBtn'),$('#configureHistory'),$('#sortNote'),$('#changeFolder'),
                        $('#retryBatch'),$('#editFailed'),$('#editBatch'),$('#newBatch'),$('#restoreQueue'),$('#discardQueue')]) {
    button.disabled=busy;
    if (busy) {
      if (!button.hasAttribute('data-title')) button.dataset.title=button.title;
      button.title=running ? t('Сначала дождитесь завершения загрузки.') : t('Дождитесь ответа приложения.');
    } else if (button.hasAttribute('data-title')) {
      button.title=button.dataset.title;
      delete button.dataset.title;
    }
  }
  $('#quit').disabled=locked || running && !(queueId && lastReport?.paused && lastReport?.durable);
  homeButton.disabled=quitting || stopped;
  showWork();
  watchDraft();
  submit.classList.toggle('busy', looking);
  submit.querySelector('span').textContent = multi ? t('Скачать всё') : looking ? t('Ищу медиа…') : t('Найти медиа');
  if (multi) {
    input.rows = Math.min(8, Math.max(5, input.value.split('\n').length));
    $('#lineCount').textContent = countText(lines().length, 'ссылка', 'ссылки', 'ссылок');
  }
  $('#gifSetting').hidden = !config.ffmpeg || !selectedKinds().includes('gif');
  for (const card of cards) {
    card.save.disabled = busy && (!card.active || card.cancelled);
    card.select.disabled = busy || card.select.length < 2;
  }
}
function reset() {
  submittedRevision=-1;
  post = null;
  cards = [];
  files.replaceChildren();
  if (config.folder) displayFolder(config.folder);
  if (!result.hidden) pane('home',false);
  result.hidden = true;
  sync();
}
function edit() {
  ++editorRevision;
  feedback.resolve(notice,'lookup');
  if (input.value.trim()) fieldProblem(input,'#entryError');
  const expanded = manual || lines().length > 1;
  if (multi !== expanded) setMode(expanded);
  sync();
}
input.addEventListener('input', edit);
input.addEventListener('keydown', e => {
  if (e.key !== 'Enter' || e.isComposing || input.readOnly) return;
  if (e.ctrlKey || e.metaKey || (!multi && !e.shiftKey)) {
    e.preventDefault();
    // Holding Enter on the example moves focus here before keyup.
    if (!e.repeat && !running) form.requestSubmit();
  } else {
    manual = true;
    if (!multi) setMode(true);
  }
});
mode.onclick = () => {
  if (draft && input.value.trim() && !confirm(t('Объединить введённые ссылки с предыдущим списком?'))) return;
  manual = !multi;
  if (!manual) {
    draft = [draft,input.value].filter(value=>value.trim()).join('\n');
    input.value = '';
  } else if (draft) {
    input.value = [draft,input.value].filter(Boolean).join('\n');
    draft = '';
  }
  edit();
  input.focus();
};
$('#clear').onclick = () => {
  if ((multi || running) && input.value.trim() && !confirm(t('Очистить черновик?'))) return;
  input.value = '';
  edit();
  input.focus();
};
$('#pasteBtn').onclick = async () => {
  const revision=editorRevision;
  try {
    const txt = await navigator.clipboard.readText();
    if (!txt.trim()) throw new Error();
    if (quitting || stopped) return;
    if (looking || revision!==editorRevision) return say(t('Вы уже изменили черновик. Повторите вставку.'),'info');
    input.value = txt.trim();
    edit();
    input.focus();
  } catch {
    input.focus();
    say(t('Вставьте ссылку с помощью Ctrl + V или через меню поля ввода.'),'info');
  }
};
demo.onclick = () => {
  if (multi || looking || quitting || stopped) return;
  if (input.value.trim() && input.value !== demo.value &&
      !confirm(t('Заменить введённый текст примером?'))) return;
  input.value = demo.value;
  edit();
  input.focus();
  input.setSelectionRange(0,0);
};
form.onsubmit = async ev => {
  ev.preventDefault();
  if (looking || running || quitting || stopped) return;
  if (!input.value.trim()) {
    fieldProblem(input,'#entryError',t('Сначала вставьте ссылку на пост.'));
    input.focus();
    return;
  }
  fieldProblem(input,'#entryError');
  if (multi || lines().length > 1) return runBatch();
  looking = true;
  const turn=navigation, revision=editorRevision, link=input.value.trim();
  say();
  feedback.resolve($('#operationProblem'),'lookupService');
  sync();
  try {
    if (!config.folder) await configure();
    const found = await api('lookup', {link});
    if (stopped || revision!==editorRevision) return;
    post=found;
    submittedRevision=revision;
    render();
    if (turn===navigation) pane('result');
  } catch (e) {
    if (stopped || revision!==editorRevision) return;
    if (e.message===t('Вставьте ссылку на пост из X или Twitter, например x.com/user/status/123456.')) {
      fieldProblem(input,'#entryError',t('Проверьте ссылку на пост из X или Twitter.'));
    } else if (e.message===t('Пост недоступен. Проверьте ссылку и убедитесь, что пост открывается без входа в X.') ||
               e.message===t('Пост найден, но в нём нет доступных фото или прямых MP4. Проверьте ссылку на исходный пост.')) {
      feedback.show(notice,e.message,'error','lookup');
    } else say(e.message,'error','lookupService');
    if (turn===navigation) input.select();
  } finally { looking = false; sync(); }
};

function duration(secs) {
  const parts = [Math.floor(secs / 60) % 60, secs % 60];
  if (secs >= 3600) parts.unshift(Math.floor(secs / 3600));
  return parts.map((v, i) => String(v).padStart(i ? 2 : 1, '0')).join(':');
}
function bytes(n) {
  const power = n < 1024 ? 0 : Math.min(3, Math.floor(Math.log(n) / Math.log(1024)));
  return (n / 1024 ** power).toLocaleString(lang, {maximumFractionDigits:1}) +
    ' ' + [t('Б'),t('КБ'),t('МБ'),t('ГБ')][power];
}
