/* Maqueta «vista tipo Word». Sin servidor: el contenido de los dos Word de ejemplo va escrito a mano aquí
   (ejemplos/Informe social de seguimiento (ejemplo).docx y ejemplos/Respuesta de la IA (ejemplo).docx).
   Añadido solo en la maqueta: en la respuesta, ChatGPT marca dos cambios suyos sin control de cambios,
   con resaltado amarillo y con texto en rojo, y pone en negrita «Propuesta concreta:». */
'use strict';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

/* ---------- Datos del ejemplo (todos inventados) ---------- */
const TIPOS = {
  persona: { tag: 'Persona', plural: 'Personas' }, direccion: { tag: 'Dirección', plural: 'Direcciones' },
  localidad: { tag: 'Localidad', plural: 'Localidades' }, dni: { tag: 'DNI/NIE', plural: 'DNI y NIE' },
  telefono: { tag: 'Teléfono', plural: 'Teléfonos' }, correo: { tag: 'Correo', plural: 'Correos' },
  expediente: { tag: 'Nº expediente', plural: 'Números de expediente' }, centro: { tag: 'Centro', plural: 'Centros y organizaciones' },
};
const DATOS = {
  P1: { t: 'persona', real: 'Rosalía Ferrer Ibáñez', sub: 'PERSONA_1', var: ['Rosalía'], donde: '1 en un comentario' },
  P2: { t: 'persona', real: 'Iker', sub: 'PERSONA_2' },
  P3: { t: 'persona', real: 'Noa', sub: 'PERSONA_3' },
  P4: { t: 'persona', real: 'Javier Molina Ruiz', sub: 'PERSONA_4' },
  P5: { t: 'persona', real: 'Canelo', sub: 'PERSONA_5' },
  P6: { t: 'persona', real: 'Marta Salinas Vega', sub: 'PERSONA_6' },
  P7: { t: 'persona', real: 'Pilar Ibáñez Soler', sub: 'PERSONA_7', donde: '1 en un comentario' },
  P8: { t: 'persona', real: 'Lucía Andrade Pons', sub: 'PERSONA_8' },
  D1: { t: 'direccion', real: 'Calle de los Almendros 14, 2.º B', sub: 'DIRECCION_1' },
  L1: { t: 'localidad', real: 'Alcalá de Guadaíra', sub: 'LOCALIDAD_1' },
  N1: { t: 'dni', real: '99999999R', sub: 'DNI_1' },
  T1: { t: 'telefono', real: '762 48 73 90', sub: 'TELEFONO_1' },
  T2: { t: 'telefono', real: '755 21 98 47', sub: 'TELEFONO_2', donde: 'en texto tachado' },
  E1: { t: 'correo', real: 'rosalia.ferrer@example.com', sub: 'CORREO_1' },
  X1: { t: 'expediente', real: 'SS-2025/01473', sub: 'EXPEDIENTE_1' },
  C1: { t: 'centro', real: 'CEIP Los Olivos', sub: 'CENTRO_1' },
};
const COD = 'C7Z';
const etq = (k) => `[${COD}-${DATOS[k].sub}]`;
const AUT = {
  tomas: { real: 'Tomás Rivas Llorente', ini: 'TR', anon: 'Revisor 1', anonIni: 'R1', meta: '2 cambios y 1 comentario' },
  lucia: { real: 'Lucía Andrade Pons', ini: 'LA', anon: 'Revisor 2', anonIni: 'R2', meta: '3 cambios y 1 comentario' },
  gpt: { real: 'ChatGPT', ini: 'IA', anon: 'ChatGPT', anonIni: 'IA', ia: true },
};

/* ---------- Estado ---------- */
const st = {
  modo: 'anon', vista: 'sub', marcas: { anon: 'todas', rest: 'todas' },
  off: new Set(), offUna: new Set(), plegadas: new Set(), activo: { anon: null, rest: null },
  aviso: 'abierto',   // abierto | hecho | ignorado
};
let ctx = { doc: 'anon', n: 0, cuenta: null };

