/* Maqueta «Tablas» (CSV). Sin servidor: las primeras filas de dos CSV de ejemplo van escritas aquí, todo inventado.
   Las sustituciones se calculan aquí mismo; el mismo valor da siempre el mismo sustituto. */
'use strict';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

/* ---------- Tipos de columna: nombre, color y reglas (la primera, la de por defecto) ---------- */
const TIPOS = {
  patron: { n: 'Código con patrón', t: 't-expediente', pref: 'CODIGO' },
  ident: { n: 'Identificador (UUID, correlativo)', t: 't-expediente', pref: 'ID' },
  persona: { n: 'Persona', t: 't-persona', pref: 'PERSONA' },
  org: { n: 'Organización (cliente/proveedor)', t: 't-centro', pref: 'ORGANIZACION' },
  nif: { n: 'NIF/CIF/NIE', t: 't-dni', pref: 'NIF' },
  iban: { n: 'IBAN', t: 't-iban', pref: 'IBAN' },
  correo: { n: 'Correo', t: 't-correo', pref: 'CORREO' },
  telefono: { n: 'Teléfono', t: 't-telefono', pref: 'TELEFONO' },
  direccion: { n: 'Dirección / Código postal / Ciudad', t: 't-direccion', pref: 'DIRECCION' },
  fecha: { n: 'Fecha', t: 't-fnac', pref: 'FECHA' },
  importe: { n: 'Importe (moneda)', t: 't-nss', pref: 'IMPORTE' },
  porcentaje: { n: 'Porcentaje', t: 't-otro', pref: 'PORCENTAJE' },
  cifra: { n: 'Cifra (horas, cantidades)', t: 't-iban', pref: 'CIFRA' },
  categoria: { n: 'Categoría', t: 't-otro', pref: 'VALOR' },
  sino: { n: 'Sí/No', t: 't-otro', pref: 'VALOR' },
  mixto: { n: 'Texto mixto', t: 't-centro', pref: 'DESCRIPCION' },
  opdesc: { n: 'Código + descripción', t: 't-localidad', pref: 'OPERACION' },
  libre: { n: 'Texto libre', t: 't-otro', pref: 'TEXTO' },
};
const CORTO = { var: 'parte variable', renum: 'renumerado', ent: 'entero', tal: 'tal cual', buscar: 'datos dentro', etq: 'etiqueta', inv: 'inventado', ini: 'iniciales', coh: 'inventado', dom: 'solo dominio', factor: '× factor', rangos: 'rangos', tapar: 'tapada', desp: 'desplazada', mes: 'mes y año', anio: 'solo año', funcion: 'f(x)', aleatorio: 'aleatorio', mano: 'a mano' };

const NOMBRES = ['Carmen Ortega', 'Hugo Prieto', 'Elena Sáez', 'Marcos Vidal', 'Nuria Campos', 'Raúl Mena', 'Sara Llorente', 'Iván Rojas'];
const CORREOS_SUELTOS = ['ana.mora', 'luis.pena', 'irene.sola', 'david.lago', 'eva.rubio', 'oscar.vega'];
const ORGS = ['Empresa Alfa', 'Empresa Beta', 'Empresa Gamma', 'Empresa Kappa', 'Empresa Sigma', 'Empresa Omega'];
const FACTOR = 1.37, DIAS = 23, CODIGO = 'K4T';

/* ---------- Ejemplo 1: horas por operación (fila 1 = filas[0]) ---------- */
const D1 = '(12+6) x8 Tranvía Lumen', D2 = '10+4 x6 Metro Valdoria', D3 = 'x4 Regional Norvia';
/* ---------- Ejemplo 2: pedidos a proveedores ---------- */
function cif(letra, siete) {      // dígito de control de un CIF (letra A/B: control numérico)
  let a = 0, b = 0;
  [...siete].forEach((ch, i) => { const d = +ch; if (i % 2) a += d; else { const x = d * 2; b += x > 9 ? x - 9 : x; } });
  return letra + siete + ((10 - ((a + b) % 10)) % 10);
}
const P = {
  ib: ['Talleres Ibarra S.L.', cif('B', '0012937'), 'Marta Gil', 'marta.gil@talleres-ibarra.example.com'],
  de: ['Suministros Delta S.A.', cif('A', '0076145'), 'Jon Arana', 'jon.arana@suministros-delta.example.com'],
  or: ['Fundiciones Oria S.L.', cif('B', '0051902'), 'Lucía Ferrer', 'lucia.ferrer@fundiciones-oria.example.com'],
  zu: ['Electro Zubia S.A.', cif('A', '0029381'), 'Pablo Ruiz', 'pablo.ruiz@electro-zubia.example.com'],
};
const ped = (n, f, p, imp, iva, pag, com) => ['PED-2025-000' + n, f, ...P[p], imp, iva, pag, com];

