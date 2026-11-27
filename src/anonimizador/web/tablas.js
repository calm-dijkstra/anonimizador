/* Anonimizador: pantalla de una tabla (CSV) dentro de «1. Anonimizar». Maqueta validada: mockup/tablas/.
 *
 * Todo lo que se ve sale del servidor (docs/contrato-tablas.md): el análisis, la vista previa de las
 * primeras filas con lo que cambia y el catálogo de tipos y reglas. Aquí solo se guardan las reglas que
 * va eligiendo la usuaria («Reglas» del contrato); con cada cambio se pide otra vista previa (barata) y,
 * al descargar, el CSV entero. Solo ida: no se guarda nada para restaurar.
 *
 * Usa lo de app.js (window.__anon). Si el módulo «tablas» no va en esta edición, nada llama aquí.
 */
'use strict';

document.addEventListener('DOMContentLoaded', () => {
const X = window.__anon;
const pantalla = document.getElementById('v-tab');
if (!X || !pantalla) return;
const { S, api, mensaje, errHtml, ponError } = X;
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const norm = (x) => String(x ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const num = (n) => Number(n || 0).toLocaleString('es-ES');

/* ======================= Tipos: color de cada uno (los de la maqueta) ======================= */
// Los ids de tipo son los del catálogo; «lugar» y «otro» solo salen en lo hallado dentro de un texto.
const COLOR = {
  patron: 't-expediente', ident: 't-expediente', persona: 't-persona', org: 't-centro', nif: 't-dni', iban: 't-iban',
  correo: 't-correo', telefono: 't-telefono', direccion: 't-direccion', fecha: 't-fnac', importe: 't-nss',
  porcentaje: 't-otro', cifra: 't-iban', categoria: 't-otro', sino: 't-otro', mixto: 't-centro', opdesc: 't-localidad',
  libre: 't-otro', lugar: 't-localidad', otro: 't-otro',
};
// Tipos propios (los que crea la usuaria, «Proyecto»): su id lleva el nombre, «propio:Proyecto»
const PROPIO = 'propio:';
const esPropio = (t) => typeof t === 'string' && t.startsWith(PROPIO);
const color = (t) => COLOR[t] || (esPropio(t) ? 't-expediente' : 't-otro');
// Dos nombres de tipo son el mismo si solo cambian mayúsculas, tildes o signos (como en el servidor)
const claveNombre = (s) => norm(s).replace(/[^a-z0-9]+/g, ' ').trim();
const DERECHA = new Set(['cifra', 'importe', 'porcentaje']);          // cifras: alineadas a la derecha
const DOS = new Set(['mixto', 'libre', 'opdesc', 'correo', 'org']);    // el ejemplo puede ocupar dos líneas
// Formato de cifras si la columna no trae el suyo (tipo cambiado a mano): el del servidor (formatos.FORMATO_TIPO)
const FMT_TIPO = {
  cifra: { dec: 2, dp: '.', miles: '', pre: '', suf: '' },
  importe: { dec: 2, dp: ',', miles: '.', pre: '', suf: ' €' },
  porcentaje: { dec: 0, dp: ',', miles: '', pre: '', suf: ' %' },
};
const MSG_CADUCADA = 'Esta tabla ya no está cargada. Vuelve a abrir el archivo.';
const ICO = {
  lapiz: '<svg class="i" viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/></svg>',
  x: '<svg class="i" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  enlace: '<svg class="i" viewBox="0 0 24 24"><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/></svg>',
  chev: '<svg class="i chev" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg>',
  ck: '<svg class="i ck" viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg>',
  buscar: '<svg class="i" viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>',
  aviso: '<svg class="i" viewBox="0 0 24 24"><path d="M12 3l9 16H3z"/><path d="M12 10v4M12 17h.01"/></svg>',
};

/* ======================= Estado ======================= */
const T = {
  id: null, an: null, cat: null,      // tabla_id, análisis (sin semilla) y catálogo de /api/tablas/analizar
  vista: null, vc: new Map(),         // última vista previa; vc: indice -> vista.columnas[i]
  reglas: null,                       // lo que manda la pantalla (contrato «Reglas»)
  modo: 'sub',                        // 'real' (Datos reales) | 'sub' (Cómo quedará)
  sel: 0, nombres: {},                // columna elegida; nombres puestos a columnas sin nombre (solo pantalla)
  editando: null, anadiendo: false, menu: null, abiertos: new Set(),
  partes: {},                         // ci -> { cod, desc } de un «código + descripción» visto en la vista
  cargando: null, carga: 0,           // nombre del archivo que se está leyendo; nº de la última carga
  cabecera: false, descargando: false, caducada: false,
  pedido: 0,                          // nº de la última vista previa pedida (las respuestas viejas se tiran)
  hecho: null,                        // nombre del último CSV descargado de esta tabla
  creando: false, errTipo: {},        // creando un tipo propio; ci -> fallo al recordar su tipo
};
const col = (ci) => T.an.columnas[ci];
const regla = (ci) => T.reglas.columnas[ci];
const nombreCol = (ci) => T.nombres[ci] || col(ci).nombre || '';
const nombreTipo = (t) => (T.cat && T.cat.tipos[t] ? T.cat.tipos[t].nombre : esPropio(t) ? t.slice(PROPIO.length) : t);
const errores = () => (T.vista && T.vista.errores) || [];
const ruta = (que) => `/api/tablas/${encodeURIComponent(T.id)}/${que}`;

// Las reglas por defecto del análisis, completas (una por columna) y copiadas: se cambian aquí
function reglasDe(base) {
  const r = JSON.parse(JSON.stringify(base || {}));
  return {
    respetar: Array.isArray(r.respetar) ? r.respetar : [],
    no_tapar: Array.isArray(r.no_tapar) ? r.no_tapar : [],
    enlaces: T.an.enlaces.map((e, k) => !Array.isArray(r.enlaces) || r.enlaces[k] !== false),
    columnas: T.an.columnas.map((c, i) => ({ tipo: c.tipo, regla: c.regla, regla2: c.regla2 ?? null, ...((r.columnas || [])[i] || {}) })),
  };
}
function ponerVista(v) {
  T.vista = v;
  T.vc = new Map((v.columnas || []).map((c) => [c.indice, c]));
  // Tipo cambiado sin regla: la que ha puesto el servidor (la de por defecto del tipo nuevo)
  T.reglas.columnas.forEach((r, ci) => {
    const c = T.vc.get(ci);
    if (!c || c.tipo !== r.tipo) return;
    if (r.regla == null) r.regla = c.regla;
    if (r.regla2 === undefined) r.regla2 = c.regla2 ?? null;
  });
  // «Código + descripción»: el código y la descripción del primer valor, para las etiquetas del panel
  T.reglas.columnas.forEach((r, ci) => {
    if (r.tipo !== 'opdesc' || T.partes[ci]) return;
    const f = (v.filas || []).find((x) => { const c = x.celdas[ci]; return c && c.partes && c.partes.length >= 3; });
    if (f) { const p = f.celdas[ci].partes; T.partes[ci] = { cod: p[0].r, desc: p[p.length - 1].r }; }
  });
}

/* ======================= Abrir la tabla ======================= */
async function abrir(f) {
  const n = ++T.carga;
  cerrarMenu(); clearTimeout(tVista); T.pedido++;
  Object.assign(T, { id: null, an: null, vista: null, vc: new Map(), reglas: null, cargando: f.name, cabecera: false, caducada: false, hecho: null });
  ['#tb-csv-err', '#tb-dl-err', '#tb-rev-err'].forEach((s) => ponError(s, ''));
  pintarTodo();
  X.verPantallaAnon('tab');
  await X.cuandoListo();
  if (n !== T.carga) return;
  pintarIzquierda();
  try {
    // El archivo va tal cual en el cuerpo (no como formulario): así no pasa por un temporal en disco
    const r = await api('/api/tablas/analizar?nombre=' + encodeURIComponent(f.name), { method: 'POST', form: f });
    if (n !== T.carga) return;
    T.cargando = null; T.modo = 'sub';
    cargar(r);
  } catch (e) {
    if (n !== T.carga) return;
    T.cargando = null;
    pintarTodo();
    X.errorAlAbrir(mensaje(e, 'No he podido leer la tabla.'));
  }
}
// Respuesta de analizar o de cambiar la cabecera: todo de nuevo (las columnas pueden ser otras)
function cargar(r) {
  T.id = r.tabla_id; T.an = r.analisis; T.cat = r.catalogo || T.cat; T.caducada = false; T.hecho = null;
  T.reglas = reglasDe(r.analisis.reglas);
  Object.assign(T, { nombres: {}, editando: null, anadiendo: false, abiertos: new Set(), partes: {}, errTipo: {} });
  ponerVista(r.vista);
  T.sel = Math.max(0, (r.vista.columnas || []).findIndex((c) => c.cambia));
  ['#tb-csv-err', '#tb-dl-err', '#tb-rev-err'].forEach((s) => ponError(s, ''));
  const rj = $('#tb-rejilla'), cs = $('#tb-cols');
  rj.scrollLeft = 0; rj.scrollTop = 0; cs.scrollTop = 0;
  pintarTodo();
  seleccionar(T.sel, 'panel', true); seleccionar(T.sel, 'rejilla', true);
}

/* ======================= Vista previa: se pide con cada cambio ======================= */
let tVista = null;
// panel: repintar ya el panel de columnas (cambio de regla, tipo, piezas…). Lo que se escribe en un
// campo no lo repinta: el campo no pierde el cursor y lo demás se pone al día cuando llega la vista.
function cambiar({ panel = true } = {}) {
  if (panel) pintarCols();
  if (!$('#tb-dl-err').dataset.por) ponError('#tb-dl-err', '');   // un fallo de la descarga anterior ya no vale
  clearTimeout(tVista);
  tVista = setTimeout(pedirVista, 200);
}
async function pedirVista() {
  if (!T.id) return;
  const n = ++T.pedido, id = T.id;
  try {
    const v = await api(ruta('previsualizar'), { method: 'POST', json: { reglas: T.reglas, viaje: 'ida' } });
    if (n !== T.pedido || id !== T.id) return;
    ponError('#tb-rev-err', '');
    ponerVista(v);
    redibujar();
  } catch (e) {
    if (n !== T.pedido || id !== T.id) return;
    if (e.estado === 404) T.caducada = true;
    ponError('#tb-rev-err', mensaje(e, 'No he podido poner al día la vista previa.', MSG_CADUCADA));
    pintarDescarga();
  }
}
function redibujar() {
  pintarRejilla(); pintarResumen(); pintarDescarga();
  const f = document.activeElement;
  if (f && $('#tb-cols').contains(f) && f.matches('input:not([type="checkbox"])')) T.an.columnas.forEach((c, ci) => refrescar(ci));
  else pintarCols();
}
// Al escribir: lo que depende del valor, sin tocar el campo (no pierde el cursor)
function refrescar(ci) {
  const ej = $('#tb-ej-' + ci); if (ej) ej.outerHTML = ejemplo(ci);
  const p = $('#tb-fxp-' + ci); if (p) p.innerHTML = fxPrev(ci);
  const s = $('#tb-fxs-' + ci); if (s) s.innerHTML = fxSlot(ci);
  const a = $('#tb-av-' + ci); if (a) a.innerHTML = avisoCol(ci);
  const as = $('#tb-als-' + ci); if (as) as.innerHTML = aleaSlot(ci);
}

/* ======================= Pintar ======================= */
function pintarTodo() {
  pintarIzquierda(); pintarRejilla(); pintarRespeta(); pintarCols(); pintarResumen(); pintarDescarga();
  $$('#v-tab [data-vista]').forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.vista === T.modo)));
}

