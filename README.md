# Anonimizador

Programa para Windows que seudonimiza informes (Word, .txt, .md) antes de pasarlos a una IA como ChatGPT y, cuando la IA responde, devuelve los datos reales a la respuesta. Está pensado para profesionales de servicios sociales que redactan informes con nombres, DNI, direcciones, teléfonos o expedientes de las personas que atienden y quieren apoyarse en una IA sin entregarle esos datos. Todo se hace en el propio PC.

> **English.** Anonimizador is a portable Windows tool, in Spanish, that pseudonymizes social-services reports (Word, .txt, .md) locally before they are pasted into an AI chatbot, and restores the real data into the AI's reply. Nothing leaves the PC: a local server bound to 127.0.0.1 with a per-launch token, no network calls at runtime (the only exception is the optional update check of the installed version, which requests nothing but the list of versions from the configured feed), and an integration test that fails if any socket is opened outside 127.0.0.1. Licensed under GPL-3.0-or-later. See [SECURITY.md](SECURITY.md) to report a vulnerability.

[Code signing policy](CODE_SIGNING_POLICY.md) · [Privacidad](PRIVACY.md) · [Seguridad](SECURITY.md)

## Privacidad: ningún dato sale del PC

Es la promesa del programa y el código está hecho para cumplirla:

