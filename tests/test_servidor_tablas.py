"""API de tablas (CSV, solo ida) con el doble del núcleo de test_servidor (sin spaCy)."""

from __future__ import annotations

import threading
import time

import pytest
from fastapi.testclient import TestClient

from anonimizador import tablas
from anonimizador.modulos import TODOS as TODOS_MODULOS
from anonimizador.servidor import crear_app

from test_servidor import TOKEN, _ok, historial, motor_falso, web  # noqa: F401 (fixtures)

CSV = ("Informe de horas;;;\r\n"
       "Responsable;Operación;Horas;Teléfono\r\n"
       "Laura Pérez Gómez;Montaje;5.50;750123456\r\n"
       "Youssef El Amrani;Pintura;12.25;750654321\r\n"
       "Laura Pérez Gómez;Montaje;3.00;750123456\r\n"
       "Totales;;20.75;\r\n").encode("cp1252")


@pytest.fixture
def app(historial, web):
    a = crear_app(historial, TOKEN, motor_falso, web)
    a.state.preparacion.listo.wait(5)
    return a


@pytest.fixture
def cliente(app):
    with TestClient(base_url="http://127.0.0.1", app=app, headers={"X-Token": TOKEN}) as c:
        yield c


def _subir(c, contenido=CSV, nombre="horas por operación.csv", **params):
    return c.post("/api/tablas/analizar", params={"nombre": nombre, **params}, content=contenido,
                  headers={"Content-Type": "text/csv"})


def _semilla(app, tabla_id):
    return app.state.tablas.coger(tabla_id).analisis["semilla"]


def test_analizar_devuelve_analisis_sin_semilla_vista_y_catalogo(cliente, app):
    r = _ok(_subir(cliente))
    assert set(r) == {"tabla_id", "analisis", "vista", "catalogo"}
    an = r["analisis"]
    assert "semilla" not in an and "trozos" not in an
    assert _semilla(app, r["tabla_id"]) not in _subir(cliente).text
    assert an["archivo"]["nombre_salida"] == "horas por operación (anonimizado).csv"
    assert an["archivo"]["filas"] == 4 and an["cabecera"]["fila"] == 2
    assert [c["nombre"] for c in an["columnas"]] == ["Responsable", "Operación", "Horas", "Teléfono"]
    assert "Totales" in an["respetar"]
    assert r["vista"]["cabecera"][0] == "Responsable" and len(r["vista"]["filas"]) == 4
    assert "persona" in r["catalogo"]["tipos"] and r["catalogo"]["funcion_defecto"]
    # lo que el detector vio dentro de la vista previa se tapa ya en la vista
    celdas = [f["celdas"][0] for f in r["vista"]["filas"]]
    assert celdas[0]["r"] == "Laura Pérez Gómez" and celdas[0]["s"] != celdas[0]["r"]


def test_subida_en_multipart_con_fila_de_cabecera(cliente):
    r = _ok(cliente.post("/api/tablas/analizar", files={"archivo": ("horas.csv", CSV)},
                         data={"fila_cabecera": "1"}))
    assert r["analisis"]["cabecera"]["fila"] == 1


def test_otra_fila_de_cabecera_conserva_id_y_semilla(cliente, app):
    r = _ok(_subir(cliente))
    tid, semilla = r["tabla_id"], _semilla(app, r["tabla_id"])
    r1 = cliente.post(f"/api/tablas/{tid}/cabecera", json={"fila": 1})
    a = _ok(r1)
    assert a["tabla_id"] == tid and a["analisis"]["cabecera"]["fila"] == 1
    assert _semilla(app, tid) == semilla and semilla not in r1.text
    assert cliente.post(f"/api/tablas/{tid}/cabecera", json={"fila": 0}).status_code == 422
    assert cliente.post(f"/api/tablas/{tid}/cabecera", json={"fila": "x"}).status_code == 422


def test_previsualizar_con_otras_reglas(cliente):
    r = _ok(_subir(cliente))
    tid, reglas = r["tabla_id"], r["analisis"]["reglas"]
    todo_tal = {**reglas, "columnas": [{"tipo": c["tipo"], "regla": "tal"} for c in reglas["columnas"]]}
    v = _ok(cliente.post(f"/api/tablas/{tid}/previsualizar", json={"reglas": todo_tal, "viaje": "ida"}))
    assert v["cambian"] == 0 and all("s" not in c for f in v["filas"] for c in f["celdas"])
    fx = {**reglas, "columnas": {"2": {"tipo": "cifra", "regla": "funcion", "funcion": "x * y"}}}
    v = _ok(cliente.post(f"/api/tablas/{tid}/previsualizar", json={"reglas": fx}))
    assert v["errores"] and v["errores"][0]["columna"] == 2 and "y" in v["errores"][0]["error"]