/* ---------- 1. La tabla ---------- */
function notaCab(t) {
  if (t.startsWith('Detectada sola.')) return `<span class="auto">Detectada sola.</span>${esc(t.slice(15))}`;
  if (t.startsWith('Ojo')) return `<span class="ojo">${esc(t)}</span>`;
  return esc(t);
}
function pintarIzquierda() {
  const an = T.an, sel = $('#tb-cab');
  $('#tb-nom').textContent = an ? an.archivo.nombre : (T.cargando || '');
  $('#tb-meta').innerHTML = an ? an.archivo.meta.map((m) => `<span class="nw">${esc(m)}</span>`).join(' · ')
    : T.cargando ? `<span class="busy"><span class="spin"></span>${S.listo || S.error ? 'Leyendo la tabla…' : 'Preparando el programa…'}</span>` : '';
  if (an) {
    const ops = an.cabecera.opciones || [an.cabecera.fila];
    const html = ops.map((o) => `<option value="${o}">${o}</option>`).join('');
    if (sel.innerHTML !== html) sel.innerHTML = html;
    sel.value = String(an.cabecera.fila);
    $('#tb-cab-nota').innerHTML = ops.map((o) => `<span${o === an.cabecera.fila ? '' : ' class="off"'}>${notaCab((an.cabecera.notas || {})[o] || '')}</span>`).join('');
  } else { sel.innerHTML = ''; $('#tb-cab-nota').innerHTML = ''; }
  sel.disabled = !an || T.cabecera;
  $('#tb-cab-spin').hidden = !T.cabecera;
  pantalla.classList.toggle('ocupada', T.cabecera);
}

