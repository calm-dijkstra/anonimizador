"""Modo tutorial con las piezas reales: el informe de ejemplo, la respuesta simulada de la IA y los
archivos de ejemplo/ (que tienen que seguir cuadrando con el núcleo; si no, `ejemplos/generar.py`)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anonimizador.historial import CifradorNulo, Historial
from anonimizador.servidor import carpeta_web, crear_app

TOKEN = "token-tutorial"
TUT = {"X-Tutorial": "1"}
RAIZ = Path(__file__).resolve().parent.parent
INFORME = carpeta_web() / "tutorial" / "informe-ejemplo.docx"
EJEMPLOS = RAIZ / "ejemplos"
REALES = ["Rosalía Ferrer Ibáñez", "99999999R", "Calle de los Almendros 14, 2.º B", "762 48 73 90",
          "rosalia.ferrer@example.com", "SS-2025/01473", "Marta Salinas Vega"]


@pytest.fixture(scope="module")
def cliente(tmp_path_factory):
    h = Historial(tmp_path_factory.mktemp("tut") / "historial.sqlite", CifradorNulo())
    app = crear_app(h, TOKEN)
    assert app.state.preparacion.listo.wait(180)
    assert app.state.preparacion.error is None
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Token": TOKEN}) as c:
        yield c
    h.cerrar()


def _ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def _anonimizar(c, modo, nombre="Informe social de seguimiento (ejemplo).docx", practicar=False, h=TUT):
    a = _ok(c.post("/api/analizar", headers=h, files={"archivo": (nombre, INFORME.read_bytes())}))
    excluidos, tapar = [], []
    if practicar:  # lo del paso 4: quitar la marca del perro y tapar a mano la empresa
        excluidos = [d["id"] for d in a["datos"] if d["valor"] == "Canelo"]
        assert excluidos, "el ejemplo ya no marca «Canelo»: revisa el paso 4 del tutorial"
        t = a["texto"]
        i = t.find("Limpiezas Brillante")
        while i >= 0:
            tapar.append({"inicio": i, "fin": i + len("Limpiezas Brillante")})
            i = t.find("Limpiezas Brillante", i + 1)
        assert tapar
    return a, _ok(c.post("/api/anonimizar", headers=h, json={
        "documento_id": a["documento_id"], "modo": modo, "excluidos": excluidos, "tapar": tapar, "quitar": [],
        "usar_previo": None}))


def _restaurar(c, texto, informe_id, h=TUT, nombre=None, contenido=None, confianza="seguro"):
    if contenido is not None:
        resp = _ok(c.post("/api/respuestas", headers=h, files={"archivo": (nombre, contenido)}))
    else:
        resp = _ok(c.post("/api/respuestas", headers=h, json={"texto": texto}))
    assert resp["candidatos"] and resp["candidatos"][0]["informe_id"] == informe_id
    # con etiquetas, por su código («seguro»); con nombres inventados, por parecido
    assert resp["candidatos"][0]["confianza"] == confianza, resp["candidatos"][0]
    url = f"/api/respuestas/{resp['respuesta_id']}/restaurar"
    return resp, _ok(c.post(url, headers=h, json={"informe_id": informe_id, "correcciones": {}})), url


@pytest.mark.parametrize("modo", ["etiquetas", "seudonimos"])
@pytest.mark.parametrize("practicar", [False, True])
def test_respuesta_simulada_restaura_con_un_aviso(cliente, modo, practicar):
    antes = _ok(cliente.get("/api/historial"))
    _ok(cliente.post("/api/tutorial"))
    _, anon = _anonimizar(cliente, modo, practicar=practicar)
    tabla = {f["dato_id"]: f for f in anon["tabla"]}
    texto = _ok(cliente.post("/api/tutorial/respuesta", headers=TUT, json={"informe_id": anon["informe_id"]}))["texto"]
    assert len(texto) > len(anon["texto_anonimizado"])          # ampliada
    assert not any(v in texto for v in REALES)                   # sin datos reales
    if practicar:
        assert "Limpiezas Brillante" not in texto and "Canelo" in texto

    _, res, url = _restaurar(cliente, texto, anon["informe_id"],
                             confianza="seguro" if modo == "etiquetas" else "muy_probable")
    assert len(res["avisos"]) == 1, res["avisos"]
    aviso = res["avisos"][0]
    assert aviso["tipo"] == "deformada" and aviso["sugerencia"]
    if modo == "etiquetas":  # la IA «le ha quitado el código» a una etiqueta; las demás lo llevan
        assert aviso["encontrado"] == "[PERSONA_1]" and f"[{anon['codigo']}-" in texto
    fila = tabla[aviso["sugerencia"]["dato_id"]]
    assert aviso["sugerencia"]["valor"] == fila["valor"]
    for v in REALES:
        assert v in res["texto"], v

    # resolverlo como la página: «Sustituir por …» manda la corrección con el sustituto
    res2 = _ok(cliente.post(url, headers=TUT, json={"informe_id": anon["informe_id"],
                                                    "correcciones": {aviso["encontrado"]: fila["sustituto"]}}))
    assert res2["avisos"] == []
    for f in anon["tabla"]:
        assert f["sustituto"] not in res2["texto"], f
    assert _ok(cliente.get("/api/historial")) == antes            # el historial real, intacto
    _ok(cliente.delete("/api/tutorial"))


def test_archivos_de_ejemplo_cuadran(cliente):
    """ejemplos/: el informe anonimizado con «Etiquetas numeradas» sin tocar marcas + la respuesta
    de ejemplo → se reconoce de qué informe viene y sale un único aviso."""
    informe = EJEMPLOS / "Informe social de seguimiento (ejemplo).docx"
    respuesta = EJEMPLOS / "Respuesta de la IA (ejemplo).docx"
    assert informe.read_bytes() == INFORME.read_bytes(), "el informe del tutorial y el de ejemplos/ difieren"
    assert (EJEMPLOS / "LEEME.txt").is_file()
    _ok(cliente.post("/api/tutorial"))
    _, anon = _anonimizar(cliente, "etiquetas", nombre=informe.name)
    _, res, _ = _restaurar(cliente, None, anon["informe_id"], nombre=respuesta.name, contenido=respuesta.read_bytes())
    assert len(res["avisos"]) == 1 and res["avisos"][0]["sugerencia"], res["avisos"]
    assert "Rosalía Ferrer Ibáñez" in res["texto"]
    _ok(cliente.delete("/api/tutorial"))
