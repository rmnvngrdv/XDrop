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
  if (enabled) showExample(false);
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
  } else say();
  sync();
});
$('#importTxt').onclick = () => $('#listFile').click();
$('#listFile').onchange = async event => {
  const [file] = event.target.files;
  event.target.value = '';
  if (!file || looking || running) return;
  try {
    if (file.size > 1024*1024) throw new Error(t('Список больше 1 МиБ. Разделите его на части.'));
    const value = new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()).trim();
    if (!value || value.includes('\0')) throw new TypeError();
    if (looking || running || stopped) return;
    const joined = [input.value.trim(),value].filter(Boolean).join('\n');
    if (new Blob([joined]).size > 1024*1024) throw new Error(t('Список больше 1 МиБ. Разделите его на части.'));
    input.value = joined;
    manual = true;
    edit();
    input.focus();
  } catch (e) { say(e instanceof TypeError ? t('Нужен непустой TXT в кодировке UTF-8.') : e.message); }
};
function sync() {
  const busy = looking || running || quitting;
  input.readOnly = busy;
  $('#clear').hidden = !input.value;
  $('#pasteBtn').hidden = !!input.value;
  for (const button of [$('#clear'), $('#pasteBtn'), $('#importTxt'), $('#persist'), ...kinds, submit, demo, all, mode, animation, $('#quit'), $('#settingsBtn'), $('#configureHistory'), $('#sortNote'), $('#changeFolder'), $('#retryBatch'), $('#editFailed'), $('#editBatch'), $('#newBatch')]) button.disabled = busy;
  submit.classList.toggle('busy', looking);
  submit.querySelector('span').textContent = multi ? t('Скачать всё') : looking ? t('Ищу медиа…') : t('Найти медиа');
  if (multi) {
    input.rows = Math.min(8, Math.max(5, input.value.split('\n').length));
    $('#lineCount').textContent = countText(lines().length, 'ссылка', 'ссылки', 'ссылок');
  }
  $('#gifSetting').hidden = !config.ffmpeg || !selectedKinds().includes('gif');
  for (const card of cards) {
    card.save.disabled = busy && !card.active;
    card.select.disabled = busy || card.select.length < 2;
  }
}
function reset() {
  post = null;
  cards = [];
  files.replaceChildren();
  if (config.folder) displayFolder(config.folder);
  document.body.classList.remove('found');
  result.hidden = true;
  say();
  sync();
}
function edit() {
  showExample(false);
  if (input.value.trim()) fieldProblem(input,'#entryError');
  if (post) reset();
  const expanded = manual || lines().length > 1;
  if (multi !== expanded) setMode(expanded);
  say();
  sync();
}
input.addEventListener('input', edit);
input.addEventListener('keydown', e => {
  if (e.key !== 'Enter' || e.isComposing || input.readOnly) return;
  if (e.ctrlKey || e.metaKey || (!multi && !e.shiftKey)) {
    e.preventDefault();
    form.requestSubmit();
  } else {
    manual = true;
    if (!multi) setMode(true);
  }
});
mode.onclick = () => {
  manual = !multi;
  if (!manual) {
    draft = input.value;
    input.value = '';
  } else if (!input.value && draft) {
    input.value = draft;
    draft = '';
  }
  edit();
  input.focus();
};
$('#clear').onclick = () => {
  input.value = '';
  draft = '';
  edit();
  input.focus();
};
$('#pasteBtn').onclick = async () => {
  try {
    const txt = await navigator.clipboard.readText();
    if (!txt.trim()) throw new Error();
    if (looking || running) return;
    input.value = txt.trim();
    edit();
    input.focus();
  } catch {
    input.focus();
    say(t('Вставьте ссылку с помощью Ctrl + V или через меню поля ввода.'),'info');
  }
};
function showExample(visible) {
  if (visible) fieldProblem(input,'#entryError');
  $('#sampleLink').hidden = !visible;
  demo.setAttribute('aria-expanded', String(visible));
}
demo.onclick = () => showExample($('#sampleLink').hidden);
form.onsubmit = async ev => {
  showExample(false);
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
  say();
  sync();
  try {
    if (!config.folder) await configure();
    post = await api('lookup', {link:input.value.trim()});
    render();
  } catch (e) {
    reset();
    if (e.message===t('Вставьте ссылку на пост из X или Twitter, например x.com/user/status/123456.')) {
      fieldProblem(input,'#entryError',t('Проверьте ссылку на пост из X или Twitter.'));
    } else say(e.message);
    input.select();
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