/* ---------- 3. La rejilla ---------- */
function marca(p, modo) {
  return `<mark class="m ${color(p.t)}" title="${esc(p.r)} → ${esc(p.s)}">${esc(modo === 'real' ? p.r : p.s)}</mark>`;
}
// Una celda de la vista previa: { r } no cambia; { r, s, t } cambia entera; { r, s, partes } cambia una parte
function celda(c, modo = T.modo) {
  if (c.partes && c.partes.length) return c.partes.map((p) => (p.s == null ? esc(p.r) : marca(p, modo))).join('');
  return c.s == null ? esc(c.r) : marca(c, modo);
}
function pintarRejilla() {
  const caja = $('#tb-rejilla');
  if (!T.an || !T.vista) {
    caja.innerHTML = T.cargando ? '<div class="placeholder"><span class="busy"><span class="spin"></span>Leyendo la tabla…</span></div>' : '';
    $('#tb-stat').textContent = '';
    return;
  }
  const sl = caja.scrollLeft, stp = caja.scrollTop, v = T.vista, cols = T.an.columnas;
  const sel = (ci) => (ci === T.sel ? ' sel' : '');
  let h = '<table class="t"><thead><tr class="letras"><th class="n"></th>' + cols.map((c, ci) => `<th class="${sel(ci).trim()}" data-col="${ci}">${esc(c.letra)}</th>`).join('') + '</tr>';
  // Filas por encima de la cabecera: no se usan como datos
  (v.titulo || []).forEach((fila, ri) => {
    const llenas = fila.filter((c) => String(c.r ?? '').trim()).length;
    const etq = llenas * 2 <= cols.length ? 'fila de título, no se usa' : 'no se usa';
    let vacias = 0; while (vacias < fila.length && !fila[vacias].r) vacias++;
    h += `<tr class="fuera"><td class="n" title="${etq}">${ri + 1}</td>`;
    if (vacias >= 2) h += `<td class="etq" colspan="${vacias}">${etq}</td>`;
    const resto = fila.slice(vacias >= 2 ? vacias : 0);
    resto.forEach((c) => { h += `<td><span class="x">${celda(c)}</span></td>`; });
    for (let k = (vacias >= 2 ? vacias : 0) + resto.length; k < cols.length; k++) h += '<td></td>';
    h += '</tr>';
  });
  h += `<tr class="cab"><th class="n" title="Fila de la cabecera">${T.an.cabecera.fila}</th>` + cols.map((c, ci) => {
    const n = nombreCol(ci), vc = T.vc.get(ci) || {};
    const k = vc.error ? '<span class="k mal">revisar</span>' : `<span class="k">${esc(vc.corto || '')}</span>`;
    return `<th class="${color(regla(ci).tipo)}${vc.cambia ? ' tapa' : ''}${sel(ci)}" data-col="${ci}" title="Ver cómo se tapa esta columna">${n ? esc(n) : '<span class="sin">(sin nombre)</span>'}${k}</th>`;
  }).join('') + '</tr></thead><tbody>';
  const resp = new Set(T.reglas.respetar.map((x) => String(x).trim()));
  (v.filas || []).forEach((f) => {
    const tot = resp.size && f.celdas.some((c) => resp.has(String(c.r ?? '').trim()));
    h += `<tr${tot ? ' class="tot"' : ''}><td class="n">${f.n}</td>` + cols.map((c, ci) => {
      const cls = (DERECHA.has(regla(ci).tipo) ? 'cifra' : '') + sel(ci);
      return `<td${cls ? ` class="${cls.trim()}"` : ''}>${celda(f.celdas[ci] || { r: '' })}</td>`;
    }).join('') + '</tr>';
  });
  caja.innerHTML = h + '</tbody></table>';
  const t = $('table.t', caja), alto = $('tr.letras', t).getBoundingClientRect().height;
  if (alto) t.style.setProperty('--top-cab', alto + 'px');
  caja.scrollLeft = sl; caja.scrollTop = stp;
  const fs = v.filas || [];
  $('#tb-stat').textContent = (fs.length ? `Filas ${fs[0].n}–${fs[fs.length - 1].n} de ${num(T.an.archivo.filas)}` : 'Sin filas de datos')
    + ` · cambian ${v.cambian} de ${v.total_columnas} columnas`;
}
function pintarResumen() {
  $('#tb-cols-sum').textContent = T.vista ? `${T.vista.cambian} de ${T.vista.total_columnas} cambian` : '';
}

/* ---------- Valores que se respetan siempre ---------- */
function pintarRespeta() {
  const caja = $('#tb-respeta');
  if (!T.an) { caja.innerHTML = ''; return; }
  const rs = T.reglas.respetar;
  caja.innerHTML = '<span class="lbl">Valores que se respetan siempre:</span>' +
    (rs.length ? '' : '<span class="muted">ninguno</span>') +
    rs.map((v, i) => `<span class="vchip">${esc(v)}<button class="x" data-quita="${i}" title="Quitar «${esc(v)}»" aria-label="Quitar ${esc(v)}">${ICO.x}</button></span>`).join('') +
    (T.anadiendo ? '<input id="tb-nuevo-resp" placeholder="p. ej. Total" aria-label="Valor que se respeta siempre" spellcheck="false" autocomplete="off">'
      : '<button class="link" id="tb-anadir-resp">+ Añadir</button>');
  if (T.anadiendo) $('#tb-nuevo-resp').focus();
}

