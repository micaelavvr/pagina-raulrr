/* Prueba con DOM simulado: garantiza que solo cambien los 12 src y no los botones. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const config = JSON.parse(fs.readFileSync(path.join(root, 'config/canales.json'), 'utf8'));
const cards = config.channels.map((channel) => {
  const button = { textContent: '📺 ' + channel.match_labels[0], href: channel.channel_url };
  const iframe = { src: 'https://www.youtube-nocookie.com/embed/xxxxxxxxxxx?rel=0', title: 'Anterior' };
  return {
    button,
    iframe,
    querySelector(selector) {
      return selector === 'a.channel-button' ? this.button : selector === 'iframe' ? this.iframe : null;
    }
  };
});
cards.push({
  iframe: { src: 'https://example.com/no-cambiar' },
  button: { textContent: 'Canal Extra' },
  querySelector(sel) { return sel === 'iframe' ? this.iframe : this.button; }
});
const videos = Object.fromEntries(config.channels.map((ch, index) => [
  ch.key,
  { video_id: String(index).padStart(11, '0'), title: 'Video nuevo ' + ch.name }
]));
const sandbox = {
  document: { readyState: 'complete', querySelectorAll(selector) {
    assert.equal(selector, '.channel-card');
    return cards;
  } },
  fetch: async () => ({ ok: true, json: async () => ({ channels: videos }) }),
  console
};
vm.runInNewContext(fs.readFileSync(path.join(root, 'js/videos-auto.js'), 'utf8'), sandbox);
setImmediate(() => {
  for (let i = 0; i < 12; i++) {
    assert.ok(cards[i].iframe.src.includes(videos[config.channels[i].key].video_id));
    assert.ok(cards[i].iframe.title.includes('Video nuevo'));
    assert.equal(cards[i].button.href, config.channels[i].channel_url);
  }
  assert.equal(cards[12].iframe.src, 'https://example.com/no-cambiar');
  console.log('Frontend OK: 12 iframes actualizados, 12 botones intactos, tarjetas ajenas intactas.');
});
