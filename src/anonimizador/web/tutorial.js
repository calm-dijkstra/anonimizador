/* Anonimizador: modo tutorial. Recorrido guiado con globos anclados a la interfaz real.
 *
 * Caja de arena: mientras dura, cada petición lleva «X-Tutorial: 1» (app.js) y el servidor usa un
 * historial y unos ajustes en memoria, vacíos. Al salir se descartan y la pantalla vuelve a como
 * estaba. Ver docs/contrato.md, «Modo tutorial».
 */
'use strict';

document.addEventListener('DOMContentLoaded', () => {
const X = window.__anon;
if (!X) return;
const { A, R, H, S, TUT } = X;
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const espera = (ms) => new Promise((ok) => setTimeout(ok, ms));
const movil = () => matchMedia('(max-width: 600px)').matches;
const anchas = () => matchMedia('(min-width: 1180px) and (min-height: 600px)').matches;

const INFORME_URL = 'tutorial/informe-ejemplo.docx';
const INFORME_NOMBRE = 'Informe social de seguimiento (ejemplo).docx';
const DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
const EMPRESA = 'Limpiezas Brillante';   // no se detecta solo: se tapa a mano
const PERRO = 'Canelo';                  // se marca como persona y no lo es: se quita la marca
const ICO_OK = '<svg class="i" viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg>';

// Estado del recorrido
const T = {
  paso: 0, despedida: false, guardado: null, firma: '', destino: null,
  respuesta: null, respErr: '', copiadaResp: false,
  modosVistos: new Set(), llevadoRest: false, vioHist: false,
  ocupado: new Set(),   // tareas que se están haciendo «por mí»
};

/* ======================= Utilidades sobre la interfaz real ======================= */
function hasta(cond, ms = 15000) {
  return new Promise((ok) => {
    const t0 = Date.now();
    (function mira() { if (cond() || Date.now() - t0 > ms) ok(cond()); else setTimeout(mira, 120); })();
  });
}
async function cargarEjemplo() {
  if (A.doc && A.doc.nombre === INFORME_NOMBRE) return;
  const r = await fetch(INFORME_URL, { cache: 'no-store' });
  const b = await r.blob();
  await X.analizar({ archivo: new File([b], INFORME_NOMBRE, { type: DOCX }) });
}
async function asegurarInforme() { if (!A.doc && !A.cargando) await cargarEjemplo(); await hasta(() => !!A.doc && !A.cargando); }
async function asegurarAnonimizado() {
  await asegurarInforme();
  if (!A.hecho && A.doc) { try { await X.anonimizar(); } catch (e) { /* lo enseña el paso 6 */ } }
}
const datoPorValor = (v) => A.doc && (A.doc.datos || []).find((d) => d.valor === v);
const enciende = (h) => !A.offEnt.has(h.dato_id) && !A.offOcc.has(h.inicio + '-' + h.fin);
function perroQuitado() {
  const d = datoPorValor(PERRO);
  return !d || !A.hall.some((h) => h.dato_id === d.id && enciende(h));
}
function empresaTapada() {
  if (!A.doc) return false;
  const t = A.doc.texto; let i = t.indexOf(EMPRESA), alguna = false;
  while (i >= 0) {
    alguna = true;
    const f = i + EMPRESA.length;
    if (!A.hall.some((h) => enciende(h) && h.inicio <= i && h.fin >= f)) return false;
    i = t.indexOf(EMPRESA, f);
  }
  return alguna;
}
// Rectángulo de un texto suelto dentro del informe (para anclar el globo a «Limpiezas Brillante»)
function rangoDeTexto(raiz, buscado) {
  if (!raiz) return null;
  const w = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const i = n.data.indexOf(buscado);
    if (i >= 0 && !n.parentElement.closest('mark')) {
      const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + buscado.length);
      return { getBoundingClientRect: () => r.getBoundingClientRect(), scrollIntoView: (o) => n.parentElement.scrollIntoView(o) };
    }
  }
  return null;
}
const avisosAbiertos = () => $$('#hoja-rest .bal.aviso:not(.done)').length;
const codigo = () => (A.doc && (A.doc.previo && A.dup !== 'new' ? A.doc.previo.codigo : A.doc.codigo)) || 'K7Q';
const etq = (tipo) => `[${codigo()}-${tipo}_1]`;
const txt = (x) => (typeof x === 'function' ? x() : x);

