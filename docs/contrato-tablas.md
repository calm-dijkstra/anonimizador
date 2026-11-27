# Contrato del módulo «tablas» (CSV)

Lo que ofrece `anonimizador.tablas` al servidor y a la pantalla. La pantalla validada es la maqueta
`mockup/tablas/` (index.html y maqueta.js): los ids de tipos y reglas son los mismos.

Principio de siempre: **nada sale del PC**. El módulo no abre conexiones ni descarga nada; el único
modelo de lenguaje es el del núcleo (spaCy en local), y solo si el servidor le pasa ese detector.

Estado: **solo ida**. No se guarda tabla de equivalencias ni se restaura. `anonimizar(viaje="vuelta")`
da error; `validar` y `previsualizar` ya entienden `viaje="vuelta"` (Aleatorio no vale, etiquetas con
código), para cuando llegue.

## Piezas

```
src/anonimizador/tablas/
  __init__.py     # API pública; DISPONIBLE = True (lo mira modulos.py)
  api.py          # analizar, previsualizar, anonimizar, catalogo, probar_funcion
  lectura.py      # codificación, separador, comillas, saltos de línea, fila de cabecera; leer y escribir a trozos
  perfil.py       # tipo de cada columna, razón, formato, lo que no encaja, enlaces, valores respetados
  formatos.py     # cifras, fechas, NIF/CIF/NIE, IBAN, teléfonos, patrones de código, «código + descripción»
  reglas.py       # las transformaciones (Motor, Registro), reglas_columnas, validar
  expresion.py    # f(x) de la «función personalizada»: analizador propio, sin eval
  catalogo.py     # TIPOS, reglas de cada tipo (textos de la maqueta), CORTO; tipos propios (propio:<Nombre>)
  detectores.py   # contrato del detector; detector_reglas (sin modelo) y detector_nucleo (el del núcleo, por lotes)
ejemplos/tablas/generar.py   # los dos CSV de ejemplo (inventados); salen a ejemplos/tablas/salida/ (ignorada por git)
tests/tablas/                # pruebas (detector falso, sin spaCy)
src/anonimizador/servidor_tablas.py   # /api/tablas/* (ver «Servidor»); pruebas en tests/test_servidor_tablas.py
src/anonimizador/web/tablas.js        # la pantalla (#v-tab en index.html, dentro de «1. Anonimizar»)
                                      # menú de tipos: «Tus tipos» arriba (× borra, sin confirmar), los del
                                      # programa debajo y «+ Crear tipo «…»» fijo al pie (Intro crea si no hay
                                      # coincidencias); crear uno se lo pone ya a la columna y llama a /recordar
```

## API

```python
from anonimizador import tablas

analisis = tablas.analizar(contenido: bytes, nombre: str = "tabla.csv",
                           detector: Detector | None = None,     # None: detector_reglas (sin modelo)
                           fila_cabecera: int | None = None,     # 1, 2, 3…: fuerza la cabecera (desplegable)
                           semilla: str | None = None,           # None: una al azar (va en el análisis)
                           recordados: dict[str, str] | None = None) -> dict   # clave de columna -> tipo propio

vista = tablas.previsualizar(analisis, reglas: dict | None = None,   # None: analisis["reglas"]
                             viaje: str = "ida", detector=None, codigo: str | None = None) -> dict

trozos = tablas.anonimizar(contenido, analisis, reglas=None, viaje="ida",
                           semilla=None,               # None: la del análisis (así coincide con la vista previa)
                           detector=None) -> Iterator[bytes]
datos = tablas.anonimizar_bytes(...)                   # lo mismo, junto

tablas.validar(analisis, reglas, viaje="ida") -> list[{"columna": int | None, "error": str}]
tablas.reglas_por_defecto(analisis) -> dict
tablas.catalogo(propios: list[str] | None = None)
    -> {"tipos": {id: {"nombre", "prefijo", "reglas": [...], "defecto", "propio"?}}, "propios": [ids],
        "corto": {...}, "funcion_defecto"}
tablas.tipo_propio_catalogo("Proyecto") -> {"id": "propio:Proyecto", "nombre", "prefijo": "PROYECTO", "propio": True, "reglas", "defecto"}
tablas.clave_columna(nombres_de_cabecera, i) -> str | None   # con qué se recuerda el tipo propio de una columna
tablas.prefijo_propio("Centro de coste") -> "CENTRO_DE_COSTE"; tablas.nombre_propio("propio:X") -> "X" | None
tablas.probar_funcion(texto) -> {"ok": True, "aviso": str | None, "invertible": bool} | {"ok": False, "error": str}
```