def test_previsualizar_errores_comprensibles(cliente):
    tid = _ok(_subir(cliente))["tabla_id"]
    r = cliente.post(f"/api/tablas/{tid}/previsualizar", json={"reglas": {}, "viaje": "vuelta"})
    assert r.status_code == 422 and "todavía no está disponible" in r.json()["detail"]
    r = cliente.post(f"/api/tablas/{tid}/previsualizar", json={"reglas": "nada"})
    assert r.status_code == 422 and r.json()["detail"].startswith("No se han podido aplicar")
    r = cliente.post(f"/api/tablas/{tid}/previsualizar", json={"reglas": {"columnas": [{"tipo": 7}]}})
    assert r.status_code in (200, 422)
    r = cliente.post("/api/tablas/noexiste/previsualizar", json={})
    assert r.status_code == 404 and "ya no está cargada" in r.json()["detail"]


def test_descargar_misma_codificacion_nombre_y_contenido(cliente, app, historial):
    r = _ok(_subir(cliente))
    tid = r["tabla_id"]
    d = cliente.post(f"/api/tablas/{tid}/descargar", json={"reglas": r["analisis"]["reglas"], "viaje": "ida"})
    assert d.status_code == 200
    assert d.headers["content-type"] == "text/csv; charset=windows-1252"
    disp = d.headers["content-disposition"]
    assert disp.startswith("attachment;") and "filename*=UTF-8''horas%20por%20operaci%C3%B3n%20%28anonimizado%29.csv" in disp
    texto = d.content.decode("cp1252")
    assert texto.startswith("Informe de horas;;;\r\nResponsable;Operación;Horas;Teléfono\r\n")
    assert "Laura" not in texto and "750123456" not in texto and "Totales;" in texto
    # lo mismo que da el módulo con el análisis guardado (misma semilla) y el detector del motor
    t = app.state.tablas.coger(tid)
    esperado = tablas.anonimizar_bytes(t.contenido, t.analisis, r["analisis"]["reglas"],
                                       detector=tablas.detector_nucleo(motor_falso().detectar))
    assert d.content == esperado
    # solo ida: nada al historial
    assert historial.informes_completos() == []


def test_descargar_todo_tal_cual_es_identico(cliente):
    r = _ok(_subir(cliente))
    reglas = {**r["analisis"]["reglas"],
              "columnas": [{"tipo": c["tipo"], "regla": "tal"} for c in r["analisis"]["columnas"]]}
    d = cliente.post(f"/api/tablas/{r['tabla_id']}/descargar", json={"reglas": reglas})
    assert d.status_code == 200 and d.content == CSV


def test_descargar_con_regla_mala_422_sin_archivo(cliente):
    r = _ok(_subir(cliente))
    reglas = {**r["analisis"]["reglas"], "columnas": {"2": {"tipo": "cifra", "regla": "funcion", "funcion": "x * y"}}}
    d = cliente.post(f"/api/tablas/{r['tabla_id']}/descargar", json={"reglas": reglas})
    assert d.status_code == 422 and d.json()["detail"].startswith("Columna C (Horas):")
    d = cliente.post(f"/api/tablas/{r['tabla_id']}/descargar", json={"viaje": "vuelta"})
    assert d.status_code == 422


def test_descarga_en_utf8_con_tildes(cliente):
    datos = "Nombre;Ciudad\nLaura Pérez Gómez;Cádiz\nYoussef El Amrani;Jaén\n".encode("utf-8")
    r = _ok(_subir(cliente, datos, "año 2025.csv"))
    d = cliente.post(f"/api/tablas/{r['tabla_id']}/descargar", json={})
    assert d.headers["content-type"] == "text/csv; charset=utf-8"
    assert "filename*=UTF-8''a%C3%B1o%202025%20%28anonimizado%29.csv" in d.headers["content-disposition"]
    assert d.content.decode("utf-8").startswith("Nombre;Ciudad\n")


