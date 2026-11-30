import sys
from datetime import datetime, timedelta

import pytest

from anonimizador.historial import CifradorNulo, FilaTabla, Historial


class Reloj:
    def __init__(self):
        self.t = datetime(2026, 11, 15, 10, 0, 0)

    def __call__(self):
        return self.t


def _hist(tmp_path, reloj=None, cifrador=None):
    return Historial(tmp_path / "h.sqlite", cifrador or CifradorNulo(), reloj=reloj or Reloj())


TABLA = [FilaTabla("p1", "PERSONA", "Laura Pérez Gómez", "Carmen Ortega Ruiz"),
         FilaTabla("l1", "LOCALIDAD", "Fuentecilla del Prado", "Villamar de Arriba")]


def _guardar(h, nombre="Informe visita.docx", modo="seudonimos", texto="Laura vive en Fuentecilla.", tabla=TABLA):
    return h.guardar(nombre=nombre, formato="docx", modo=modo, original=b"\x00original\xff",
                     texto_original=texto, texto_anonimizado="Carmen vive en Villamar.", tabla=tabla,
                     reemplazos=[{"inicio": 0, "fin": 5, "nuevo": "Carmen", "dato_id": "p1"}])


def test_guardar_y_recuperar(tmp_path):
    h = _hist(tmp_path)
    inf = _guardar(h)
    otra = h.obtener(inf.informe_id)
    assert otra.nombre == "Informe visita.docx"
    assert otra.fecha == "2026-11-15T10:00:00"
    assert otra.n_datos == 2 and otra.estado == "anonimizado" and otra.restaurado_en is None
    assert otra.tabla == TABLA
    assert otra.reemplazos[0]["nuevo"] == "Carmen"
    assert h.original(inf.informe_id) == b"\x00original\xff"
    h.marcar_restaurado(inf.informe_id)
    assert h.obtener(inf.informe_id).estado == "restaurado"
    assert h.borrar(inf.informe_id) and h.obtener(inf.informe_id) is None
    assert h.tabla(inf.informe_id) == []
    assert not h.borrar(inf.informe_id)


def test_purga_segun_dias(tmp_path):
    reloj = Reloj()
    h = _hist(tmp_path, reloj)
    viejo = _guardar(h, "viejo.docx")
    reloj.t += timedelta(days=20)
    nuevo = _guardar(h, "nuevo.docx")
    reloj.t += timedelta(days=15)
    assert h.purgar() == 1
    assert h.obtener(viejo.informe_id) is None and h.obtener(nuevo.informe_id)
    h.guardar_ajustes({"borrar_tras_dias": 0})  # 0 = no borrar nunca
    reloj.t += timedelta(days=400)
    assert h.purgar() == 0


def test_previo_por_nombre_o_por_texto(tmp_path):
    h = _hist(tmp_path)
    inf = _guardar(h, "Informe Visita.docx", texto="Laura   vive\nen Fuentecilla.")
    assert h.buscar_previo("informe visita.docx", "otro texto")["informe_id"] == inf.informe_id
    assert h.buscar_previo("copia.docx", "Laura vive en Fuentecilla.")["informe_id"] == inf.informe_id
    assert h.buscar_previo("otro.docx", "otro texto") is None


def test_busqueda_en_nombre_y_valores_sin_tildes(tmp_path):
    h = _hist(tmp_path)
    a = _guardar(h, "Valoración dependencia.docx")
    b = _guardar(h, "Notas.txt", tabla=[FilaTabla("p1", "PERSONA", "Iñaki Gómez", "[PERSONA_1]")], modo="etiquetas")
    assert [i["informe_id"] for i in h.listar("VALORACION")] == [a.informe_id]
    por_valor = h.listar("perez")
    assert [i["informe_id"] for i in por_valor] == [a.informe_id]
    assert por_valor[0]["coincidencia_contenido"] == "Laura Pérez Gómez"
    assert h.listar("inaki")[0]["informe_id"] == b.informe_id
    assert [i["informe_id"] for i in h.listar("")] == [b.informe_id, a.informe_id]
    assert "coincidencia_contenido" not in h.listar("")[0]
    assert h.listar("nadie") == []


def test_seudonimos_ocupados_no_incluye_etiquetas(tmp_path):
    h = _hist(tmp_path)
    a = _guardar(h)
    _guardar(h, modo="etiquetas", tabla=[FilaTabla("p1", "PERSONA", "X", "[PERSONA_1]")])
    assert h.sustitutos_ocupados() == {"Carmen Ortega Ruiz", "Villamar de Arriba"}
    assert h.sustitutos_ocupados(excepto_informe=a.informe_id) == set()