- `analizar` lee el archivo entero una vez para contar (y otra solo si hay columnas que pueden ir
  juntas). Todo se decide con los valores distintos y sus recuentos, nunca celda a celda.
- `previsualizar` no vuelve a leer el archivo: usa las primeras filas guardadas en el análisis.
  Es barata (milisegundos): se llama cada vez que cambia una regla.
- `anonimizar` comprueba antes de devolver el primer trozo (para que el servidor pueda responder
  con un error y no con un archivo a medias): que `contenido` es el analizado (huella sha256), que
  las reglas valen (`ValueError("Columna C (Horas): No conozco «y». …")`) y pasa el detector por
  los textos en los que hay que buscar. Después escribe a trozos de ~256 KB: sirve tal cual para un
  `StreamingResponse`. Nombre propuesto para la descarga: `analisis["archivo"]["nombre_salida"]`.
- El análisis es JSON puro (se puede guardar en memoria del servidor o mandar a la página). Lleva
  la `semilla` de la que salen el factor, los días y la k ocultos: que no salga del PC (no va en el
  CSV de salida; si la página no la necesita, el servidor puede quitarla al mandarle el análisis).

### Detector (lo que se inyecta)

```python
Detector = Callable[[list[str]], list[list[tuple[int, int, str]]]]
#            textos distintos   -> por cada uno, (inicio, fin, tipo del núcleo)
```

Tipos del núcleo: `PERSONA, CENTRO (empresa/organización), LOCALIDAD, DIRECCION, TELEFONO, CORREO,
DNI, IBAN, NSS, FECHA_NAC, EXPEDIENTE, OTRO` (también valen `ORG`, `LOC`, `PER`). Se le llama **una
vez por análisis y una por exportación**, con la lista de valores distintos que hace falta mirar
(sin repetir; lo ya mirado en el análisis no se vuelve a preguntar).

- `tablas.detector_reglas`: sin modelo (formatos fijos, «Nombre Apellido» con nombre de pila
  conocido, «… S.L.», direcciones). Es el de por defecto.
- `tablas.detector_nucleo(detectar)`: envuelve el `detectar(texto) -> (hallazgos, datos)` del
  núcleo. Junta los textos en lotes de ~20.000 caracteres separados por una línea en blanco y
  reparte los hallazgos (los que cruzan de un valor a otro se descartan). En el servidor:
  `tablas.detector_nucleo(motor.detectar)` con el motor de `cargar_motor_real`.

## Tipos

| id | nombre | reglas (la 1.ª, por defecto) |
|---|---|---|
| `patron` | Código con patrón | `var` solo la parte variable · `ent` entero → etiqueta · `tal` |
| `ident` | Identificador (UUID, correlativo) | `renum` renumerar · `ent` · `tal` |
| `persona` | Persona | `inv` nombre inventado · `etq` · `ini` iniciales · `tal` |
| `org` | Organización (cliente/proveedor) | `inv` nombre inventado (conserva S.L./S.A.) · `etq` · `tal` |
| `nif` | NIF/CIF/NIE | `inv` inventado válido (misma letra) · `etq` · `tal` |
| `iban` | IBAN | `inv` inventado válido (mismo país) · `etq` · `tal` |
| `correo` | Correo | `coh` coherente con el nombre · `etq` · `dom` solo el dominio · `tal` |
| `telefono` | Teléfono | `inv` mismo formato · `etq` · `tal` |
| `direccion` | Dirección / Código postal / Ciudad | `etq` · `inv` inventada · `tal` |
| `fecha` | Fecha | `tal` · `desp` desplazar N días ocultos · `mes` solo mes y año · `anio` solo año |
| `importe` | Importe (moneda) | `tal` · `factor` factor oculto · `funcion` · `rangos` · `tapar` · `aleatorio` |
| `porcentaje` | Porcentaje | como `importe` |
| `cifra` | Cifra (horas, cantidades) | como `importe` |
| `categoria` | Categoría | `tal` · `etq` |
| `sino` | Sí/No | `tal` · `etq` |
| `mixto` | Texto mixto | `buscar` datos dentro · `ent` · `tal` |
| `opdesc` | Código + descripción | código: `var` · `ent` · `tal`; descripción (`regla2`): `etq` · `buscar` · `tal` |
| `libre` | Texto libre | `buscar` · `ent` · `tal` |

