// Capturas del manual: maneja el Anonimizador (modo preview) con Edge sin ventana, por DevTools,
// y guarda cada pantalla en docs/manual/img/. Lo lanza generar.py; a mano:
//
//   node capturas.mjs <url del preview> <carpeta de ejemplos> <carpeta de salida> <perfil de Edge>
//
// Solo datos inventados (los de la carpeta de ejemplos). Solo se cierra el árbol de procesos que lanza
// este script: los demás Edge no se tocan.
// El perfil de Edge es FIJO y viene sembrado de generar.py (perfil_edge): con un perfil nuevo, Edge
// intenta entrar en Windows con una contraseña vacía para ver si la hay, eso cuenta como inicio de
// sesión fallido y 10 en 10 minutos bloquean la cuenta del usuario. No se crea ni se borra aquí.
// Anotaciones (números y recuadros) se pintan encima de la página antes de cada foto.
import { spawn, execFileSync } from 'node:child_process';
import { existsSync, readFileSync, writeFileSync, mkdirSync, rmSync } from 'node:fs';
import { join } from 'node:path';

const [BASE, EJEMPLOS, SALIDA, perfil] = process.argv.slice(2);
if (!BASE || !EJEMPLOS || !SALIDA || !perfil) { console.error('Uso: node capturas.mjs <url> <ejemplos> <salida> <perfil fijo sembrado>'); process.exit(1); }
if (!existsSync(join(perfil, 'Local State'))) { console.error('El perfil no está sembrado (falta su Local State): lánzalo desde generar.py.'); process.exit(1); }
const ANCHO = 1280, ALTO = 800, ESCALA = 2;
mkdirSync(SALIDA, { recursive: true });

const edge = [process.env['ProgramFiles(x86)'], process.env.ProgramFiles, process.env.LOCALAPPDATA]
  .filter(Boolean).map((d) => join(d, 'Microsoft', 'Edge', 'Application', 'msedge.exe')).find(existsSync);
if (!edge) { console.error('No encuentro msedge.exe.'); process.exit(1); }
try { rmSync(join(perfil, 'DevToolsActivePort'), { force: true }); } catch { /* no estaba */ }
const proceso = spawn(edge, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run', '--no-default-browser-check',
  '--disable-extensions', '--mute-audio', `--user-data-dir=${perfil}`, `--window-size=${ANCHO},${ALTO}`, '--remote-debugging-port=0', 'about:blank'],
  { stdio: 'ignore', windowsHide: true });
function recoger() {
  if (proceso.exitCode == null) { try { execFileSync('taskkill', ['/PID', String(proceso.pid), '/T', '/F'], { stdio: 'ignore' }); } catch { /* ya no está */ } }
}
const dormir = (ms) => new Promise((r) => setTimeout(r, ms));

let ws, n = 0;
const pendientes = new Map(), oyentes = new Map();
const cdp = (method, params = {}) => new Promise((ok, mal) => { const id = ++n; pendientes.set(id, { ok, mal, method }); ws.send(JSON.stringify({ id, method, params })); });

async function conectar() {
  const fichero = join(perfil, 'DevToolsActivePort');
  let puerto;
  for (let i = 0; i < 150 && !puerto; i++) { await dormir(100); try { puerto = readFileSync(fichero, 'utf8').split('\n')[0].trim(); } catch { /* aún no */ } }
  if (!puerto) throw new Error('Edge no abre DevTools.');
  const pagina = (await (await fetch(`http://127.0.0.1:${puerto}/json/list`)).json()).find((p) => p.type === 'page');
  ws = new WebSocket(pagina.webSocketDebuggerUrl);
  await new Promise((ok, mal) => { ws.onopen = ok; ws.onerror = () => mal(new Error('no conecta con DevTools')); });
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.id && pendientes.has(m.id)) { const p = pendientes.get(m.id); pendientes.delete(m.id); m.error ? p.mal(new Error(p.method + ': ' + m.error.message)) : p.ok(m.result); }
    else if (m.method && oyentes.has(m.method)) oyentes.get(m.method)(m.params);
  };
  await cdp('Page.enable');
  await cdp('Runtime.enable');
  await cdp('Emulation.setDeviceMetricsOverride', { width: ANCHO, height: ALTO, deviceScaleFactor: ESCALA, mobile: false });
  await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'light' }, { name: 'prefers-reduced-motion', value: 'reduce' }] });
  // Las descargas no se guardan en ningún sitio: solo interesa ver el botón.
  await cdp('Browser.setDownloadBehavior', { behavior: 'deny' }).catch(() => {});
}

