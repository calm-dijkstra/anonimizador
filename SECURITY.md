# Seguridad

> **English.** Please report vulnerabilities privately through GitHub: *Security* tab → *Report a vulnerability* (private vulnerability reporting). Do not open a public issue. Reports in English or Spanish are welcome. The threat model below explains what is in scope. See also the [privacy policy](PRIVACY.md) and the [code signing policy](CODE_SIGNING_POLICY.md).

## Cómo informar de una vulnerabilidad

Por favor, **no abras un issue público**. Usa el aviso privado de GitHub: pestaña *Security* de este repositorio → *Report a vulnerability*. Solo lo ven los responsables del repositorio y quien lo envía, y desde ahí se puede seguir la conversación y preparar el arreglo.

Ayuda mucho incluir:

- La versión (o el commit) y la edición (básica o completa).
- Los pasos para reproducirlo y qué se consigue (leer datos, ejecutar código, sacar datos del PC…).
- Si hace falta un documento preparado, uno **inventado**. Nunca mandes un informe con datos reales de personas.

Se puede escribir en español o en inglés. No hay plazos de respuesta garantizados, pero los avisos de seguridad van por delante del resto.

## Qué cubre

Entra todo lo que rompa la promesa del programa, que es que **ningún dato sale del PC** y que solo quien lo usa puede ver sus informes. Por ejemplo:

- Cualquier forma de que el programa envíe datos fuera del equipo, o de que otro equipo de la red llegue a él.
- Que una página web abierta en el navegador (u otro origen distinto del programa) pueda leer o modificar informes, el historial o los ajustes a través del servidor local.
- Documentos preparados (.docx, .txt, .md, .csv) que, al abrirlos en el programa, ejecuten código, lean ficheros del equipo, lo cuelguen o lo dejen sin memoria.
- Datos reales que se queden sin tapar por un fallo del programa (no por un fallo de detección que la pantalla de revisión ya enseña), o que aparezcan en el registro de errores, en los nombres de archivo o en los metadatos del documento anonimizado.
- Que la tabla de equivalencias o el historial queden legibles sin cifrar donde no deberían.

No entra:

- Lo que la detección automática no reconozca en un texto concreto: es una limitación conocida y por eso hay que revisar antes de copiar a la IA. Se agradece igualmente como issue normal, con un ejemplo inventado.
- Lo que haga la IA con el texto seudonimizado una vez que el usuario lo pega en ella.
- El modo preview (`--preview`), que es una herramienta de desarrollo: ver abajo.

## Modelo de amenazas

**Lo que se protege:** el contenido de los informes, la tabla de equivalencias (dato real ↔ sustituto) y el historial.

**Cómo:**

- **Sin red.** El programa no hace llamadas de red en tiempo de ejecución: ni descargas (el modelo de lenguaje va dentro), ni telemetría, ni recursos externos en la página (la política de contenido, CSP, no los permite). `tests/test_integracion.py` hace el recorrido completo con las piezas reales y falla si se abre un socket o se resuelve un nombre fuera de `127.0.0.1`.
- **Única conexión posible: las actualizaciones del programa instalado.** Solo con el programa instalado con su `Setup.exe` (Velopack) y una compilación que traiga origen de actualizaciones (`anonimizador/actualizaciones.json`; la de por defecto no lo trae). Entonces, con la ventana ya abierta, el lanzador pide al origen la lista de versiones (`releases.win.json`) y, si hay una más nueva, descarga su paquete; se aplica al cerrar. **No se envía nada más**: ni documentos, ni el historial, ni ajustes, ni datos de uso; la petición solo revela la IP del PC (y lo que cualquier cliente HTTPS manda, como el agente de usuario) a quien aloja el origen, por ejemplo GitHub. Con un origen de tipo carpeta (local o sincronizada) no hay red. Busca al abrir y cada 4 h (con espera creciente tras un fallo). Se apaga con el ajuste «buscar actualizaciones automáticamente» o, para toda una organización, con la directiva `DesactivarActualizaciones` = 1 en `HKLM` (o `HKCU`) `\Software\Policies\Anonimizador`, que manda sobre el ajuste. Respeta el proxy de las variables de entorno (`HTTPS_PROXY`…), no el del sistema. Qué ve GitHub exactamente y el aviso de la primera vez: [PRIVACY.md](PRIVACY.md). Vive en `src/anonimizador/actualizaciones.py`, que solo importa el lanzador (una prueba lo vigila): ni el servidor ni el tratamiento de documentos lo usan, y no se activa nunca sin instalar (desarrollo, zip portable), en el modo preview ni en las pruebas.
- **Servidor local con token.** El servidor escucha solo en `127.0.0.1`, en un puerto libre al azar. Cada arranque genera un token aleatorio (`secrets.token_urlsafe(32)`) que la página manda en la cabecera `X-Token`; sin él, toda la API responde 403 (comparación en tiempo constante). El lanzador pasa el token a la ventana en el fragmento de la URL (`#t=…`), que no se envía al servidor ni aparece en registros. Como el token va en una cabecera propia, una página de otro origen no puede usarlo sin una comprobación CORS previa, que el servidor no concede.
- **Ventana de Edge acotada.** Edge se abre en modo aplicación con un perfil propio y con desactivados la sincronización, el inicio de sesión, la traducción, el corrector en la nube, las extensiones y las tareas de red en segundo plano.
- **Cifrado en reposo.** En el historial (`%LOCALAPPDATA%\Anonimizador\historial.sqlite`), todo lo que lleva datos reales se cifra con DPAPI de Windows en ámbito de usuario. Para reconocer un informe ya anonimizado se usan huellas HMAC con una clave propia, también cifrada. Por defecto los informes se borran a los 30 días.
- **Cabeceras.** `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` y `Cache-Control: no-store` en la API. Tamaño máximo de subida: 25 MB (64 MB para tablas).
- **Registro sin datos.** El registro de accesos está apagado, y el de errores (`registro.txt`) no guarda contenido de los informes.

