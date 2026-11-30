# Contrato entre piezas

Lo que cada pieza ofrece a las demás. Si una pieza necesita cambiarlo, lo dice; no lo cambia por su cuenta.

Principio que manda sobre todo: **ningún dato sale del PC**. Nada de llamadas de red en tiempo de ejecución (ni descargas de modelos, ni telemetría, ni CDN). Servidor solo en `127.0.0.1`.

## Estructura

```
src/anonimizador/
  nucleo/            # pieza A: texto → hallazgos, tablas, anonimizar, restaurar
    detectar.py
    sustituir.py
    restaurar.py
    codigo.py        # código de informe ([K7Q-PERSONA_1]): generarlo y reconocerlo en texto libre
    nombres.py       # listas de nombres, apellidos y calles inventables
  documentos.py      # pieza D: Word y texto plano
  estructura.py      # pieza D: estructura del documento para la vista previa «como en Word»
  historial.py       # pieza B: SQLite
  coincidencia.py    # pieza B: de qué informe viene una respuesta
  servidor.py        # pieza B: FastAPI
  lanzador.py        # pieza B: arranque, Edge en modo app
  tutorial.py        # pieza B: respuesta «de la IA» simulada del modo tutorial
  acerca.py          # pieza B: Ajustes › Ayuda y Acerca de (rutas fijas que se pueden abrir, repositorio, fecha de compilación)
  web/               # pieza C: index.html, app.js, documento.js (vista «como en Word»), tutorial.js, ajustes.js (pantalla de Ajustes), estilos.css (sin recursos externos)
    tutorial/informe-ejemplo.docx   # informe inventado que carga el tutorial (lo genera ejemplos/generar.py)
ejemplos/            # informe y respuesta de ejemplo para practicar fuera del tutorial; generar.py los rehace
tests/
```

## Tipos de dato

`PERSONA, DIRECCION, LOCALIDAD, DNI, TELEFONO, CORREO, FECHA_NAC, EXPEDIENTE, CENTRO, IBAN, NSS, OTRO`
(`OTRO` = tapado a mano o lista «Siempre tapar»).

## Pieza A — `anonimizador.nucleo` (Python)

```python
@dataclass
class Hallazgo:      # una aparición en el texto
    inicio: int; fin: int; texto: str; tipo: str; dato_id: str

@dataclass
class Dato:          # una entidad (agrupa variantes: «Laura Pérez Gómez», «Laura»)
    id: str; tipo: str; valor: str; variantes: list[str]; apariciones: int

def detectar(texto: str, siempre_tapar: list[str] = []) -> tuple[list[Hallazgo], list[Dato]]

def construir_tabla(datos: list[Dato], modo: str,            # "etiquetas" | "seudonimos"
                    nombres_ocupados: set[str] = set(),      # seudónimos ya usados en el historial: no se repiten
                    tabla_previa: dict[str, str] | None = None,  # valor -> sustituto de un informe anterior
                    codigo_informe: str | None = None        # en etiquetas, va delante de cada una
                    ) -> dict[str, str]                      # dato_id -> sustituto

def sustituto_extra(datos, tabla, valor: str, tipo: str, modo: str,   # tapado a mano con tipo, sin
                    nombres_ocupados=set(), codigo_informe=None,       # cambiar ningún sustituto de `tabla`
                    extras: list[tuple[valor, tipo, sustituto]] = ()) -> str

def anonimizar(texto: str, hallazgos: list[Hallazgo], tabla: dict[str, str]) -> str

@dataclass
class Reemplazo:     # sobre el texto de ENTRADA
    inicio: int; fin: int; nuevo: str; dato_id: str | None
    a_mano: bool = False   # texto escrito por la usuaria (`textos`): dato_id None

@dataclass
class Aviso:         # posiciones sobre el texto de SALIDA restaurado
    inicio: int; fin: int; tipo: str   # "desconocida" ([PERSONA_6] no está) | "deformada" («Persona 5», «Marta G.»)
    encontrado: str; sugerencia_dato_id: str | None

def restaurar(texto_ia: str, sustitutos: dict[str, str],      # sustituto -> valor real
              correcciones: dict[str, str] = {},              # texto deformado -> sustituto que el usuario confirma
              ids: dict[str, str] | None = None,              # sustituto -> dato_id (el servidor lo pasa siempre)
              codigos: Iterable[str] = (),                    # códigos de los demás informes del historial
              textos: dict[str, str] | None = None            # texto encontrado -> texto literal de la usuaria
              ) -> tuple[str, list[Reemplazo], list[Aviso]]
```

