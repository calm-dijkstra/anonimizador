# Política de firma de código

> **English summary (Code signing policy).** Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).
>
> - **What is signed:** only the Anonimizador's own binaries built from this repository: `Anonimizador.exe` and the installer `Anonimizador-X.Y.Z-Setup.exe` (and the update packages that carry them). Third-party libraries and executables bundled with it (Python, spaCy, Velopack's `Update.exe`, etc.) are not signed with this certificate.
> - **How:** every signed release is built by GitHub Actions from a tagged commit of this repository, and every signing request is approved manually in SignPath. Nothing built on a personal PC is signed.
> - **Team:** the project has a single member, GitHub user [`calm-dijkstra`](https://github.com/calm-dijkstra), acting as author (committer), reviewer and approver. Changes from anyone else arrive as pull requests and are reviewed before they are merged. All team members use multi-factor authentication on GitHub and on SignPath.
> - **Privacy:** this program does not transfer any information to other networked systems unless the user asks for it, with one exception: the installed version checks GitHub for new versions and downloads them. That check sends no documents and no identifiers, is announced on first run, and can be turned off by the user or by the organisation. See [PRIVACY.md](PRIVACY.md).

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

## Qué se firma

Solo lo que se compila desde este repositorio:

- `Anonimizador.exe`, el ejecutable del programa (el de la carpeta portable y el que va dentro del instalador).
- `Anonimizador-X.Y.Z-Setup.exe`, el instalador.
- Los paquetes de actualización (`AnonimizadorApp-X.Y.Z-full.nupkg` y `-delta.nupkg`) llevan dentro esos mismos ficheros firmados.

**No se firman** con este certificado las bibliotecas ni los ejecutables de terceros que van dentro del programa (Python y sus módulos, spaCy y su modelo de lenguaje, Velopack y su `Update.exe`, etc.): se distribuyen tal como los publica su autor. Sus licencias están en [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt).

## Cómo se publica una versión firmada

1. El código está en este repositorio público, con licencia GPL-3.0-or-later.
2. Cada versión firmada se compila con **GitHub Actions desde un commit etiquetado** (`vX.Y.Z`) de este repositorio. Nada compilado en un PC personal se firma.
3. La compilación manda los ficheros a SignPath con una **petición de firma**, y **cada petición la aprueba a mano** un aprobador del equipo (ver abajo). Sin esa aprobación no se firma nada.
4. Los ficheros firmados se publican en la página de versiones (*Releases*) de este repositorio, con un enlace a esta política.

## Equipo y funciones

| Función | Quién |
|---|---|
| Autores (con permiso para subir cambios al repositorio) | [`calm-dijkstra`](https://github.com/calm-dijkstra) |
| Revisores (revisan cada cambio que llega de alguien sin ese permiso) | [`calm-dijkstra`](https://github.com/calm-dijkstra) |
| Aprobadores (aprueban cada petición de firma) | [`calm-dijkstra`](https://github.com/calm-dijkstra) |

- Los cambios de cualquier otra persona llegan como *pull request* y un revisor los revisa antes de incorporarlos.
- Todos los miembros del equipo usan **autenticación multifactor** en GitHub y en SignPath.
- Si el equipo cambia, se actualiza esta tabla.

## Privacidad

Este programa no transfiere información a otros sistemas en red salvo que lo pida quien lo usa, con **una excepción**: la versión instalada con el `Setup.exe` pregunta a GitHub si hay una versión nueva y, si la hay, la descarga. No envía documentos, ni el historial, ni identificadores. Se avisa la primera vez que se abre el programa instalado y se puede desactivar (el usuario, en Ajustes › Actualizaciones; la organización, con una directiva). Los detalles, en la [política de privacidad](PRIVACY.md).

## Problemas de seguridad

Para informar de una vulnerabilidad, o de un fichero firmado que no debería estarlo: [SECURITY.md](SECURITY.md).
