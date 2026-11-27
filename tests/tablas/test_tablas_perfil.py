"""Detector de tipos sobre los dos ejemplos de la maqueta (y casos sueltos)."""

from __future__ import annotations

import json

import pytest
from conftest import col

from anonimizador import tablas


@pytest.fixture(scope="module")
def horas(horas_bytes):
    from conftest import DetectorFalso
    det = DetectorFalso()
    return tablas.analizar(horas_bytes, "horas por operación.csv", det), det


@pytest.fixture(scope="module")
def pedidos(pedidos_bytes):
    from conftest import DetectorFalso
    return tablas.analizar(pedidos_bytes, "pedidos a proveedores.csv", DetectorFalso())


def test_tipos_horas(horas):
    a, _ = horas
    assert [c["tipo"] for c in a["columnas"]] == \
        ["categoria", "categoria", "patron", "mixto", "categoria", "patron", "opdesc", "cifra"]
    assert a["archivo"]["meta"] == ["20.000 filas", "8 columnas", "separador «;»", "Windows-1252"]
    assert a["cabecera"]["fila"] == 2
    assert a["respetar"] == ["Totales"]


def test_razones_horas(horas):
    a, _ = horas
    assert col(a, "Coche")["razon"] == "2 valores, siempre letras"
    assert col(a, "Unidad de Modelo")["razon"] == "3 valores, del 1 al 3"
    assert col(a, "Project code")["razon"].endswith("encaja en PR-####")
    assert col(a, "CeCo")["razon"].endswith("encaja en CC#####.##")
    assert col(a, "Operación descriptiva")["razon"].endswith("empieza por un código ####[-C#]")
    assert col(a, "Total ALL")["razon"] == "decimales con punto"
    assert col(a, "")["razon"] == "cantidades + nombres propios"     # el detector ve los clientes
    assert col(a, "Project code")["prefijo"] == "PROYECTO" and col(a, "CeCo")["prefijo"] == "CECO"
    assert col(a, "Coche")["prefijo"] == "COCHE"


def test_patrones_y_piezas_fijas(horas):
    a, _ = horas
    assert [p["fija"] for p in col(a, "Project code")["patron"]["piezas"]] == [True, True, False]
    assert [p["fija"] for p in col(a, "CeCo")["patron"]["piezas"]] == [True, False, True, True]
    g = col(a, "Operación descriptiva")
    assert g["patron_codigo"]["texto"] == "####[-C#]" and g["regla"] == "var" and g["regla2"] == "etq"


def test_no_encajan_horas(horas):
    a, _ = horas
    c = col(a, "Project code")
    assert {"valor": "PR-44A7", "filas": 4, "nota": "no encaja: se tapa entero"} in c["no_encajan"]
    assert {"valor": "(vacío)", "filas": 3, "nota": "en 3 filas: se queda vacío"} in c["no_encajan"]
    assert c["no_encajan_filas"] == 4
    assert col(a, "CeCo")["no_encajan"][0] == {"valor": "CC4021", "filas": 2, "nota": "no encaja: se tapa entero"}
    g = col(a, "Operación descriptiva")["no_encajan"]
    assert g[0] == {"valor": "REPASO GENERAL", "filas": 9, "nota": "sin código: se tapa como descripción"}
    h = col(a, "Total ALL")
    assert h["no_encajan_filas"] == 6 and h["no_encajan"][0]["nota"].startswith("coma decimal: se lee como ")
    assert h["formato"] == {"dec": 2, "dp": ".", "miles": "", "pre": "", "suf": "", "neg": "-"}
    assert h["min"] > 0 and h["resumen"].startswith("de ")


def test_enlace_codigo_descripcion(horas):
    a, _ = horas
    assert [(e["a"], e["b"], e["texto"]) for e in a["enlaces"]] == \
        [(2, 3, "cada código tiene siempre la misma descripción")]


def test_hallados_y_valores(horas):
    a, _ = horas
    d = col(a, "")
    assert d["hallados"] and all(h["t"] == "org" for h in d["hallados"])
    assert col(a, "Coche")["valores"][0][0] == "A" and col(a, "Coche")["mano_sugerido"] == {"A": "Coche 1", "B": "Coche 2"}
    assert ["Totales", 0] not in col(a, "Área funcional de nivel 4")["valores"]
    assert any(v == "Totales" for v, _ in col(a, "Área funcional de nivel 4")["valores"])


def test_tipos_pedidos(pedidos):
    a = pedidos
    assert [c["tipo"] for c in a["columnas"]] == \
        ["ident", "fecha", "org", "nif", "persona", "correo", "importe", "porcentaje", "sino", "libre"]
    assert a["archivo"]["meta"][3] == "UTF-8" and a["cabecera"]["fila"] == 1 and a["respetar"] == []