/* ======================= Los pasos ======================= */
// tareas: { texto, hecha(), hazlo(), boton? (acción principal en vez de «Hazlo por mí»), auto? (se marca sola), destino?() }
const PASOS = [
  {
    titulo: 'Bienvenida',
    texto: `<p>Este programa <b>tapa los datos personales</b> de un informe (nombres, DNI, direcciones, teléfonos…) para que puedas pedir ayuda a una IA sin darle esos datos.</p>
      <p>Cuando la IA te contesta, el programa <b>vuelve a poner cada dato real en su sitio</b>.</p>
      <p>Vamos a hacerlo una vez con un informe inventado. Nada de lo que hagas se guarda ni se puede estropear.</p>`,
    destino: () => null,
    modo: 'anon',
  },
  {
    titulo: 'Abre un informe',
    texto: '<p>Normalmente arrastrarías aquí tu informe de Word, o pulsarías «Elegir archivo». Hoy usamos uno de ejemplo, con datos inventados.</p>',
    destino: () => $('#doc-card'),
    modo: 'anon', zona: () => $('.a-pan'),
    tareas: [{ texto: 'Carga el informe de ejemplo', boton: 'Cargar el informe de ejemplo', hecha: () => !!A.doc && !A.cargando, hazlo: cargarEjemplo }],
  },
  {
    titulo: 'Mira lo que ha marcado',
    texto: `<p>Cada color es un tipo de dato: <span class="tk t-persona">personas</span>, <span class="tk t-direccion">direcciones</span>, <span class="tk t-dni">DNI</span>, <span class="tk t-telefono">teléfonos</span>…</p>
      <p>En <b>Datos detectados</b> tienes todo lo encontrado, por tipos. Arriba del informe, <b>Datos reales</b> y <b>Cómo quedará</b> te enseñan el antes y el después.</p>
      <p>Si el Word trae cambios marcados o comentarios, también se ven (al margen) y también se tapan.</p>`,
    destino: () => $('.a-pan'),
    modo: 'anon', antes: asegurarInforme,
  },
  {
    titulo: 'Corrige lo que haga falta',
    texto: '<p>El programa ayuda, pero no es perfecto: <b>revisa siempre lo marcado</b>.</p>',
    modo: 'anon', antes: asegurarInforme, colocar: ['top', 'bottom', 'right', 'left'], zona: () => $('.a-pan'),
    destino: () => $('#doc-card'),
    tareas: [
      {
        texto: `<b>${PERRO}</b> es el perro, no una persona. Pulsa su marca en el informe y elige «Quitar esta marca».`,
        hecha: perroQuitado,
        hazlo: async () => { const d = datoPorValor(PERRO); if (d) { A.offEnt.add(d.id); X.cambiado(); } },
        destino: () => { const d = datoPorValor(PERRO); return d ? $(`#doc mark[data-ent="${CSS.escape(d.id)}"]`) : null; },
      },
      {
        texto: `La empresa donde trabaja, <b>${EMPRESA}</b>, no se ha tapado. Selecciónala con el ratón (o con el dedo), pulsa «Tapar esto también» y elige «Centro u organización».`,
        hecha: empresaTapada,
        hazlo: async () => { try { await X.taparAMano(EMPRESA, 'CENTRO'); } catch (e) { await X.taparAMano(EMPRESA, 'OTRO'); } },
        destino: () => rangoDeTexto($('#doc'), EMPRESA),
      },
    ],
  },
  {
    titulo: 'Elige cómo se sustituye',
    texto: () => `<p><b>Etiquetas numeradas</b> pone ${esc(etq('PERSONA'))}, ${esc(etq('DNI'))}…: es lo más seguro al restaurar. Las tres letras del principio son el <b>código del informe</b> (lo ves en el paso 1).</p>
      <p><b>Nombres inventados</b> pone nombres y calles de mentira: la IA lo lee más natural.</p>`,
    destino: () => $('.a-met'),
    modo: 'anon', antes: asegurarInforme, zona: () => $('.a-pan'),
    alEntrar: () => { T.modosVistos = new Set([A.modo]); },
    tareas: [{
      texto: 'Pulsa las dos opciones y mira cómo cambia el informe. Quédate con la que prefieras.',
      hecha: () => T.modosVistos.size > 1,
      hazlo: async () => { const otro = A.modo === 'etiquetas' ? 'seudonimos' : 'etiquetas'; $(`.opt[data-modo="${otro}"]`).click(); },
    }],
  },
  {
    titulo: 'Llévatelo a la IA',
    texto: '<p>Copia el texto anonimizado o descarga el Word. <b>Esto es lo único que debe salir del programa</b>: el original no se copia nunca.</p>',
    destino: () => $('.a-act'),
    modo: 'anon', antes: asegurarInforme, zona: () => $('.a-pan'),
    tareas: [{
      texto: 'Pulsa «Copiar texto anonimizado» o «Descargar Word anonimizado».',
      hecha: () => !!A.hecho,
      hazlo: async () => { $('#copy-anon').click(); await hasta(() => !!A.hecho || !!$('#act-err .err')); },
    }],
  },
  {
    titulo: 'Ahora lo pegarías en la IA',
    texto: `<p>En la vida real abrirías la IA que uses, pegarías el texto y le pedirías lo que necesites: «mejora la redacción», «propón objetivos»…</p>
      <p>Aquí no hace falta: el programa se inventa una respuesta como la que te daría.</p>`,
    destino: () => null,
    modo: 'anon', antes: asegurarAnonimizado,
    tareas: [{ texto: 'Pide la respuesta de la IA', boton: 'Simular la respuesta de la IA', hecha: () => !!T.respuesta, hazlo: simular }],
    extra: () => T.respuesta
      ? `<p class="tut-ok">${ICO_OK}<span>La IA ha contestado${T.copiadaResp ? '. Su respuesta ya está copiada' : ''}. Así empieza:</span></p><div class="tut-prev">${esc(T.respuesta.slice(0, 600))}…</div>`
      : T.respErr ? `<div class="err" role="alert"><span>${esc(T.respErr)}</span></div>` : '',
  },
  {
    titulo: 'Restaura la respuesta',
    texto: '<p>Con la respuesta de la IA, vas a <b>2. Restaurar</b>.</p>',
    modo: 'rest', antes: async () => { await asegurarAnonimizado(); if (!T.respuesta) await simular(); },
    zona: () => $('.a-tab'),
    tareas: [
      {
        texto: 'Pega la respuesta en el recuadro (Ctrl+V). También podrías arrastrar el Word que te dé la IA.',
        hecha: () => R.respuesta_id != null || R.buscando,
        hazlo: async () => { const ia = $('#ia'); ia.value = T.respuesta || ''; ia.dispatchEvent(new Event('input', { bubbles: true })); await hasta(() => R.respuesta_id != null, 8000); },
        destino: () => $('#ia-card'),
      },
      {
        texto: () => (A.hecho && A.hecho.modo === 'seudonimos'
          ? 'Mira el paso 2: el programa encuentra solo de qué informe viene, por los nombres inventados.'
          : `Mira el paso 2: las etiquetas llevan el código del informe (${esc(codigo())}), así que el programa sabe sin dudas de qué informe viene.`),
        auto: true,
        hecha: () => !!R.resultado && X.effective() != null,
        destino: () => $('.a-sel'),
      },
      {
        texto: 'Sale un aviso, al margen del texto: la IA ha escrito un dato a su manera. Pulsa «Sustituir por…» para arreglarlo.',
        hecha: () => !!R.resultado && !R.restaurando && (R.hechas.length > 0 || R.ignored.size > 0) && !avisosAbiertos(),
        hazlo: async () => {
          await hasta(() => !!R.resultado && !R.restaurando, 10000);   // la restauración puede seguir en marcha
          const b = $('#hoja-rest [data-fix]') || $('#hoja-rest [data-ign]'); if (b) b.click();
          await espera(50); await hasta(() => !R.restaurando, 8000);
        },
        destino: () => $('#hoja-rest .bal.aviso:not(.done)') || $('#hoja-rest .bal.aviso') || $('.a-res'),
      },
    ],
  },
  {
    titulo: 'Llévate el resultado',
    texto: '<p>El texto ya tiene los datos reales. Revísalo y llévatelo a tu documento.</p>',
    modo: 'rest', antes: async () => { if (!R.resultado) { await PASOS[7].antes(); for (const t of PASOS[7].tareas) if (!t.hecha() && t.hazlo) await t.hazlo(); } },
    alEntrar: () => { T.vioHist = X.modo() === 'hist'; },
    zona: () => (X.modo() === 'hist' ? $('.a-hd') : $('.a-tab')),
    tareas: [
      {
        texto: 'Pulsa «Copiar texto restaurado» o «Descargar Word restaurado».',
        hecha: () => T.llevadoRest,
        hazlo: async () => { if (X.modo() !== 'rest') X.setMode('rest'); $('#copy-rest').click(); T.llevadoRest = true; },
        destino: () => (X.modo() === 'rest' ? $('.a-act2') : null),
      },
      {
        texto: 'Abre <b>3. Historial</b>: ahí queda cada informe con su tabla, para restaurar más respuestas otro día.',
        hecha: () => T.vioHist,
        hazlo: async () => { X.setMode('hist'); T.vioHist = true; },
        destino: () => (X.modo() === 'hist' ? $('.a-hl') : $('#tab-hist')),
      },
    ],
  },
];
const DESPEDIDA = {
  titulo: '¡Ya sabes hacerlo!',
  texto: `<ul class="tut-consejos">
      <li><b>Revisa siempre lo marcado</b> antes de copiar: el programa puede pasar algo por alto.</li>
      <li><b>No es anonimato total:</b> la edad, el barrio o lo que cuenta el informe pueden delatar a alguien. Quita lo que la IA no necesite.</li>
      <li><b>Para los datos reales, usa solo este programa:</b> copia siempre el texto anonimizado, nunca el original.</li>
    </ul>
    <p class="muted small">Puedes repetir el recorrido cuando quieras con «¿Cómo funciona?», arriba.</p>`,
  destino: () => null,
};

