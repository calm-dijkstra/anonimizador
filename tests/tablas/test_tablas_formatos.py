"""Formatos de celda: cifras, fechas, NIF/CIF/NIE, IBAN, patrones de código."""

from __future__ import annotations

import random
from datetime import datetime

import pytest

from anonimizador.nucleo.detectar import iban_valido
from anonimizador.tablas import formatos as fm


# ----------------------------------------------------------------------------------- cifras

@pytest.mark.parametrize("valores,esperado", [
    (["5.50", "3.25", "0.42", "412.30"], dict(dec=2, dp=".", miles="", pre="", suf="")),
    (["1.234,56 €", "845,00 €", "12.480,00 €"], dict(dec=2, dp=",", miles=".", pre="", suf=" €")),
    (["21 %", "10 %", "4 %"], dict(dec=0, dp=",", miles="", pre="", suf=" %")),
    (["$1,234.50", "$99.00", "$12,000.25"], dict(dec=2, dp=".", miles=",", pre="$", suf="")),
    (["1.234", "12.500", "300"], dict(dec=0, dp=",", miles=".", pre="", suf="")),        # «1.234»: miles
    (["0,5", "12,25", "3,75"], dict(dec=2, dp=",", miles="", pre="", suf="")),
])
def test_formato_de_columna(valores, esperado):
    f, ok = fm.inferir_formato_num([(v, 1) for v in valores])
    assert ok == 1
    assert {k: getattr(f, k) for k in esperado} == esperado


def test_un_valor_con_la_otra_convencion_no_cambia_el_formato():
    f, _ = fm.inferir_formato_num([("5.50", 100), ("3.25", 80), ("5,50", 1)])
    assert (f.dp, f.miles) == (".", "")
    assert fm.leer_num("5,50", f) == 5.5               # se lee igual
    assert fm.leer_num("5,50", f, estricto=True) is None   # pero no encaja


@pytest.mark.parametrize("x,f,txt", [
    (1234.5, fm.FormatoNum(2, ",", ".", "", " €"), "1.234,50 €"),
    (-1234.5, fm.FormatoNum(2, ",", ".", "", " €"), "-1.234,50 €"),
    (-12, fm.FormatoNum(2, ",", ".", "", " €", "()"), "(12,00 €)"),
    (1234567.891, fm.FormatoNum(2, ".", ",", "$", ""), "$1,234,567.89"),
    (21.4, fm.FormatoNum(0, ",", "", "", " %"), "21 %"),
    (0.004, fm.FormatoNum(2, ".", "", "", ""), "0.00"),
])
def test_escribir_con_formato(x, f, txt):
    assert fm.escribir_num(x, f) == txt


@pytest.mark.parametrize("v,x", [("-1.234,50 €", -1234.5), ("(12,00 €)", -12), ("1.234,56 €", 1234.56)])
def test_leer_negativos_y_simbolos(v, x):
    assert fm.leer_num(v, fm.FormatoNum(2, ",", ".", "", " €")) == pytest.approx(x)


# ----------------------------------------------------------------------------------- fechas

@pytest.mark.parametrize("v,dt,clase", [
    ("03/02/2025", datetime(2025, 2, 3), "dmy"),
    ("3-2-25", datetime(2025, 2, 3), "dmy"),
    ("2025-02-03", datetime(2025, 2, 3), "ymd"),
    ("2025-02-03T10:30:00", datetime(2025, 2, 3, 10, 30), "ymd"),
    ("3 de febrero de 2025", datetime(2025, 2, 3), "texto"),
    ("03-feb-2025", datetime(2025, 2, 3), "abr"),
])
def test_leer_fechas(v, dt, clase):
    r = fm.leer_fecha(v)
    assert r and r[0] == dt and r[1].clase == clase
    assert fm.escribir_fecha(dt, r[1]) == v        # se vuelve a escribir igual


def test_numero_de_serie_de_excel():
    assert fm.leer_fecha("45691") is None
    dt, f = fm.leer_fecha("45691", excel=True)
    assert dt == datetime(2025, 2, 3) and f.clase == "excel"
    assert not fm.es_serial_excel("123")


def test_orden_mes_dia():
    assert fm.orden_fechas(["02/13/2025", "01/05/2025"]) == "mdy"
    assert fm.orden_fechas(["13/02/2025", "01/05/2025"]) == "dmy"
    assert fm.orden_fechas(["01/02/2025"]) == "dmy"


def test_mes_y_anio_en_el_mismo_estilo():
    dt, f = fm.leer_fecha("03/02/2025")
    assert fm.escribir_fecha(dt, f, "mes") == "02/2025"
    assert fm.escribir_fecha(dt, f, "anio") == "2025"
    dt, f = fm.leer_fecha("2025-02-03")
    assert fm.escribir_fecha(dt, f, "mes") == "2025-02"