| `propio:<Nombre>` | el que ponga la usuaria («Proyecto») | `etq` etiqueta `[PROYECTO_n]` · `inv` nombre inventado («Proyecto 1», «Proyecto 2»…) · `tal` |

**Tipos propios.** El id lleva el nombre dentro (`propio:Proyecto`), así que una regla con un tipo
propio se entiende sola: el módulo no necesita la lista guardada (un tipo borrado de la lista sigue
valiendo en una tabla ya abierta). Nombre: sin caracteres de control, espacios juntos, de 1 a 40
caracteres y con alguna letra o cifra (si no, «Tipo desconocido»). Prefijo de las etiquetas: el
nombre en mayúsculas, sin tildes y con `_` en lugar de espacios y signos (`Centro de coste` →
`CENTRO_DE_COSTE`), siempre, aunque la cabecera diga otra cosa. Dos nombres con el mismo prefijo son
el mismo tipo. Las columnas del mismo tipo propio comparten la numeración (el mismo valor, la misma
etiqueta o el mismo «Proyecto n» en las dos). Con «Tapar juntas», el número sigue al valor de la
columna `a`, como las demás etiquetas. Los valores respetados («Totales») no cambian.

Además, `mano` (cambiar cada valor a mano) vale para cualquier tipo salvo `opdesc`; la pantalla lo
ofrece cuando la columna tiene menos de 10 valores distintos (`reglas_posibles` ya lo trae).
Los textos de cada opción (`t`, `d`) son los de la maqueta; `dis: true` = deshabilitada.

## Reglas (lo que manda la pantalla)

```json
{
  "respetar": ["Totales"],            // valores que no cambian nunca, en ninguna columna (comparación exacta, sin espacios a los lados)
  "no_tapar": ["Lumen"],              // hallados dentro de un texto que el usuario deja (sin distinguir mayúsculas ni acentos)
  "enlaces": [true],                  // por cada analisis.enlaces[k]: «Tapar juntas»
  "columnas": [                       // una por columna (o {"3": {...}}: las que falten, por defecto)
    {"tipo": "categoria", "regla": "tal"},
    {"tipo": "patron", "regla": "var", "piezas": [true, true, false]},   // opcional: fija/variable de cada pieza del patrón
    {"tipo": "opdesc", "regla": "var", "regla2": "etq"},
    {"tipo": "cifra", "regla": "funcion", "funcion": "x * k + 12"},
    {"tipo": "cifra", "regla": "aleatorio", "aleatorio": {"min": 0.05, "max": 412.3, "fijo": true}},
    {"tipo": "categoria", "regla": "mano", "mano": {"A": "Coche 1", "B": ""}},   // vacío: se queda igual
    {"tipo": "org", "regla": "etq", "prefijo": "CLIENTE"},                        // opcional: prefijo de etiqueta (no en personas ni propios)
    {"tipo": "propio:Proyecto", "regla": "inv"}                                   // tipo propio
  ]
}
```

Si se cambia el `tipo` sin dar `regla`, se usa la de por defecto del tipo nuevo. Lo que haga falta
del tipo nuevo sale del análisis (`patron_alternativo`, `formato_alternativo`) o de valores por
defecto (cifra con punto decimal; sin patrón, «se cambian todas las cifras y mayúsculas»).

## Análisis (lo que devuelve `analizar`)