async function simular() {
  T.respErr = '';
  try {
    await asegurarAnonimizado();
    if (!A.hecho) throw new Error('sin anonimizar');
    const r = await X.api('/api/tutorial/respuesta', { method: 'POST', json: { informe_id: A.hecho.informe_id } });
    T.respuesta = r.texto;
    try { await X.copiar(r.texto); T.copiadaResp = true; } catch (e) { T.copiadaResp = false; }
  } catch (e) {
    T.respErr = e && e.estado ? X.mensaje(e, 'No he podido simular la respuesta.') : 'Primero copia o descarga el informe anonimizado (paso 6).';
  }
}

/* ======================= Globo y anillo ======================= */
const globo = document.createElement('div');
globo.className = 'tut-globo'; globo.hidden = true;
globo.setAttribute('role', 'dialog'); globo.setAttribute('aria-live', 'polite'); globo.setAttribute('aria-label', 'Tutorial');
const anillo = document.createElement('div');
anillo.className = 'tut-anillo'; anillo.hidden = true;
// Velo: oscurece la página cuando el paso no señala nada (si señala algo, oscurece la sombra del anillo)
const velo = document.createElement('div');
velo.className = 'tut-velo'; velo.hidden = true;
document.body.append(velo, anillo, globo);

const pasoActual = () => (T.despedida ? DESPEDIDA : PASOS[T.paso]);
const tareas = () => (T.despedida ? [] : PASOS[T.paso].tareas || []);
function destinoActual() {
  const p = pasoActual();
  const pend = tareas().find((t) => !t.hecha() && t.destino);
  const d = pend ? pend.destino() : null;
  if (d) return d;
  return p.destino ? p.destino() : null;
}

