/* Anonimizador: interfaz local. Sin dependencias ni recursos externos.
 * Habla solo con la API del propio programa (docs/contrato.md), con la cabecera X-Token.
 */
'use strict';

/* ======================= Tema y tamaño del texto (antes de pintar) ======================= */
// Los dos se eligen en Ajustes › Apariencia y se guardan en este navegador (localStorage).
// ?tema=claro|oscuro y ?texto=grande|muy-grande mandan sobre lo guardado (para capturas).
(function () {
  var p = new URLSearchParams(location.search), t = null, z = p.get('texto');
  var q = p.get('tema');
  if (q === 'claro') t = 'light'; else if (q === 'oscuro') t = 'dark';
  if (!t) { try { t = localStorage.getItem('anon-tema'); } catch (e) { /* sin almacenamiento */ } }
  if (t === 'light' || t === 'dark') document.documentElement.setAttribute('data-theme', t);
  if (!z) { try { z = localStorage.getItem('anon-texto'); } catch (e) { /* sin almacenamiento */ } }
  if (z === 'grande' || z === 'muy-grande') document.documentElement.setAttribute('data-texto', z);
})();

/* ======================= Token: de la URL a la sesión de esta ventana ======================= */
// Se quita de la URL y se guarda en sessionStorage: sobrevive a F5 en esta ventana, no a cerrarla.
const TOKEN = (() => {
  const h = location.hash.replace(/^#/, '');
  const t = new URLSearchParams(h).get('t');
  if (t != null) {
    try { history.replaceState(null, '', location.pathname + location.search); } catch (e) { /* sin historial */ }
    try { sessionStorage.setItem('anon-token', t); } catch (e) { /* sin almacenamiento: solo en memoria */ }
    return t;
  }
  try { return sessionStorage.getItem('anon-token') || ''; } catch (e) { return ''; }
})();

document.addEventListener('DOMContentLoaded', () => {

/* ======================= Tipos de dato ======================= */
const TYPES = {
  PERSONA:    { cls: 'persona',    tag: 'Persona',        plural: 'Personas' },
  DIRECCION:  { cls: 'direccion',  tag: 'Dirección',      plural: 'Direcciones' },
  LOCALIDAD:  { cls: 'localidad',  tag: 'Localidad',      plural: 'Localidades' },
  DNI:        { cls: 'dni',        tag: 'DNI/NIE',        plural: 'DNI y NIE' },
  TELEFONO:   { cls: 'telefono',   tag: 'Teléfono',       plural: 'Teléfonos' },
  CORREO:     { cls: 'correo',     tag: 'Correo',         plural: 'Correos' },
  FECHA_NAC:  { cls: 'fnac',       tag: 'F. nacimiento',  plural: 'Fechas de nacimiento' },
  EXPEDIENTE: { cls: 'expediente', tag: 'Nº expediente',  plural: 'Números de expediente' },
  CENTRO:     { cls: 'centro',     tag: 'Centro',         plural: 'Centros y organizaciones' },
  IBAN:       { cls: 'iban',       tag: 'IBAN',           plural: 'Cuentas bancarias' },
  NSS:        { cls: 'nss',        tag: 'Nº Seg. Social', plural: 'Números de la Seguridad Social' },
  OTRO:       { cls: 'otro',       tag: 'Otro',           plural: 'Tapado a mano' },
};
const tipo = (t) => TYPES[t] || TYPES.OTRO;
const MODOS = { etiquetas: 'Etiquetas', seudonimos: 'Nombres inventados' };

/* ======================= Utilidades ======================= */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const reEsc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const norm = (x) => String(x ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const CHEV = '<svg class="i chev" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg>';
const WARN_ICO = '<svg class="i" viewBox="0 0 24 24"><path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18h.01"/></svg>';
const ERR_ICO = '<svg class="i" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7v6M12 16.5h.01"/></svg>';
const X_ICO = '<svg class="i" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>';
const LAPIZ_ICO = '<svg class="i" viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/></svg>';
const Doc = window.Documento;
const isTouch = matchMedia('(pointer: coarse)').matches;
const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
const placeholder = (t) => `<div class="placeholder">${t}</div>`;
const errHtml = (msg) => msg ? `<div class="err" role="alert">${ERR_ICO}<span>${esc(msg)}</span></div>` : '';
function ponError(slot, msg) { const el = typeof slot === 'string' ? $(slot) : slot; if (el) el.innerHTML = errHtml(msg); }

function flashLabel(btn) {
  const [a, b] = btn.querySelectorAll(':scope > .swap > span');
  a.classList.add('off'); b.classList.remove('off');
  clearTimeout(btn._t);
  btn._t = setTimeout(() => { a.classList.remove('off'); b.classList.add('off'); }, 1800);
}
async function copiar(txt) {
  try { await navigator.clipboard.writeText(txt); return; } catch (e) { /* plan B */ }
  const ta = document.createElement('textarea');
  ta.value = txt; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
  document.body.appendChild(ta); ta.select();
  const ok = document.execCommand('copy'); ta.remove();
  if (!ok) throw new Error('portapapeles');
}

// Fechas
const pad = (n) => String(n).padStart(2, '0');
const fecha = (iso) => { const d = new Date(iso); return isNaN(d) ? null : d; };
const hoy0 = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; };
const ddmm = (iso) => { const d = fecha(iso); return d ? `${pad(d.getDate())}/${pad(d.getMonth() + 1)}` : ''; };
const hhmm = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
function cuando(iso) {   // «Hoy, 09:15» o «10/11, 13:05»
  const d = fecha(iso); if (!d) return '';
  return d >= hoy0() ? `Hoy, ${hhmm(d)}` : `${ddmm(iso)}${d.getFullYear() !== new Date().getFullYear() ? '/' + d.getFullYear() : ''}, ${hhmm(d)}`;
}
function cuandoFrase(iso) {   // «hoy a las 09:15» o «el 10/11 a las 13:05»
  const d = fecha(iso); if (!d) return '';
  return d >= hoy0() ? `hoy a las ${hhmm(d)}` : `el ${cuando(iso).replace(', ', ' a las ')}`;
}
function grupo(iso) {
  const d = fecha(iso), h = hoy0();
  if (!d || d >= h) return 'hoy';
  return h - d <= 6 * 864e5 ? 'semana' : 'antes';
}
const ext = (nombre) => (String(nombre || '').match(/\.([a-z0-9]+)$/i) || [, ''])[1].toLowerCase();
function extIco(nombre, formato) {
  const e = formato || ext(nombre);
  const w = e === 'docx' || e === 'doc';
  return `<span class="file-ico${w ? '' : ' txt'}">${w ? 'W' : e === 'md' ? 'MD' : 'TXT'}</span>`;
}

/* ======================= API ======================= */
// Modo tutorial (tutorial.js): mientras está activo, cada petición lleva «X-Tutorial: 1» y el servidor
// usa un historial y unos ajustes aparte, en memoria. Lo real no se toca.
const TUT = { activo: false };
class ErrorApi extends Error {
  constructor(estado, detalle) { super('api ' + estado); this.estado = estado; this.detalle = detalle; }
}
async function api(ruta, { method = 'GET', json, form, crudo = false } = {}) {
  const headers = { 'X-Token': TOKEN };
  if (TUT.activo) headers['X-Tutorial'] = '1';
  let body;
  if (json !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(json); }
  else if (form) body = form;
  let r;
  try { r = await fetch(ruta, { method, headers, body, cache: 'no-store', credentials: 'same-origin' }); }
  catch (e) { throw new ErrorApi('red'); }
  if (!r.ok) {
    let det = null;
    try { const j = await r.json(); det = j.detail ?? j.detalle ?? j.error ?? null; } catch (e) { /* sin cuerpo */ }
    throw new ErrorApi(r.status, det);
  }
  if (crudo) return r;
  if (r.status === 204) return null;
  return (r.headers.get('content-type') || '').includes('json') ? r.json() : r.text();
}
// Mensaje para alguien sin conocimientos informáticos. que: lo que se intentaba («No he podido leer el informe.»).
function mensaje(e, que = '', noExiste = '') {
  const s = e && e.estado;
  let por;
  if (!(e instanceof ErrorApi)) por = 'Algo ha fallado en esta ventana. Vuelve a intentarlo.';
  else if (s === 'red') por = 'No hay conexión con el programa. Comprueba que el Anonimizador sigue abierto y vuelve a intentarlo.';
  else if (s === 401 || s === 403) por = 'Esta ventana ha perdido el permiso para hablar con el programa. Ciérrala y vuelve a abrir el Anonimizador.';
  else if (s === 404 && noExiste) por = noExiste;
  else if (typeof e.detalle === 'string' && e.detalle.trim()) por = e.detalle.trim();   // el servidor ya habla claro
  else if (s === 404) por = 'Ya no existe: puede que se haya borrado del historial.';
  else if (s === 413) por = 'El archivo es demasiado grande.';
  else if (s === 415) por = 'Ese tipo de archivo no se puede abrir. Usa un Word (.docx) o un texto (.txt, .md).';
  else if (s === 400 || s === 422) por = 'El programa no ha entendido lo que se le ha enviado. Revisa el archivo o el texto y vuelve a intentarlo.';
  else if (s === 503) por = 'El programa todavía se está preparando. Espera unos segundos y vuelve a intentarlo.';
  else por = 'Algo ha fallado dentro del programa. Vuelve a intentarlo; si se repite, cierra el Anonimizador y vuelve a abrirlo.';
  return (que ? que + ' ' : '') + por;
}
function nombreDeCabecera(r) {
  const cd = r.headers.get('content-disposition') || '';
  let m = cd.match(/filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)/);
  if (m) { try { return decodeURIComponent(m[1].trim().replace(/^"|"$/g, '')); } catch (e) { /* abajo */ } }
  m = cd.match(/filename\s*=\s*"?([^";]+)"?/);
  return m ? m[1].trim() : null;
}
async function descargar(ruta, porDefecto) {
  const r = await api(ruta, { crudo: true });
  const b = await r.blob();
  const u = URL.createObjectURL(b);
  const a = document.createElement('a');
  a.href = u; a.download = nombreDeCabecera(r) || porDefecto;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(u), 20000);
  return a.download;
}
// Nota pegada a los botones de descargar: dónde se guarda y con qué nombre. Con la ventana del
// programa (Edge), las descargas van siempre a Descargas (lo fija el lanzador: S.descargas); con
// otro navegador, a donde diga ese navegador.
const DL = { anon: null, rest: null };   // { nombre, de } de la última descarga (de: documento o respuesta)
const ICO_OK_DL = '<svg class="i" viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg>';
// extra: una frase más sobre lo que lleva el Word (cambios marcados y comentarios), antes y después de descargar
function notaDescarga(ultima, reales, extra = '') {
  const donde = S.descargas ? `en <b>${esc(S.descargas)}</b>` : 'en la carpeta de descargas del navegador';
  const aviso = (reales ? ' <b>Lleva los datos reales:</b> bórralo cuando ya no te haga falta.' : '') + (extra ? ' ' + esc(extra) : '');
  if (ultima) return `${ICO_OK_DL}<span>${S.descargas ? `Guardado en <b>${esc(S.descargas)}</b>` : 'Descargado'}: «${esc(ultima)}».${aviso}</span>`;
  return `<span>Al descargarlo, se guarda ${donde}.${aviso}</span>`;
}
const NOTA_WORD_ANON = 'Lleva los cambios marcados y los comentarios, con «Revisor 1», «Revisor 2»…';
const NOTA_WORD_REST = 'Conserva el formato, los cambios marcados y los comentarios, sea cual sea la vista.';
function pintarNotasDescarga() {
  const a = $('#dl-anon-nota'), r = $('#dl-rest-nota');
  const anon = DL.anon && A.doc && DL.anon.de === A.doc.documento_id ? DL.anon.nombre : null;
  const rest = DL.rest && DL.rest.de === R.respuesta_id ? DL.rest.nombre : null;
  const anonWord = !!A.doc && (A.doc.formato || ext(A.doc.nombre)) === 'docx';
  const restWord = !!R.archivo && ext(R.archivo.name) === 'docx';
  if (a) { a.innerHTML = notaDescarga(anon, false, anonWord ? NOTA_WORD_ANON : ''); a.classList.toggle('hecha', !!anon); }
  if (r) { r.innerHTML = notaDescarga(rest, true, restWord ? NOTA_WORD_REST : ''); r.classList.toggle('hecha', !!rest); }
  window.__tablas?.pintarNotas();   // la de la tabla también dice dónde se guarda
}
function comprobarArchivo(f) {
  const e = ext(f.name);
  if (e === 'doc') return 'Ese archivo es un Word antiguo (.doc). Ábrelo en Word, guárdalo como .docx y vuelve a intentarlo.';
  if (!extensionesActivas().includes('.' + e)) {
    const que = S.modulos.map((m) => m.id === 'documentos' ? 'archivos Word (.docx) o de texto (.txt, .md)'
      : `${String(m.nombre || m.id).toLowerCase()} (${(m.extensiones || []).join(', ')})`);
    return que.length ? `Solo se pueden abrir ${que.join(' o ')}.` : 'Esta versión del programa no abre archivos.';
  }
  return null;
}

/* ======================= Módulos activos (docs/contrato.md, /api/estado) ======================= */
// Lo que se puede abrir depende de los módulos de esta edición. Hasta que responda el servidor: documentos.
const MODULOS_DEFECTO = [{ id: 'documentos', nombre: 'Documentos', extensiones: ['.docx', '.txt', '.md'] }];
const extensionesActivas = () => S.modulos.flatMap((m) => m.extensiones || []);
function ponerModulos(lista) {
  if (!Array.isArray(lista)) return;
  const nueva = lista.filter((m) => m && typeof m.id === 'string' && Array.isArray(m.extensiones));
  if (JSON.stringify(nueva) === JSON.stringify(S.modulos)) return;
  S.modulos = nueva;
  $('#anon-file').accept = extensionesActivas().join(',');
  // En Restaurar solo entran respuestas a informes: las tablas van solo de ida
  const docs = S.modulos.find((m) => m.id === 'documentos');
  $('#ia-file').accept = (docs ? docs.extensiones : []).join(',');
}
const tablasActivas = () => S.modulos.some((m) => m.id === 'tablas');

/* ======================= Estado del programa (modelo cargando) ======================= */
const S = { listo: false, error: null, esperando: [], historialVacio: false, descargas: null, modulos: MODULOS_DEFECTO, ajustes: { modo_defecto: 'etiquetas', recordar_modo: false, borrar_tras_dias: 30, siempre_tapar: [] } };
async function vigilarEstado() {
  try {
    const r = await api('/api/estado');
    S.listo = !r || r.listo !== false;
    S.error = (r && typeof r.error === 'string' && r.error.trim()) ? r.error.trim() : null;
    if (r && typeof r.descargas === 'string' && r.descargas !== S.descargas) { S.descargas = r.descargas; pintarNotasDescarga(); }
    if (r) ponerModulos(r.modulos);
  } catch (e) {
    S.listo = e.estado === 404;   // sin /api/estado: se da por listo
  }
  if (S.error) { const w = S.esperando; S.esperando = []; w.forEach((f) => f()); renderInf(); renderDoc(); return; }   // la carga del modelo ha fallado: no se sigue esperando
  if (S.listo) { const w = S.esperando; S.esperando = []; w.forEach((f) => f()); renderInf(); renderDoc(); }
  else setTimeout(vigilarEstado, 1000);
}
const cuandoListo = () => S.listo || S.error ? Promise.resolve() : new Promise((ok) => S.esperando.push(ok));

