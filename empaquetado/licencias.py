"""Genera THIRD_PARTY_NOTICES.txt: licencias de todo lo de terceros que va dentro del paquete.

    uv run python empaquetado/licencias.py

Lee solo los metadatos instalados en el entorno del proyecto (importlib.metadata): no descarga
nada. Qué entra:
- Las dependencias de ejecución de pyproject.toml y todo lo que arrastran (marcadores evaluados en
  este PC, extras incluidos), menos las que empaquetar.spec deja fuera (EXCLUIDAS). Las de
  desarrollo (pytest, pyinstaller…) no, salvo que alguna de ejecución las pida.
- Python (python312.dll y su biblioteca estándar, con las bibliotecas de C que lleva su build de
  Windows: su LICENSE.txt ya las enumera).
- El cargador de PyInstaller (va dentro del .exe): su COPYING.txt, con la excepción del bootloader.
Es una lista amplia: la edición básica no lleva el código de todos los módulos, pero sí todas
estas bibliotecas. Hay que regenerarlo cuando cambie uv.lock.
"""

from __future__ import annotations

import hashlib
import importlib.metadata as md
import re
import sys
import tomllib
from pathlib import Path

from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "THIRD_PARTY_NOTICES.txt"
# Distribuciones que empaquetar.spec excluye (lista `excludes`): no van en el .exe.
EXCLUIDAS = {"watchfiles", "websockets", "wsproto"}
# Las que no traen el texto en su .dist-info: el LICENSE de su repositorio (comprobado a mano).
SIN_TEXTO = {
    "presidio-analyzer": ("LICENSE (de github.com/microsoft/presidio; el paquete no lo trae)", """The MIT License (MIT)

Copyright (c) Presidio Contributors.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""),
    "velopack": ("LICENSE (de github.com/velopack/velopack; el paquete no lo trae). También cubre "
                 "Update.exe y Setup.exe, que añade el instalador", """Copyright © 2021 Caelan Sayler
Copyright © 2024 Velopack Ltd.

Permission is hereby granted,  free of charge,  to any person obtaining a
copy of this software and associated documentation files (the "Software"),
to deal in the Software without restriction, including without limitation
the rights to  use, copy, modify, merge, publish, distribute, sublicense,
and/or sell copies of the Software, and to permit persons to whom the
Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
DEALINGS IN THE SOFTWARE.
"""),
}
FICHEROS_LICENCIA = re.compile(r"(^|/)(licen[cs]e|copying|notice|copyright)[^/]*$", re.IGNORECASE)


def dependencias_de_ejecucion() -> list[str]:
    datos = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    return datos["project"]["dependencies"]


def cierre(raices: list[str]) -> dict[str, md.Distribution]:
    """Nombre canónico → distribución instalada, de todo lo que piden ``raices`` (recursivo)."""
    vistas: dict[str, md.Distribution] = {}
    pendientes = [(Requirement(r), "") for r in raices]
    while pendientes:
        req, extra = pendientes.pop()
        entorno = default_environment() | {"extra": extra}
        if req.marker is not None and not req.marker.evaluate(entorno):
            continue
        nombre = canonicalize_name(req.name)
        if nombre in EXCLUIDAS:
            continue
        nueva = nombre not in vistas
        if nueva:
            try:
                vistas[nombre] = md.distribution(req.name)
            except md.PackageNotFoundError:
                raise SystemExit(f"{req.name} no está instalado: uv sync antes de generar las licencias")
        requisitos = [Requirement(r) for r in (vistas[nombre].requires or [])]
        # Sin extra: lo de siempre (solo la primera vez); con extras: lo que añade cada uno.
        if nueva:
            pendientes += [(r, "") for r in requisitos]
        for e in req.extras:
            pendientes += [(r, e) for r in requisitos if r.marker is not None and "extra" in str(r.marker)]
    return vistas


def licencia(dist: md.Distribution) -> str:
    meta = dist.metadata
    if meta.get("License-Expression"):
        return meta["License-Expression"]
    texto = (meta.get("License") or "").strip()
    clasificadores = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or []
                      if c.startswith("License ::")]
    if texto and "\n" not in texto and len(texto) <= 200:
        return texto
    if clasificadores:
        return "; ".join(clasificadores)
    return texto.splitlines()[0] if texto else "(no declarada en los metadatos)"


def textos(dist: md.Distribution) -> list[tuple[str, str]]:
    """(nombre del fichero, contenido) de los ficheros de licencia que trae la distribución."""
    salida = []
    for f in sorted(dist.files or [], key=str):
        ruta = str(f).replace("\\", "/")
        if ".dist-info/" in ruta and FICHEROS_LICENCIA.search(ruta):
            texto = f.locate().read_text(encoding="utf-8", errors="replace")
            salida.append((ruta.split(".dist-info/", 1)[1], texto))
    if not salida:  # algunas (p. ej. con setuptools antiguos) la llevan solo en el campo License
        texto = (dist.metadata.get("License") or "").strip()
        if "\n" in texto or len(texto) > 200:
            salida.append(("METADATA (campo License)", texto))
    nombre = canonicalize_name(dist.metadata["Name"])
    if not salida and nombre in SIN_TEXTO:
        salida.append(SIN_TEXTO[nombre])
    return salida


def bloque(titulo: str, version: str, lic: str, ficheros: list[tuple[str, str]], ya: dict[str, str]) -> str:
    partes = ["=" * 78, f"{titulo} {version}".rstrip(), f"Licencia / License: {lic}", "=" * 78]
    if not ficheros:
        partes.append("(La distribución instalada no trae el texto de la licencia; ver su página.)")
    for nombre, texto in ficheros:
        texto = texto.replace("\r\n", "\n").strip("\n")
        huella = hashlib.sha256(texto.encode()).hexdigest()
        partes.append(f"--- {nombre} ---")
        if huella in ya:
            partes.append(f"(Mismo texto que el de {ya[huella]}, más arriba.)")
        else:
            ya[huella] = f"{titulo} ({nombre})"
            partes.append(texto)
    return "\n".join(partes) + "\n\n"


def main() -> None:
    dists = cierre(dependencias_de_ejecucion())
    dists.pop("anonimizador", None)
    ya: dict[str, str] = {}
    cuerpo = []
    resumen = []

    python = Path(sys.base_prefix) / "LICENSE.txt"
    v = ".".join(map(str, sys.version_info[:3]))
    resumen.append(f"Python {v}: PSF-2.0 (+ bibliotecas de su build de Windows)")
    cuerpo.append(bloque("Python", v, "PSF-2.0 (con las licencias de las bibliotecas de C de su build)",
                         [("LICENSE.txt", python.read_text(encoding="utf-8", errors="replace"))], ya))

    pyi = md.distribution("pyinstaller")
    resumen.append(f"PyInstaller {pyi.version} (cargador del .exe): {licencia(pyi)}")
    cuerpo.append(bloque("PyInstaller (bootloader)", pyi.version, licencia(pyi), textos(pyi), ya))

    for nombre in sorted(dists):
        d = dists[nombre]
        lic = licencia(d)
        resumen.append(f"{d.metadata['Name']} {d.version}: {lic}")
        cuerpo.append(bloque(d.metadata["Name"], d.version, lic, textos(d), ya))

    cabecera = (
        "Anonimizador: avisos de terceros / third-party notices\n\n"
        "El programa se distribuye bajo GNU GPL v3 o posterior (ver LICENSE). Lleva dentro el\n"
        "software de terceros de esta lista, cada uno con su licencia, cuyo texto sigue.\n"
        "This program is distributed under the GNU GPL v3 or later (see LICENSE). It bundles the\n"
        "third-party software listed below, each under its own license, reproduced after the list.\n\n"
        "Generado con / generated by empaquetado/licencias.py\n\n"
        + "\n".join(f"- {linea}" for linea in resumen) + "\n\n\n"
    )
    SALIDA.write_text(cabecera + "".join(cuerpo), encoding="utf-8", newline="\n")
    print(f"{SALIDA.name}: {len(resumen)} componentes")
    for linea in resumen:
        print(" ", linea)


if __name__ == "__main__":
    main()