/* ---------- Panel de columnas ---------- */
// Opciones de regla: las de la vista (llevan el ejemplo de esta columna); mientras llega, las del análisis o del catálogo
function opciones(ci, cual) {
  const r = regla(ci), a = col(ci), vc = T.vc.get(ci);
  const de = (o) => (cual === 'cod' ? o.opciones_codigo ?? o.reglas_codigo : cual === 'desc' ? o.opciones_descripcion ?? o.reglas_descripcion : o.opciones ?? o.reglas_posibles);
  if (vc && vc.tipo === r.tipo && de(vc)) return de(vc);
  if (r.tipo === a.tipo && de(a)) return de(a);
  const t = T.cat && T.cat.tipos[r.tipo];
  if (!t || cual) return [];
  return t.reglas.filter((o) => o.v !== 'mano' || (a.distintos < 10 && r.tipo !== 'opdesc'));
}
function valorRegla(ci, cual) {
  const r = regla(ci);
  if (cual === 'desc') return r.regla2;
  return r.regla ?? (T.cat && T.cat.tipos[r.tipo] ? T.cat.tipos[r.tipo].defecto : null);
}
function reglaHtml(ci, cual, etiqueta, oculta) {
  const key = cual === 'desc' ? 'r2' : 'r', ops = opciones(ci, cual), val = valorRegla(ci, cual);
  return `<div class="regla"><label for="tb-${key}-${ci}"${oculta ? ' class="vh"' : ''}>${etiqueta}</label>
    <select id="tb-${key}-${ci}" data-r="${key}" data-ci="${ci}">${ops.map((o) => `<option value="${esc(o.v)}"${o.v === val ? ' selected' : ''}${o.dis ? ' disabled' : ''}>${esc(o.t)}</option>`).join('')}</select>
    <p class="note swap">${ops.map((o) => `<span${o.v === val ? '' : ' class="off"'}>${esc(o.d || '')}</span>`).join('')}</p></div>`;
}
// El patrón de la columna, como lo usa el servidor (reglas.py): el detectado o el alternativo; en «opdesc», el del código
function patronDe(ci) {
  const a = col(ci);
  return regla(ci).tipo === 'opdesc' ? a.patron_codigo : (a.patron || a.patron_alternativo);
}
function patronHtml(ci) {
  const pat = patronDe(ci), r = regla(ci);
  if (!pat || !pat.piezas || !pat.piezas.length) return '<div class="patron"><span class="lbl">Patrón</span><span class="muted">no se ve uno claro: se cambian todas las cifras y mayúsculas</span></div>';
  const t = color(r.tipo), fija = (p, k) => (r.piezas ? !!r.piezas[k] : !!p.fija);
  const pzs = pat.piezas.map((p, k) => p.sep ? `<span class="pz sep">${esc(p.d)}</span>`
    : `<button class="pz ${fija(p, k) ? 'fija' : 'var ' + t}${p.opcional ? ' opc' : ''}" data-pz="${k}" data-ci="${ci}" title="${fija(p, k) ? 'Fija: se queda' : 'Variable: se cambia'}${p.opcional ? ' · no siempre está' : ''}. Pulsa para cambiarlo.">${esc(p.d)}</button>`).join('');
  return `<div class="patron${r.regla === 'var' ? '' : ' apagado'}"><span class="lbl">Patrón</span>${pzs}<span class="ley">En color, lo que cambia. Pulsa una pieza para fijarla o soltarla.</span></div>`;
}
const noTapa = (v) => T.reglas.no_tapar.some((x) => norm(x) === norm(v));
function halladosHtml(ci) {
  const hs = col(ci).hallados || [], on = valorRegla(ci) === 'buscar';
  if (!hs.length) return `<div class="hallados${on ? '' : ' apagado'}"><span class="lbl">Encontrado:</span><span class="muted">nada en lo revisado; al descargar se busca en todas las filas</span></div>`;
  const chips = hs.map((h, k) => {
    const off = noTapa(h.v);
    return `<button class="${off ? 'off' : 'm ' + color(h.t)}"${on ? '' : ' disabled'} data-hal="${k}" data-ci="${ci}" title="${esc(nombreTipo(h.t))}${h.n ? ` · ${num(h.n)} ${h.n === 1 ? 'vez' : 'veces'}` : ''}. ${off ? 'No se tapa: pulsa para taparlo.' : 'Se tapa: pulsa para dejarlo.'}">${esc(h.v)}</button>`;
  }).join('');
  return `<div class="hallados${on ? '' : ' apagado'}"><span class="lbl">Encontrado:</span>${chips}<span class="ley">Pulsa uno para no taparlo.</span></div>`;
}
function enlacesHtml(ci) {
  return T.an.enlaces.map((e, k) => {
    if (e.a !== ci && e.b !== ci) return '';
    const otra = col(e.a === ci ? e.b : e.a).letra;
    return `<div class="enlace">${ICO.enlace}<span>Va con <b>${esc(otra)}</b>: ${esc(e.texto)}.</span>
      <label class="check"><input type="checkbox" class="cb" data-junta="${k}" data-ci="${ci}"${T.reglas.enlaces[k] ? ' checked' : ''}> <span>Tapar juntas</span></label></div>`;
  }).join('');
}
function celdaDe(ci, de) {
  const f = (T.vista.filas || []).find((x) => x.celdas[ci] && x.celdas[ci].r === de);
  return f ? f.celdas[ci] : null;
}
function ejemplo(ci) {
  const vc = T.vc.get(ci), e = vc && vc.ejemplo, dos = DOS.has(regla(ci).tipo) || esPropio(regla(ci).tipo) ? ' dos' : '';
  if (!e || !e.de) return `<div class="ej${dos}" id="tb-ej-${ci}"><span class="igual">Sin valores en estas filas</span></div>`;
  let a = '<span class="igual">igual</span>';
  if (e.a != null && e.a !== e.de) {
    const c = celdaDe(ci, e.de);
    a = `<span class="a">${c && c.s === e.a ? celda(c, 'sub') : marca({ r: e.de, s: e.a, t: regla(ci).tipo }, 'sub')}</span>`;
  }
  return `<div class="ej${dos}" id="tb-ej-${ci}" title="${esc(e.de)}"><span class="de">${esc(e.de)}</span><span class="ar">→</span>${a}</div>`;
}
// Error o aviso de la columna (fuera de f(x) y del aleatorio, que tienen su sitio fijo)
function avisoCol(ci) {
  const vc = T.vc.get(ci), R = valorRegla(ci);
  if (!vc || R === 'funcion' || R === 'aleatorio') return '';
  if (vc.error) return `<p class="aviso-l mal">${ICO.aviso}<span>${esc(vc.error)}</span></p>`;
  if (vc.aviso) return `<p class="aviso-l">${ICO.aviso}<span>${esc(vc.aviso)}</span></p>`;
  return '';
}

/* ---------- Cifras: formato de la columna; función personalizada, aleatorio y cambio a mano ---------- */
function fmtDe(ci) {
  const a = col(ci), t = regla(ci).tipo;
  return (t === a.tipo && a.formato) || a.formato_alternativo || FMT_TIPO[t] || FMT_TIPO.cifra;
}
function fmtNum(n, f) {
  const r = Number(Number(n).toFixed(f.dec)), neg = r < 0;
  let [e, d] = Math.abs(r).toFixed(f.dec).split('.');
  if (f.miles) e = e.replace(/\B(?=(\d{3})+(?!\d))/g, f.miles);
  return (neg ? '-' : '') + (f.pre || '') + e + (f.dec ? f.dp + d : '') + (f.suf || '');
}
function parseNum(val, f) {
  let x = String(val).trim();
  const pre = (f.pre || '').trim(), suf = (f.suf || '').trim();
  if (suf && x.endsWith(suf)) x = x.slice(0, -suf.length).trim();
  const neg = x.startsWith('-'); if (neg) x = x.slice(1).trim();
  if (pre && x.startsWith(pre)) x = x.slice(pre.length).trim();
  if (!/^[\d.,]+$/.test(x)) return null;
  if (f.miles) x = x.split(f.miles).join('');
  if (f.dp === ',') { if (x.includes('.')) return null; x = x.replace(',', '.'); } else if (x.includes(',')) return null;
  const n = parseFloat(x); return isNaN(n) ? null : (neg ? -n : n);
}
function extra(ci) {
  const R = valorRegla(ci);
  return R === 'mano' ? tablaMano(ci) : R === 'funcion' ? panelFx(ci) : R === 'aleatorio' ? panelAlea(ci) : '';
}
function tablaMano(ci) {
  const vs = col(ci).valores, m = regla(ci).mano || {};
  if (!vs || !vs.length) return '<p class="note">Esta columna tiene demasiados valores distintos para cambiarlos uno a uno.</p>';
  const resp = new Set(T.reglas.respetar.map((x) => String(x).trim()));
  const filas = vs.map(([v, n]) => resp.has(String(v).trim())
    ? `<tr class="resp"><td>${esc(v)}</td><td class="vz">${num(n)}</td><td>se respeta</td></tr>`
    : `<tr><td title="${esc(v)}">${esc(v)}</td><td class="vz">${num(n)}</td><td><input data-mano="${esc(v)}" data-ci="${ci}" value="${esc(m[v] ?? '')}" placeholder="igual" aria-label="${esc(v)} se cambia por" spellcheck="false" autocomplete="off"></td></tr>`).join('');
  return `<table class="mano"><thead><tr><th>Valor</th><th class="vz">veces</th><th>Se cambia por</th></tr></thead><tbody>${filas}</tbody></table>`;
}
function fxPrev(ci) {
  const vc = T.vc.get(ci), t = color(regla(ci).tipo);
  return ((vc && vc.muestras) || []).map(([de, a]) => `<span class="par"><span class="de">${esc(de)}</span><span class="ar">→</span>${a == null || vc.error ? '<span class="igual">—</span>' : `<mark class="m ${t}">${esc(a)}</mark>`}</span>`).join('');
}
function fxSlot(ci) {
  const vc = T.vc.get(ci);
  if (vc && vc.error) return `<span class="mal-t">${ICO.aviso}${esc(vc.error)}</span>`;
  if (vc && vc.aviso) return `<span class="ojo-t">${ICO.aviso}${esc(vc.aviso)}</span>`;
  return '<span class="muted">Solo ida: no hace falta que se pueda deshacer.</span>';
}
function panelFx(ci) {
  const r = regla(ci), fx = r.funcion ?? (T.cat ? T.cat.funcion_defecto : '');
  return `<div class="fx">
    <label class="fx-in" for="tb-fx-${ci}"><span>f(x) =</span><input id="tb-fx-${ci}" data-fx="1" data-ci="${ci}" value="${esc(fx)}" spellcheck="false" autocomplete="off"></label>
    <p class="fx-ayuda">Vale <b>+ − × ÷ ^</b>, paréntesis, round(), abs(), min(), max(); decimales con punto. <b>x</b> es la cifra y <b>k</b>, un número secreto de esta columna (no sale en el archivo).</p>
    <div class="fx-prev" id="tb-fxp-${ci}">${fxPrev(ci)}</div>
    <p class="fx-slot" id="tb-fxs-${ci}">${fxSlot(ci)}</p></div>`;
}
function aleaSlot(ci) {
  const vc = T.vc.get(ci);
  if (vc && vc.error) return `<span class="mal-t">${ICO.aviso}${esc(vc.error)}</span>`;
  if (vc && vc.aviso) return `<span class="ojo-t">${ICO.aviso}${esc(vc.aviso)}</span>`;
  return '';
}
function panelAlea(ci) {
  const a = regla(ci).aleatorio || {}, f = fmtDe(ci);
  const val = (k) => (a[k] == null ? '' : esc(fmtNum(a[k], f)));
  return `<div class="alea"><span>Entre</span><input data-alea="min" data-ci="${ci}" value="${val('min')}" aria-label="Mínimo" spellcheck="false" autocomplete="off"><span>y</span><input data-alea="max" data-ci="${ci}" value="${val('max')}" aria-label="Máximo" spellcheck="false" autocomplete="off">
    <label class="check"><input type="checkbox" class="cb" data-alea="fijo" data-ci="${ci}"${a.fijo !== false ? ' checked' : ''}> <span>El mismo valor da siempre el mismo aleatorio</span></label>
    <p class="fx-slot" id="tb-als-${ci}">${aleaSlot(ci)}</p></div>`;
}

