"""Ajustes: abrir solo rutas fijas (Ayuda, Acerca de), «Restablecer ajustes» y lo que guardan.

Sin modelo de lenguaje: el motor no hace falta para nada de esto.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from anonimizador import acerca
from anonimizador.historial import AJUSTES_DEFECTO, CifradorNulo, Historial
from anonimizador.servidor import carpeta_web, crear_app

TOKEN = "token-ajustes"
WEB = carpeta_web()


def sin_motor():
    raise RuntimeError("sin motor en esta prueba")


@pytest.fixture
def historial(tmp_path):
    h = Historial(tmp_path / "datos" / "historial.sqlite", CifradorNulo())
    yield h
    h.cerrar()


@pytest.fixture
def rutas(tmp_path):
    base = tmp_path / "programa"
    (base / "Ejemplos").mkdir(parents=True)
    (base / acerca.MANUAL).write_bytes(b"%PDF-1.7")
    (base / "THIRD_PARTY_NOTICES.txt").write_text("licencias", encoding="utf-8")
    return acerca.rutas_fijas(base, congelado=True)


@pytest.fixture
def abiertos(monkeypatch):
    lista: list[str] = []
    monkeypatch.setattr(acerca, "abrir_en_windows", lista.append)
    return lista


def _cliente(historial, rutas=None, **kw):
    return TestClient(base_url="http://127.0.0.1", app=crear_app(historial, TOKEN, sin_motor, WEB, rutas=rutas, **kw), headers={"X-Token": TOKEN})


# ---------------------------------------------------------------- abrir: solo rutas fijas


def test_abre_solo_las_rutas_fijas(historial, rutas, abiertos):
    with _cliente(historial, rutas) as c:
        for que in ("manual", "ejemplos", "licencias", "datos"):
            assert c.post(f"/api/abrir/{que}").json() == {"ok": True}, que
    assert abiertos == [str(rutas["manual"]), str(rutas["ejemplos"]), str(rutas["licencias"]),
                        str(historial.ruta.parent)]


def test_abrir_no_acepta_rutas_ni_claves_de_fuera(historial, rutas, abiertos):
    with _cliente(historial, rutas) as c:
        for malo in ("/api/abrir/C:%5CWindows%5Cnotepad.exe", "/api/abrir/..%2F..%2Fsecreto.txt",
                     "/api/abrir/otra", "/api/abrir/manual/../../x", "/api/abrir/manual?ruta=C:/x"):
            r = c.post(malo)
            if "?ruta=" in malo:   # los parámetros sobran: se abre el manual de siempre
                assert r.status_code == 200
            else:
                assert r.status_code == 404, malo
        # un cuerpo con una ruta tampoco cambia nada
        assert c.post("/api/abrir/ejemplos", json={"ruta": "C:/Windows"}).status_code == 200
    assert abiertos == [str(rutas["manual"]), str(rutas["ejemplos"])]


def test_abrir_exige_token(historial, rutas, abiertos):
    with TestClient(base_url="http://127.0.0.1", app=crear_app(historial, TOKEN, sin_motor, WEB, rutas=rutas)) as c:
        for ruta in ("/api/abrir/manual", "/api/abrir/codigo", "/api/ajustes/restablecer"):
            assert c.post(ruta).status_code == 403
            assert c.post(ruta, headers={"X-Token": "otro"}).status_code == 403
        assert c.get("/api/acerca").status_code == 403
    assert abiertos == []


def test_lo_que_no_existe_no_se_ofrece_ni_se_abre(historial, tmp_path, abiertos):
    vacias = acerca.rutas_fijas(tmp_path / "nada", congelado=True)
    with _cliente(historial, vacias) as c:
        d = c.get("/api/acerca").json()["disponibles"]
        assert d == {"manual": False, "ejemplos": False, "licencias": False, "datos": True,
                     "codigo": True, "problema": True}
        r = c.post("/api/abrir/manual")
        assert r.status_code == 404 and "programa" in r.json()["detail"]
    assert abiertos == []


def test_enlaces_al_repositorio_con_solo_la_version(historial, rutas, abiertos):
    with _cliente(historial, rutas) as c:
        c.post("/api/abrir/codigo")
        c.post("/api/abrir/problema")
        version = c.get("/api/acerca").json()["version"]
    assert abiertos[0] == acerca.REPOSITORIO
    url = urlsplit(abiertos[1])
    assert f"{url.scheme}://{url.netloc}{url.path}" == acerca.REPOSITORIO + "/issues/new"
    consulta = parse_qs(url.query)
    assert set(consulta) == {"body"}
    assert version in consulta["body"][0] and "desarrollo" in consulta["body"][0]


def test_en_preview_no_se_abre_nada(historial, rutas, abiertos):
    with TestClient(base_url="http://127.0.0.1", app=crear_app(historial, TOKEN, sin_motor, WEB, rutas=rutas, exigir_token=False)) as c:
        r = c.post("/api/abrir/manual")
        assert r.status_code == 409 and "prueba" in r.json()["detail"]
    assert abiertos == []


def test_si_windows_no_puede_abrirlo_lo_dice(historial, rutas, monkeypatch):
    def falla(destino):
        raise OSError("sin programa asociado")

    monkeypatch.setattr(acerca, "abrir_en_windows", falla)
    with _cliente(historial, rutas) as c:
        r = c.post("/api/abrir/manual")
    assert r.status_code == 500 and "Windows" in r.json()["detail"]


def test_rutas_del_paquete_y_de_desarrollo(tmp_path):
    paquete = acerca.rutas_fijas(tmp_path, congelado=True)
    assert paquete == {"manual": tmp_path / "Instrucciones del Anonimizador.pdf", "ejemplos": tmp_path / "Ejemplos",
                       "licencias": tmp_path / "THIRD_PARTY_NOTICES.txt"}
    desarrollo = acerca.rutas_fijas(congelado=False)
    raiz = Path(__file__).resolve().parents[1]
    assert desarrollo["manual"] == raiz / "docs" / "manual" / "Instrucciones del Anonimizador.pdf"
    assert desarrollo["ejemplos"] == raiz / "ejemplos" and desarrollo["ejemplos"].is_dir()
    assert desarrollo["licencias"].is_file()


# ---------------------------------------------------------------- Acerca de


def test_acerca_en_desarrollo(historial, rutas):
    with _cliente(historial, rutas) as c:
        a = c.get("/api/acerca").json()
    assert a["compilado"] is None          # sin compilado.txt: «desarrollo»
    assert a["version"] and a["licencia"] == "GPL-3.0"
    assert a["texto_version"] == f"Anonimizador {a['version']} (desarrollo) · Windows"
    assert a["carpeta_datos"] == str(historial.ruta.parent)


def test_fecha_de_compilacion_del_paquete(tmp_path, monkeypatch):
    f = tmp_path / "compilado.txt"
    f.write_text("2026-11-12\n", encoding="utf-8")
    monkeypatch.setattr(acerca, "_COMPILADO", f)
    assert acerca.fecha_compilacion() == "2026-11-12"
    assert acerca.texto_version("0.1.1", "2026-11-12") == "Anonimizador 0.1.1 (compilado el 2026-11-12) · Windows"


# ---------------------------------------------------------------- ajustes: guardar y restablecer


def test_restablecer_vuelve_a_lo_de_fabrica_sin_tocar_el_historial(historial, rutas):
    from anonimizador.historial import FilaTabla

    historial.guardar(nombre="Informe.txt", formato="txt", modo="etiquetas", original=b"texto Laura",
                      texto_original="texto Laura", texto_anonimizado="texto [K7Q-PERSONA_1]",
                      tabla=[FilaTabla("p1", "PERSONA", "Laura", "[K7Q-PERSONA_1]")], reemplazos=[], codigo="K7Q")
    with _cliente(historial, rutas) as c:
        c.put("/api/ajustes", json={"borrar_tras_dias": 7, "buscar_actualizaciones": False,
                                    "siempre_tapar": ["Fuentecilla"], "recordar_modo": True,
                                    "modo_defecto": "seudonimos"})
        r = c.post("/api/ajustes/restablecer").json()
        assert r["borrar_tras_dias"] == AJUSTES_DEFECTO["borrar_tras_dias"] == 30
        assert r["buscar_actualizaciones"] is True
        # lo de la pantalla de anonimizar se queda (quitar «Siempre tapar» destaparía datos)
        assert r["siempre_tapar"] == ["Fuentecilla"] and r["recordar_modo"] is True and r["modo_defecto"] == "seudonimos"
        assert c.get("/api/ajustes").json() == r
        assert len(c.get("/api/historial").json()) == 1
        assert c.get("/api/actualizaciones").json()["automatico"] is True


def test_los_ajustes_se_guardan_entre_arranques(tmp_path, rutas):
    ruta = tmp_path / "persistente" / "historial.sqlite"
    h = Historial(ruta, CifradorNulo())
    with _cliente(h, rutas) as c:
        c.put("/api/ajustes", json={"borrar_tras_dias": 90, "buscar_actualizaciones": False})
    h.cerrar()
    h = Historial(ruta, CifradorNulo())
    try:
        with _cliente(h, rutas) as c:
            a = c.get("/api/ajustes").json()
            assert a["borrar_tras_dias"] == 90 and a["buscar_actualizaciones"] is False
            assert c.get("/api/actualizaciones").json()["automatico"] is False
    finally:
        h.cerrar()


def test_restablecer_en_el_tutorial_no_toca_los_reales(historial, rutas):
    with _cliente(historial, rutas) as c:
        c.put("/api/ajustes", json={"borrar_tras_dias": 7})
        c.post("/api/tutorial")
        c.post("/api/ajustes/restablecer", headers={"X-Tutorial": "1"})
        assert c.get("/api/ajustes").json()["borrar_tras_dias"] == 7


# ---------------------------------------------------------------- la página


def test_la_pagina_trae_los_ajustes():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    js = (WEB / "ajustes.js").read_text(encoding="utf-8")
    assert 'id="b-ajustes"' in html and 'id="v-ajus"' in html and '<script src="ajustes.js">' in html
    # el tema ya no está en la cabecera; los controles del historial, en Ajustes
    assert 'class="seg theme"' not in html and 'id="h-todo"' not in html and 'id="h-auto"' not in html
    assert 'data-ir-ajustes="historial"' in html
    assert 'role="switch"' in html and 'aria-checked=' in html
    # la página no lleva direcciones de fuera: los enlaces los abre el servidor por su clave
    assert "https://" not in js and "github" not in js and acerca.REPOSITORIO not in html
    for clave in acerca.DESTINOS:
        assert f'data-abrir="{clave}"' in html, clave