# ----------------------------------------------------------------------------------- NIF, CIF, NIE, IBAN

@pytest.mark.parametrize("v,clase,estado", [
    ("99999900V", "nif", "ok"), ("99999900Y", "nif", "control"), ("Z9999900B", "nie", "ok"),
    ("B00129379", "cif", "ok"), ("B00129370", "cif", "control"), ("B0012937", "cif", "falta"),
    ("Q0026000J", "cif", "ok"), ("hola", None, "no"), ("99.999.900-V", "nif", "ok"),
])
def test_control_de_nif(v, clase, estado):
    assert fm.clase_nif(v) == (clase, estado)


@pytest.mark.parametrize("v", ["99999900V", "Z9999900B", "B00129379", "Q0026000J", "99.999.900-V", "B-00129379"])
def test_nif_inventado_valido_misma_letra_y_forma(v):
    r = random.Random(1)
    for _ in range(20):
        nuevo = fm.nif_inventado(v, "".join(str(r.randrange(10)) for _ in range(8)))
        assert fm.nif_valido(nuevo), nuevo
        assert fm.clase_nif(nuevo)[0] == fm.clase_nif(v)[0]
        assert len(nuevo) == len(v) and [c.isalnum() for c in nuevo] == [c.isalnum() for c in v]
        if v[0].isalpha():
            assert nuevo[0] == v[0]


def test_iban_inventado_valido():
    v = "ES88 2100 0418 9223 3150 0020"
    assert iban_valido(v)
    nuevo = fm.iban_inventado(v, "0123456789" * 3)
    assert iban_valido(nuevo) and nuevo[:2] == "ES" and len(nuevo) == len(v) and nuevo != v


def test_correo_y_telefono():
    assert fm.es_correo("marta.gil@talleres.example.com") and not fm.es_correo("marta.gil@")
    assert fm.es_telefono("762 34 56 78") and fm.es_telefono("+34 762345678") and not fm.es_telefono("1234")


# ----------------------------------------------------------------------------------- patrones

def _items(vals):
    return [(v, 1) for v in vals]


def test_patron_con_prefijo_fijo():
    p = fm.inferir_patron(_items([f"PR-{n}" for n in range(1000, 1064)] + ["PR-44A7"]))
    assert p.texto == "PR-####"
    assert [(x.d, x.fija, x.sep) for x in p.piezas] == [("PR", True, False), ("-", True, True), ("####", False, False)]
    assert p.encaja("PR-4417") and not p.encaja("PR-44A7")
    assert p.encaje == pytest.approx(64 / 65)


def test_decimales_con_pocos_valores_son_fijos():
    r = random.Random(3)
    vals = {f"CC4{r.randint(0, 9999):04d}.{r.choice(['00', '01', '02'])}" for _ in range(300)}
    p = fm.inferir_patron(_items(vals))
    assert p.texto == "CC#####.##"
    assert [x.fija for x in p.piezas] == [True, False, True, True]   # .00/.01/.02: fija


def test_parte_opcional_y_largo_dominante():
    vals = [f"{n:04d}" for n in range(100, 400)] + [f"{n:04d}-C{n % 3 + 1}" for n in range(400, 500)]
    p = fm.inferir_patron(_items(vals))
    assert p.texto == "####[-C#]"
    assert p.encaja("0412") and p.encaja("0412-C1") and not p.encaja("0412-")
    vals = [f"PED-2025-{n:06d}" for n in range(1, 2000)] + ["PED-25-0123"]
    p = fm.inferir_patron(_items(vals))
    assert p.texto == "PED-2025-######" and not p.encaja("PED-25-0123")


def test_sin_patron_en_texto():
    assert fm.inferir_patron(_items(["Llamar a Marta", "Entrega parcial", "Sin cambios hoy"])) is None
    assert fm.inferir_patron(_items(["PR", "PR"])) is None      # nada variable


@pytest.mark.parametrize("v,esperado", [
    ("0412-C1 - PINTURA CAJAS", ("0412-C1", " - ", "PINTURA CAJAS")),
    ("2071-KITTING CAJAS - KIT GRAL 1", ("2071", "-", "KITTING CAJAS - KIT GRAL 1")),
    ("1108-SOLDADURA BASTIDOR", ("1108", "-", "SOLDADURA BASTIDOR")),
    ("REPASO GENERAL", None), ("(12+6) x8 Tranvía Lumen", None), ("PR-4417", None),
])
def test_codigo_mas_descripcion(v, esperado):
    assert fm.partir_opdesc(v) == esperado


def test_porcentaje_legible():
    assert fm.pct(0.98) == "98 %" and fm.pct(0.999) == "99,9 %" and fm.pct(1) == "100 %" and fm.pct(0.9996) == "99,9 %"