Etiquetas: `[K7Q-PERSONA_1]`, `[K7Q-DIRECCION_1]` (sin tilde en la etiqueta), numeradas por orden de aparición. `K7Q` es el **código de informe**: 3 caracteres de `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (sin 0/O/1/I) y un guion delante del tipo. Solo en modo etiquetas; con seudónimos no se pone (tampoco en su `[OTRO_n]`), porque los nombres inventados ya son únicos por informe. Informes de antes de los códigos: `[PERSONA_1]`, y siguen funcionando.

- `codigo.generar(texto, usados)`: el primer código libre de una cadena que sale del propio texto (15 bits de un hash; el mismo documento propone el mismo código, por eso la respuesta de `ejemplos/` cuadra). Único frente a todo el historial (y, en el tutorial, frente al suyo).
- Al restaurar, la etiqueta con el código del informe, guion bajo y el tipo bien escrito no avisa, aunque cambien mayúsculas, corchetes o el separador del código (`k7q_persona_1`, `(K7Q-PERSONA_1)`, `K7Q PERSONA_1`). Sin código (`[PERSONA_1]`, «Persona 1») o con el tipo deformado: se restaura con aviso `deformada`. Con el código de otro informe: aviso `desconocida` y no se toca.
- Tres letras delante del tipo cuentan como código así: el del propio informe, escrito de cualquier forma (`gfv persona_2`); el de otro informe que existe, si no puede ser una palabra (con un dígito, con guion o guion bajo, o en mayúsculas); uno que no existe, con un dígito o en mayúsculas pegado con guion. Para decir de qué informe viene una respuesta, un código tiene que salir al menos una vez en forma firme (dígito, guion o mayúsculas): «las persona 1» no hace «seguro» al informe `LAS`. Seudónimos: mismo tipo y, en personas, mismo sexo; un mismo dato recibe siempre el mismo sustituto dentro del informe; las variantes cortas («Laura») se sustituyen por la forma corta del seudónimo («Carmen»).

## Pieza D — `anonimizador.documentos`

```python
def leer(nombre: str, contenido: bytes) -> str          # .docx, .txt, .md → texto plano (párrafos con \n, tablas incluidas)
def aplicar(nombre: str, contenido: bytes, reemplazos: list[Reemplazo]) -> bytes
    # mismo formato de entrada; en .docx conserva estilos aunque el reemplazo cruce varios runs
def restaurar_docx(contenido: bytes, reemplazos: list[Reemplazo], original: bytes | None = None) -> bytes
    # a la vuelta: el Word de la respuesta de la IA con los reemplazos de `restaurar` (posiciones
    # sobre `leer` de ese Word), sin tocar nada más; `original` = el Word del informe (autores)
def texto_a_docx(texto: str) -> bytes                   # markdown sencillo (#, **, -, tablas |) → Word
ROTULO_TACHADO, ROTULO_COMENTARIOS                      # los rótulos de las secciones de abajo

def leer_con_estructura(nombre, contenido) -> tuple[str, dict]   # (leer(...), estructura), una sola lectura
def estructura(nombre, contenido) -> dict
def estructura_de_texto(texto: str, formato: "txt" | "md") -> dict   # un texto que ya se tiene (respuesta pegada)
def restaurar_docx_detalle(contenido, reemplazos, original=None) -> Restauracion
    # restaurar_docx y además: .contenido (el Word), .texto (= leer de ese Word), .estructura,
    # .posicion(p, fin=False): de aplicar_a_texto(leer(respuesta), reemplazos) a .texto