// ---------------------------------------------------------------- utilidades sobre la página
async function js(expr) {
  const r = await cdp('Runtime.evaluate', { expression: `(async () => { ${expr} })()`, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error('JS: ' + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
  return r.result.value;
}
async function esperar(cond, que, tope = 30000) {
  const fin = Date.now() + tope;
  while (Date.now() < fin) { if (await js(`return !!(${cond});`)) return; await dormir(150); }
  throw new Error('No llega: ' + que);
}
async function abrir(ruta = '') {
  const cargada = new Promise((ok) => { oyentes.set('Page.loadEventFired', ok); setTimeout(ok, 20000); });
  await cdp('Page.navigate', { url: 'about:blank' });
  await cdp('Page.navigate', { url: `${BASE}/?tema=claro${ruta}` });
  await cargada;
  // Que no salga nada del tutorial por su cuenta en las capturas de uso normal
  await esperar(`document.querySelector('#inf-body') && !document.querySelector('#inf-body .spin') && document.querySelector('#inf-body').textContent.trim()`, 'programa listo');
  await dormir(300);
}
async function alto(h) {
  await cdp('Emulation.setDeviceMetricsOverride', { width: ANCHO, height: h, deviceScaleFactor: ESCALA, mobile: false });
  altoActual = h; await dormir(300);
}
let altoActual = ALTO;
async function subir(selector, fichero) {
  const { root } = await cdp('DOM.getDocument', { depth: -1 });
  const { nodeId } = await cdp('DOM.querySelector', { nodeId: root.nodeId, selector });
  await cdp('DOM.setFileInputFiles', { nodeId, files: [fichero] });
}
const clic = (sel) => js(`const e = document.querySelector(${JSON.stringify(sel)}); if (!e) throw new Error('no hay ' + ${JSON.stringify(sel)}); e.click();`);
const clicTexto = (sel, txt) => js(`const e = [...document.querySelectorAll(${JSON.stringify(sel)})].find((x) => x.textContent.includes(${JSON.stringify(txt)})); if (!e) throw new Error('no hay ' + ${JSON.stringify(txt)}); e.click();`);
async function escribir(sel, texto) {
  await js(`const e = document.querySelector(${JSON.stringify(sel)}); e.value = ${JSON.stringify(texto)}; e.dispatchEvent(new Event('input', { bubbles: true }));`);
}
const api = async (ruta, cuerpo) => {
  const r = await fetch(BASE + ruta, cuerpo ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cuerpo) } : {});
  if (!r.ok) throw new Error(`${ruta}: ${r.status} ${await r.text()}`);
  return r.json();
};

// Anotaciones encima de la página: {sel, n?, caja?, lado?: 'izq'|'der'|'arriba'|'abajo'|'dentro', texto?}
async function anotar(items) {
  await js(`
    window.scrollTo(0, 0);
    document.querySelectorAll('.manual-nota').forEach((x) => x.remove());
    const COLOR = '#d9480f';
    for (const it of ${JSON.stringify(items)}) {
      const els = [...document.querySelectorAll(it.sel)].filter((e) => e.getClientRects().length);
      const e = it.texto ? els.find((x) => x.textContent.includes(it.texto)) : els[it.i || 0];
      if (!e) throw new Error('anotar: no hay ' + it.sel + ' ' + (it.texto || ''));
      const r = e.getBoundingClientRect(), m = it.margen ?? 4;
      if (it.caja) {
        const c = document.createElement('div'); c.className = 'manual-nota';
        Object.assign(c.style, { position: 'fixed', left: (r.left - m) + 'px', top: (r.top - m) + 'px', width: (r.width + 2 * m) + 'px', height: (r.height + 2 * m) + 'px',
          border: '3px solid ' + COLOR, borderRadius: '10px', zIndex: 9998, pointerEvents: 'none' });
        document.body.appendChild(c);
      }
      if (it.n != null) {
        const b = document.createElement('div'); b.className = 'manual-nota'; b.textContent = it.n;
        const T = 30, lado = it.lado || 'izq';
        let x = r.left - T - 6, y = r.top + r.height / 2 - T / 2;
        if (lado === 'der') x = r.right + 6;
        if (lado === 'arriba') { x = r.left + r.width / 2 - T / 2; y = r.top - T - 6; }
        if (lado === 'abajo') { x = r.left + r.width / 2 - T / 2; y = r.bottom + 6; }
        if (lado === 'esquina') { x = r.left - T / 2 - m; y = r.top - T / 2 - m; }
        if (it.dx) x += it.dx; if (it.dy) y += it.dy;
        Object.assign(b.style, { position: 'fixed', left: x + 'px', top: y + 'px', width: T + 'px', height: T + 'px', borderRadius: '50%',
          background: COLOR, color: '#fff', font: '700 17px/30px system-ui, Segoe UI, sans-serif', textAlign: 'center', zIndex: 9999,
          boxShadow: '0 1px 4px rgba(0,0,0,.35)', border: '2px solid #fff', boxSizing: 'content-box' });
        document.body.appendChild(b);
      }
    }`);
}
const limpiarNotas = () => js(`document.querySelectorAll('.manual-nota').forEach((x) => x.remove());`);

// Foto: toda la ventana, o el rectángulo que abarca los selectores (+ margen), dentro de la ventana.
async function foto(nombre, selectores = null, margen = 12) {
  let clip = { x: 0, y: 0, width: ANCHO, height: ALTO, scale: 1 };
  if (selectores) {
    const r = await js(`
      window.scrollTo(0, 0);
      const rs = ${JSON.stringify(selectores)}.flatMap((s) => [...document.querySelectorAll(s)]).filter((e) => e.getClientRects().length).map((e) => e.getBoundingClientRect());
      if (!rs.length) throw new Error('foto: no hay ' + ${JSON.stringify(selectores.join(' '))});
      return { x: Math.min(...rs.map((r) => r.left)), y: Math.min(...rs.map((r) => r.top)), r: Math.max(...rs.map((r) => r.right)), b: Math.max(...rs.map((r) => r.bottom)) };`);
    const x = Math.max(0, r.x - margen), y = Math.max(0, r.y - margen);
    clip = { x, y, width: Math.min(ANCHO, r.r + margen) - x, height: Math.min(altoActual, r.b + margen) - y, scale: 1 };
    if (clip.width < 10 || clip.height < 10) throw new Error(`foto ${nombre}: lo que se quiere fotografiar está fuera de la ventana`);
  }
  await dormir(150);
  const { data } = await cdp('Page.captureScreenshot', { format: 'png', clip, captureBeyondViewport: false });
  writeFileSync(join(SALIDA, nombre + '.png'), Buffer.from(data, 'base64'));
  console.log('  ' + nombre + '.png');
}

// ---------------------------------------------------------------- escenas
// Solo dos pantallas: las instrucciones son mínimas y el resto se aprende con el tutorial.
const ej = (f) => join(EJEMPLOS, f);
const escenas = {};

// El primer arranque: «Preparando el programa…». El preview ya está listo, así que se le hace
// creer a la página que no (se intercepta /api/estado) para fotografiar ese momento.
escenas['arranque'] = async () => {
  const preparando = Buffer.from(JSON.stringify({ listo: false, error: null, descargas: null })).toString('base64');
  oyentes.set('Fetch.requestPaused', (p) => {
    const fingir = /\/api\/estado/.test(p.request.url);
    cdp(fingir ? 'Fetch.fulfillRequest' : 'Fetch.continueRequest', fingir
      ? { requestId: p.requestId, responseCode: 200, responseHeaders: [{ name: 'Content-Type', value: 'application/json' }], body: preparando }
      : { requestId: p.requestId }).catch(() => {});
  });
  await cdp('Fetch.enable', { patterns: [{ urlPattern: '*/api/*' }] });
  const cargada = new Promise((ok) => { oyentes.set('Page.loadEventFired', ok); setTimeout(ok, 20000); });
  await cdp('Page.navigate', { url: `${BASE}/?tema=claro` });
  await cargada;
  await esperar(`document.querySelector('#inf-body .spin')`, 'Preparando…');
  await dormir(600);
  await foto('arranque');
  await cdp('Fetch.disable');
  oyentes.delete('Fetch.requestPaused');
};

// Con el historial vacío: la tarjeta «¿Primera vez?» y el botón «¿Cómo funciona?»
escenas['tutorial-primera'] = async () => {
  await abrir();
  await esperar(`document.querySelector('.tut-offer')`, 'tarjeta ¿Primera vez?');
  await dormir(300);
  await anotar([{ sel: '.tut-offer', caja: true, margen: 4 }, { sel: '#tut-ayuda', caja: true, margen: 3 }]);
  await foto('tutorial-primera', ['.top', '.a-inf'], 10);
  await limpiarNotas();
};

// La pantalla principal con un informe cargado (con su código)
escenas['anon-cargado'] = async () => {
  await abrir();
  await subir('#anon-file', ej('Visita domicilio familia Pérez.docx'));
  await esperar(`document.querySelector('#doc mark.m') && document.querySelector('#cod-v')`, 'informe analizado');
  await dormir(300);
  await foto('anon-cargado');
};

// ---------------------------------------------------------------- en marcha
const tope = setTimeout(() => { console.error('Las capturas no acaban: se corta.'); recoger(); process.exit(1); }, 600000);
let fallo = null;
try {
  await conectar();
  for (const [nombre, f] of Object.entries(escenas)) {
    // las escenas van en orden: unas dependen de otras (el historial se va llenando)
    const t0 = Date.now();
    await f();
    console.log(`${nombre} (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
  }
} catch (e) { fallo = e; }
try { await Promise.race([cdp('Browser.close'), dormir(2000)]); } catch { /* se cierra abajo */ }
clearTimeout(tope);
recoger();
if (fallo) { console.error('ERROR: ' + fallo.message); process.exit(1); }
process.exit(0);