```json
{
  "version": 1,
  "archivo": {"nombre": "horas por operación.csv", "bytes": 16529707, "huella": "sha256…", "filas": 200000,
              "columnas": 8, "codificacion_nombre": "Windows-1252", "nombre_salida": "horas por operación (anonimizado).csv",
              "meta": ["200.000 filas", "8 columnas", "separador «;»", "Windows-1252"],
              "formato": {"codificacion": "cp1252", "separador": ";", "comillas": "minimas", "fin_linea": "\r\n", "salto_final": true}},
  "cabecera": {"fila": 2, "detectada": 2, "opciones": [1, 2, 3],
               "nota": "Detectada sola. La fila 1 parece un título: solo tiene 2 celdas llenas.",
               "notas": {"1": "Ojo: la fila 2 parece la cabecera de verdad (todo texto, nombres de columna).",
                         "2": "Detectada sola. …", "3": "Las filas 1 y 2 no se usarán. La fila 3 ya trae datos."}},
  "columnas": [ … ver abajo … ],
  "enlaces": [{"a": 2, "b": 3, "texto": "cada código tiene siempre la misma descripción", "proporcion": 0.999}],
  "respetar": ["Totales"],
  "vista_previa": {"titulo": [["", "", "", "", "", "", "Indicadores", "Total ALL"]], "cabecera": ["Coche", …],
                   "filas": [[…15 filas de datos, tal cual…]], "primera_fila": 3},
  "semilla": "f0d61670bcce14a5",
  "trozos": {"x6 Metro Norvia": [[9, 15, "CENTRO"]], …},     // lo que vio el detector (para la vista previa)
  "reglas": { …reglas por defecto, misma forma que arriba… }
}
```

Elegir otra fila de cabecera = volver a llamar a `analizar(…, fila_cabecera=n)`. Los números de
fila son registros del CSV desde 1 (una celda con saltos de línea no cuenta como varias filas).

Cada columna:

```json
{"indice": 2, "letra": "C", "nombre": "Project code",            // nombre "" = columna sin nombre
 "tipo": "patron", "tipo_nombre": "Código con patrón", "razon": "99,9 % encaja en PR-####", "confianza": 0.99,
 "alternativas": [{"tipo": "mixto", "puntos": 0.9}],
 "distintos": 64, "filas": 199997, "vacios": 3, "respetados": 0,
 "resumen": "64 valores distintos",          // o «de 0.05 a 412.30», «12.430 valores distintos (uno por fila)»
 "no_encajan": [{"valor": "PR-44A7", "filas": 4, "nota": "no encaja: se tapa entero"},
                {"valor": "(vacío)", "filas": 3, "nota": "en 3 filas: se queda vacío"}],
 "no_encajan_filas": 4,                       // filas que no encajan (sin contar las vacías)
 "valores": null,                             // [[valor, filas], …] si hay ≤ 50 distintos (para «a mano»)
 "mano_sugerido": null,                       // {"A": "Coche 1", …} si hay < 10 distintos
 "prefijo": "PROYECTO", "prefijo_cabecera": "PROYECTO",   // prefijo de etiquetas ([PROYECTO_1])
 "patron": {"texto": "PR-####", "encaje": 0.9999, "piezas": [
     {"d": "PR", "re": "[A-ZÑ]{2}", "fija": true, "sep": false, "opcional": false, "distintos": 1},
     {"d": "-", "re": "\\-", "fija": true, "sep": true, "opcional": false, "distintos": 1},
     {"d": "####", "re": "\\d{4}", "fija": false, "sep": false, "opcional": false, "distintos": 64}]},
 "patron_codigo": null, "prefijo_codigo": null,           // en «opdesc»: patrón y prefijo del código (OP)
 "formato": null, "formato_texto": null, "min": null, "max": null,   // cifras: {"dec","dp","miles","pre","suf","neg"}
 "fecha": null,                                           // fechas: {"orden": "dmy", "formato": {...}, "texto": "dd/mm/aaaa"}
 "hallados": [],                                          // mixto/libre: [{"v": "Lumen", "t": "org", "n": 3120}]
 "regla": "var", "regla2": null,
 "reglas_posibles": [{"v": "var", "t": "Solo la parte variable → …", "d": "…"}, …],
 "reglas_codigo": null, "reglas_descripcion": null,     // en «opdesc», las dos listas
 "recordado": null}                                      // "propio:Proyecto" si se recordó de otro archivo
```

