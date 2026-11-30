/* Anonimizador: la pantalla de Ajustes (botón del engranaje), al estilo de Configuración de Windows 11.
 * Maqueta validada: mockup/ajustes/. Usa lo de app.js (window.__anon) y la API del contrato:
 * /api/ajustes, /api/ajustes/restablecer, /api/actualizaciones(+/buscar), /api/acerca, /api/abrir/<clave>.
 * Tema y tamaño del texto los guarda app.js en este navegador; lo demás, el servidor.
 * Los enlaces (código, informar de un problema) los abre el servidor en el navegador de Windows al
 * pulsarlos: esta página no pide nada fuera del programa.
 */
'use strict';

document.addEventListener('DOMContentLoaded', () => {
const X = window.__anon;
const { S, api, mensaje, esc } = X;
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const V = $('#v-ajus');

/* ======================= Iconos de contorno (estilo Fluent, los de la maqueta) ======================= */
const P = {
  logo: '<path d="M6 3h8l4 4v14H6z"/><path d="M9 12h6M9 16h4"/>',
  doc: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 13h6M9 17h4"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  hist: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17h.01"/>',
  back: '<path d="M20 12H5M11 6l-6 6 6 6"/>',
  update: '<path d="M20 11a8 8 0 0 0-14.3-4.9L4 8"/><path d="M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.3 4.9L20 16"/><path d="M20 20v-4h-4"/>',
  brush: '<path d="M12 3a9 9 0 1 0 0 18c1 0 1.6-.8 1.6-1.6 0-.5-.2-.8-.4-1.1-.3-.3-.4-.7-.4-1.1 0-.9.7-1.6 1.6-1.6H16a5 5 0 0 0 5-5c0-4.2-4-7.6-9-7.6z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="15" cy="7.5" r="1"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  okc: '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16 9.5"/>',
  ok: '<path d="M5 12l5 5 9-10"/>',
  down: '<circle cx="12" cy="12" r="9"/><path d="M12 7v9M8.5 12.5L12 16l3.5-3.5"/>',
  warn: '<path d="M12 3.5L2.5 20h19z"/><path d="M12 10v4.5M12 17.5h.01"/>',
  pause: '<circle cx="12" cy="12" r="9"/><path d="M10 9v6M14 9v6"/>',
  org: '<path d="M4 21V5l8-2v18M12 7h8v14M7 8h2M7 12h2M7 16h2M15 11h2M15 15h2M2 21h20"/>',
  chev: '<path d="M6 9l6 6 6-6"/>',
  chevr: '<path d="M9 6l6 6-6 6"/>',
  ext: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  spark: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/>',
  timer: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2M9 2h6"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  text: '<path d="M3 19l5-13 5 13M5 14h6"/><path d="M14 19l3.5-9 3.5 9M15.2 16h4.6"/>',
  play: '<circle cx="12" cy="12" r="9"/><path d="M10 8.5l5 3.5-5 3.5z"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/>',
  shield: '<path d="M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  code: '<path d="M8 8l-4 4 4 4M16 8l4 4-4 4M14 5l-4 14"/>',
  flag: '<path d="M5 21V4M5 4h11l-2 4 2 4H5"/>',
  reset: '<path d="M4 12a8 8 0 1 0 2.3-5.7L4 8.5"/><path d="M4 4v4.5h4.5"/>',
};
$$('i[data-i]', V).forEach((el) => {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('class', ('i aj-i ' + el.className).trim()); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
  s.innerHTML = P[el.dataset.i] || ''; el.replaceWith(s);
});

/* ======================= Estado ======================= */
const AJ = { pagina: 'actualizaciones', act: null, acerca: null, cuenta: null, sondeo: null, avisos: {}, avisoQuitado: false };
const PAGINAS = ['actualizaciones', 'historial', 'apariencia', 'ayuda', 'acerca'];
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
function fechaLarga(iso) {   // «2026-11-12» → «12 de noviembre de 2026»
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '');
  return m ? `${+m[3]} de ${MESES[+m[2] - 1]} de ${m[1]}` : '';
}
const enAjustes = () => X.modo() === 'ajus';

/* ======================= Navegación ======================= */
const VOLVER = { anon: 'Volver a Anonimizar', rest: 'Volver a Restaurar', hist: 'Volver al Historial' };
function abrir(p = AJ.pagina) {
  if ($('#b-ajustes').disabled) return;   // durante el tutorial
  if (!enAjustes()) X.setMode('ajus');
  const t = VOLVER[X.modoAntesDeAjustes()] || VOLVER.anon;
  $('#aj-volver-t').textContent = t; $('#aj-volver').title = t;
  irA(p);
  if (!AJ.acerca) cargarAcerca();
}
function irA(p) {
  if (!PAGINAS.includes(p)) p = 'actualizaciones';
  AJ.pagina = p;
  PAGINAS.forEach((x) => { $('#aj-p-' + x).hidden = x !== p; });
  $$('.aj-nav a').forEach((a) => { if (a.dataset.aj === p) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
  cerrarNav(); cerrarFlyouts();
  $('.aj-pag').scrollTop = 0;
  try { history.replaceState(null, '', location.pathname + location.search + '#ajustes/' + p); } catch (e) { /* sin historial */ }
  pintar();
  if (p === 'actualizaciones') cargarAct();
  if (p === 'historial') contarInformes();
}
function volver() { X.setMode(X.modoAntesDeAjustes()); $('#b-ajustes').focus(); }
$('#b-ajustes').addEventListener('click', () => (enAjustes() ? volver() : abrir()));
$('#aj-volver').addEventListener('click', volver);
$$('.aj-nav a').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); irA(a.dataset.aj); }));
document.addEventListener('click', (e) => {
  const ir = e.target.closest('[data-ir-ajustes]');
  if (ir) { e.preventDefault(); abrir(ir.dataset.irAjustes); }
});