def test_razones_pedidos(pedidos):
    a = pedidos
    assert col(a, "Nº pedido")["razon"].startswith("correlativo · ") and \
        col(a, "Nº pedido")["razon"].endswith("encaja en PED-2025-######")
    assert col(a, "Nº pedido")["resumen"] == "3.000 valores distintos (uno por fila)"
    assert col(a, "Fecha")["razon"].endswith("dd/mm/aaaa y números de Excel")
    assert col(a, "Proveedor")["razon"] == "cabecera «Proveedor» + S.L. / S.A."
    assert col(a, "CIF")["razon"].endswith("CIF con control válido")
    assert col(a, "Responsable")["razon"] == "cabecera «Responsable» + nombres conocidos"
    assert col(a, "Correo")["razon"] == "100 % nombre@dominio"
    assert col(a, "Importe")["razon"] == "coma decimal y €"
    assert col(a, "IVA")["razon"] == "3 valores: 4 %, 10 %, 21 %"
    assert col(a, "Pagado")["razon"] == "solo «Sí» y «No»"
    assert col(a, "Comentario")["razon"] == "frases; dentro hay personas y teléfonos"


def test_formatos_pedidos(pedidos):
    a = pedidos
    assert col(a, "Importe")["formato"] == {"dec": 2, "dp": ",", "miles": ".", "pre": "", "suf": " €", "neg": "-"}
    assert col(a, "IVA")["formato"]["suf"] == " %" and col(a, "IVA")["formato"]["dec"] == 0
    assert col(a, "IVA")["min"] == 4 and col(a, "IVA")["max"] == 21
    assert col(a, "Fecha")["fecha"]["texto"] == "dd/mm/aaaa"
    serie = [x for x in col(a, "Fecha")["no_encajan"] if x["nota"].startswith("número de Excel")]
    assert serie and "se lee como fecha (" in serie[0]["nota"]
    cif = col(a, "CIF")["no_encajan"]
    assert cif and cif[0]["nota"] == "le falta el dígito de control: se tapa entero"
    ped = col(a, "Nº pedido")["no_encajan"]
    assert ped and ped[0]["nota"] == "otro formato: se renumera igual"


def test_enlaces_pedidos(pedidos):
    assert [(e["a"], e["b"], e["texto"]) for e in pedidos["enlaces"]] == [
        (2, 3, "cada proveedor tiene siempre el mismo CIF"), (4, 5, "cada persona tiene siempre el mismo correo")]


def test_el_analisis_es_json(pedidos):
    assert json.loads(json.dumps(pedidos))["columnas"][0]["tipo"] == "ident"


def test_reglas_por_defecto(pedidos, horas):
    assert [c["regla"] for c in pedidos["reglas"]["columnas"]] == \
        ["renum", "tal", "inv", "inv", "inv", "coh", "tal", "tal", "tal", "buscar"]
    assert [c["regla"] for c in horas[0]["reglas"]["columnas"]] == \
        ["tal", "tal", "var", "buscar", "tal", "var", "var", "tal"]
    assert pedidos["reglas"]["enlaces"] == [True, True]
    opciones = [o["v"] for o in col(pedidos, "IVA")["reglas_posibles"]]
    assert opciones == ["tal", "factor", "funcion", "rangos", "tapar", "aleatorio", "mano"]   # «mano»: < 10 valores
    assert "mano" not in [o["v"] for o in col(pedidos, "Importe")["reglas_posibles"]]


def test_detector_una_vez_y_sin_repetir(horas):
    _, det = horas
    assert len(det.llamadas) == 1
    assert len(det.textos) == len(set(det.textos))


@pytest.mark.parametrize("cab,vals,tipo", [
    ("Teléfono", ["762 34 56 78", "755 98 12 40", "+34 799 11 22 33", "771 22 33 44"], "telefono"),
    ("IBAN", ["ES88 2100 0418 9223 3150 0020", "ES9021000813169876543210", "ES4000491500522987654321"], "iban"),
    ("Id", ["123e4567-e89b-12d3-a456-426614174000", "c56a4180-65aa-42ec-a945-5fd21dec0538",
            "6fa459ea-ee8a-3ca4-894e-db77e160355e"], "ident"),
    ("Código postal", ["28001", "08012", "41003", "46021"], "direccion"),
    ("Dirección", ["C/ Mayor, 3", "Avenida del Prado 21", "Calle de las Acacias 7, 2º B"], "direccion"),
    ("Cliente", ["Hermanos Villa", "Grupo Norte", "Talleres Sur"], "org"),
    ("Precio", ["12.50", "3.20", "8.75", "120.00"], "importe"),
    ("Activo", ["Sí", "No", "No", "Sí"], "sino"),
])
def test_tipos_sueltos(cab, vals, tipo):
    filas = [cab] + [vals[i % len(vals)] for i in range(40)]
    b = ("\r\n".join(filas) + "\r\n").encode()
    a = tablas.analizar(b, "x.csv")
    assert a["columnas"][0]["tipo"] == tipo, a["columnas"][0]["razon"]
