"""Tipos propios («Proyecto»): nombre y prefijo, reglas, coherencia, columnas que van juntas y
columnas recordadas de otro archivo."""

from __future__ import annotations

import pytest
from conftest import DetectorFalso
from test_tablas_reglas import _bytes, _horas, columna, correr

from anonimizador import tablas
from anonimizador.tablas.catalogo import info_tipo, opciones, regla_defecto, reglas_validas

P = "propio:Proyecto"
FILAS = [["Proyecto", "Horas", "Nota"],
         ["(43+11)x5 Uds.Ciudad Ejemplo", "5", "a"],
         ["102 Unidades Metro Ejemplo", "3", "b"],
         ["(43+11)x5 Uds.Ciudad Ejemplo", "2", "c"],
         ["Totales", "10", ""]]


@pytest.mark.parametrize("nombre,prefijo", [
    ("Proyecto", "PROYECTO"), ("  centro   de coste ", "CENTRO_DE_COSTE"), ("Línea/Área", "LINEA_AREA"),
    ("Código ñandú 2", "CODIGO_NANDU_2"), ("¡¡!!", ""), ("", ""),
])
def test_prefijo_del_nombre(nombre, prefijo):
    assert tablas.prefijo_propio(nombre) == prefijo


def test_nombre_y_validez_del_tipo():
    assert tablas.nombre_propio(P) == "Proyecto"
    assert tablas.nombre_propio("propio:  Centro\tde  coste ") == "Centro de coste"
    assert tablas.tipo_propio(" Proyecto ") == P
    for malo in ("propio:", "propio:   ", "propio:!!", "propio:" + "x" * 41, "persona", None, 3):
        assert tablas.nombre_propio(malo) is None
    assert tablas.nombre_propio("propio:" + "x" * 40)
    assert info_tipo(P) == {"nombre": "Proyecto", "prefijo": "PROYECTO", "propio": True}
    assert info_tipo("propio:!!") is None and info_tipo("persona")["prefijo"] == "PERSONA"


def test_reglas_del_tipo_propio():
    ops = opciones(P, "PROYECTO", distintos=50)
    assert [o["v"] for o in ops] == ["etq", "inv", "tal"]
    assert ops[0]["t"] == "Etiqueta → [PROYECTO_1]" and ops[1]["t"] == "Nombre inventado → Proyecto 1"
    assert regla_defecto(P) == ("etq", None)
    assert reglas_validas(P) == {"etq", "inv", "tal", "mano"}   # «mano», como en todos, si hay pocos valores
    assert "mano" in [o["v"] for o in opciones(P, distintos=3)]


def test_etiqueta_por_defecto_mismo_valor_misma_etiqueta_y_totales_respetados():
    _, salida, _ = correr(FILAS, {0: {"tipo": P, "regla": None}})
    assert columna(salida, 0) == ["[PROYECTO_1]", "[PROYECTO_2]", "[PROYECTO_1]", "Totales"]
    assert columna(salida, 1) == ["5", "3", "2", "10"]


def test_nombre_inventado_y_tal_cual():
    _, salida, _ = correr(FILAS, {0: {"tipo": P, "regla": "inv"}})
    assert columna(salida, 0) == ["Proyecto 1", "Proyecto 2", "Proyecto 1", "Totales"]
    _, salida, _ = correr(FILAS, {0: {"tipo": P, "regla": "tal"}})
    assert columna(salida, 0) == [f[0] for f in FILAS[1:]]


def test_prefijo_con_espacios_y_tildes():
    _, salida, _ = correr(FILAS, {0: {"tipo": "propio:Línea de producción", "regla": "etq"}})
    assert columna(salida, 0)[0] == "[LINEA_DE_PRODUCCION_1]"


def test_dos_columnas_del_mismo_tipo_comparten_numeros():
    filas = [["Origen", "Destino"], ["Obra Norte", "Obra Sur"], ["Obra Sur", "Obra Norte"]]
    _, salida, _ = correr(filas, {0: {"tipo": P, "regla": "etq"}, 1: {"tipo": P, "regla": "etq"}})
    assert salida == [["[PROYECTO_1]", "[PROYECTO_2]"], ["[PROYECTO_2]", "[PROYECTO_1]"]]


def test_vista_previa_lleva_las_opciones_y_el_texto_corto():
    b = _bytes(FILAS)
    a = tablas.analizar(b, "x.csv")
    reglas = tablas.reglas_por_defecto(a)
    reglas["columnas"][0] = {"tipo": P}
    v = tablas.previsualizar(a, reglas)
    c = v["columnas"][0]
    assert c["tipo"] == P and c["regla"] == "etq" and c["corto"] == "etiqueta" and c["error"] is None
    assert [o["v"] for o in c["opciones"]][:3] == ["etq", "inv", "tal"]
    assert v["filas"][0]["celdas"][0]["s"] == "[PROYECTO_1]"
    assert v["filas"][0]["celdas"][0]["t"] == P