```

Las posiciones de `leer` son las que usan `Reemplazo`: `aplicar(n, c, rs)` sobre el original equivale a aplicar `rs` al texto de `leer`.

Word con control de cambios y comentarios (la usuaria trabaja en modo revisión y la IA contesta igual):

- `leer` da primero el **texto vigente** (lo que se ve con los cambios aceptados: inserciones dentro, tachados fuera) de cuerpo, encabezados, pies y notas. Detrás, si los hay, una línea en blanco, `(texto tachado con control de cambios)` y un fragmento tachado por línea (cada tramo seguido de texto tachado de un párrafo; las filas borradas, un fragmento por párrafo); y después, otra línea en blanco, `(comentarios del documento)` y el texto de los comentarios (un párrafo por línea). Así el detector lo ve todo y la tabla de sustituciones lo cubre, la vista previa enseña lo que se escribirá también ahí, y las posiciones siguen siendo 1:1 con `aplicar`. Los rótulos no están en el Word: un reemplazo que quede entero dentro de uno se ignora; uno que lo cruce es error, como cruzar un párrafo.
- `aplicar` **conserva** inserciones, tachados (con su texto anonimizado dentro de `w:delText`), movimientos, cambios de formato y comentarios (con sus partes: comments, commentsExtended, commentsIds, people…). Los autores (`w:author`, `w:initials`, people.xml) pasan a «Revisor 1», «Revisor 2»… (iniciales «R1», «R2»…) por orden de aparición en el documento, y se quita la identidad de cuenta de people.xml. Lo reemplazado se cambia también donde aparezca tal cual fuera del texto: destinos de hipervínculos (`mailto:`), códigos de campo y textos alternativos. Sigue vaciando las propiedades (autor, título… y empresa y responsable).
- `restaurar_docx` escribe cada valor real donde empieza el texto que sustituye (con el formato de ese run y dentro de su revisión, `w:ins` o `w:del`) y vacía el resto: una etiqueta partida entre runs o en el borde de una inserción queda entera en el primer trozo; si cruza un párrafo, en el primero, sin tocar la estructura. Con `original`, «Revisor n» vuelve a ser el autor real n (los autores que pone la IA, como «ChatGPT», se quedan).

### Estructura para la vista previa (`documentos.leer_con_estructura`)

Para pintar el documento como en Word. **Todo texto es un rango `[inicio, fin)` sobre el texto de `leer`** del mismo fichero (el que la página ya tiene como `texto`), así que las marcas por posición (hallazgos, marcas, avisos) se superponen sin más; la estructura no lleva texto propio, solo forma y formato (más autores y fechas de revisiones y comentarios). Invariante (test_estructura.py): cada carácter del documento está cubierto por **exactamente un** trozo; quedan fuera solo los separadores (`\n` entre bloques, `\t` entre celdas, saltos de línea de un texto) y los dos rótulos.

```
{version: 1, formato: "docx"|"txt"|"md", largo,                       # largo = len(texto)
 rangos: {vigente: [i, f], tachado: [i, f] | null, comentarios: [i, f] | null},   # secciones de `texto`
 por_defecto: {fuente, tamano, …},             # formato de un run normal; el de cada run = {...por_defecto, ...formato}
 secciones: [{tipo: "encabezado"|"cuerpo"|"notas_pie"|"notas_final"|"pie", variante?: "default"|"first"|"even",
              pagina?: {ancho, alto, horizontal?, margenes: {arriba, derecha, abajo, izquierda}},   # pt, solo cuerpo
              bloques: [Bloque]}],             # en orden de lectura: encabezados, cuerpo, notas, pies
 comentarios: [{id, autor, iniciales, fecha, padre: id | null, resuelto, ancla: {inicio, fin} | null, bloques}],
 autores: [{nombre, iniciales}],               # por orden de aparición («Revisor n» en el anonimizado)
 revisiones: [{id, tipo, autor, fecha}]}       # id = índice; autor = índice en autores
Bloque = {tipo: "parrafo", estilo?, estilo_nombre?, titulo?: 1-9, alineacion?: "centro"|"derecha"|"justificado",
          sangria?: {izquierda, derecha, primera_linea}, espaciado?: {antes, despues, interlineado | interlineado_pt,
          regla_interlineado?}, lista?: {etiqueta: "1." | "a)" | "•", nivel, formato, id}, fondo?,
          salto_pagina_antes?, salto_seccion?, regla?, revs?: [id], contenido: [Trozo | Objeto]}
       | {tipo: "tabla", estilo?, columnas?: [pt], bordes: bool, revs?,
          filas: [{encabezado?, separador?, revs?, celdas: [{columna, colspan?, rowspan?, continua?, fondo?, revs?, bloques}]}]}
       | {tipo: "cuadro", bloques}             # cuadro de texto, justo detrás del párrafo que lo ancla
       | {tipo: "nota", id, numero, bloques}   # dentro de notas_pie / notas_final