/* ---------- Piezas del documento ---------- */
const nombre = (a) => (ctx.doc === 'anon' && st.vista === 'sub' ? AUT[a].anon : AUT[a].real);
function D(k, texto) {            // dato detectado (Anonimizar)
  const d = DATOS[k], id = 'o' + ctx.n++, real = texto || d.real;
  if (ctx.cuenta) ctx.cuenta[k] = (ctx.cuenta[k] || 0) + 1;
  const on = !st.off.has(k) && !st.offUna.has(id);
  if (!on) return `<span class="offm" data-k="${k}" data-o="${id}" title="No se tapa">${esc(real)}</span>`;
  const shown = st.vista === 'real' ? real : etq(k);
  return `<mark class="m t-${d.t}" data-k="${k}" data-o="${id}" title="${esc(real)} → ${esc(etq(k))}">${st.vista === 'real' ? `<span class="tag">${TIPOS[d.t].tag}</span>` : ''}${esc(shown)}</mark>`;
}
function R(k, attrs = '') {       // dato devuelto (Restaurar)
  const d = DATOS[k];
  if (ctx.cuenta) ctx.cuenta.r = (ctx.cuenta.r || 0) + 1;
  return `<span class="r t-${d.t}" ${attrs} title="Era ${esc(etq(k))}"><span class="tag">${TIPOS[d.t].tag}</span>${esc(d.real)}</span>`;
}
const M = () => st.marcas[ctx.doc];
const fecha = { tomas: '4 mar. 2025', lucia: '4 mar. 2025', gpt: '5 mar. 2025' };
function ins(a, html) {
  if (M() === 'orig') return '';
  if (M() === 'sin') return html;
  return `<ins class="rv a-${a}" title="${esc(nombre(a))} · Insertado · ${fecha[a]}">${html}</ins>`;
}
function del(a, html) {
  if (M() === 'sin') return '';
  if (M() === 'orig') return html;
  return `<del class="rv a-${a}" title="${esc(nombre(a))} · Eliminado · ${fecha[a]}">${html}</del>`;
}
function pIns(a, tag, html) {     // párrafo entero insertado
  if (M() === 'orig') return '';
  return `<${tag}>${ins(a, html)}</${tag}>`;
}
function cm(id, html) {           // texto comentado
  if (M() !== 'todas') return html;
  const c = comentarios().find((x) => x.id === id);
  return `<span class="cr a-${c.a}${st.activo[ctx.doc] === id ? ' activo' : ''}" data-c="${id}">${html}</span>`;
}
function spot() {
  if (st.aviso === 'hecho') return R('P1', 'id="spot-1"');
  return `<span class="spot${st.aviso === 'ignorado' ? ' ign' : ''}" id="spot-1" title="Aviso 1">[PERSONA_1]<sup>1</sup></span>`;
}
const V = (k, texto) => (ctx.doc === 'anon' ? D(k, texto) : R(k));