function pintar() {
  const p = pasoActual(), ts = tareas();
  const n = T.paso + 1, total = PASOS.length;
  const tareasHtml = ts.length ? `<ul class="tut-tareas">${ts.map((t, i) => {
    const ok = t.hecha(), oc = T.ocupado.has(i);
    // El botón y el «Hecho» ocupan el mismo sitio: marcar la tarea no mueve nada
    const accion = t.auto ? '' : `<span class="swap tut-acc"><span class="${ok ? 'off' : ''}"><button class="btn ${t.boton ? '' : 'sec '}sm" data-tut-hazlo="${i}" ${oc || ok ? 'disabled' : ''}>${oc ? '<span class="spin"></span>' : ''}${esc(t.boton || 'Hazlo por mí')}</button></span><span class="tut-hecho ${ok ? '' : 'off'}">${ICO_OK}Hecho</span></span>`;
    return `<li class="${ok ? 'ok' : ''}"><span class="tut-ck">${ok ? ICO_OK : ''}</span><span class="tut-tt">${txt(t.texto)}</span>${accion}</li>`;
  }).join('')}</ul>` : '';
  const todas = ts.every((t) => t.hecha());
  const ultimo = T.despedida;
  globo.innerHTML = `<div class="tut-cab"><span class="tut-num">${n} de ${total}</span><button class="link tut-x" data-tut-salir>Salir del tutorial</button></div>
    <div class="tut-cuerpo"><h3>${esc(p.titulo)}</h3>${txt(p.texto)}${tareasHtml}${p.extra ? p.extra() : ''}</div>
    <div class="tut-pie">
      <button class="btn sec sm" data-tut-atras ${T.paso === 0 && !T.despedida ? 'disabled' : ''}>Atrás</button>
      <button class="btn sm${todas ? '' : ' sec'}" data-tut-sig>${ultimo ? 'Terminar el tutorial' : T.paso === PASOS.length - 1 ? 'Terminar ›' : T.paso === 0 ? 'Empezar ›' : 'Siguiente ›'}</button>
    </div>`;
  T.firma = firma();
  colocar();
}
const firma = () => [T.paso, T.despedida, ...tareas().map((t, i) => +t.hecha() + '' + +T.ocupado.has(i)), !!T.respuesta, T.respErr].join('|');