def test_415_y_vacios(cliente, historial, web):
    r = _subir(cliente, b"hola", "notas.txt")
    assert r.status_code == 415 and ".csv" in r.json()["detail"]
    r = _subir(cliente, b"", "vacia.csv")
    assert r.status_code == 400 and r.json()["detail"] == "El archivo está vacío."
    r = _subir(cliente, b"PK\x03\x04\x00\x00binario", "libro.csv")   # un Excel con otro nombre
    assert r.status_code == 422 and "CSV" in r.json()["detail"]
    # con tablas activo, un .csv no entra como informe
    r = cliente.post("/api/analizar", files={"archivo": ("tabla.csv", CSV)})
    assert r.status_code == 415 and "tablas" in r.json()["detail"]
    documentos = [m for m in TODOS_MODULOS if m.id == "documentos"]
    app = crear_app(historial, TOKEN, motor_falso, web, modulos=documentos)
    app.state.preparacion.listo.wait(5)
    with TestClient(base_url="http://127.0.0.1", app=app, headers={"X-Token": TOKEN}) as c:
        r = _subir(c)
        assert r.status_code == 415
        assert r.json()["detail"] == "Esta versión del programa no abre archivos .csv (tablas)."


def test_tope_de_subida_propio_de_tablas(cliente, monkeypatch):
    import anonimizador.servidor as srv

    monkeypatch.setattr(srv, "MAX_SUBIDA", 1000)   # el de documentos no limita las tablas
    grande = CSV + b"Ana Ruiz;Montaje;1.00;750111222\r\n" * 200
    assert len(grande) > 2000
    _ok(_subir(cliente, grande))
    assert cliente.post("/api/analizar", files={"archivo": ("x.txt", b"x" * 200_000)}).status_code == 413
    monkeypatch.setattr(srv, "MAX_SUBIDA_TABLAS", 1000)
    r = _subir(cliente, grande)
    assert r.status_code == 413 and r.json()["detail"] == "La tabla es demasiado grande (máximo 0 MB)."
    r = cliente.post("/api/tablas/analizar", files={"archivo": ("g.csv", grande)})
    assert r.status_code == 413


def test_tablas_caducan(cliente, app):
    tid = _ok(_subir(cliente))["tabla_id"]
    _ok(cliente.post(f"/api/tablas/{tid}/previsualizar", json={}))
    app.state.tablas._reloj = lambda: time.monotonic() + 4 * 60 * 60
    for ruta in ("previsualizar", "descargar", "cabecera"):
        r = cliente.post(f"/api/tablas/{tid}/{ruta}", json={"fila": 1})
        assert r.status_code == 404 and r.json()["detail"] == "Esta tabla ya no está cargada. Vuelve a abrir el archivo."


def test_pocas_tablas_a_la_vez_en_memoria(cliente):
    ids = [_ok(_subir(cliente))["tabla_id"] for _ in range(4)]
    assert cliente.post(f"/api/tablas/{ids[0]}/previsualizar", json={}).status_code == 404
    _ok(cliente.post(f"/api/tablas/{ids[-1]}/previsualizar", json={}))


def test_mientras_se_prepara_503(historial, web):
    soltar = threading.Event()

    def lento():
        soltar.wait(5)
        return motor_falso()

    app = crear_app(historial, TOKEN, lento, web)
    try:
        with TestClient(base_url="http://127.0.0.1", app=app, headers={"X-Token": TOKEN}) as c:
            r = _subir(c)
            assert r.status_code == 503 and "preparando" in r.json()["detail"]
    finally:
        soltar.set()


def test_exige_token(app):
    with TestClient(base_url="http://127.0.0.1", app=app) as c:
        assert _subir(c).status_code == 403


def test_probar_funcion(cliente):
    assert _ok(cliente.post("/api/tablas/probar-funcion", json={"texto": "x * k + 12"}))["ok"] is True
    r = _ok(cliente.post("/api/tablas/probar-funcion", json={"texto": "x * y"}))
    assert r["ok"] is False and "y" in r["error"]
    assert cliente.post("/api/tablas/probar-funcion", json={"texto": 3}).status_code == 422


# ----------------------------------------------------------------------------------- tipos propios

CSV_PROY = ("Proyecto;;Horas\r\n"
            "(43+11)x5 Uds.Ciudad Ejemplo;Montaje;5.50\r\n"
            "102 Unidades Metro Ejemplo;Pintura;3.00\r\n"
            "(43+11)x5 Uds.Ciudad Ejemplo;Montaje;2.00\r\n"
            "Totales;;10.50\r\n").encode("utf-8")
P = "propio:Proyecto"


def _crear(c, nombre, **kw):
    return c.post("/api/tablas/tipos", json={"nombre": nombre}, **kw)


