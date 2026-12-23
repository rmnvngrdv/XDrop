'use strict';

function render() {
  document.body.classList.add('found');
  result.hidden = false;
  $('#author').textContent = post.author;
  $('#handle').textContent = '@' + post.handle;
  $('#openPost').href = 'https://x.com/' + post.handle + '/status/' + post.ident;
  $('#description').textContent = post.text;
  const n = post.items.length;
  $('#count').textContent = fileCount(n);
  all.hidden = n < 2;
  files.replaceChildren();
  cards = post.items.map(makeCard);
  showLayout();
  $('#source').textContent = t('Данные поста получены через ') + post.service +
    (post.skipped ? t('. Недоступных вложений — ') + post.skipped : '');
  window.scrollTo(0,0);
}
function makeCard(item, i) {
  const el = $('#fileTemplate').content.firstElementChild.cloneNode(true);
  const local = s => el.querySelector(s);
  const card = {i, el, active:false, job:null, cancelled:false, save:local('.save'),
    feedback:local('.feedback'), select:local('select'), progress:local('progress')};
  const isPhoto = item.kind === 'photo';
  const name = {photo:t('Фото'),video:t('Видео'),gif:t('Анимация')}[item.kind];
  local('h3').textContent = name + (post.items.length > 1 ? ' ' + (i+1) : '');
  const tag = local('.tag');
  tag.textContent = item.options[0].ext.toUpperCase();
  if (item.thumb) {
    local('img').onerror = function(){ this.hidden = true; };
    local('img').src = '/thumb/' + post.key + '/' + i + '/0';
  } else local('img').hidden = true;
  if (isPhoto) iconRef(local('.play')).setAttribute('href', '#expand');
  if (item.duration) local('.duration').textContent = duration(item.duration);
  else local('.duration').hidden = true;
  local('.thumbnail').onclick = () => preview(card, item);
  for (const [q, opt] of item.options.entries()) {
    const dims = opt.width && opt.height ? opt.width + ' × ' + opt.height : '';
    let label = dims || t('Исходный файл');
    if (isPhoto) label = t('Оригинал') + (dims ? ' · ' + dims : '');
    else if (item.kind === 'gif') label = 'MP4 · ' + (dims || t('Исходный файл'));
    else if (!q && dims && item.options.length > 1) label += t(' · Макс.');
    card.select.add(new Option(label, String(q)));
  }
  if (item.kind === 'video' && config.ffmpeg) card.select.add(new Option(t('Только звук · MP3'), 'mp3'));
  if (item.kind === 'gif' && config.ffmpeg) {
    card.select.add(new Option(t('GIF · Зацикленный'), 'gif'));
    card.select.value = 'gif';
    tag.textContent = 'GIF';
  }
  if (item.kind === 'gif' && !config.ffmpeg) {
    card.feedback.textContent = t('Для формата .gif установите FFmpeg и перезапустите XDrop.');
  }
  card.select.setAttribute('aria-readonly', String(card.select.length === 1));
  card.select.onchange = () => {
    tag.textContent = ['gif','mp3'].includes(card.select.value) ? card.select.value.toUpperCase() : item.options[0].ext.toUpperCase();
    card.feedback.replaceChildren();
    card.saved = null;
    setSave(card, t('Скачать'), 'down');
  };
  card.save.onclick = () => card.active ? cancel(card) : download([card]);
  files.append(el);
  return card;
}

