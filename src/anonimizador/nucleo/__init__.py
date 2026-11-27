"""Pieza A: texto → hallazgos, tablas, anonimizar, restaurar. Todo en local."""

from . import codigo
from .detectar import Dato, Hallazgo, cargar_motor, detectar
from .restaurar import Aviso, Reemplazo, restaurar
from .sustituir import anonimizar, construir_tabla, sustituto_extra

__all__ = [
    "Aviso", "Dato", "Hallazgo", "Reemplazo",
    "anonimizar", "cargar_motor", "codigo", "construir_tabla", "detectar", "restaurar", "sustituto_extra",
]