Trozo  = {inicio, fin, formato?: {negrita, cursiva, subrayado: "single"|"double"|…, tachado, doble_tachado,
          color: "RRGGBB", resaltado: "RRGGBB", fondo: "RRGGBB", tamano: pt, fuente, versalitas, mayusculas,
          posicion: "superindice"|"subindice", oculto},   # solo lo que difiere de por_defecto; null = quitado
          revs?: [id], tachado?: true, enlace?: true, salto_pagina?: true, marca?: true}
Objeto = {objeto: "comentario_inicio"|"comentario_fin"|"comentario", id}
       | {objeto: "nota_pie"|"nota_final", id, numero} | {objeto: "marca_nota", numero}
       | {objeto: "imagen", ancho?, alto?} | {objeto: "cuadro"|"dibujo"|"formula"} | {objeto: "simbolo", codigo, fuente}
```

Ejemplo (recortado) de «Contacto: ~~798 112 233~~ ana@… (preferente)» con un tachado y una inserción:

```json
{"tipo": "parrafo", "estilo": "Normal", "revs": [3],
 "contenido": [{"objeto": "comentario_inicio", "id": "4"},
               {"inicio": 410, "fin": 420},
               {"objeto": "comentario_fin", "id": "4"}, {"objeto": "comentario", "id": "4"},
               {"inicio": 1203, "fin": 1214, "revs": [0], "tachado": true},
               {"inicio": 420, "fin": 446, "formato": {"cursiva": true}, "revs": [1]},
               {"inicio": 446, "fin": 459, "formato": {"negrita": true}, "revs": [2]}]}
"revisiones": [{"id": 0, "tipo": "borrado", "autor": 1, "fecha": "2025-05-06T09:00:00Z"},
               {"id": 1, "tipo": "insercion", "autor": 1, "fecha": "…"},
               {"id": 2, "tipo": "formato", "autor": 0, "fecha": "…"}, {"id": 3, "tipo": "formato", …}]
```

- **Revisiones**: `tipo` es `insercion`, `borrado`, `movido_a`, `movido_desde` (en trozos, de fuera hacia dentro: una inserción luego borrada lleva las dos), `formato` (rPrChange, pPrChange, tblPrChange, trPrChange, tcPrChange), `marca_insertada`/`marca_borrada` (la marca de párrafo), `fila_insertada`/`fila_borrada`, `celda_insertada`/`celda_borrada`. El texto tachado (w:del, w:moveFrom, filas borradas) sale **en su sitio** en la estructura, con `tachado: true` y posiciones dentro de `rangos.tachado`.
- **Formato** efectivo: valores por defecto ⊕ estilo de párrafo ⊕ estilo de carácter ⊕ directo (las activables, como negrita, «la última manda»). `subrayado` es el `w:u` de Word; `resaltado` sale ya en hexadecimal.
- **Listas**: la etiqueta se calcula con numbering.xml en el orden del documento (contadores por lista abstracta, `startOverride` reinicia; viñetas de Symbol/Wingdings a «•», «▪»…). La sangría del nivel va en `sangria`.
- **Tablas**: `colspan` (gridSpan), `rowspan` en la primera de una unión vertical y `continua: true` en las de debajo (siguen en la lista, con sus bloques, normalmente vacíos). `columna` = índice de la rejilla.
- **Comentarios**: en el contenido van `comentario_inicio`/`comentario_fin` donde Word pone el rango (también dentro de texto tachado) y `comentario` donde va su referencia; `ancla` es el mismo rango en posiciones del texto vigente (vacío si solo abarca texto tachado). Su cuerpo, en `bloques`, con posiciones en `rangos.comentarios`. `padre` y `resuelto` salen de commentsExtended (respuestas en hilo).
- **Texto plano y markdown**: `txt`, un párrafo por línea. `md` (respuestas pegadas y restauradas que no son Word, y los .md): lo que entiende `texto_a_docx` (títulos, negrita, cursiva, código, listas, citas, reglas, tablas `|`, bloques de código); la sintaxis va en trozos con `marca: true` (la página los oculta o los atenúa), una línea por párrafo.
- No se representa: estilos condicionales de tabla (primera fila…), bordes por celda, colores de tema sin valor explícito, posición de cuadros e imágenes (de las imágenes, solo su tamaño, sin contenido), campos (se ve su resultado), destinos de hipervínculos y textos alternativos (no están en el texto: solo `enlace: true`).

## Pieza B — API HTTP (la consume la pieza C)

Todo en `http://127.0.0.1:<puerto>/`. La página se sirve en `/` (con `app.js`, `estilos.css`, `icono.svg` y `favicon.ico` al lado) y la API en `/api/...`; cada petición lleva la cabecera `X-Token` (el lanzador la pone en la URL de arranque `/#t=<token>`; la página la quita de la URL y la guarda en `sessionStorage`, así sobrevive a F5 en esa ventana). Sin token, 403. Excepción: el modo preview (`anonimizador --preview`) no lo exige. Toda petición (página y API) cuya cabecera `Host` no sea `127.0.0.1:<puerto>` ni `localhost:<puerto>` recibe 403 (DNS rebinding); el preview admite además los nombres de la red privada (`*.ts.net`) y los de `--host`. Un `.docx` que por dentro ocupe demasiado (bomba zip: más de 200 MB abierto, más de 2000 piezas o una pieza de más de 1 MB que comprima más de 200 a 1) se rechaza antes de abrirlo con 413 y un `detail` para la usuaria. Todos los `detail` de error están en español claro para la usuaria; la página los enseña tal cual. Respuestas JSON salvo descargas. Cabecera CSP: `default-src 'self'; connect-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'`.