- **Servidor solo local.** El programa es un pequeño servidor web que escucha únicamente en `127.0.0.1` (no es accesible desde otros equipos de la red), en un puerto libre elegido al azar y con un **token aleatorio nuevo en cada arranque**: sin ese token, la API responde 403.
- **Sin llamadas de red.** No descarga nada al arrancar (el modelo de lenguaje en español, `es_core_news_md`, va dentro), no tiene telemetría ni usa recursos de Internet (CDN, fuentes, etc.).
- **Única excepción: las actualizaciones del programa instalado.** Solo si se ha instalado con el `Setup.exe` y la compilación trae un origen de actualizaciones, el programa pide a ese origen la lista de versiones (y, si hay una nueva, la descarga). No envía nada más: ni documentos, ni el historial, ni datos de uso. Quien aloja el origen (por ejemplo GitHub) ve la IP del PC, como con cualquier descarga. Lo hace el lanzador, en segundo plano, nunca el servidor que trata los documentos; la versión portable (zip), el modo preview y las pruebas no lo hacen nunca. Con un origen de tipo carpeta (una carpeta del propio PC o sincronizada) no hay conexión de red. Qué ve GitHub, el aviso de la primera vez y cómo apagarlo: [Privacidad](PRIVACY.md).
- **Comprobado en las pruebas.** `tests/test_integracion.py` hace el recorrido completo con las piezas reales (modelo incluido) vigilando la red: falla si se abre algún socket o se resuelve algún nombre fuera de `127.0.0.1`.
- **La ventana es Edge en modo aplicación**, con un perfil propio y con desactivado lo que manda texto a servicios externos (traducción, corrector en la nube, sincronización, inicio de sesión, sugerencias de búsqueda). Si no hay Edge, se abre el navegador por defecto y la página lo avisa.
- **Lo que se guarda, cifrado.** El historial (para poder restaurar las respuestas) vive en `%LOCALAPPDATA%\Anonimizador\`, nunca en la carpeta del programa. Todo lo que lleva datos reales se cifra con DPAPI de Windows: otro usuario del PC, o una copia del fichero en otra máquina, no puede leerlo. Por defecto se borra a los 30 días (ajustable en Ajustes › Historial).

Lo que el programa **no** hace por ti: la detección es automática y puede fallar. Antes de copiar el texto a la IA hay que revisar lo que se tapa (la pantalla lo enseña y permite tapar más a mano). Y seudonimizar no es anonimizar: con la tabla de equivalencias los datos se pueden recuperar, así que siguen siendo datos personales a efectos del RGPD.

Para informar de un problema de seguridad: [SECURITY.md](SECURITY.md).

## Cómo conseguirlo

Descarga el `.zip` de la última versión en la página de versiones (*Releases*) de este repositorio. Es portable: se descomprime y se abre `Anonimizador.exe`, sin instalar ni permisos de administrador. Dentro van unas instrucciones en PDF y unos archivos de ejemplo para practicar.

Hay también un instalador de un clic (`Anonimizador-X.Y.Z-Setup.exe`, en pruebas): se instala para el usuario, sin administrador ni preguntas, deja accesos directos «Anonimizador» en el escritorio y en el menú Inicio y, si la compilación trae un origen de actualizaciones, se actualiza solo (ver «Privacidad» arriba y «Instalador con actualizaciones» abajo). La versión, con su fecha de compilación, está en Ajustes (el engranaje de arriba) › Acerca de.

Qué se firma y cómo se aprueba cada versión: [Code signing policy](CODE_SIGNING_POLICY.md). Qué se conecta a internet (solo la búsqueda de versiones nuevas del programa instalado) y cómo desactivarlo: [Privacidad](PRIVACY.md).

## Cómo funciona

1. **Anonimizar.** Eliges o arrastras el informe. El programa detecta nombres, direcciones, localidades, DNI/NIE, teléfonos, correos, fechas de nacimiento, expedientes, centros, IBAN y números de la Seguridad Social, y enseña el documento con lo que va a tapar. Tú decides qué se queda, qué se tapa y cómo:
   - **Etiquetas numeradas** (`[K7Q-PERSONA_1]`): la opción más segura para restaurar. El código de 3 caracteres identifica el informe.
   - **Nombres inventados** (del mismo sexo, calles inventadas): se lee con naturalidad y la IA corrige mejor.

   Luego copias el texto o descargas el documento anonimizado (un Word conserva su formato) y se lo pasas a la IA.
2. **Restaurar.** Pegas o subes la respuesta de la IA. El programa reconoce de qué informe viene (por el código o, si la IA lo ha quitado, por parecido), devuelve los datos reales y avisa de lo que la IA haya cambiado para que lo confirmes.
3. **Historial.** Los informes anonimizados se pueden buscar y borrar. Si vuelves a anonimizar uno ya hecho, el programa lo reconoce y ofrece usar las mismas sustituciones.

El botón «¿Cómo funciona?» abre un recorrido guiado con un informe inventado, en una caja de arena que no guarda nada.

## Desarrollo

Python 3.12 con [uv](https://docs.astral.sh/uv/). Piezas: FastAPI + uvicorn (servidor), spaCy + Presidio + reglas propias (detección), python-docx/lxml (Word), una página en HTML/JS sin dependencias externas. El contrato entre piezas está en `docs/contrato.md` (y `docs/contrato-tablas.md` para el módulo de tablas).

- Pruebas: `uv run pytest` (incluye `tests/test_integracion.py`, de punta a punta con las piezas reales y vigilando que no se abre ningún socket fuera de 127.0.0.1). GitHub Actions las pasa en Windows en cada push y *pull request* a `main` (`.github/workflows/pruebas.yml`).
- Arrancar como el usuario final (Edge en modo aplicación, puerto y token nuevos): `uv run anonimizador`.
- Cada informe lleva un código de 3 caracteres delante de sus etiquetas (`[K7Q-PERSONA_1]`): al restaurar, dice sin dudas de qué informe viene la respuesta; si la IA lo quita, se busca por parecido (ver `docs/contrato.md`).
- Con la ventana del programa (Edge), las descargas van siempre a la carpeta Descargas del usuario (el lanzador lo fija en su perfil de Edge) y la página dice dónde se ha guardado cada archivo.
- Modo tutorial: botón «¿Cómo funciona?» (recorrido guiado con un informe inventado, en una caja de arena que no guarda nada; ver `docs/contrato.md`).
- Maquetas de diseño: `mockup/` (la principal, `mockup/index.html`).
- Instrucciones en PDF (`docs/manual/`): mínimas (el concepto, ponerlo en marcha paso a paso, el tutorial y unos cuidados); el funcionamiento detallado se aprende con el tutorial. Se rehacen con `uv run --with pymupdf python docs/manual/generar.py`.
- `ejemplos/`: un informe y una respuesta de la IA inventados para practicar con «Etiquetas numeradas». Se rehacen con `uv run python ejemplos/generar.py` (también el informe del tutorial, `web/tutorial/informe-ejemplo.docx`); `tests/test_tutorial.py` avisa si dejan de cuadrar con el núcleo.

### Empaquetar

Hay dos ediciones, según los módulos que lleva (ver «Módulos y ediciones» en `docs/contrato.md`):

```
uv run pyinstaller empaquetar.spec --noconfirm --clean
$env:EDICION='completa'; uv run pyinstaller empaquetar.spec --noconfirm --clean
```

- **Básica** (la primera línea, por defecto; la que se publica): solo el módulo de documentos (Word, .txt, .md); el código de los demás módulos no va dentro. Deja `dist/Anonimizador/Anonimizador.exe` (carpeta portable, sin consola) y `dist/Anonimizador.zip`: se descomprime y se hace doble clic en `Anonimizador.exe`, sin instalar ni permisos de administrador.
- **Completa** (la segunda, en PowerShell): todos los módulos. Deja `dist/Anonimizador completo/` (el .exe se sigue llamando `Anonimizador.exe`) y `dist/Anonimizador completo.zip`. `$env:EDICION` dura lo que la ventana de PowerShell: para volver a la básica, `$env:EDICION='basica'` o una ventana nueva.
- La edición va dentro como `anonimizador/edicion.json`.
- Lleva dentro el modelo `es_core_news_md`: no descarga nada al arrancar.
- Junto al .exe van el manual en PDF, `Ejemplos\` (los archivos de `ejemplos/` sin el script), `LICENSE` y `THIRD_PARTY_NOTICES.txt`.
- `THIRD_PARTY_NOTICES.txt` (licencias de todo lo de terceros que va dentro) se rehace con `uv run python empaquetado/licencias.py` cuando cambia `uv.lock`; lee solo los metadatos instalados, sin descargar nada.
- Icono: `empaquetado/Anonimizador.ico` (se regenera desde `web/icono.svg` con `empaquetado/icono.py`, solo si cambia).

### Instalador con actualizaciones (Velopack)

`empaquetado/publicar.py` hace el paquete de la edición básica y, con [Velopack](https://docs.velopack.io) (`vpk pack`), el `Setup.exe` de un clic y los paquetes de actualización (completo y delta) con su lista de versiones (`releases.win.json`).

Requisitos, una vez por PC, por usuario y sin administrador (no se toca el PATH):

```
# .NET 8 SDK en %LOCALAPPDATA%\Microsoft\dotnet, con el script oficial de Microsoft
Invoke-WebRequest https://dot.net/v1/dotnet-install.ps1 -OutFile $env:TEMP\dotnet-install.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File $env:TEMP\dotnet-install.ps1 -Channel 8.0 -InstallDir "$env:LOCALAPPDATA\Microsoft\dotnet" -NoPath
# vpk, de la misma versión que el paquete velopack de uv.lock (queda en %USERPROFILE%\.dotnet\tools)
$env:DOTNET_ROOT="$env:LOCALAPPDATA\Microsoft\dotnet"; $env:DOTNET_ADD_GLOBAL_TOOLS_TO_PATH='false'; $env:DOTNET_CLI_TELEMETRY_OPTOUT='1'
& "$env:LOCALAPPDATA\Microsoft\dotnet\dotnet.exe" tool install -g vpk --version 1.2.161
```

Compilar (publicar.py ya pone `DOTNET_ROOT` y llama a vpk por su ruta):

```
uv run python empaquetado/publicar.py --version 0.1.0                       # sin actualizaciones (la de por defecto)
uv run python empaquetado/publicar.py --version 0.1.1 --origen carpeta --ubicacion "%OneDrive%\INTERCAMBIO\anonimizador-actualizaciones" --anterior dist/velopack-0.1.0
uv run python empaquetado/publicar.py --version 0.2.0 --origen github --ubicacion https://github.com/<cuenta>/<repo> --anterior <carpeta con la versión anterior>
```

- Deja en `dist/velopack-<versión>/` (o `--salida`) `Anonimizador-<versión>-Setup.exe`, `AnonimizadorApp-<versión>-full.nupkg`, el `-delta.nupkg` si se le da `--anterior` (la carpeta con las versiones ya publicadas), `releases.win.json` y `assets.win.json`. Publicar una versión es copiar esos ficheros al origen (con una carpeta); las de GitHub las publica GitHub Actions (ver «Publicar una versión» abajo).
- **El packId es `AnonimizadorApp`, a propósito.** Velopack instala en `%LOCALAPPDATA%\<packId>\` y al desinstalar borra esa carpeta; los datos del programa (historial cifrado, perfil de Edge, registro) viven en `%LOCALAPPDATA%\Anonimizador\` y la desinstalación no los toca. El nombre visible (accesos directos, «Aplicaciones instaladas») sí es «Anonimizador».
- **El origen de las actualizaciones se fija al compilar** (`--origen` y `--ubicacion`): va dentro como `anonimizador/actualizaciones.json` y las `%VARIABLES%` se expanden en el PC donde corre. Sin `--origen` (o con `uv run pyinstaller empaquetar.spec`) va `{"origen": null}` y el programa no busca nada. Tipos: `carpeta` (ruta local o sincronizada, sin red) y `github` (los *Releases* de un repositorio público). No se admite un servidor web cualquiera a propósito: el origen web genérico de Velopack añade a la petición la versión instalada y un identificador propio de cada instalación; el de GitHub solo pide la lista de *Releases* y sus ficheros.
- **Cómo se actualiza** (`src/anonimizador/actualizaciones.py`): solo instalado con `Setup.exe`. Lo primero que hace el .exe es `velopack.App().run()` (en `empaquetado/arranque.py`), que atiende los avisos de instalación, actualización y desinstalación.
  - **Nunca interrumpe.** Con la ventana abierta solo busca y descarga; la versión nueva queda pendiente. Lo último del cierre (con el servidor ya parado) es lanzar `Update.exe` para aplicarla, sin reiniciar; la siguiente vez que se abre ya es la nueva. No antes, a propósito: `Update.exe apply` espera como mucho 60 s a que termine el programa y luego cierra a la fuerza todo lo que corre desde la carpeta de instalación (en el código de Velopack, `shared::operation_wait` y `force_stop_package`). Si se abre el programa justo mientras `Update.exe` aplica una versión, no arranca (lo cerraría): deja a un PowerShell oculto esperando a que termine y entonces lo abre.
  - **Si falla al aplicar, sigue la versión anterior.** Velopack descomprime la nueva aparte, mueve `current\` a una copia, pone la nueva en su sitio y, si eso falla, devuelve la anterior (`replace_current_dir` en `apply_windows_impl.rs`). En el arranque siguiente el registro dice si se aplicó o si sigue la anterior.
  - **Cuándo busca:** a los 20 s de abrir la ventana y luego cada 4 h mientras siga abierta. Tras un fallo, vuelve a probar a los 15 min, 30, 60… hasta 4 h; nunca en bucle. Si ya hay una descargada, no busca más en esa sesión.
  - **Cómo se apaga:** el ajuste `buscar_actualizaciones` (en los ajustes del historial; por defecto, sí) apaga la búsqueda automática; «Buscar ahora» sigue funcionando. La directiva de la organización `DesactivarActualizaciones` = 1 (DWORD) en `HKLM\Software\Policies\Anonimizador` (equipo) o en `HKCU\…` (usuario) lo apaga todo, también «Buscar ahora», y manda sobre el ajuste. El programa solo la lee.
  - **Para una futura pantalla de Ajustes** (aún sin pantalla): `GET /api/actualizaciones` da `disponible`, `gestionado` («equipo», «usuario» o nada: «Lo gestiona tu organización»), `automatico`, `estado` (`sin_comprobar`, `buscando`, `descargando`, `al_dia`, `lista` para instalar al cerrar, `error` o `no_disponible`), `ultima_comprobacion`, `version_actual`, `version_nueva`, `notas_nueva` y `novedades` (las de la versión que corre). `POST /api/actualizaciones/buscar` es «Buscar ahora». El ajuste se cambia con `PUT /api/ajustes {"buscar_actualizaciones": false}`. El servidor no importa el módulo de actualizaciones: el lanzador le pasa el objeto.
  - **Novedades:** `CHANGELOG.md` (formato Keep a Changelog, versiones SemVer). Va dentro del paquete y `publicar.py` pasa la sección de la versión a Velopack (`--releaseNotes`), así el programa ve las de la versión nueva antes de instalarla. Sin sección para la versión, `publicar.py` no publica (salvo `--sin-notas`, para pruebas).
  - **Integridad y firma:** Velopack comprueba el SHA-256 de cada paquete descargado con el de la lista de versiones. Eso no prueba quién lo hizo: hace falta firmar (previsto, p. ej. con SignPath). El hueco está preparado: `publicar.py --exigir-firma` (o `"exigir_firma": true` en `actualizaciones.json`) hace que el programa solo instale paquetes con firma válida (`firma_valida()`); mientras esa comprobación no esté hecha, con la opción puesta no instala ninguno (falla cerrado).
  - **Red:** solo la lista de versiones y los paquetes, sin identificadores. Respeta el proxy de las variables `HTTPS_PROXY` / `HTTP_PROXY` / `ALL_PROXY` / `NO_PROXY` (lo que lee ureq, la biblioteca HTTP de Velopack); el proxy del sistema (configuración de Windows o PAC) no.
  - **Registro:** cada paso (busca, al día, descarga, aplicada al cerrar, aplicada o no al arrancar, fallos, apagadas por ajuste o directiva) queda en `registro.txt`, nombrando el origen por su tipo, sin rutas ni datos.
- Probar una sesión larga sin ventana ni servidor (opción oculta, solo instalado): `--simular-sesion 200` busca y descarga como al abrir el programa, sigue vivo 200 s diciendo si hay algo pendiente y aplica al terminar, como al cerrar.
- Comprobarlo sin abrir la ventana: `& "$env:LOCALAPPDATA\AnonimizadorApp\current\Anonimizador.exe" --comprobar-actualizaciones` escribe la versión instalada y lo que encuentra (y, si hay una nueva, la descarga y la deja para cuando termine).
- Instalar sin preguntas ni abrir el programa (para probar): `Anonimizador-X.Y.Z-Setup.exe --silent`. Desinstalar: desde «Aplicaciones instaladas» o `& "$env:LOCALAPPDATA\AnonimizadorApp\Update.exe" uninstall --silent`.
- El `Setup.exe` no va firmado: SmartScreen avisa la primera vez («Más información» → «Ejecutar de todas formas»). La firma con SignPath está preparada y apagada: ver [docs/firma.md](docs/firma.md).

### Publicar una versión (GitHub Actions)

Las versiones de GitHub ya no se compilan a mano: las compila y publica `.github/workflows/publicar.yml` desde la etiqueta, en un runner de GitHub (así se puede comprobar de qué código sale cada binario, que es lo que pide SignPath Foundation para firmar).

1. Subir la versión en `pyproject.toml` (y `uv lock`), y pasar la sección `## [Sin publicar]` de `CHANGELOG.md` a `## [X.Y.Z] - AAAA-MM-DD`.
2. Commit en `main`, etiqueta y push: `git tag vX.Y.Z` y `git push origin main vX.Y.Z`.
3. El workflow comprueba que la etiqueta es la de `pyproject.toml`, que `CHANGELOG.md` tiene su sección y que `velopack` de `uv.lock` es el de `pyproject.toml`; pasa las pruebas; instala .NET 8 y vpk de esa misma versión; compila con `publicar.py` (origen `github`, delta contra el último *Release* con `vpk download github`); firma si SignPath está configurado; comprueba el juego exacto de ficheros (`empaquetado/release.py activos`) y genera atestaciones de procedencia del `Setup.exe` y del paquete completo.
4. Crea el *Release* como borrador con las notas de `CHANGELOG.md`, la nota de descarga y el enlace a la *Code signing policy*; sube `Anonimizador-X.Y.Z-Setup.exe`, los `.nupkg` de esa versión, `releases.win.json`, `assets.win.json` y `RELEASES`; comprueba que en GitHub están justo esos y con el mismo SHA-256, y solo entonces lo publica. Los programas instalados no ven un borrador. Si se repite con el *Release* ya publicado, no hace nada; nunca reescribe uno publicado.

