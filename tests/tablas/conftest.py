"""Utilidades de las pruebas del módulo de tablas: un detector falso (sin spaCy) y los CSV de ejemplo."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

from anonimizador.nucleo.detectar import RE_TEL
from anonimizador.nucleo.nombres import NOMBRES_SET, plegar

RAIZ = Path(__file__).resolve().parents[2]
GENERADOR = RAIZ / "ejemplos" / "tablas" / "generar.py"


def cargar_generador():
    spec = importlib.util.spec_from_file_location("generar_tablas", GENERADOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GEN = cargar_generador()
_RE_NOMBRE = re.compile(r"(?<!\w)([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+) ([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)(?!\w)")


class DetectorFalso:
    """Como el NER, pero de mentira: «Nombre Apellido» con nombre de pila conocido es PERSONA,
    los nombres de lugar inventados del generador son CENTRO (cliente) y los teléfonos, TELEFONO.
    Guarda cada llamada para comprobar que se le pregunta una vez por valor distinto."""

    def __init__(self, lugares=tuple(GEN.LUGARES)):
        self.lugares = list(lugares)
        self.llamadas: list[list[str]] = []

    @property
    def textos(self) -> list[str]:
        return [t for ll in self.llamadas for t in ll]

    def __call__(self, textos: list[str]) -> list[list[tuple[int, int, str]]]:
        self.llamadas.append(list(textos))
        out = []
        for t in textos:
            tz = []
            for m in _RE_NOMBRE.finditer(t):
                if plegar(m.group(1)) in NOMBRES_SET:
                    tz.append((m.start(), m.end(), "PERSONA"))
            for lugar in self.lugares:
                for m in re.finditer(rf"(?<!\w){re.escape(lugar)}(?!\w)", t):
                    tz.append((m.start(), m.end(), "CENTRO"))
            for m in RE_TEL.finditer(t):
                tz.append((m.start(), m.end(), "TELEFONO"))
            out.append(sorted(tz))
        return out


@pytest.fixture
def detector():
    return DetectorFalso()


@pytest.fixture(scope="session")
def horas_bytes() -> bytes:
    return GEN.horas(20_000)


@pytest.fixture(scope="session")
def pedidos_bytes() -> bytes:
    return GEN.pedidos(3_000)


def csv_de(texto: str, codificacion: str = "utf-8") -> bytes:
    return texto.encode(codificacion)


def col(analisis: dict, nombre: str) -> dict:
    return next(c for c in analisis["columnas"] if c["nombre"] == nombre)
