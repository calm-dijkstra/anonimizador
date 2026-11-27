/* Anonimizador: el documento «como en Word» para la vista previa.
 *
 * Pinta la `estructura` que da el servidor (docs/contrato.md, «Estructura para la vista previa»): todo
 * texto es un rango [inicio, fin) sobre el `texto` de la misma respuesta, así que las marcas de la página
 * (datos detectados, restaurados, avisos) se superponen por posición. Cada trozo de texto pintado lleva
 * data-i / data-f (su rango) y cada marca data-ini / data-fin: una selección se pasa de vuelta a
 * posiciones del texto con Documento.seleccion().
 *
 * Sin dependencias. Expone window.Documento = { pintar, hoja, seleccion, ancla, fechaCorta, resumen }.
 */
'use strict';

window.Documento = (() => {
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// px por punto: la página va algo más pequeña que en Word (11 pt → 13,5 px), como en la maqueta
const K = 13.5 / 11;
// Letra en rem (16 px = Normal): sigue al «Tamaño del texto» de Ajustes sin volver a pintar
const rem = (px, d = 3) => `${(px / 16).toFixed(d)}rem`;
const MESES = ['ene.', 'feb.', 'mar.', 'abr.', 'may.', 'jun.', 'jul.', 'ago.', 'sept.', 'oct.', 'nov.', 'dic.'];
const BORRADO = new Set(['borrado', 'movido_desde']);
const INSERTADO = new Set(['insercion', 'movido_a']);
const ALINEA = { centro: 'center', derecha: 'right', justificado: 'justify' };
const N_COLORES = 7;
// Rótulos del final del texto de un Word (documentos.ROTULO_TACHADO y ROTULO_COMENTARIOS)
const ROTULOS = new Set(['(texto tachado con control de cambios)', '(comentarios del documento)']);

function fechaCorta(iso) {
  const d = new Date(iso);
  if (!iso || isNaN(d)) return '';
  return `${d.getDate()} ${MESES[d.getMonth()]}${d.getFullYear() !== new Date().getFullYear() ? ' ' + d.getFullYear() : ''}`;
}
function fuenteCss(f) {
  if (!f) return null;
  const n = String(f).replace(/["';{}<>]/g, '');
  const k = n.toLowerCase();
  const resto = /mono|consolas|courier|code/.test(k) ? 'Consolas, "Courier New", monospace'
    : /cambria/.test(k) ? 'Caladea, Georgia, serif'
      : /calibri/.test(k) ? 'Carlito, "Segoe UI", Arial, sans-serif'
        : /times|georgia|garamond|serif|book|palatino|cambria/.test(k) ? 'Georgia, "Times New Roman", serif'
          : '"Segoe UI", Arial, sans-serif';
  return `'${n}', ${resto}`;
}
const color = (hex) => (/^[0-9A-Fa-f]{6}$/.test(hex || '') ? '#' + hex : null);
const claseAutor = (i) => (i == null || i < 0 ? 'au-x' : 'au-' + (i % N_COLORES));

/* ---------- Cuando no hay estructura: un párrafo por línea (y los rótulos de un Word, aparte) ---------- */
function plana(T) {
  const bloques = [];
  let i = 0, antesVacia = false;
  for (const linea of T.split('\n')) {
    const ini = i, fin = i + linea.length; i = fin + 1;
    const vacia = !linea.trim();
    if (antesVacia && ROTULOS.has(linea)) bloques.push({ tipo: 'parrafo', rotulo: linea, contenido: [] });
    else bloques.push({ tipo: 'parrafo', contenido: fin > ini ? [{ inicio: ini, fin }] : [] });
    antesVacia = vacia;
  }
  return { version: 1, formato: 'txt', largo: T.length, rangos: { vigente: [0, T.length] }, por_defecto: {},
    secciones: [{ tipo: 'cuerpo', bloques }], comentarios: [], autores: [], revisiones: [] };
}

/* ---------- Resumen para los textos de la página («Trae 5 cambios y 2 comentarios de 2 personas») ---------- */
function resumen(E) {
  if (!E) return { cambios: 0, comentarios: 0, personas: 0, porAutor: new Map() };
  const porAutor = new Map();
  const suma = (a, k) => { if (a == null) return; const x = porAutor.get(a) || { cambios: 0, comentarios: 0 }; x[k]++; porAutor.set(a, x); };
  let cambios = 0;
  for (const r of E.revisiones || []) if (!/^marca_/.test(r.tipo)) { cambios++; suma(r.autor, 'cambios'); }
  for (const c of E.comentarios || []) suma(c.autor, 'comentarios');
  return { cambios, comentarios: (E.comentarios || []).length, personas: porAutor.size, porAutor };
}

/* ---------- Pintar ---------- */
// o = { texto, estructura, marcas: 'todas'|'sin'|'orig', piezas: [{inicio, fin, html}], autor(i) -> {nombre, ini, titulo?, dato?} }
function pintar(o) {
  const T = o.texto || '';
  const E = o.estructura || plana(T);
  const ctx = {
    T, E, modo: o.marcas || 'todas', revs: E.revisiones || [], md: E.formato === 'md', plano: E.formato !== 'docx',
    piezas: [...(o.piezas || [])].sort((a, b) => a.inicio - b.inicio || a.fin - b.fin), hechas: new Set(),
    abiertos: [], globo: false, visible: false, cambio: false,
    autor: o.autor || ((i) => { const a = (E.autores || [])[i]; return a ? { nombre: a.nombre, ini: a.iniciales || '' } : { nombre: 'Sin nombre', ini: '?' }; }),
    comAutor: new Map((E.comentarios || []).map((c) => [String(c.id), c.autor])),
  };
  const base = E.por_defecto || {};
  const tam = (base.tamano || 11) * K;
  let html = '';
  for (const s of E.secciones || []) {   // en orden de lectura: encabezados, cuerpo, notas, pies
    const cuerpo = bloques(s.bloques || [], ctx);
    if (s.tipo === 'cuerpo') html += cuerpo;
    else if (s.tipo === 'encabezado' || s.tipo === 'pie') {
      const et = (s.tipo === 'encabezado' ? 'Encabezado' : 'Pie de página') + (s.variante === 'first' ? ' (primera página)' : s.variante === 'even' ? ' (páginas pares)' : '');
      html += `<div class="${s.tipo === 'encabezado' ? 'pg-cab' : 'pg-pie'}"><span class="pg-et">${et}</span>${cuerpo}</div>`;
    } else html += `<div class="pg-notas"><span class="pg-et">${s.tipo === 'notas_final' ? 'Notas al final' : 'Notas al pie'}</span>${cuerpo}</div>`;
  }
  // ancho de la página: el del texto de su Word más los márgenes de la vista previa
  const cuerpo = (E.secciones || []).find((s) => s.tipo === 'cuerpo');
  const pg = cuerpo && cuerpo.pagina;
  let ancho = 640;
  if (pg && pg.ancho) {
    const m = pg.margenes || {};
    const util = (pg.ancho - (m.izquierda ?? 72) - (m.derecha ?? 72)) * K;
    if (util > 200) ancho = Math.round(Math.min(util, 1000) + 112);
  }
  const estilo = [`font-size:${rem(tam, 4)}`, base.fuente ? `font-family:${fuenteCss(base.fuente)}` : '',
    color(base.color) ? `color:${color(base.color)}` : '', base.negrita ? 'font-weight:700' : '', base.cursiva ? 'font-style:italic' : '',
    `--ancho:${rem(ancho)}`].filter(Boolean).join(';');

  // Globos de comentarios (solo con «Todas las marcas»; las respuestas van dentro de su hilo)
  ctx.globo = true; ctx.abiertos = [];
  const coms = E.comentarios || [];
  const ids = new Set(coms.map((c) => String(c.id)));
  const raiz = coms.filter((c) => c.padre == null || !ids.has(String(c.padre)));
  const hijos = (id) => coms.filter((c) => c.padre != null && String(c.padre) === String(id));
  const globos = ctx.modo !== 'todas' ? [] : raiz.map((c) => {
    let h = cabeza(c, ctx) + `<div class="bal-t">${bloques(c.bloques || [], ctx)}</div>`;
    const hilo = []; const sigue = (id) => hijos(id).forEach((x) => { hilo.push(x); sigue(x.id); });
    sigue(c.id);
    h += hilo.map((r) => `<div class="bal-r ${claseAutor(r.autor)}">${cabeza(r, ctx)}<div class="bal-t">${bloques(r.bloques || [], ctx)}</div></div>`).join('');
    return { id: String(c.id), autor: c.autor, html: `<div class="bal ${claseAutor(c.autor)}${c.resuelto ? ' resuelto' : ''}" data-c="${esc(c.id)}">${h}</div>` };
  });
  const r = resumen(E);
  return { html, estilo, ancho, globos, leyenda: [...r.porAutor.keys()].sort((a, b) => a - b), nComentarios: coms.length, nCambios: r.cambios, formato: E.formato,
    clase: E.formato === 'docx' ? 'docx' : 'plano' + (ctx.md ? ' md' : '') };
}

function cabeza(c, ctx) {
  const a = c.autor != null ? ctx.autor(c.autor) : { nombre: 'Sin nombre', ini: '?' };
  const ini = (a.ini || c.iniciales || '?').slice(0, 2);
  return `<div class="bal-h"><span class="av">${esc(ini)}</span><span class="bal-aut${a.dato ? ' dato' : ''}"${a.titulo ? ` title="${esc(a.titulo)}"` : ''}>${esc(a.nombre)}</span>${c.resuelto ? '<span class="bal-res">Resuelto</span>' : ''}<span class="bal-f">${esc(fechaCorta(c.fecha))}</span></div>`;
}

// Párrafos de una misma lista seguidos: sin el espacio de entre párrafos (como el «espaciado
// contextual» de los estilos de lista de Word)
function bloques(bs, ctx) {
  return bs.map((b, k) => {
    if (b.tipo === 'parrafo' && b.lista && b.espaciado) {
      const e = { ...b.espaciado };
      if (bs[k + 1] && bs[k + 1].lista) e.despues = 0;
      if (bs[k - 1] && bs[k - 1].lista) e.antes = 0;
      b = { ...b, espaciado: e };
    }
    return bloque(b, ctx);
  }).join('');
}
function bloque(b, ctx) {
  if (b.tipo === 'parrafo') return parrafo(b, ctx);
  if (b.tipo === 'tabla') return tabla(b, ctx);
  if (b.tipo === 'cuadro') return `<div class="cuadro">${bloques(b.bloques || [], ctx)}</div>`;
  if (b.tipo === 'nota') return `<div class="nota">${bloques(b.bloques || [], ctx)}</div>`;
  return '';
}

const revsDe = (lista, ctx) => (lista || []).map((i) => ctx.revs[i]).filter(Boolean);

function parrafo(b, ctx) {
  if (b.rotulo) return `<p class="rotulo">${esc(b.rotulo)}</p>`;
  const cont = b.contenido || [];
  if (ctx.md && b.regla) return '<hr>';
  if (ctx.md && cont.length && cont.every((x) => x.marca)) return '';   // línea de sintaxis («```»)
  // En un texto (pegado, .txt, .md) los rótulos de lo tachado y los comentarios de un Word: como rótulo
  if (ctx.plano && !ctx.globo && cont.length === 1 && !cont[0].objeto && ROTULOS.has(ctx.T.slice(cont[0].inicio, cont[0].fin))) {
    ctx.visible = true;
    return `<p class="rotulo">${texto(cont[0].inicio, cont[0].fin, ctx)}</p>`;
  }
  const antesVis = ctx.visible, antesCambio = ctx.cambio;
  ctx.visible = false; ctx.cambio = false;
  let inner = cont.map((x) => (x.objeto ? objeto(x, ctx) : trozo(x, ctx))).join('');
  const vis = ctx.visible;
  const rs = revsDe(b.revs, ctx);
  const cambio = ctx.modo === 'todas' && !ctx.globo && (ctx.cambio || rs.some((r) => /^marca_/.test(r.tipo)));
  ctx.visible = antesVis || vis; ctx.cambio = antesCambio || cambio;
  if (!vis) {
    if (ctx.modo === 'orig' && rs.some((r) => r.tipo === 'marca_insertada')) return inner;   // párrafo que no estaba
    if (ctx.modo === 'sin' && rs.some((r) => r.tipo === 'marca_borrada')) return inner;
  }
  let lbl = '';
  if (b.lista) lbl = `<span class="lbl">${esc(b.lista.etiqueta || '')}</span>`;
  const cls = [];
  if (cambio) cls.push('cambio');
  if (!vis) { cls.push('vacio'); inner += '<br>'; }
  if (b.estilo === 'Quote') cls.push('cita');
  if (b.estilo === 'codigo') cls.push('cod-blq');
  if (b.lista) cls.push('li');
  if (b.salto_pagina_antes && !ctx.globo) cls.push('salto-antes');
  const tag = b.titulo && !ctx.globo ? 'h' + Math.min(Math.max(b.titulo, 1), 6) : 'p';
  if (ctx.globo) return `<p${cls.length ? ` class="${cls.join(' ')}"` : ''}>${lbl}${inner}</p>`;
  const s = [];
  if (b.alineacion && ALINEA[b.alineacion]) s.push('text-align:' + ALINEA[b.alineacion]);
  const sg = b.sangria || {};
  let izq = (sg.izquierda || 0) * K, pri = (sg.primera_linea || 0) * K;
  if (b.lista && !b.sangria) { izq = 22 + 20 * (b.lista.nivel || 0); pri = -16; }
  if (izq) s.push(`padding-left:${izq.toFixed(1)}px`);
  if (sg.derecha) s.push(`padding-right:${(sg.derecha * K).toFixed(1)}px`);
  if (pri) s.push(`text-indent:${pri.toFixed(1)}px`);
  if (b.lista && pri < 0) lbl = `<span class="lbl" style="min-width:${(-pri).toFixed(1)}px">${esc(b.lista.etiqueta || '')}</span>`;
  const e = b.espaciado || {};
  if (e.antes != null) s.push(`margin-top:${(e.antes * K).toFixed(1)}px`);
  if (e.despues != null) s.push(`margin-bottom:${(e.despues * K).toFixed(1)}px`);
  if (e.interlineado) s.push(`line-height:${(1.25 * e.interlineado + 0.2).toFixed(2)}`);
  else if (e.interlineado_pt) s.push(e.regla_interlineado === 'exacto' ? `line-height:${rem(e.interlineado_pt * K)}` : `line-height:max(1.45em,${rem(e.interlineado_pt * K)})`);
  if (color(b.fondo)) s.push(`background:${color(b.fondo)}`);
  return `<${tag}${cls.length ? ` class="${cls.join(' ')}"` : ''}${s.length ? ` style="${s.join(';')}"` : ''}>${lbl}${inner}</${tag}>`;
}

function estiloRun(f, ctx) {
  const s = [];
  if ('negrita' in f) s.push(f.negrita ? 'font-weight:700' : 'font-weight:400');
  if ('cursiva' in f) s.push(f.cursiva ? 'font-style:italic' : 'font-style:normal');
  const deco = [];
  if (f.subrayado) deco.push('underline');
  if (f.tachado || f.doble_tachado) deco.push('line-through');
  if (deco.length) s.push(`text-decoration:${deco.join(' ')}${f.subrayado === 'double' || f.doble_tachado ? ' double' : ''}`);
  if (f.versalitas) s.push('font-variant:small-caps');
  if (f.mayusculas) s.push('text-transform:uppercase');
  if (f.posicion === 'superindice') s.push('vertical-align:super;font-size:.7em');
  else if (f.posicion === 'subindice') s.push('vertical-align:sub;font-size:.7em');
  if (!ctx.globo) {
    if (f.tamano && !f.posicion) s.push(`font-size:${rem(f.tamano * K, 4)}`);
    if (f.fuente) s.push(`font-family:${fuenteCss(f.fuente)}`);
    if ('color' in f) s.push(`color:${color(f.color) || 'inherit'}`);
    const fondo = color(f.resaltado) || color(f.fondo);
    if (fondo) s.push(`background:${fondo}`);
  }
  return s.join(';');
}

// Trozo de texto [inicio, fin) con las marcas que caen dentro. Una marca que empieza en otro trozo
// ya pintado no se repite; si su principio no se ha pintado (texto oculto), se pinta aquí.
function primera(ps, a) {
  let lo = 0, hi = ps.length;
  while (lo < hi) { const m = (lo + hi) >> 1; if (ps[m].fin <= a) lo = m + 1; else hi = m; }
  return lo;
}
function texto(a, b, ctx) {
  const ps = ctx.piezas;
  let out = '', pos = a;
  for (let k = primera(ps, a); k < ps.length && ps[k].inicio < b; k++) {
    const p = ps[k];
    if (p.fin <= pos) continue;
    if (p.inicio > pos) out += seg(pos, p.inicio, ctx);
    if (!ctx.hechas.has(p)) { out += p.html; ctx.hechas.add(p); }
    pos = Math.min(Math.max(pos, p.fin), b);
  }
  if (pos < b) out += seg(pos, b, ctx);
  return out;
}
const seg = (a, b, ctx) => `<span data-i="${a}" data-f="${b}">${esc(ctx.T.slice(a, b))}</span>`;

function trozo(t, ctx) {
  if (t.marca && ctx.md) return '';   // sintaxis de markdown (#, **, |…): no se pinta
  if (!(t.fin > t.inicio)) return '';
  const rs = revsDe(t.revs, ctx);
  const del = !!t.tachado || rs.some((r) => BORRADO.has(r.tipo));
  const ins = rs.some((r) => INSERTADO.has(r.tipo));
  if (ctx.modo === 'sin' && del) return '';
  if (ctx.modo === 'orig' && ins) return '';
  const f = t.formato || {};
  if (f.oculto) return '';
  ctx.visible = true;
  let h = texto(t.inicio, t.fin, ctx);
  const st = estiloRun(f, ctx);
  if (st) h = `<span style="${st}">${h}</span>`;
  if (t.marca) h = `<span class="md-marca">${h}</span>`;
  if (ctx.modo === 'todas' && (del || ins)) {
    const r = rs.find((x) => (del ? BORRADO : INSERTADO).has(x.tipo)) || rs[0];
    const quien = r && r.autor != null ? ctx.autor(r.autor).nombre : '';
    const tit = [quien, del ? 'Eliminado' : 'Insertado', r ? fechaCorta(r.fecha) : ''].filter(Boolean).join(' · ');
    const etq = del ? 'del' : 'ins';
    h = `<${etq} class="rv ${claseAutor(r ? r.autor : null)}" title="${esc(tit)}">${h}</${etq}>`;
    ctx.cambio = true;
  }
  if (ctx.modo === 'todas' && !ctx.globo && ctx.abiertos.length) {
    const c = ctx.abiertos[ctx.abiertos.length - 1];
    h = `<span class="cr ${claseAutor(ctx.comAutor.get(c))}" data-cs="${esc(ctx.abiertos.join(' '))}">${h}</span>`;
  }
  if (t.salto_pagina) h += '<span class="salto" title="Salto de página"></span>';
  return h;
}

function objeto(o, ctx) {
  const rs = revsDe(o.revs, ctx);
  if (ctx.modo === 'sin' && rs.some((r) => BORRADO.has(r.tipo))) return '';
  if (ctx.modo === 'orig' && rs.some((r) => INSERTADO.has(r.tipo))) return '';
  const id = esc(o.id);
  switch (o.objeto) {
    case 'comentario_inicio':
      if (ctx.globo) return '';
      ctx.abiertos.push(String(o.id));
      return ctx.modo === 'todas' ? `<span class="cref" data-cref="${id}"></span>` : '';
    case 'comentario_fin':
      if (!ctx.globo) ctx.abiertos = ctx.abiertos.filter((x) => x !== String(o.id));
      return '';
    case 'comentario':
      return ctx.modo === 'todas' && !ctx.globo ? `<span class="cref" data-cref="${id}"></span>` : '';
    case 'nota_pie': case 'nota_final':
      return `<sup class="nref">${esc(o.numero ?? '')}</sup>`;
    case 'marca_nota':
      return o.numero != null ? `<sup class="nref">${esc(o.numero)}</sup> ` : '';
    case 'imagen': {
      ctx.visible = true;
      const w = o.ancho ? Math.min(o.ancho * K, 420) : 120, hgt = o.alto && o.ancho ? w * o.alto / o.ancho : 70;
      return `<span class="obj img" style="width:${w.toFixed(0)}px;height:${Math.min(hgt, 320).toFixed(0)}px" title="Imagen (no se enseña: no lleva texto)">Imagen</span>`;
    }
    case 'dibujo': ctx.visible = true; return '<span class="obj">Dibujo</span>';
    case 'formula': ctx.visible = true; return '<span class="obj">Fórmula</span>';
    case 'simbolo': {
      ctx.visible = true;
      const n = parseInt(o.codigo || '', 16);
      const c = !isNaN(n) && n > 31 && n < 0xF000 ? String.fromCodePoint(n) : '•';
      return `<span>${esc(c)}</span>`;
    }
    default: return '';
  }
}

function tabla(b, ctx) {
  const filas = b.filas || [];
  const cuerpo = [];
  const origen = new Map();   // columna -> celda que empieza una unión vertical
  for (const f of filas) {
    if (f.separador) continue;
    const rs = revsDe(f.revs, ctx);
    if (ctx.modo === 'sin' && rs.some((r) => r.tipo === 'fila_borrada')) continue;
    if (ctx.modo === 'orig' && rs.some((r) => r.tipo === 'fila_insertada')) continue;
    const antesCambio = ctx.cambio; ctx.cambio = false;
    const celdas = [];
    for (const c of f.celdas || []) {
      const antesVis = ctx.visible; ctx.visible = false;
      const h = bloques(c.bloques || [], ctx);
      const vis = ctx.visible; ctx.visible = antesVis || vis;
      if (c.continua) { const o = origen.get(c.columna); if (o && vis) o.html += h; continue; }
      const celda = { c, html: h };
      if (c.rowspan > 1) origen.set(c.columna, celda);
      celdas.push(celda);
    }
    const cambio = ctx.modo === 'todas' && (ctx.cambio || rs.some((r) => r.tipo !== 'formato'));
    ctx.cambio = antesCambio || cambio;
    cuerpo.push({ celdas, cambio, enc: f.encabezado });
  }
  const cols = (b.columnas || []).filter((x) => x > 0);
  const total = cols.reduce((s, x) => s + x, 0);
  const colgroup = total ? '<colgroup>' + cols.map((w) => `<col style="width:${(w / total * 100).toFixed(2)}%">`).join('') + '</colgroup>' : '';
  return `<table class="tg${b.bordes ? ' bordes' : ''}">${colgroup}<tbody>${cuerpo.map((r) => `<tr${r.cambio ? ' class="cambio"' : ''}>${r.celdas.map(({ c, html }) => {
    const at = (c.colspan > 1 ? ` colspan="${c.colspan}"` : '') + (c.rowspan > 1 ? ` rowspan="${c.rowspan}"` : '') + (color(c.fondo) ? ` style="background:${color(c.fondo)}"` : '');
    return `<td${at}>${html}</td>`;
  }).join('')}</tr>`).join('')}</tbody></table>`;
}

/* ---------- Selección → posiciones en el texto ---------- */
// {inicio, fin} de lo seleccionado dentro de `raiz`, o null. Los trozos llevan data-i/data-f y las
// marcas data-ini/data-fin; una punta dentro de una marca cuenta la marca entera.
function puntoDe(nodo, off, raiz, esFin) {
  const el = nodo.nodeType === 3 ? nodo.parentElement : nodo;
  const marca = el && el.closest('[data-ini]');
  if (marca && raiz.contains(marca)) return esFin ? +marca.dataset.fin : +marca.dataset.ini;
  if (nodo.nodeType === 3 && el && el.hasAttribute('data-i')) return +el.dataset.i + Math.min(off, nodo.data.length);
  // punta entre elementos: el primer trozo que empieza después (inicio) o el último que acaba antes (fin)
  const todos = [...raiz.querySelectorAll('[data-i],[data-ini]')];
  const r = document.createRange();
  try { r.setStart(nodo, off); } catch (e) { return null; }
  if (!esFin) {
    for (const x of todos) if (r.comparePoint(x, 0) >= 0) return +(x.dataset.i ?? x.dataset.ini);
    return null;
  }
  for (let k = todos.length - 1; k >= 0; k--) { const x = todos[k]; if (r.comparePoint(x, x.childNodes.length) <= 0) return +(x.dataset.f ?? x.dataset.fin); }
  return null;
}
function seleccion(raiz) {
  const sel = getSelection();
  if (!sel || sel.isCollapsed || !sel.rangeCount) return null;
  const rg = sel.getRangeAt(0);
  if (!raiz.contains(rg.startContainer) || !raiz.contains(rg.endContainer)) return null;
  const a = puntoDe(rg.startContainer, rg.startOffset, raiz, false);
  const b = puntoDe(rg.endContainer, rg.endOffset, raiz, true);
  if (a == null || b == null || b <= a) return null;
  return { inicio: a, fin: b };
}
// Elemento de la página que empieza en `pos` (una marca) o que lo contiene (un trozo)
function ancla(raiz, pos) {
  return raiz.querySelector(`[data-ini="${pos}"]`)
    || [...raiz.querySelectorAll('[data-i]')].find((e) => +e.dataset.i <= pos && pos < +e.dataset.f)
    || [...raiz.querySelectorAll('[data-ini]')].find((e) => +e.dataset.ini <= pos && pos < +e.dataset.fin) || null;
}

/* ---------- La hoja: página, margen de globos y líneas ---------- */
// el: .hoja con .pagina, .margen y svg.lineas dentro. Los globos se colocan a la altura de su texto,
// sin solaparse; la línea que los une solo se pinta para el globo elegido o el que tiene el ratón.
function hoja(el) {
  const pag = el.querySelector('.pagina'), mar = el.querySelector('.margen'), svg = el.querySelector('svg.lineas');
  const H = { el, pag, mar, activo: null, encima: null, globos: [] };
  const anclas = (id) => [...pag.querySelectorAll(`[data-cs~="${CSS.escape(id)}"]`)];
  const anclaDe = (g) => {
    if (g.ancla) return g.ancla();
    const xs = anclas(g.id);
    if (xs.length) return xs;
    const r = pag.querySelector(`[data-cref="${CSS.escape(g.id)}"]`);
    return r ? [r] : [];
  };
  const rects = (x) => (Array.isArray(x) ? x : x ? [x] : []).flatMap((e) => [...e.getClientRects()]).filter((r) => r.width > 0 || r.height > 0);

  H.pintar = ({ html, estilo, clase = '', cabecera = '', globos = [] }) => {
    pag.innerHTML = html;
    pag.className = 'pagina' + (clase ? ' ' + clase : '');
    pag.setAttribute('style', estilo || '');
    H.globos = globos;
    const conMargen = !!(cabecera || globos.length);
    mar.hidden = !conMargen;
    el.classList.toggle('sin-margen', !conMargen);
    mar.innerHTML = cabecera + globos.map((g) => g.html).join('');
    if (H.activo && !globos.some((g) => g.id === H.activo)) H.activo = null;
    H.marcar();
    requestAnimationFrame(H.colocar);
  };
  H.marcar = () => {
    const vivo = H.encima || H.activo;
    el.querySelectorAll('.cr.activo, .bal.activo').forEach((x) => x.classList.remove('activo'));
    for (const id of [H.activo, H.encima]) {
      if (!id) continue;
      anclas(id).forEach((x) => x.classList.add('activo'));
      const b = mar.querySelector(`.bal[data-c="${CSS.escape(id)}"]`); if (b) b.classList.add('activo');
    }
    H.lineas(vivo);
  };
  H.colocar = () => {
    if (!el.offsetParent) return;
    const lienzo = el.parentElement;
    const conMargen = !mar.hidden;
    const anchoPag = parseFloat(getComputedStyle(pag).getPropertyValue('--ancho')) * parseFloat(getComputedStyle(document.documentElement).fontSize) || 640;
    // Los globos van al lado mientras la página quepa con al menos 460 px; si no, debajo
    const estrecho = conMargen && lienzo.clientWidth < Math.min(anchoPag, 460) + 14 + 222 + 24;
    el.classList.toggle('estrecho', estrecho);
    pag.classList.toggle('compacta', !estrecho && pag.offsetWidth < 600);
    // Barras de cambio en el margen izquierdo de cada párrafo o fila con cambios
    pag.querySelectorAll(':scope > .barra').forEach((b) => b.remove());
    const pr = pag.getBoundingClientRect();
    const frag = document.createDocumentFragment();
    pag.querySelectorAll('.cambio').forEach((b) => {
      const r = b.getBoundingClientRect(); if (!r.height) return;
      const d = document.createElement('div'); d.className = 'barra';
      d.style.top = (r.top - pr.top) + 'px'; d.style.height = r.height + 'px';
      frag.appendChild(d);
    });
    pag.appendChild(frag);
    const bals = [...mar.querySelectorAll(':scope > .bal')];
    mar.style.minHeight = '';
    if (!conMargen || estrecho) { bals.forEach((b) => { b.style.top = ''; }); svg.innerHTML = ''; return; }
    const mr = mar.getBoundingClientRect();
    const porId = new Map(H.globos.map((g) => [g.id, g]));
    const items = bals.map((b, k) => {
      const g = porId.get(b.dataset.c || b.dataset.g);
      const rs = g ? rects(anclaDe(g)) : [];
      return { b, k, y: rs.length ? rs[0].top - mr.top : Infinity };
    }).sort((x, y) => x.y - y.y || x.k - y.k);
    const cab = mar.querySelector('.mar-cab');
    let next = cab ? cab.offsetHeight + 6 : 0;
    for (const it of items) {
      const top = Math.max(isFinite(it.y) ? it.y - 6 : next, next);
      it.b.style.top = top + 'px';
      next = top + it.b.offsetHeight + 6;
    }
    mar.style.minHeight = next + 'px';
    H.lineas(H.encima || H.activo);
  };
  H.lineas = (id) => {
    if (!id || mar.hidden || el.classList.contains('estrecho')) { svg.innerHTML = ''; return; }
    const g = H.globos.find((x) => x.id === id);
    const b = mar.querySelector(`.bal[data-c="${CSS.escape(id)}"], .bal[data-g="${CSS.escape(id)}"]`);
    const rs = g ? rects(anclaDe(g)) : [];
    if (!b || !rs.length) { svg.innerHTML = ''; return; }
    const hr = el.getBoundingClientRect(), pr = pag.getBoundingClientRect(), br = b.getBoundingClientRect();
    const last = rs[rs.length - 1];
    const sx = last.right - hr.left, sy = last.bottom - hr.top, px = pr.right - hr.left + 6;
    const bx = br.left - hr.left, by = br.top - hr.top + 11;
    svg.setAttribute('width', el.scrollWidth); svg.setAttribute('height', Math.max(el.scrollHeight, by + 20));
    svg.innerHTML = `<path d="M${sx.toFixed(1)} ${sy.toFixed(1)} H${px.toFixed(1)} L${bx.toFixed(1)} ${by.toFixed(1)}" style="stroke:${getComputedStyle(b).getPropertyValue('--a').trim() || '#888'}"/>`;
  };
  H.flash = (sel) => {
    const b = typeof sel === 'string' ? mar.querySelector(sel) : sel; if (!b) return;
    b.classList.remove('flash'); void b.offsetWidth; b.classList.add('flash');
  };
  const idDe = (t) => {
    const b = t.closest('.bal[data-c]'); if (b && mar.contains(b)) return b.dataset.c;
    const g = t.closest('.bal[data-g]'); if (g && mar.contains(g)) return g.dataset.g;
    const c = t.closest('.cr[data-cs]'); if (c && pag.contains(c)) { const l = c.dataset.cs.split(' '); return l[l.length - 1]; }
    return null;
  };
  el.addEventListener('mouseover', (e) => { const id = idDe(e.target); if (id !== H.encima) { H.encima = id; H.marcar(); } });
  el.addEventListener('mouseleave', () => { if (H.encima) { H.encima = null; H.marcar(); } });
  el.addEventListener('click', (e) => {
    if (e.target.closest('mark.m, span.offm, button, a, input, .spot')) return;
    const s = getSelection(); if (s && !s.isCollapsed) return;
    const id = idDe(e.target); if (!id || !H.globos.some((g) => g.id === id && !g.ancla)) return;
    H.activo = H.activo === id ? null : id; H.marcar();
  });
  if (window.ResizeObserver) new ResizeObserver(() => H.colocar()).observe(el.parentElement);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => H.colocar());
  return H;
}

return { pintar, hoja, seleccion, ancla, fechaCorta, resumen, claseAutor, plana };
})();
