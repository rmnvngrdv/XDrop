'use strict';

$('#address').textContent = location.host;
configure().then(() => {
  if (config.batch && !running && !looking && !quitting && !stopped) runBatch(config.batch);
}).catch(e => say(e.message));
setInterval(async () => {
  if (quitting || stopped) return;
  try {
    const view = galleryView;
    const state = await api('ping',view ? {galleryView:view} : {});
    syncGallery(view,state.gallery);
    routeBadge(state.route);
    if (state.folder !== config.folder) displayFolder(state.folder);
    if (!themeButton.disabled) { config.theme = state.theme; setTheme(state.theme); }
    if (!running && !looking && !document.querySelector('dialog[open]') &&
        (config.byAuthor !== state.byAuthor || config.history !== state.history ||
         config.currency !== state.currency || config.days !== state.days || lang !== state.language)) {
      Object.assign(config,state);
      lang = state.language;
      repaint();
    }
  }
  catch(e) { if (!quitting && !stopped) { $('.led').classList.add('offline'); say(e.message); } }
}, 30000);
sync();