function bloque(ci) {
  const a = col(ci), r = regla(ci), t = r.tipo, n = nombreCol(ci), aMano = t !== a.tipo;
  const nom = T.editando === ci
    ? `<input id="tb-ed-nom" value="${esc(n)}" placeholder="Nombre de la columna ${esc(a.letra)}" aria-label="Nombre de la columna ${esc(a.letra)}" spellcheck="false" autocomplete="off">`
    : `<span class="blq-n${n ? '' : ' sin'}">${n ? esc(n) : '(sin nombre)'}</span>${!a.nombre ? `<button class="lapiz" data-ed="${ci}" title="Ponerle nombre (solo en esta pantalla)" aria-label="Ponerle nombre a la columna ${esc(a.letra)}">${ICO.lapiz}</button>` : ''}`;
  const ne = (!aMano && a.no_encajan) || [], abierto = T.abiertos.has(ci);
  const noEnc = ne.length ? ` · <button class="link noenc" data-noenc="${ci}" aria-expanded="${abierto}">${ne.length} no encaja${ne.length > 1 ? 'n' : ''}${ICO.chev}</button>` : '';
  let lista = '';
  if (ne.length && abierto) {
    const vistas = ne.filter((x) => x.valor !== '(vacío)').reduce((s, x) => s + (x.filas || 0), 0);
    const mas = (a.no_encajan_filas || 0) > vistas ? `<li class="mas"><span>En total no encajan ${num(a.no_encajan_filas)} filas; aquí, los valores más repetidos.</span></li>` : '';
    lista = `<ul class="noenc-l">${ne.map((x) => `<li><code>${esc(x.valor)}</code><span>${esc(x.nota)}</span></li>`).join('')}${mas}</ul>`;
  }
  const av = `<div class="av-slot" id="tb-av-${ci}">${avisoCol(ci)}</div>`;
  const errT = T.errTipo[ci] ? `<p class="aviso-l mal">${ICO.aviso}<span>${esc(T.errTipo[ci])}</span></p>` : '';
  let b = '';
  if (t === 'patron') b = patronHtml(ci) + reglaHtml(ci, '', 'Cómo se tapa', true) + av;
  else if (t === 'opdesc') {
    const p = T.partes[ci] || {};
    b = patronHtml(ci) + reglaHtml(ci, 'cod', `Código${p.cod ? ` · <b>${esc(p.cod)}</b>` : ''}`) + reglaHtml(ci, 'desc', `Descripción${p.desc ? ` · <b>${esc(p.desc)}</b>` : ''}`) + av;
  } else if (t === 'mixto' || t === 'libre') b = reglaHtml(ci, '', 'Cómo se tapa', true) + av + halladosHtml(ci);
  else if (DERECHA.has(t)) {
    const fmt = !aMano && a.formato_texto ? `<div class="formato">Formato: <b>${esc(a.formato_texto)}</b></div>` : '';
    b = fmt + reglaHtml(ci, '', 'Cómo se tapa', true) + av + extra(ci);
  } else b = reglaHtml(ci, '', 'Cómo se tapa', true) + av + extra(ci);
  const razon = a.recordado && t === a.recordado ? 'recordado de otro archivo'
    : aMano ? `elegido a mano (se detectó ${nombreTipo(a.tipo).toLowerCase()})` : (a.razon || '');
  return `<div class="blq${ci === T.sel ? ' sel' : ''}" data-ci="${ci}">
    <div class="blq-h" data-col="${ci}"><span class="letra">${esc(a.letra)}</span>${nom}</div>
    <div class="blq-b">
      <button class="tipo-btn ${color(t)}" data-tipo="${ci}" aria-haspopup="listbox" title="${esc(nombreTipo(t))}${razon ? ': ' + esc(razon) : ''}. Pulsa para cambiar el tipo."><span class="pt"></span><span class="tn">${esc(nombreTipo(t))}</span>${razon ? `<span class="tr">· ${esc(razon)}</span>` : '<span class="tr"></span>'}${ICO.chev}</button>
      ${errT}<div class="blq-m">${esc(a.resumen || '')}${noEnc}</div>${lista}
      ${enlacesHtml(ci)}${b}${ejemplo(ci)}
    </div></div>`;
}
// Dónde estaba el foco, para devolverlo tras repintar el panel
function claveFoco(el) {
  if (el.id) return '#' + CSS.escape(el.id);
  for (const at of ['data-tipo', 'data-pz', 'data-hal', 'data-junta', 'data-noenc', 'data-ed', 'data-alea', 'data-mano']) {
    if (el.hasAttribute(at)) return `[${at}="${CSS.escape(el.getAttribute(at))}"]` + (el.dataset.ci != null && at !== 'data-tipo' && at !== 'data-noenc' && at !== 'data-ed' ? `[data-ci="${el.dataset.ci}"]` : '');
  }
  return null;
}
function pintarCols() {
  const caja = $('#tb-cols');
  if (!T.an) { caja.innerHTML = ''; return; }
  const stp = caja.scrollTop, act = document.activeElement;
  const clave = act && caja.contains(act) ? claveFoco(act) : null;
  caja.innerHTML = T.an.columnas.map((c, ci) => bloque(ci)).join('');
  caja.scrollTop = stp;
  if (T.editando !== null) { const i = $('#tb-ed-nom'); if (i) { i.focus(); i.select(); } }
  else if (clave) { const e = $(clave, caja); if (e) e.focus({ preventScroll: true }); }
}