// Ventana estrecha: el panel se abre con la hamburguesa, encima de la página
const nav = $('#aj-nav');
function cerrarNav() { nav.classList.remove('abierto'); $$('.aj-hamb').forEach((b) => b.setAttribute('aria-expanded', 'false')); }
$$('.aj-hamb').forEach((b) => b.addEventListener('click', (e) => {
  e.stopPropagation();
  const abrirlo = !nav.classList.contains('abierto');
  nav.style.top = Math.max(0, $('.top').getBoundingClientRect().bottom) + 'px';   // debajo de la cabecera
  nav.classList.toggle('abierto', abrirlo); b.setAttribute('aria-expanded', String(abrirlo));
  if (abrirlo) (nav.querySelector('[aria-current]') || nav.querySelector('a')).focus();
}));

/* ======================= Expanders ======================= */
function abrirExp(exp, abrirlo) {
  const h = $('.aj-exp-h', exp), c = $('.aj-exp-c', exp), b = $('.aj-chev', exp);
  const v = abrirlo ?? h.dataset.open !== 'true';
  h.dataset.open = String(v); c.hidden = !v; b.setAttribute('aria-expanded', String(v));
}
$$('.aj-exp', V).forEach((exp) => {
  $('.aj-chev', exp).addEventListener('click', () => abrirExp(exp));
  // toda la cabecera abre y cierra, salvo los controles
  $('.aj-exp-h', exp).addEventListener('click', (e) => { if (!e.target.closest('button, a, select')) abrirExp(exp); });
});
function verNovedades() {
  irA('actualizaciones');
  abrirExp($('#aj-novedades'), true);
  $('#aj-novedades').scrollIntoView({ block: 'center' });
  $('#aj-novedades .aj-chev').focus({ preventScroll: true });
}
V.addEventListener('click', (e) => { const n = e.target.closest('[data-aj-nov]'); if (n) { e.preventDefault(); verNovedades(); } });