/* ======================= Señal de vida (lanzador.py) ======================= */
// Mientras la ventana está abierta, cada 15 s una petición ligera: así el programa sabe que sigue en
// uso aunque nadie toque nada. Si deja de responder dos veces seguidas, se avisa arriba (y se quita
// el aviso si vuelve). Un 403 también es respuesta: el servidor sigue ahí.
let latidosFallidos = 0;
async function latido() {
  try {
    await fetch('/api/estado', { headers: { 'X-Token': TOKEN }, cache: 'no-store', credentials: 'same-origin' });
    latidosFallidos = 0;
  } catch (e) {
    latidosFallidos++;
  }
  $('#cerrado').hidden = latidosFallidos < 2;
  setTimeout(latido, latidosFallidos ? 5000 : 15000);
}

async function guardarAjustes(cambios, slot) {
  const antes = { ...S.ajustes };
  S.ajustes = { ...S.ajustes, ...cambios };
  try {
    const r = await api('/api/ajustes', { method: 'PUT', json: S.ajustes });
    if (r && typeof r === 'object') S.ajustes = { ...S.ajustes, ...r };
    if (slot) ponError(slot, '');
    return true;
  } catch (e) {
    S.ajustes = antes;
    if (slot) ponError(slot, mensaje(e, 'No he podido guardar el ajuste.'));
    return false;
  }
}

/* ======================= Tema y tamaño del texto (Ajustes › Apariencia) ======================= */
const root = document.documentElement;
const TEMAS = ['auto', 'light', 'dark'];
const TEXTOS = ['normal', 'grande', 'muy-grande'];
const temaActual = () => root.getAttribute('data-theme') || 'auto';
const textoActual = () => root.getAttribute('data-texto') || 'normal';
function ponerTema(t) {
  if (!TEMAS.includes(t)) t = 'auto';
  if (t === 'auto') root.removeAttribute('data-theme'); else root.setAttribute('data-theme', t);
  try { localStorage.setItem('anon-tema', t); } catch (e) { /* sin almacenamiento */ }
  hojaAnon.colocar(); hojaRest.colocar();   // el color de las líneas de los globos cambia con el tema
}
function ponerTexto(z) {
  if (!TEXTOS.includes(z)) z = 'normal';
  if (z === 'normal') root.removeAttribute('data-texto'); else root.setAttribute('data-texto', z);
  try { if (z === 'normal') localStorage.removeItem('anon-texto'); else localStorage.setItem('anon-texto', z); } catch (e) { /* sin almacenamiento */ }
  hojaAnon.colocar(); hojaRest.colocar();   // los globos van donde quede el texto
}

/* ======================= Aviso de extensiones ======================= */
if (new URLSearchParams(location.search).get('sin_edge') === '1') $('#edge').hidden = false;
$('#edge-x').addEventListener('click', () => { $('#edge').hidden = true; });

/* ======================= Modo ======================= */
let modoActual = 'anon';
let modoAntesDeAjustes = 'anon';   // adónde vuelve «Volver» de Ajustes
// «1. Anonimizar» tiene dos pantallas: la de informes (#v-anon) y la de una tabla CSV (#v-tab, tablas.js)
let pantallaAnon = 'doc';
function pintarPantallaAnon() {
  $('#v-anon').hidden = modoActual !== 'anon' || pantallaAnon !== 'doc';
  $('#v-tab').hidden = modoActual !== 'anon' || pantallaAnon !== 'tab';
  $('#tab-anon').setAttribute('aria-controls', pantallaAnon === 'tab' ? 'v-tab' : 'v-anon');
}
function verPantallaAnon(p) {
  if (p === pantallaAnon) return;
  pantallaAnon = p; closePops(); pintarPantallaAnon();
  if (modoActual === 'anon' && p === 'doc') requestAnimationFrame(() => hojaAnon.colocar());
}
// m: 'anon' | 'rest' | 'hist' | 'ajus' (la pantalla de Ajustes, ajustes.js, que pone su propio #ajustes/…)
function setMode(m) {
  if (m !== 'ajus') modoAntesDeAjustes = m;
  modoActual = m;
  $$('.mode button').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.mode === m)));
  pintarPantallaAnon();
  $('#v-rest').hidden = m !== 'rest';
  $('#v-hist').hidden = m !== 'hist';
  $('#v-ajus').hidden = m !== 'ajus';
  $('#b-ajustes').setAttribute('aria-pressed', String(m === 'ajus'));
  closePops();
  if (m === 'ajus') return;
  const h = { anon: '', rest: '#restaurar', hist: '#historial' }[m];
  try { history.replaceState(null, '', location.pathname + location.search + h); } catch (e) { /* sin historial */ }
  if (m === 'hist') cargarHistorial();
  else requestAnimationFrame(() => (m === 'anon' ? hojaAnon : hojaRest).colocar());
}
$$('.mode button').forEach((b) => b.addEventListener('click', () => setMode(b.dataset.mode)));