`recordado`: la usuaria le puso ese tipo propio a una columna con la misma clave en otro archivo
(`analizar(…, recordados=…)`). `tipo` sigue siendo el detectado; las reglas por defecto
(`analisis["reglas"]`) ya llevan el recordado con su regla por defecto. Clave de una columna
(`clave_columna`): su cabecera sin mayúsculas, tildes ni signos («PROYECTO.» → `proyecto`). Una
columna sin nombre se recuerda por su posición y las cabeceras de sus vecinas
(`#1|proyecto|horas`); si tampoco tienen nombre, no se recuerda.

`hallados[].t` y los `t` de la vista previa usan los ids de tipo de la tabla más `lugar` y `otro`.

## Vista previa (lo que devuelve `previsualizar`)

```json
{"titulo": [[{"r": ""}, …, {"r": "Indicadores"}, {"r": "Total ALL"}]],
 "cabecera": ["Coche", …],
 "filas": [{"n": 3, "celdas": [
    {"r": "A"},                                                    // no cambia
    {"r": "PR-4548", "s": "PR-2646", "t": "patron"},               // cambia entera
    {"r": "x6 Metro Norvia", "s": "x6 Metro [PROYECTO_1]",         // cambia una parte
     "partes": [{"r": "x6 Metro "}, {"r": "Norvia", "s": "[PROYECTO_1]", "t": "org"}]}, …]}],
 "columnas": [{"indice": 3, "tipo": "mixto", "regla": "buscar", "regla2": null, "cambia": true,
               "corto": "datos dentro", "lider": 2, "error": null, "aviso": null,
               "ejemplo": {"de": "x6 Metro Norvia", "a": "x6 Metro [PROYECTO_1]"},
               "opciones": [ …reglas con el ejemplo de esta columna («Solo la parte variable → PR-2646»)… ],
               "muestras": [["5.50", "19.54"], …]}],             // solo con «funcion»: hasta 3 cifras de muestra
 "cambian": 5, "total_columnas": 8,
 "errores": [{"columna": 7, "error": "No conozco «y». Vale x, k, round, abs, min, max."}]}
```

- «Datos reales» = `r`; «Cómo quedará» = `s` (o `r` si no hay). La rejilla pinta en color lo que lleva `s`.
- Una columna con error se pinta «tal cual» y no deja descargar (`anonimizar` lanza el mismo error).
- En «opdesc» van `opciones_codigo` y `opciones_descripcion` en vez de `opciones`.
- `aviso` de f(x): «No usa x: todas las cifras saldrán iguales.»; con ida y vuelta, Aleatorio pasa a
  factor con «Con «Ida y vuelta» no vale Aleatorio: ahora se multiplica por un factor oculto.»
- Las etiquetas se numeran por orden de aparición, fila a fila y de izquierda a derecha, con las
  filas de título primero: la vista previa coincide con las primeras filas del archivo descargado.

## Comportamiento que hay que saber

- **Determinista dentro de una pasada.** Todo sale de la semilla del análisis: el mismo valor da
  siempre el mismo sustituto; dos valores distintos, sustitutos distintos (se evitan choques).
  Otra semilla, otros sustitutos.
- **Coherencia entre columnas.** Una persona tiene el mismo nombre inventado (o etiqueta, o
  iniciales: el estilo de la columna de personas) en su columna y dentro de los textos; una empresa,
  igual; un teléfono, igual. Las etiquetas de persona son siempre `[PERSONA_n]`.
- **Columnas que van juntas** (`enlaces`, dependencia funcional en ≥ 98 % de las filas: código ↔
  descripción, proveedor ↔ CIF, responsable ↔ correo). Con «Tapar juntas», la columna `b` se tapa
  según el valor de `a`: el CIF inventado es uno por proveedor, el correo se hace con el nombre
  inventado de su responsable y el dominio de la empresa inventada de la fila
  (`marta.vallejo@empresa-alfa.es`; los dominios genéricos, como gmail.com, se quedan), y lo que el
  detector encuentre de empresa o lugar en una descripción enlazada pasa a la etiqueta del código
  (`(12+6) x8 Tranvía [PROYECTO_1]`, como en la maqueta).
- **Valores respetados.** Se detectan solos los marcadores de subtotal («Totales», «Total», «Suma»,
  «Total general»…). No cambian en ninguna columna; el resto de su fila sí.
