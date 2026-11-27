// Maqueta «Ajustes»: todo inventado, no lee ni guarda nada salvo el tema (localStorage, como las demás maquetas).
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

/* ---------- Tema ---------- */
function marcarTema() {
  const v = document.documentElement.getAttribute('data-theme') || 'auto';
  $$('.theme button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.t === v)));
}
$$('.theme button').forEach((b) => b.addEventListener('click', () => {
  const t = b.dataset.t;
  if (t === 'auto') document.documentElement.removeAttribute('data-theme'); else document.documentElement.setAttribute('data-theme', t);
  try { t === 'auto' ? localStorage.removeItem('anon-maq-tema') : localStorage.setItem('anon-maq-tema', t); } catch (e) {}
  marcarTema();
}));
marcarTema();

/* ---------- Vistas: las tres pestañas y Ajustes ---------- */
const NOMBRE = { anon: 'Anonimizar', rest: 'Restaurar', hist: 'Historial' };
let vista = 'aj', vuelta = 'anon';
function ir(v) {
  if (v !== 'aj') vuelta = v;
  vista = v;
  $$('.view').forEach((s) => { s.hidden = s.id !== 'v-' + v; });
  $$('.mode button').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.v === v)));
  $('#b-ajustes').setAttribute('aria-pressed', String(v === 'aj'));
  $('#volver-t').textContent = 'Volver a ' + NOMBRE[vuelta];
}
$$('.mode button').forEach((b) => b.addEventListener('click', () => ir(b.dataset.v)));
$('#b-ajustes').addEventListener('click', () => ir(vista === 'aj' ? vuelta : 'aj'));
$('#volver').addEventListener('click', () => ir(vuelta));
$('#ir-aj-hist').addEventListener('click', () => { ir('aj'); $('#h-auto').focus(); });

/* ---------- Actualizaciones ---------- */
let estado = 'aldia', temporizador = null;
function capa(cont, attr, valor) { $$(`[${attr}]`, cont).forEach((el) => { if (el.getAttribute(attr) === valor) el.removeAttribute('data-off'); else el.setAttribute('data-off', ''); }); }
function pintarAct() {
  const bloq = estado === 'org' || estado === 'sin';
  const sw = $('#sw-act');
  sw.setAttribute('aria-checked', String(!['apagado', 'org', 'sin'].includes(estado)));
  sw.setAttribute('aria-disabled', String(bloq));
  $('#sw-fila').classList.toggle('bloq', bloq);
  capa($('#act-expl'), 'data-x', estado === 'org' ? 'org' : estado === 'sin' ? 'sin' : 'normal');
  capa($('#act-estado'), 'data-e', estado);
  $('#buscar').disabled = bloq || estado === 'buscando' || estado === 'descargando';
  $('#dev-estado').value = estado;
}
function poner(e) { clearTimeout(temporizador); estado = e; pintarAct(); }
$('#sw-act').addEventListener('click', () => {
  if ($('#sw-act').getAttribute('aria-disabled') === 'true') return;
  poner($('#sw-act').getAttribute('aria-checked') === 'true' ? 'apagado' : 'aldia');
});
$('#buscar').addEventListener('click', () => {
  const venia = estado;
  poner('buscando');
  temporizador = setTimeout(() => {
    const d = new Date();
    $('.hora').textContent = `hoy a las ${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`;
    // «Buscar ahora» con las automáticas apagadas: comprueba una vez y el interruptor sigue apagado
    estado = venia === 'apagado' ? 'apagado' : 'aldia';
    if (venia === 'apagado') avisar('act', 'Comprobado: no hay ninguna versión más nueva.');
    pintarAct();
  }, 1600);
});
$('#dev-estado').addEventListener('change', (e) => poner(e.target.value));

/* ---------- Avisos de «se abriría…» (hueco reservado: no mueve nada) ---------- */
const OK = '<svg class="i" viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg>';
document.addEventListener('click', (ev) => {
  const el = ev.target.closest('[data-aviso]'); if (!el) return;
  if (el.tagName === 'A') ev.preventDefault();
  avisar(el.dataset.aviso, el.dataset.msg || 'Se abriría la página de novedades, con lo que cambia en esa versión.');
});
function avisar(id, msg) {
  const slot = $('#aviso-' + id);
  slot.innerHTML = OK + '<span>' + msg + '</span>';
  clearTimeout(slot._t); slot._t = setTimeout(() => { slot.innerHTML = ''; }, 4000);
}

/* ---------- Historial: auto-borrado y borrar todo ---------- */
$('#h-auto').addEventListener('change', (e) => {
  const o = e.target.selectedOptions[0];
  $('#h-dias').textContent = o.value === '0' ? '(nunca)' : o.textContent;
});
function dosPasos(boton, conf, attr, alConfirmar) {
  boton.addEventListener('click', () => { conf.hidden = !conf.hidden; boton.setAttribute('aria-expanded', String(!conf.hidden)); });
  conf.addEventListener('click', (ev) => {
    const b = ev.target.closest(`[${attr}]`); if (!b) return;
    if (b.getAttribute(attr) === 'ok') alConfirmar();
    conf.hidden = true; boton.setAttribute('aria-expanded', 'false'); boton.focus();
  });
}
dosPasos($('#h-todo'), $('#h-todo-conf'), 'data-todo', () => {
  $('#h-cuenta').textContent = 'Historial borrado. No hay informes guardados.';
  $('#h-todo').disabled = true;
});
dosPasos($('#reset'), $('#reset-conf'), 'data-reset', () => {
  if (estado !== 'org' && estado !== 'sin') poner('aldia');
  $('#h-auto').value = '30'; $('#h-dias').textContent = '30 días';
  document.documentElement.removeAttribute('data-theme');
  try { localStorage.removeItem('anon-maq-tema'); } catch (e) {}
  marcarTema();
});

/* ---------- Arranque (?estado=… para capturas) ---------- */
const q = new URLSearchParams(location.search).get('estado');
if (q && $(`#dev-estado option[value="${q}"]`)) estado = q;
pintarAct();
ir('aj');