- `POST /api/analizar` — multipart `archivo`, o JSON `{texto, nombre?}` →
  ```
  {documento_id, nombre, formato, texto, codigo, estructura,
   hallazgos: [{inicio, fin, tipo, dato_id, sustitutos: {etiquetas, seudonimos}, sustitutos_previo?: {…}}],
   datos:     [{id, tipo, valor, variantes, apariciones, sustitutos: {etiquetas, seudonimos}, sustitutos_previo?: {…}}],
   tapado_a_mano: {etiquetas: {desde, previos, prefijo}, seudonimos: {desde, previos, prefijo}},
   previo: {informe_id, fecha, modo, codigo, tapado_a_mano} | null}
  ```
  `codigo` es el código de informe con sustituciones nuevas; `previo.codigo`, el de «Usar las mismas» (el del informe anterior si sus etiquetas lo llevan; si no —nombres inventados o de antes de los códigos—, uno nuevo distinto). Los dos están ya en los sustitutos de etiquetas, así que la vista previa coincide con lo guardado. Volver a anonimizar el mismo documento cargado (otras marcas) guarda otra entrada con el mismo código: es el mismo informe.

  La página pinta la vista previa sin volver a llamar y **pinta exactamente lo que se guardará**:
  - `hallazgos[].sustitutos[modo]` es lo que irá en esa aparición (forma corta «Laura» → «Carmen», mayúsculas…); `datos[].sustitutos[modo]` es la forma completa, la de la tabla.
  - Con `previo`, `sustitutos_previo` es lo mismo para «Usar las mismas» (se usa mientras la usuaria no elija «Empezar de nuevo»).
  - Tapado a mano como «Otro»: los textos tapados (agrupados por `clave = espacios colapsados + minúsculas`) se numeran por orden de primera aparición entre los que se van a tapar, desde `tapado_a_mano[modo].desde` (`[<prefijo>OTRO_desde]`, `[<prefijo>OTRO_desde+1]`…, con `prefijo` = `"K7Q-"` en etiquetas y `""` con seudónimos); si la clave está en `previos` (solo con previo) conserva su etiqueta. Con previo se usa `previo.tapado_a_mano`.
  - Tapado a mano con otro tipo (persona, dirección, localidad, centro): su sustituto lo da `POST /api/tapado`.
- `POST /api/tapado` — `{documento_id, texto, tipo: "PERSONA"|"DIRECCION"|"LOCALIDAD"|"CENTRO"}` → `{tipo, sustitutos: {etiquetas, seudonimos}, sustitutos_previo?: {…}}`. Registra en el documento analizado qué lleva ese texto (por su clave) sin cambiar ningún otro sustituto: en etiquetas, la siguiente de su tipo con el código (`[K7Q-PERSONA_4]`); con seudónimos, inventado como los demás (persona del mismo sexo si se sabe por el nombre, si no neutro; apellidos coherentes con los ya inventados). Se vuelve a pedir si el documento se vuelve a analizar.
- `POST /api/anonimizar` — `{documento_id, modo, excluidos:[dato_id], tapar:[{inicio,fin,tipo?}], quitar:[{inicio,fin}], usar_previo: informe_id | null}` →
  `{informe_id, codigo, texto_anonimizado, tabla:[{dato_id,tipo,valor,sustituto}], estructura}`. `estructura` es la del documento que dará la descarga (mismos bytes), con posiciones sobre `texto_anonimizado` (`null` si no casan). Guarda en el historial (con su código). Aplica lo calculado al analizar (no vuelve a construir tablas). `usar_previo` tiene que ser el `previo.informe_id` de ese análisis (si no, 409). `tapar[].tipo` (por defecto `OTRO`): uno distinto de `OTRO` tiene que estar registrado con ese tipo en `/api/tapado` (si no, 409).