def test_validar_rechaza_tipo_propio_sin_nombre_y_reglas_que_no_son_suyas():
    a = tablas.analizar(_bytes(FILAS), "x.csv")
    errs = tablas.validar(a, {"columnas": [{"tipo": "propio:  ", "regla": "etq"}]})
    assert errs and "Tipo desconocido" in errs[0]["error"]
    errs = tablas.validar(a, {"columnas": [{"tipo": P, "regla": "factor"}]})
    assert errs and errs[0]["error"] == "La regla «factor» no vale para proyecto."
    assert tablas.validar(a, {"columnas": [{"tipo": P, "regla": "inv"}]}) == []


def test_columna_que_va_con_otra_sigue_su_numero():
    """El caso de la usuaria: código de proyecto (A) y, al lado, una columna sin nombre con la
    descripción («(12+6) x8 Tranvía Lumen»), que va con el código. Con un tipo propio, la etiqueta
    y el nombre inventado siguen al código; sin «Tapar juntas», cada descripción va por su lado."""
    det = DetectorFalso()
    a, s, _ = correr(_horas(), {1: {"tipo": P, "regla": "etq"}}, detector=det)
    assert [(e["a"], e["b"]) for e in a["enlaces"]] == [(0, 1)]
    out = columna(s, 1)
    assert out[:5] == [f"[PROYECTO_{k}]" for k in range(1, 6)] and out[5] == out[0]
    _, s, _ = correr(_horas(), {1: {"tipo": P, "regla": "inv"}}, detector=det)
    assert columna(s, 1)[:6] == ["Proyecto 1", "Proyecto 2", "Proyecto 3", "Proyecto 4", "Proyecto 5", "Proyecto 1"]
    # sin tapar juntas: el número sale del valor de la propia columna (aquí, igual por valor)
    _, s, _ = correr(_horas(), {1: {"tipo": P, "regla": "etq"}}, detector=det, enlaces=[False])
    out = columna(s, 1)
    assert out[:5] == [f"[PROYECTO_{k}]" for k in range(1, 6)] and out[5] == out[0]
    # el código sigue con su regla
    assert columna(s, 0)[0] != _horas()[1][0]


def test_clave_de_columna():
    nombres = ["Proyecto", "", "Horas", "", ""]
    assert tablas.clave_columna(nombres, 0) == "proyecto"
    assert tablas.clave_columna(["PROYECTO."], 0) == tablas.clave_columna([" proyécto "], 0) == "proyecto"
    assert tablas.clave_columna(nombres, 1) == "#1|proyecto|horas"
    assert tablas.clave_columna(nombres, 3) == "#3|horas|"
    assert tablas.clave_columna(nombres, 4) is None      # sin nombre y sin vecinas con nombre: no se recuerda
    assert tablas.clave_columna(nombres, 9) is None


def test_columna_sin_nombre_recordada_por_sus_vecinas():
    b = _bytes(_horas())
    clave = tablas.clave_columna(["Proyecto", "", "Operación descriptiva", "Horas"], 1)
    assert clave == "#1|proyecto|operacion descriptiva"
    a = tablas.analizar(b, "x.csv", DetectorFalso(), recordados={clave: "Proyecto"})
    assert [c["recordado"] for c in a["columnas"]] == [None, P, None, None]


def test_columna_recordada_sale_con_su_tipo_propio():
    b = _bytes(FILAS)
    a = tablas.analizar(b, "x.csv", recordados={"proyecto": "Proyecto", "horas": "!!", "otra": "Cliente"})
    cols = a["columnas"]
    assert cols[0]["recordado"] == P and cols[0]["tipo"] != P      # el detectado se queda en «tipo»
    assert cols[1]["recordado"] is None and cols[2]["recordado"] is None
    assert a["reglas"]["columnas"][0] == {"tipo": P, "regla": "etq", "regla2": None}
    v = tablas.previsualizar(a)
    assert v["filas"][0]["celdas"][0]["s"] == "[PROYECTO_1]"
    assert tablas.analizar(b, "x.csv")["columnas"][0]["recordado"] is None


def test_catalogo_con_tipos_propios():
    cat = tablas.catalogo(["Proyecto", "¡¡!!", "Centro de coste"])
    assert cat["propios"] == [P, "propio:Centro de coste"]
    t = cat["tipos"][P]
    assert t["nombre"] == "Proyecto" and t["prefijo"] == "PROYECTO" and t["propio"] is True
    assert t["defecto"] == "etq" and [o["v"] for o in t["reglas"]] == ["etq", "inv", "tal", "mano"]
    assert "persona" in cat["tipos"] and not cat["tipos"]["persona"].get("propio")
    assert tablas.catalogo()["propios"] == []