/* ---------- Los dos documentos ---------- */
function documento() {
  const A = ctx.doc === 'anon';
  const fila = (l, k) => `<tr><td><b>${l}</b></td><td>${V(k)}</td></tr>`;
  return `
  <div class="pg-cab"><span class="pg-et">Encabezado</span>Servicios Sociales Comunitarios · Zona Norte</div>
  <h1>Informe social de seguimiento</h1>
  <p class="gris">Servicios Sociales Comunitarios · Fecha del informe: 3 de marzo de 2025</p>
  <h2>Datos de identificación</h2>
  <table class="tg">${fila('Persona titular', 'P1')}${fila('DNI', 'N1')}${fila('Domicilio', 'D1')}${fila('Localidad', 'L1')}${fila('Teléfono', 'T1')}${fila('Correo', 'E1')}${fila('Nº de expediente', 'X1')}</table>
  <h2>Composición familiar</h2>
  <p><b>${V('P1')}</b> (38 años) vive con sus dos hijos, <b>${V('P2')}</b> (9 años) y <b>${V('P3')}</b> (6 años), en un piso de alquiler. El padre de los menores, ${V('P4')}${del('tomas', `, con teléfono ${V('T2')}`)}, vive en otra ciudad y mantiene contacto con ellos cada dos semanas.</p>
  <p>Con ellos vive también su perro, ${V('P5')}, al que los niños están muy unidos.</p>
  <h2>Situación actual</h2>
  <p>${V('P1', 'Rosalía')} trabaja a media jornada en Limpiezas Brillante, una empresa de limpieza del polígono. ${A ? 'Refiere ' : cm('c2', del('gpt', 'Refiere ') + ins('gpt', 'Cuenta que tiene '))}<b>dificultades para pagar el alquiler</b> desde que le redujeron las horas ${del('lucia', 'en enero')}${ins('lucia', 'a principios de enero')}. Los dos menores están escolarizados en el ${V('C1')}; su tutora, ${V('P6')}, informa de buena adaptación. ${A ? `${V('P2')} ha mejorado mucho en lectura este trimestre.` : `<span style="color:#c00000">${V('P2')} ha mejorado mucho en lectura este trimestre, según su tutora.</span>`}</p>
  <p>En la entrevista lo resume así: <i>«Lo que más me preocupa es que los niños no noten nada»</i>.</p>
  <h2>Intervención realizada</h2>
  <ul>
    <li>Ayuda de emergencia para el alquiler, ya tramitada.</li>
    <li>Derivación al programa de refuerzo escolar de Cáritas: ${V('P2')} y ${V('P3')} empezarán ${A ? '' : '<span class="hl-amarillo">la primera semana de</span> '}abril.</li>
    <li>${V('P1', 'Rosalía')} ha pedido en Limpiezas Brillante volver a la jornada completa.</li>
    ${pIns('lucia', 'li', 'Orientación sobre el bono social de electricidad.')}
  </ul>
  <h2>Valoración y propuesta</h2>
  <p>${cm('c0', `La familia cuenta con el apoyo de la abuela materna, ${V('P7')}, que vive en el mismo barrio y recoge a los niños del colegio. Se propone `)}${cm('c1', `<b>seguimiento mensual</b>${ins('tomas', ', con coordinación trimestral con el colegio,')}`)} y revisar la situación económica dentro de tres meses.${A ? '' : cm('c3', ins('gpt', ` ${V('P1')} se muestra muy implicada en el bienestar de sus hijos, lo que es un buen punto de partida.`))}</p>
  ${A ? '' : pIns('gpt', 'p', cm('c4', `<b>Propuesta concreta:</b> entrevista mensual con ${spot()} en el centro y revisión de la situación económica <span class="hl-amarillo"><b>en junio</b></span>.`))}
  <p><b>Trabajadora social: </b>${V('P8')}</p>
  <div class="pg-pie"><span class="pg-et">Pie de página</span>Informe social de seguimiento · Página 1</div>`;
}
function comentarios() {
  const A = ctx.doc === 'anon';
  const l = [
    { id: 'c0', a: 'lucia', f: '17 nov.', t: () => `Confirmar con ${V('P7')} si puede seguir recogiendo a los niños cuando ${V('P1', 'Rosalía')} vuelva a la jornada completa.` },
    { id: 'c1', a: 'tomas', f: '17 nov.', t: () => 'De acuerdo. Lo revisamos en la reunión de coordinación de mayo.' },
  ];
  if (!A) l.push(
    { id: 'c2', a: 'gpt', f: '5 mar.', t: () => 'Cambio «refiere» por una expresión más cercana: es probable que la familia lea el informe y así suena menos a expediente.' },
    { id: 'c3', a: 'gpt', f: '5 mar.', t: () => 'Añado una fortaleza: conviene que la valoración recoja también los recursos de la familia, no solo las dificultades.' },
    { id: 'c4', a: 'gpt', f: '5 mar.', t: () => 'Concreto la propuesta con una fecha para que el seguimiento sea fácil de comprobar en la próxima revisión.' },
  );
  return l;
}

