"""Instalador de un clic (Setup.exe) y paquetes de actualización con Velopack (edición básica).

    uv run python empaquetado/publicar.py --version 0.1.1 --salida dist/velopack-0.1.1 \
        --origen carpeta --ubicacion "%OneDrive%\\INTERCAMBIO\\anonimizador-actualizaciones" \
        --anterior "%OneDrive%\\INTERCAMBIO\\anonimizador-actualizaciones"

1. Hace el paquete de PyInstaller (empaquetar.spec, edición básica, sin zip) en build/velopack/<versión>/,
   con la versión y el origen de las actualizaciones dentro (VERSION_APP, ACTUALIZACIONES_*).
2. Con --anterior (la carpeta o fuente local donde ya están las versiones publicadas), copia de ahí
   la última versión a --salida para que vpk haga también el paquete delta.
   Las notas de la versión (su sección de CHANGELOG.md) van al paquete (--releaseNotes): el programa
   las ve antes de instalarla. Sin sección para esa versión no se publica (salvo --sin-notas).
3. `vpk pack`: deja en --salida el Setup.exe (renombrado a Anonimizador-<versión>-Setup.exe), el
   paquete completo (.nupkg), el delta si hay versión anterior y releases.win.json (la lista de
   versiones que lee el programa).

Sin --origen, el programa instalado no busca actualizaciones (es lo que lleva la versión por defecto).
--ubicacion se guarda tal cual: las %VARIABLES% se expanden en el PC donde se ejecuta el programa.

Requisitos (por usuario, sin administrador; ver README, «Instalador con actualizaciones»):
- .NET 8 SDK en %LOCALAPPDATA%\\Microsoft\\dotnet (dotnet-install.ps1 de Microsoft).
- vpk en %USERPROFILE%\\.dotnet\\tools (dotnet tool install -g vpk --version <la de velopack en uv.lock>).

El packId (AnonimizadorApp) no puede ser «Anonimizador»: Velopack instala en %LOCALAPPDATA%\\<packId>\\
y al desinstalar borra esa carpeta, y los datos del programa viven en %LOCALAPPDATA%\\Anonimizador\\.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PACK_ID = "AnonimizadorApp"   # carpeta de instalación: %LOCALAPPDATA%\AnonimizadorApp (nunca la de los datos)
TITULO = "Anonimizador"       # nombre de los accesos directos y de «Aplicaciones instaladas»
EXE = "Anonimizador.exe"
CARPETA = "Anonimizador"      # la de la edición básica en empaquetar.spec


def version_pyproject() -> str:
    return tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def entorno_dotnet(dotnet: Path) -> dict:
    env = dict(os.environ)
    env.update({"DOTNET_ROOT": str(dotnet), "DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_NOLOGO": "1",
                "DOTNET_ADD_GLOBAL_TOOLS_TO_PATH": "false"})
    return env


def ejecutar(orden: list[str], env: dict | None = None) -> None:
    print("»", " ".join(f'"{a}"' if " " in a else a for a in orden), flush=True)
    subprocess.run(orden, check=True, cwd=RAIZ, env=env)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", default=None, help="X.Y.Z (por defecto, la de pyproject.toml)")
    p.add_argument("--salida", type=Path, default=None, help="carpeta de salida (por defecto dist/velopack-<versión>)")
    p.add_argument("--origen", choices=["carpeta", "github"], default=None,
                   help="de dónde busca actualizaciones el programa instalado (sin él: no busca)")
    p.add_argument("--ubicacion", default=None,
                   help="ruta de la carpeta (admite %%VARIABLES%%) o https://github.com/<cuenta>/<repo>")
    p.add_argument("--anterior", default=None,
                   help="carpeta con las versiones ya publicadas, para hacer el paquete delta (admite %%VARIABLES%%)")
    p.add_argument("--dotnet", type=Path, default=Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "dotnet")
    p.add_argument("--vpk", type=Path, default=Path.home() / ".dotnet" / "tools" / "vpk.exe")
    p.add_argument("--sin-pyinstaller", action="store_true", help="reutiliza el paquete ya hecho de esa versión")
    p.add_argument("--sin-notas", action="store_true", help="publicar aunque CHANGELOG.md no tenga esa versión (pruebas)")
    p.add_argument("--exigir-firma", action="store_true",
                   help="el programa solo instalará actualizaciones firmadas (aún no hay firma: no instalará ninguna)")
    a = p.parse_args(argv)

    version = a.version or version_pyproject()
    sys.path.insert(0, str(RAIZ / "src"))
    from anonimizador.novedades import notas_de

    notas = notas_de(version, (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8"))
    if not notas and not a.sin_notas:
        p.error(f"CHANGELOG.md no tiene la sección «## [{version}]» (o usa --sin-notas para una prueba)")
    salida = (a.salida or RAIZ / "dist" / f"velopack-{version}").resolve()
    if a.origen and not a.ubicacion:
        p.error("--origen necesita --ubicacion")
    if not a.vpk.is_file():
        p.error(f"No está vpk en {a.vpk} (ver README, «Instalador con actualizaciones»)")
    if salida.exists() and any(salida.iterdir()):
        p.error(f"{salida} ya existe y no está vacía: bórrala o elige otra --salida")
    salida.mkdir(parents=True, exist_ok=True)

    # 1. Paquete de PyInstaller con la versión y el origen dentro
    base = RAIZ / "build" / "velopack" / version
    paquete = base / "dist" / CARPETA
    if not a.sin_pyinstaller:
        env = dict(os.environ, EDICION="basica", VERSION_APP=version, SIN_ZIP="1",
                   ACTUALIZACIONES_ORIGEN=a.origen or "", ACTUALIZACIONES_UBICACION=a.ubicacion or "",
                   ACTUALIZACIONES_EXIGIR_FIRMA="1" if a.exigir_firma else "")
        ejecutar([sys.executable, "-m", "PyInstaller", "empaquetar.spec", "--noconfirm", "--clean",
                  "--distpath", str(base / "dist"), "--workpath", str(base / "work")], env)
    if not (paquete / EXE).is_file():
        raise SystemExit(f"No está {paquete / EXE}")

    # 2. La versión anterior, para el delta
    env = entorno_dotnet(a.dotnet)
    vpk = [str(a.vpk), "--skip-updates", "--legacyConsole"]
    if a.anterior:
        anterior = os.path.expandvars(a.anterior)
        ejecutar([*vpk, "download", "local", "--path", anterior, "--outputDir", str(salida)], env)

    # 3. Setup.exe y paquetes (con las notas de la versión)
    fichero_notas = base / "notas.md"
    fichero_notas.parent.mkdir(parents=True, exist_ok=True)
    fichero_notas.write_text(notas or f"Versión {version}.", encoding="utf-8")
    ejecutar([*vpk, "pack", "--packId", PACK_ID, "--packVersion", version, "--packDir", str(paquete),
              "--runtime", "win-x64", "--mainExe", EXE, "--packTitle", TITULO, "--packAuthors", TITULO,
              "--icon", str(RAIZ / "empaquetado" / "Anonimizador.ico"),
              "--shortcuts", "Desktop,StartMenuRoot", "--noPortable", "--releaseNotes", str(fichero_notas),
              "--outputDir", str(salida)], env)
    setup = salida / f"{PACK_ID}-win-Setup.exe"
    if setup.is_file():
        setup.replace(salida / f"{TITULO}-{version}-Setup.exe")
    print(f"\nListo: {salida}")
    for f in sorted(salida.iterdir()):
        print(f"  {f.name}  ({f.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
