# -*- mode: python ; coding: utf-8 -*-
"""Empaquetado portable para Windows (PyInstaller, modo carpeta, sin consola).

    uv run pyinstaller empaquetar.spec --noconfirm --clean                  (edición básica)
    $env:EDICION='completa'; uv run pyinstaller empaquetar.spec --noconfirm --clean

Edición básica (por defecto): solo el módulo «documentos». Deja dist/Anonimizador/Anonimizador.exe
(con el manual en PDF, LICENSE, THIRD_PARTY_NOTICES.txt y Ejemplos\ al lado) y, al final, dist/Anonimizador.zip para entregar.
Edición completa: todos los módulos, en dist/Anonimizador completo/ y dist/Anonimizador completo.zip.
La edición va dentro como anonimizador/edicion.json (lo lee modulos.py) y el código de los módulos
que no van se deja fuera del paquete.

Más variables de entorno (las pone empaquetado/publicar.py para el instalador con Velopack):
- VERSION_APP: la versión (X.Y.Z); sin ella, la de pyproject.toml. Va dentro como
  anonimizador/version.txt (la página la enseña) y en las propiedades del .exe. La fecha de
  compilación va como anonimizador/compilado.txt (SOURCE_DATE_EPOCH la fija, si viene).
- ACTUALIZACIONES_ORIGEN (carpeta | github) y ACTUALIZACIONES_UBICACION: de dónde saca las
  actualizaciones el programa instalado. Van dentro como anonimizador/actualizaciones.json (lo lee
  actualizaciones.py; las %VARIABLES% se expanden al ejecutar). Sin ellas: actualizaciones apagadas.
  ACTUALIZACIONES_EXIGIR_FIRMA=1: el programa solo instalará paquetes firmados (ver firma_valida).
- SIN_ZIP=1: no hace el zip portable.
"""

import importlib.util
import json
import os
import shutil
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, copy_metadata
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

RAIZ = Path(SPECPATH)
SRC = RAIZ / "src" / "anonimizador"
VERSION_TXT = (os.environ.get("VERSION_APP", "").strip()
               or tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"])
try:
    VERSION = tuple(int(p) for p in VERSION_TXT.split(".")) + (0,)
    assert len(VERSION) == 4
except (ValueError, AssertionError):
    raise SystemExit(f"VERSION_APP tiene que ser X.Y.Z: {VERSION_TXT!r}") from None

# --- Edición: qué módulos van y cómo se llama la carpeta (el .exe siempre es Anonimizador.exe)
_spec = importlib.util.spec_from_file_location("_modulos", SRC / "modulos.py")  # solo el registro, sin el paquete
MODULOS = sys.modules["_modulos"] = importlib.util.module_from_spec(_spec)  # dataclass lo busca ahí
_spec.loader.exec_module(MODULOS)
EDICIONES = {
    "basica": (["documentos"], "Anonimizador"),
    "completa": (list(MODULOS.IDS), "Anonimizador completo"),
}
EDICION = os.environ.get("EDICION", "basica").strip().lower() or "basica"
if EDICION not in EDICIONES:
    raise SystemExit(f"EDICION desconocida: {EDICION!r} (hay: {', '.join(EDICIONES)})")
MODULOS_EDICION, NOMBRE = EDICIONES[EDICION]
edicion_json = Path(workpath) / "edicion" / "edicion.json"
edicion_json.parent.mkdir(parents=True, exist_ok=True)
edicion_json.write_text(json.dumps({"edicion": EDICION, "modulos": MODULOS_EDICION}), encoding="utf-8")

# Versión y origen de las actualizaciones (actualizaciones.py: sin origen, apagadas)
_spec = importlib.util.spec_from_file_location("_actualizaciones", SRC / "actualizaciones.py")
ACTUALIZACIONES = sys.modules["_actualizaciones"] = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ACTUALIZACIONES)
try:
    CONFIG_ACTUALIZACIONES = ACTUALIZACIONES.config_de_compilacion(
        os.environ.get("ACTUALIZACIONES_ORIGEN"), os.environ.get("ACTUALIZACIONES_UBICACION"),
        os.environ.get("ACTUALIZACIONES_EXIGIR_FIRMA", "").strip() in ("1", "true", "si", "sí"))
