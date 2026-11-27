"""Rendimiento con el ejemplo grande (200.000 filas): análisis y exportación completos.

Imprime los tiempos (se ven con `pytest -s`). Los límites son holgados para que no falle en un PC
cargado; lo que se busca es que siga siendo interactivo (unos pocos segundos).
"""

from __future__ import annotations

import time

from conftest import GEN, DetectorFalso

from anonimizador import tablas


def test_200000_filas(tmp_path):
    ruta = tmp_path / "horas por operación.csv"
    ruta.write_bytes(GEN.horas(200_000))
    contenido = ruta.read_bytes()
    det = DetectorFalso()

    t0 = time.perf_counter()
    a = tablas.analizar(contenido, ruta.name, det)
    t1 = time.perf_counter()
    v = tablas.previsualizar(a)
    t2 = time.perf_counter()
    salida = b"".join(tablas.anonimizar(contenido, a, detector=det))
    t3 = time.perf_counter()

    print(f"\n200.000 filas ({len(contenido) / 1e6:.1f} MB): analizar {t1 - t0:.2f} s · "
          f"previsualizar {(t2 - t1) * 1000:.0f} ms · anonimizar {t3 - t2:.2f} s · "
          f"detector: {len(det.textos)} textos en {len(det.llamadas)} llamadas")
    assert a["archivo"]["filas"] == 200_000
    assert [c["tipo"] for c in a["columnas"]] == \
        ["categoria", "categoria", "patron", "mixto", "categoria", "patron", "opdesc", "cifra"]
    assert len(v["filas"]) == 15
    assert salida.count(b"\r\n") == contenido.count(b"\r\n")
    assert len(det.textos) == len(set(det.textos)) and len(det.llamadas) <= 2
    assert t1 - t0 < 30 and t3 - t2 < 30
