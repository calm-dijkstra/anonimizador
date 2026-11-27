"""Novedades de cada versión, sacadas de CHANGELOG.md (formato «Keep a Changelog», versiones SemVer).

El empaquetado lleva el CHANGELOG.md dentro (anonimizador/CHANGELOG.md) para que la página pueda
enseñar las novedades de la versión que corre, y publicar.py pasa la sección de cada versión a
Velopack (--releaseNotes) para que el programa vea las de la versión nueva antes de instalarla.
Solo lee un fichero local.
"""

from __future__ import annotations

import re
from pathlib import Path

_EMPAQUETADO = Path(__file__).resolve().parent / "CHANGELOG.md"
_REPOSITORIO = Path(__file__).resolve().parents[2] / "CHANGELOG.md"
_CABECERA = re.compile(r"^## \[([^\]]+)\][^\n]*$", re.MULTILINE)


def notas_de(version: str, texto: str) -> str:
    """El cuerpo de la sección «## [version]» (sin la cabecera), o "" si no está."""
    cabeceras = list(_CABECERA.finditer(texto))
    for i, m in enumerate(cabeceras):
        if m.group(1).strip() == version:
            fin = cabeceras[i + 1].start() if i + 1 < len(cabeceras) else len(texto)
            cuerpo = texto[m.end():fin]
            cuerpo = re.sub(r"^\[[^\]]+\]:\s*\S+\s*$", "", cuerpo, flags=re.MULTILINE)  # enlaces del pie
            return cuerpo.strip()
    return ""


def changelog() -> str:
    for ruta in (_EMPAQUETADO, _REPOSITORIO):
        try:
            return ruta.read_text(encoding="utf-8")
        except OSError:
            continue
    return ""


def novedades(version: str) -> str:
    return notas_de(version, changelog()) if version else ""