except ValueError as e:
    raise SystemExit(str(e)) from None
version_txt = Path(workpath) / "edicion" / "version.txt"
version_txt.write_text(VERSION_TXT, encoding="utf-8")
# Fecha de compilación (Ajustes › Acerca de, acerca.py): la de hoy, o SOURCE_DATE_EPOCH si viene fijada.
_epoca = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
_hoy = (datetime.fromtimestamp(int(_epoca), timezone.utc) if _epoca.isdigit() else datetime.now()).date()
compilado_txt = Path(workpath) / "edicion" / "compilado.txt"
compilado_txt.write_text(_hoy.isoformat(), encoding="utf-8")
actualizaciones_json = Path(workpath) / "edicion" / "actualizaciones.json"
actualizaciones_json.write_text(json.dumps(CONFIG_ACTUALIZACIONES), encoding="utf-8")

datas = [(str(SRC / "web"), "anonimizador/web"),  # con tutorial.js y tutorial/informe-ejemplo.docx
         (str(edicion_json), "anonimizador"), (str(version_txt), "anonimizador"),
         (str(compilado_txt), "anonimizador"),
         (str(actualizaciones_json), "anonimizador"),
         (str(RAIZ / "CHANGELOG.md"), "anonimizador")]   # «Novedades» (novedades.py)
binaries = []
hiddenimports = []
# Los módulos con paquete propio se importan por nombre (modulos.py): dentro los que van, fuera los demás.
modulos_fuera = []
for m in MODULOS.TODOS:
    if m.paquete is None:
        continue
    if m.id in MODULOS_EDICION:
        hiddenimports += collect_submodules(m.paquete)
    else:
        modulos_fuera.append(m.paquete)

# Modelo completo + lo que se carga por registro/entry points (catalogue lee los metadatos).
for paquete in ("es_core_news_md", "spacy", "thinc", "presidio_analyzer"):
    d, b, h = collect_all(paquete)
    datas += d
    binaries += b
    hiddenimports += h
for dist in ("spacy", "spacy-legacy", "spacy-loggers", "thinc", "es_core_news_md", "presidio-analyzer"):
    datas += copy_metadata(dist)
hiddenimports += collect_submodules("spacy_legacy") + collect_submodules("spacy_loggers")
datas += collect_data_files("docx")          # plantillas default.docx, default-styles.xml…
datas += collect_data_files("tldextract")    # lista de sufijos local (presidio la importa; sin red)
hiddenimports += collect_submodules("velopack")
hiddenimports += collect_submodules("uvicorn") + ["anonimizador.nucleo.detectar",
                                                  "anonimizador.nucleo.sustituir",
                                                  "anonimizador.nucleo.restaurar"]

# Fuera: pruebas, otros idiomas de spaCy, GUI y lo que solo usan otros motores de presidio.
idiomas = Path(__import__("spacy").__file__).parent / "lang"
# es: el del modelo; xx, ja, ko, th, vi, zh: spaCy los importa siempre (registrations.py, converters).
IDIOMAS_NECESARIOS = {"es", "xx", "ja", "ko", "th", "vi", "zh", "__pycache__"}
otros_idiomas = [f"spacy.lang.{p.name}" for p in idiomas.iterdir()
                 if p.is_dir() and p.name not in IDIOMAS_NECESARIOS]
excludes = [
    "tkinter", "_tkinter", "turtle", "idlelib", "pydoc_data", "lib2to3",
    "pytest", "_pytest", "py", "pluggy", "iniconfig", "spacy.tests", "thinc.tests", "numpy.tests",
    "torch", "transformers", "tensorflow", "jax", "stanza", "flair", "gliner", "langextract",
    "spacy_huggingface_pipelines", "spacy_transformers", "azure", "openai",
    "en_core_web_sm", "en_core_web_md", "en_core_web_lg", "en_core_web_trf",
    "matplotlib", "pandas", "scipy", "PIL", "IPython", "notebook",
    "watchfiles", "websockets", "wsproto", "PyInstaller",  # httpx no: spacy.cli → weasel lo importa
    *otros_idiomas,
    *modulos_fuera,
]
hiddenimports = [h for h in hiddenimports
                 if not any(h == e or h.startswith(e + ".") for e in excludes)]