def test_crear_listar_y_borrar_tipos_propios(cliente, historial):
    assert _ok(cliente.get("/api/tablas/tipos")) == {"propios": []}
    r = _ok(_crear(cliente, "  Proyecto "))
    assert r["tipo"]["id"] == P and r["tipo"]["nombre"] == "Proyecto" and r["tipo"]["prefijo"] == "PROYECTO"
    assert [o["v"] for o in r["tipo"]["reglas"]][:3] == ["etq", "inv", "tal"] and r["tipo"]["defecto"] == "etq"
    _ok(_crear(cliente, "Centro de coste"))
    assert [t["id"] for t in _ok(cliente.get("/api/tablas/tipos"))["propios"]] == [P, "propio:Centro de coste"]
    assert historial.tipos_tabla()["tipos"] == ["Proyecto", "Centro de coste"]      # guardado en el historial
    # el catálogo de una tabla nueva los trae
    cat = _ok(_subir(cliente, CSV_PROY, "p.csv"))["catalogo"]
    assert cat["propios"] == [P, "propio:Centro de coste"] and cat["tipos"][P]["propio"] is True
    # borrar (sin mayúsculas ni tildes); borrar otra vez no falla
    r = _ok(cliente.delete("/api/tablas/tipos", params={"nombre": "centro DE coste"}))
    assert [t["id"] for t in r["propios"]] == [P]
    assert _ok(cliente.delete("/api/tablas/tipos", params={"nombre": "Centro de coste"}))["propios"][0]["id"] == P


@pytest.mark.parametrize("nombre,mensaje", [
    ("", "Escribe el nombre del tipo."),
    ("   ", "Escribe el nombre del tipo."),
    (None, "Escribe el nombre del tipo."),
    (7, "Escribe el nombre del tipo."),
    ("x" * 41, "El nombre es demasiado largo: como mucho 40 letras."),
    ("¡¡ !!", "El nombre tiene que llevar alguna letra o cifra."),
    ("fecha", "«Fecha» ya está en la lista de tipos: elígelo ahí."),
    ("nif cif nie", "«NIF/CIF/NIE» ya está en la lista de tipos: elígelo ahí."),
    ("PROYÉCTO", "Ya tienes un tipo «Proyecto»."),
    ("proyecto.", "Ya tienes un tipo «Proyecto»."),
])
def test_crear_tipo_propio_422_comprensibles(cliente, nombre, mensaje):
    _ok(_crear(cliente, "Proyecto"))
    r = _crear(cliente, nombre)
    assert r.status_code == 422 and r.json()["detail"] == mensaje


def test_demasiados_tipos_propios(cliente, historial):
    from anonimizador.historial import MAX_TIPOS_TABLA

    historial.cambiar_tipos_tabla(lambda d: d["tipos"].extend(f"Tipo {k}" for k in range(MAX_TIPOS_TABLA)))
    r = _crear(cliente, "Uno más")
    assert r.status_code == 422 and r.json()["detail"].startswith(f"Ya tienes {MAX_TIPOS_TABLA} tipos propios")


def test_tipo_propio_en_la_vista_y_la_descarga(cliente):
    _ok(_crear(cliente, "Proyecto"))
    r = _ok(_subir(cliente, CSV_PROY, "p.csv"))
    tid, reglas = r["tabla_id"], r["analisis"]["reglas"]
    reglas["columnas"][0] = {"tipo": P}
    v = _ok(cliente.post(f"/api/tablas/{tid}/previsualizar", json={"reglas": reglas}))
    assert v["columnas"][0]["regla"] == "etq" and v["columnas"][0]["error"] is None
    assert [f["celdas"][0].get("s", f["celdas"][0]["r"]) for f in v["filas"]] == \
        ["[PROYECTO_1]", "[PROYECTO_2]", "[PROYECTO_1]", "Totales"]
    reglas["columnas"][0] = {"tipo": P, "regla": "inv"}
    d = cliente.post(f"/api/tablas/{tid}/descargar", json={"reglas": reglas})
    assert d.status_code == 200
    assert [f.split(";")[0] for f in d.text.splitlines()] == ["Proyecto", "Proyecto 1", "Proyecto 2", "Proyecto 1", "Totales"]