// Soltar un archivo fuera de una zona no debe abrirlo en la ventana
['dragover', 'drop'].forEach((ev) => window.addEventListener(ev, (e) => e.preventDefault()));
function zonaSoltar(el, alSoltar) {
  let n = 0;
  el.addEventListener('dragenter', (e) => { if ([...(e.dataTransfer?.types || [])].includes('Files')) { n++; el.classList.add('over'); } });
  el.addEventListener('dragleave', () => { n = Math.max(0, n - 1); if (!n) el.classList.remove('over'); });
  el.addEventListener('dragover', (e) => { e.preventDefault(); if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy'; });
  el.addEventListener('drop', (e) => {
    e.preventDefault(); e.stopPropagation(); n = 0; el.classList.remove('over');
    const f = e.dataTransfer?.files?.[0]; if (f) alSoltar(f);
  });
}

/* =====================================================================
 * 1. ANONIMIZAR
 * ===================================================================== */
const A = {
  doc: null,          // respuesta de /api/analizar
  fuente: null,       // { archivo: File } | { texto, nombre }
  cargadoEn: null,
  cargando: false, actualizando: false, err: '', pasting: false,
  modo: 'etiquetas', view: 'sub',   // view: 'real' (Datos reales) | 'sub' (Cómo quedará)
  marcas: 'todas',    // cambios marcados y comentarios: 'todas' | 'sin' | 'orig'
  offEnt: new Set(),  // dato_id que no se tapan
  offOcc: new Map(),  // 'inicio-fin' -> dato_id: apariciones sueltas que no se tapan
  manual: [],         // textos que la usuaria ha mandado tapar a mano
  folded: new Set(),
  dup: null,          // 'ask' | 'same' | 'new' (solo si hay previo)
  hecho: null,        // { clave, informe_id, texto_anonimizado } de la última anonimización
  datos: new Map(), hall: [], etqManual: new Map(),
};
const clave = (h) => h.inicio + '-' + h.fin;

// Qué sustituciones se van a usar: las del informe previo («Usar las mismas», también mientras no
// se ha elegido) o las nuevas. Es lo mismo que decide peticionAnonimizar().
const usaPrevio = () => !!(A.doc && A.doc.previo && A.dup !== 'new');
const campoSust = () => usaPrevio() ? 'sustitutos_previo' : 'sustitutos';
// Lo que pondrá el servidor: en cada aparición, su forma exacta (h.sustitutos: «Laura» → «Carmen»);
// en la tabla, la forma completa del dato. Lo tapado a mano lleva la etiqueta de tapadoAMano().
function subDe(d, h = null) {
  if (d.manual && d.tipo === 'OTRO') return A.etqManual.get(d.id) || '[OTRO]';
  const fuente = (h && h[campoSust()]) || d[campoSust()] || d.sustitutos || {};
  return fuente[A.modo] ?? '[' + d.tipo + ']';
}
const claveTapado = (t) => String(t).trim().split(/\s+/).join(' ').toLowerCase();   // = servidor.clave_tapado
// [K7Q-OTRO_n] de cada texto tapado a mano como «Otro», con la misma regla que el servidor: solo los
// que se van a tapar, por orden de primera aparición; el que ya estaba en el informe previo conserva
// la suya. Los tapados con un tipo (persona…) traen su sustituto del servidor (/api/tapado).
function tapadoAMano() {
  A.etqManual = new Map();
  if (!A.doc) return;
  const cfg = ((usaPrevio() ? A.doc.previo.tapado_a_mano : A.doc.tapado_a_mano) || {})[A.modo] || { desde: 1, previos: {} };
  const grupos = new Map();   // clave -> ids manuales
  A.hall.filter((h) => h.manual && h.tipo === 'OTRO' && isOn(h)).forEach((h) => {
    const k = claveTapado(A.doc.texto.slice(h.inicio, h.fin));
    if (!grupos.has(k)) grupos.set(k, new Set());
    grupos.get(k).add(h.dato_id);
  });
  let n = cfg.desde || 1;
  for (const [k, ids] of grupos) {
    const lab = (cfg.previos || {})[k] || `[${cfg.prefijo || ''}OTRO_${n++}]`;
    ids.forEach((id) => A.etqManual.set(id, lab));
  }
}

const esSiempre = (d) => d.tipo === 'OTRO' && S.ajustes.siempre_tapar.some((w) => norm(w) === norm(d.valor));

// Junta hallazgos del servidor y los tapados a mano
function montar() {
  A.datos = new Map(); A.hall = [];
  if (!A.doc) return;
  const T = A.doc.texto;
  (A.doc.datos || []).forEach((d) => A.datos.set(d.id, d));
  A.hall = (A.doc.hallazgos || []).map((h) => ({ ...h })).filter((h) => A.datos.has(h.dato_id));
  A.manual.forEach((man, k) => {
    const id = 'manual-' + k, txt = man.texto, ty = man.tipo || 'OTRO';
    const pat = txt.trim().split(/\s+/).map(reEsc).join('\\s+');
    const re = new RegExp('(?<![\\p{L}\\p{N}])' + pat + '(?![\\p{L}\\p{N}])', 'gu');
    const nuevos = [];
    for (const m of T.matchAll(re)) {
      const ini = m.index, fin = ini + m[0].length;
      if (A.hall.some((h) => h.inicio < fin && ini < h.fin)) continue;
      nuevos.push({ inicio: ini, fin, tipo: ty, dato_id: id, manual: true });
    }
    A.datos.set(id, { id, tipo: ty, valor: txt, variantes: [txt], apariciones: nuevos.length, manual: true, ...(man.sust || {}) });
    A.hall.push(...nuevos);
  });
  A.hall.sort((a, b) => a.inicio - b.inicio || b.fin - a.fin);
}
const isOn = (h) => !A.offEnt.has(h.dato_id) && !A.offOcc.has(clave(h));

function peticionAnonimizar() {
  const manual = (id) => id.startsWith('manual-');
  return {
    documento_id: A.doc.documento_id,
    modo: A.modo,
    excluidos: [...A.offEnt].filter((id) => !manual(id)),
    tapar: A.hall.filter((h) => h.manual && isOn(h)).map((h) => ({ inicio: h.inicio, fin: h.fin, tipo: h.tipo })),
    quitar: A.hall.filter((h) => !h.manual && !A.offEnt.has(h.dato_id) && A.offOcc.has(clave(h))).map((h) => ({ inicio: h.inicio, fin: h.fin })),
    usar_previo: A.doc.previo && A.dup !== 'new' ? A.doc.previo.informe_id : null,
  };
}

/* ---------- Cargar el informe ---------- */
async function analizar(fuente, { mantener = false } = {}) {
  const err = fuente.archivo && comprobarArchivo(fuente.archivo);
  if (err) { A.err = err; renderAll(); return; }
  const previo = mantener ? { offEnt: [...A.offEnt].map((id) => A.datos.get(id)).filter(Boolean).map((d) => d.tipo + '|' + norm(d.valor)) } : null;
  if (mantener) A.actualizando = true; else { A.cargando = true; A.doc = null; }
  A.err = ''; A.pasting = false;
  renderAll();
  await cuandoListo();
  try {
    let r;
    if (fuente.archivo) { const fd = new FormData(); fd.append('archivo', fuente.archivo, fuente.archivo.name); r = await api('/api/analizar', { method: 'POST', form: fd }); }
    else r = await api('/api/analizar', { method: 'POST', json: { texto: fuente.texto, nombre: fuente.nombre } });
    A.doc = r; A.fuente = fuente; A.hecho = null; A.pegado = '';
    if (!mantener) {
      A.cargadoEn = new Date();
      A.offEnt = new Set(); A.offOcc = new Map(); A.manual = []; A.view = 'sub';
      A.dup = r.previo ? 'ask' : null;
    } else {
      // Las mismas elecciones sobre los datos nuevos (los ids pueden cambiar; el texto es el mismo)
      const quitar = new Set(previo.offEnt);
      A.offEnt = new Set((r.datos || []).filter((d) => quitar.has(d.tipo + '|' + norm(d.valor))).map((d) => d.id));
      const ids = new Set((r.datos || []).map((d) => d.id));
      for (const [k, v] of [...A.offOcc]) if (!v.startsWith('manual-') && !ids.has(v)) A.offOcc.delete(k);
      // lo tapado a mano con tipo se vuelve a pedir: el documento analizado es otro
      for (const man of A.manual) if (man.tipo !== 'OTRO') man.sust = await registrarTapado(man);
      if (!r.previo) A.dup = null; else if (!A.dup) A.dup = 'ask';
    }
  } catch (e) {
    const m = mensaje(e, mantener ? 'No he podido volver a revisar el informe.' : 'No he podido leer el informe.');
    if (mantener) { A.cargando = false; A.actualizando = false; renderAll(); ponError('#always-err', m); return; }
    A.doc = null; A.err = m;
    if (fuente.texto != null) { A.pasting = true; A.pegado = fuente.texto; }
  } finally {
    A.cargando = false; A.actualizando = false;
  }
  renderAll();
  if (A.err) $('#doc-vacio .err')?.scrollIntoView({ block: 'nearest' });
}
const elegirArchivo = () => { const i = $('#anon-file'); i.value = ''; i.click(); };
// Un .csv va a la pantalla de tablas (tablas.js); lo demás, a la de informes
function abrirArchivo(f) {
  if (ext(f.name) === 'csv' && window.__tablas && !comprobarArchivo(f)) { window.__tablas.abrir(f); return; }
  verPantallaAnon('doc');
  analizar({ archivo: f });
}
// Una tabla que no se ha podido abrir: el aviso, en la pantalla de informes (donde se suelta el archivo)
function errorAlAbrir(msg) { A.err = msg; A.pasting = false; verPantallaAnon('doc'); renderAll(); }
$('#anon-file').addEventListener('change', (e) => { const f = e.target.files[0]; if (f) abrirArchivo(f); });
zonaSoltar($('#v-anon'), abrirArchivo);
zonaSoltar($('#v-tab'), abrirArchivo);

/* ---------- Paso 1: el informe ---------- */
function renderInf() {
  pintarBotonDescarga();
  const b = $('#inf-body');
  if (A.doc) {
    const fmt = A.doc.formato || ext(A.doc.nombre);
    const palabras = (A.doc.texto.match(/\S+/g) || []).length;
    const tipoTxt = A.fuente && A.fuente.texto != null ? 'Texto pegado' : fmt === 'docx' ? 'Word' : fmt === 'md' ? 'Markdown' : 'Texto';
    b.innerHTML = `
      <div class="file">${extIco(A.doc.nombre, fmt)}<div style="min-width:0"><div class="file-name">${esc(A.doc.nombre || 'Texto pegado')}</div><div class="muted small">${tipoTxt} · ${palabras.toLocaleString('es-ES')} palabras · cargado a las ${hhmm(A.cargadoEn || new Date())}</div></div></div>
      ${traeHtml(A.doc.estructura, 'También se tapan.')}
      ${codigoHtml()}
      <div class="file-row"><button class="btn sec sm" id="change">Cambiar archivo</button><span class="muted small">o arrastra otro aquí</span></div>
      ${dupHtml()}${errHtml(A.err)}`;
    $('#change').addEventListener('click', () => { A.doc = null; A.fuente = null; A.hecho = null; A.err = ''; A.pasting = false; renderAll(); });
    b.querySelectorAll('[data-dup]').forEach((x) => x.addEventListener('click', () => {
      A.dup = x.dataset.dup; A.hecho = null; renderInf(); renderDoc(); renderPanel();
    }));
  } else if (A.cargando) {
    b.innerHTML = `<p class="busy" style="margin:0"><span class="spin"></span>${S.listo ? 'Leyendo el informe y buscando datos…' : 'Preparando el programa…'}</p>`;
  } else {
    b.innerHTML = (S.error ? errHtml('El programa no ha podido prepararse: ' + S.error) : S.listo ? '<p class="muted" style="margin:0">Todavía no hay ningún informe. Arrástralo a la zona grande o elige el archivo.</p>'
      : '<p class="busy" style="margin:0"><span class="spin"></span>Preparando el programa… La primera vez tarda unos segundos. Ya puedes elegir el informe.</p>') + ofrecerTutorial();
  }
  pintarCodigo();
  pintarNotasDescarga();
}

// «Trae 5 cambios marcados y 2 comentarios de 2 personas.»: lo que el Word lleva en modo revisión
function traeHtml(E, extra = '') {
  const r = Doc.resumen(E);
  if (!r.cambios && !r.comentarios) return '';
  const partes = [];
  if (r.cambios) partes.push(`<b>${r.cambios} ${r.cambios === 1 ? 'cambio marcado' : 'cambios marcados'}</b>`);
  if (r.comentarios) partes.push(`<b>${r.comentarios} ${r.comentarios === 1 ? 'comentario' : 'comentarios'}</b>`);
  const de = r.personas ? ` de ${r.personas} ${r.personas === 1 ? 'persona' : 'personas'}` : '';
  return `<p class="trae">${LAPIZ_ICO}<span>Trae ${partes.join(' y ')}${de}.${extra ? ' ' + esc(extra) : ''}</span></p>`;
}

// Código del informe: va delante de cada etiqueta ([K7Q-PERSONA_1]) y dice luego, sin dudas, de qué
// informe viene la respuesta. Con «Usar las mismas», el del informe anterior. Las dos explicaciones
// (etiquetas / nombres inventados) se pintan superpuestas: cambiar de forma no mueve nada.
const codigoActual = () => (A.doc ? (usaPrevio() ? A.doc.previo.codigo : A.doc.codigo) : null) || null;
function codigoHtml() {
  if (!A.doc || !codigoActual()) return '';
  return `<div class="codigo"><span class="cod-chip" title="Código de este informe">Código <b id="cod-v"></b></span>
    <p class="muted small swap" id="cod-ayuda"><span data-m="etiquetas">Va delante de cada etiqueta (<span id="cod-ej"></span>): así se sabe de qué informe viene la respuesta.</span><span data-m="seudonimos">Con nombres inventados no va en el texto: esos nombres ya son solo de este informe. Sirve para buscarlo en el Historial.</span></p></div>`;
}
function pintarCodigo() {
  const c = codigoActual() || 'K7Q';
  $$('#prev-etiquetas .cod').forEach((x) => { x.textContent = c; });
  const v = $('#cod-v'); if (!v) return;
  v.textContent = c;
  $('#cod-ej').textContent = `[${c}-PERSONA_1]`;
  $$('#cod-ayuda > span').forEach((x) => x.classList.toggle('off', x.dataset.m !== A.modo));
}

function dupHtml() {
  if (!A.doc || !A.doc.previo || !A.dup) return '';
  const d = ddmm(A.doc.previo.fecha) || 'otro día';
  const ico = '<span class="n"><svg class="i" viewBox="0 0 24 24" style="width:14px;height:14px"><circle cx="12" cy="12" r="8"/><path d="M12 8v4l2 2"/></svg></span>';
  // Misma forma en los tres estados: elegir no cambia su alto ni mueve nada (textos superpuestos)
  const t = (k, txt) => `<span class="${A.dup === k ? '' : 'off'}">${txt}</span>`;
  return `<div class="aviso info">${ico}<div><p><b>Ya anonimizaste este informe el ${esc(d)}.</b> ¿Usar las mismas sustituciones?</p>
      <p class="muted small swap" style="display:grid">${t('ask', 'Así la IA ve siempre los mismos nombres inventados y etiquetas.')}${t('same', '✓ Se usan las mismas que el ' + esc(d) + '. La IA verá los mismos nombres.')}${t('new', '✓ Sustituciones nuevas. Se guardará como otra entrada del historial.')}</p>
      <div class="btns"><button class="btn${A.dup === 'same' ? '' : ' sec'}" data-dup="same" aria-pressed="${A.dup === 'same'}">Usar las mismas</button><button class="btn${A.dup === 'new' ? '' : ' sec'}" data-dup="new" aria-pressed="${A.dup === 'new'}">Empezar de nuevo</button></div></div></div>`;
}

/* ---------- Pintar texto por líneas ---------- */
// piezas: [{inicio, fin, html}] ordenadas y sin solaparse. tras(i) añade html tras la línea i.
// Rótulos que el servidor pone al final del texto de un Word (documentos.ROTULO_TACHADO y
// ROTULO_COMENTARIOS), cada uno en su línea tras una en blanco: se pintan como encabezado pequeño,
// sin quitar ni añadir caracteres (las marcas van por posición en este mismo texto).
const ROTULOS = new Set(['(texto tachado con control de cambios)', '(comentarios del documento)']);
function pintarTexto(T, piezas, tras = () => '') {
  let html = '', p = 0, i = 0, li = 0, antesVacia = false;
  piezas = [...piezas].sort((a, b) => a.inicio - b.inicio);
  for (const linea of T.split('\n')) {
    const ini = i, fin = i + linea.length; i = fin + 1;
    const idx = li++;
    const vacia = !linea.trim(), rotulo = antesVacia && ROTULOS.has(linea);
    antesVacia = vacia;
    if (vacia) { html += tras(idx); continue; }
    if (rotulo) { html += `<p class="rotulo">${esc(linea)}</p>` + tras(idx); continue; }
    const m = /^(#{1,3}) +/.exec(linea);
    const k = m ? (m[1].length === 1 ? 'h1' : 'h2') : 'p';
    let pos = ini + (m ? m[0].length : 0), inner = '', negrita = false;
    // «**» de markdown (las IA lo usan mucho): se pinta en negrita en vez de dejar los asteriscos
    const plano = (t) => esc(t).replace(/\*\*/g, () => (negrita = !negrita) ? '<b>' : '</b>');
    while (p < piezas.length && piezas[p].fin <= ini) p++;   // piezas que cruzan líneas o caen en «# »
    while (p < piezas.length && piezas[p].inicio < fin) {
      const x = piezas[p++];
      if (x.inicio < pos || x.fin > fin) continue;
      inner += plano(T.slice(pos, x.inicio)) + x.html;
      pos = x.fin;
    }
    inner += plano(T.slice(pos, fin)) + (negrita ? '</b>' : '');
    html += `<${k}>${inner}</${k}>` + tras(idx);
  }
  return html;
}

/* ---------- Selector «Marcas» (como el de Word) ---------- */
const OPC_MARCAS = [
  ['todas', 'Todas las marcas', 'Lo eliminado tachado, lo añadido subrayado y los comentarios al margen.'],
  ['sin', 'Sin marcas', 'Cómo queda si se aceptan todos los cambios.'],
  ['orig', 'Original', 'Cómo era antes de los cambios.'],
];
// Solo si el documento trae cambios marcados o comentarios. Cerrado enseña lo elegido; las tres
// etiquetas van superpuestas, así el botón no cambia de ancho al elegir otra.
function pintarMarcas(doc, E) {
  const m = $(`.marcas[data-doc="${doc}"]`); if (!m) return;
  const hay = !!E && ((E.revisiones || []).length > 0 || (E.comentarios || []).length > 0);
  m.hidden = !hay;
  if (!hay) { m.innerHTML = ''; return; }
  const v = (doc === 'anon' ? A : R).marcas;
  m.innerHTML = `<button class="marcas-btn" aria-haspopup="menu" aria-expanded="false" title="Cómo se ven los cambios marcados y los comentarios"><span class="lbl">Marcas:</span><span class="swap">${OPC_MARCAS.map(([k, t]) => `<span class="${k === v ? 'on' : ''}">${t}</span>`).join('')}</span><span class="car">▼</span></button>
    <div class="marcas-menu" role="menu" hidden>${OPC_MARCAS.map(([k, t, d]) => `<button role="menuitemradio" aria-checked="${k === v}" data-m="${k}"><span class="ck">✓</span><span class="t">${t}</span><span class="d">${d}</span></button>`).join('')}</div>`;
}
function cerrarMarcas(salvo = null) {
  $$('.marcas-menu').forEach((x) => { if (x !== salvo) { x.hidden = true; x.previousElementSibling?.setAttribute('aria-expanded', 'false'); } });
}
document.addEventListener('click', (e) => {
  const btn = e.target.closest('.marcas-btn');
  const op = e.target.closest('.marcas-menu [data-m]');
  cerrarMarcas(btn ? btn.nextElementSibling : null);
  if (btn) { const mn = btn.nextElementSibling; mn.hidden = !mn.hidden; btn.setAttribute('aria-expanded', String(!mn.hidden)); if (!mn.hidden) mn.querySelector('[aria-checked="true"]')?.focus(); return; }
  if (op) {
    const doc = op.closest('.marcas').dataset.doc;
    (doc === 'anon' ? A : R).marcas = op.dataset.m;
    closePops();
    if (doc === 'anon') renderDoc(); else renderRest();
    $(`.marcas[data-doc="${doc}"] .marcas-btn`)?.focus();
  }
});
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') cerrarMarcas(); });

/* ---------- Autores de cambios y comentarios ---------- */
// En el Word anonimizado van como «Revisor 1», «Revisor 2»… por orden de aparición (= estructura.autores)
const inicialesDe = (n) => String(n || '').split(/\s+/).filter(Boolean).slice(0, 2).map((x) => x[0]).join('').toUpperCase() || '?';
function autorAnon(i) {
  const a = ((A.doc && A.doc.estructura && A.doc.estructura.autores) || [])[i] || { nombre: 'Sin nombre' };
  const anon = `Revisor ${i + 1}`;
  if (A.view === 'sub') return { nombre: anon, ini: `R${i + 1}`, dato: true, titulo: `Es ${a.nombre}: en el Word anonimizado va como «${anon}»` };
  return { nombre: a.nombre, ini: a.iniciales || inicialesDe(a.nombre), dato: true, titulo: `Se cambia por «${anon}»` };
}
function cabeceraMargen(res, autor, marcas) {
  if (!res.leyenda.length && !res.nComentarios) return '';
  const n = res.nComentarios;
  return `<div class="mar-cab">Cambios y comentarios de:<div class="leyenda">${res.leyenda.map((i) => { const a = autor(i); return `<span class="ley ${Doc.claseAutor(i)}" title="${esc(a.titulo || a.nombre)}"><span class="pt"></span>${esc(a.nombre)}</span>`; }).join('')}</div>`
    + (marcas !== 'todas' && n ? `<div class="ocultos">${n} ${n === 1 ? 'comentario oculto' : 'comentarios ocultos'} con «${marcas === 'sin' ? 'Sin marcas' : 'Original'}».</div>` : '')
    + '</div>';
}

/* ---------- Paso 3: el documento ---------- */
let tutorialHecho = false;
try { tutorialHecho = localStorage.getItem('anon-tutorial-hecho') === '1'; } catch (e) { /* sin almacenamiento */ }
function ofrecerTutorial() {
  if (TUT.activo || tutorialHecho || !S.historialVacio) return '';
  return `<div class="tut-offer"><svg class="i" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17h.01"/></svg>
    <div><b>¿Primera vez?</b> Haz el recorrido con un informe de ejemplo. Nada de lo que hagas se guarda.</div>
    <button class="btn sm" data-tut-empezar>Empezar el tutorial</button></div>`;
}
const hojaAnon = Doc.hoja($('#hoja-anon'));
const hojaRest = Doc.hoja($('#hoja-rest'));
function renderDoc() {
  const hay = !!A.doc;
  $('#doc-tools').style.visibility = hay ? '' : 'hidden';
  $('#doc-hint').style.visibility = hay ? '' : 'hidden';
  $$('[data-view]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.view === A.view)));
  $('#doc-vacio').hidden = hay;
  $('#hoja-anon').hidden = !hay;
  if (!hay) {
    const d = $('#doc-vacio');
    const ocupado = A.cargando;
    d.innerHTML = `<div class="drop">
      <svg class="i" viewBox="0 0 24 24"><path d="M12 16V4M7 9l5-5 5 5M5 20h14"/></svg>
      <h3>Arrastra aquí el informe</h3>
      <div class="muted">${tablasActivas() ? 'Word (.docx), texto (.txt, .md) o tabla (.csv)' : 'Word (.docx) o texto (.txt, .md)'}</div>
      <button class="btn" id="pick" ${ocupado ? 'disabled' : ''}>Elegir archivo</button>
      <button class="link" id="paste-l" ${ocupado ? 'disabled' : ''}>o pega el texto</button>
      ${A.err && !A.pasting ? `<div style="max-width:640px">${errHtml(A.err)}</div>` : ''}
      <div class="busy-slot">${S.error ? '' : ocupado ? `<span class="busy"><span class="spin"></span>${S.listo ? 'Leyendo el informe y buscando datos…' : 'Preparando el programa… El primer arranque tarda unos segundos.'}</span>` : !S.listo ? '<span class="busy"><span class="spin"></span>Preparando el programa…</span>' : ''}</div>
      <div class="paste" id="paste" ${A.pasting ? '' : 'hidden'}>
        <textarea id="paste-t" rows="7" placeholder="Pega aquí el texto del informe" spellcheck="false" autocomplete="off" autocorrect="off" autocapitalize="off"></textarea>
        <button class="btn sec" id="paste-ok">Usar este texto</button>
        <div class="err-slot" id="paste-err">${A.pasting ? errHtml(A.err) : ''}</div>
      </div></div>`;
    if (A.pegado) $('#paste-t').value = A.pegado;
    $('#pick').addEventListener('click', elegirArchivo);
    $('#paste-l').addEventListener('click', () => { A.pasting = true; $('#paste').hidden = false; $('#paste-t').focus(); });
    $('#paste-ok').addEventListener('click', () => {
      const t = $('#paste-t').value;
      if (!t.trim()) { ponError('#paste-err', 'Pega primero el texto del informe en el recuadro.'); return; }
      analizar({ texto: t, nombre: 'Texto pegado' });
    });
    $('#stat').textContent = '';
    pintarMarcas('anon', null);
    return;
  }
  const T = A.doc.texto, E = A.doc.estructura || null;
  let on = 0;
  tapadoAMano();
  const piezas = A.hall.map((h) => {
    const dd = A.datos.get(h.dato_id), real = T.slice(h.inicio, h.fin), k = clave(h), ty = tipo(dd.tipo);
    const pos = `data-ini="${h.inicio}" data-fin="${h.fin}"`;
    if (isOn(h)) {
      on++;
      const sub = subDe(dd, h);
      // «Cómo quedará» sin la etiqueta del tipo delante: así se lee como lo leerá la IA
      const dentro = A.view === 'real' ? `<span class="tag">${ty.tag}</span>${esc(real)}` : esc(sub);
      return { inicio: h.inicio, fin: h.fin, html: `<mark class="m t-${ty.cls}" ${pos} data-key="${k}" data-ent="${esc(dd.id)}" title="${esc(real)} → ${esc(sub)}">${dentro}</mark>` };
    }
    return { inicio: h.inicio, fin: h.fin, html: `<span class="offm" ${pos} data-key="${k}" data-ent="${esc(dd.id)}" title="No se tapa">${esc(real)}</span>` };
  });
  const res = Doc.pintar({ texto: T, estructura: E, marcas: A.marcas, piezas, autor: autorAnon });
  hojaAnon.pintar({ ...res, cabecera: cabeceraMargen(res, autorAnon, A.marcas) });
  pintarMarcas('anon', E);
  $('#doc-hint-extra').hidden = !(E && E.rangos && (E.rangos.tachado || E.rangos.comentarios));
  // Apariciones (cada vez que sale un dato en el texto); el panel cuenta datos distintos
  const total = A.hall.length, ap = (k) => (k === 1 ? 'aparición' : 'apariciones');
  $('#stat').textContent = on === total ? `Se ${on === 1 ? 'tapa' : 'tapan'} ${on} ${ap(on)}` : `Se ${on === 1 ? 'tapa' : 'tapan'} ${on} de ${total} ${ap(total)}`;
}

/* ---------- Panel de datos ---------- */
function cuenta() {
  const c = {};
  A.datos.forEach((d) => (c[d.id] = { all: 0, on: 0 }));
  A.hall.forEach((h) => {
    const x = c[h.dato_id]; if (!x) return;
    x.all++; if (isOn(h)) x.on++;
    const z = zonaDe(h.inicio); if (z) { x.zonas = x.zonas || {}; x.zonas[z] = (x.zonas[z] || 0) + 1; }
  });
  return c;
}
// Dónde cae una posición del texto, si no es el cuerpo: lo tachado, los comentarios, el encabezado…
// (para avisar en el panel de los datos que se ven menos)
let zonasDe = { doc: null, f: () => null };
function zonaDe(pos) {
  if (!A.doc) return null;
  if (zonasDe.doc !== A.doc) {
    const E = A.doc.estructura, tramos = [];
    if (E) {
      const rg = E.rangos || {};
      if (rg.tachado) tramos.push([rg.tachado[0], rg.tachado[1], 'tachado']);
      if (rg.comentarios) tramos.push([rg.comentarios[0], rg.comentarios[1], 'comentario']);
      const recorre = (bs, z) => (bs || []).forEach((b) => {
        (b.contenido || []).forEach((t) => { if (t.fin > t.inicio && !t.tachado) tramos.push([t.inicio, t.fin, z]); });
        recorre(b.bloques, z);
        (b.filas || []).forEach((f) => (f.celdas || []).forEach((c) => recorre(c.bloques, z)));
      });
      for (const sc of E.secciones || []) {
        const z = { encabezado: 'encabezado', pie: 'pie', notas_pie: 'nota', notas_final: 'nota' }[sc.tipo];
        if (z) recorre(sc.bloques, z);
      }
    }
    zonasDe = { doc: A.doc, f: (p) => { const t = tramos.find(([a, b]) => a <= p && p < b); return t ? t[2] : null; } };
  }
  return zonasDe.f(pos);
}
function dondeTxt(c) {
  const partes = [];
  for (const [z, n] of Object.entries(c.zonas || {})) {
    const que = { tachado: 'texto tachado', comentario: n === 1 ? 'un comentario' : 'comentarios', encabezado: 'el encabezado', pie: 'el pie de página', nota: n === 1 ? 'una nota' : 'notas' }[z];
    partes.push(n === c.all ? `en ${que}` : `${n} en ${que}`);
  }
  return partes.join(' · ');
}
function rowHtml(d, c, quitarSiempre) {
  const off = A.offEnt.has(d.id), ty = tipo(d.tipo);
  const otras = (d.variantes || []).filter((v) => v !== d.valor);
  const veces = c.all === 0 ? 'no aparece en este informe' : c.on === c.all || off ? `${c.all} ${c.all === 1 ? 'vez' : 'veces'}` : `se tapan ${c.on} de ${c.all} veces`;
  const meta = [otras.length ? `también «${otras.map(esc).join('», «')}»` : '', veces, esc(dondeTxt(c))].filter(Boolean).join(' · ');
  const sub = off ? 'no se tapa' : subDe(d);
  const x = quitarSiempre != null
    ? `<button class="x" data-del="${esc(quitarSiempre)}" title="Quitar de «Siempre tapar»" aria-label="Quitar ${esc(quitarSiempre)} de Siempre tapar">${X_ICO}</button>`
    : d.manual ? `<button class="x" data-delman="${esc(d.id)}" title="Dejar de taparlo" aria-label="Dejar de tapar ${esc(d.valor)}">${X_ICO}</button>` : '<span></span>';
  return `<label class="row t-${ty.cls}${off ? ' off' : ''}">
    <input type="checkbox" class="cb" data-ent="${esc(d.id)}" ${off ? '' : 'checked'} aria-label="Tapar ${esc(d.valor)}">
    <span class="l1"><span class="val">${esc(d.valor)}</span><span class="to"><span class="arrow">→</span><span class="sub">${esc(sub)}</span></span></span>${x}
    <span class="meta">${meta}</span>
  </label>`;
}
// Quien hizo cambios o comentarios en el Word: siempre pasa a «Revisor n» (no se puede desmarcar)
function autoresHtml() {
  const E = A.doc && A.doc.estructura, autores = (E && E.autores) || [];
  if (!autores.length) return '';
  const r = Doc.resumen(E);
  return section('autores', 'Autores de cambios y comentarios', autores.length, 't-persona', autores.map((a, i) => {
    const x = r.porAutor.get(i) || { cambios: 0, comentarios: 0 };
    const que = [x.cambios ? `${x.cambios} ${x.cambios === 1 ? 'cambio' : 'cambios'}` : '', x.comentarios ? `${x.comentarios} ${x.comentarios === 1 ? 'comentario' : 'comentarios'}` : ''].filter(Boolean).join(' y ');
    return `<div class="row fija t-persona" title="Se cambian siempre: el Word anonimizado no dice quién hizo cada cambio">
      <input type="checkbox" class="cb" checked disabled aria-label="${esc(a.nombre)}: se cambia siempre">
      <span class="l1"><span class="val">${esc(a.nombre)}</span><span class="to"><span class="arrow">→</span><span class="sub">Revisor ${i + 1}</span></span></span><span></span>
      <span class="meta">${que ? que + ' · ' : ''}se cambia siempre</span></div>`;
  }).join(''));
}
// Palabra de «Siempre tapar» que no aparece en este informe
function rowAusente(w) {
  return `<div class="row t-otro off" style="cursor:default">
    <input type="checkbox" class="cb" checked disabled aria-label="${esc(w)}: no aparece">
    <span class="l1"><span class="val">${esc(w)}</span></span>
    <button class="x" data-del="${esc(w)}" title="Quitar de «Siempre tapar»" aria-label="Quitar ${esc(w)} de Siempre tapar">${X_ICO}</button>
    <span class="meta">no aparece en este informe</span>
  </div>`;
}
function section(id, title, count, typeCls, body) {
  const open = !A.folded.has(id);
  return `<div class="sec">
    <button class="sec-h ${typeCls}" data-sec="${id}" aria-expanded="${open}">${CHEV}<span>${title}</span><span class="count">${count}</span></button>
    <div class="sec-b" ${open ? '' : 'hidden'}>${body}</div></div>`;
}
function renderPanel() {
  const p = $('#panel');
  if (!A.doc) { p.innerHTML = '<div class="empty-panel">Aquí aparecerán los datos detectados: nombres, direcciones, teléfonos, DNI…</div>'; $('#pan-sum').textContent = ''; return; }
  tapadoAMano();
  const c = cuenta(), todos = [...A.datos.values()];
  let html = '';
  for (const t of Object.keys(TYPES)) {
    const list = todos.filter((d) => d.tipo === t && !esSiempre(d));
    if (!list.length) continue;
    html += section(t, TYPES[t].plural, list.length, 't-' + TYPES[t].cls, list.map((d) => rowHtml(d, c[d.id])).join(''));
  }
  html += autoresHtml();
  const words = S.ajustes.siempre_tapar || [];
  const rows = words.map((w) => {
    const d = todos.find((x) => x.tipo === 'OTRO' && norm(x.valor) === norm(w));
    return d ? rowHtml(d, c[d.id], w) : rowAusente(w);
  }).join('');
  html += section('siempre', 'Siempre tapar', words.length, '', rows + `
    <form class="always-form" id="always-form">
      <input id="aw" placeholder="Añade una palabra (p. ej. el nombre del pueblo)" aria-label="Palabra que tapar siempre" spellcheck="false" autocomplete="off" autocorrect="off" autocapitalize="off">
      <button class="btn sm" type="submit">Añadir</button>
      <span class="full muted small">Se tapan en todos tus informes, también en los próximos.</span>
      <div class="full err-slot" id="always-err"></div>
    </form>`);
  p.innerHTML = html;
  const n = todos.filter((d) => !esSiempre(d)).length;
  $('#pan-sum').innerHTML = A.actualizando ? '<span class="busy small"><span class="spin"></span>Actualizando…</span>' : `${n} ${n === 1 ? 'dato distinto' : 'datos distintos'}`;
}

function renderAll() { montar(); renderInf(); renderDoc(); renderPanel(); closePops(); if (!A.doc) ponError('#act-err', ''); }
function cambiado() { A.hecho = null; ponError('#act-err', ''); renderDoc(); renderPanel(); }

// Forma de sustitución
function pintarModo() { $$('#v-anon .opt').forEach((o) => o.setAttribute('aria-checked', String(o.dataset.modo === A.modo))); }
$$('#v-anon .opt').forEach((b) => b.addEventListener('click', () => {
  A.modo = b.dataset.modo; pintarModo(); pintarCodigo(); closePops(); cambiado();
  if (S.ajustes.recordar_modo && S.ajustes.modo_defecto !== A.modo) guardarAjustes({ modo_defecto: A.modo }, '#met-err');
}));
$('#remember').addEventListener('change', async (e) => {
  const ok = await guardarAjustes({ recordar_modo: e.target.checked, modo_defecto: A.modo }, '#met-err');
  if (!ok) e.target.checked = !e.target.checked;
});
$$('[data-view]').forEach((b) => b.addEventListener('click', () => { A.view = b.dataset.view; closePops(); renderDoc(); }));

// Panel: casillas, plegar, quitar y añadir
$('#panel').addEventListener('click', (ev) => {
  const sh = ev.target.closest('[data-sec]');
  if (sh) { const id = sh.dataset.sec; A.folded.has(id) ? A.folded.delete(id) : A.folded.add(id); sh.setAttribute('aria-expanded', String(!A.folded.has(id))); sh.nextElementSibling.hidden = A.folded.has(id); return; }
  const del = ev.target.closest('[data-del]');
  if (del) {
    ev.preventDefault();
    const w = del.dataset.del;
    quitarSiempre(w);
    return;
  }
  const dm = ev.target.closest('[data-delman]');
  if (dm) {
    ev.preventDefault();
    const k = +dm.dataset.delman.slice(7);
    A.manual = A.manual.filter((_, i) => i !== k);
    // Los ids manual-N se renumeran: se limpian sus exclusiones
    A.offEnt = new Set([...A.offEnt].filter((id) => !id.startsWith('manual-')));
    for (const [kk, v] of [...A.offOcc]) if (v.startsWith('manual-')) A.offOcc.delete(kk);
    montar(); cambiado();
  }
});
async function quitarSiempre(w) {
  const lista = S.ajustes.siempre_tapar.filter((x) => x !== w);
  if (await guardarAjustes({ siempre_tapar: lista }, '#always-err')) { if (A.fuente) analizar(A.fuente, { mantener: true }); else renderPanel(); }
}
$('#panel').addEventListener('change', (ev) => {
  const cb = ev.target.closest('input[data-ent]');
  if (!cb) return;
  const id = cb.dataset.ent;
  if (cb.checked) { A.offEnt.delete(id); for (const [k, v] of [...A.offOcc]) if (v === id) A.offOcc.delete(k); }
  else A.offEnt.add(id);
  cambiado();
});
$('#panel').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const w = $('#aw').value.trim();
  if (!w) { ponError('#always-err', 'Escribe primero la palabra que quieres tapar siempre.'); return; }
  if (S.ajustes.siempre_tapar.some((x) => norm(x) === norm(w))) { ponError('#always-err', 'Esa palabra ya está en la lista.'); return; }
  if (await guardarAjustes({ siempre_tapar: [...S.ajustes.siempre_tapar, w] }, '#always-err')) {
    if (A.fuente) analizar(A.fuente, { mantener: true }); else renderPanel();
  }
});

// Documento: menú de una marca y «Tapar esto también»
let pop = null;
function closePops() { if (pop) { pop.remove(); pop = null; } }
// Los menús van dentro del lienzo (se mueven con el texto al desplazarlo), justo debajo de lo pulsado
function placePop(el, target, lz = $('#doc-scroll')) {
  lz.appendChild(el);
  const r = target.getBoundingClientRect(), b = lz.getBoundingClientRect();
  const x0 = lz.scrollLeft, maxLeft = x0 + lz.clientWidth - el.offsetWidth - 4;
  el.style.left = Math.max(x0 + 4, Math.min(r.left - b.left - lz.clientLeft + x0, maxLeft)) + 'px';
  el.style.top = (r.bottom - b.top - lz.clientTop + lz.scrollTop + 6) + 'px';
  pop = el;
}
$('#doc-scroll').addEventListener('click', (ev) => {
  const mk = ev.target.closest('mark.m, span.offm');
  if (!mk) return;
  const sel = getSelection(); if (sel && !sel.isCollapsed) return;
  closePops();
  const d = A.datos.get(mk.dataset.ent); if (!d) return;
  const k = mk.dataset.key, h = A.hall.find((x) => clave(x) === k && x.dato_id === d.id);
  const on = mk.tagName === 'MARK';
  const real = A.doc.texto.slice(h.inicio, h.fin);
  const el = document.createElement('div'); el.className = 'pop';
  el.innerHTML = on
    ? `<div class="pop-h"><b>${esc(real)}</b> → ${esc(subDe(d, h))}</div>
       <button class="item" data-a="one">${X_ICO}Quitar esta marca</button>
       <button class="item" data-a="all"><svg class="i" viewBox="0 0 24 24"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg>Quitar todas iguales</button>`
    : `<div class="pop-h"><b>${esc(real)}</b> no se tapa aquí</div>
       <button class="item" data-a="back"><svg class="i" viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg>Volver a taparlo</button>`;
  el.addEventListener('click', (e2) => {
    const a = e2.target.closest('[data-a]')?.dataset.a; if (!a) return;
    if (a === 'one') A.offOcc.set(k, d.id);
    if (a === 'all') A.offEnt.add(d.id);
    if (a === 'back') {
      A.offOcc.delete(k);
      if (A.offEnt.has(d.id)) { A.offEnt.delete(d.id); for (const [kk, v] of [...A.offOcc]) if (v === d.id) A.offOcc.delete(kk); }
    }
    closePops(); cambiado();
  });
  placePop(el, mk);
  ev.stopPropagation();
});
let selTxt = '';
// Lo seleccionado se lee del texto por posiciones (data-i de cada trozo): así no cuentan las
// etiquetas de lista, lo que se ve en lugar de un dato tapado ni lo que la página no enseña
function onSelection() {
  const sel = getSelection();
  if (!sel || sel.isCollapsed || !A.doc || !sel.rangeCount) return;
  const rg = Doc.seleccion($('#hoja-anon'));
  if (!rg) return;
  const t = A.doc.texto.slice(rg.inicio, rg.fin).replace(/\s+/g, ' ').trim();
  if (t.length < 2 || t.length > 120) return;
  selTxt = t;
  closePops();
  const el = document.createElement('div'); el.className = 'tap-btn';
  el.innerHTML = '<button class="btn sm" data-tap><svg class="i" viewBox="0 0 24 24"><rect x="4" y="9" width="16" height="6" rx="1" fill="currentColor"/></svg>Tapar esto también</button>';
  const btn = el.querySelector('button');
  btn.addEventListener('mousedown', (e) => e.preventDefault());
  const range = sel.getRangeAt(0), rects = range.getClientRects();
  const ancla = { getBoundingClientRect: () => rects[rects.length - 1] || range.getBoundingClientRect() };
  // Al pulsarlo, qué es: así lleva un sustituto de su tipo (nombre, calle, localidad o centro inventado)
  btn.addEventListener('click', (ev) => {
    ev.stopPropagation();   // si no, el clic llega al documento y cierra el menú recién abierto
    const txt = selTxt;
    const r0 = el.getBoundingClientRect(), aqui = { getBoundingClientRect: () => ({ left: r0.left, bottom: r0.top - 2 }) };
    getSelection().removeAllRanges(); closePops();
    const menu = document.createElement('div'); menu.className = 'pop tap-tipos';
    menu.setAttribute('role', 'menu'); menu.setAttribute('aria-label', '¿Qué es?');
    menu.innerHTML = `<div class="pop-h">¿Qué es «<b>${esc(txt.length > 40 ? txt.slice(0, 38) + '…' : txt)}</b>»?</div>`
      + TIPOS_TAPAR.map(([t, nombre]) => `<button class="item" role="menuitem" data-tipo="${t}"><span class="sw t-${tipo(t).cls}" aria-hidden="true"></span>${esc(nombre)}</button>`).join('')
      + '<div class="err-slot" id="tap-err"></div>';
    menu.addEventListener('click', async (e2) => {
      const b = e2.target.closest('[data-tipo]'); if (!b || b.disabled) return;
      $$('[data-tipo]', menu).forEach((x) => { x.disabled = true; });
      try { await taparAMano(txt, b.dataset.tipo); closePops(); }
      catch (e) { $$('[data-tipo]', menu).forEach((x) => { x.disabled = false; }); ponError('#tap-err', mensaje(e, 'No he podido taparlo.')); }
    });
    placePop(menu, aqui);
    menu.querySelector('[data-tipo]').focus();
  });
  placePop(el, ancla);
}
const TIPOS_TAPAR = [['PERSONA', 'Persona'], ['DIRECCION', 'Dirección'], ['LOCALIDAD', 'Localidad'], ['CENTRO', 'Centro u organización'], ['OTRO', 'Otro']];
// Tapa a mano un texto en todo el informe. Con un tipo que no es «Otro», el servidor dice qué
// sustituto lleva en cada forma (y con «Usar las mismas»), sin cambiar el de ningún otro dato.
async function taparAMano(txt, ty = 'OTRO') {
  if (A.manual.some((x) => norm(x.texto) === norm(txt))) return;
  const man = { texto: txt, tipo: ty, sust: null };
  if (ty !== 'OTRO') man.sust = await registrarTapado(man);
  A.manual.push(man);
  montar();
  const id = 'manual-' + A.manual.indexOf(man);
  if (!A.hall.some((h) => h.dato_id === id)) {
    // Todo lo seleccionado ya estaba marcado: nada nuevo que tapar
    A.manual = A.manual.filter((x) => x !== man); montar();
  }
  cambiado();
}
async function registrarTapado(man) {
  const r = await api('/api/tapado', { method: 'POST', json: { documento_id: A.doc.documento_id, texto: man.texto, tipo: man.tipo } });
  return { sustitutos: r.sustitutos, ...(r.sustitutos_previo ? { sustitutos_previo: r.sustitutos_previo } : {}) };
}
$('#hoja-anon').addEventListener('mouseup', () => setTimeout(onSelection, 0));
$('#hoja-anon').addEventListener('touchend', () => setTimeout(onSelection, 250));
document.addEventListener('click', (ev) => {
  if (pop && !pop.contains(ev.target) && !ev.target.closest('mark.m, span.offm') && getSelection().isCollapsed) closePops();
});
document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape') closePops(); });

/* ---------- Paso 4: copiar y descargar ---------- */
// Si ya se anonimizó con las mismas elecciones, se reutiliza: no se duplica en el historial.
async function anonimizar() {
  const pet = peticionAnonimizar(), k = JSON.stringify(pet);
  if (A.hecho && A.hecho.clave === k) return A.hecho;
  await cuandoListo();
  const r = await api('/api/anonimizar', { method: 'POST', json: pet });
  A.hecho = { clave: k, informe_id: r.informe_id, texto_anonimizado: r.texto_anonimizado, modo: pet.modo, codigo: r.codigo || null };
  H.sucio = true;
  if (!TUT.activo) S.historialVacio = false;
  return A.hecho;
}
async function accionAnon(btn, fn) {
  if (!A.doc) { ponError('#act-err', 'Primero carga un informe en el paso 1.'); return; }
  if (btn.disabled) return;
  btn.disabled = true; ponError('#act-err', '');
  try { await fn(); flashLabel(btn); }
  catch (e) { ponError('#act-err', e.message === 'portapapeles' ? 'No he podido copiar el texto. Prueba con «Descargar».' : mensaje(e, e.que || 'No he podido anonimizar el informe.')); }
  finally { btn.disabled = false; }
}
$('#copy-anon').addEventListener('click', (e) => { const b = e.currentTarget; accionAnon(b, async () => { const r = await anonimizar(); await copiar(r.texto_anonimizado); }); });
$('#dl-anon').addEventListener('click', (e) => {
  const b = e.currentTarget;
  accionAnon(b, async () => {
    const r = await anonimizar();
    const n = A.doc.nombre || 'informe.txt', base = n.replace(/\.[^.]+$/, ''), x = ext(n) || A.doc.formato || 'txt';
    const de = A.doc.documento_id;
    // p. ej. 409: un informe anonimizado con una versión anterior; el servidor dice qué hacer (detail)
    let nombre;
    try { nombre = await descargar(`/api/informes/${encodeURIComponent(r.informe_id)}/anonimizado`, `${base} (anonimizado).${x}`); }
    catch (e) { e.que = 'No he podido descargar el informe anonimizado.'; throw e; }
    DL.anon = { nombre, de }; pintarNotasDescarga();
  });
});
function pintarBotonDescarga() {
  const f = A.doc ? (A.doc.formato || ext(A.doc.nombre)) : 'docx';
  $('#dl-anon-l').textContent = f === 'docx' ? 'Descargar Word anonimizado' : 'Descargar texto anonimizado';
}

/* =====================================================================
 * 2. RESTAURAR
 * ===================================================================== */
const R = {
  texto: '', archivo: null,
  respuesta_id: null, candidatos: [], buscando: false, err: '',
  chosen: null, chosenInfo: null, via: null, open: false, q: '', lista: null,
  resultado: null, restaurando: false, resErr: '',
  correcciones: {}, hechas: [], ignored: new Set(), folded: new Set(),
  textos: {},           // texto encontrado -> texto que escribe la usuaria en «Cambiar por…» (va al servidor)
  editando: new Map(),  // texto encontrado -> {j, sel, texto}: «Cambiar por…» abierto en su globo (sobrevive al repintar)
  enfocar: null,        // {s, que: 'sel'|'txt'|'abrir'}: qué enfocar tras el próximo repintado
  estructura: null,   // la del Word (o texto) tal como llegó: para saber qué autores se han restaurado
  cargadoEn: null, marcas: 'todas',
  tablas: new Map(),   // informe_id -> detalle del historial (con tabla)
};
let pedidoResp = 0;

// 'codigo': la respuesta lleva el código de un informe (sin dudas) · 'varios': códigos de dos o más
// informes · Plan B, por parecido (sin código): 'seguro' | 'dudoso' | 'ninguno'.
const seguros = () => R.candidatos.filter((c) => c.confianza === 'seguro');
function caso() {
  const c = R.candidatos;
  if (!c.length) return 'ninguno';
  const s = seguros().length;
  if (s === 1) return 'codigo';
  if (s > 1) return 'varios';
  if (c[0].confianza === 'muy_probable' && !(c[1] && c[1].confianza === 'muy_probable')) return 'seguro';
  return c.some((x) => x.confianza !== 'poco_probable') ? 'dudoso' : 'ninguno';
}
const hayRespuesta = () => R.respuesta_id != null;
const effective = () => R.chosen ?? (hayRespuesta() && ['codigo', 'seguro'].includes(caso()) ? R.candidatos[0].informe_id : null);
// Sin porcentajes: con código, «Seguro»; por parecido, en palabras
const confOf = (c) => c === 'seguro' ? ['Seguro', 'c-hi'] : c === 'muy_probable' ? ['Se parece mucho', 'c-hi'] : c === 'probable' ? ['Se parece algo', 'c-mid'] : ['Se parece poco', 'c-lo'];
const infoInforme = (id) => R.candidatos.find((c) => c.informe_id === id) || (R.chosenInfo && R.chosenInfo.informe_id === id ? R.chosenInfo : null)
  || (H.items || []).find((x) => x.informe_id === id) || (R.lista || []).find((x) => x.informe_id === id) || R.tablas.get(id) || null;
const porque = (c) => c.motivo || '';
// Código de informe dentro de una etiqueta («[M2P-PERSONA_1]», «m2p persona 1»), o null
function codigoEn(t) {
  const m = /^\W*([A-Za-z2-9]{3})(\s*[-_‐–—]\s*|\s+)?[A-Za-zÁÉÍÓÚáéíóú]{3}/.exec(String(t || ''));
  if (!m) return null;
  const c = m[1].toUpperCase();
  if (!/^[A-HJ-NP-Z2-9]{3}$/.test(c)) return null;
  return /\d/.test(c) || /[-_‐–—]/.test(m[2] || '') ? c : null;
}

/* ---------- Paso 1: lo que devuelve la IA ---------- */
async function buscarOrigen() {
  const yo = ++pedidoResp;
  R.buscando = true; R.err = ''; renderDet();
  try {
    let r;
    if (R.archivo) { const fd = new FormData(); fd.append('archivo', R.archivo, R.archivo.name); r = await api('/api/respuestas', { method: 'POST', form: fd }); }
    else r = await api('/api/respuestas', { method: 'POST', json: { texto: R.texto } });
    if (yo !== pedidoResp) return;
    R.respuesta_id = r.respuesta_id; R.candidatos = r.candidatos || [];
    R.estructura = r.estructura || null;
    R.buscando = false;
    // Word de la IA: se enseña el texto leído en el recuadro (si se edita, pasa a usarse ese texto)
    if (R.archivo && typeof r.texto === 'string') { R.texto = r.texto; $('#ia').value = r.texto; }
    if (R.via === 'user') { R.chosen = null; R.via = null; }
    R.open = false; R.q = '';
    limpiarResultado();
    renderRest();
    $('#det').parentElement.scrollTop = 0;
    restaurar();
  } catch (e) {
    if (yo !== pedidoResp) return;
    R.buscando = false; R.respuesta_id = null; R.candidatos = [];
    R.err = mensaje(e, R.archivo ? 'No he podido leer el Word de la IA.' : 'No he podido revisar la respuesta.');
    renderRest();
  }
}
const buscarPronto = debounce(buscarOrigen, 600);
function limpiarResultado() {
  ponError('#act2-err', ''); R.resultado = null; R.resErr = ''; R.correcciones = {}; R.textos = {}; R.hechas = []; R.ignored.clear();
  R.editando = new Map(); R.enfocar = null;
}
$('#ia').addEventListener('input', () => {
  R.texto = $('#ia').value; R.archivo = null; R.estructura = null; pintarDropIa();
  pedidoResp++;
  R.respuesta_id = null; R.candidatos = []; R.err = ''; limpiarResultado();
  if (R.texto.trim()) { R.buscando = true; buscarPronto(); } else R.buscando = false;
  renderRest();
});
function usarArchivoIa(f) {
  const err = ext(f.name) === 'csv' ? 'Aquí va la respuesta de la IA a un informe: un Word (.docx) o un texto (.txt, .md). Las tablas (.csv) van solo de ida: no se restauran.'
    : comprobarArchivo(f);
  if (err) { R.err = err; renderRest(); return; }
  R.archivo = f; R.texto = ''; $('#ia').value = ''; R.cargadoEn = new Date(); R.estructura = null; pintarDropIa();
  R.respuesta_id = null; R.candidatos = []; limpiarResultado();
  buscarOrigen();
}
function pintarDropIa() { pintarIa(); }
// Paso 1: con un Word, su ficha (nombre y lo que trae); sin él, el recuadro para pegar
function pintarIa() {
  const box = $('#ia-box'), arch = $('#ia-archivo');
  if (!R.archivo) { box.hidden = false; arch.hidden = true; arch.innerHTML = ''; return; }
  box.hidden = true; arch.hidden = false;
  const f = ext(R.archivo.name);
  arch.innerHTML = `<div class="file">${extIco(R.archivo.name)}<div style="min-width:0"><div class="file-name">${esc(R.archivo.name)}</div><div class="muted small">${f === 'docx' ? 'Word' : f === 'md' ? 'Markdown' : 'Texto'}${R.cargadoEn ? ' · cargado a las ' + hhmm(R.cargadoEn) : ''}</div></div></div>
    ${R.estructura ? traeHtml(R.estructura) : ''}
    <div class="file-row"><button class="btn sec sm" data-ia="otro">Elegir otro Word</button><button class="link" data-ia="pegar">o pega el texto</button></div>`;
}
$('#ia-archivo').addEventListener('click', (ev) => {
  const b = ev.target.closest('[data-ia]'); if (!b) return;
  if (b.dataset.ia === 'otro') { const i = $('#ia-file'); i.value = ''; i.click(); return; }
  // Pegar texto en vez del Word: se empieza de cero con el recuadro vacío
  pedidoResp++;
  R.archivo = null; R.texto = ''; R.estructura = null; R.respuesta_id = null; R.candidatos = []; R.buscando = false; R.err = '';
  $('#ia').value = ''; limpiarResultado(); renderRest();
  $('#ia').focus();
});
$('#ia-pick').addEventListener('click', () => { const i = $('#ia-file'); i.value = ''; i.click(); });
$('#ia-file').addEventListener('change', (e) => { const f = e.target.files[0]; if (f) usarArchivoIa(f); });
zonaSoltar($('#v-rest'), usarArchivoIa);

/* ---------- Paso 2: de qué informe viene ---------- */
function candHtml(c, why, choose, extra = '', conCodigo = false) {
  const info = infoInforme(c.informe_id) || c;
  const modo = info.modo ? ' · ' + (MODOS[info.modo] || info.modo) : '';
  const cod = c.codigo || info.codigo;
  const [w, cls] = confOf(c.confianza);
  const nombre = conCodigo && cod ? `${esc(info.nombre)} <span class="cod-n">(código ${esc(cod)})</span>` : esc(info.nombre);
  return `<div class="cand">${extIco(info.nombre)}<div class="cand-b"><div class="nm">${nombre}</div><div class="mt">Anonimizado ${cuandoFrase(info.fecha)}${esc(modo)}${cod && !conCodigo ? ' · código ' + esc(cod) : ''}</div>
    ${why != null && c.confianza ? `<div class="why"><span class="conf ${cls}">${w}</span> ${esc(why)}</div>` : ''}</div>
    ${choose ? `<button class="btn sm" data-pick="${esc(c.informe_id)}">Es este</button>` : ''}${extra}</div>`;
}
function renderDet() {
  const d = $('#det');
  let h = '';
  const k = caso();
  if (R.chosen != null) {
    const info = infoInforme(R.chosen) || { informe_id: R.chosen, nombre: 'Informe', fecha: null };
    h += `<p class="det-lead">${R.via === 'hist' ? 'Elegido desde el historial:' : 'Elegido por ti:'}</p>${candHtml({ ...info, confianza: null }, null, false, `<button class="btn sec sm" data-toggle aria-expanded="${R.open}">Cambiar ▾</button>`)}
      <div class="det-acts">${hayRespuesta() ? '<button class="link" data-auto>Que lo busque el programa</button>' : ''}</div>`;
  } else if (R.buscando) {
    h += `<p class="busy" style="margin:0"><span class="spin"></span>Buscando de qué informe viene…</p>`;
  } else if (!hayRespuesta()) {
    h += `<p class="muted" style="margin:0">Pega la respuesta de la IA en el paso 1 y aquí verás de qué informe viene.</p>
      <div class="det-acts" style="margin-top:12px"><button class="btn sec sm" data-toggle aria-expanded="${R.open}">Elegirlo yo de la lista ▾</button></div>`;
  } else if (k === 'codigo') {
    // la respuesta lleva el código del informe: viene de ahí, sin dudas
    h += `<p class="det-lead">Viene de:</p>${candHtml(R.candidatos[0], porque(R.candidatos[0]), false, `<button class="btn sec sm" data-toggle aria-expanded="${R.open}">No es este ▾</button>`, true)}`;
  } else if (k === 'varios') {
    const cs = seguros();
    const cods = cs.map((c) => c.codigo).filter(Boolean);
    const lista = cods.length > 1 ? cods.slice(0, -1).join(', ') + ' y ' + cods[cods.length - 1] : cods.join('');
    h += `<p class="det-lead warnline">${WARN_ICO}<span>La respuesta trae etiquetas de ${cs.length} informes distintos (códigos ${esc(lista)}). Elige de cuál devolver los datos: las etiquetas ${cs.length === 2 ? 'del otro' : 'de los otros'} se quedarán marcadas.</span></p>`
      + '<div class="cands">' + cs.map((c) => candHtml(c, porque(c), true, '', true)).join('') + '</div>'
      + `<div class="det-acts"><button class="btn sec sm" data-toggle aria-expanded="${R.open}">Ninguno de estos ▾</button></div>`;
  } else if (k === 'seguro') {
    h += `<p class="det-lead">Parece que viene de:</p>${candHtml(R.candidatos[0], porque(R.candidatos[0]), false, `<button class="btn sec sm" data-toggle aria-expanded="${R.open}">No es este ▾</button>`)}`;
  } else if (k === 'dudoso') {
    const cs = R.candidatos.filter((c) => c.confianza !== 'poco_probable').slice(0, 3);
    const lead = cs.length === 1 ? 'No estoy seguro de que venga de este informe. Confírmalo o búscalo en la lista.'
      : cs.length === 2 ? 'No estoy seguro: dos informes se parecen mucho. Elige cuál es.' : `No estoy seguro: ${cs.length} informes se parecen mucho. Elige cuál es.`;
    const no = cs.length === 1 ? 'No es este ▾' : cs.length === 2 ? 'Ninguno de los dos ▾' : 'Ninguno de estos ▾';
    h += `<p class="det-lead warnline">${WARN_ICO}<span>${lead}</span></p>`
      + '<div class="cands">' + cs.map((c) => candHtml(c, porque(c), true)).join('') + '</div>'
      + `<div class="det-acts"><button class="btn sec sm" data-toggle aria-expanded="${R.open}">${no}</button></div>`;
  } else {
    h += `<p class="det-lead warnline">${WARN_ICO}<span>No encuentro de qué informe viene. Búscalo en la lista:</span></p>`;
  }
  h += errHtml(R.err);
  const open = R.open || (hayRespuesta() && !R.buscando && k === 'ninguno' && R.chosen == null);
  if (open) h += `<div class="ipick"><label class="search"><svg class="i" viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg><input id="picker-q" type="search" value="${esc(R.q)}" placeholder="Buscar por nombre, código o lo que pone…" aria-label="Buscar informe" spellcheck="false" autocomplete="off"></label>
      <div class="muted small" style="padding:8px 8px 0">${hayRespuesta() ? 'Ordenados por parecido con lo que has pegado' : 'Los más recientes primero'}</div><ul class="plist wp" id="plist" role="listbox"></ul><div class="err-slot" id="plist-err"></div></div>`;
  d.innerHTML = h;
  if (open) { pickerList(); if (R.lista == null) cargarLista(); }
}
async function cargarLista() {
  try {
    R.lista = await api('/api/historial?q=' + encodeURIComponent(R.q));
    ponError('#plist-err', '');
  } catch (e) { R.lista = []; ponError('#plist-err', mensaje(e, 'No he podido cargar la lista de informes.')); }
  if ($('#plist')) pickerList();
}
const cargarListaPronto = debounce(cargarLista, 250);
function pickerList() {
  const ul = $('#plist'); if (!ul) return;
  if (R.lista == null) { ul.innerHTML = '<li class="none"><span class="busy"><span class="spin"></span>Cargando…</span></li>'; return; }
  const sim = new Map(R.candidatos.map((c) => [c.informe_id, c.parecido || 0]));
  const conf = new Map(R.candidatos.map((c) => [c.informe_id, c.confianza]));
  const eff = effective();
  const items = [...R.lista].sort((a, b) => (sim.get(b.informe_id) ?? -1) - (sim.get(a.informe_id) ?? -1) || String(b.fecha).localeCompare(String(a.fecha)));
  ul.innerHTML = items.length ? items.map((f) => `<li><button role="option" data-i="${esc(f.informe_id)}" aria-selected="${f.informe_id === eff}">
      <svg class="i ck" viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg><span class="nm">${esc(f.nombre)}</span><span class="mt">${esc(cuando(f.fecha))} · ${esc(MODOS[f.modo] || f.modo || '')}${f.codigo ? ' · código ' + esc(f.codigo) : ''}${conf.has(f.informe_id) ? ' · <b>' + esc(confOf(conf.get(f.informe_id))[0].toLowerCase()) + '</b>' : ''}</span></button></li>`).join('')
    : `<li class="none">${R.q ? 'No hay ningún informe con eso.' : 'Todavía no hay informes en el historial.'}</li>`;
}
$('#det').addEventListener('input', (ev) => { if (ev.target.id === 'picker-q') { R.q = ev.target.value; cargarListaPronto(); } });
$('#det').addEventListener('click', (ev) => {
  const t = ev.target.closest('button'); if (!t) return;
  if (t.hasAttribute('data-toggle')) {
    R.open = !R.open; R.q = ''; R.lista = null; renderDet();
    if (R.open && !isTouch) $('#picker-q')?.focus();   // en móvil no: el teclado sale solo si se toca el buscador
    return;
  }
  if (t.hasAttribute('data-auto')) { R.chosen = null; R.chosenInfo = null; R.via = null; R.open = false; limpiarResultado(); renderRest(); restaurar(); return; }
  const id = t.dataset.pick ?? t.dataset.i;
  if (id != null) {
    const info = (R.lista || []).find((x) => String(x.informe_id) === id) || R.candidatos.find((x) => String(x.informe_id) === id);
    R.chosen = info ? info.informe_id : id; R.chosenInfo = info || null; R.via = 'user'; R.open = false;
    limpiarResultado(); renderRest(); restaurar();
  }
});

/* ---------- Paso 3: restaurar ---------- */
async function tablaDe(id) {
  if (R.tablas.has(id)) return R.tablas.get(id);
  const t = await api('/api/historial/' + encodeURIComponent(id));
  R.tablas.set(id, t);
  return t;
}
let pedidoRest = 0;
let restaurandoYa = Promise.resolve();   // la descarga espera a que acabe la última restauración pedida
function restaurar() {
  const p = restaurarYa();
  restaurandoYa = p.catch(() => {});
  return p;
}
async function restaurarYa() {
  const id = effective();
  if (id == null || !hayRespuesta()) { renderRest(); return; }
  const yo = ++pedidoRest;
  R.restaurando = true; R.resErr = ''; renderRest();
  await cuandoListo();
  try {
    const [res] = await Promise.all([
      api(`/api/respuestas/${encodeURIComponent(R.respuesta_id)}/restaurar`, { method: 'POST', json: { informe_id: id, correcciones: R.correcciones, textos: R.textos } }),
      tablaDe(id).catch(() => null),
    ]);
    if (yo !== pedidoRest) return;
    R.resultado = res; H.sucio = true;
  } catch (e) {
    if (yo !== pedidoRest) return;
    R.resErr = mensaje(e, 'No he podido restaurar el texto.', 'Ese informe ya no está en el historial. Elige otro en el paso 2.');
  } finally {
    if (yo === pedidoRest) { R.restaurando = false; renderRest(); }
  }
}
function tablaHtml(tabla, folded, attr) {
  let h = '';
  for (const t of Object.keys(TYPES)) {
    const rows = (tabla || []).filter((r) => (TYPES[r.tipo] ? r.tipo : 'OTRO') === t);
    if (!rows.length) continue;
    const id = 'tb-' + t, open = !folded.has(id), ty = TYPES[t];
    h += `<div class="sec"><button class="sec-h t-${ty.cls}" ${attr}="${id}" aria-expanded="${open}">${CHEV}<span>${ty.plural}</span><span class="count">${rows.length}</span></button>
      <div class="sec-b" ${open ? '' : 'hidden'}>${rows.map((r) => `<div class="tabrow t-${ty.cls}"><span class="lab">${esc(r.sustituto)}</span><span class="muted">→</span><span class="real">${esc(r.valor)}</span></div>`).join('')}</div></div>`;
  }
  return h || placeholder('Este informe no tiene datos tapados.');
}
function renderRest() {
  renderDet();
  pintarIa();
  pintarNotasDescarga();
  const wc = $('#warn-count'), eff = effective();
  const det = eff != null ? R.tablas.get(eff) : null;
  if (eff == null) {
    $('#tab-note').textContent = 'Guardada solo en este PC.';
    $('#tabla').innerHTML = placeholder('Cuando se sepa de qué informe viene, aquí verás su tabla.');
  } else {
    const info = infoInforme(eff);
    const cod = (det && det.codigo) || (info && info.codigo);
    $('#tab-note').textContent = `${info ? info.nombre + ' · ' : ''}${cod ? 'código ' + cod + ' · ' : ''}guardada solo en este PC.`;
    $('#tabla').innerHTML = det ? tablaHtml(det.tabla, R.folded, 'data-tsec') : placeholder(R.restaurando ? '<span class="busy"><span class="spin"></span>Cargando…</span>' : 'No he podido cargar la tabla de este informe.');
  }
  const quiet = (t) => {
    $('#hoja-rest').hidden = true; $('#res-vacio').hidden = false;
    $('#res-vacio').innerHTML = t ? placeholder(t) : '';
    wc.style.visibility = 'hidden'; $('#res-stat').textContent = ''; pintarMarcas('rest', null);
  };
  if (R.restaurando && !R.resultado) return quiet('<span class="busy"><span class="spin"></span>Devolviendo los datos a su sitio…</span>');
  if (R.resErr) { quiet(''); $('#res-vacio').innerHTML = `<div class="placeholder">${errHtml(R.resErr)}</div>`; return; }
  if (!hayRespuesta() && !R.buscando) return quiet('Aquí verás el texto con los datos reales devueltos a su sitio.');
  if (eff == null || !R.resultado) return quiet(R.buscando ? 'Aquí verás el texto con los datos reales devueltos a su sitio.' : 'Elige en el paso 2 de qué informe viene y aquí verás el texto con los datos reales.');
  pintarResultado(det);
}
// Autores del Word restaurado: «Revisor n» ha vuelto a ser la persona real (se ve comparando con el
// Word tal como llegó); los que puso la IA («ChatGPT») se quedan como estaban
function autorRest(i) {
  const E = R.resultado && R.resultado.estructura;
  const a = ((E && E.autores) || [])[i] || { nombre: 'Sin nombre' };
  const antes = ((R.estructura && R.estructura.autores) || [])[i];
  const cambiado = !!antes && antes.nombre !== a.nombre;
  return { nombre: a.nombre, ini: a.iniciales || inicialesDe(a.nombre), dato: cambiado, titulo: cambiado ? `Era «${antes.nombre}»` : '' };
}
const avisosOrdenados = () => [...((R.resultado && R.resultado.avisos) || [])].sort((a, b) => a.inicio - b.inicio);
// Lo que escribió la IA en un aviso: la clave de correcciones, textos, «Dejarlo así» y «Cambiar por…»
const claveAviso = (a) => a.encontrado || R.resultado.texto.slice(a.inicio, a.fin);
// Tipo de dato que dice una etiqueta («[C7Z-PERSONA_12]», «persona 12» → PERSONA), o null
function tipoDeEtiqueta(s) {
  const t = norm(s).toUpperCase();
  return Object.keys(TYPES).find((k) => k !== 'OTRO' && new RegExp(`(?:^|[^A-Z])${k.replace('_', '[ _]?')}(?:[^A-Z]|$)`).test(t)) || null;
}
const vecesTxt = (n) => (n === 1 ? 'Aparece 1 vez.' : `Aparece ${n} veces. ${n === 2 ? 'Se cambian las dos.' : 'Se cambian todas.'}`);
// «Cambiar por…» abierto en un globo: un dato de este informe (primero los del tipo de la etiqueta) u otro texto
function editorAviso(s, k, det, veces) {
  const ed = R.editando.get(s);
  const filas = (det && det.tabla) || [];
  const t = tipoDeEtiqueta(s);
  const mismo = t ? filas.filter((f) => f.tipo === t) : [];
  const resto = filas.filter((f) => !mismo.includes(f));
  const vals = [...mismo, ...resto].map((f) => 'd:' + f.dato_id);
  if (ed.sel !== 'otro' && !vals.includes(ed.sel)) ed.sel = vals[0] || 'otro';
  const otro = ed.sel === 'otro';
  const opt = (f) => `<option value="d:${esc(f.dato_id)}"${ed.sel === 'd:' + f.dato_id ? ' selected' : ''}>${esc(f.valor)}</option>`;
  const grupo = (titulo, fs) => (fs.length ? `<optgroup label="${esc(titulo)} de este informe">${fs.map(opt).join('')}</optgroup>` : '');
  return `<div class="campo"><label for="ed-sel-${k}">Cambiar por</label>`
    + `<select id="ed-sel-${k}" data-ed-sel="${esc(s)}">${grupo(tipo(t).plural, mismo)}${grupo(mismo.length ? 'Otros datos' : 'Datos', resto)}`
    + `<option value="otro"${otro ? ' selected' : ''}>Otro texto…</option></select>`
    + `<input id="ed-txt-${k}" data-ed-txt="${esc(s)}" aria-label="Texto nuevo" autocomplete="off" value="${esc(ed.texto)}"${otro ? '' : ' hidden'}></div>`
    + `<div class="ed-nota">${vecesTxt(veces)}</div>`;
}
function pintarResultado(det) {
  const wc = $('#warn-count'), r = R.resultado, T = r.texto, E = r.estructura || null;
  $('#res-vacio').hidden = true; $('#res-vacio').innerHTML = '';
  $('#hoja-rest').hidden = false;
  wc.style.visibility = '';
  const tabla = new Map(((det && det.tabla) || []).map((x) => [x.dato_id, x]));
  const piezas = [], globos = [];
  // Un aviso puede caer sobre un dato ya devuelto (una etiqueta deformada en un Word se restaura y avisa):
  // manda el aviso, que es lo que hay que mirar
  const avs = avisosOrdenados();
  for (const m of r.marcas || []) {
    if (avs.some((a) => a.inicio < m.fin && m.inicio < a.fin)) continue;
    if (m.a_mano) {   // escrito por la usuaria en «Cambiar por… → Otro texto»: no es un dato de la tabla
      piezas.push({ inicio: m.inicio, fin: m.fin, html: `<span class="r a-mano" data-ini="${m.inicio}" data-fin="${m.fin}" title="Cambiado a mano">${esc(T.slice(m.inicio, m.fin))}</span>` });
      continue;
    }
    const fila = tabla.get(m.dato_id), ty = tipo(fila ? fila.tipo : 'OTRO');
    piezas.push({ inicio: m.inicio, fin: m.fin, html: `<span class="r t-${ty.cls}" data-ini="${m.inicio}" data-fin="${m.fin}" title="${fila ? 'Era ' + esc(fila.sustituto) : ''}"><span class="tag">${ty.tag}</span>${esc(T.slice(m.inicio, m.fin))}</span>` });
  }
  // Avisos: el texto señalado en la página y su globo en el margen, a la misma altura
  const bal = (n, cls, titulo, cuerpo, botones, ancla, extra = '') => globos.push({ id: 'aviso-' + n, ancla,
    html: `<div class="bal aviso${cls}" data-g="aviso-${n}" id="aviso-${n}"><div class="bal-h"><span class="n">${n}</span><b>${titulo}</b></div><div class="bal-t">${cuerpo}</div>${extra}${botones ? `<div class="btns">${botones}</div>` : ''}</div>` });
  let n = 0, abiertos = 0, first = null;
  const cuenta = new Map(), vez = new Map();   // cuántas veces sale cada texto encontrado, y cuál es esta
  avs.forEach((a) => { const s = claveAviso(a); cuenta.set(s, (cuenta.get(s) || 0) + 1); });
  avs.forEach((a, ai) => {
    n++;
    const s = claveAviso(a);
    const j = vez.get(s) || 0; vez.set(s, j + 1);
    const ign = R.ignored.has(s), k = n;
    piezas.push({ inicio: a.inicio, fin: a.fin, html: `<span class="spot${ign ? ' ign' : ''}" id="spot-${k}" data-ini="${a.inicio}" data-fin="${a.fin}" title="Aviso ${k}">${esc(T.slice(a.inicio, a.fin))}<sup>${k}</sup></span>` });
    const ancla = () => document.getElementById('spot-' + k);
    if (ign) { bal(k, ' done', 'Se deja así', `«${esc(s)}» se deja como está. Recuerda cambiarlo a mano.`, `<button class="btn sec sm" data-unign="${esc(s)}">Deshacer</button>`, ancla); return; }
    abiertos++; first ??= k;
    const sug = a.sugerencia;
    // «Cambiar por…» abierto: en el globo en el que se abrió (si ya no está, en el primero con ese texto)
    const ed = R.editando.get(s);
    const aqui = !!ed && (ed.j === j || (ed.j >= cuenta.get(s) && j === 0));
    const editor = aqui ? editorAviso(s, k, det, cuenta.get(s)) : '';
    const cambiar = `<button class="btn sm" data-ed-ok="${esc(s)}"${aqui && ed.sel === 'otro' && !ed.texto.trim() ? ' disabled' : ''}>Cambiar</button>`
      + `<button class="btn sec sm" data-ed-no="${esc(s)}">Cancelar</button>`;
    const abrir = (txt, cls) => `<button class="btn${cls} sm" data-ed-abrir="${esc(s)}" data-j="${j}">${txt}</button>`;
    const dejar = `<button class="btn sec sm" data-ign="${esc(s)}">Dejarlo así</button>`;
    if (a.tipo === 'deformada' && sug) {
      const fila = tabla.get(sug.dato_id);
      bal(k, '', 'Etiqueta deformada', `No encuentro <b>${esc(sug.valor)}</b>${fila ? ` (${esc(fila.sustituto)})` : ''}. La IA parece haberlo escrito como «${esc(s)}».`,
        aqui ? cambiar : `<button class="btn sm" data-fix="${ai}">Sustituir por ${esc(sug.valor)}</button>${abrir('Otro…', ' sec')}${dejar}`, ancla, editor);
    } else if (a.tipo === 'deformada') {
      bal(k, '', 'No sé qué dato es', `La IA ha escrito «<b>${esc(s)}</b>» y no sé a qué dato de la tabla corresponde.`,
        aqui ? cambiar : abrir('Cambiar por…', '') + dejar, ancla, editor);
    } else if (codigoEn(s) && det && det.codigo !== codigoEn(s)) {
      const corto = `<b>${esc(s)}</b> es de otro informe (código ${esc(codigoEn(s))}), no de este${det.codigo ? ` (${esc(det.codigo)})` : ''}.`;
      bal(k, '', 'De otro informe', aqui ? corto : corto + ' Si es de ese informe, restaura esta respuesta también con aquel.',
        aqui ? cambiar : abrir('Cambiar por…', '') + dejar, ancla, editor);
    } else {
      const corto = `<b>${esc(s)}</b> no está en la tabla de este informe.`;
      bal(k, '', 'No está en la tabla', aqui ? corto : corto + ' La IA puede haberlo inventado o haberlo traído de otro texto.',
        aqui ? cambiar : abrir('Cambiar por…', '') + dejar, ancla, editor);
    }
  });
  // Las sustituciones ya confirmadas se quedan junto al dato que pusieron, con «Deshacer»
  R.hechas.forEach((x, i) => {
    n++;
    const txt = x.cambio ? `Cambiado «${esc(x.encontrado)}» por <b>${esc(x.valor)}</b>${x.veces > 1 ? ` (${x.veces} veces)` : ''}.`
      : `Sustituido «${esc(x.encontrado)}» por <b>${esc(x.valor)}</b>.`;
    bal(n, ' done', 'Arreglado', txt, `<button class="btn sec sm" data-unfix="${i}">Deshacer</button>`, () => Doc.ancla($('#res'), x.inicio));
  });
  const res = Doc.pintar({ texto: T, estructura: E, marcas: R.marcas, piezas, autor: autorRest });
  hojaRest.pintar({ ...res, cabecera: cabeceraMargen(res, autorRest, R.marcas), globos: [...res.globos, ...globos] });
  enfocarEditor();
  pintarMarcas('rest', E);
  const devueltos = (r.marcas || []).length;
  $('#res-stat').innerHTML = R.restaurando ? '<span class="busy small"><span class="spin"></span>Actualizando…</span>' : `${devueltos} ${devueltos === 1 ? 'aparición devuelta' : 'apariciones devueltas'}`;
  if (abiertos) { wc.className = 'warn-count'; wc.dataset.first = first; wc.innerHTML = `${WARN_ICO}<span>${abiertos} ${abiertos === 1 ? 'aviso' : 'avisos'}</span>`; }
  else { wc.className = 'warn-count ok'; wc.innerHTML = '<svg class="i" viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg><span>Sin avisos</span>'; }
}
$('#hoja-rest').addEventListener('click', (ev) => {
  const spot = ev.target.closest('.spot');
  if (spot) { hojaRest.flash('#aviso-' + spot.id.slice(5)); return; }
  const b = ev.target.closest('button'); if (!b || R.restaurando) return;
  if (b.dataset.fix != null) {
    const a = avisosOrdenados()[+b.dataset.fix]; if (!a || !a.sugerencia) return;
    const det = R.tablas.get(effective());
    const fila = det && (det.tabla || []).find((x) => x.dato_id === a.sugerencia.dato_id);
    const enc = claveAviso(a);
    R.correcciones = { ...R.correcciones, [enc]: fila ? fila.sustituto : a.sugerencia.valor };
    R.hechas.push({ inicio: a.inicio, encontrado: enc, valor: a.sugerencia.valor });
    R.editando.delete(enc);
    restaurar(); return;
  }
  if (b.dataset.unfix != null) {
    const x = R.hechas[+b.dataset.unfix]; if (!x) return;
    R.hechas = R.hechas.filter((_, i) => i !== +b.dataset.unfix);
    if (x.aMano) { const t = { ...R.textos }; delete t[x.encontrado]; R.textos = t; }
    else { const c = { ...R.correcciones }; delete c[x.encontrado]; R.correcciones = c; }
    restaurar(); return;
  }
  if (b.dataset.edAbrir != null) {
    const s = b.dataset.edAbrir;
    R.editando.set(s, { j: +b.dataset.j, sel: null, texto: '' });
    R.enfocar = { s, que: 'sel' };
  } else if (b.dataset.edNo != null) cerrarEditor(b.dataset.edNo);
  else if (b.dataset.edOk != null) { aplicarCambio(b.dataset.edOk); return; }
  else if (b.dataset.ign != null) { R.ignored.add(b.dataset.ign); R.editando.delete(b.dataset.ign); }
  else if (b.dataset.unign != null) R.ignored.delete(b.dataset.unign);
  else return;
  renderRest();
});
// «Cambiar por…»: elegir en la lista, escribir, Intro para cambiar y Escape para cancelar
const botonCambiar = (bal, ed) => { const b = bal && bal.querySelector('[data-ed-ok]'); if (b) b.disabled = ed.sel === 'otro' && !ed.texto.trim(); };
$('#hoja-rest').addEventListener('change', (ev) => {
  const sel = ev.target.closest('[data-ed-sel]'); if (!sel) return;
  const ed = R.editando.get(sel.dataset.edSel); if (!ed) return;
  ed.sel = sel.value;
  const bal = sel.closest('.bal'), inp = bal.querySelector('[data-ed-txt]');
  inp.hidden = ed.sel !== 'otro';
  botonCambiar(bal, ed);
  hojaRest.colocar();   // el globo cambia de alto: los de debajo se recolocan
  if (!inp.hidden) inp.focus();
});
$('#hoja-rest').addEventListener('input', (ev) => {
  const inp = ev.target.closest('[data-ed-txt]'); if (!inp) return;
  const ed = R.editando.get(inp.dataset.edTxt); if (!ed) return;
  ed.texto = inp.value;
  botonCambiar(inp.closest('.bal'), ed);
});
$('#hoja-rest').addEventListener('keydown', (ev) => {
  const t = ev.target.closest('[data-ed-sel], [data-ed-txt]'); if (!t) return;
  const s = t.dataset.edSel ?? t.dataset.edTxt;
  if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); cerrarEditor(s); renderRest(); }
  else if (ev.key === 'Enter' && t.dataset.edTxt != null) { ev.preventDefault(); aplicarCambio(s); }
});
function cerrarEditor(s) {
  const ed = R.editando.get(s); if (!ed) return;
  R.editando.delete(s);
  R.enfocar = { s, que: 'abrir', j: ed.j };   // el foco vuelve a «Cambiar por…» (u «Otro…») de ese globo
}
function enfocarEditor() {
  const f = R.enfocar; if (!f) return;
  R.enfocar = null;
  const q = `[data-ed-${f.que}="${CSS.escape(f.s)}"]`;
  // después de que la hoja coloque los globos (si no, el foco haría saltar la página arriba)
  requestAnimationFrame(() => {
    const raiz = $('#hoja-rest');
    const el = (f.j != null && raiz.querySelector(`${q}[data-j="${f.j}"]`)) || raiz.querySelector(q);
    if (el) el.focus();
  });
}
// Aplica lo elegido en «Cambiar por…»: un dato de la tabla va en correcciones; un texto escrito, en textos
function aplicarCambio(s) {
  const ed = R.editando.get(s); if (!ed || R.restaurando) return;
  const avs = avisosOrdenados().filter((a) => claveAviso(a) === s);
  const hecha = { inicio: avs.length ? avs[0].inicio : 0, encontrado: s, veces: avs.length, cambio: true };
  const c = { ...R.correcciones }, t = { ...R.textos };
  delete c[s]; delete t[s];
  if (ed.sel === 'otro') {
    const texto = ed.texto.trim(); if (!texto) return;
    t[s] = texto;
    R.hechas.push({ ...hecha, valor: texto, aMano: true });
  } else {
    const det = R.tablas.get(effective());
    const fila = det && (det.tabla || []).find((f) => 'd:' + f.dato_id === ed.sel); if (!fila) return;
    c[s] = fila.sustituto;
    R.hechas.push({ ...hecha, valor: fila.valor });
  }
  R.correcciones = c; R.textos = t;
  R.editando.delete(s);
  restaurar();
}
$('#tabla').addEventListener('click', (ev) => {
  const sh = ev.target.closest('[data-tsec]'); if (!sh) return;
  const id = sh.dataset.tsec; R.folded.has(id) ? R.folded.delete(id) : R.folded.add(id);
  sh.setAttribute('aria-expanded', String(!R.folded.has(id))); sh.nextElementSibling.hidden = R.folded.has(id);
});
// «1 aviso»: lleva al primero (con «Todas las marcas», para que se vea esté donde esté)
$('#warn-count').addEventListener('click', () => {
  const wc = $('#warn-count'); if (wc.classList.contains('ok')) return;
  const k = wc.dataset.first;
  if (R.marcas !== 'todas') { R.marcas = 'todas'; renderRest(); }
  requestAnimationFrame(() => {
    const estrecho = $('#hoja-rest').classList.contains('estrecho');
    const s = document.getElementById(estrecho ? 'aviso-' + k : 'spot-' + k) || document.getElementById('aviso-' + k);
    if (s) s.scrollIntoView({ behavior: 'smooth', block: 'center' });
    hojaRest.flash('#aviso-' + k);
  });
});