const EJEMPLOS = {
  horas: {
    fich: 'horas por operación.csv', total: '200.000', meta: ['200.000 filas', '8 columnas', 'separador «;»', 'Windows-1252'],
    cab: 2, sel: 2, respeta: ['Totales'],
    cabNotas: { 1: '<span class="ojo">Ojo: la fila 2 parece la cabecera de verdad (todo texto, nombres de columna).</span>',
      2: '<span class="auto">Detectada sola.</span> La fila 1 parece un título: solo tiene 2 celdas llenas.',
      3: 'Las filas 1 y 2 no se usarán. La fila 3 ya trae datos.' },
    filas: [
      ['', '', '', '', '', '', 'Indicadores', 'Total ALL'],
      ['Coche', 'Unidad de Modelo', 'Project code', '', 'Área funcional de nivel 4', 'CeCo', 'Operación descriptiva', 'Total ALL'],
      ['A', '1', 'PR-4417', D1, 'Acabado', 'CC40210.00', '0412-C1 - PINTURA CAJAS', '5.50'],
      ['A', '1', 'PR-4417', D1, 'Acabado', 'CC40210.00', '0415-C2 - LIJADO TECHOS', '3.25'],
      ['A', '1', 'PR-4417', D1, 'Acabado', 'Totales', 'Totales', '8.75'],
      ['A', '1', 'PR-4417', D1, 'Montaje', 'CC40188.01', '2071-KITTING CAJAS - KIT GRAL 1', '15.10'],
      ['A', '1', 'PR-4417', D1, 'Montaje', 'CC40188.01', '2074-MONTAJE BOGIES - LADO A', '12.40'],
      ['A', '1', 'PR-4417', D1, 'Montaje', 'Totales', 'Totales', '27.50'],
      ['A', '1', 'PR-4417', D1, 'Totales', 'Totales', 'Totales', '36.25'],
      ['A', '2', 'PR-3820', D2, 'Estructura', 'CC40312.02', '1108-SOLDADURA BASTIDOR', '22.80'],
      ['A', '2', 'PR-3820', D2, 'Estructura', 'CC40312.02', '1112-C3 - REPASO CORDONES', '0.42'],
      ['A', '2', 'PR-3820', D2, 'Estructura', 'Totales', 'Totales', '23.22'],
      ['B', '1', 'PR-5096', D3, 'Acabado', 'CC40210.00', '0412-C1 - PINTURA CAJAS', '6.75'],
      ['B', '1', 'PR-5096', D3, 'Montaje', 'CC40188.01', '2071-KITTING CAJAS - KIT GRAL 1', '9.30'],
      ['B', '1', 'PR-5096', D3, 'Montaje', 'CC40195.00', '2080-CABLEADO PUPITRE', '4.60'],
      ['B', '1', 'PR-5096', D3, 'Totales', 'Totales', 'Totales', '20.65'],
    ],
    cols: [
      { k: 'A', tipo: 'categoria', razon: '2 valores, siempre letras', dist: '2 valores distintos', pref: 'COCHE', nd: 2, valores: [['A', '120.400'], ['B', '79.600']], sug: ['Coche 1', 'Coche 2'] },
      { k: 'B', tipo: 'categoria', razon: '3 valores, del 1 al 3', dist: '3 valores distintos', pref: 'UNIDAD', nd: 3, valores: [['1', '98.000'], ['2', '61.000'], ['3', '41.000']] },
      { k: 'C', tipo: 'patron', razon: '98 % encaja en PR-####', dist: '64 valores distintos', pref: 'PROYECTO',
        segs: [{ d: 'PR', re: '[A-Z]{2}', f: 1 }, { d: '-', re: '-', sep: 1 }, { d: '####', re: '\\d{4}' }],
        noEnc: [['PR-44A7', 'no encaja: se tapa entero'], ['(vacío)', 'en 3 filas: se queda vacío']] },
      { k: 'D', tipo: 'mixto', razon: 'cantidades + nombres propios', dist: '58 valores distintos' },
      { k: 'E', tipo: 'categoria', razon: '4 valores repetidos', dist: '4 valores distintos', pref: 'AREA', nd: 4,
        valores: [['Acabado', '61.210'], ['Estructura', '48.760'], ['Montaje', '74.410'], ['Totales', '15.620']] },
      { k: 'F', tipo: 'patron', razon: '99 % encaja en CC#####.##', dist: '212 valores distintos', pref: 'CECO',
        segs: [{ d: 'CC', re: '[A-Z]{2}', f: 1 }, { d: '#####', re: '\\d{5}' }, { d: '.', re: '\\.', sep: 1 }, { d: '##', re: '\\d{2}' }],
        noEnc: [['CC4021', 'no encaja: se tapa entero']] },
      { k: 'G', tipo: 'opdesc', razon: '97 % empieza por un código ####', dist: '1.340 valores distintos', prefCod: 'OP',
        segs: [{ d: '####', re: '\\d{4}' }, { d: '-C#', re: '-[A-Z]\\d', f: 1, opc: 1 }],
        noEnc: [['REPASO GENERAL', 'sin código: se tapa como descripción'], ['(vacío)', 'en 12 filas: se queda vacío']] },
      { k: 'H', tipo: 'cifra', razon: 'decimales con punto', dist: 'de 0.05 a 412.30', fmt: { dec: 2, dp: '.', miles: '', suf: '' }, rango: [0.05, 412.3], noEnc: [['5,50', 'coma decimal: se lee como 5.50']] },
    ],
    enlaces: [{ a: 2, b: 3, txt: 'cada código tiene siempre la misma descripción' }],
    hallados: { 3: [{ v: 'Lumen', t: 'org' }, { v: 'Valdoria', t: 'org' }, { v: 'Norvia', t: 'org' }] },
  },
  pedidos: {
    fich: 'pedidos a proveedores.csv', total: '12.430', meta: ['12.430 filas', '10 columnas', 'separador «;»', 'UTF-8'],
    cab: 1, sel: 4, respeta: [],
    cabNotas: { 1: '<span class="auto">Detectada sola.</span> Una sola fila de cabecera; la 2 ya trae datos.',
      2: '<span class="ojo">Ojo: la fila 1 parece la cabecera de verdad (todo texto, nombres de columna).</span>',
      3: 'Las filas 1 y 2 no se usarán.' },
    filas: [
      ['Nº pedido', 'Fecha', 'Proveedor', 'CIF', 'Responsable', 'Correo', 'Importe', 'IVA', 'Pagado', 'Comentario'],
      ped(123, '03/02/2025', 'ib', '1.234,56 €', '21 %', 'Sí', 'Llamar a Marta Gil antes del 15, 762 34 56 78'),
      ped(124, '45691', 'de', '845,00 €', '21 %', 'No', 'Entrega parcial, falta un palé'),
      ped(125, '05/02/2025', 'or', '12.480,00 €', '21 %', 'Sí', ''),
      ped(126, '07/02/2025', 'ib', '310,25 €', '10 %', 'Sí', 'Factura duplicada, avisar a Jon Arana'),
      ped(127, '10/02/2025', 'zu', '2.105,90 €', '21 %', 'No', 'Contacto nuevo: 755 98 12 40'),
      ped(128, '45702', 'de', '96,80 €', '21 %', 'Sí', 'Urgente: confirmar con almacén'),
      ped(129, '17/02/2025', 'or', '4.020,00 €', '21 %', 'No', 'Pagar con la remesa del día 20'),
      ped(130, '18/02/2025', 'ib', '1.150,00 €', '21 %', 'No', ''),
      ped(131, '20/02/2025', 'zu', '588,40 €', '4 %', 'Sí', 'Lucía Ferrer pide adelantar la entrega'),
      ped(132, '21/02/2025', 'de', '7.300,00 €', '21 %', 'Sí', ''),
      ped(133, '24/02/2025', 'or', '230,00 €', '21 %', 'No', 'Devolver 2 piezas, ver con Pablo Ruiz'),
      ped(134, '25/02/2025', 'ib', '3.640,75 €', '21 %', 'No', ''),
    ],
    cols: [
      { k: 'A', tipo: 'ident', razon: 'correlativo · 99,9 % encaja en PED-2025-######', dist: '12.430 valores distintos (uno por fila)', pref: 'PEDIDO',
        noEnc: [['PED-25-0123', 'formato corto: se renumera igual']] },
      { k: 'B', tipo: 'fecha', razon: '99 % dd/mm/aaaa', dist: '236 valores distintos',
        noEnc: [['45691', 'número de Excel: se lee como fecha (03/02/2025)'], ['45702', 'número de Excel: se lee como fecha (14/02/2025)']] },
      { k: 'C', tipo: 'org', razon: 'cabecera «Proveedor» + S.L. / S.A.', dist: '87 valores distintos', pref: 'PROVEEDOR' },
      { k: 'D', tipo: 'nif', razon: '99 % CIF con control válido', dist: '87 valores distintos', pref: 'CIF',
        noEnc: [['B0012937', 'le falta el dígito de control: se tapa entero']] },
      { k: 'E', tipo: 'persona', razon: 'cabecera «Responsable» + nombres conocidos', dist: '112 valores distintos' },
      { k: 'F', tipo: 'correo', razon: '100 % nombre@dominio', dist: '115 valores distintos' },
      { k: 'G', tipo: 'importe', razon: 'coma decimal y €', dist: 'de 12,00 € a 48.900,00 €', fmt: { dec: 2, dp: ',', miles: '.', suf: ' €' }, rango: [12, 48900] },
      { k: 'H', tipo: 'porcentaje', razon: '3 valores: 4 %, 10 %, 21 %', dist: '3 valores distintos', nd: 3, fmt: { dec: 0, dp: ',', miles: '', suf: ' %' }, rango: [4, 21],
        valores: [['21 %', '10.880'], ['10 %', '1.210'], ['4 %', '340']], sug: ['Tipo 1', 'Tipo 2', 'Tipo 3'] },
      { k: 'I', tipo: 'sino', razon: 'solo «Sí» y «No»', dist: '2 valores distintos', nd: 2, valores: [['Sí', '9.120'], ['No', '3.310']], sug: ['Estado 1', 'Estado 2'] },
      { k: 'J', tipo: 'libre', razon: 'frases; dentro hay personas y teléfonos', dist: '3.204 valores distintos' },
    ],
    enlaces: [{ a: 2, b: 3, txt: 'cada proveedor tiene siempre el mismo CIF' }, { a: 4, b: 5, txt: 'cada persona tiene siempre el mismo correo' }],
    hallados: { 9: [{ v: 'Marta Gil', t: 'persona' }, { v: 'Jon Arana', t: 'persona' }, { v: 'Lucía Ferrer', t: 'persona' }, { v: 'Pablo Ruiz', t: 'persona' }, { v: '762 34 56 78', t: 'telefono' }, { v: '755 98 12 40', t: 'telefono' }] },
  },
};