def test_ajustes(tmp_path):
    h = _hist(tmp_path)
    assert h.ajustes() == {"modo_defecto": "etiquetas", "recordar_modo": False, "borrar_tras_dias": 30,
                           "siempre_tapar": [], "buscar_actualizaciones": True, "aviso_red_visto": False}
    r = h.guardar_ajustes({"modo_defecto": "seudonimos", "siempre_tapar": [" Fuentecilla ", "fuentecilla", ""],
                           "desconocido": 1})
    assert r["modo_defecto"] == "seudonimos" and r["siempre_tapar"] == ["Fuentecilla"]
    assert "desconocido" not in h.ajustes()
    for malo in ({"modo_defecto": "otro"}, {"borrar_tras_dias": -1}, {"borrar_tras_dias": "x"},
                 {"siempre_tapar": "Fuentecilla"}, {"buscar_actualizaciones": "no"}):
        with pytest.raises(ValueError):
            h.guardar_ajustes(malo)
    assert _hist(tmp_path).ajustes()["modo_defecto"] == "seudonimos"  # persiste


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI solo existe en Windows")
def test_dpapi_cifra_en_reposo(tmp_path):
    from anonimizador.historial import CifradorDPAPI

    c = CifradorDPAPI()
    assert c.descifrar(c.cifrar(b"")) == b""
    assert c.descifrar(c.cifrar("Laura Pérez".encode())) == "Laura Pérez".encode()
    h = _hist(tmp_path, cifrador=c)
    inf = _guardar(h, "Informe de Laura Pérez.docx")
    h.guardar_ajustes({"siempre_tapar": ["Mancomunidad Ribera Norte"]})
    h.cambiar_tipos_tabla(lambda d: d["tipos"].append("Obras Fuentecilla"))   # tipos propios: cifrados también
    assert h.obtener(inf.informe_id).tabla == TABLA
    h.cerrar()
    crudo = (tmp_path / "h.sqlite").read_bytes()
    assert b"\x00original\xff" not in crudo
    for secreto in ("Laura", "Fuentecilla", "Mancomunidad", "Villamar vive"):
        assert secreto.encode() not in crudo
        assert secreto.encode("utf-16-le") not in crudo
    # se reabre y se lee (misma clave de usuario)
    h2 = _hist(tmp_path, cifrador=CifradorDPAPI())
    assert h2.obtener(inf.informe_id).nombre == "Informe de Laura Pérez.docx"
    assert h2.buscar_previo("Informe de Laura Pérez.docx", "x")["informe_id"] == inf.informe_id
    # sin la clave de usuario (otro cifrador) no se lee
    h2.cerrar()
    with pytest.raises(Exception):
        Historial(tmp_path / "h.sqlite", CifradorNulo()).ajustes()


def test_tipos_propios_de_las_tablas(tmp_path):
    h = _hist(tmp_path)
    assert h.tipos_tabla() == {"tipos": [], "columnas": {}}

    def poner(d):
        d["tipos"] += [" Proyecto ", "proyecto", "PROYÉCTO", "", 3, "x" * 41, "Centro de coste"]
        d["columnas"].update({"proyecto": "PROYECTO", "#1|codigo|horas": "Centro de coste", "otra": "Nada", "": "Proyecto"})

    r = h.cambiar_tipos_tabla(poner)
    assert r == {"tipos": ["Proyecto", "Centro de coste"],
                 "columnas": {"proyecto": "Proyecto", "#1|codigo|horas": "Centro de coste"}}
    assert _hist(tmp_path).tipos_tabla() == r                      # persiste
    assert "tipos" not in h.ajustes() and "columnas" not in h.ajustes()
    h.guardar_ajustes({"modo_defecto": "seudonimos"})              # los ajustes no lo pisan
    h.borrar_todo()                                                # ni borrar el historial
    assert h.tipos_tabla() == r

    def quitar(d):
        d["tipos"].remove("Proyecto")

    assert h.cambiar_tipos_tabla(quitar) == {"tipos": ["Centro de coste"], "columnas": {"#1|codigo|horas": "Centro de coste"}}


def test_tipos_propios_con_limites(tmp_path):
    from anonimizador.historial import MAX_COLUMNAS_RECORDADAS, MAX_TIPOS_TABLA

    h = _hist(tmp_path)

    def muchos(d):
        d["tipos"] = [f"Tipo {k}" for k in range(MAX_TIPOS_TABLA + 5)]
        d["columnas"] = {f"col {k}": "Tipo 0" for k in range(MAX_COLUMNAS_RECORDADAS + 5)}

    r = h.cambiar_tipos_tabla(muchos)
    assert len(r["tipos"]) == MAX_TIPOS_TABLA and len(r["columnas"]) == MAX_COLUMNAS_RECORDADAS
    assert "col 0" not in r["columnas"] and f"col {MAX_COLUMNAS_RECORDADAS + 4}" in r["columnas"]   # se olvidan las viejas
