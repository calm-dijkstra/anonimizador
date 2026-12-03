# Política de firma de código

> **English summary (Code signing policy).** Releases of the Anonimizador are **not code-signed** yet, so Windows SmartScreen shows a warning the first time the installer is opened («More info» → «Run anyway»). Updates installed by the program itself are not affected.
>
> - **How releases are built:** every release is built by GitHub Actions ([`publicar.yml`](.github/workflows/publicar.yml)) from a tagged commit of this repository. Nothing built on a personal PC is published.
> - **How to check a download:** each release carries GitHub build-provenance attestations for the installer and the full package: `gh attestation verify Anonimizador-X.Y.Z-Setup.exe -R calm-dijkstra/anonimizador`. The program checks the SHA-256 of every update package against the release index before installing it.
> - **Team:** the project has a single member, GitHub user [`calm-dijkstra`](https://github.com/calm-dijkstra), acting as author, reviewer and release approver, with multi-factor authentication on GitHub. Changes from anyone else arrive as pull requests and are reviewed before they are merged.
> - **Privacy:** this program does not transfer any information to other networked systems unless the user asks for it, with one exception: the installed version checks GitHub for new versions and downloads them. That check sends no documents and no identifiers, is announced on first run, and can be turned off by the user or by the organisation. See [PRIVACY.md](PRIVACY.md).

## Estado: sin firmar

Las versiones publicadas (el instalador `Anonimizador-X.Y.Z-Setup.exe` y los paquetes de actualización) **no van firmadas**. Por eso, la primera vez que se abre el instalador, Windows enseña la pantalla azul «Windows protegió su PC»: se pulsa **Más información** y luego **Ejecutar de todas formas**. Las actualizaciones las descarga e instala el propio programa y no pasan por ese aviso.

La compilación está preparada para firmar en cuanto haya un certificado (ver [docs/firma.md](docs/firma.md)). Si eso cambia, esta página dirá qué se firma, con qué certificado y quién aprueba cada firma.

## Cómo se publica una versión

1. El código está en este repositorio público, con licencia GPL-3.0-or-later.
2. Cada versión se compila con **GitHub Actions desde un commit etiquetado** (`vX.Y.Z`) de este repositorio, con [`publicar.yml`](.github/workflows/publicar.yml). Nada compilado en un PC personal se publica.
3. La compilación genera **atestaciones de procedencia** del instalador y del paquete completo, que prueban de qué commit y de qué workflow sale cada fichero: `gh attestation verify Anonimizador-X.Y.Z-Setup.exe -R calm-dijkstra/anonimizador`.
4. Los ficheros se publican en la página de versiones (*Releases*) de este repositorio. El programa instalado comprueba el SHA-256 de cada paquete de actualización con el de la lista de versiones antes de instalarlo.

## Equipo y funciones

| Función | Quién |
|---|---|
| Autores (con permiso para subir cambios al repositorio) | [`calm-dijkstra`](https://github.com/calm-dijkstra) |
| Revisores (revisan cada cambio que llega de alguien sin ese permiso) | [`calm-dijkstra`](https://github.com/calm-dijkstra) |
| Quien aprueba cada versión publicada | [`calm-dijkstra`](https://github.com/calm-dijkstra) |

- Los cambios de cualquier otra persona llegan como *pull request* y un revisor los revisa antes de incorporarlos.
- Todos los miembros del equipo usan **autenticación multifactor** en GitHub.
- Si el equipo cambia, se actualiza esta tabla.

## Privacidad

Este programa no transfiere información a otros sistemas en red salvo que lo pida quien lo usa, con **una excepción**: la versión instalada con el `Setup.exe` pregunta a GitHub si hay una versión nueva y, si la hay, la descarga. No envía documentos, ni el historial, ni identificadores. Se avisa la primera vez que se abre el programa instalado y se puede desactivar (el usuario, en Ajustes › Actualizaciones; la organización, con una directiva). Los detalles, en la [política de privacidad](PRIVACY.md).

## Problemas de seguridad

Para informar de una vulnerabilidad, o de un fichero publicado que no debería estarlo: [SECURITY.md](SECURITY.md).
