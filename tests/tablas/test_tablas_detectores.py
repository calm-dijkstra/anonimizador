"""Adaptadores de detector: el del núcleo por lotes y el de reglas (sin modelo)."""

from __future__ import annotations

import re
from types import SimpleNamespace

from anonimizador.tablas import detector_nucleo, detector_reglas, por_texto


def _detectar_falso(llamadas):
    def detectar(texto, siempre_tapar=()):
        llamadas.append(texto)
        hs = [SimpleNamespace(inicio=m.start(), fin=m.end(), tipo="PERSONA") for m in re.finditer(r"Marta Gil", texto)]
        # uno que cruza de un valor al siguiente: no vale
        i = texto.find("fin\n\nInicio")
        if i >= 0:
            hs.append(SimpleNamespace(inicio=i, fin=i + 11, tipo="OTRO"))
        return hs, []
    return detectar


def test_detector_nucleo_por_lotes_y_posiciones():
    llamadas = []
    det = detector_nucleo(_detectar_falso(llamadas), lote=40)
    textos = ["Hola Marta Gil", "nada", "Marta Gil y Marta Gil", "texto fin", "Inicio otro", "x" * 60]
    out = det(textos)
    assert out[0] == [(5, 14, "PERSONA")]
    assert out[1] == []
    assert out[2] == [(0, 9, "PERSONA"), (12, 21, "PERSONA")]
    assert out[3] == [] and out[4] == []
    assert len(llamadas) >= 2 and all("\n\n" in x or len(x) <= 60 for x in llamadas)


def test_detector_de_reglas():
    out = detector_reglas(["Llamar a Marta Gil, 762 34 56 78", "Entrega parcial", "Talleres Ibarra S.L."])
    assert ("PERSONA", "Marta Gil") in [(t, "Llamar a Marta Gil, 762 34 56 78"[a:b]) for a, b, t in out[0]]
    assert any(t == "TELEFONO" for _, _, t in out[0])
    assert out[1] == []
    assert any(t == "CENTRO" for _, _, t in out[2])


def test_por_texto():
    det = por_texto(lambda t: [(0, 1, "OTRO")] if t else [])
    assert det(["a", ""]) == [[(0, 1, "OTRO")], []]
