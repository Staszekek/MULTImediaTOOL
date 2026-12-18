// Domyślne ustawienia rozszerzenia (wspólne dla przycisku na stronach i strony ustawień); zapis w storage.sync.
var MMT_DEFAULTS = { enabled: true, format: 'video', quality: '1080', corner: 'tl', style: 'full', off: [] };

// Wygląd przycisku: full = strzałka + "Pobierz MP4", icon = sama strzałka, text = sam napis.
// Strzałka to SVG (jak ikona i-down w programie): znak "⬇" na części systemów rysuje się jako kolorowe emoji.
// Style inline, bo przycisk trafia na cudze strony, a ich CSS (np. svg { fill: ... }) nie może go zmienić.
function mmtPaint(el, t, cfg) {
  const text = t({ video: 'button', audio: 'buttonAudio', text: 'buttonText' }[cfg.format] || 'button');
  const parts = [];
  if (cfg.style !== 'text') {
    const ns = 'http://www.w3.org/2000/svg', size = cfg.style === 'icon' ? 17 : 15;
    const svg = document.createElementNS(ns, 'svg'), path = document.createElementNS(ns, 'path');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.style.cssText = `display:inline-block;width:${size}px;height:${size}px;vertical-align:-2px;fill:none;stroke:currentColor;stroke-width:2.4;` +
      `stroke-linecap:round;stroke-linejoin:round;${cfg.style === 'icon' ? '' : 'margin-right:6px;'}`;
    path.setAttribute('d', 'M12 3v12M7 10l5 5 5-5M5 21h14');
    path.style.cssText = 'fill:none;stroke:inherit';
    svg.appendChild(path);
    parts.push(svg);
  }
  if (cfg.style !== 'icon') parts.push(document.createTextNode(text));
  el.replaceChildren(...parts);
  return text;  // podpowiedź / aria-label
}
