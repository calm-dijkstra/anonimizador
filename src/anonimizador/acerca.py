"""Lo que enseñan Ajustes › Ayuda y Acerca de: fecha de compilación, el repositorio y los ficheros
y carpetas que la página puede pedir que se abran en Windows.

La página nunca manda una ruta ni una dirección: pide una clave de `DESTINOS` y el servidor abre la
ruta fija que le toca (el PDF y Ejemplos\\ junto al .exe; en desarrollo, los del repositorio), la
carpeta de datos o una página del repositorio en el navegador por defecto. Abrir el navegador lo
decide la usuaria con un clic: el programa no pide nada a Internet.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Callable
from urllib.parse import quote

# La dirección pública del código. Solo aquí: cambiarla cambia «Código fuente» e «Informar de un problema».
REPOSITORIO = "https://github.com/calm-dijkstra/anonimizador"
LICENCIA = "GPL-3.0"

_PAQUETE = Path(__file__).resolve().parent
_COMPILADO = _PAQUETE / "compilado.txt"   # la escribe empaquetar.spec (AAAA-MM-DD)
_RAIZ_REPO = _PAQUETE.parents[1]

MANUAL = "Instrucciones del Anonimizador.pdf"
# Lo que la página puede pedir que se abra (POST /api/abrir/<clave>). Lo que no está aquí no se abre.
DESTINOS = ("manual", "ejemplos", "licencias", "datos", "codigo", "problema")


def fecha_compilacion() -> str | None:
    """AAAA-MM-DD del paquete, o None en desarrollo."""
    try:
        texto = _COMPILADO.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return texto or None


def carpeta_programa() -> Path:
    """Donde están el .exe y lo que va a su lado; en desarrollo, la raíz del repositorio."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return _RAIZ_REPO


def rutas_fijas(base: Path | None = None, congelado: bool | None = None) -> dict[str, Path]:
    """Las rutas de Ayuda y Licencias: junto al .exe en el paquete, en el repositorio en desarrollo."""
    congelado = getattr(sys, "frozen", False) if congelado is None else congelado
    base = base or carpeta_programa()
    if congelado:
        return {"manual": base / MANUAL, "ejemplos": base / "Ejemplos", "licencias": base / "THIRD_PARTY_NOTICES.txt"}
    return {"manual": base / "docs" / "manual" / MANUAL, "ejemplos": base / "ejemplos",
            "licencias": base / "THIRD_PARTY_NOTICES.txt"}


def texto_version(version: str, compilado: str | None) -> str:
    """Lo que copia «Copiar versión» y lo que va escrito en «Informar de un problema»."""
    return f"Anonimizador {version or '?'} ({f'compilado el {compilado}' if compilado else 'desarrollo'}) · Windows"


def url_problema(version: str, compilado: str | None) -> str:
    """La página de crear una incidencia, con solo la versión escrita."""
    return f"{REPOSITORIO}/issues/new?body=" + quote(f"Versión: {texto_version(version, compilado)}\n\n", safe="")


def abrir_en_windows(destino: str) -> None:
    """Abre un fichero, una carpeta o una dirección con lo que tenga Windows para ello."""
    abrir: Callable[[str], None] | None = getattr(os, "startfile", None)
    if abrir is None:
        raise OSError("sin os.startfile")
    abrir(destino)