/* ---------- Pintar una hoja (página + margen) ---------- */
function autorHtml(a) {
  const ia = AUT[a].ia;
  return `<span class="av">${ctx.doc === 'anon' && st.vista === 'sub' ? AUT[a].anonIni : AUT[a].ini}</span><span class="bal-aut${ia ? '' : ' dato'}" title="${ia ? '' : ctx.doc === 'anon' ? 'Se cambia por «' + AUT[a].anon + '»' : 'Era «' + AUT[a].anon + '»'}">${esc(nombre(a))}</span>`;
}
function pintar(doc) {
  ctx = { doc, n: 0, cuenta: null };
  const pag = $('#pag-' + doc), mar = $('#mar-' + doc);
  pag.innerHTML = documento();
  const coms = comentarios();
  const autores = doc === 'anon' ? ['tomas', 'lucia'] : ['tomas', 'lucia', 'gpt'];
  const todas = st.marcas[doc] === 'todas';
  let h = `<div class="mar-cab">Cambios y comentarios de:<div class="leyenda">${autores.map((a) => `<span class="ley a-${a}"><span class="pt"></span>${esc(nombre(a))}</span>`).join('')}</div>
    <div class="ocultos" ${todas ? 'hidden' : ''}>${coms.length} comentarios ocultos con «${st.marcas[doc] === 'sin' ? 'Sin marcas' : 'Original'}».</div></div>`;
  if (todas) h += coms.map((c) => `<div class="bal a-${c.a}${st.activo[doc] === c.id ? ' activo' : ''}" data-c="${c.id}"><div class="bal-h">${autorHtml(c.a)}<span class="bal-f">${c.f}</span></div><div class="bal-t">${c.t()}</div></div>`).join('');
  if (doc === 'rest') h += avisoHtml();
  mar.innerHTML = h;
  requestAnimationFrame(() => colocar(doc));
}
function avisoHtml() {
  const real = DATOS.P1.real;
  if (st.aviso === 'hecho') return `<div class="bal aviso done" data-aviso="1"><div class="bal-h"><span class="n">1</span><b>Arreglado</b></div><div class="bal-t">Sustituido «[PERSONA_1]» por <b>${esc(real)}</b>.</div><div class="btns"><button class="btn sec sm" data-av="deshacer">Deshacer</button></div></div>`;
  if (st.aviso === 'ignorado') return `<div class="bal aviso done" data-aviso="1"><div class="bal-h"><span class="n">1</span><b>Se deja así</b></div><div class="bal-t">«[PERSONA_1]» se deja como está. Recuerda cambiarlo a mano.</div><div class="btns"><button class="btn sec sm" data-av="deshacer">Deshacer</button></div></div>`;
  return `<div class="bal aviso" data-aviso="1"><div class="bal-h"><span class="n">1</span><b>Etiqueta deformada</b></div><div class="bal-t">No encuentro <b>${esc(real)}</b> (${esc(etq('P1'))}). La IA parece haberlo escrito como «[PERSONA_1]», sin el código.</div>
    <div class="btns"><button class="btn sm" data-av="fix">Sustituir por ${esc(real)}</button><button class="btn sec sm" data-av="ign">Dejarlo así</button></div></div>`;
}

/* Coloca los globos a la altura de su texto, sin solaparse, y traza las líneas (como «Todas las marcas» de Word) */
function colocar(doc) {
  const hoja = $('#hoja-' + doc); if (!hoja || !hoja.offsetParent) return;
  const pag = $('.pagina', hoja), mar = $('.margen', hoja), svg = $('svg.lineas', hoja);
  const lienzo = hoja.parentElement;
  const estrecho = lienzo.clientWidth < 520 + 14 + 222 + 24;
  hoja.classList.toggle('estrecho', estrecho);
  // Barras de cambio a la izquierda de cada párrafo con cambios
  $$('.barra', pag).forEach((b) => b.remove());
  const pr = pag.getBoundingClientRect();
  const bloques = new Set($$('ins.rv, del.rv', pag).map((x) => x.closest('p, li, td, h1, h2')));
  bloques.forEach((b) => { if (!b) return; const r = b.getBoundingClientRect(); const d = document.createElement('div'); d.className = 'barra'; d.style.top = (r.top - pr.top) + 'px'; d.style.height = r.height + 'px'; pag.appendChild(d); });
  const bals = $$('.bal', mar);
  mar.style.minHeight = '';
  if (estrecho) { bals.forEach((b) => (b.style.top = '')); svg.innerHTML = ''; return; }
  const hr = hoja.getBoundingClientRect(), mr = mar.getBoundingClientRect();
  const items = bals.map((b) => {
    const a = b.dataset.c ? $(`.cr[data-c="${b.dataset.c}"]`, pag) : $('#spot-1', pag);
    const rs = a ? [...a.getClientRects()].filter((r) => r.width > 0) : [];
    return { b, rs, y: rs.length ? rs[0].top - mr.top : Infinity };
  }).sort((x, y) => x.y - y.y);
  let next = $('.mar-cab', mar).offsetHeight + 6, paths = '';
  for (const it of items) {
    const top = Math.max(isFinite(it.y) ? it.y - 6 : next, next);
    it.b.style.top = top + 'px';
    next = top + it.b.offsetHeight + 6;
    if (!it.rs.length) continue;
    const last = it.rs[it.rs.length - 1];
    const sx = last.right - hr.left, sy = last.bottom - hr.top, px = pr.right - hr.left + 6;
    const bx = mr.left - hr.left, by = mr.top - hr.top + top + 11;
    const color = getComputedStyle(it.b).getPropertyValue('--a');
    paths += `<path d="M${sx} ${sy} H${px} L${bx} ${by}" stroke="${color}" class="${it.b.classList.contains('activo') ? 'activo' : ''}"/>`;
  }
  mar.style.minHeight = next + 'px';
  svg.setAttribute('width', hoja.scrollWidth); svg.setAttribute('height', Math.max(hoja.scrollHeight, next));
  svg.innerHTML = paths;
}