/* ---------- Paso 4: llevarse el texto ---------- */
async function accionRest(btn, fn) {
  if (!R.resultado) { ponError('#act2-err', 'Primero pega la respuesta de la IA y comprueba en el paso 2 de qué informe viene.'); return; }
  if (btn.disabled) return;
  btn.disabled = true; ponError('#act2-err', '');
  try {
    await restaurandoYa;   // con la última corrección ya aplicada
    if (!R.resultado) throw new ErrorApi(409, R.resErr || 'Primero hay que restaurar la respuesta.');
    await fn(); if (btn.querySelector(':scope > .swap')) flashLabel(btn); }
  catch (e) { ponError('#act2-err', e.message === 'portapapeles' ? 'No he podido copiar el texto. Prueba con «Descargar».' : mensaje(e, 'No he podido preparar el texto restaurado.')); }
  finally { btn.disabled = false; }
}
function nombreRestaurado(x) {
  const info = infoInforme(effective());
  const base = R.archivo ? R.archivo.name.replace(/\.[^.]+$/, '') : info ? String(info.nombre).replace(/\.[^.]+$/, '') : 'respuesta';
  return `${base} (restaurado).${x}`;
}
$('#copy-rest').addEventListener('click', (e) => { const b = e.currentTarget; accionRest(b, () => copiar(R.resultado.texto)); });
async function descargarRestaurado(formato) {
  const de = R.respuesta_id;
  const nombre = await descargar(`/api/respuestas/${encodeURIComponent(de)}/restaurado?formato=${formato}`, nombreRestaurado(formato));
  DL.rest = { nombre, de }; pintarNotasDescarga();
}
$('#dl-rest').addEventListener('click', (e) => { const b = e.currentTarget; accionRest(b, () => descargarRestaurado('docx')); });
$('#dl-rest-txt').addEventListener('click', (e) => { const b = e.currentTarget; accionRest(b, () => descargarRestaurado('txt')); });