- **Filas de título** (encima de la cabecera): se escriben tal cual, salvo lo que el detector
  encuentre dentro (un nombre, un teléfono…), que se tapa como en un texto libre. La fila de
  cabecera se escribe siempre tal cual (también si se le ha puesto nombre a una columna sin nombre:
  ese nombre es solo para la pantalla).
- **Lo que no encaja** en el tipo: código sin el patrón → etiqueta entera; NIF/IBAN sin control
  válido → etiqueta; fecha que no se entiende → etiqueta (si la regla cambia fechas); número de
  serie de Excel → se lee como fecha y sale en el formato de la columna; cifra con la otra
  convención («5,50» en una columna de punto) → se lee igual y sale con el formato de la columna;
  cifra ilegible → `[CIFRA]` / `[IMPORTE]` / `[PORCENTAJE]` (si no tiene ninguna cifra, se queda); «opdesc» sin código → se trata
  como descripción; vacío → vacío.
- **Cifras.** Siempre salen con el formato de su columna (decimales, separadores, símbolo y su
  posición, negativos). Factor oculto: uno para todo el archivo (mantiene proporciones también entre
  columnas). k: una por columna. Función que no se puede calcular (÷0…) → `[CIFRA]` (o el del tipo). Aleatorio: entre
  `min` y `max` (por defecto, los de la columna); `fijo` = el mismo valor da el mismo aleatorio.
  Rangos: los tramos de la maqueta (`catalogo.TRAMOS`).
- **Fechas.** Mismo formato de entrada (dd/mm/aaaa, aaaa-mm-dd con hora, «3 de febrero de 2025»,
  «03-feb-2025»…). `desp`: todas se mueven los mismos N días (de 9 a 75, adelante o atrás).
- **Formato del archivo.** Misma codificación (con BOM si lo tenía), separador, comillas (todas o
  solo donde hace falta), saltos de línea y salto final; las filas más cortas o más largas se
  quedan como estaban. Con reglas «tal cual» en todo (y nada detectado en las filas de título), la
  salida es idéntica byte a byte.
- **Rendimiento** (este PC, 200.000 filas × 8 columnas, 16,5 MB, detector falso): análisis ≈ 1,4 s,
  vista previa ≈ 1 ms, exportación ≈ 1,2 s. Con el detector real, ver «Servidor».

## Servidor (`src/anonimizador/servidor_tablas.py`)

Mismo token (`X-Token`) y cabeceras de seguridad que el resto de `/api/*`. Si el módulo no va en la
edición, todo responde 415 («Esta versión del programa no abre archivos .csv (tablas).») y el
paquete `anonimizador.tablas` ni se importa. Un `.csv` mandado a `/api/analizar` o a
`/api/respuestas` da 415: las tablas van por aquí.

| Petición | Qué hace |
|---|---|
| `POST /api/tablas/analizar` | Cuerpo = el archivo tal cual (`?nombre=…&fila_cabecera=n`, opcional) o multipart (`archivo`, `fila_cabecera`). → `{tabla_id, analisis, vista, catalogo}` |
| `POST /api/tablas/{id}/cabecera` | `{fila: n}`: vuelve a analizar el mismo archivo con otra fila de cabecera (misma semilla, mismo id). Misma respuesta |
| `POST /api/tablas/{id}/previsualizar` | `{reglas, viaje: "ida"}` → la «Vista previa» de arriba |
| `POST /api/tablas/{id}/descargar` | `{reglas, viaje: "ida"}` → el CSV a trozos (`StreamingResponse`), `text/csv; charset=` la del original, `Content-Disposition` con `filename*=UTF-8''…` («horas por operación (anonimizado).csv») |
| `POST /api/tablas/probar-funcion` | `{texto}` → `probar_funcion` |
| `GET /api/tablas/tipos` | → `{propios: [tipo_propio_catalogo(…), …]}` (en orden de creación) |
| `POST /api/tablas/tipos` | `{nombre}` → `{tipo, propios}`: crea un tipo propio |
| `DELETE /api/tablas/tipos?nombre=…` | Lo borra (sin mayúsculas, tildes ni signos) y olvida sus columnas → `{propios}`. Si no estaba, igual |
| `POST /api/tablas/{id}/recordar` | `{columna: i, tipo}`: si `tipo` es propio (y está guardado), se recuerda para esa clave de columna; si es otro o `null`, se olvida lo que hubiera → `{recordado: bool}` |