/* ======================= Actualizaciones ======================= */
function capa(cont, attr, valor) {
  $$(`[${attr}]`, cont).forEach((el) => { if (el.getAttribute(attr) === valor) el.removeAttribute('data-off'); else el.setAttribute('data-off', ''); });
}
function estadoHero(a) {
  if (a.gestionado) return 'org';
  if (!a.disponible || a.estado === 'no_disponible') return 'sin';
  if (['buscando', 'descargando', 'lista', 'error'].includes(a.estado)) return a.estado;
  if (!a.automatico) return 'apagado';
  return a.estado === 'al_dia' ? 'aldia' : 'pendiente';
}
// Notas de una versión (sección del CHANGELOG): «### Título» y «- punto», sin más markdown
function notasHtml(md) {
  const out = []; let lista = false;
  const cerrar = () => { if (lista) { out.push('</ul>'); lista = false; } };
  for (const l of String(md || '').split('\n')) {
    const t = l.trim();
    if (!t) { cerrar(); continue; }
    const h = /^#{1,6}\s+(.*)$/.exec(t), li = /^[-*]\s+(.*)$/.exec(t);
    const limpio = (x) => esc(x.replace(/\*\*([^*]+)\*\*/g, '$1').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1'));
    if (h) { cerrar(); out.push(`<span class="aj-md-h">${limpio(h[1])}</span>`); }
    else if (li) { if (!lista) { out.push('<ul>'); lista = true; } out.push(`<li>${limpio(li[1])}</li>`); }
    else { cerrar(); out.push(`<span class="aj-md-p">${limpio(t)}</span>`); }
  }
  cerrar();
  return out.join('');
}
function pintarAct() {
  const a = AJ.act;
  const tg = $('#aj-tg-auto'), buscar = $('#aj-buscar');
  // Aviso de la primera vez (cabecera): el servidor dice si toca (instalado, origen GitHub, sin
  // directiva, búsqueda automática puesta y sin «Entendido»). Si se apaga la búsqueda, se va.
  $('#aviso-red').hidden = !(a && a.aviso_red) || AJ.avisoQuitado;
  if (!a) { buscar.disabled = true; return; }
  const e = estadoHero(a);
  const bloq = e === 'org' || e === 'sin';
  capa($('#aj-estado'), 'data-e', e);
  $('#aj-org-bar').hidden = e !== 'org';
  $('#aj-org-fila').hidden = e !== 'org';
  const ult = a.ultima_comprobacion ? X.cuandoFrase(a.ultima_comprobacion) : '';
  $('[data-ultima]', V).textContent = ult || 'todavía no';
  $('[data-ultimo-intento]', V).textContent = ult ? ` Último intento: ${ult}.` : '';
  $('[data-nueva-txt]', V).textContent = a.version_nueva ? `la versión ${a.version_nueva}` : 'una versión nueva';
  $('[data-nueva-cap]', V).textContent = a.version_nueva ? `Versión ${a.version_nueva}` : 'Versión nueva';
  $('#aj-apagado-sub').textContent = a.estado === 'al_dia' && ult ? `Comprobado ${ult}: estás al día. Solo se busca cuando pulsas «Buscar ahora».`
    : ult ? `Última comprobación: ${ult}. Puedes buscar cuando quieras.` : 'Solo se busca cuando pulsas «Buscar ahora».';
  // Interruptor: el ajuste que lee el actualizador; con la organización o sin actualizaciones, apagado y bloqueado
  tg.setAttribute('aria-checked', String(!bloq && a.automatico !== false));
  tg.setAttribute('aria-disabled', String(bloq));
  $('#aj-exp-auto').classList.toggle('dis', bloq);
  capa($('#aj-auto-d'), 'data-x', e === 'org' ? 'org' : e === 'sin' ? 'sin' : 'normal');
  // «Buscar ahora» funciona también con la búsqueda automática desactivada; no si lo bloquea la organización
  buscar.disabled = bloq || e === 'buscando' || e === 'descargando';
  // Versión instalada y novedades
  const v = a.version_actual || (AJ.acerca && AJ.acerca.version) || '';
  const comp = AJ.acerca ? AJ.acerca.compilado : null;
  $('#aj-version-d').textContent = v ? `${v} · ${comp ? fechaLarga(comp) : 'desarrollo'}` : '';
  let nov = '';
  if (a.version_nueva && (a.estado === 'lista' || a.estado === 'descargando')) {
    nov += `<div class="aj-exp-r"><span class="aj-k">${esc(a.version_nueva)} (al cerrar)</span><span class="aj-v">${notasHtml(a.notas_nueva) || 'Sin notas.'}</span></div>`;
  }
  nov += `<div class="aj-exp-r"><span class="aj-k">${esc(v || 'Esta versión')} (la tuya)</span><span class="aj-v">${notasHtml(a.novedades) || 'Sin novedades apuntadas.'}</span></div>`;
  $('#aj-nov-c').innerHTML = nov;
  // Mientras busca o descarga, se vuelve a preguntar
  clearTimeout(AJ.sondeo);
  if (e === 'buscando' || e === 'descargando') AJ.sondeo = setTimeout(() => { if (enAjustes()) cargarAct(); }, 1500);
}
async function cargarAct() {
  try { AJ.act = await api('/api/actualizaciones'); X.ponError('#aj-buscar-err', ''); }
  catch (e) { X.ponError('#aj-buscar-err', mensaje(e, 'No he podido ver el estado de las actualizaciones.')); }
  pintarAct();
}
$('#aj-buscar').addEventListener('click', async () => {
  const b = $('#aj-buscar'); b.disabled = true;
  try { AJ.act = await api('/api/actualizaciones/buscar', { method: 'POST' }); X.ponError('#aj-buscar-err', ''); }
  catch (e) { X.ponError('#aj-buscar-err', mensaje(e, 'No he podido buscar.')); }
  pintarAct();
});
$('#aj-tg-auto').addEventListener('click', async () => {
  const tg = $('#aj-tg-auto');
  if (tg.getAttribute('aria-disabled') === 'true') return;
  const nuevo = tg.getAttribute('aria-checked') !== 'true';
  tg.setAttribute('aria-checked', String(nuevo));   // al momento; si no se guarda, vuelve
  await X.guardarAjustes({ buscar_actualizaciones: nuevo }, '#aj-auto-err');
  await cargarAct();
});

$('#aviso-red-ok').addEventListener('click', async () => {
  AJ.avisoQuitado = true; $('#aviso-red').hidden = true;   // al momento; si no se guarda, sale otra vez la próxima vez
  try {
    AJ.act = await api('/api/actualizaciones/aviso-visto', { method: 'POST' });
    S.ajustes = { ...S.ajustes, aviso_red_visto: true };   // que un PUT de los ajustes no lo deshaga
  } catch (e) { /* sin guardar: no se molesta con un error */ }
  pintarAct();
});

/* ======================= Historial ======================= */
async function contarInformes() {
  try { const r = await api('/api/historial'); AJ.cuenta = Array.isArray(r) ? r.length : 0; X.ponError('#aj-h-err', ''); }
  catch (e) { AJ.cuenta = null; X.ponError('#aj-h-err', mensaje(e, 'No he podido contar los informes.')); }
  pintarCuenta();
}
function pintarCuenta() {
  const n = AJ.cuenta;
  $('#aj-h-cuenta').textContent = n == null ? 'Contando…' : !n ? 'No hay informes guardados.'
    : `${n} ${n === 1 ? 'informe, guardado' : 'informes, guardados'} solo en este PC.`;
  $('#aj-h-todo').disabled = n === 0;
  $('#aj-fly-todo-t').textContent = n ? `¿Borrar todo el historial (${n} ${n === 1 ? 'informe' : 'informes'})?` : '¿Borrar todo el historial?';
}
$('#aj-h-auto').addEventListener('change', async (e) => {
  const v = +e.target.value;
  if (await X.guardarAjustes({ borrar_tras_dias: v || null }, '#aj-h-auto-err')) { X.H.sucio = true; contarInformes(); }
  X.pintarAjustes();
});

/* ======================= Apariencia ======================= */
$('#aj-tema').addEventListener('change', (e) => X.ponerTema(e.target.value));
$('#aj-texto').addEventListener('change', (e) => X.ponerTexto(e.target.value));

/* ======================= Ayuda y enlaces: abrir lo que hay en el PC ======================= */
const ABRIENDO = {
  manual: 'Abriendo las instrucciones en tu visor de PDF…',
  ejemplos: 'Abriendo la carpeta de ejemplos en el Explorador de archivos…',
  datos: 'Abriendo la carpeta en el Explorador de archivos…',
  licencias: 'Abriendo las licencias…',
  codigo: 'Abriendo la página del código en tu navegador…',
  problema: 'Abriendo la página en tu navegador. No pegues datos de los informes.',
};
const OK_ICO = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>';
const ERR_ICO = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v6M12 16.5h.01"/></svg>';
function avisar(slot, msg, error = false) {
  slot.classList.toggle('mal', error);
  slot.innerHTML = (error ? ERR_ICO : OK_ICO) + '<span>' + esc(msg) + '</span>';
  clearTimeout(AJ.avisos[slot.id]);
  AJ.avisos[slot.id] = setTimeout(() => { slot.innerHTML = ''; }, error ? 8000 : 4000);
}
V.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-abrir]'); if (!b) return;
  const que = b.dataset.abrir, slot = $('.aj-aviso', b.closest('section'));
  b.disabled = true;
  try { await api('/api/abrir/' + encodeURIComponent(que), { method: 'POST' }); avisar(slot, ABRIENDO[que] || 'Abriendo…'); }
  catch (err) { avisar(slot, mensaje(err, 'No se ha podido abrir.'), true); }
  finally { b.disabled = false; }
});
$('#aj-tutorial').addEventListener('click', () => { X.setMode(X.modoAntesDeAjustes()); $('#tut-ayuda').click(); });