/* ---------- Selector de marcas ---------- */
const OPC = [
  ['todas', 'Todas las marcas', 'Lo eliminado tachado, lo añadido subrayado y los comentarios al margen.'],
  ['sin', 'Sin marcas', 'Cómo queda si se aceptan todos los cambios.'],
  ['orig', 'Original', 'Cómo era antes de los cambios.'],
];
function pintarMarcas() {
  $$('.marcas').forEach((m) => {
    const doc = m.dataset.doc, v = st.marcas[doc];
    m.innerHTML = `<button class="marcas-btn" aria-haspopup="menu" aria-expanded="false" title="Cómo se ven los cambios marcados y los comentarios"><span class="lbl">Marcas:</span><span class="swap">${OPC.map(([k, t]) => `<span class="${k === v ? 'on' : ''}">${t}</span>`).join('')}</span><span class="car">▼</span></button>
      <div class="marcas-menu" role="menu" hidden>${OPC.map(([k, t, d]) => `<button role="menuitemradio" aria-checked="${k === v}" data-m="${k}"><span class="ck">✓</span><span class="t">${t}</span><span class="d">${d}</span></button>`).join('')}</div>`;
  });
}
document.addEventListener('click', (e) => {
  const btn = e.target.closest('.marcas-btn');
  $$('.marcas-menu').forEach((x) => { if (!btn || x.previousElementSibling !== btn) { x.hidden = true; x.previousElementSibling.setAttribute('aria-expanded', 'false'); } });
  if (btn) { const mn = btn.nextElementSibling; mn.hidden = !mn.hidden; btn.setAttribute('aria-expanded', String(!mn.hidden)); return; }
  const op = e.target.closest('.marcas-menu [data-m]');
  if (op) { const doc = op.closest('.marcas').dataset.doc; st.marcas[doc] = op.dataset.m; pintarMarcas(); pintar(doc); }
});