- `analisis` va **sin `semilla` ni `trozos`**: la semilla (de la que salen el factor, los días y la
  k ocultos) no sale nunca hacia la página; los trozos solo los usa el servidor. `vista` es la de
  las reglas por defecto y `catalogo` el de `tablas.catalogo()` (el menú de tipos).
- El archivo y su análisis se guardan solo en memoria (`TablaPendiente` en un `Caducable`): caducan
  a las 3 h y hay como mucho 3 a la vez (cada una lleva el archivo entero). Caducada: 404 «Esta
  tabla ya no está cargada. Vuelve a abrir el archivo.» **Solo ida:** nada va al historial (ni
  tabla de equivalencias ni copia del archivo); `viaje: "vuelta"` → 422 «todavía no está disponible».
- La página manda el archivo como cuerpo tal cual, no en multipart: así no pasa por el temporal en
  disco que Starlette usa para las subidas de más de 1 MB.
- Tope de subida propio: **64 MB** (`MAX_SUBIDA_TABLAS`; el de documentos sigue en 25 MB). Más: 413
  «La tabla es demasiado grande (máximo 64 MB).»
- Detector: `detector_nucleo(motor.detectar)` con la lista «tapar siempre» de los ajustes. Analizar,
  otra cabecera y descargar esperan al motor como los documentos (503 «El programa todavía se está
  preparando…»); `previsualizar` no lo necesita (usa lo que vio el detector al analizar).
- **Tipos propios** (`tipos` y `columnas` recordadas): en el historial (`Historial.tipos_tabla()` /
  `cambiar_tipos_tabla(cambio)`), cifrados con DPAPI como los ajustes pero en su propia clave de
  `meta` (`tablas`), para que `PUT /api/ajustes` (la página manda los ajustes enteros) no los pise
  con una copia vieja. Borrar el historial no los toca. Como mucho 100 tipos y 500 columnas
  recordadas (se olvidan las que hace más que no se usan). En el tutorial (`X-Tutorial: 1`) van a la
  caja de arena. Al analizar (y al cambiar la cabecera) se pasan a `analizar(…, recordados=…)` y el
  `catalogo` de la respuesta trae los tipos propios. 422 al crear, en español: «Escribe el nombre
  del tipo.», «El nombre es demasiado largo: como mucho 40 letras.», «El nombre tiene que llevar
  alguna letra o cifra.», ««Fecha» ya está en la lista de tipos: elígelo ahí.», «Ya tienes un tipo
  «Proyecto».», «Ya tienes 100 tipos propios: borra alguno antes de crear otro.»; al recordar,
  «Esa columna no está en la tabla.».
- Errores: 400 vacío, 415 no es .csv, 422 no se puede leer / reglas que no casan / regla con error
  al descargar (el mensaje del módulo, «Columna C (Horas): …»), siempre en español y sin el archivo
  a medias (las reglas se comprueban antes del primer trozo).

**Medido con el detector real** (spaCy, este PC, preview y `httpx`): «pedidos a proveedores.csv»
(1,8 MB, 12.430 filas): análisis 1,6 s, vista previa 12 ms, descarga 5,9 s (casi todo, el detector
sobre los ~2.100 comentarios distintos, ~2,7 ms cada uno). «horas por operación.csv» (16,5 MB,
200.000 filas): análisis 2,8 s, vista previa 5 ms, descarga 1,3 s. El análisis ya pasa por el
detector como mucho 200 valores distintos por columna de texto (`MUESTRA_DETECTOR`, los más
repetidos) más las filas de la vista previa; la descarga mira todos los distintos de las columnas
con «buscar». Así el análisis no crece con los comentarios; la descarga sí, linealmente.

## Ejemplos

`uv run python ejemplos/tablas/generar.py [--salida CARPETA]` deja en `ejemplos/tablas/salida/`
(ignorada por git) «horas por operación.csv» (200.000 filas, Windows-1252) y «pedidos a
proveedores.csv» (12.430 filas, UTF-8), con datos inventados como los de la maqueta.
