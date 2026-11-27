"""Detectores de datos dentro de un texto (personas, empresas, lugares, teléfonos…).

Un detector es una función que recibe una lista de textos distintos y devuelve, para cada uno,
sus trozos detectados como (inicio, fin, tipo), con los tipos del núcleo (PERSONA, CENTRO,
LOCALIDAD, DIRECCION, TELEFONO, CORREO, DNI, IBAN, NSS, FECHA_NAC, EXPEDIENTE, OTRO). Se le
llama una vez con todos los valores distintos de las columnas en las que hay que buscar, nunca
celda a celda.

- `detector_reglas`: sin modelo de lenguaje (formatos fijos, «Nombre Apellido» con nombre de pila
  conocido, «… S.L.», direcciones). Es el de por defecto y el de las pruebas.
- `detector_nucleo(detectar)`: el detector completo del programa (con el NER de spaCy), que el
  servidor carga en segundo plano (`servidor.cargar_motor_real`: `motor.detectar`). Junta los
  textos en lotes para no llamar al modelo una vez por valor.
"""

from __future__ import annotations

import bisect
import importlib
from typing import Callable, Iterable

Trozo = tuple[int, int, str]
Detector = Callable[[list[str]], list[list[Trozo]]]

# Tipo del núcleo -> tipo de dato de la tabla (los ids de TIPOS en perfil.py, más «lugar» y «otro»)
DE_NUCLEO = {
    "PERSONA": "persona", "PER": "persona", "PERSON": "persona",
    "CENTRO": "org", "ORG": "org", "ORGANIZACION": "org", "ORGANIZATION": "org",
    "LOCALIDAD": "lugar", "LOC": "lugar", "LOCATION": "lugar", "LUGAR": "lugar",
    "DIRECCION": "direccion", "TELEFONO": "telefono", "CORREO": "correo", "DNI": "nif", "NIF": "nif",
    "IBAN": "iban", "FECHA_NAC": "fecha", "FECHA": "fecha",
}


def tipo_tabla(tipo_nucleo: str) -> str:
    return DE_NUCLEO.get(str(tipo_nucleo).upper(), "otro")


def por_texto(f: Callable[[str], Iterable[Trozo]]) -> Detector:
    """Convierte una función de un texto en un detector de lotes."""
    def detector(textos: list[str]) -> list[list[Trozo]]:
        return [list(f(t)) for t in textos]
    return detector


def detector_reglas(textos: list[str]) -> list[list[Trozo]]:
    d = importlib.import_module("anonimizador.nucleo.detectar")   # el paquete exporta la función, no el módulo
    out = []
    for t in textos:
        try:
            cands = d._formato_fijo(t) + d._direcciones(t, False) + d._centros(t, False) + d._personas_reglas(t)
            aceptados = d._resolver(cands, t)
            out.append(sorted((c.inicio, c.fin, c.tipo) for c in aceptados))
        except Exception:  # noqa: BLE001 — si cambian las capas internas, al menos lo de formato fijo
            out.append(sorted((m.start(), m.end(), tipo) for tipo, rx in (("TELEFONO", d.RE_TEL), ("CORREO", d.RE_CORREO))
                              for m in rx.finditer(t)))
    return out


SEPARADOR = "\n\n"


def detector_nucleo(detectar: Callable | None = None, lote: int = 20000) -> Detector:
    """Detector con el motor completo. `detectar(texto) -> (hallazgos, datos)` como el del núcleo;
    None: el del núcleo (importa spaCy la primera vez que se usa)."""
    def detector(textos: list[str]) -> list[list[Trozo]]:
        nonlocal detectar
        if detectar is None:
            from ..nucleo import detectar as _d
            detectar = _d
        out: list[list[Trozo]] = [[] for _ in textos]
        i = 0
        while i < len(textos):
            inicios, partes, largo, j = [], [], 0, i
            while j < len(textos) and (not partes or largo + len(textos[j]) <= lote):
                inicios.append(largo)
                partes.append(textos[j])
                largo += len(textos[j]) + len(SEPARADOR)
                j += 1
            junto = SEPARADOR.join(partes)
            hallazgos, _datos = detectar(junto)
            for h in hallazgos:
                k = bisect.bisect_right(inicios, h.inicio) - 1
                ini, fin = h.inicio - inicios[k], h.fin - inicios[k]
                if k < 0 or fin > len(partes[k]):
                    continue      # cruza de un valor a otro: no vale
                out[i + k].append((ini, fin, h.tipo))
            i = j
        return [sorted(set(x)) for x in out]
    return detector
