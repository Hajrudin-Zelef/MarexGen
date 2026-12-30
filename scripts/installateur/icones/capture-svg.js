// capture-svg.js -- capture transparente d'une page de SVG via CDP.
// Usage : node capture-svg.js <url file://> <largeur> <hauteur> <sortie.png> [port]
// Chrome doit deja tourner avec --remote-debugging-port=<port> (defaut 9223).
// Sert seulement a generer-icones.py (maintenance, pas la fabrication).
const fs = require('fs');
(async () => {
  const [url, w, h, out, port] = process.argv.slice(2);
  const liste = await (await fetch(`http://127.0.0.1:${port || 9223}/json/list`)).json();
  const page = liste.find(t => t.type === 'page');
  if (!page) throw new Error('aucune page Chrome sur le port de debogage');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0;
  const enAttente = new Map();
  const envoyer = (method, params = {}) => new Promise((res, rej) => {
    const mid = ++id;
    enAttente.set(mid, { res, rej });
    ws.send(JSON.stringify({ id: mid, method, params }));
  });
  await new Promise(r => ws.onopen = r);
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.id && enAttente.has(m.id)) {
      const p = enAttente.get(m.id);
      enAttente.delete(m.id);
      if (m.error) p.rej(new Error(JSON.stringify(m.error))); else p.res(m.result);
    }
  };
  await envoyer('Page.enable');
  await envoyer('Emulation.setDeviceMetricsOverride',
    { width: +w, height: +h, deviceScaleFactor: 1, mobile: false });
  // Fond transparent : l'alpha des logos doit survivre a la capture.
  await envoyer('Emulation.setDefaultBackgroundColorOverride',
    { color: { r: 0, g: 0, b: 0, a: 0 } });
  await envoyer('Page.navigate', { url });
  await new Promise(r => setTimeout(r, 2500));
  const capture = await envoyer('Page.captureScreenshot',
    { format: 'png', captureBeyondViewport: true });
  fs.writeFileSync(out, Buffer.from(capture.data, 'base64'));
  console.log('capture :', out, fs.statSync(out).size, 'octets');
  process.exit(0);
})().catch(e => { console.error(e); process.exit(1); });
