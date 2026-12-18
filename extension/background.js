// Przekazuje link do programu MULTImediaTOOL działającego na tym komputerze (port 8000, a gdy zajęty – kolejne).
const api = globalThis.browser ?? chrome;

async function findApp() {
  for (let port = 8000; port <= 8010; port++) {
    try {
      const r = await fetch(`http://127.0.0.1:${port}/api/version`);
      if ((await r.text()).startsWith('MULTImediaTOOL')) return port;
    } catch {}  // port zamknięty – następny
  }
  return null;
}

// kliknięcie ikony rozszerzenia otwiera ustawienia
api.action.onClicked.addListener(() => api.runtime.openOptionsPage());

api.runtime.onMessage.addListener((msg, sender, reply) => {
  (async () => {
    const port = await findApp();
    if (msg.ping) return reply({port});  // strona ustawień: czy program działa
    if (!port) return reply({ok: false, error: api.i18n.getMessage('notRunning')});
    const r = await fetch(`http://127.0.0.1:${port}/api/download`, {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({url: msg.url, format: msg.format || 'video', quality: msg.quality || '1080'}),  // program sam sprawdza wartości
    });
    reply(r.ok ? {ok: true} : {ok: false, error: (await r.text()).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 100)});
  })().catch(e => reply({ok: false, error: String(e)}));
  return true;  // odpowiedź przyjdzie później
});
