"""Módulos (familias de formatos) y qué módulos van activos en esta edición.

Un módulo agrupa lo que el programa sabe hacer con una familia de archivos: «documentos» (Word,
.txt, .md) y «tablas» (.csv). Cada edición del paquete lleva unos módulos (empaquetar.spec escribe
edicion.json junto a los datos del paquete). Qué módulos van activos sale, por este orden, de:

1. la opción `--modulos documentos,tablas` del lanzador (para desarrollo y preview);
2. el `edicion.json` del paquete (lo escribe el empaquetado);
3. si no hay ninguno de los dos, todos los que existen en el código.

Un módulo cuyo código no se puede importar (o que aún no se declara listo) queda inactivo.
"""

from __future__ import annotations

import importlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path

registro = logging.getLogger("anonimizador")

EDICION = Path(__file__).resolve().parent / "edicion.json"


@dataclass(frozen=True)
class Modulo:
    id: str
    nombre: str                    # visible
    extensiones: tuple[str, ...]   # en minúsculas, con el punto
    paquete: str | None = None     # código que tiene que poder importarse; None: va en el núcleo
    # Si lleva paquete, ese paquete tiene que declarar DISPONIBLE = True para contar como presente

    def presente(self) -> bool:
        if self.paquete is None:
            return True
        try:
            m = importlib.import_module(self.paquete)
        except Exception as e:  # noqa: BLE001 — falte o falle al importar: inactivo, el resto sigue
            if not isinstance(e, ImportError):
                registro.warning("El módulo %s no se ha podido cargar: %s", self.id, type(e).__name__)
            return False
        return getattr(m, "DISPONIBLE", False) is True

    def a_dict(self) -> dict:
        return {"id": self.id, "nombre": self.nombre, "extensiones": list(self.extensiones)}


TODOS: tuple[Modulo, ...] = (
    Modulo("documentos", "Documentos", (".docx", ".txt", ".md")),
    Modulo("tablas", "Tablas", (".csv",), "anonimizador.tablas"),
)
IDS = tuple(m.id for m in TODOS)


def leer_lista(texto: str) -> list[str]:
    """«documentos, tablas» -> ['documentos', 'tablas']. ValueError si alguno no existe."""
    ids = [p.strip().lower() for p in texto.split(",") if p.strip()]
    desconocidos = [i for i in ids if i not in IDS]
    if desconocidos:
        raise ValueError(f"Módulo desconocido: {', '.join(desconocidos)} (hay: {', '.join(IDS)})")
    return ids


def elegidos(opcion: str | None = None, edicion: Path | None = None) -> list[str]:
    """Ids pedidos: la opción, si no el edicion.json, si no todos. Sin mirar si están presentes."""
    if opcion:
        return leer_lista(opcion)
    edicion = EDICION if edicion is None else edicion
    if edicion.is_file():
        try:
            pedidos = json.loads(edicion.read_text(encoding="utf-8"))["modulos"]
            return [i for i in pedidos if i in IDS]
        except Exception as e:  # noqa: BLE001 — mal escrito: como sin él (lo que no va en el paquete no se importa)
            registro.warning("edicion.json no se ha podido leer: %s", type(e).__name__)
    return list(IDS)


def activos(opcion: str | None = None, edicion: Path | None = None) -> list[Modulo]:
    ids = set(elegidos(opcion, edicion))
    return [m for m in TODOS if m.id in ids and m.presente()]