def test_recordar_el_tipo_de_una_columna_para_otros_archivos(cliente, historial, app):
    _ok(_crear(cliente, "Proyecto"))
    r = _ok(_subir(cliente, CSV_PROY, "p.csv"))
    assert [c["recordado"] for c in r["analisis"]["columnas"]] == [None, None, None]
    tid = r["tabla_id"]
    # la columna con nombre y la de sin nombre (por sus vecinas)
    assert _ok(cliente.post(f"/api/tablas/{tid}/recordar", json={"columna": 0, "tipo": P})) == {"recordado": True}
    assert _ok(cliente.post(f"/api/tablas/{tid}/recordar", json={"columna": 1, "tipo": P})) == {"recordado": True}
    assert historial.tipos_tabla()["columnas"] == {"proyecto": "Proyecto", "#1|proyecto|horas": "Proyecto"}
    # otro archivo con las mismas columnas: salen ya con el tipo, «recordado»
    r2 = _ok(_subir(cliente, CSV_PROY.replace(b"Proyecto;", b"PROYECTO ;"), "otro.csv"))
    assert [c["recordado"] for c in r2["analisis"]["columnas"]] == [P, P, None]
    assert r2["analisis"]["reglas"]["columnas"][0] == {"tipo": P, "regla": "etq", "regla2": None}
    assert r2["vista"]["filas"][0]["celdas"][0]["s"] == "[PROYECTO_1]"
    # también al cambiar la fila de la cabecera (aquí la misma fila, otra vez)
    r3 = _ok(cliente.post(f"/api/tablas/{r2['tabla_id']}/cabecera", json={"fila": 1}))
    assert r3["analisis"]["columnas"][0]["recordado"] == P
    # elegir un tipo del programa lo olvida
    assert _ok(cliente.post(f"/api/tablas/{tid}/recordar", json={"columna": 0, "tipo": "mixto"})) == {"recordado": False}
    assert historial.tipos_tabla()["columnas"] == {"#1|proyecto|horas": "Proyecto"}
    # borrar el tipo olvida sus columnas
    _ok(cliente.delete("/api/tablas/tipos", params={"nombre": "Proyecto"}))
    assert historial.tipos_tabla() == {"tipos": [], "columnas": {}}
    r4 = _ok(_subir(cliente, CSV_PROY, "p.csv"))
    assert [c["recordado"] for c in r4["analisis"]["columnas"]] == [None, None, None]
    # la semilla no sale en ninguna respuesta
    for x in (r, r2, r3, r4):
        assert _semilla(app, x["tabla_id"]) not in str(x)


def test_recordar_errores(cliente):
    _ok(_crear(cliente, "Proyecto"))
    tid = _ok(_subir(cliente, CSV_PROY, "p.csv"))["tabla_id"]
    for cuerpo in ({"columna": 9, "tipo": P}, {"columna": "0", "tipo": P}, {"columna": True, "tipo": P}, {"tipo": P}):
        r = cliente.post(f"/api/tablas/{tid}/recordar", json=cuerpo)
        assert r.status_code == 422 and r.json()["detail"] == "Esa columna no está en la tabla."
    assert cliente.post(f"/api/tablas/{tid}/recordar", json={"columna": 0, "tipo": "raro"}).status_code == 422
    # un tipo propio que no está guardado no se recuerda
    assert _ok(cliente.post(f"/api/tablas/{tid}/recordar", json={"columna": 0, "tipo": "propio:Otro"})) == {"recordado": False}
    r = cliente.post("/api/tablas/noexiste/recordar", json={"columna": 0, "tipo": P})
    assert r.status_code == 404 and "ya no está cargada" in r.json()["detail"]


def test_tipos_propios_exigen_token_y_el_modulo(app, historial, web):
    with TestClient(base_url="http://127.0.0.1", app=app) as c:
        assert c.get("/api/tablas/tipos").status_code == 403
        assert _crear(c, "Proyecto").status_code == 403
        assert c.delete("/api/tablas/tipos", params={"nombre": "x"}).status_code == 403
    documentos = [m for m in TODOS_MODULOS if m.id == "documentos"]
    a = crear_app(historial, TOKEN, motor_falso, web, modulos=documentos)
    with TestClient(base_url="http://127.0.0.1", app=a, headers={"X-Token": TOKEN}) as c:
        assert c.get("/api/tablas/tipos").status_code == 415
        assert _crear(c, "Proyecto").status_code == 415


def test_tipos_propios_del_tutorial_no_tocan_los_reales(cliente, historial):
    tut = {"X-Tutorial": "1"}
    _ok(_crear(cliente, "Proyecto", headers=tut))
    assert historial.tipos_tabla()["tipos"] == []
    assert [t["id"] for t in _ok(cliente.get("/api/tablas/tipos", headers=tut))["propios"]] == [P]
    assert _ok(cliente.get("/api/tablas/tipos"))["propios"] == []