function colocar() {
  if (globo.hidden) return;
  const d = destinoActual();
  const r = d && d.getBoundingClientRect ? d.getBoundingClientRect() : null;
  const visible = r && r.width + r.height > 0 && r.bottom > 0 && r.top < innerHeight;
  // Anillo alrededor de lo que se señala
  if (visible) {
    const m = 4;
    Object.assign(anillo.style, { left: r.left - m + 'px', top: r.top - m + 'px', width: r.width + 2 * m + 'px', height: r.height + 2 * m + 'px' });
    anillo.hidden = false;
  } else anillo.hidden = true;
  velo.hidden = !!visible;
  if (movil()) {   // hoja fija abajo; el contenido deja sitio (--tut-h) y las barras de acción suben
    globo.classList.add('hoja'); globo.style.left = globo.style.top = globo.style.width = '';
    document.documentElement.style.setProperty('--tut-h', globo.offsetHeight + 'px');
    return;
  }
  globo.classList.remove('hoja');
  document.documentElement.style.setProperty('--tut-h', '0px');
  const M = 12, W = innerWidth, Hh = innerHeight;
  // Pantalla ancha (tres columnas): sobre la columna que este paso no necesita, sin tapar el destino
  const z = anchas() && pasoActual().zona ? pasoActual().zona() : null;
  const zr = z && !z.closest('[hidden]') ? z.getBoundingClientRect() : null;
  const corta = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
  if (zr && zr.width >= 250 && (!visible || !corta(zr, r))) {
    globo.style.width = Math.min(340, zr.width) + 'px';
    const gh = globo.offsetHeight;
    globo.style.left = Math.round(zr.left) + 'px';
    globo.style.top = Math.round(Math.min(Math.max(zr.top, M), Hh - gh - M)) + 'px';
    return;
  }
  globo.style.width = '';
  const gw = globo.offsetWidth, gh = globo.offsetHeight;
  let x, y;
  if (!visible) { x = (W - gw) / 2; y = Math.max(M, (Hh - gh) / 2); }
  else {
    const orden = pasoActual().colocar || ['right', 'left', 'bottom', 'top'];
    const pos = {
      right: [r.right + M, r.top], left: [r.left - gw - M, r.top],
      bottom: [r.left, r.bottom + M], top: [r.left, r.top - gh - M],
    };
    const cabe = ([px, py]) => px >= M && py >= M && px + gw <= W - M && py + gh <= Hh - M;
    const ajusta = ([px, py]) => [Math.min(Math.max(px, M), W - gw - M), Math.min(Math.max(py, M), Hh - gh - M)];
    let elegido = null;
    for (const k of orden) {
      // de lado: se alinea arriba con el destino pero se mete en pantalla en vertical; arriba/abajo: al revés
      const [px, py] = pos[k];
      const c = k === 'right' || k === 'left' ? [px, Math.min(Math.max(py, M), Hh - gh - M)] : [Math.min(Math.max(px, M), W - gw - M), py];
      if (cabe(c)) { elegido = c; break; }
    }
    // Si no cabe al lado, en la esquina de abajo más alejada del destino (no lo tapa si se puede)
    [x, y] = elegido || ajusta([r.left + r.width / 2 > W / 2 ? M : W - gw - M, Hh - gh - M]);
  }
  globo.style.left = Math.round(x) + 'px'; globo.style.top = Math.round(y) + 'px';
}
let rafPendiente = false;
const recolocar = () => { if (rafPendiente || globo.hidden) return; rafPendiente = true; requestAnimationFrame(() => { rafPendiente = false; colocar(); }); };
addEventListener('resize', recolocar);
addEventListener('scroll', recolocar, true);