/* ---------- 4. Llévatelo ---------- */
function pintarDescarga() {
  const b = $('#tb-descargar'), errs = errores();
  b.disabled = !T.an || T.descargando || T.caducada || T.cabecera || errs.length > 0;
  const [normal, ocupado, hecho] = b.querySelectorAll(':scope > .swap > span');
  if (!b._flash) { normal.classList.toggle('off', T.descargando); ocupado.classList.toggle('off', !T.descargando); hecho.classList.add('off'); }
  const nota = $('#tb-dl-nota');
  if (!T.an) { nota.innerHTML = ''; nota.classList.remove('hecha'); }
  else {
    const donde = S.descargas ? `Guardado en <b>${esc(S.descargas)}</b>` : 'Descargado';
    const nombre = T.hecho || T.an.archivo.nombre_salida || '';
    nota.innerHTML = `<span${T.hecho ? ' class="off"' : ''}>Se procesan las ${num(T.an.archivo.filas)} filas al descargar; aquí ves las primeras.</span>`
      + `<span${T.hecho ? '' : ' class="off"'}>${donde}: «${esc(nombre)}». Mismo separador y codificación que el original.</span>`;
    nota.classList.toggle('hecha', !!T.hecho);
  }
  // Por qué no se puede descargar (una columna con un error en sus reglas)
  const por = T.an && errs.length && !T.caducada ? 'Para descargar, corrige antes: ' + errs.map((e) => {
    const c = e.columna != null && T.an.columnas[e.columna];
    return c ? `columna ${c.letra}${nombreCol(e.columna) ? ` (${nombreCol(e.columna)})` : ''}: ${e.error}` : e.error;
  }).join(' ') : '';
  const slot = $('#tb-dl-err');
  if (por) slot.innerHTML = errHtml(por);
  else if (slot.dataset.por) slot.innerHTML = '';
  slot.dataset.por = por ? '1' : '';
}
async function descargar() {
  if (!T.id || T.descargando || errores().length) return;
  const id = T.id, b = $('#tb-descargar');
  T.descargando = true; ponError('#tb-dl-err', ''); pintarDescarga();
  try {
    const r = await api(ruta('descargar'), { method: 'POST', json: { reglas: T.reglas, viaje: 'ida' }, crudo: true });
    const blob = await r.blob();
    const u = URL.createObjectURL(blob), a = document.createElement('a');
    a.href = u; a.download = X.nombreDeCabecera(r) || (T.an && T.an.archivo.nombre_salida) || 'tabla (anonimizado).csv';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(u), 20000);
    if (id === T.id) {
      T.hecho = a.download;
      const [normal, , hecho] = b.querySelectorAll(':scope > .swap > span');
      b._flash = true; normal.classList.add('off'); hecho.classList.remove('off');
      clearTimeout(b._t); b._t = setTimeout(() => { b._flash = false; pintarDescarga(); }, 1800);
    }
  } catch (e) {
    if (id === T.id) {
      if (e.estado === 404) T.caducada = true;
      T.descargando = false; pintarDescarga();
      ponError('#tb-dl-err', mensaje(e, 'No he podido preparar el CSV.', MSG_CADUCADA));
      return;
    }
  }
  T.descargando = false;
  if (id === T.id) pintarDescarga();
}

/* ======================= Seleccionar columna ======================= */
function seleccionar(ci, desde, ya) {
  if (!T.an) return;
  const behavior = ya ? 'auto' : 'smooth';
  T.sel = ci; pintarRejilla(); pintarCols();
  if (desde === 'rejilla') {
    const caja = $('#tb-cols'), b = $(`.blq[data-ci="${ci}"]`, caja); if (!b) return;
    const top = b.offsetTop - caja.offsetTop;
    if (top < caja.scrollTop || top + b.offsetHeight > caja.scrollTop + caja.clientHeight) caja.scrollTo({ top: top - 4, behavior });
  } else {
    const caja = $('#tb-rejilla'), th = $(`.cab th[data-col="${ci}"]`, caja); if (!th) return;
    const l = th.offsetLeft, r = l + th.offsetWidth;
    if (l < caja.scrollLeft + 40 || r > caja.scrollLeft + caja.clientWidth) caja.scrollTo({ left: Math.max(0, l - 40), behavior });
  }
}

