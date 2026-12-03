# Firma de código con SignPath

Preparado y apagado: no hay certificado. SignPath Foundation (firma gratuita para código abierto) solo admite proyectos con cierta visibilidad pública; se puede volver a pedir más adelante, o usar otro proveedor. `.github/workflows/publicar.yml` firma solo si el repositorio tiene la variable `SIGNPATH_ORGANIZATION_ID`; sin ella compila y publica sin firmar. La política pública está en [CODE_SIGNING_POLICY.md](../CODE_SIGNING_POLICY.md).

## Qué se firma y en qué orden

Se firma solo lo que se compila aquí, como pide SignPath Foundation («sign your own binaries only»; se pueden llevar dentro binarios de otros proyectos de código abierto sin firmar):

1. **`Anonimizador.exe`**, el programa (salida de PyInstaller), **antes de `vpk pack`**. Así va firmado dentro del paquete completo, del delta y del `Setup.exe`, y lo es el que corre en `%LOCALAPPDATA%\AnonimizadorApp\current\`. Si se firmara después, el `.nupkg` cambiaría y dejaría de cuadrar con el SHA-256 de `releases.win.json`.
2. **`Anonimizador-X.Y.Z-Setup.exe`**, **después de `vpk pack`**: es el instalador de Velopack con los paquetes dentro, y solo existe al final. Es lo mismo que hace vpk cuando firma él (`CreateSetupPackage` firma el Setup.exe una vez montado). Ningún índice guarda su SHA-256, así que firmarlo después no rompe nada.

No se firman (van tal cual, sin firma):

- `Update.exe` de Velopack (dentro del paquete como `Squirrel.exe`) y el lanzador que vpk deja en `%LOCALAPPDATA%\AnonimizadorApp\Anonimizador.exe` (el stub de Velopack con el icono y la versión del programa copiados). Son binarios de Velopack y vpk los mete en el paquete durante `vpk pack`.
- Las DLL y los `.pyd` de Python y de las bibliotecas (las de Python ya vienen firmadas por la PSF).

### Por qué así y no con las opciones de firma de vpk

`vpk pack` sabe firmar (`--signParams` con signtool, `--signTemplate` con un comando propio, `--azureTrustedSignFile`); firma todos los PE de la carpeta, incluidos `Squirrel.exe` y el stub, salvo los que ya tienen una firma válida, y luego el Setup.exe. `--signSkipDll` no existe en vpk 1.2.161 (hay `--signExclude`). Pero esas opciones llaman a la firma **desde dentro de vpk**, y SignPath Foundation exige comprobar el origen de cada firma con su conector de GitHub, que solo funciona con su acción oficial (`signpath/github-action-submit-signing-request`) como paso del workflow, con el fichero subido antes como artefacto del mismo workflow. vpk no puede llamar a un paso del workflow. Por eso:

```
PyInstaller ─► sube Anonimizador.exe ─► SignPath ─► baja el firmado y lo pone en el paquete
           ─► vpk pack (sin opciones de firma; el .exe ya va firmado) + delta contra el último Release
           ─► sube Setup.exe ─► SignPath ─► baja el firmado ─► comprobaciones ─► Release
```

Dos peticiones de firma por versión, cada una con su aprobación manual en SignPath.

## Lo que hay que configurar en SignPath

En la organización que dé SignPath Foundation:

1. **Trusted build system:** añadir el predefinido **GitHub.com** y enlazarlo al proyecto. Opcional: instalar la GitHub App de SignPath en el repositorio.
2. **Proyecto:** slug `anonimizador` (o el que sea, y ponerlo en `SIGNPATH_PROJECT_SLUG`), con el repositorio `https://github.com/calm-dijkstra/anonimizador`.
3. **Artifact configuration** (la por defecto del proyecto, o una con slug en `SIGNPATH_ARTIFACT_CONFIGURATION_SLUG`). Sirve para las dos peticiones: `actions/upload-artifact` sube un zip con un único `.exe` dentro.

   ```xml
   <?xml version="1.0" encoding="utf-8"?>
   <artifact-configuration xmlns="http://signpath.io/artifact-configuration/v1">
     <zip-file>
       <pe-file path="Anonimizador*.exe">
         <authenticode-sign/>
       </pe-file>
     </zip-file>
   </artifact-configuration>
   ```

4. **Signing policy:** `release-signing` (o la que sea, en `SIGNPATH_SIGNING_POLICY_SLUG`), con el certificado de SignPath Foundation, aprobación manual, el trusted build system GitHub.com y, si se quiere afinar, `github-build-policies` (`runners.require_github_hosted: true`) y solo etiquetas `v*`.
5. **Usuario de CI** con permiso de *submitter* en esa política, y su **API token**.

## Lo que hay que configurar en el repositorio

En *Settings › Secrets and variables › Actions*:

- Variable `SIGNPATH_ORGANIZATION_ID`: el ID de la organización. **Es lo que enciende la firma.**
- Secreto `SIGNPATH_API_TOKEN`: el token del usuario de CI. Si está la variable y falta el secreto, el workflow falla al empezar en vez de publicar sin firmar.
- Opcionales: `SIGNPATH_PROJECT_SLUG` (por defecto `anonimizador`), `SIGNPATH_SIGNING_POLICY_SLUG` (por defecto `release-signing`), `SIGNPATH_ARTIFACT_CONFIGURATION_SLUG` (por defecto, la del proyecto).

Más endurecimiento, opcional: el trabajo `publicar` usa el entorno `publicar` (*Settings › Environments*), al que se le pueden poner revisores o limitar a etiquetas `v*`; y una regla de etiquetas (*Rulesets*) para que solo quien mantiene el proyecto pueda crear `v*`.

## Probarlo

- Ensayo sin publicar: *Actions › Publicar versión › Run workflow*, con una versión nueva en «version» (p. ej. la siguiente) y «firmar» marcado. Pide las dos aprobaciones en SignPath y deja el resultado como artefacto del workflow.
- Al publicar, el workflow comprueba que `Anonimizador.exe` y el Setup.exe tienen firma válida y la nota de descarga del Release deja de decir «no firmado».
- Cuando esté en marcha: quitar del README y de `CODE_SIGNING_POLICY.md` lo de «aún sin firmar» y decidir si se completa `firma_valida()` en `src/anonimizador/actualizaciones.py` (comprobar la firma de `Anonimizador.exe` antes de instalar una actualización, con `--exigir-firma`).