# collect_all también trae el código fuente de Cython/C++ (~80 MB en spaCy y thinc): no hace falta.
FUENTES = {".pyx", ".pxd", ".pxi", ".cpp", ".c", ".h", ".hh", ".pyi"}  # .cu no: thinc los lee al importar
carpetas_fuera = {"tests"} | {f"spacy/lang/{m.rsplit('.', 1)[1]}" for m in otros_idiomas}


def sirve(destino: str, origen: str) -> bool:
    ruta = destino.replace("\\", "/")
    if Path(origen).suffix.lower() in FUENTES:
        return False
    partes = ruta.split("/")
    return "tests" not in partes and not any(ruta == c or ruta.startswith(c + "/") for c in carpetas_fuera)


a = Analysis(
    [str(RAIZ / "empaquetado" / "arranque.py")],
    pathex=[str(RAIZ / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
    optimize=0,  # spaCy/thinc usan docstrings y asserts: sin -OO
)
# Los hooks de pyinstaller-hooks-contrib (spacy, thinc) vuelven a añadir esos ficheros: filtrar al final.
a.datas = [e for e in a.datas if sirve(e[0], e[1])]
pyz = PYZ(a.pure)

version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=VERSION, prodvers=VERSION),
    kids=[
        StringFileInfo([StringTable("040A04B0", [
            StringStruct("ProductName", "Anonimizador"),
            StringStruct("FileDescription", "Anonimizador"),
            StringStruct("InternalName", "Anonimizador"),
            StringStruct("OriginalFilename", "Anonimizador.exe"),
            StringStruct("FileVersion", VERSION_TXT),
            StringStruct("ProductVersion", VERSION_TXT),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x040A, 1200])]),
    ],
)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Anonimizador",
    console=False,
    icon=str(RAIZ / "empaquetado" / "Anonimizador.ico"),
    version=version,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name=NOMBRE, upx=False)

# Archivos de ejemplo para practicar, junto al .exe: <NOMBRE>\Ejemplos\ (sin el script que los genera).
ejemplos_destino = Path(DISTPATH) / NOMBRE / "Ejemplos"
shutil.rmtree(ejemplos_destino, ignore_errors=True)
ejemplos_destino.mkdir(parents=True)
for f in (RAIZ / "ejemplos").iterdir():
    if f.is_file() and f.suffix.lower() in (".docx", ".txt"):
        shutil.copy2(f, ejemplos_destino / f.name)

# El manual, junto al .exe (se genera con docs/manual/generar.py).
manual = RAIZ / "docs" / "manual" / "Instrucciones del Anonimizador.pdf"
if not manual.exists():
    raise SystemExit("Falta el manual: uv run --with pymupdf python docs/manual/generar.py")
shutil.copy2(manual, Path(DISTPATH) / NOMBRE / manual.name)

# La licencia (GPL v3) y las de terceros, junto al .exe (THIRD_PARTY_NOTICES.txt: empaquetado/licencias.py).
for nombre in ("LICENSE", "THIRD_PARTY_NOTICES.txt"):
    if not (RAIZ / nombre).exists():
        raise SystemExit(f"Falta {nombre}: uv run python empaquetado/licencias.py")
    shutil.copy2(RAIZ / nombre, Path(DISTPATH) / NOMBRE / nombre)

# Zip para entregar: dentro va la carpeta <NOMBRE>\ con el .exe, el manual y Ejemplos\.
if os.environ.get("SIN_ZIP", "").strip() not in ("1", "true", "si", "sí"):
    zip_destino = Path(DISTPATH) / NOMBRE
    shutil.make_archive(str(zip_destino), "zip", root_dir=DISTPATH, base_dir=NOMBRE)
