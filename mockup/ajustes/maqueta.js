// Maqueta «Ajustes» estilo Windows 11: todo inventado; solo recuerda tema y tamaño (localStorage, con try/catch).
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const guardar = (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (e) {} };
const leer = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };

/* ---------- Iconos de contorno (estilo Fluent) ---------- */
const P = {
  doc: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 13h6M9 17h4"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  anon: '<rect x="3" y="6" width="18" height="5" rx="1"/><path d="M3 16h7M14 16h7"/>',
  rest: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
  hist: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17h.01"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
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
$$('i[data-i]').forEach((el) => {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('class', 'i ' + el.className); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
  if (el.getAttribute('style')) s.setAttribute('style', el.getAttribute('style'));
  s.innerHTML = P[el.dataset.i] || ''; el.replaceWith(s);
});

/* ---------- Tema (combo de Apariencia y botones de la maqueta, sincronizados) y tamaño ---------- */
function ponerTema(t) {
  if (t === 'auto') document.documentElement.removeAttribute('data-theme'); else document.documentElement.setAttribute('data-theme', t);
  guardar('anon-maq-tema', t === 'auto' ? null : t);
  $('#tema').value = t;
  $$('.dev .dseg button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.t === t)));
}
$('#tema').addEventListener('change', (e) => ponerTema(e.target.value));
$$('.dev .dseg button').forEach((b) => b.addEventListener('click', () => ponerTema(b.dataset.t)));
ponerTema(document.documentElement.getAttribute('data-theme') || 'auto');

function ponerTamano(z) { document.body.style.zoom = z; $('#tamano').value = z; guardar('anon-maq-tamano', z === '1' ? null : z); }
$('#tamano').addEventListener('change', (e) => ponerTamano(e.target.value));
ponerTamano(leer('anon-maq-tamano') || '1');

/* ---------- Navegación entre páginas ---------- */
function irA(p) {
  if (!$('#p-' + p)) p = 'actualizaciones';
  $$('.pagina > section').forEach((s) => { s.hidden = s.id !== 'p-' + p; });
  $$('.nav a').forEach((a) => { if (a.dataset.p === p) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
  cerrarNav(); cerrarFlyouts();
}
$$('.nav a').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); irA(a.dataset.p); history.replaceState(null, '', '#' + a.dataset.p); }));
$('.nav-back').addEventListener('click', () => avisarGlobal());
function avisarGlobal() { /* en la app volvería a la pestaña de antes; en la maqueta no hay más pantallas */ }

/* Hamburguesa (ventana estrecha) */
const nav = $('#nav');
function cerrarNav() { nav.classList.remove('abierto'); $$('.hamb').forEach((b) => b.setAttribute('aria-expanded', 'false')); }
$$('.hamb').forEach((b) => b.addEventListener('click', (e) => {
  e.stopPropagation(); const abrir = !nav.classList.contains('abierto');
  nav.classList.toggle('abierto', abrir); b.setAttribute('aria-expanded', String(abrir));
  if (abrir) (nav.querySelector('[aria-current]') || nav.querySelector('a')).focus();
}));

/* ---------- Expanders ---------- */
function abrirExp(exp, abrir) {
  const h = $('.exp-h', exp), c = $('.exp-c', exp), b = $('.chev', exp);
  const v = abrir ?? h.dataset.open !== 'true';
  h.dataset.open = String(v); c.hidden = !v; b.setAttribute('aria-expanded', String(v));
}
$$('.exp').forEach((exp) => {
  $('.chev', exp).addEventListener('click', () => abrirExp(exp));
  // toda la cabecera abre/cierra, salvo el interruptor
  $('.exp-h', exp).addEventListener('click', (e) => { if (!e.target.closest('button, a')) abrirExp(exp); });
});
function verNovedades() { irA('actualizaciones'); abrirExp($('#novedades'), true); $('#novedades').scrollIntoView({ block: 'center' }); }
$$('[data-abre-nov]').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); verNovedades(); }));
$('[data-ir-nov]').addEventListener('click', verNovedades);