/* ======================= Acerca de ======================= */
async function cargarAcerca() {
  try { AJ.acerca = await api('/api/acerca'); } catch (e) { AJ.acerca = null; return; }
  const a = AJ.acerca;
  $('#aj-vv').textContent = `Versión ${a.version || '?'} · ${a.compilado ? 'compilada el ' + fechaLarga(a.compilado) : 'desarrollo'}`;
  $('#aj-datos').textContent = a.carpeta_datos || '';
  Object.entries(a.disponibles || {}).forEach(([k, si]) => $$(`[data-abrir="${k}"]`, V).forEach((b) => { b.hidden = !si; }));
  pintarAct();
}
$('#aj-copiar').addEventListener('click', async (e) => {
  const b = e.currentTarget, a = AJ.acerca;
  try { await X.copiar(a ? a.texto_version : 'Anonimizador'); X.flashLabel(b); } catch (err) { /* sin portapapeles: no se cambia el rótulo */ }
});

/* ======================= Confirmaciones en la página (sin ventanas del navegador) ======================= */
function cerrarFlyouts(excepto) {
  $$('.aj-flyout', V).forEach((f) => { if (f !== excepto && !f.hidden) { f.hidden = true; $(`[aria-controls="${f.id}"]`).setAttribute('aria-expanded', 'false'); } });
}
function flyout(boton, fly, alConfirmar) {
  boton.addEventListener('click', (e) => {
    e.stopPropagation(); cerrarFlyouts(fly);
    fly.hidden = !fly.hidden; boton.setAttribute('aria-expanded', String(!fly.hidden));
    if (!fly.hidden) { $('[data-no]', fly).focus({ preventScroll: true }); fly.scrollIntoView({ block: 'nearest' }); }
  });
  fly.addEventListener('click', async (e) => {
    e.stopPropagation();
    const ok = e.target.closest('[data-ok]'), no = e.target.closest('[data-no]');
    if (!ok && !no) return;
    if (ok) { ok.disabled = true; try { await alConfirmar(); } finally { ok.disabled = false; } }
    fly.hidden = true; boton.setAttribute('aria-expanded', 'false');
    if (!boton.disabled) boton.focus();
  });
}
document.addEventListener('click', (e) => { if (!enAjustes()) return; cerrarFlyouts(); if (!e.target.closest('#aj-nav')) cerrarNav(); });
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || !enAjustes()) return;
  const f = $('.aj-flyout:not([hidden])', V);
  cerrarFlyouts();
  if (f) $(`[aria-controls="${f.id}"]`).focus();
  if (nav.classList.contains('abierto')) { cerrarNav(); $('.aj-pag section:not([hidden]) .aj-hamb').focus(); }
});