- `GET /api/informes/{id}/anonimizado` — descarga en el formato de entrada (.docx, .txt, .md). El nombre del archivo también lleva las sustituciones de la tabla («Visita Laura Pérez» → «Visita Carmen Ortega (anonimizado).docx»), porque viaja a la IA con el archivo.
- `POST /api/respuestas` — multipart `archivo` o JSON `{texto}` →
  Si llega como Word, el servidor guarda también el fichero para la descarga restaurada. `{respuesta_id, texto, estructura, candidatos:[{informe_id, nombre, fecha, codigo, parecido (0-1), etiquetas_coinciden, etiquetas_total, confianza: "seguro"|"muy_probable"|"probable"|"poco_probable", motivo}]}` (ordenados; vacío si nada).
  - Primero, por **código**: si la respuesta trae etiquetas con el código de un informe del historial (también deformadas), ese informe sale con `confianza: "seguro"`, `parecido: 1` y `motivo: "lleva el código K7Q"`. Uno por código; si varios informes comparten código («Usar las mismas»), el que tiene más etiquetas de la respuesta y, si empatan, el más reciente. Con códigos de dos o más informes salen todos como `seguro` (la página avisa y elige la usuaria).
  - Después (o si no hay ningún código conocido: la IA los quitó, nombres inventados, informes antiguos), **por parecido**: `muy_probable`/`probable`/`poco_probable`, con `motivo` como «coinciden 3 de sus 5 datos tapados» (o vacío). La página no enseña porcentajes: «Seguro», «Se parece mucho», «Se parece algo», «Se parece poco».
- `POST /api/respuestas/{id}/restaurar` — `{informe_id, correcciones:{}, textos:{}}` (el servidor pasa al núcleo los códigos de los demás informes: sus etiquetas salen como `desconocida`) →
  `{texto, marcas:[{inicio,fin,dato_id|null,a_mano?}], avisos:[{inicio,fin,tipo,encontrado,sugerencia:{dato_id,valor}|null}]}`. `dato_id` es el de la tabla (`null` si el dato devuelto no se puede atribuir a uno solo). Marca el informe como restaurado.
  - `correcciones` (opcional): texto encontrado → **sustituto** de la tabla que confirma la usuaria («Sustituir por…» o un dato elegido en «Cambiar por…»). Si el sustituto no está en la tabla, ese texto se deja tal cual y sin aviso.
  - `textos` (opcional): texto encontrado → **texto literal** que escribe la usuaria («Cambiar por… → Otro texto…»). Cada aparición del texto encontrado (mismas fronteras de palabra que `correcciones`) se cambia por ese texto tal cual, con la misma prioridad que `correcciones` y sin aviso; va en los reemplazos, así que entra también en el Word restaurado (dentro de inserciones, tachados y comentarios) y en la descarga. Sus marcas llevan `dato_id: null` y `a_mano: true` (las demás no llevan `a_mano`). Un `textos` que no sea un objeto de texto → texto, con una clave vacía o con un texto vacío (o solo espacios) → 422 con un mensaje para la usuaria. `texto` (en `/api/respuestas`) es el texto leído, también de un Word, para enseñarlo.
  Si la respuesta llegó como Word, se restaura ya el Word (`restaurar_docx_detalle`): `estructura` es la suya y `texto` es exactamente `leer` de ese Word, que es el mismo que entrega luego la descarga. Casi siempre coincide con el texto que da el núcleo; si una etiqueta venía partida entre párrafos, el salto se queda (manda el Word) y `marcas` y `avisos` se pasan a ese texto. Si no es Word (pegada, .txt, .md), `estructura` es la del texto como markdown (`md`), que es como se rehace su Word.

  En `/api/analizar`, `/api/anonimizar`, `/api/respuestas` y `/restaurar`, `estructura` (ver «Estructura para la vista previa») es `null` si no se ha podido calcular: la página pinta entonces el texto plano como hasta ahora.