// La interfaz cambia sola (cargas, restauraciones): se vigila cada poco y se repinta si cambia algo
setInterval(() => {
  if (!TUT.activo) return;
  if (X.modo() === 'hist' && T.paso === 8) T.vioHist = true;
  if (firma() !== T.firma) {
    const antes = T.destino;
    pintar();
    T.destino = destinoActual();
    if (T.destino && T.destino !== antes) enfocar();
  } else colocar();
}, 250);

function enfocar() {
  const d = destinoActual();
  T.destino = d;
  if (d && d.scrollIntoView) d.scrollIntoView({ block: 'center', behavior: 'auto' });
  if (movil() && d && d.getBoundingClientRect) {
    // en el móvil, lo señalado se sube al tercio de arriba del hueco que deja la hoja
    const r = d.getBoundingClientRect(), hueco = innerHeight - globo.offsetHeight;
    const meta = r.height > hueco * 0.8 ? 8 : Math.max(8, hueco * 0.3 - r.height / 2);
    scrollBy(0, r.top - meta);
  }
  recolocar();
}

/* ======================= Navegación ======================= */
async function irA(i, { despedida = false } = {}) {
  X.closePops();
  if (R.open) { R.open = false; X.renderRest(); }
  T.paso = Math.max(0, Math.min(i, PASOS.length - 1)); T.despedida = despedida;
  const p = pasoActual();
  if (p.modo && X.modo() !== p.modo && !(T.paso === 8 && X.modo() === 'hist')) X.setMode(p.modo);
  pintar();
  if (p.antes) { try { await p.antes(); } catch (e) { /* el paso lo enseña */ } }
  if (p.modo && X.modo() !== p.modo && !(T.paso === 8)) X.setMode(p.modo);
  if (p.alEntrar) p.alEntrar();
  pintar(); enfocar();
}
// «Siguiente» nunca queda bloqueado: lo pendiente se hace solo y se avanza
async function siguiente(btn) {
  if (btn) btn.disabled = true;
  try {
    if (T.despedida) { salir(); return; }
    const ts = tareas();
    for (let i = 0; i < ts.length; i++) if (!ts[i].hecha() && ts[i].hazlo) await hazlo(i, false);
    if (T.paso === PASOS.length - 1) { await irA(T.paso, { despedida: true }); return; }
    await irA(T.paso + 1);
  } finally { if (btn) btn.disabled = false; }
}
async function hazlo(i, repintar = true) {
  const t = tareas()[i]; if (!t || T.ocupado.has(i)) return;
  T.ocupado.add(i); pintar();
  try { await t.hazlo(); } catch (e) { /* lo enseña la propia pantalla */ }
  finally { T.ocupado.delete(i); }
  if (repintar) { pintar(); enfocar(); }
}

globo.addEventListener('click', (ev) => {
  const b = ev.target.closest('button'); if (!b) return;
  if (b.hasAttribute('data-tut-sig')) siguiente(b);
  else if (b.hasAttribute('data-tut-atras')) { if (T.despedida) irA(T.paso); else irA(T.paso - 1); }
  else if (b.hasAttribute('data-tut-salir')) salir();
  else if (b.dataset.tutHazlo != null) hazlo(+b.dataset.tutHazlo);
});
// Lo que la usuaria hace en la interfaz real y el recorrido quiere saber
$$('#v-anon .opt').forEach((o) => o.addEventListener('click', () => { if (TUT.activo) T.modosVistos.add(o.dataset.modo); }));
['#copy-rest', '#dl-rest', '#dl-rest-txt'].forEach((s) => $(s).addEventListener('click', () => { if (TUT.activo && R.resultado) T.llevadoRest = true; }));