flyout($('#aj-h-todo'), $('#aj-fly-todo'), async () => {
  try { await X.borrarTodoElHistorial(); AJ.cuenta = 0; X.ponError('#aj-h-err', ''); }
  catch (e) { X.ponError('#aj-h-err', mensaje(e, 'No he podido borrar el historial.')); }
  pintarCuenta();
});
flyout($('#aj-reset'), $('#aj-fly-reset'), async () => {
  try {
    const r = await api('/api/ajustes/restablecer', { method: 'POST' });
    if (r && typeof r === 'object') S.ajustes = { ...S.ajustes, ...r };
    X.ponerTema('auto'); X.ponerTexto('normal');
    X.ponError('#aj-reset-err', '');
    X.H.sucio = true;
    X.pintarAjustes();
    cargarAct();
    avisar($('#aj-aviso-reset'), 'Ajustes restablecidos.');
  } catch (e) {
    X.ponError('#aj-reset-err', mensaje(e, 'No he podido restablecer los ajustes.'));
  }
});

/* ======================= Pintar lo que depende de los ajustes ======================= */
function pintar() {
  const sel = $('#aj-h-auto'), d = S.ajustes.borrar_tras_dias || 0, v = String(d);
  if (![...sel.options].some((o) => o.value === v)) sel.add(new Option(`Pasados ${d} días`, v));
  sel.value = v;
  $('#aj-tema').value = X.temaActual();
  $('#aj-texto').value = X.textoActual();
  pintarAct();
}

window.__ajustes = { abrir, pintar };
pintar();
cargarAct();   // también para el aviso de la primera vez
const h = /^#ajustes(?:\/([a-z]+))?$/.exec(location.hash);
if (h) abrir(h[1] || 'actualizaciones');
});
