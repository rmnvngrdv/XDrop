'use strict';

$('#address').textContent = location.host;
configure().then(() => {
  if (config.batch && !running && !looking && !quitting && !stopped) runBatch(config.batch);
}).catch(e => say(e.message));
let pingSequence=0;
async function heartbeat() {
  if (quitting || stopped) return;
  const seq=++pingSequence;
  try {
    const view = galleryView;
    const state = await api('ping',view ? {galleryView:view} : {});
    if (seq!==pingSequence || quitting || stopped) return;
    $('.led').classList.remove('offline');
    $('.led + span').textContent=t('Локально');
    feedback.warning('#connectionWarning');
    routeBadge(state.route);
    if (state.folder !== config.folder) displayFolder(state.folder);
    syncGallery(view,state.gallery);
    if (!themeButton.disabled) { config.theme = state.theme; setTheme(state.theme); }
    if (!running && !looking && !document.querySelector('dialog[open]') &&
        (config.byAuthor !== state.byAuthor || config.history !== state.history ||
         config.currency !== state.currency || config.days !== state.days || lang !== state.language)) {
      Object.assign(config,state);
      lang = state.language;
      repaint();
    }
  }
  catch(e) {
    if (seq!==pingSequence || quitting || stopped) return;
    $('.led').classList.add('offline');
    $('.led + span').textContent=t('Нет связи');
    feedback.warning('#connectionWarning',e.message);
  }
}
setInterval(heartbeat,30000);
window.addEventListener('online',heartbeat);
sync();