/* =====================================================================
 * 3. HISTORIAL
 * ===================================================================== */
const H = { q: '', items: null, sucio: true, folded: new Set(), open: null, detalle: null, detErr: '', tab: 'tabla', confirm: null, confirmErr: '', tfold: new Set(), err: '' };
const GROUPS = [['hoy', 'Hoy'], ['semana', 'Esta semana'], ['antes', 'Anteriores']];
let pedidoHist = 0;
async function cargarHistorial(forzar = false) {
  if (!forzar && !H.sucio && H.items) return;
  const yo = ++pedidoHist;
  if (!H.items) renderHistList();
  try {
    const r = await api('/api/historial?q=' + encodeURIComponent(H.q));
    if (yo !== pedidoHist) return;
    H.items = r || []; H.err = ''; H.sucio = false;
  } catch (e) {
    if (yo !== pedidoHist) return;
    H.err = mensaje(e, 'No he podido cargar el historial.');
    if (!H.items) H.items = [];
  }
  renderHist();
}
const buscarHist = debounce(() => cargarHistorial(true), 250);
$('#h-q').addEventListener('input', (e) => { H.q = e.target.value.trim(); buscarHist(); });

function hiliteHit(txt, q) {
  const i = norm(txt).indexOf(norm(q));
  return !q || i < 0 ? esc(txt) : esc(txt.slice(0, i)) + '<mark>' + esc(txt.slice(i, i + q.length)) + '</mark>' + esc(txt.slice(i + q.length));
}
function hRow(f) {
  const id = String(f.informe_id);
  const hit = f.coincidencia_contenido;
  const status = f.restaurado_en ? `<span class="chip done">Restaurado el ${esc(ddmm(f.restaurado_en))}</span>` : '<span class="chip pend">Pendiente de restaurar</span>';
  return `<div class="hrow${H.open === id ? ' open' : ''}" data-h="${esc(id)}">
    <div class="hrow-main">${extIco(f.nombre)}<div><div class="nm">${H.q && !hit ? hiliteHit(f.nombre, H.q) : esc(f.nombre)}</div>
      <div class="mt">${esc(cuando(f.fecha))} · ${esc(MODOS[f.modo] || f.modo || '')} · ${f.n_datos ?? 0} datos tapados${f.codigo ? ` · código ${f.coincidencia_codigo ? '<mark>' + esc(f.codigo) + '</mark>' : esc(f.codigo)}` : ''}</div>${status}
      ${hit ? `<div class="hit">Sale «${hiliteHit(hit, H.q)}» dentro del informe</div>` : ''}</div></div>
    <div class="hrow-acts">
      <button class="btn sec sm" data-act="open">Abrir</button>
      <button class="btn sec sm" data-act="rest">Restaurar respuesta</button>
      <button class="btn sec sm danger" data-act="del">Borrar</button>
    </div>
    ${H.confirm === id ? `<div class="confirm" role="alertdialog" aria-label="Confirmar borrado"><b>¿Borrar «${esc(f.nombre)}» del historial?</b><br><span class="small muted">Se borra su tabla: ya no podrás restaurar respuestas de este informe.</span>
      <div class="btns"><button class="btn sm danger solid" data-act="del-ok">Sí, borrar</button><button class="btn sec sm" data-act="del-no">Cancelar</button></div>${errHtml(H.confirmErr)}</div>` : ''}
  </div>`;
}
function renderHistList() {
  if (H.items == null) { $('#h-list').innerHTML = placeholder('<span class="busy"><span class="spin"></span>Cargando el historial…</span>'); $('#h-sum').textContent = ''; return; }
  const list = [...H.items].sort((a, b) => String(b.fecha).localeCompare(String(a.fecha)));
  let h = '';
  for (const [g, title] of GROUPS) {
    const rows = list.filter((f) => grupo(f.fecha) === g);
    const id = 'hg-' + g, open = !H.folded.has(id);
    h += `<div class="sec"><button class="sec-h" data-hsec="${id}" aria-expanded="${open}">${CHEV}<span>${title}</span><span class="count">${rows.length}</span></button>
      <div class="sec-b" ${open ? '' : 'hidden'}>${rows.length ? rows.map(hRow).join('') : `<div class="none-row">${H.q ? 'Ninguno coincide con la búsqueda.' : 'Ninguno.'}</div>`}</div></div>`;
  }
  $('#h-list').innerHTML = h;
  ponError('#h-err', H.err);
  $('#h-sum').textContent = H.q ? `${list.length} ${list.length === 1 ? 'coincide' : 'coinciden'}` : `${list.length} ${list.length === 1 ? 'informe' : 'informes'}`;
}
function textoAnonHtml(det) {
  const T = det.texto_anonimizado || '';
  const subs = (det.tabla || []).filter((r) => r.sustituto).sort((a, b) => b.sustituto.length - a.sustituto.length);
  if (!subs.length) return pintarTexto(T, []);
  const porSub = new Map(subs.map((r) => [r.sustituto, r]));
  const re = new RegExp('(?<![\\p{L}\\p{N}])(?:' + subs.map((r) => reEsc(r.sustituto)).join('|') + ')(?![\\p{L}\\p{N}])', 'gu');
  const piezas = [];
  for (const m of T.matchAll(re)) {
    const ty = tipo(porSub.get(m[0])?.tipo);
    piezas.push({ inicio: m.index, fin: m.index + m[0].length, html: `<span class="r t-${ty.cls}">${esc(m[0])}</span>` });
  }
  return pintarTexto(T, piezas);
}
function renderHistDet() {
  const d = $('#h-det');
  if (H.open == null) { d.innerHTML = placeholder('Pulsa <b>Abrir</b> en un informe para ver su tabla de equivalencias y su texto anonimizado.'); return; }
  const f = (H.items || []).find((x) => String(x.informe_id) === H.open) || H.detalle || {};
  if (H.detErr) { d.innerHTML = `<div class="card-b">${errHtml(H.detErr)}</div>`; return; }
  if (!H.detalle) { d.innerHTML = placeholder('<span class="busy"><span class="spin"></span>Abriendo…</span>'); return; }
  const det = H.detalle;
  const nd = f.n_datos ?? det.n_datos ?? (det.tabla || []).length;
  d.innerHTML = `<div class="card-h" style="padding-bottom:4px"><div class="det-h">${extIco(f.nombre || det.nombre)}<div><h2 style="overflow-wrap:anywhere">${esc(f.nombre || det.nombre)}</h2><div class="muted small">Anonimizado ${esc(cuandoFrase(f.fecha || det.fecha))} · ${esc(MODOS[f.modo || det.modo] || '')} · ${nd} datos tapados${(f.codigo || det.codigo) ? ' · código ' + esc(f.codigo || det.codigo) : ''}</div></div></div></div>
    <div class="doc-tools"><div class="seg" role="group" aria-label="Qué ver">
      <button data-htab="tabla" aria-pressed="${H.tab === 'tabla'}">Tabla de equivalencias</button><button data-htab="texto" aria-pressed="${H.tab === 'texto'}">Texto anonimizado</button></div>
      <button class="btn sm" data-act="rest" data-h="${esc(H.open)}">Restaurar respuesta</button></div>
    <div class="scroll">${H.tab === 'tabla'
      ? tablaHtml(det.tabla, H.tfold, 'data-hts')
      : `<div class="doc-wrap"><div class="paper">${textoAnonHtml(det)}</div></div>`}</div>`;
}
function renderHist() { renderHistList(); renderHistDet(); }
async function abrirInforme(id) {
  H.open = id; H.detalle = null; H.detErr = ''; renderHist();
  if (matchMedia('(max-width: 1179px)').matches) $('#h-det').scrollIntoView({ behavior: 'smooth' });
  try {
    const det = await api('/api/historial/' + encodeURIComponent(id));
    if (H.open !== id) return;
    H.detalle = det; R.tablas.set(det.informe_id ?? id, det);
  } catch (e) {
    if (H.open !== id) return;
    H.detErr = mensaje(e, 'No he podido abrir el informe.');
  }
  renderHistDet();
}
async function histAction(ev) {
  const sec = ev.target.closest('[data-hsec],[data-hts]');
  if (sec) {
    const id = sec.dataset.hsec || sec.dataset.hts, set = sec.dataset.hsec ? H.folded : H.tfold;
    set.has(id) ? set.delete(id) : set.add(id);
    sec.setAttribute('aria-expanded', String(!set.has(id))); sec.nextElementSibling.hidden = set.has(id); return;
  }
  const tab = ev.target.closest('[data-htab]');
  if (tab) { H.tab = tab.dataset.htab; renderHistDet(); return; }
  const b = ev.target.closest('[data-act]'); if (!b) return;
  const id = b.dataset.h ?? b.closest('[data-h]').dataset.h, a = b.dataset.act;
  const item = (H.items || []).find((x) => String(x.informe_id) === id);
  if (a === 'open') abrirInforme(id);
  if (a === 'del') { H.confirm = id; H.confirmErr = ''; renderHistList(); }
  if (a === 'del-no') { H.confirm = null; renderHistList(); }
  if (a === 'del-ok') {
    b.disabled = true;
    try {
      await api('/api/historial/' + encodeURIComponent(item ? item.informe_id : id), { method: 'DELETE' });
      H.items = H.items.filter((x) => String(x.informe_id) !== id);
      H.confirm = null;
      if (H.open === id) { H.open = null; H.detalle = null; }
      R.tablas.delete(item ? item.informe_id : id); R.lista = null;
      if (R.chosen != null && String(R.chosen) === id) { R.chosen = null; R.chosenInfo = null; R.via = null; limpiarResultado(); renderRest(); }
      if (A.hecho && String(A.hecho.informe_id) === id) A.hecho = null;
    } catch (e) {
      H.confirmErr = mensaje(e, 'No he podido borrarlo.', 'Ya estaba borrado.');
    }
    renderHist();
  }
  if (a === 'rest') {
    const info = item || (H.detalle && String(H.detalle.informe_id ?? H.open) === id ? { ...H.detalle, informe_id: H.detalle.informe_id ?? id } : { informe_id: id });
    R.chosen = info.informe_id; R.chosenInfo = info; R.via = 'hist'; R.open = false;
    limpiarResultado();
    setMode('rest'); renderRest();
    if (hayRespuesta()) restaurar(); else if (!isTouch) $('#ia').focus();
  }
}
$('#h-list').addEventListener('click', histAction);