/* ---------- Reglas de cada tipo ---------- */
const px = () => (st.viaje === 'vuelta' ? CODIGO + '-' : '');
const prefDe = (ci, cual) => { const c = E().cols[ci], t = S().tipo[ci]; return cual === 'cod' ? (c.prefCod || 'CODIGO') : (t === c.tipo && c.pref) || TIPOS[t].pref; };
function opcionesBase(ci, cual) {
  const t = S().tipo[ci], p = `[${px()}${prefDe(ci, cual)}_1]`, ej = ['patron', 'ident', 'opdesc'].includes(t) ? ejemploVar(ci) : '';
  const ENT = { v: 'ent', t: `Entero → ${p}`, d: 'El valor entero pasa a una etiqueta numerada.' };
  const ETQ = { v: 'etq', t: `Etiqueta → ${p}`, d: 'Cada valor distinto pasa a una etiqueta numerada.' };
  const TAL = { v: 'tal', t: 'Dejar tal cual', d: 'Se queda como está.' };
  const BUSCAR = (d) => ({ v: 'buscar', t: 'Buscar datos dentro', d });
  switch (cual === 'cod' ? 'patron' : cual === 'desc' ? 'desc' : t) {
    case 'patron': return [{ v: 'var', t: `Solo la parte variable → ${ej}`, d: 'Mismo formato: cambian las piezas variables y las fijas se quedan.' }, ENT, TAL];
    case 'desc': return [{ ...ETQ, d: 'La misma descripción, siempre la misma etiqueta.' }, BUSCAR('Se tapan solo los nombres que aparezcan; en estas filas no hay ninguno.'), { ...TAL, d: 'Nombres de operaciones: irían tal cual a la IA.' }];
    case 'ident': return [{ v: 'renum', t: `Renumerar → ${ej}`, d: 'Mismo formato y prefijo; el número pasa a 1, 2, 3… por orden de aparición.' }, ENT, TAL];
    case 'persona': return [{ v: 'inv', t: `Nombre inventado → ${NOMBRES[0]}`, d: 'La misma persona, siempre el mismo nombre inventado, también dentro de los textos.' }, ETQ, { v: 'ini', t: 'Iniciales → M. G.', d: 'Poco seguro si hay pocas personas: se las reconoce.' }, TAL];
    case 'org': return [{ v: 'inv', t: `Nombre inventado → ${ORGS[0]}`, d: 'Conserva la forma (S.L., S.A.). La misma empresa, siempre el mismo nombre.' }, ETQ, TAL];
    case 'nif': return [{ v: 'inv', t: 'Inventado válido (misma letra)', d: 'Misma letra inicial y control correcto: pasa las validaciones.' }, ETQ, TAL];
    case 'iban': return [{ v: 'inv', t: 'Inventado válido (mismo país)', d: 'Cuenta inventada con sus dígitos de control correctos.' }, ETQ, TAL];
    case 'correo': return [{ v: 'coh', t: 'Inventado coherente con el nombre', d: 'nombre.apellido inventados y el dominio de la empresa inventada.' }, ETQ, { v: 'dom', t: 'Solo el dominio se queda', d: 'Se tapa el usuario; el dominio dice de qué empresa es.' }, TAL];
    case 'telefono': return [{ v: 'inv', t: 'Inventado (mismo formato)', d: 'Mismo prefijo y espacios; el resto de cifras, inventadas.' }, ETQ, TAL];
    case 'direccion': return [ETQ, { v: 'inv', t: 'Inventada (C/ Las Acacias, 7)', d: 'Direcciones inventadas; la misma, siempre igual.' }, TAL];
    case 'fecha': return [{ ...TAL, t: 'Tal cual', d: 'Las fechas van como están.' }, { v: 'desp', t: `Desplazar N días ocultos`, d: 'Todas se mueven los mismos días: se mantienen los intervalos. N no sale en el archivo.' }, { v: 'mes', t: 'Solo mes y año', d: '03/02/2025 → 02/2025.' }, { v: 'anio', t: 'Solo año', d: '03/02/2025 → 2025.' }];
    case 'importe': case 'porcentaje': case 'cifra': return numericas(t, TAL);
    case 'xx-importe': return [{ ...TAL, d: 'Los importes van como están.' }, { v: 'factor', t: 'Multiplicar por un factor oculto', d: 'Mantiene proporciones, sumas y el símbolo €.' }, { v: 'rangos', t: 'Pasar a rangos', d: 'Tramos: 0–100 €, 100–1.000 €, 1.000–10.000 €, más de 10.000 €.' }, { v: 'tapar', t: 'Tapar', d: 'Ningún importe sale: todos pasan a [IMPORTE].' }];
    case 'porcentaje': return [{ ...TAL, d: 'Los porcentajes van como están.' }, { v: 'tapar', t: 'Tapar', d: 'Todos pasan a [PORCENTAJE].' }];
    case 'cifra': return [{ ...TAL, d: 'Las cifras van como están.' }, { v: 'factor', t: 'Multiplicar por un factor oculto', d: 'Mantiene proporciones y sumas. El factor no sale en el archivo.' }, { v: 'rangos', t: 'Pasar a rangos', d: 'Cada cifra pasa a su tramo: 0–1, 1–5, 5–10, 10–25, 25–50, 50 o más.' }, { v: 'tapar', t: 'Tapar', d: 'Ninguna cifra sale: todas pasan a [CIFRA].' }];
    case 'categoria': return [{ ...TAL, d: 'Pocos valores, no parecen datos sensibles.' }, ETQ];
    case 'sino': return [{ ...TAL, d: 'Sí y No no dicen nada de nadie.' }, ETQ];
    case 'mixto': return [BUSCAR('Se tapan solo los nombres; cantidades y tipo (Tranvía, Metro…) se quedan.'), { ...ENT, t: `Entero → [${px()}DESCRIPCION_1]`, d: 'Toda la descripción pasa a una etiqueta: la IA no verá cantidades ni tipo.' }, { ...TAL, d: 'Se queda como está: los clientes y ciudades irían a la IA.' }];
    case 'libre': return [BUSCAR('Se tapan las personas, teléfonos, correos… que aparezcan; el resto se queda.'), ENT, { ...TAL, d: 'Se queda como está: lo que haya dentro iría a la IA.' }];
    case 'opdesc': return [];
  }
  return [TAL];
}
function numericas(t, TAL) {
  const tr = { cifra: '0–1, 1–5, 5–10, 10–25, 25–50, 50 o más', importe: '0–100 €, 100–1.000 €, 1.000–10.000 €, más de 10.000 €', porcentaje: '0–5 %, 5–15 %, 15 % o más' }[t];
  const vuelta = st.viaje === 'vuelta';
  return [{ ...TAL, d: 'Van como están.' },
    { v: 'factor', t: 'Multiplicar por un factor oculto', d: 'Mantiene proporciones y sumas. El factor no sale en el archivo.' },
    { v: 'funcion', t: 'Función personalizada', d: 'Tú pones la cuenta. El resultado sale con el formato de la columna.' },
    { v: 'rangos', t: 'Pasar a rangos', d: `Cada cifra pasa a su tramo: ${tr}.` },
    { v: 'tapar', t: 'Tapar', d: `Ninguna sale: todas pasan a [${TIPOS[t].pref}].` },
    { v: 'aleatorio', t: vuelta ? 'Aleatorio (solo con viaje de solo ida)' : 'Aleatorio', dis: vuelta, d: 'Las filas de totales dejarán de cuadrar con sus partes.' }];
}
function opciones(ci, cual) {
  const lista = opcionesBase(ci, cual), t = S().tipo[ci];
  if (!cual && t !== 'opdesc' && (E().cols[ci].nd || 99) < 10)
    lista.push({ v: 'mano', t: 'Cambiar cada valor a mano', d: 'Escribe por qué se cambia cada valor; vacío = se queda igual.' });
  return lista;
}
const defecto = (t) => { const o = { opdesc: 'var' }[t]; return o || null; };

/* ---------- Estado: uno por ejemplo ---------- */
const st = { ej: 'horas', vista: 'sub', viaje: 'ida', editando: null, anadiendo: false, menu: null, por: {} };
const E = () => EJEMPLOS[st.ej];
const S = () => st.por[st.ej];
function iniciar(key) {
  const ej = EJEMPLOS[key];
  const s = { cab: ej.cab, sel: ej.sel, tipo: ej.cols.map((c) => c.tipo), reglas: [], reglas2: [], juntas: ej.enlaces.map(() => true),
    noTapar: new Set(), nombres: {}, respeta: [...ej.respeta], abiertos: new Set(), fx: {}, alea: {}, mano: {}, avisos: {} };
  st.por[key] = s;
  const prev = st.ej; st.ej = key;
  ej.cols.forEach((c, ci) => ponerTipo(ci, c.tipo));
  st.ej = prev;
}
function ponerTipo(ci, t) {
  const s = S(); s.tipo[ci] = t;
  if (t === 'opdesc') { s.reglas[ci] = 'var'; s.reglas2[ci] = 'etq'; }
  else { s.reglas[ci] = opciones(ci)[0].v; s.reglas2[ci] = null; }
}

/* ---------- Sustitutos deterministas ---------- */
function hash(s) { let h = 2166136261; for (const ch of s) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }
function forma(txt, seed, desde = 0) {   // cifras por cifras y mayúsculas por mayúsculas; distinto del original
  if ((txt.match(/[0-9A-Z]/g) || []).length <= desde) return txt;
  for (let k = 0; k < 50; k++) {
    let x = hash(seed + '#' + k) || 1, i = -1;
    const r = () => { x ^= x << 13; x >>>= 0; x ^= x >>> 17; x ^= x << 5; x >>>= 0; return x; };
    const out = txt.replace(/[0-9A-Z]/g, (ch) => { i++; if (i < desde) return ch; return /\d/.test(ch) ? String(r() % 10) : String.fromCharCode(65 + (r() % 26)); });
    if (out !== txt) return out;
  }
  return txt;
}
const etqs = {};
function num(esp, v) { const m = etqs[st.ej + '|' + esp] || (etqs[st.ej + '|' + esp] = new Map()); if (!m.has(v)) m.set(v, m.size + 1); return m.get(v); }
const lab = (pref, esp, v) => `[${px()}${pref}_${num(esp, v)}]`;
const sinAcentos = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '');
const slug = (s, sep) => sinAcentos(s).toLowerCase().replace(/[^a-z0-9]+/g, sep).replace(new RegExp('^\\' + sep + '|\\' + sep + '$', 'g'), '');
const SUF = /^(.*?)(\s+S\.\s?[AL]\.?)?$/;
const personaInv = (n) => NOMBRES[(num('persona', n) - 1) % NOMBRES.length];
const orgInv = (n) => { const m = SUF.exec(n); return ORGS[(num('org', m[1]) - 1) % ORGS.length] + (m[2] || ''); };
const iniciales = (n) => n.split(/\s+/).map((p) => p[0] + '.').join(' ');
function fechaDe(v) {
  let m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(v);
  if (m) return new Date(Date.UTC(+m[3], +m[2] - 1, +m[1]));
  if (/^\d{5}$/.test(v)) return new Date(Date.UTC(1899, 11, 30) + (+v) * 86400000);
  return null;
}
const dd = (n) => String(n).padStart(2, '0');
const fmtFecha = (d) => `${dd(d.getUTCDate())}/${dd(d.getUTCMonth() + 1)}/${d.getUTCFullYear()}`;
const importeDe = (v) => { const m = /^(-?[\d.]+,\d{2}) ?€$/.exec(v); return m ? parseFloat(m[1].replace(/\./g, '').replace(',', '.')) : null; };
const fmtImporte = (n) => { const [e, d] = n.toFixed(2).split('.'); return e.replace(/\B(?=(\d{3})+(?!\d))/g, '.') + ',' + d + ' €'; };
function tramo(v) { for (const [lim, txt] of [[1, '0–1'], [5, '1–5'], [10, '5–10'], [25, '10–25'], [50, '25–50']]) if (v < lim) return txt; return '50 o más'; }
function tramoImp(v) { return v < 100 ? '0–100 €' : v < 1000 ? '100–1.000 €' : v < 10000 ? '1.000–10.000 €' : 'más de 10.000 €'; }
function patronRe(c) { return new RegExp('^' + c.segs.map((s) => '(' + s.re + ')' + (s.opc ? '?' : '')).join('') + '$'); }
function varSub(c, ci, val) {
  if (!c.segs) return forma(val, 'C' + ci + val);
  const m = patronRe(c).exec(val);
  if (!m) return null;
  return c.segs.map((s, i) => { const p = m[i + 1] || ''; return (s.f || s.sep || !p) ? p : forma(p, c.k + i + p); }).join('');
}
function ejemploVar(ci) {
  const c = E().cols[ci], v = primerValor(ci), t = S().tipo[ci];
  if (t === 'ident') { const m = /^(.*?)(\d+)$/.exec(v); return m ? m[1] + '1'.padStart(m[2].length, '0') : '…'; }
  const cod = t === 'opdesc' ? ((OP_RE.exec(v) || [])[1] || v) : v;
  return (cod && varSub(c, ci, cod)) || '…';
}
const OP_RE = /^(\d{4}(?:-[A-Z]\d)?)(\s*-\s*)(.+)$/;
// Columna que «manda» si esta va junta con otra
function lider(ci) { const s = S(); const i = E().enlaces.findIndex((e, k) => e.b === ci && s.juntas[k]); return i < 0 ? -1 : E().enlaces[i].a; }
function estiloPersona() { const s = S(); const i = s.tipo.indexOf('persona'); return i < 0 ? 'etq' : s.reglas[i]; }
function hallado(h, ci, row) {      // sustituto de algo encontrado dentro de un texto
  const L = lider(ci);
  if (L >= 0 && h.t === 'org') return { s: lab(prefDe(L), 'C' + L, row[L]), t: TIPOS[S().tipo[L]].t };
  const t = TIPOS[h.t].t;
  if (h.t === 'persona') { const e = estiloPersona(); return { s: e === 'inv' ? personaInv(h.v) : e === 'ini' ? iniciales(h.v) : lab('PERSONA', 'persona', h.v), t }; }
  if (h.t === 'telefono') return { s: forma(h.v, 'tel' + h.v, 1), t };
  if (h.t === 'org') return { s: lab('CLIENTE', 'cli', h.v), t };
  return { s: lab(TIPOS[h.t].pref, h.t, h.v), t };
}