- `GET /api/respuestas/{id}/restaurado?formato=docx|txt` — descarga la última restauración **pedida** (con sus correcciones y textos a mano), aunque dos peticiones acaben en otro orden. La página espera a que acabe la que esté en curso antes de descargar. Si la respuesta llegó como Word, el .docx es **ese mismo Word** restaurado con `restaurar_docx` (formato, control de cambios, comentarios y autores reales); si llegó pegada o en .txt/.md (o si el Word no se puede rehacer), se monta desde el texto con `texto_a_docx`. El .txt es siempre el texto restaurado (con las secciones de tachado y comentarios, si las hay).
- `GET /api/historial?q=` → `[{informe_id, nombre, fecha, modo, n_datos, estado, restaurado_en, codigo, coincidencia_codigo?, coincidencia_contenido?}]` (q busca en nombre, en el código —«K7Q», «k7q» o una etiqueta entera— y en valores reales; `codigo` es `null` en los informes de antes de los códigos).
- `GET /api/historial/{id}` → `{..., tabla, texto_anonimizado}` · `DELETE /api/historial/{id}`
- `DELETE /api/historial` → `{ok, borrados}`: todos los informes con sus tablas (mismo borrado seguro). Los ajustes se conservan.
- `GET /api/ajustes` / `PUT /api/ajustes` — `{modo_defecto, recordar_modo, borrar_tras_dias, siempre_tapar:[], buscar_actualizaciones}` (`borrar_tras_dias`: número de días, o `null`/`0` = nunca; `buscar_actualizaciones`: el actualizador lo lee en cada búsqueda automática; `aviso_red_visto`: el aviso de la primera vez ya se quitó con «Entendido», no se restablece)
- `POST /api/ajustes/restablecer` → los ajustes, con `borrar_tras_dias` y `buscar_actualizaciones` a su valor por defecto (`historial.AJUSTES_RESTABLECIBLES`). No toca el historial, ni «Siempre tapar» ni la forma recordada. El tema y el tamaño del texto los guarda la página en `localStorage` (`anon-tema`, `anon-texto`) y los restablece ella.
- `GET /api/actualizaciones` → `{disponible, red (origen GitHub: buscar sale a internet), aviso_red (toca enseñar el aviso de la primera vez: disponible, red, sin directiva, automatico y sin aviso_red_visto), gestionado: "equipo"|"usuario"|null, automatico, estado: "sin_comprobar"|"buscando"|"descargando"|"al_dia"|"lista"|"error"|"no_disponible", ultima_comprobacion, version_nueva, notas_nueva, error, version_actual, novedades}` · `POST /api/actualizaciones/buscar` («Buscar ahora»: funciona con la búsqueda automática apagada, no con la directiva de la organización) → lo mismo. Mientras `buscando`/`descargando`, la página vuelve a preguntar cada 1,5 s. `POST /api/actualizaciones/aviso-visto` («Entendido» del aviso) guarda `aviso_red_visto` en los ajustes reales (también desde el tutorial, donde el aviso no se ve) → lo mismo.
- `GET /api/acerca` → `{version, compilado: "AAAA-MM-DD" | null (desarrollo), licencia, texto_version, carpeta_datos, disponibles: {manual, ejemplos, licencias, datos, codigo, problema}: bool}`.
- `POST /api/abrir/{clave}` → `{ok}`: abre en Windows (`os.startfile`) lo que toca a una clave fija, **nunca una ruta ni una dirección de la petición**: `manual` (el PDF de instrucciones), `ejemplos` (la carpeta Ejemplos) y `licencias` (THIRD_PARTY_NOTICES.txt), junto al .exe (en desarrollo, `docs/manual/…pdf`, `ejemplos/` y la raíz del repositorio); `datos` (la carpeta de datos); `codigo` y `problema` (el repositorio, `acerca.REPOSITORIO`, y su página de nueva incidencia con solo la versión escrita) en el navegador de Windows. Clave desconocida o fichero que no está: 404; en preview: 409 (no se abre nada en el PC); si Windows falla: 500. La página no hace peticiones fuera del programa: los enlaces los abre el servidor al pulsarlos.
- `GET /api/estado` → `{listo: bool, error: string | null, descargas: string | null, modulos: [{id, nombre, extensiones}]}`. `descargas`: la carpeta donde se guardan las descargas cuando el lanzador la ha fijado en el perfil de Edge (`"Descargas"`, la del usuario); `null` con otro navegador o en preview (la página da un texto genérico). El modelo del núcleo se carga una vez al arrancar, en segundo plano: mientras `listo` sea `false` la página muestra «Preparando…» y las operaciones que lo necesitan (`analizar`, `anonimizar`, `restaurar`, descargas) responden 503. Si la carga falla, `error` trae el mensaje para la usuaria. `modulos`: los módulos activos en esta edición (ver «Módulos y ediciones»), p. ej. `[{"id": "documentos", "nombre": "Documentos", "extensiones": [".docx", ".txt", ".md"]}]`; la página construye con sus `extensiones` lo que aceptan los selectores de archivo y lo que admite al soltar un archivo. La página lo pide también cada 15 s como señal de vida: con Edge, el lanzador no se apaga mientras le lleguen peticiones (se apaga cuando Edge ha soltado su perfil y lleva 90 s sin ninguna), y si deja de responder dos veces seguidas la página avisa de que el programa se ha cerrado.