/* ======================= Menú de tipos (con buscador) ======================= */
// Arriba, «Tus tipos» (los propios, con su × para borrarlos); debajo, los del programa; al pie, «+ Crear
// tipo «lo escrito»». Crear uno se lo pone ya a la columna y el servidor lo recuerda para otros archivos.
const menu = $('#tb-menu');
function itemTipo(k, actual, a) {
  const mt = k === a.recordado ? '<span class="mt">recordado</span>' : k === a.tipo ? '<span class="mt">detectado</span>' : '';
  return `<button role="option" data-t="${esc(k)}" aria-selected="${k === actual}">${ICO.ck}<span class="nm"><span class="sw ${color(k)}"></span><span class="tx">${esc(nombreTipo(k))}</span></span>${mt}</button>`;
}
function abrirMenu(ci, btn) {
  if (!T.cat) return;
  T.menu = ci;
  menu.innerHTML = `<label class="search">${ICO.buscar}<input type="search" placeholder="Buscar o crear un tipo" aria-label="Buscar o crear un tipo" maxlength="40" spellcheck="false" autocomplete="off"></label>
    <ul class="plist" role="listbox"></ul>
    <div class="crear"><button data-crear="1"><span class="mas">+</span><span class="tx"></span></button></div>
    <div class="menu-nota" id="tb-menu-nota" aria-live="polite"></div>`;
  pintarMenu();
  menu.hidden = false;
  const r = btn.getBoundingClientRect(), alto = menu.offsetHeight;
  menu.style.width = Math.max(260, r.width) + 'px';
  menu.style.left = (scrollX + Math.max(8, Math.min(r.left, innerWidth - menu.offsetWidth - 8))) + 'px';
  menu.style.top = (scrollY + (r.bottom + 3 + alto > innerHeight - 8 ? Math.max(8, r.top - alto - 3) : r.bottom + 3)) + 'px';
  $('input', menu).focus();
}
function pintarMenu() {
  const ci = T.menu; if (ci === null) return;
  const actual = regla(ci).tipo, a = col(ci);
  const propios = (T.cat.propios || []).filter((k) => T.cat.tipos[k]);
  const fijos = Object.keys(T.cat.tipos).filter((k) => !T.cat.tipos[k].propio);
  let h = '';
  if (propios.length) {
    h += '<li class="grp" data-grp="p" role="presentation">Tus tipos</li>'
      + propios.map((k) => `<li class="pr" data-g="p">${itemTipo(k, actual, a)}<button class="x" data-borra="${esc(k)}" title="Borrar «${esc(nombreTipo(k))}» de tus tipos" aria-label="Borrar el tipo ${esc(nombreTipo(k))}">${ICO.x}</button></li>`).join('')
      + '<li class="grp" data-grp="f" role="presentation">Del programa</li>';
  }
  h += fijos.map((k) => `<li data-g="f">${itemTipo(k, actual, a)}</li>`).join('');
  $('.plist', menu).innerHTML = h;
  filtrarMenu();
}
function filtrarMenu() {
  const txt = $('input', menu).value.trim(), q = norm(txt);
  $$('.plist li[data-g]', menu).forEach((li) => { li.hidden = !norm($('.tx', li).textContent).includes(q); });
  $$('.plist li.grp', menu).forEach((g) => { g.hidden = !$(`.plist li[data-g="${g.dataset.grp}"]:not([hidden])`, menu); });
  // «Crear»: siempre al pie, salvo si lo escrito ya es el nombre de un tipo
  const igual = txt && Object.values(T.cat.tipos).some((t) => claveNombre(t.nombre) === claveNombre(txt));
  $('.crear', menu).hidden = !!igual;
  $('.crear .tx', menu).textContent = txt ? `Crear tipo «${txt}»` : 'Crear un tipo propio';
}
function notaMenu(txt, mal) {
  const n = $('#tb-menu-nota'); if (!n) return;
  n.innerHTML = !txt ? '' : mal ? errHtml(txt) : `<p class="note">${esc(txt)}</p>`;
}
function cerrarMenu() { T.menu = null; menu.hidden = true; }
// La lista de tipos propios que devuelve el servidor pasa al catálogo de la pantalla
function ponerPropios(lista) {
  Object.keys(T.cat.tipos).forEach((k) => { if (T.cat.tipos[k].propio) delete T.cat.tipos[k]; });
  T.cat.propios = lista.map(({ id, ...t }) => { T.cat.tipos[id] = t; return id; });
}
// Poner un tipo a una columna (del menú o recién creado). Si es propio, o lo era, se avisa al servidor
// para que lo recuerde (u olvide) en otros archivos con una columna así.
function ponerTipo(ci, t) {
  const antes = regla(ci).tipo;
  if (antes === t) return;
  // Tipo nuevo sin regla: el servidor pone la de por defecto y se copia al llegar la vista (ponerVista)
  T.reglas.columnas[ci] = { tipo: t };
  delete T.partes[ci]; T.abiertos.delete(ci); delete T.errTipo[ci];
  T.sel = ci; pintarRejilla(); cambiar();
  if (esPropio(t) || esPropio(antes) || col(ci).recordado) recordar(ci, esPropio(t) ? t : null);
}
async function recordar(ci, t) {
  const id = T.id;
  try {
    await api(ruta('recordar'), { method: 'POST', json: { columna: ci, tipo: t } });
    if (id === T.id && col(ci).recordado && col(ci).recordado !== t) col(ci).recordado = null;
  } catch (e) {
    if (id !== T.id) return;
    T.errTipo[ci] = mensaje(e, 'No he podido guardar este tipo para otros archivos.', MSG_CADUCADA);
    pintarCols();
  }
}
async function crearTipo() {
  const inp = $('input', menu), txt = inp.value.trim(), ci = T.menu, id = T.id;
  if (!txt) { notaMenu('Escribe arriba el nombre del tipo (por ejemplo, Proyecto) y pulsa Intro.'); inp.focus(); return; }
  if (T.creando) return;
  T.creando = true; notaMenu('');
  try {
    const r = await api('/api/tablas/tipos', { method: 'POST', json: { nombre: txt } });
    if (id !== T.id || !T.cat) return;
    ponerPropios(r.propios);
    if (T.menu === ci) cerrarMenu();
    ponerTipo(ci, r.tipo.id);
    const btn = $(`#tb-cols [data-tipo="${ci}"]`); if (btn) btn.focus();
  } catch (e) {
    if (T.menu === ci) { notaMenu(mensaje(e, 'No he podido crear el tipo.'), true); inp.focus(); }
  } finally { T.creando = false; }
}
async function borrarTipo(k) {
  const id = T.id;
  try {
    const r = await api('/api/tablas/tipos?nombre=' + encodeURIComponent(nombreTipo(k)), { method: 'DELETE' });
    if (id !== T.id || !T.cat) return;
    ponerPropios(r.propios);
    // Las columnas que lo llevaban vuelven a su tipo detectado
    let alguna = false;
    T.reglas.columnas.forEach((rg, ci) => {
      if (col(ci).recordado === k) col(ci).recordado = null;
      if (rg.tipo !== k) return;
      T.reglas.columnas[ci] = { tipo: col(ci).tipo }; delete T.partes[ci]; alguna = true;
    });
    if (T.menu !== null) { pintarMenu(); $('input', menu).focus(); }
    if (alguna) { pintarRejilla(); cambiar(); }
  } catch (e) {
    notaMenu(mensaje(e, 'No he podido borrar el tipo.'), true);
  }
}
menu.addEventListener('input', () => { notaMenu(''); filtrarMenu(); });
menu.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter' || !e.target.matches('input')) return;
  e.preventDefault();
  const b = $$('.plist li:not([hidden]) [data-t]', menu)[0];
  if (b) b.click(); else if (!$('.crear', menu).hidden) crearTipo();
});
menu.addEventListener('click', (e) => {
  if (T.menu === null) return;
  const x = e.target.closest('[data-borra]');
  if (x) { borrarTipo(x.dataset.borra); return; }
  if (e.target.closest('[data-crear]')) { crearTipo(); return; }
  const b = e.target.closest('[data-t]'); if (!b) return;
  const ci = T.menu; cerrarMenu();
  ponerTipo(ci, b.dataset.t);
  const btn = $(`#tb-cols [data-tipo="${ci}"]`); if (btn) btn.focus();
});
document.addEventListener('mousedown', (e) => { if (T.menu !== null && !e.target.closest('#tb-menu, #tb-cols [data-tipo]')) cerrarMenu(); });
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || T.menu === null) return;
  const ci = T.menu; cerrarMenu(); const b = $(`#tb-cols [data-tipo="${ci}"]`); if (b) b.focus();
});
$('#tb-cols').addEventListener('wheel', () => { if (T.menu !== null) cerrarMenu(); }, { passive: true });   // al desplazar el panel a mano, el menú se cierra
window.addEventListener('resize', () => { if (T.menu !== null) cerrarMenu(); });

