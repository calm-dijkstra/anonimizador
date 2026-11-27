"""Módulo «tablas»: anonimizar archivos CSV (solo ida, por ahora). Contrato en docs/contrato-tablas.md.

    analisis = analizar(contenido, "pedidos.csv", detector=None)
    vista = previsualizar(analisis, reglas)
    for trozo in anonimizar(contenido, analisis, reglas): ...
"""

from .api import (anonimizar, anonimizar_bytes, analizar, catalogo, clave_columna, previsualizar, probar_funcion,
                  reglas_por_defecto, tipo_propio_catalogo)
from .catalogo import (CORTO, MAX_NOMBRE_PROPIO, TIPOS, es_propio, limpiar_nombre, nombre_propio, prefijo_propio,
                       tipo_propio)
from .detectores import detector_nucleo, detector_reglas, por_texto
from .reglas import validar

DISPONIBLE = True

__all__ = [
    "CORTO", "DISPONIBLE", "MAX_NOMBRE_PROPIO", "TIPOS",
    "analizar", "anonimizar", "anonimizar_bytes", "catalogo", "clave_columna", "detector_nucleo", "detector_reglas",
    "es_propio", "limpiar_nombre", "nombre_propio", "por_texto", "prefijo_propio", "previsualizar", "probar_funcion",
    "reglas_por_defecto", "tipo_propio", "tipo_propio_catalogo", "validar",
]