// Borrar todo el historial (desde Ajustes › Historial, con su confirmación). Lanza ErrorApi si falla.
async function borrarTodoElHistorial() {
  await api('/api/historial', { method: 'DELETE' });
  H.items = []; H.open = null; H.detalle = null; H.confirm = null;
  R.tablas.clear(); R.lista = null;
  if (R.chosen != null) { R.chosen = null; R.chosenInfo = null; R.via = null; }
  R.candidatos = []; limpiarResultado(); renderRest();
  A.hecho = null;
  if (!TUT.activo) S.historialVacio = true;
  H.sucio = true;
  renderHist();
}
$('#h-det').addEventListener('click', histAction);

/* ======================= Arranque ======================= */
function pintarAjustes() {
  const a = S.ajustes;
  $('#remember').checked = !!a.recordar_modo;
  const d = a.borrar_tras_dias || 0;
  $('#h-borrado').textContent = !d ? 'No se borran solos' : d === 365 ? 'Se borran solos pasado 1 año'
    : `Se borran solos pasado${d === 1 ? '' : 's'} ${d} día${d === 1 ? '' : 's'}`;
  window.__ajustes?.pintar();
}
async function cargarAjustes() {
  try {
    const a = await api('/api/ajustes');
    S.ajustes = { ...S.ajustes, ...a, siempre_tapar: (a && a.siempre_tapar) || [] };
    if (S.ajustes.recordar_modo && MODOS[S.ajustes.modo_defecto]) A.modo = S.ajustes.modo_defecto;
  } catch (e) {
    ponError('#met-err', mensaje(e, 'No he podido leer tus ajustes.'));
  }
  pintarAjustes(); pintarModo(); renderAll();
}