/* ---------- Panel de datos (Anonimizar) y tablas ---------- */
const CHEV = '<svg class="i chev" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg>';
function contar() {
  const guarda = { ...ctx };
  ctx = { doc: 'anon', n: 0, cuenta: {} };
  const m = st.marcas.anon; st.marcas.anon = 'todas';
  documento(); comentarios().forEach((c) => c.t());
  st.marcas.anon = m;
  const c = ctx.cuenta; ctx = guarda; return c;
}
function seccion(id, titulo, n, cls, cuerpo) {
  const abierta = !st.plegadas.has(id);
  return `<div class="sec"><button class="sec-h ${cls}" data-sec="${id}" aria-expanded="${abierta}">${CHEV}<span>${titulo}</span><span class="count">${n}</span></button><div class="sec-b" ${abierta ? '' : 'hidden'}>${cuerpo}</div></div>`;
}
function pintarPanel() {
  const c = contar();
  let h = '';
  for (const t of Object.keys(TIPOS)) {
    const ks = Object.keys(DATOS).filter((k) => DATOS[k].t === t);
    h += seccion(t, TIPOS[t].plural, ks.length, 't-' + t, ks.map((k) => {
      const d = DATOS[k], off = st.off.has(k), n = c[k] || 0;
      const meta = [d.var ? `también «${d.var.join('», «')}»` : '', `${n} ${n === 1 ? 'vez' : 'veces'}`, d.donde || ''].filter(Boolean).join(' · ');
      return `<label class="row t-${t}${off ? ' off' : ''}"><input type="checkbox" class="cb" data-ent="${k}" ${off ? '' : 'checked'}><span class="l1"><span class="val">${esc(d.real)}</span><span class="to"><span class="arrow">→</span><span class="sub">${off ? 'no se tapa' : esc(etq(k))}</span></span></span><span class="meta">${meta}</span></label>`;
    }).join(''));
  }
  h += seccion('aut', 'Autores de cambios y comentarios', 2, 't-persona', ['tomas', 'lucia'].map((a) => `<div class="row fija t-persona" title="Siempre se cambian: el Word anonimizado no lleva quién hizo cada cambio"><input type="checkbox" class="cb" checked disabled><span class="l1"><span class="val">${esc(AUT[a].real)}</span><span class="to"><span class="arrow">→</span><span class="sub">${AUT[a].anon}</span></span></span><span class="meta">${AUT[a].meta} · se cambian siempre</span></div>`).join(''));
  h += seccion('siempre', 'Siempre tapar', 0, '', `<form class="always-form" onsubmit="return false"><input placeholder="Añade una palabra (p. ej. el nombre del pueblo)" aria-label="Palabra que tapar siempre"><button class="btn sm" type="submit">Añadir</button><span class="full muted small">Se tapan en todos tus informes, también en los próximos.</span></form>`);
  $('#panel').innerHTML = h;
  $('#pan-sum').textContent = `${Object.keys(DATOS).length} datos distintos`;
  const total = Object.keys(DATOS).reduce((s, k) => s + (c[k] || 0), 0);
  const tapadas = $$('#pag-anon mark.m, #mar-anon mark.m').length;
  $('#stat-anon').textContent = `${total} marcas · ${st.marcas.anon === 'todas' ? tapadas + ' se tapan' : 'vista parcial'}`;
}
function tablaHtml(fold) {
  let h = '';
  for (const t of Object.keys(TIPOS)) {
    const ks = Object.keys(DATOS).filter((k) => DATOS[k].t === t);
    h += seccion(fold + t, TIPOS[t].plural, ks.length, 't-' + t, ks.map((k) => `<div class="tabrow t-${t}"><span class="lab">${esc(etq(k))}</span><span class="muted">→</span><span class="real">${esc(DATOS[k].real)}</span></div>`).join(''));
  }
  h += seccion(fold + 'aut', 'Autores de cambios y comentarios', 2, 't-persona', ['tomas', 'lucia'].map((a) => `<div class="tabrow t-persona"><span class="lab">${AUT[a].anon}</span><span class="muted">→</span><span class="real">${esc(AUT[a].real)}</span></div>`).join(''));
  return h;
}
function pintarTablas() { $('#tabla').innerHTML = tablaHtml('r-'); $('#tabla-hist').innerHTML = tablaHtml('h-'); }
function pintarAvisos() {
  const wc = $('#warn-count');
  if (st.aviso === 'abierto') { wc.className = 'warn-count'; wc.innerHTML = '<svg class="i" viewBox="0 0 24 24"><path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18h.01"/></svg><span>1 aviso</span>'; }
  else { wc.className = 'warn-count ok'; wc.innerHTML = '<svg class="i" viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg><span>Sin avisos</span>'; }
  ctx = { doc: 'rest', n: 0, cuenta: {} };
  const m = st.marcas.rest; st.marcas.rest = 'todas'; documento(); comentarios().forEach((c) => c.t()); st.marcas.rest = m;
  $('#res-stat').textContent = `${ctx.cuenta.r} apariciones devueltas`;
}
function todo() { pintar('anon'); pintar('rest'); pintarPanel(); pintarAvisos(); }