/* ---------- Actualizaciones ---------- */
let estado = 'aldia', temporizador = null;
function capa(cont, attr, valor) { $$(`[${attr}]`, cont).forEach((el) => { if (el.getAttribute(attr) === valor) el.removeAttribute('data-off'); else el.setAttribute('data-off', ''); }); }
function pintarAct() {
  const bloq = estado === 'org' || estado === 'sin';
  const tg = $('#tg-auto');
  tg.setAttribute('aria-checked', String(!['apagado', 'org', 'sin'].includes(estado)));
  tg.setAttribute('aria-disabled', String(bloq));
  $('#exp-auto .exp-h').parentElement.classList.toggle('dis', bloq);
  capa($('#auto-d'), 'data-x', estado === 'org' ? 'org' : estado === 'sin' ? 'sin' : 'normal');
  capa($('#estado'), 'data-e', estado);
  $('#org-bar').hidden = estado !== 'org';
  $('#org-fila').hidden = estado !== 'org';
  $('#nov-012').hidden = !['lista', 'descargando'].includes(estado);
  // «Buscar ahora» funciona también con la búsqueda automática desactivada; no si lo bloquea la organización
  $('#buscar').disabled = bloq || estado === 'buscando' || estado === 'descargando';
  $('#dev-estado').value = estado;
}
function poner(e) { clearTimeout(temporizador); estado = e; pintarAct(); }
const ahora = () => { const d = new Date(); return `hoy a las ${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`; };
$('#tg-auto').addEventListener('click', () => {
  if ($('#tg-auto').getAttribute('aria-disabled') === 'true') return;
  poner($('#tg-auto').getAttribute('aria-checked') === 'true' ? 'apagado' : 'aldia');
});
$('#buscar').addEventListener('click', () => {
  const venia = estado;
  poner('buscando');
  temporizador = setTimeout(() => {
    if (venia === 'apagado') { $('#apagado-sub').textContent = `Comprobado ${ahora()}: estás al día. Solo se busca cuando pulsas «Buscar ahora».`; estado = 'apagado'; }
    else { $('.hora').textContent = ahora(); estado = 'aldia'; }
    pintarAct();
  }, 1600);
});
$('#dev-estado').addEventListener('change', (e) => poner(e.target.value));

/* ---------- Avisos de «se abriría…» (hueco reservado) ---------- */
const OK = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>';
function avisar(id, msg) { const s = $('#aviso-' + id); s.innerHTML = OK + '<span>' + msg + '</span>'; clearTimeout(s._t); s._t = setTimeout(() => { s.innerHTML = ''; }, 4000); }
$$('[data-aviso]').forEach((el) => el.addEventListener('click', () => avisar(el.dataset.aviso, el.dataset.msg)));

/* ---------- Copiar versión ---------- */
$('#copiar').addEventListener('click', () => {
  const txt = 'Anonimizador 0.1.1 (compilado el 2026-11-12) · Windows';
  try { navigator.clipboard && navigator.clipboard.writeText(txt); } catch (e) {}
  const [a, b] = $$('#copiar .swap > span');
  a.classList.add('off'); b.classList.remove('off');
  setTimeout(() => { a.classList.remove('off'); b.classList.add('off'); }, 1800);
});

/* ---------- Flyouts de confirmación ---------- */
function cerrarFlyouts(excepto) {
  $$('.flyout').forEach((f) => { if (f !== excepto && !f.hidden) { f.hidden = true; $(`[aria-controls="${f.id}"]`).setAttribute('aria-expanded', 'false'); } });
}
function flyout(boton, fly, alConfirmar) {
  boton.addEventListener('click', (e) => {
    e.stopPropagation(); cerrarFlyouts(fly);
    fly.hidden = !fly.hidden; boton.setAttribute('aria-expanded', String(!fly.hidden));
    if (!fly.hidden) $('[data-no]', fly).focus();
  });
  fly.addEventListener('click', (e) => {
    e.stopPropagation();
    const ok = e.target.closest('[data-ok]'), no = e.target.closest('[data-no]');
    if (!ok && !no) return;
    if (ok) alConfirmar();
    fly.hidden = true; boton.setAttribute('aria-expanded', 'false'); boton.focus();
  });
}
document.addEventListener('click', (e) => { cerrarFlyouts(); if (!e.target.closest('#nav')) cerrarNav(); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') { const f = $('.flyout:not([hidden])'); cerrarFlyouts(); if (f) $(`[aria-controls="${f.id}"]`).focus(); cerrarNav(); } });

flyout($('#h-todo'), $('#fly-todo'), () => { $('#h-cuenta').textContent = 'No hay informes guardados.'; $('#h-todo').disabled = true; });
flyout($('#reset'), $('#fly-reset'), () => {
  if (estado !== 'org' && estado !== 'sin') poner('aldia');
  $('#h-auto').value = '30'; ponerTema('auto'); ponerTamano('1');
  avisar('ac', 'Ajustes restablecidos.');
});

/* ---------- Arranque: ?estado=…  y  #pagina (para capturas) ---------- */
const q = new URLSearchParams(location.search).get('estado');
if (q && $(`#dev-estado option[value="${q}"]`)) estado = q;
pintarAct();
irA(location.hash.slice(1) || 'actualizaciones');