// Una celda en piezas: { r: real, s: sustituto (si cambia), t: clase de color }
function partes(ci, val, row) {
  const s = S(), c = E().cols[ci], tipo = s.tipo[ci], R = s.reglas[ci], col = TIPOS[tipo].t, pref = prefDe(ci);
  const plano = [{ r: val }];
  if (!val || s.respeta.includes(val.trim())) return plano;
  const L = lider(ci), esp = L >= 0 ? 'C' + L : 'C' + ci, clave = L >= 0 ? row[L] : val;
  const ent = () => [{ r: val, s: lab(pref, esp, clave), t: col }];
  const sub = (x) => (x == null || x === val ? plano : [{ r: val, s: x, t: col }]);
  if (R === 'tal' && tipo !== 'opdesc') return plano;
  if (R === 'mano') { const v = manoDe(ci)[val]; return v ? sub(v) : plano; }
  if ((R === 'ent' || R === 'etq') && tipo !== 'opdesc' && tipo !== 'persona') return ent();
  switch (tipo) {
    case 'patron': { const x = varSub(c, ci, val); return x === null ? ent() : sub(x); }
    case 'ident': { const m = /^(.*?)(\d+)$/.exec(val); if (!m) return ent(); return sub(m[1] + String(num('C' + ci, val)).padStart(m[2].length, '0')); }
    case 'persona': return sub(R === 'inv' ? personaInv(val) : R === 'ini' ? iniciales(val) : lab('PERSONA', 'persona', val));
    case 'org': return sub(orgInv(val));
    case 'nif': {
      const k = esp + clave;
      if (/^[A-HJ-NP-SUVW]\d{8}$/.test(val)) return sub(cif(val[0], forma('0000000', k)));
      if (/^\d{8}[A-Z]$/.test(val)) { const d = forma('00000000', k); return sub(d + 'TRWAGMYFPDXBNJZSQVHLCKE'[+d % 23]); }
      return ent();
    }
    case 'iban': return sub(forma(val, esp + clave, 2));
    case 'correo': {
      const m = /^([^@]+)@(.+)$/.exec(val); if (!m) return ent();
      if (R === 'dom') return sub(`usuario${num('C' + ci, val)}@${m[2]}`);
      const local = L >= 0 ? slug(personaInv(row[L]), '.') : CORREOS_SUELTOS[(num('C' + ci, val) - 1) % CORREOS_SUELTOS.length];
      const io = s.tipo.indexOf('org'), dom = io >= 0 ? slug(SUF.exec(orgInv(row[io]))[1], '-') + '.es' : 'empresa-inventada.es';
      return sub(`${local}@${dom}`);
    }
    case 'telefono': return sub(forma(val, 'tel' + val, 1));
    case 'direccion': return sub(['C/ Las Acacias, 7', 'Av. del Prado, 21', 'C/ Mayor, 3'][(num('C' + ci, val) - 1) % 3]);
    case 'fecha': { const d = fechaDe(val); if (!d) return plano;
      if (R === 'desp') return sub(fmtFecha(new Date(d.getTime() + DIAS * 86400000)));
      return sub(R === 'mes' ? `${dd(d.getUTCMonth() + 1)}/${d.getUTCFullYear()}` : String(d.getUTCFullYear())); }
    case 'importe': case 'porcentaje': case 'cifra': return sub(numero(ci, val, R, row));
    case 'mixto': case 'libre': {
      const hs = (E().hallados[ci] || []).filter((h) => !s.noTapar.has(h.v));
      if (!hs.length) return plano;
      const re = new RegExp('(' + hs.map((h) => h.v.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')');
      return val.split(re).filter(Boolean).map((p) => { const h = hs.find((x) => x.v === p); return h ? { r: p, ...hallado(h, ci, row) } : { r: p }; });
    }
    case 'opdesc': {
      const m = OP_RE.exec(val);
      const desc = (d) => s.reglas2[ci] === 'etq' ? { r: d, s: lab(pref, 'D' + ci, d), t: col } : { r: d };
      if (!m) return [desc(val)];
      const cod = m[1], out = [];
      if (R === 'ent') out.push({ r: cod, s: lab(prefDe(ci, 'cod'), 'K' + ci, cod), t: col });
      else if (R === 'var') { const x = varSub(c, ci, cod); out.push(x && x !== cod ? { r: cod, s: x, t: col } : { r: cod }); }
      else out.push({ r: cod });
      out.push({ r: m[2] }, desc(m[3]));
      return out;
    }
  }
  return plano;
}
function pinta(ps, vista) {
  return ps.map((p) => p.s === undefined ? esc(p.r) : `<mark class="m ${p.t}" title="${esc(p.r)} → ${esc(p.s)}">${esc(vista === 'real' ? p.r : p.s)}</mark>`).join('');
}
const cambia = (ci) => S().reglas[ci] !== 'tal' || (S().reglas2[ci] && S().reglas2[ci] !== 'tal');
const nombreCol = (ci) => S().nombres[ci] || E().filas[S().cab - 1][ci] || '';
const datos = () => E().filas.slice(S().cab);
function primeraFila(ci) { return datos().find((r) => r[ci] && !S().respeta.includes(r[ci].trim())); }
const primerValor = (ci) => (primeraFila(ci) || [])[ci] || '';
const DERECHA = new Set(['cifra', 'importe', 'porcentaje']);

/* ---------- Cifras: formato de la columna, función personalizada, aleatorio y cambio a mano ---------- */
const FMT_TIPO = { cifra: { dec: 2, dp: '.', miles: '', suf: '' }, importe: { dec: 2, dp: ',', miles: '.', suf: ' €' }, porcentaje: { dec: 0, dp: ',', miles: '', suf: ' %' } };
function fmtDe(ci) { const c = E().cols[ci], t = S().tipo[ci]; return (t === c.tipo && c.fmt) || FMT_TIPO[t] || FMT_TIPO.cifra; }
function parseNum(val, f) {
  let x = String(val).trim();
  const suf = f.suf.trim();
  if (suf && x.endsWith(suf)) x = x.slice(0, -suf.length).trim();
  if (!/^-?[\d.,]+$/.test(x)) return null;
  if (f.miles) x = x.split(f.miles).join('');
  if (f.dp === ',') { if (x.includes('.')) return null; x = x.replace(',', '.'); } else if (x.includes(',')) return null;
  const n = parseFloat(x); return isNaN(n) ? null : n;
}
function fmtNum(n, f) {
  const r = Number(n.toFixed(f.dec)), neg = r < 0;
  let [e, d] = Math.abs(r).toFixed(f.dec).split('.');
  if (f.miles) e = e.replace(/\B(?=(\d{3})+(?!\d))/g, f.miles);
  return (neg ? '-' : '') + e + (f.dec ? f.dp + d : '') + f.suf;
}
function fmtTxt(ci) {
  const f = fmtDe(ci), ej = parseNum(primerValor(ci), f) !== null ? primerValor(ci) : fmtNum(1234.56, f);
  return [ej, f.dec ? `${f.dec} decimales` : 'sin decimales', f.dec ? (f.dp === '.' ? 'punto decimal' : 'coma decimal') : '', f.miles ? 'punto de miles' : ''].filter(Boolean).join(' · ');
}
const tramoPct = (v) => (v < 5 ? '0–5 %' : v < 15 ? '5–15 %' : '15 % o más');
const kDe = (ci) => 0.6 + (hash(st.ej + '|k|' + ci) % 1400) / 1000;   // la constante secreta de la columna
function numero(ci, val, R, row) {
  const f = fmtDe(ci), t = S().tipo[ci], v = parseNum(val, f);
  if (v === null) return null;
  switch (R) {
    case 'factor': return fmtNum(v * FACTOR, f);
    case 'funcion': { const p = fxDe(ci); if (p.err) return null; const y = p.fn(v, kDe(ci)); return isFinite(y) ? fmtNum(y, f) : null; }
    case 'rangos': return t === 'importe' ? tramoImp(v) : t === 'porcentaje' ? tramoPct(v) : tramo(v);
    case 'tapar': return `[${TIPOS[t].pref}]`;
    case 'aleatorio': {
      const a = aleaDe(ci), x = hash('al' + ci + '|' + val + (a.fijo ? '' : '#' + E().filas.indexOf(row))) / 4294967296;
      return fmtNum(a.min + x * (a.max - a.min), f);
    }
  }
  return null;
}

// f(x): + - * / ^ (y × ÷ −), paréntesis, round abs min max, x y k. Devuelve { fn, inv } o { err }.
const FX_DEF = 'x * k + 12';
function fxParse(src) {
  const toks = [], re = /\s*(?:(\d+(?:\.\d+)?)|([a-zA-Záéíóú_]+)|([-+*/^×÷−(),]))/y;
  if (/\d,\d/.test(src) && !/(min|max)\s*\(/i.test(src)) return { err: 'Los decimales van con punto: 1.5, no 1,5.' };
  let pos = 0;
  while (pos < src.length) {
    if (/^\s*$/.test(src.slice(pos))) break;
    re.lastIndex = pos;
    const m = re.exec(src);
    if (!m) { const ini = pos + (src.slice(pos).length - src.slice(pos).trimStart().length); return { err: `No entiendo «${src.slice(Math.max(0, ini - 3), ini + 1).trim()}»` }; }
    const fin = re.lastIndex, ini = fin - (m[1] || m[2] || m[3]).length;
    if (m[1]) toks.push({ t: 'num', v: parseFloat(m[1]), ini, fin });
    else if (m[2]) {
      const w = m[2].toLowerCase();
      if (!['x', 'k', 'round', 'abs', 'min', 'max'].includes(w)) return { err: `No conozco «${m[2]}». Vale x, k, round, abs, min, max.` };
      toks.push({ t: w === 'x' || w === 'k' ? w : 'fn', v: w, ini, fin });
    } else toks.push({ t: 'op', v: { '×': '*', '÷': '/', '−': '-' }[m[3]] || m[3], ini, fin });
    pos = fin;
  }
  if (!toks.length) return { err: 'Escribe una cuenta con x.' };
  let i = 0;
  const mal = (tk) => { throw new Error(tk ? `No entiendo «${src.slice((toks[Math.max(0, i - 2)] || tk).ini, tk.fin).trim()}»` : 'Falta algo al final.'); };
  const es = (v) => toks[i] && toks[i].t === 'op' && toks[i].v === v;
  function expr() { let a = term(); while (es('+') || es('-')) { const o = toks[i++].v; a = { t: 'op', o, a, b: term() }; } return a; }
  function term() { let a = unario(); while (es('*') || es('/')) { const o = toks[i++].v; a = { t: 'op', o, a, b: unario() }; } return a; }
  function unario() { if (es('-')) { i++; return { t: 'neg', a: unario() }; } if (es('+')) { i++; return unario(); } return potencia(); }
  function potencia() { const a = prim(); if (es('^')) { i++; return { t: 'op', o: '^', a, b: unario() }; } return a; }
  function prim() {
    const tk = toks[i];
    if (!tk) mal(null);
    if (tk.t === 'num') { i++; return { t: 'num', v: tk.v }; }
    if (tk.t === 'x' || tk.t === 'k') { i++; return { t: tk.t }; }
    if (tk.t === 'fn') {
      i++; if (!es('(')) mal(toks[i] || tk);
      i++; const args = [expr()];
      while (es(',')) { i++; args.push(expr()); }
      if (!es(')')) { if (!toks[i]) throw new Error('Falta cerrar un paréntesis.'); mal(toks[i]); }
      i++;
      const n1 = tk.v === 'round' || tk.v === 'abs';
      if (n1 ? args.length !== 1 : args.length < 2) throw new Error(`${tk.v}() lleva ${n1 ? 'un valor' : 'dos valores o más'}.`);
      return { t: 'fn', n: tk.v, args };
    }
    if (es('(')) { i++; const a = expr(); if (!es(')')) { if (!toks[i]) throw new Error('Falta cerrar un paréntesis.'); mal(toks[i]); } i++; return a; }
    mal(tk);
  }
  let ast;
  try { ast = expr(); if (i < toks.length) mal(toks[i]); } catch (e) { return { err: e.message }; }
  const ev = (n, x, k) => {
    switch (n.t) {
      case 'num': return n.v; case 'x': return x; case 'k': return k; case 'neg': return -ev(n.a, x, k);
      case 'fn': { const a = n.args.map((z) => ev(z, x, k)); return n.n === 'round' ? Math.round(a[0]) : n.n === 'abs' ? Math.abs(a[0]) : Math[n.n](...a); }
      case 'op': { const a = ev(n.a, x, k), b = ev(n.b, x, k); return n.o === '+' ? a + b : n.o === '-' ? a - b : n.o === '*' ? a * b : n.o === '/' ? a / b : Math.pow(a, b); }
    }
  };
  // Se puede deshacer si x sale una vez y solo pasa por + − × ÷ con números
  const nx = (n) => (n.t === 'x' ? 1 : n.t === 'op' ? nx(n.a) + nx(n.b) : n.t === 'neg' ? nx(n.a) : n.t === 'fn' ? n.args.reduce((s2, z) => s2 + nx(z), 0) : 0);
  const camino = (n) => (n.t === 'x' ? true : n.t === 'neg' ? camino(n.a) : n.t === 'op' && n.o !== '^' ? camino(nx(n.a) ? n.a : n.b) : false);
  return { fn: (x, k) => ev(ast, x, k), inv: nx(ast) === 1 && camino(ast), usaX: nx(ast) > 0 };
}
const fxTexto = (ci) => (S().fx[ci] ?? FX_DEF);
const fxDe = (ci) => fxParse(fxTexto(ci));
function aleaDe(ci) {
  const s = S();
  if (!s.alea[ci]) {
    const c = E().cols[ci], vs = datos().map((r) => parseNum(r[ci], fmtDe(ci))).filter((v) => v !== null);
    const [mn, mx] = c.rango && s.tipo[ci] === c.tipo ? c.rango : [Math.min(...vs, 0), Math.max(...vs, 1)];
    s.alea[ci] = { min: mn, max: mx, fijo: true };
  }
  return s.alea[ci];
}
function valoresDe(ci) {     // [valor, veces]: los de la detección o, si no hay, los de estas filas
  const c = E().cols[ci];
  if (c.valores && S().tipo[ci] === c.tipo) return c.valores;
  const m = new Map(); datos().forEach((r) => { if (r[ci]) m.set(r[ci], (m.get(r[ci]) || 0) + 1); });
  return [...m.entries()].map(([v, n]) => [v, String(n)]);
}
function manoDe(ci) {
  const s = S();
  if (!s.mano[ci]) {
    const c = E().cols[ci], base = (nombreCol(ci).split(/\s+/)[0] || 'Valor').replace(/^\w/, (x) => x.toUpperCase());
    let n = 0; s.mano[ci] = {};
    valoresDe(ci).forEach(([v]) => { if (s.respeta.includes(v)) return; s.mano[ci][v] = (c.sug && c.sug[n]) || `${base} ${n + 1}`; n++; });
  }
  return s.mano[ci];
}
const ICO_AV = '<svg class="i" viewBox="0 0 24 24"><path d="M12 3l9 16H3z"/><path d="M12 10v4M12 17h.01"/></svg>';
function avisoL(ci) { const a = S().avisos[ci]; return a ? `<p class="aviso-l">${ICO_AV}<span>${esc(a)}</span></p>` : ''; }
function extra(ci) {
  const R = S().reglas[ci];
  return R === 'mano' ? tablaMano(ci) : R === 'funcion' ? panelFx(ci) : R === 'aleatorio' ? panelAlea(ci) : '';
}
function tablaMano(ci) {
  const m = manoDe(ci), s = S();
  const filas = valoresDe(ci).map(([v, n]) => s.respeta.includes(v)
    ? `<tr class="resp"><td>${esc(v)}</td><td class="vz">${n}</td><td>se respeta</td></tr>`
    : `<tr><td>${esc(v)}</td><td class="vz">${n}</td><td><input data-mano="${esc(v)}" data-ci="${ci}" value="${esc(m[v] ?? '')}" placeholder="igual" aria-label="${esc(v)} se cambia por" spellcheck="false"></td></tr>`).join('');
  return `<table class="mano"><thead><tr><th>Valor</th><th class="vz">veces</th><th>Se cambia por</th></tr></thead><tbody>${filas}</tbody></table>`;
}
function muestras(ci) {
  const f = fmtDe(ci), vs = [];
  datos().forEach((r) => { const v = r[ci]; if (v && parseNum(v, f) !== null && !vs.includes(v) && vs.length < 3) vs.push(v); });
  return vs;
}
function fxPrev(ci) {
  const p = fxDe(ci), t = TIPOS[S().tipo[ci]].t;
  return muestras(ci).map((v) => `<span class="par"><span class="de">${esc(v)}</span><span class="ar">→</span>${p.err ? '<span class="igual">—</span>' : `<mark class="m ${t}">${esc(numero(ci, v, 'funcion') ?? '—')}</mark>`}</span>`).join('');
}
function fxSlot(ci) {
  const p = fxDe(ci);
  if (p.err) return `<span class="mal-t">${ICO_AV}${esc(p.err)}</span>`;
  if (!p.usaX) return `<span class="ojo-t">${ICO_AV}No usa x: todas las cifras saldrán iguales.</span>`;
  if (st.viaje === 'vuelta' && !p.inv) return `<span class="ojo-t">${ICO_AV}Esta función no se puede deshacer: al restaurar, estas cifras se quedarán como vengan.</span>`;
  if (st.viaje === 'vuelta') return '<span class="ok-t">Se puede deshacer al restaurar.</span>';
  return '<span class="muted">Solo ida: no hace falta que se pueda deshacer.</span>';
}
function panelFx(ci) {
  return `<div class="fx">
    <label class="fx-in" for="fx-${ci}"><span>f(x) =</span><input id="fx-${ci}" data-fx="1" data-ci="${ci}" value="${esc(fxTexto(ci))}" spellcheck="false" autocomplete="off"></label>
    <p class="fx-ayuda">Vale <b>+ − × ÷ ^</b>, paréntesis, round(), abs(), min(), max(); decimales con punto. <b>x</b> es la cifra y <b>k</b>, un número secreto de esta columna (no sale en el archivo).</p>
    <div class="fx-prev" id="fxp-${ci}">${fxPrev(ci)}</div>
    <p class="fx-slot" id="fxs-${ci}">${fxSlot(ci)}</p></div>`;
}
function panelAlea(ci) {
  const a = aleaDe(ci), f = fmtDe(ci);
  return `<div class="alea"><span>Entre</span><input data-alea="min" data-ci="${ci}" value="${esc(fmtNum(a.min, f))}" aria-label="Mínimo" spellcheck="false"><span>y</span><input data-alea="max" data-ci="${ci}" value="${esc(fmtNum(a.max, f))}" aria-label="Máximo" spellcheck="false">
    <label class="check"><input type="checkbox" class="cb" data-alea="fijo" data-ci="${ci}"${a.fijo ? ' checked' : ''}> <span>El mismo valor da siempre el mismo aleatorio</span></label></div>`;
}
// Al escribir: se repinta la rejilla y lo que depende del valor, sin tocar el campo (no pierde el cursor)
function refrescar(ci) {
  pintarRejilla();
  const ej = $('#ej-' + ci); if (ej) ej.outerHTML = ejemplo(ci);
  const p = $('#fxp-' + ci); if (p) p.innerHTML = fxPrev(ci);
  const sl = $('#fxs-' + ci); if (sl) sl.innerHTML = fxSlot(ci);
}
$('#cols').addEventListener('input', (e) => {
  const t = e.target, ci = +t.dataset.ci, s = S();
  if (t.dataset.fx) { s.fx[ci] = t.value; refrescar(ci); }
  else if (t.dataset.mano !== undefined) { manoDe(ci)[t.dataset.mano] = t.value.trim(); refrescar(ci); }
  else if (t.dataset.alea === 'fijo') { aleaDe(ci).fijo = t.checked; refrescar(ci); }
  else if (t.dataset.alea) {
    const v = parseNum(t.value, fmtDe(ci));
    t.classList.toggle('mal', v === null);
    if (v !== null) { aleaDe(ci)[t.dataset.alea] = v; refrescar(ci); }
  }
});

/* ---------- Panel ---------- */
const ICO = {
  lapiz: '<svg class="i" viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/></svg>',
  x: '<svg class="i" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  enlace: '<svg class="i" viewBox="0 0 24 24"><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/></svg>',
  chev: '<svg class="i chev" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg>',
  ck: '<svg class="i ck" viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg>',
  buscar: '<svg class="i" viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>',
};
function regla(ci, cual, etiqueta, oculta) {
  const s = S(), key = cual === 'desc' ? 'r2' : 'r', ops = opciones(ci, cual), val = cual === 'desc' ? s.reglas2[ci] : s.reglas[ci];
  return `<div class="regla"><label for="${key}-${ci}"${oculta ? ' class="vh"' : ''}>${etiqueta}</label>
    <select id="${key}-${ci}" data-r="${key}" data-ci="${ci}">${ops.map((o) => `<option value="${o.v}"${o.v === val ? ' selected' : ''}${o.dis ? ' disabled' : ''}>${esc(o.t)}</option>`).join('')}</select>
    <p class="note swap">${ops.map((o) => `<span${o.v === val ? '' : ' class="off"'}>${esc(o.d)}</span>`).join('')}</p></div>`;
}
function patron(ci) {
  const c = E().cols[ci], s = S();
  if (!c.segs) return '<div class="patron"><span class="lbl">Patrón</span><span class="muted">no se ve uno claro: se cambian todas las cifras y mayúsculas</span></div>';
  const activo = s.reglas[ci] === 'var', t = TIPOS[s.tipo[ci]].t;
  const pzs = c.segs.map((g, i) => g.sep ? `<span class="pz sep">${esc(g.d)}</span>`
    : `<button class="pz ${g.f ? 'fija' : 'var ' + t}${g.opc ? ' opc' : ''}" data-pz="${i}" title="${g.f ? 'Fija: se queda' : 'Variable: se cambia'}${g.opc ? ' · no siempre está' : ''}. Pulsa para cambiarlo.">${esc(g.d)}</button>`).join('');
  return `<div class="patron"${activo ? '' : ' style="opacity:.5"'}><span class="lbl">Patrón</span>${pzs}<span class="ley">En color, lo que cambia. Pulsa una pieza para fijarla o soltarla.</span></div>`;
}
function hallados(ci) {
  const hs = E().hallados[ci], on = S().reglas[ci] === 'buscar';
  if (!hs) return `<div class="hallados"${on ? '' : ' style="opacity:.5"'}><span class="lbl">Encontrado:</span><span class="muted">nada en las primeras filas</span></div>`;
  const chips = hs.map((h) => {
    const off = S().noTapar.has(h.v);
    return `<button class="${off ? 'off' : 'm ' + TIPOS[h.t].t}"${on ? '' : ' disabled'} data-hal="${esc(h.v)}" title="${TIPOS[h.t].n}. ${off ? 'No se tapa: pulsa para taparlo.' : 'Se tapa: pulsa para dejarlo.'}">${esc(h.v)}</button>`;
  }).join('');
  return `<div class="hallados"${on ? '' : ' style="opacity:.5"'}><span class="lbl">Encontrado:</span>${chips}<span class="ley">En las primeras filas. Pulsa uno para no taparlo.</span></div>`;
}
function enlaces(ci) {
  return E().enlaces.map((e, k) => {
    if (e.a !== ci && e.b !== ci) return '';
    const otra = E().cols[e.a === ci ? e.b : e.a].k;
    return `<div class="enlace">${ICO.enlace}<span>Va con <b>${otra}</b>: ${e.txt}.</span>
      <label class="check"><input type="checkbox" class="cb" data-junta="${k}"${S().juntas[k] ? ' checked' : ''}> <span>Tapar juntas</span></label></div>`;
  }).join('');
}
function ejemplo(ci) {
  const row = primeraFila(ci), v = row ? row[ci] : '';
  const dos = ['mixto', 'libre', 'opdesc', 'correo', 'org'].includes(S().tipo[ci]);
  if (!v) return `<div class="ej${dos ? ' dos' : ''}" id="ej-${ci}"><span class="igual">Sin valores en estas filas</span></div>`;
  const ps = partes(ci, v, row), cambiado = ps.some((p) => p.s !== undefined);
  return `<div class="ej${dos ? ' dos' : ''}" id="ej-${ci}" title="${esc(v)}"><span class="de">${esc(v)}</span><span class="ar">→</span>${cambiado ? `<span class="a">${pinta(ps, 'sub')}</span>` : '<span class="igual">igual</span>'}</div>`;
}
function bloque(ci) {
  const c = E().cols[ci], s = S(), t = s.tipo[ci], n = nombreCol(ci), mano = t !== c.tipo;
  const nom = st.editando === ci
    ? `<input id="ed-nom" value="${esc(n)}" placeholder="Nombre de la columna ${c.k}" aria-label="Nombre de la columna ${c.k}">`
    : `<span class="blq-n${n ? '' : ' sin'}">${n ? esc(n) : '(sin nombre)'}</span>${!E().filas[s.cab - 1][ci] ? `<button class="lapiz" data-ed="${ci}" title="Ponerle nombre" aria-label="Ponerle nombre a la columna ${c.k}">${ICO.lapiz}</button>` : ''}`;
  const abierto = s.abiertos.has(ci);
  const noEnc = c.noEnc && !mano ? ` · <button class="link noenc" data-noenc="${ci}" aria-expanded="${abierto}">${c.noEnc.length} no encaja${c.noEnc.length > 1 ? 'n' : ''}${ICO.chev}</button>` : '';
  const lista = c.noEnc && !mano && abierto ? `<ul class="noenc-l">${c.noEnc.map(([v, nota]) => `<li><code>${esc(v)}</code><span>${esc(nota)}</span></li>`).join('')}</ul>` : '';
  let b = '';
  if (t === 'patron') b = patron(ci) + regla(ci, '', 'Cómo se tapa', 1);
  else if (t === 'opdesc') {
    const m = OP_RE.exec(primerValor(ci)) || [];
    b = patron(ci) + regla(ci, 'cod', `Código · <b>${esc(m[1] || '')}</b>`) + regla(ci, 'desc', `Descripción · <b>${esc(m[3] || '')}</b>`);
  } else if (t === 'mixto' || t === 'libre') b = regla(ci, '', 'Cómo se tapa', 1) + hallados(ci);
  else if (DERECHA.has(t)) b = `<div class="formato">Formato: <b>${esc(fmtTxt(ci))}</b></div>` + regla(ci, '', 'Cómo se tapa', 1) + avisoL(ci) + extra(ci);
  else b = regla(ci, '', 'Cómo se tapa', 1) + avisoL(ci) + extra(ci);
  return `<div class="blq${ci === s.sel ? ' sel' : ''}" data-ci="${ci}">
    <div class="blq-h" data-col="${ci}"><span class="letra">${c.k}</span>${nom}</div>
    <div class="blq-b">
      <button class="tipo-btn ${TIPOS[t].t}" data-tipo="${ci}" aria-haspopup="listbox" title="${esc(TIPOS[t].n + (mano ? ' (elegido a mano)' : ': ' + c.razon))}. Pulsa para cambiar el tipo."><span class="pt"></span><span class="tn">${TIPOS[t].n}</span><span class="tr">· ${mano ? `elegido a mano (se detectó ${TIPOS[c.tipo].n.toLowerCase()})` : esc(c.razon)}</span>${ICO.chev}</button>
      <div class="blq-m">${esc(c.dist)}${noEnc}</div>${lista}
      ${enlaces(ci)}${b}${ejemplo(ci)}
    </div></div>`;
}
function pintarCols() {
  const caja = $('#cols'), stp = caja.scrollTop;
  caja.innerHTML = E().cols.map((c, ci) => bloque(ci)).join('');
  caja.scrollTop = stp;
  if (st.editando !== null) { const i = $('#ed-nom'); i.focus(); i.select(); }
  const n = E().cols.filter((c, ci) => cambia(ci)).length;
  $('#cols-sum').textContent = `${n} de ${E().cols.length} cambian`;
}
function pintarRespeta() {
  const s = S();
  $('#respeta').innerHTML = '<span class="lbl">Valores que se respetan siempre:</span>' +
    (s.respeta.length ? '' : '<span class="muted">ninguno</span>') +
    s.respeta.map((v, i) => `<span class="vchip">${esc(v)}<button class="x" data-quita="${i}" title="Quitar «${esc(v)}»" aria-label="Quitar ${esc(v)}">${ICO.x}</button></span>`).join('') +
    (st.anadiendo ? '<input id="nuevo-resp" placeholder="p. ej. Total" aria-label="Valor que se respeta siempre">' : '<button class="link" id="anadir-resp">+ Añadir</button>');
  if (st.anadiendo) $('#nuevo-resp').focus();
}

/* ---------- Rejilla ---------- */
function pintarRejilla() {
  const caja = $('#rejilla'), sl = caja.scrollLeft, stp = caja.scrollTop, s = S(), cols = E().cols;
  const sel = (ci) => (ci === s.sel ? ' sel' : '');
  let h = '<table class="t"><thead><tr class="letras"><th class="n"></th>' + cols.map((c, ci) => `<th class="${sel(ci).trim()}" data-col="${ci}">${c.k}</th>`).join('') + '</tr>';
  E().filas.slice(0, s.cab - 1).forEach((row, ri) => {
    const etq = ri === 0 && st.ej === 'horas' ? 'fila de título, no se usa' : 'no se usa';
    let vacias = 0; while (vacias < row.length && !row[vacias]) vacias++;
    h += `<tr class="fuera"><td class="n" title="${etq}">${ri + 1}</td>`;
    if (vacias >= 2) h += `<td class="etq" colspan="${vacias}">${etq}</td>`;
    row.slice(vacias >= 2 ? vacias : 0).forEach((v) => { h += `<td><span class="x">${esc(v)}</span></td>`; });
    h += '</tr>';
  });
  h += `<tr class="cab"><th class="n" title="Fila de la cabecera">${s.cab}</th>` + cols.map((c, ci) => {
    const n = nombreCol(ci), r = s.reglas[ci] === 'tal' && s.reglas2[ci] ? s.reglas2[ci] : s.reglas[ci];
    return `<th class="${TIPOS[s.tipo[ci]].t}${cambia(ci) ? ' tapa' : ''}${sel(ci)}" data-col="${ci}" title="Ver cómo se tapa esta columna">${n ? esc(n) : '<span class="sin">(sin nombre)</span>'}<span class="k">${CORTO[r]}</span></th>`;
  }).join('') + '</tr></thead><tbody>';
  datos().forEach((row, ri) => {
    h += `<tr${row.includes('Totales') ? ' class="tot"' : ''}><td class="n">${s.cab + ri + 1}</td>` + row.map((v, ci) =>
      `<td class="${DERECHA.has(s.tipo[ci]) ? 'cifra' : ''}${sel(ci)}">${pinta(partes(ci, v, row), st.vista)}</td>`).join('') + '</tr>';
  });
  caja.innerHTML = h + '</tbody></table>';
  const t = $('table.t', caja);
  t.style.setProperty('--top-cab', $('tr.letras', t).getBoundingClientRect().height + 'px');
  caja.scrollLeft = sl; caja.scrollTop = stp;
  const n = cols.filter((c, ci) => cambia(ci)).length;
  $('#stat').textContent = `Filas ${s.cab + 1}–${s.cab + datos().length} de ${E().total} · cambian ${n} de ${cols.length} columnas`;
}

/* ---------- Columna izquierda, según el ejemplo ---------- */
function pintarIzquierda() {
  const ej = E(), s = S();
  $('#f-nom').textContent = ej.fich;
  $('#f-meta').innerHTML = ej.meta.map((m) => `<span class="nw">${esc(m)}</span>`).join(' · ');
  $('#cab').value = String(s.cab);
  $$('#cab-nota > span').forEach((x) => x.classList.toggle('off', x.dataset.k !== st.ej + s.cab));
  $('#ej-vuelta').textContent = `[${CODIGO}-${prefDe(2)}_1]`;
  $('#dl-fich').textContent = ej.fich.replace(/\.csv$/, '') + ' - anonimizado.csv';
  $('#dl-filas').textContent = ej.total;
}
function todo() { pintarIzquierda(); pintarRejilla(); pintarRespeta(); pintarCols(); }

/* ---------- Seleccionar columna ---------- */
function seleccionar(ci, desde, ya) {
  const behavior = ya ? 'auto' : 'smooth';
  S().sel = ci; pintarRejilla(); pintarCols();
  if (desde === 'rejilla') {
    const caja = $('#cols'), b = $(`.blq[data-ci="${ci}"]`, caja), top = b.offsetTop - caja.offsetTop;
    if (top < caja.scrollTop || top + b.offsetHeight > caja.scrollTop + caja.clientHeight) caja.scrollTo({ top: top - 4, behavior });
  } else {
    const caja = $('#rejilla'), th = $(`.cab th[data-col="${ci}"]`, caja), l = th.offsetLeft, r = l + th.offsetWidth;
    if (l < caja.scrollLeft + 40 || r > caja.scrollLeft + caja.clientWidth) caja.scrollTo({ left: Math.max(0, l - 40), behavior });
  }
}

/* ---------- Menú de tipos (con buscador) ---------- */
function abrirMenu(ci, btn) {
  st.menu = ci;
  const m = $('#menu-tipo'), actual = S().tipo[ci], detectado = E().cols[ci].tipo;
  m.innerHTML = `<label class="search">${ICO.buscar}<input type="search" placeholder="Buscar tipo" aria-label="Buscar tipo" spellcheck="false"></label>
    <ul class="plist" role="listbox">${Object.entries(TIPOS).map(([k, t]) => `<li><button role="option" data-t="${k}" aria-selected="${k === actual}">${ICO.ck}<span class="nm"><span class="sw ${t.t}"></span>${t.n}</span>${k === detectado ? '<span class="mt">detectado</span>' : ''}</button></li>`).join('')}</ul>`;
  m.hidden = false;
  const r = btn.getBoundingClientRect(), alto = m.offsetHeight;
  m.style.width = Math.max(260, r.width) + 'px';
  m.style.left = (scrollX + Math.min(r.left, innerWidth - m.offsetWidth - 8)) + 'px';
  m.style.top = (scrollY + (r.bottom + 3 + alto > innerHeight - 8 ? Math.max(8, r.top - alto - 3) : r.bottom + 3)) + 'px';
  $('input', m).focus();
}
function cerrarMenu() { st.menu = null; $('#menu-tipo').hidden = true; }
$('#menu-tipo').addEventListener('input', (e) => {
  const q = sinAcentos(e.target.value.toLowerCase());
  $$('#menu-tipo li').forEach((li) => { li.hidden = !sinAcentos(li.textContent.toLowerCase()).includes(q); });
});
$('#menu-tipo').addEventListener('click', (e) => {
  const b = e.target.closest('[data-t]'); if (!b) return;
  const ci = st.menu; cerrarMenu();
  if (S().tipo[ci] !== b.dataset.t) { ponerTipo(ci, b.dataset.t); S().sel = ci; todo(); }
  const btn = $(`[data-tipo="${ci}"]`); if (btn) btn.focus();
});
document.addEventListener('mousedown', (e) => { if (st.menu !== null && !e.target.closest('#menu-tipo, [data-tipo]')) cerrarMenu(); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && st.menu !== null) { const ci = st.menu; cerrarMenu(); $(`[data-tipo="${ci}"]`).focus(); } });
$('#cols').addEventListener('wheel', () => { if (st.menu !== null) cerrarMenu(); }, { passive: true });   // al desplazar el panel a mano, el menú se cierra

/* ---------- Eventos ---------- */
$('#rejilla').addEventListener('click', (e) => { const th = e.target.closest('th[data-col]'); if (th) seleccionar(+th.dataset.col, 'rejilla'); });
$('#cols').addEventListener('change', (e) => {
  const s = S();
  const sel = e.target.closest('select[data-r]');
  if (sel) { const ci = +sel.dataset.ci; delete s.avisos[ci]; (sel.dataset.r === 'r2' ? s.reglas2 : s.reglas)[ci] = sel.value; s.sel = ci; todo(); const de = $('#' + sel.id); if (de) de.focus(); return; }
  const j = e.target.closest('[data-junta]');
  if (j) { s.juntas[+j.dataset.junta] = j.checked; todo(); }
});
$('#cols').addEventListener('click', (e) => {
  const s = S();
  const tb = e.target.closest('[data-tipo]');
  if (tb) { const ci = +tb.dataset.tipo; if (st.menu === ci) cerrarMenu(); else abrirMenu(ci, tb); return; }
  const ed = e.target.closest('[data-ed]');
  if (ed) { st.editando = +ed.dataset.ed; s.sel = st.editando; pintarRejilla(); pintarCols(); return; }
  const ne = e.target.closest('[data-noenc]');
  if (ne) { const ci = +ne.dataset.noenc; s.abiertos.has(ci) ? s.abiertos.delete(ci) : s.abiertos.add(ci); pintarCols(); return; }
  const pz = e.target.closest('[data-pz]');
  if (pz) {
    const ci = +pz.closest('.blq').dataset.ci, g = E().cols[ci].segs[+pz.dataset.pz];
    g.f = g.f ? 0 : 1; s.reglas[ci] = 'var'; s.sel = ci; todo(); return;
  }
  const hal = e.target.closest('[data-hal]');
  if (hal) { const v = hal.dataset.hal; s.noTapar.has(v) ? s.noTapar.delete(v) : s.noTapar.add(v); s.sel = +hal.closest('.blq').dataset.ci; todo(); return; }
  const h = e.target.closest('.blq-h[data-col]');
  if (h && !e.target.closest('input')) seleccionar(+h.dataset.col, 'panel');
});
function guardarNombre() {
  const i = $('#ed-nom'); if (!i || st.editando === null) return;
  const v = i.value.trim(), ci = st.editando;
  st.editando = null;
  if (v) S().nombres[ci] = v; else delete S().nombres[ci];
  todo();
}
$('#cols').addEventListener('keydown', (e) => {
  if (e.target.id !== 'ed-nom') return;
  if (e.key === 'Enter') guardarNombre();
  if (e.key === 'Escape') { st.editando = null; pintarCols(); }
});
$('#cols').addEventListener('focusout', (e) => { if (e.target.id === 'ed-nom') setTimeout(guardarNombre, 0); });
$('#respeta').addEventListener('click', (e) => {
  const q = e.target.closest('[data-quita]');
  if (q) { S().respeta.splice(+q.dataset.quita, 1); todo(); return; }
  if (e.target.id === 'anadir-resp') { st.anadiendo = true; pintarRespeta(); }
});
function anadirResp() {
  const i = $('#nuevo-resp'); if (!i) return;
  const v = i.value.trim(); st.anadiendo = false;
  if (v && !S().respeta.includes(v)) S().respeta.push(v);
  todo();
}
$('#respeta').addEventListener('keydown', (e) => {
  if (e.target.id !== 'nuevo-resp') return;
  if (e.key === 'Enter') anadirResp();
  if (e.key === 'Escape') { st.anadiendo = false; pintarRespeta(); }
});
$('#respeta').addEventListener('focusout', (e) => { if (e.target.id === 'nuevo-resp') setTimeout(anadirResp, 0); });
$$('[data-vista]').forEach((b) => b.addEventListener('click', () => {
  st.vista = b.dataset.vista;
  $$('[data-vista]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
  pintarRejilla();
}));
$('#cab').addEventListener('change', (e) => { S().cab = +e.target.value; todo(); });
$('#ejemplo').addEventListener('change', (e) => {
  st.ej = e.target.value; if (!st.por[st.ej]) iniciar(st.ej);
  cerrarMenu(); st.editando = null; st.anadiendo = false;
  $('#rejilla').scrollLeft = 0; $('#cols').scrollTop = 0; todo();
});
$$('[data-viaje]').forEach((b) => b.addEventListener('click', () => {
  st.viaje = b.dataset.viaje;
  if (st.viaje === 'vuelta') Object.values(st.por).forEach((x) => x.reglas.forEach((r, ci) => {
    if (r === 'aleatorio') { x.reglas[ci] = 'factor'; x.avisos[ci] = 'Con «Ida y vuelta» no vale Aleatorio: ahora se multiplica por un factor oculto.'; }
  }));
  $$('[data-viaje]').forEach((x) => x.setAttribute('aria-checked', String(x === b)));
  $$('#via-nota > span').forEach((x) => x.classList.toggle('off', x.dataset.v !== st.viaje));
  todo();
}));
$('#descargar').addEventListener('click', () => {
  const sp = $$('#descargar .swap > span');
  sp[0].classList.add('off'); sp[1].classList.remove('off');
  setTimeout(() => { sp[0].classList.remove('off'); sp[1].classList.add('off'); }, 1600);
  const n = $$('#dl-nota > span'); n[0].classList.add('off'); n[1].classList.remove('off'); $('#dl-nota').classList.add('hecha');
});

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
}));