/* ---------- Interacción ---------- */
// Pestañas de la cabecera (y #anonimizar, #restaurar, #historial en la dirección)
const HASH = { anon: '#anonimizar', rest: '#restaurar', hist: '#historial' };
function irA(modo, push = true) {
  st.modo = modo;
  $$('.mode [role=tab]').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.mode === modo)));
  $('#v-anon').hidden = modo !== 'anon'; $('#v-rest').hidden = modo !== 'rest'; $('#v-hist').hidden = modo !== 'hist';
  if (push) history.replaceState(null, '', HASH[modo]);
  cerrarPop();
  if (modo !== 'hist') requestAnimationFrame(() => colocar(modo));
}
$$('.mode [role=tab]').forEach((b) => b.addEventListener('click', () => irA(b.dataset.mode)));

// Datos reales / Cómo quedará
$$('[data-vista]').forEach((b) => b.addEventListener('click', () => {
  st.vista = b.dataset.vista;
  $$('[data-vista]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
  pintar('anon'); pintarPanel();
}));
// Cómo se sustituye (solo el aspecto)
$$('.opt').forEach((o) => o.addEventListener('click', () => $$('.opt').forEach((x) => x.setAttribute('aria-checked', String(x === o)))));

// Comentario activo: globo y texto se marcan a la vez
function activar(doc, id) { st.activo[doc] = st.activo[doc] === id ? null : id; pintar(doc); }
['anon', 'rest'].forEach((doc) => {
  $('#hoja-' + doc).addEventListener('click', (e) => {
    const av = e.target.closest('[data-av]');
    if (av) { st.aviso = av.dataset.av === 'fix' ? 'hecho' : av.dataset.av === 'ign' ? 'ignorado' : 'abierto'; pintar('rest'); pintarAvisos(); return; }
    const m = e.target.closest('mark.m, span.offm');
    if (m) { abrirPop(m); e.stopPropagation(); return; }
    if (e.target.closest('.spot')) { const b = $('#mar-rest .bal.aviso'); b.classList.remove('flash'); void b.offsetWidth; b.classList.add('flash'); return; }
    const c = e.target.closest('[data-c]');
    if (c) activar(doc, c.dataset.c);
  });
});
$('#warn-count').addEventListener('click', () => {
  if (st.aviso !== 'abierto') return;
  if (st.marcas.rest !== 'todas') { st.marcas.rest = 'todas'; pintarMarcas(); pintar('rest'); }
  requestAnimationFrame(() => { const s = $('#spot-1'); s && s.scrollIntoView({ block: 'center', behavior: 'smooth' }); const b = $('#mar-rest .bal.aviso'); b.classList.remove('flash'); void b.offsetWidth; b.classList.add('flash'); });
});

// Menú de una marca
const X_ICO = '<svg class="i" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>';
function abrirPop(m) {
  const k = m.dataset.k, id = m.dataset.o, d = DATOS[k], pop = $('#pop');
  const real = m.title && m.classList.contains('m') ? m.title.split(' → ')[0] : m.textContent;
  pop.innerHTML = m.classList.contains('m')
    ? `<div class="pop-h"><b>${esc(real)}</b> → ${esc(etq(k))}</div><button data-p="una">${X_ICO}Quitar esta marca</button><button data-p="todas"><svg class="i" viewBox="0 0 24 24"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg>Quitar todas iguales</button>`
    : `<div class="pop-h"><b>${esc(real)}</b> no se tapa aquí</div><button data-p="volver"><svg class="i" viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg>Volver a taparlo</button>`;
  pop.hidden = false;
  const r = m.getBoundingClientRect();
  pop.style.left = Math.min(r.left, innerWidth - pop.offsetWidth - 8) + 'px';
  pop.style.top = (r.bottom + pop.offsetHeight + 8 > innerHeight ? r.top - pop.offsetHeight - 4 : r.bottom + 4) + 'px';
  pop.onclick = (e) => {
    const b = e.target.closest('[data-p]'); if (!b) return;
    if (b.dataset.p === 'una') st.offUna.add(id);
    else if (b.dataset.p === 'todas') st.off.add(k);
    else { st.offUna.delete(id); st.off.delete(k); }
    cerrarPop(); pintar('anon'); pintarPanel();
  };
}
function cerrarPop() { $('#pop').hidden = true; }
document.addEventListener('click', (e) => { if (!e.target.closest('#pop')) cerrarPop(); });
$$('.lienzo').forEach((l) => l.addEventListener('scroll', cerrarPop));

// Panel: casillas y secciones plegables
document.addEventListener('change', (e) => {
  const cb = e.target.closest('[data-ent]'); if (!cb) return;
  const k = cb.dataset.ent;
  if (cb.checked) { st.off.delete(k); $$(`[data-k="${k}"]`).forEach((x) => st.offUna.delete(x.dataset.o)); } else st.off.add(k);
  pintar('anon'); pintarPanel();
});
document.addEventListener('click', (e) => {
  const s = e.target.closest('[data-sec]'); if (!s) return;
  const id = s.dataset.sec; st.plegadas.has(id) ? st.plegadas.delete(id) : st.plegadas.add(id);
  s.setAttribute('aria-expanded', String(!st.plegadas.has(id))); s.nextElementSibling.hidden = st.plegadas.has(id);
});

// Copiar / descargar: el botón no cambia de tamaño (textos superpuestos)
$$('[data-swap]').forEach((b) => b.addEventListener('click', () => {
  b.classList.add('hecho'); setTimeout(() => b.classList.remove('hecho'), 1600);
  if (b.dataset.nota) {
    const n = $('#' + b.dataset.nota); n.classList.add('hecha');
    n.innerHTML = `<span>Guardado en <b>Descargas</b>: «${esc(b.dataset.fich)}».${b.dataset.reales ? ' <b>Lleva los datos reales:</b> bórralo cuando ya no te haga falta.' : ''}</span>`;
  }
}));

// Tema: Auto / Claro / Oscuro
function pintarTema() {
  let t = null; try { t = localStorage.getItem('anon-maq-tema'); } catch (e) {}
  const q = new URLSearchParams(location.search).get('tema');
  const v = document.documentElement.getAttribute('data-theme') || (t || 'auto');
  $$('.theme button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.t === (q ? v : (t || 'auto')))));
}
$$('.theme button').forEach((b) => b.addEventListener('click', () => {
  const t = b.dataset.t;
  if (t === 'auto') document.documentElement.removeAttribute('data-theme'); else document.documentElement.setAttribute('data-theme', t);
  try { t === 'auto' ? localStorage.removeItem('anon-maq-tema') : localStorage.setItem('anon-maq-tema', t); } catch (e) {}
  $$('.theme button').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
  colocar('anon'); colocar('rest');
}));

/* ---------- Arranque ---------- */
// Para capturas: ?vista=real y ?marcas=sin|orig
{ const q = new URLSearchParams(location.search);
  if (q.get('vista') === 'real') { st.vista = 'real'; $$('[data-vista]').forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.vista === 'real'))); }
  if (['sin', 'orig'].includes(q.get('marcas'))) st.marcas.anon = st.marcas.rest = q.get('marcas'); }
pintarMarcas(); todo(); pintarTablas(); pintarTema();
const inicial = Object.keys(HASH).find((k) => HASH[k] === location.hash) || 'anon';
irA(inicial, false);
const ro = new ResizeObserver(() => { if (st.modo !== 'hist') colocar(st.modo); });
$$('.lienzo').forEach((l) => ro.observe(l));
if (document.fonts) document.fonts.ready.then(() => { colocar('anon'); colocar('rest'); });
// ?bajar=1 (para capturas): el informe empieza en «Composición familiar», con cambios y comentarios a la vista
if (new URLSearchParams(location.search).get('bajar')) setTimeout(() => {
  ['anon', 'rest'].forEach((doc) => { const h = $$('#pag-' + doc + ' h2')[1], l = $('#hoja-' + doc).parentElement; if (h && l.offsetParent) l.scrollTop = h.getBoundingClientRect().top - l.getBoundingClientRect().top + l.scrollTop - 10; });
}, 300);
