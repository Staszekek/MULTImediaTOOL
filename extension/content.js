// Przycisk "Pobierz MP4" w rogu filmu, gdy najedziesz na niego myszą; znika po 4 s bez ruchu.
(() => {
  if (location.hostname === '127.0.0.1' || location.hostname === 'localhost') return;  // nie w samym programie
  const api = globalThis.browser ?? chrome;
  const t = k => api.i18n.getMessage(k);  // napisy z _locales (pl / en wg języka przeglądarki)
  let cfg = MMT_DEFAULTS;
  const host = location.hostname.replace(/^www\./, '');
  const active = () => cfg.enabled && !cfg.off.some(d => host === d || host.endsWith('.' + d));
  const btn = document.createElement('button');
  btn.style.cssText = 'position:fixed;z-index:2147483647;display:none;padding:7px 12px;border:0;border-radius:8px;' +
    'background:#880015;color:#fff;font:600 13px system-ui,sans-serif;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.4)';
  let video = null, busy = false;

  // wygląd wg ustawień: czerwony pasek z ikonką / sama ikonka (okrągła) / sam napis
  function paint() {
    const title = mmtPaint(btn, t, cfg);
    btn.title = title; btn.setAttribute('aria-label', title);
    const icon = cfg.style === 'icon';
    btn.style.padding = icon ? '0' : '7px 12px';
    btn.style.width = btn.style.height = icon ? '34px' : '';
    btn.style.borderRadius = icon ? '50%' : '8px';
    btn.style.fontSize = icon ? '17px' : '13px';
  }
  paint();

  // link do konkretnego posta (serwisy społecznościowe mają wiele filmów na jednej stronie), inaczej adres strony
  function postUrl(v) {
    const post = v.closest('article');
    const a = post && (post.querySelector('a[href*="/status/"]:has(time)') ||
                       post.querySelector('a[href*="/status/"], a[href*="/p/"], a[href*="/reel/"], a[href*="/videos/"]'));
    return a ? a.href : location.href;
  }

  function place(x, y) {
    if (busy) return;
    if (!active()) { btn.style.display = 'none'; return; }
    // nakładki odtwarzaczy zasłaniają <video>, więc szukamy filmu pod kursorem po jego prostokącie
    const hit = [...document.querySelectorAll('video')].find(v => {
      const r = v.getBoundingClientRect();
      return r.width >= 200 && r.height >= 120 && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
    });
    video = hit || null;
    if (!video) { btn.style.display = 'none'; return; }
    const r = video.getBoundingClientRect();
    btn.style.display = 'block';  // najpierw widoczny, żeby znać jego rozmiar
    const right = cfg.corner[1] === 'r', bottom = cfg.corner[0] === 'b';
    const left = right ? r.right - btn.offsetWidth - 10 : r.left + 10, top = bottom ? r.bottom - btn.offsetHeight - 10 : r.top + 10;
    btn.style.left = Math.min(Math.max(left, 4), innerWidth - btn.offsetWidth - 4) + 'px';
    btn.style.top = Math.min(Math.max(top, 4), innerHeight - btn.offsetHeight - 4) + 'px';
  }

  let frame = 0, idle = 0;
  document.addEventListener('mousemove', e => {
    if (!e.isTrusted) return;  // ruch udawany przez skrypt strony
    if (!e.movementX && !e.movementY) return;  // mysz stoi – przeglądarka wysyła takie zdarzenie, gdy coś pod nią zniknie
    clearTimeout(idle);
    idle = setTimeout(() => { if (!busy) btn.style.display = 'none'; }, 4000);
    if (frame) return;
    frame = requestAnimationFrame(() => { frame = 0; place(e.clientX, e.clientY); });
  }, {passive: true});

  btn.addEventListener('click', async e => {
    if (!e.isTrusted) return;  // kliknięcie udawane przez skrypt strony nie pobiera
    e.preventDefault(); e.stopPropagation();
    if (!video || busy) return;
    busy = true;
    btn.textContent = '…';
    let res;
    try { res = await api.runtime.sendMessage({url: postUrl(video), format: cfg.format, quality: cfg.quality}); } catch (err) { res = {ok: false, error: String(err)}; }
    Object.assign(btn.style, {width: '', height: '', padding: '7px 12px', borderRadius: '8px', fontSize: '13px'});  // komunikat nie mieści się w kółku
    btn.textContent = res && res.ok ? t('added') : '✕ ' + ((res && res.error) || t('error'));
    setTimeout(() => { busy = false; paint(); btn.style.display = 'none'; }, 2500);
  }, true);

  // ustawienia ze strony opcji; zmiana działa od razu, bez odświeżania kart
  api.storage.sync.get(MMT_DEFAULTS).then(s => { cfg = s; if (!busy) paint(); });
  api.storage.onChanged.addListener(() => api.storage.sync.get(MMT_DEFAULTS).then(s => { cfg = s; if (!busy) paint(); }));

  (document.body || document.documentElement).appendChild(btn);
})();