/* ---------- Arranque ---------- */
// Notas de la cabecera: todas superpuestas, para que el alto no cambie
$('#cab-nota').innerHTML = Object.entries(EJEMPLOS).flatMap(([k, ej]) => Object.entries(ej.cabNotas).map(([n, txt]) => `<span data-k="${k}${n}" class="off">${txt}</span>`)).join('');
// Para capturas: ?ej=pedidos, ?vista=real, ?sel=D, ?cab=1|3, ?viaje=vuelta, ?r=H:factor,E:etq, ?abrir=C (no encajan), ?tipo=C:persona, ?menu=G, ?fx=H:x*k (viaje se aplica después de r)
{
  const q = new URLSearchParams(location.search);
  if (EJEMPLOS[q.get('ej')]) { st.ej = q.get('ej'); $('#ejemplo').value = st.ej; }
  iniciar(st.ej);
  const s = S(), idx = (k) => E().cols.findIndex((c) => c.k === (k || '').toUpperCase());
  if (q.get('vista') === 'real') { st.vista = 'real'; $$('[data-vista]').forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.vista === 'real'))); }
  if (['1', '2', '3'].includes(q.get('cab'))) s.cab = +q.get('cab');
  (q.get('tipo') || '').split(',').forEach((x) => { const [k, v] = x.split(':'); if (idx(k) >= 0 && TIPOS[v]) ponerTipo(idx(k), v); });
  (q.get('r') || '').split(',').forEach((x) => { const [k, v] = x.split(':'); if (idx(k) >= 0 && v) s.reglas[idx(k)] = v; });
  (q.get('fx') || '').split(';').forEach((x) => { const i = x.indexOf(':'); if (i > 0 && idx(x.slice(0, i)) >= 0) s.fx[idx(x.slice(0, i))] = x.slice(i + 1); });   // ?fx=H:round(x*k)
  if (q.get('viaje') === 'vuelta') $('[data-viaje="vuelta"]').click();
  (q.get('abrir') || '').split(',').forEach((k) => { if (idx(k) >= 0) s.abiertos.add(idx(k)); });
  if (idx(q.get('sel')) >= 0) s.sel = idx(q.get('sel'));
  todo(); pintarTema();
  seleccionar(s.sel, 'panel', 1); seleccionar(s.sel, 'rejilla', 1);
  if (idx(q.get('menu')) >= 0) setTimeout(() => abrirMenu(idx(q.get('menu')), $(`[data-tipo="${idx(q.get('menu'))}"]`)), 100);   // ?menu=G
}