**Fuera del alcance:** alguien que ya ejecuta código **con la misma cuenta de Windows** en ese PC. DPAPI en ámbito de usuario lo descifra cualquier proceso de esa cuenta, y ese proceso también puede leer la memoria del programa, el perfil de Edge o los documentos originales donde estén. Tampoco se protege frente a un administrador del equipo ni frente a malware ya instalado. El programa protege frente a otras cuentas del PC, otros equipos de la red y páginas web; no frente a un equipo ya comprometido.

**Origen de las actualizaciones:** quien controle el origen configurado (el repositorio de GitHub del proyecto o la carpeta de pruebas) puede hacer llegar código nuevo al programa instalado. Los paquetes se comprueban contra el SHA-256 de la propia lista de versiones, que viene del mismo origen, y aún no van firmados: el origen es de confianza por definición. El código está preparado para exigir paquetes firmados cuando haya firma (`exigir_firma`; hoy, con esa opción, no instala ninguno). Si aplicar una versión falla, Velopack deja la anterior funcionando, y la actualización solo se aplica al cerrar el programa, nunca con él abierto.

**Modo preview (`--preview`):** es para desarrollo. No pide token y usa un puerto fijo (8470 por defecto), así que cualquier proceso del equipo, y una página web mediante *DNS rebinding* (ver abajo), podrían usar su API. Guarda sus datos aparte (`%LOCALAPPDATA%\Anonimizador-preview\`) y solo debe usarse con datos inventados.

## Endurecimiento pendiente

Estado real del código a día de hoy, para que nadie dé por hecho lo que no está:

- **Cabecera `Host` (DNS rebinding): no se comprueba.** En el uso normal lo mitiga el token: una página que consiga resolver su dominio a `127.0.0.1` sigue sin conocerlo, y sin él la API responde 403 (solo podría leer los ficheros estáticos de la página, que no llevan datos). En modo preview no hay token. Está previsto rechazar cualquier `Host` que no sea `127.0.0.1:<puerto>` o `localhost:<puerto>`.
- **XML de los .docx: no se usa `defusedxml`.** Las partes que abre python-docx usan su propio analizador con `resolve_entities=False`. Las demás partes (encabezados, notas, comentarios, propiedades del documento) se abren con el analizador por defecto de lxml (6.x), que no resuelve entidades externas ni accede a la red (`no_network`), pero sí expande entidades internas: la protección frente a la expansión exponencial («billion laughs») depende de los límites de libxml2. Está previsto usar un analizador explícito (`resolve_entities=False`, `no_network=True`, sin DTD) en todas las partes.
- **Tamaño descomprimido de los .docx: sin límite propio.** El límite de 25 MB es del archivo subido; un .docx es un zip y no se comprueba cuánto ocupa descomprimido. Está previsto limitarlo.
- **Firma del ejecutable:** las versiones publicadas (el .exe, el `Setup.exe` y los paquetes de actualización) aún no van firmadas, así que Windows SmartScreen puede avisar al abrirlas. Está previsto firmarlas con SignPath: qué se firma, quién aprueba cada firma y cómo, en la [política de firma de código](CODE_SIGNING_POLICY.md).