/* ======================= Eventos ======================= */
$('#tb-rejilla').addEventListener('click', (e) => { const th = e.target.closest('th[data-col]'); if (th) seleccionar(+th.dataset.col, 'rejilla'); });
$$('#v-tab [data-vista]').forEach((b) => b.addEventListener('click', () => {
  T.modo = b.dataset.vista;
  $$('#v-tab [data-vista]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
  pintarRejilla();
}));
$('#tb-cambiar').addEventListener('click', () => X.elegirArchivo());
$('#tb-descargar').addEventListener('click', descargar);

// La fila de la cabecera: se vuelve a leer el mismo archivo (puede tardar: con el detector)
$('#tb-cab').addEventListener('change', async (e) => {
  const fila = +e.target.value;
  if (!T.id || !T.an || fila === T.an.cabecera.fila) return;
  cerrarMenu(); clearTimeout(tVista); T.pedido++;
  const n = ++T.carga, id = T.id;
  T.cabecera = true; ponError('#tb-csv-err', ''); pintarIzquierda(); pintarDescarga();
  try {
    const r = await api(`/api/tablas/${encodeURIComponent(id)}/cabecera`, { method: 'POST', json: { fila } });
    if (n !== T.carga) return;
    T.cabecera = false;
    cargar(r);
    $('#tb-cab').focus();
  } catch (err) {
    if (n !== T.carga) return;
    T.cabecera = false;
    if (err.estado === 404) T.caducada = true;
    pintarIzquierda(); pintarDescarga();   // el desplegable vuelve a la fila que había
    ponError('#tb-csv-err', mensaje(err, 'No he podido cambiar la fila de la cabecera.', MSG_CADUCADA));
  }
});

// Panel: elegir regla, tapar juntas
$('#tb-cols').addEventListener('change', (e) => {
  const sel = e.target.closest('select[data-r]');
  if (sel) {
    const ci = +sel.dataset.ci, r = regla(ci), a = col(ci);
    if (sel.dataset.r === 'r2') r.regla2 = sel.value;
    else {
      r.regla = sel.value;
      // Lo que necesita cada regla, con lo de la columna (como en la maqueta)
      if (r.regla === 'funcion' && r.funcion == null) r.funcion = T.cat ? T.cat.funcion_defecto : undefined;
      if (r.regla === 'aleatorio' && !r.aleatorio) r.aleatorio = { min: a.min ?? 0, max: a.max ?? 1, fijo: true };
      if (r.regla === 'mano' && !r.mano) {
        const resp = new Set(T.reglas.respetar.map((x) => String(x).trim()));
        r.mano = Object.fromEntries(Object.entries(a.mano_sugerido || {}).filter(([v]) => !resp.has(v.trim())));
      }
    }
    T.sel = ci; pintarRejilla(); cambiar();
    return;
  }
  const j = e.target.closest('[data-junta]');
  if (j) { T.reglas.enlaces[+j.dataset.junta] = j.checked; cambiar(); return; }
  const fijo = e.target.closest('[data-alea="fijo"]');
  if (fijo) { const r = regla(+fijo.dataset.ci); r.aleatorio = { ...(r.aleatorio || {}), fijo: fijo.checked }; cambiar({ panel: false }); }
});
// Lo que se escribe: f(x), «a mano», mínimo y máximo del aleatorio
$('#tb-cols').addEventListener('input', (e) => {
  const t = e.target; if (t.dataset.ci == null || t.type === 'checkbox') return;
  const ci = +t.dataset.ci, r = regla(ci);
  if (t.dataset.fx) { r.funcion = t.value; cambiar({ panel: false }); }
  else if (t.dataset.mano !== undefined) { r.mano = { ...(r.mano || {}), [t.dataset.mano]: t.value.trim() }; cambiar({ panel: false }); }
  else if (t.dataset.alea === 'min' || t.dataset.alea === 'max') {
    const v = parseNum(t.value, fmtDe(ci));
    t.classList.toggle('mal', v === null);
    if (v !== null) { r.aleatorio = { ...(r.aleatorio || {}), [t.dataset.alea]: v }; cambiar({ panel: false }); }
  }
});
$('#tb-cols').addEventListener('click', (e) => {
  const tb = e.target.closest('[data-tipo]');
  if (tb) { const ci = +tb.dataset.tipo; if (T.menu === ci) cerrarMenu(); else abrirMenu(ci, tb); return; }
  const ed = e.target.closest('[data-ed]');
  if (ed) { T.editando = +ed.dataset.ed; T.sel = T.editando; pintarRejilla(); pintarCols(); return; }
  const ne = e.target.closest('[data-noenc]');
  if (ne) { const ci = +ne.dataset.noenc; if (T.abiertos.has(ci)) T.abiertos.delete(ci); else T.abiertos.add(ci); pintarCols(); return; }
  const pz = e.target.closest('[data-pz]');
  if (pz) {
    const ci = +pz.dataset.ci, k = +pz.dataset.pz, r = regla(ci), pat = patronDe(ci);
    r.piezas = r.piezas || pat.piezas.map((p) => !!p.fija);
    r.piezas[k] = !r.piezas[k];
    r.regla = 'var'; T.sel = ci; pintarRejilla(); cambiar();
    return;
  }
  const hal = e.target.closest('[data-hal]');
  if (hal) {
    const ci = +hal.dataset.ci, h = col(ci).hallados[+hal.dataset.hal];
    if (noTapa(h.v)) T.reglas.no_tapar = T.reglas.no_tapar.filter((x) => norm(x) !== norm(h.v));
    else T.reglas.no_tapar.push(h.v);
    T.sel = ci; pintarRejilla(); cambiar();
    return;
  }
  const h = e.target.closest('.blq-h[data-col]');
  if (h && !e.target.closest('input') && +h.dataset.col !== T.sel) seleccionar(+h.dataset.col, 'panel');
});
// Nombre de una columna sin nombre: solo para esta pantalla (el CSV sale con su cabecera tal cual)
function guardarNombre() {
  const i = $('#tb-ed-nom'); if (!i || T.editando === null) return;
  const v = i.value.trim(), ci = T.editando;
  T.editando = null;
  if (v) T.nombres[ci] = v; else delete T.nombres[ci];
  pintarRejilla(); pintarCols(); pintarDescarga();
}
$('#tb-cols').addEventListener('keydown', (e) => {
  if (e.target.id !== 'tb-ed-nom') return;
  if (e.key === 'Enter') guardarNombre();
  if (e.key === 'Escape') { T.editando = null; pintarCols(); }
});
$('#tb-cols').addEventListener('focusout', (e) => { if (e.target.id === 'tb-ed-nom') setTimeout(guardarNombre, 0); });

// Valores que se respetan siempre
$('#tb-respeta').addEventListener('click', (e) => {
  const q = e.target.closest('[data-quita]');
  if (q) { T.reglas.respetar.splice(+q.dataset.quita, 1); pintarRespeta(); cambiar(); return; }
  if (e.target.id === 'tb-anadir-resp') { T.anadiendo = true; pintarRespeta(); }
});
function anadirResp() {
  const i = $('#tb-nuevo-resp'); if (!i || !T.anadiendo) return;
  const v = i.value.trim(); T.anadiendo = false;
  const nuevo = v && !T.reglas.respetar.includes(v);
  if (nuevo) T.reglas.respetar.push(v);
  pintarRespeta();
  if (nuevo) cambiar();
}
$('#tb-respeta').addEventListener('keydown', (e) => {
  if (e.target.id !== 'tb-nuevo-resp') return;
  if (e.key === 'Enter') anadirResp();
  if (e.key === 'Escape') { T.anadiendo = false; pintarRespeta(); }
});
$('#tb-respeta').addEventListener('focusout', (e) => { if (e.target.id === 'tb-nuevo-resp') setTimeout(anadirResp, 0); });

/* ======================= Lo que usa app.js ======================= */
window.__tablas = {
  abrir,
  pintarNotas() { if (T.an) pintarDescarga(); },
};
pintarTodo();
});