- **Ensayo sin publicar:** *Actions › Publicar versión › Run workflow*. Deja lo compilado como artefacto del workflow. La versión tiene que ser nueva (el delta se hace contra el último *Release*): si `pyproject.toml` aún tiene la publicada, se pone otra en «version».
- **Comprobar de dónde sale un fichero descargado:** `gh attestation verify Anonimizador-X.Y.Z-Setup.exe -R calm-dijkstra/anonimizador`.
- `publicar.py` sigue sirviendo a mano (y para un origen de tipo carpeta); con `--solo-pyinstaller` / `--sin-pyinstaller` se parte en dos para firmar el `.exe` entre medias.

### Modo preview (para probarlo desde otro aparato)

```
uv run anonimizador --preview --puerto 8470
```

- No abre Edge: escucha solo en `http://127.0.0.1:8470/` hasta Ctrl+C.
- No pide token (solo en este modo; el arranque normal lo sigue exigiendo). Para verlo desde otro aparato hay que publicarlo con un proxy de una red privada que ya controle quién entra; nunca directamente en Internet. Úsalo solo con datos inventados.
- Como el programa normal, solo atiende peticiones cuya cabecera `Host` sea `127.0.0.1:<puerto>` o `localhost:<puerto>` (contra DNS rebinding); el preview admite además los nombres de la red privada (`*.ts.net`). Si el proxy lo sirve con otro nombre: `--host <nombre>` (repetible; `.dominio` admite sus subdominios).
- Guarda sus datos aparte, en `%LOCALAPPDATA%\Anonimizador-preview\`, para no mezclarlos con los de uso real.
- Módulos: por defecto, todos los que existen en el código; para probar como una edición concreta, `--modulos documentos` (o `--modulos documentos,tablas`). Sirve también sin `--preview`.
- Tablas (CSV): con el módulo activo, en «1. Anonimizar» se elige o se arrastra un `.csv` y sale la pantalla de tablas (tipo y regla por columna, con tipos propios como «Proyecto» que se guardan y se recuerdan por columna; vista previa, descarga del CSV anonimizado). Solo ida: no se guarda nada en el historial. Ejemplos inventados: `uv run python ejemplos/tablas/generar.py` (salen a `ejemplos/tablas/salida/`). Contrato: `docs/contrato-tablas.md`.

## Licencia

GNU General Public License v3.0 o posterior (`GPL-3.0-or-later`): ver [LICENSE](LICENSE). El modelo de spaCy que va dentro (`es_core_news_md`) también es GPL 3.0. Las licencias del resto de componentes de terceros están en [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt).