async function mirarHistorialVacio() {
  try { const r = await api('/api/historial'); S.historialVacio = !TUT.activo && Array.isArray(r) && r.length === 0; }
  catch (e) { S.historialVacio = false; }
  if (!A.doc && !TUT.activo) renderInf();
}

// Lo que usa tutorial.js (mismo programa, otro archivo para no mezclar)
window.__anon = {
  A, R, H, S, TUT, api, mensaje, copiar, setMode, analizar, guardarAjustes, borrarTodoElHistorial,
  ponerTema, ponerTexto, temaActual, textoActual, flashLabel, cuandoFrase, esc, modoAntesDeAjustes: () => modoAntesDeAjustes, anonimizar, renderAll, renderRest, renderHist, renderDoc,
  renderPanel, montar, cambiado, closePops, pintarModo, pintarAjustes, pintarDropIa, effective, cargarHistorial,
  taparAMano, pintarCodigo, pintarNotasDescarga, DL, hojaAnon, hojaRest,
  modo: () => modoActual,
  // y tablas.js
  errHtml, ponError, cuandoListo, nombreDeCabecera, elegirArchivo, verPantallaAnon, errorAlAbrir,
  pantallaAnon: () => pantallaAnon,
  marcarTutorialHecho() { tutorialHecho = true; try { localStorage.setItem('anon-tutorial-hecho', '1'); } catch (e) { /* sin almacenamiento */ } },
  cancelarPendientes() { pedidoResp++; pedidoRest++; pedidoHist++; },
};

pintarModo();
renderAll();
renderRest();
cargarAjustes();
vigilarEstado();
setTimeout(latido, 15000);
mirarHistorialVacio();
if (location.hash === '#restaurar') setMode('rest');
else if (location.hash === '#historial') setMode('hist');
});