/* ======================= Entrar y salir ======================= */
const AJUSTES_TUT = { modo_defecto: 'etiquetas', recordar_modo: false, borrar_tras_dias: 30, siempre_tapar: [] };
function vaciar() {
  Object.assign(A, { doc: null, fuente: null, cargadoEn: null, cargando: false, actualizando: false, err: '', pasting: false, pegado: '',
    modo: 'etiquetas', view: 'sub', marcas: 'todas', offEnt: new Set(), offOcc: new Map(), manual: [], folded: new Set(), dup: null, hecho: null,
    datos: new Map(), hall: [], etqManual: new Map() });
  Object.assign(R, { texto: '', archivo: null, respuesta_id: null, candidatos: [], buscando: false, err: '', chosen: null, chosenInfo: null,
    via: null, open: false, q: '', lista: null, resultado: null, restaurando: false, resErr: '', correcciones: {}, hechas: [],
    textos: {}, editando: new Map(), enfocar: null, ignored: new Set(), folded: new Set(), tablas: new Map(), estructura: null, cargadoEn: null, marcas: 'todas' });
  Object.assign(H, { q: '', items: null, sucio: true, folded: new Set(), open: null, detalle: null, detErr: '', tab: 'tabla',
    confirm: null, confirmErr: '', tfold: new Set(), err: '' });
}
function pintarTodo() {
  X.pintarAjustes(); X.pintarModo(); X.renderAll(); X.renderRest(); X.pintarDropIa();
  if (X.modo() === 'hist') X.cargarHistorial(true);
}

async function empezar() {
  if (TUT.activo) { irA(T.paso, { despedida: T.despedida }); return; }
  try { await X.api('/api/tutorial', { method: 'POST' }); }
  catch (e) { alert(X.mensaje(e, 'No he podido empezar el tutorial.')); return; }
  X.cancelarPendientes();
  T.guardado = {
    A: { ...A }, R: { ...R }, H: { ...H }, ajustes: S.ajustes, modo: X.modo() === 'ajus' ? X.modoAntesDeAjustes() : X.modo(), pantalla: X.pantallaAnon(),
    ia: $('#ia').value, hq: $('#h-q').value, scroll: scrollY,
    scrolls: ['#doc-scroll', '#res-scroll', '#panel', '#tabla', '#h-list'].map((s) => [s, $(s).scrollTop]),
  };
  TUT.activo = true;
  Object.assign(T, { paso: 0, despedida: false, respuesta: null, respErr: '', copiadaResp: false, modosVistos: new Set(), llevadoRest: false, vioHist: false, ocupado: new Set() });
  vaciar();
  S.ajustes = { ...AJUSTES_TUT };
  try { S.ajustes = { ...AJUSTES_TUT, ...(await X.api('/api/ajustes')) }; } catch (e) { /* por defecto */ }
  $('#ia').value = ''; $('#h-q').value = '';
  document.documentElement.classList.add('tut-on');
  $('#tut-bar').hidden = false;
  $('#b-ajustes').disabled = true;   // los ajustes del tutorial son de mentira: fuera hasta salir
  $('#b-ajustes').title = 'Sal del tutorial para cambiar los ajustes';
  X.verPantallaAnon('doc');   // el recorrido es con un informe, aunque hubiera una tabla abierta
  X.setMode('anon');
  pintarTodo();
  globo.hidden = false;
  irA(0);
}

async function salir() {
  if (!TUT.activo) return;
  X.marcarTutorialHecho();
  X.cancelarPendientes();
  TUT.activo = false;
  globo.hidden = true; anillo.hidden = true; velo.hidden = true;
  document.documentElement.classList.remove('tut-on');
  document.documentElement.style.removeProperty('--tut-h');
  $('#tut-bar').hidden = true;
  $('#b-ajustes').disabled = false; $('#b-ajustes').title = 'Ajustes';
  X.closePops();
  try { getSelection().removeAllRanges(); } catch (e) { /* nada */ }
  const g = T.guardado; T.guardado = null;
  if (g) {
    Object.assign(A, g.A); Object.assign(R, g.R); Object.assign(H, g.H);
    S.ajustes = g.ajustes;
    $('#ia').value = g.ia; $('#h-q').value = g.hq;
    X.verPantallaAnon(g.pantalla);
    X.setMode(g.modo);
  }
  H.sucio = true;
  pintarTodo();
  if (g) { scrollTo(0, g.scroll); g.scrolls.forEach(([s, v]) => { $(s).scrollTop = v; }); }
  try { await X.api('/api/tutorial', { method: 'DELETE' }); } catch (e) { /* se descarta al volver a empezar */ }
}

$('#tut-ayuda').addEventListener('click', empezar);
$('#tut-salir').addEventListener('click', salir);
document.addEventListener('click', (ev) => { if (ev.target.closest('[data-tut-empezar]')) empezar(); });
if (location.hash === '#tutorial') setTimeout(empezar, 0);
});
