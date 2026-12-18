// Strona ustawień: każda zmiana zapisuje się od razu (storage.sync – synchronizuje się między komputerami z tym samym kontem).
const api = globalThis.browser ?? chrome;
const t = k => api.i18n.getMessage(k);
const $ = id => document.getElementById(id);
document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n); });
document.title = 'MULTImediaTOOL – ' + t('optionsTitle');

// "https://www.Example.com/watch" -> "example.com"
const host = line => line.trim().toLowerCase().replace(/^[a-z]+:\/\//, '').replace(/^www\./, '').split(/[/?#:]/)[0];

function show(s) {
  $('enabled').checked = s.enabled;
  for (const k of ['format', 'style']) document.querySelector(`input[name=${k}][value="${s[k]}"]`).checked = true;
  $('quality').value = s.quality;
  $('corner').value = s.corner;
  $('off').value = s.off.join('\n');
  dim(s);
}

function dim(s) {
  $('more').classList.toggle('dim', !s.enabled);
  $('qrow').classList.toggle('dim', s.format !== 'video');  // jakość dotyczy tylko wideo
  // podgląd wyglądu przycisku dla wybranego formatu
  document.querySelectorAll('.pv').forEach(p => { mmtPaint(p, t, { ...s, style: p.dataset.style }); });
}

let flash;
async function save(part) {
  await api.storage.sync.set(part);
  dim(await api.storage.sync.get(MMT_DEFAULTS));
  $('saved').classList.add('flash');
  clearTimeout(flash); flash = setTimeout(() => $('saved').classList.remove('flash'), 900);
}

$('enabled').addEventListener('change', e => save({ enabled: e.target.checked }));
document.querySelectorAll('input[name=format], input[name=style]').forEach(r => r.addEventListener('change', () => save({ [r.name]: r.value })));
$('quality').addEventListener('change', e => save({ quality: e.target.value }));
$('corner').addEventListener('change', e => save({ corner: e.target.value }));
$('off').addEventListener('change', e => {
  const off = [...new Set(e.target.value.split('\n').map(host).filter(Boolean))];
  e.target.value = off.join('\n');
  save({ off });
});

async function check() {
  $('dot').className = 'dot'; $('status').textContent = '…';
  const r = await api.runtime.sendMessage({ ping: true }).catch(() => null);
  const on = Boolean(r && r.port);
  $('dot').className = 'dot ' + (on ? 'on' : 'off');
  $('status').textContent = on ? t('statusOn') : t('notRunning');
}
$('check').addEventListener('click', check);

api.storage.sync.get(MMT_DEFAULTS).then(show);
check();