function preview(card, item) {
  const player = $('#player');
  const media = document.createElement(item.kind === 'photo' ? 'img' : 'video');
  if (item.kind !== 'photo') {
    media.controls = true;
    media.autoplay = true;
    media.loop = item.kind === 'gif';
    media.playsInline = true;
  } else media.alt = t('Предпросмотр фото');
  const q = Number(card.select.value) || 0;
  media.onerror = () => {
    if (media.parentNode!==player) return;
    const p = document.createElement('p');
    p.textContent = t('Предпросмотр недоступен. Попробуйте скачать файл.');
    player.replaceChildren(p);
  };
  player.replaceChildren(media);
  media.src = '/view/' + post.key + '/' + card.i + '/' + q;
  $('#preview').showModal();
}
function clearPlayer() {
  const image = $('#player img');
  if (image) {
    image.onerror = null;
    image.removeAttribute('src');
  }
  const media = $('#player video, #player audio');
  if (media) {
    media.onerror = null;
    media.pause();
    media.removeAttribute('src');
    media.load();
  }
  $('#player').replaceChildren();
}
$('#preview').onclose = () => { if (!$('#preview').open) clearPlayer(); };
function setSave(c, name, icon) {
  c.save.querySelector('span').textContent = name;
  iconRef(c.save).setAttribute('href','#' + icon);
  c.save.classList.toggle('cancel', icon === 'close');
}
async function cancel(c) {
  c.cancelled = true;
  c.save.disabled = true;
  c.feedback.textContent = t('Останавливаю…');
  if (c.job) {
    try { await api('cancel',{job:c.job}); } catch (e) { say(e.message); }
  }
}
function savedFeedback(c,r,job) {
  c.saved = r;
  c.savedId = job;
  c.grouped = config.byAuthor;
  setSave(c, t('Проверить'), 'ok');
  const open = document.createElement('button');
  open.textContent = t('Открыть папку');
  open.onclick = async () => {
    try { await api('folder',{job}); } catch(e) { say(e.message); }
  };
  c.feedback.textContent = (r.stage === 'existing' ? t('Уже в папке · ') : t('Сохранено · ')) + bytes(r.size) + ' · ';
  c.feedback.title = r.filename;
  c.feedback.append(open);
  if (r.warning) c.feedback.append(' · '+errorText(r.warning));
}
async function transfer(c) {
  c.saved = null;
  c.active = true;
  c.cancelled = false;
  c.save.disabled = false;
  c.progress.hidden = false;
  c.progress.removeAttribute('value');
  c.feedback.classList.remove('error');
  c.feedback.textContent = t('Соединяюсь с X…');
  setSave(c, t('Отмена'), 'close');
  try {
    const {job} = await api('save', {folder:config.folder,byAuthor:!!config.byAuthor,key:post.key, i:c.i, q:Number(c.select.value) || 0,
                                    convert:['gif','mp3'].includes(c.select.value) ? c.select.value : null});
    c.job = job;
    if (c.cancelled) await api('cancel', {job});
    while (!stopped) {
      const r = await api('progress',{job});
      if (r.stage === 'done' || r.stage === 'existing') {
        savedFeedback(c,r,job);
        return;
      }
      if (r.stage === 'error' || r.stage === 'cancelled') throw new Error(errorText(r.message));
      if (!c.cancelled && r.stage === 'saving') {
        c.feedback.textContent = bytes(r.size) + (r.total ? t(' из ') + bytes(r.total) : '');
        if (r.total) { c.progress.max = r.total; c.progress.value = r.size; }
      }
      if (!c.cancelled && r.stage === 'retry') {
        c.progress.removeAttribute('value');
        c.feedback.textContent = retryText(r);
      }
      if (!c.cancelled && r.stage === 'checking') {
        c.progress.removeAttribute('value');
        c.feedback.textContent = t('Проверяю файл…');
      }
      if (!c.cancelled && r.stage === 'converting') {
        c.progress.removeAttribute('value');
        c.feedback.textContent = r.fmt === 'gif' ? t('Создаю GIF…') : t('Извлекаю звук…');
      }
      await new Promise(resolve => setTimeout(resolve, 350));
    }
  } catch(e) {
    c.feedback.classList.toggle('error', !c.cancelled);
    c.feedback.textContent = e.message;
    setSave(c, t('Скачать'), 'down');
  } finally {
    c.active = false;
    c.job = null;
    c.progress.hidden = true;
    c.save.disabled = true;
  }
}
async function download(batch) {
  if (running || looking) return;
  running = true;
  sync();
  say();
  try {
    for (const c of batch) {
      await transfer(c);
      if (c.cancelled) break;
    }
  } finally { running = false; sync(); }
}
all.onclick = () => download(cards);