### Módulos y ediciones

- Un **módulo** agrupa una familia de formatos: `documentos` (.docx, .txt, .md: lo de toda la API de arriba) y `tablas` (.csv, solo ida: sus peticiones son `/api/tablas/*`, en `docs/contrato-tablas.md`; cuenta como presente cuando `anonimizador.tablas` se puede importar y declara `DISPONIBLE = True`). El registro está en `modulos.py`.
- Qué módulos van activos, por este orden: la opción `--modulos documentos,tablas` del lanzador (desarrollo y preview); si no, el `anonimizador/edicion.json` que mete el empaquetado (`{"edicion", "modulos"}`); si no hay, todos los del código. Un módulo pedido cuyo código no está (o no se declara listo) queda inactivo.
- Ediciones del paquete (`EDICION` al empaquetar): `basica` (por defecto, solo `documentos`; el código de los demás módulos no va dentro) y `completa` (todos).
- Un archivo cuya extensión es de un módulo inactivo se rechaza en `POST /api/analizar` y `POST /api/respuestas` con **415** y `{detail: "Esta versión del programa no abre archivos .csv (tablas)."}`. Los demás formatos desconocidos siguen con su 415 de siempre (.doc, .pdf, otros). Con `tablas` activo, un .csv en esas dos rutas también da 415 (va por `/api/tablas/analizar`).

### Modo tutorial (caja de arena)

- Cabecera `X-Tutorial: 1` en cualquier petición de `/api/...`: el servidor usa un espacio aparte, **solo en memoria**: historial vacío, ajustes por defecto (sin «Siempre tapar» ni modo recordado), y sus propios documentos y respuestas pendientes. Misma API y mismas respuestas; nada llega al historial ni a los ajustes reales, y los ids de un espacio no sirven en el otro (404).
- `POST /api/tutorial` → `{ok: true}`: empieza con un espacio nuevo y vacío (descarta el de un tutorial anterior).
- `DELETE /api/tutorial` → `{ok: true}`: lo descarta al salir. Si se pide algo con la cabecera sin haber empezado, se crea vacío.
- `POST /api/tutorial/respuesta` (solo con la cabecera) — `{informe_id}` de un informe del tutorial → `{texto}`: una respuesta «de la IA» simulada a partir de su texto anonimizado (más larga y más cálida, en markdown sencillo), con todos los sustitutos tal cual salvo uno escrito a propósito de otra manera (con etiquetas, sin su código: `[PERSONA_1]`; con seudónimos, «Carmen O.»), de modo que al restaurarla sale **exactamente un aviso** `deformada` con sugerencia y, con etiquetas, se reconoce el informe por el código. Vale para etiquetas y seudónimos. Sin la cabecera, o con un informe que no es del tutorial, 404.
- La página lo usa desde `tutorial.js` (botón «¿Cómo funciona?» y tarjeta «¿Primera vez?» si el historial real está vacío); el informe de ejemplo se sirve como fichero estático en `/tutorial/informe-ejemplo.docx`. En `localStorage` (`anon-tutorial-hecho`) solo se recuerda que ya se hizo, para no volver a ofrecer la tarjeta.

Datos de uso en `%LOCALAPPDATA%\Anonimizador\` (SQLite). Nunca en la carpeta del programa ni en el repo. El modo preview usa `%LOCALAPPDATA%\Anonimizador-preview\`.
