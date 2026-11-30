# Privacidad

> **English summary (Privacy policy).** The Anonimizador works entirely on your PC. Your documents, the history and the substitution tables never leave it. There is no telemetry, no analytics and no crash reporting. The only network traffic is the update check of the **installed** version (`Setup.exe`): about 20 seconds after the window opens and then every 4 hours while it stays open, it asks the GitHub API for the list of releases of `calm-dijkstra/anonimizador` and, if there is a newer version, downloads it from GitHub. GitHub sees your IP address, the time, which files are requested and the HTTP library's default user agent (`ureq/<version>`); no document content, no settings and no installation or user identifier is sent (Velopack keeps a random local id in a `.betaId` file, but its GitHub source does not send it). GitHub's handling of that data is covered by the [GitHub General Privacy Statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement). The portable `.zip` version never connects. A one-time notice on first run says so, and the check can be turned off in *Ajustes › Actualizaciones* or, for a whole organisation, with the registry policy `DesactivarActualizaciones = 1` under `HKLM` or `HKCU\Software\Policies\Anonimizador`.

## Lo que nunca sale del PC

- **Los documentos** que abres, el texto anonimizado y el restaurado.
- **El historial** y las **tablas de equivalencias** (dato real ↔ sustituto). Se guardan solo en `%LOCALAPPDATA%\Anonimizador\`, cifrados con DPAPI de Windows, y se borran solos pasado el plazo elegido en Ajustes › Historial (30 días por defecto).
- **Los ajustes** y el **registro de errores** (`registro.txt`, que no guarda contenido de los informes).

El programa no tiene **telemetría**, ni **analítica**, ni **informes de errores** automáticos, ni cuentas de usuario. La página del programa no carga nada de internet (ni fuentes, ni scripts, ni imágenes) y la ventana es Edge con un perfil propio y con desactivado lo que manda datos fuera (sincronización, inicio de sesión, traducción, corrector en la nube, informes de fallos, tareas de red en segundo plano).

Lo único que sale es lo que **tú** copias y pegas en la IA, y eso ya va sin los datos tapados. Lo que haga la IA con ello depende del servicio que uses.

## La única conexión: buscar versiones nuevas

Solo la hace **el programa instalado con su `Setup.exe`** cuando la compilación trae GitHub como origen de actualizaciones (las que se publican en este repositorio). La versión portable (`.zip`) no se conecta nunca.

**Cuándo.** Unos 20 segundos después de abrir la ventana y luego cada 4 horas mientras siga abierta. Si falla (por ejemplo, sin conexión), vuelve a probar a los 15 minutos, 30, 60… hasta 4 horas. También cuando pulsas «Buscar ahora» en Ajustes › Actualizaciones. Si ya hay una versión descargada, no busca más en esa sesión.

**Qué pide.** La hace Velopack, la biblioteca de actualizaciones, con su origen de GitHub:

1. La lista de versiones publicadas: `https://api.github.com/repos/calm-dijkstra/anonimizador/releases?per_page=10&page=1`.
2. De la última versión, el fichero con su lista de paquetes (`releases.win.json`).
3. Solo si hay una versión más nueva, su paquete (`AnonimizadorApp-X.Y.Z-full.nupkg` o el `-delta.nupkg`).

Las descargas van a GitHub (`github.com`), que las sirve desde sus propios servidores de descarga. Velopack comprueba el SHA-256 de cada paquete con la lista de versiones. La versión nueva se instala al cerrar el programa, nunca mientras se usa.

**Qué ve GitHub.** Lo de cualquier descarga:

- La **dirección IP** de tu conexión (o la del proxy de tu organización) y la hora.
- **Qué ficheros se piden**: deja ver que el programa está instalado y, si descarga un paquete, a qué versión se actualiza.
- El **agente de usuario** de la biblioteca HTTP de Velopack (`ureq/<versión>`, hoy `ureq/3.4.2`), sin el nombre ni la versión del programa, y la cabecera `Accept` de la API de GitHub.

**Qué no se envía.** Ni documentos, ni el historial, ni ajustes, ni datos de uso, ni la versión instalada, ni ningún identificador del PC, de la instalación o de quien lo usa. No hay cookies ni inicio de sesión (sin token de GitHub).

**El fichero `.betaId`.** Velopack guarda en la carpeta de la instalación (`%LOCALAPPDATA%\AnonimizadorApp\packages\.betaId`) un identificador aleatorio que usan sus orígenes web genérico y «Velopack Flow» para repartir versiones de forma escalonada (lo añaden a la petición como `stagingId`, junto con `localVersion` e `id`). **El origen de GitHub no lo envía**: solo pide la lista de *Releases* y sus ficheros. Comprobado en la biblioteca que va dentro del programa (`velopack` 1.2.161): la petición con `localVersion`, `id` y `stagingId` solo la arma el origen web genérico (`sources/http.rs`) y el de Velopack Flow; la del origen de GitHub (`sources/github.rs`) es la de la lista de *Releases* y nada más. Por eso el programa solo admite como origen GitHub o una carpeta, y nunca un servidor web cualquiera. El fichero se queda en el PC y se borra al desinstalar.

**Lo que GitHub hace con esos datos** lo explica su política de privacidad: [GitHub General Privacy Statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).

**Proxy.** Respeta el proxy de las variables de entorno `HTTPS_PROXY`, `HTTP_PROXY`, `ALL_PROXY` y `NO_PROXY`, no el configurado en Windows.

### Aviso la primera vez

La primera vez que se abre el programa instalado, si va a buscar versiones nuevas, sale arriba un aviso que dice exactamente esto, con un enlace a Ajustes › Actualizaciones y un botón «Entendido» (que lo quita para siempre):

> Este programa solo se conecta a internet para ver si hay una versión nueva (en GitHub). Tus documentos nunca salen del PC. Puedes desactivarlo en Ajustes › Actualizaciones.

No sale si las actualizaciones están desactivadas por la organización o en los ajustes, ni en la versión portable. El instalador de Velopack no tiene pantallas, por eso el aviso va en el programa.

### Cómo desactivarla

- **Quien lo usa:** Ajustes (el engranaje de arriba) › Actualizaciones › «Buscar actualizaciones automáticamente» → Desactivado. A partir de entonces el programa no se conecta a nada; solo buscará si pulsas «Buscar ahora».
- **La organización:** la directiva `DesactivarActualizaciones` = 1 (DWORD) en `HKEY_LOCAL_MACHINE\Software\Policies\Anonimizador` (todo el equipo) o en `HKEY_CURRENT_USER\Software\Policies\Anonimizador` (un usuario). Apaga también «Buscar ahora» y manda sobre el ajuste; el programa solo la lee. Por ejemplo, desde una consola de administrador:

  ```
  reg add "HKLM\Software\Policies\Anonimizador" /v DesactivarActualizaciones /t REG_DWORD /d 1 /f
  ```

- **Sin conexión ninguna:** usar la versión portable (`.zip`), que nunca busca actualizaciones.

## Enlaces que abres tú

En Ajustes › Acerca de, «Código fuente» e «Informar de un problema» abren una página de GitHub en tu navegador, solo cuando los pulsas. Es tu navegador el que se conecta, como con cualquier enlace; el programa no manda nada. En la página de crear una incidencia va escrita solo la versión del programa: no pegues datos de los informes.

## Cambios en esta política

Si cambia lo que el programa envía, cambia antes este documento y se apunta en las [novedades](CHANGELOG.md). Dudas o problemas: [SECURITY.md](SECURITY.md) para lo que sea de seguridad; si no, un *issue* en este repositorio.
