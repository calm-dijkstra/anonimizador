"""Reglas: cada transformación, el formato que conservan, la coherencia y las columnas que van juntas."""

from __future__ import annotations

import csv
import io
import re

import pytest
from conftest import DetectorFalso

from anonimizador import tablas
from anonimizador.nucleo.detectar import iban_valido
from anonimizador.tablas import formatos as fm


def _bytes(filas, cod="utf-8") -> bytes:
    buf = io.StringIO()
    csv.writer(buf, delimiter=";", lineterminator="\r\n").writerows(filas)
    return buf.getvalue().encode(cod)


def correr(filas, cambios=None, detector=None, cod="utf-8", **reglas_extra):
    """Analiza, aplica las reglas por defecto con `cambios` ({columna: {...}}) y devuelve
    (análisis, filas de salida sin la cabecera)."""
    b = _bytes(filas, cod)
    a = tablas.analizar(b, "x.csv", detector)
    reglas = tablas.reglas_por_defecto(a)
    for i, c in (cambios or {}).items():
        reglas["columnas"][i] = {**reglas["columnas"][i], **c}
    reglas.update(reglas_extra)
    out = tablas.anonimizar_bytes(b, a, reglas, detector=detector)
    salida = list(csv.reader(io.StringIO(out.decode(cod)), delimiter=";"))
    return a, salida[a["cabecera"]["fila"]:], reglas


def columna(salida, i):
    return [f[i] for f in salida]


# ----------------------------------------------------------------------------------- códigos

def test_parte_variable_conserva_lo_fijo():
    vals = [f"PR-{1000 + i % 40}" for i in range(200)] + ["PR-44A7"]
    a, s, _ = correr([["Proyecto", "Horas"]] + [[v, "1.00"] for v in vals])
    assert a["columnas"][0]["tipo"] == "patron"
    out = columna(s, 0)
    por_valor = {}
    for v, o in zip(vals, out):
        if v == "PR-44A7":
            assert o == "[PROYECTO_1]"          # no encaja: se tapa entero
            continue
        assert re.fullmatch(r"PR-\d{4}", o) and o != v
        assert por_valor.setdefault(v, o) == o    # mismo valor, mismo sustituto
    assert len(set(por_valor.values())) == len(por_valor)   # distintos siguen distintos


def test_piezas_fijadas_a_mano():
    vals = [f"PR-{1000 + i % 40}" for i in range(200)]
    _, s, _ = correr([["Proyecto"]] + [[v] for v in vals], {0: {"piezas": [False, True, True]}})
    out = columna(s, 0)
    assert all(o.endswith(v[2:]) and re.fullmatch(r"[A-Z]{2}-\d{4}", o) for v, o in zip(vals, out))


def test_decimales_fijos_del_ceco():
    vals = [f"CC4{i * 37 % 9999:04d}.{['00', '01', '02'][i % 3]}" for i in range(300)]
    _, s, _ = correr([["CeCo"]] + [[v] for v in vals])
    assert all(o[:2] == "CC" and o[-3:] == v[-3:] and o != v for v, o in zip(vals, columna(s, 0)))


def test_renumerar_correlativo():
    vals = [f"PED-2025-{123 + i:06d}" for i in range(100)]
    vals[50] = "PED-25-0173"
    _, s, _ = correr([["Nº pedido"]] + [[v] for v in vals])
    out = columna(s, 0)
    assert out[0] == "PED-2025-000001" and out[1] == "PED-2025-000002"
    assert out[50] == "PED-25-0051"          # otro formato: se renumera igual


def test_entero_y_tal_cual():
    vals = [f"PR-{1000 + i % 40}" for i in range(200)]
    _, s, _ = correr([["Proyecto"]] + [[v] for v in vals], {0: {"regla": "ent"}})
    assert columna(s, 0)[:3] == ["[PROYECTO_1]", "[PROYECTO_2]", "[PROYECTO_3]"]
    _, s, _ = correr([["Proyecto"]] + [[v] for v in vals], {0: {"regla": "tal"}})
    assert columna(s, 0) == vals


# ----------------------------------------------------------------------------------- personas, empresas, NIF

PERSONAS = ["Marta Gil", "Jorge Arana", "Lucía Ferrer", "Pablo Ruiz"]
EMPRESAS = [("Talleres Albera S.L.", "B00129379"), ("Suministros Delta S.A.", "A00761453"),
            ("Fundiciones Oria S.L.", "B00519028"), ("Electro Zubia S.A.", "A00293815")]


def _cif_ok(c: str) -> str:
    siete = c[1:8]
    return c[0] + siete + str(fm.control_cif(siete))


def _pedidos(n=80):
    filas = [["Proveedor", "CIF", "Responsable", "Correo", "Teléfono", "Comentario"]]
    for i in range(n):
        emp, cif = EMPRESAS[i % 4]
        p = PERSONAS[i % 4]
        correo = f"{p.lower().replace(' ', '.').replace('í', 'i')}@{emp.split()[1].lower()}.example.com"
        tel = ["762 34 56 78", "755 98 12 40", "799 11 22 33", "761 22 33 44"][i % 4]
        com = [f"Llamar a {p} antes del {i % 28 + 1}, {tel}", "Entrega parcial, falta un palé", "", "Sin novedad"][i % 4]
        filas.append([emp, _cif_ok(cif), p, correo, tel, com])
    return filas


@pytest.fixture(scope="module")
def pedidos():
    det = DetectorFalso()
    a, s, r = correr(_pedidos(), detector=det)
    return a, s, r, det


def test_tipos_de_la_tabla_de_pedidos(pedidos):
    a = pedidos[0]
    assert [c["tipo"] for c in a["columnas"]] == ["org", "nif", "persona", "correo", "telefono", "libre"]


def test_nombre_inventado_coherente(pedidos):
    _, s, _, _ = pedidos
    orig = _pedidos()[1:]
    mapa = {}
    for o, f in zip(orig, s):
        assert f[2] != o[2] and len(f[2].split()) == 2
        assert mapa.setdefault(o[2], f[2]) == f[2]
    assert len(set(mapa.values())) == 4
    # el mismo nombre inventado dentro del comentario
    for o, f in zip(orig, s):
        if o[5].startswith("Llamar a "):
            assert f[5].startswith(f"Llamar a {mapa[o[2]]} antes del ")
            assert o[2] not in f[5]


def test_empresa_inventada_conserva_la_forma(pedidos):
    _, s, _, _ = pedidos
    for o, f in zip(_pedidos()[1:], s):
        assert f[0].startswith("Empresa ") and f[0].endswith(o[0][-5:])   # « S.L.» / « S.A.»


def test_cif_inventado_valido_y_con_su_proveedor(pedidos):
    a, s, _, _ = pedidos
    assert [(e["a"], e["b"]) for e in a["enlaces"]][:1] == [(0, 1)]
    por_emp = {}
    for o, f in zip(_pedidos()[1:], s):
        assert fm.nif_valido(f[1]) and f[1][0] == o[1][0] and f[1] != o[1]
        assert por_emp.setdefault(f[0], f[1]) == f[1]


def test_correo_coherente_con_nombre_y_empresa(pedidos):
    _, s, _, _ = pedidos
    for f in s:
        nombre, empresa = f[2], f[0]
        esperado = fm.normalizar_id("x")  # noqa: F841 — solo para importar
        local, dom = f[3].split("@")
        assert local.startswith(re.sub(r"[^a-z]+", ".", tablas.reglas.slug(nombre, ".")))
        assert dom == tablas.reglas.slug(empresa[:-5], "-") + ".es"


def test_telefono_mismo_formato(pedidos):
    _, s, _, _ = pedidos
    for o, f in zip(_pedidos()[1:], s):
        assert f[4] != o[4] and f[4][0] == o[4][0]
        assert re.sub(r"\d", "#", f[4]) == re.sub(r"\d", "#", o[4])
    # y el mismo teléfono dentro del texto
    for o, f in zip(_pedidos()[1:], s):
        if o[4] in o[5]:
            assert f[4] in f[5]


def test_buscar_solo_tapa_lo_encontrado(pedidos):
    _, s, _, _ = pedidos
    for o, f in zip(_pedidos()[1:], s):
        if o[5] in ("Entrega parcial, falta un palé", "", "Sin novedad"):
            assert f[5] == o[5]


def test_detector_una_vez_por_valor_distinto(pedidos):
    _, _, _, det = pedidos
    assert len(det.textos) == len(set(det.textos))
    assert len(det.llamadas) <= 2              # análisis y, si quedan valores sin mirar, la exportación


def test_no_tapar_un_hallado():
    det = DetectorFalso()
    _, s, _ = correr(_pedidos(8), detector=det, no_tapar=["Marta Gil"])
    assert "Llamar a Marta Gil antes del" in s[0][5]


@pytest.mark.parametrize("regla,patron", [("ini", r"[A-Z]\. [A-Z]\."), ("etq", r"\[PERSONA_\d\]")])
def test_persona_iniciales_y_etiqueta(regla, patron):
    _, s, _ = correr(_pedidos(8), {2: {"regla": regla}}, detector=DetectorFalso())
    assert all(re.fullmatch(patron, f[2]) for f in s)
    if regla == "etq":   # y la misma etiqueta dentro del texto
        assert s[0][5].startswith(f"Llamar a {s[0][2]} ")


def test_correo_solo_dominio_y_genericos():
    filas = [["Correo"]] + [[f"persona{i % 5}@empresa{i % 2}.example.com"] for i in range(40)] + [["ana_mora@gmail.com"]] * 3
    _, s, _ = correr(filas, {0: {"regla": "dom"}})
    assert columna(s, 0)[:2] == ["usuario1@empresa0.example.com", "usuario2@empresa1.example.com"]
    _, s, _ = correr(filas)
    assert columna(s, 0)[-1].endswith("@gmail.com") and not columna(s, 0)[-1].startswith("ana_mora")


def test_iban_inventado_valido():
    vals = ["ES88 2100 0418 9223 3150 0020", "ES9021000813169876543210", "ES4000491500522987654321"]
    _, s, _ = correr([["IBAN"]] + [[vals[i % 3]] for i in range(30)])
    for v, o in zip([vals[i % 3] for i in range(30)], columna(s, 0)):
        assert iban_valido(o) and o != v and len(o) == len(v) and o[:2] == "ES"


# ----------------------------------------------------------------------------------- fechas

FECHAS = [["Fecha"]] + [[f"{d:02d}/02/2025"] for d in range(1, 28)] + [["45691"]]


@pytest.mark.parametrize("regla", ["desp", "mes", "anio", "tal"])
def test_fechas(regla):
    a, s, _ = correr(FECHAS, {0: {"regla": regla}})
    out = columna(s, 0)
    if regla == "tal":
        assert out == [f[0] for f in FECHAS[1:]]
        return
    if regla == "mes":
        assert out[0] == "02/2025" and out[-1] == "02/2025"
        return
    if regla == "anio":
        assert set(out) == {"2025"}
        return
    d0, _ = fm.leer_fecha(out[0])
    d1, _ = fm.leer_fecha(out[1])
    assert (d1 - d0).days == 1 and out[0] != "01/02/2025" and re.fullmatch(r"\d\d/\d\d/\d{4}", out[0])
    dx, _ = fm.leer_fecha(out[-1])        # el número de Excel sale como fecha, con el mismo desplazamiento
    assert (dx - d0).days == 2


# ----------------------------------------------------------------------------------- cifras

IMPORTES = [["Importe", "IVA", "Horas"]] + [
    [v, p, h] for v, p, h in zip(["1.234,56 €", "845,00 €", "12.480,00 €", "96,80 €", "-310,25 €"] * 6,
                                 ["21 %", "10 %", "4 %"] * 10, ["5.50", "3.25", "0.42", "412.30", "12.00"] * 6)]
FMT_IMPORTE = r"-?\d{1,3}(?:\.\d{3})*,\d{2} €"


def test_factor_oculto_conserva_formato_y_proporciones():
    _, s, _ = correr(IMPORTES, {0: {"regla": "factor"}, 2: {"regla": "factor"}})
    imp = columna(s, 0)
    assert all(re.fullmatch(FMT_IMPORTE, x) for x in imp)
    f = fm.FormatoNum(2, ",", ".", "", " €")
    a, b = fm.leer_num(imp[0], f), fm.leer_num(imp[1], f)
    assert a / b == pytest.approx(1234.56 / 845, rel=1e-3) and imp[0] != "1.234,56 €"
    assert fm.leer_num(imp[4], f) < 0
    assert all(re.fullmatch(r"\d+\.\d\d", x) for x in columna(s, 2))


def test_funcion_personalizada():
    _, s, _ = correr(IMPORTES, {0: {"regla": "funcion", "funcion": "x * 2"}, 1: {"regla": "funcion", "funcion": "x + 1"}})
    assert columna(s, 0)[:2] == ["2.469,12 €", "1.690,00 €"]
    assert columna(s, 1)[:3] == ["22 %", "11 %", "5 %"]


def test_funcion_que_no_se_puede_calcular_tapa():
    _, s, _ = correr(IMPORTES, {2: {"regla": "funcion", "funcion": "1 / (x - 12)"}})
    assert columna(s, 2)[4] == "[CIFRA]"


def test_rangos_y_tapar():
    _, s, _ = correr(IMPORTES, {0: {"regla": "rangos"}, 1: {"regla": "rangos"}, 2: {"regla": "tapar"}})
    assert columna(s, 0)[:5] == ["1.000–10.000 €", "100–1.000 €", "más de 10.000 €", "0–100 €", "menos de 0 €"]
    assert columna(s, 1)[:3] == ["15 % o más", "5–15 %", "0–5 %"]
    assert set(columna(s, 2)) == {"[CIFRA]"}


def test_aleatorio():
    filas = [["Horas"]] + [[v] for v in ["5.50", "3.25", "0.42", "412.30", "12.00"] * 20]
    _, s, _ = correr(filas, {0: {"regla": "aleatorio", "aleatorio": {"min": 10, "max": 20}}})
    out = columna(s, 0)
    assert all(10 <= float(x) <= 20 and re.fullmatch(r"\d+\.\d\d", x) for x in out)
    assert out[0] == out[5] and len(set(out)) == 5          # el mismo valor, el mismo aleatorio
    _, s, _ = correr(filas, {0: {"regla": "aleatorio", "aleatorio": {"fijo": False}}})
    out = columna(s, 0)
    assert len(set(out)) > 50 and all(0.42 <= float(x) <= 412.3 for x in out)   # entre su mínimo y su máximo


def test_aleatorio_no_vale_con_ida_y_vuelta():
    b = _bytes(IMPORTES)
    a = tablas.analizar(b, "x.csv")
    r = tablas.reglas_por_defecto(a)
    r["columnas"][0]["regla"] = "aleatorio"
    assert tablas.validar(a, r, "vuelta") == [{"columna": 0, "error": "Con «Ida y vuelta» no vale Aleatorio."}]
    v = tablas.previsualizar(a, r, "vuelta")
    assert v["columnas"][0]["regla"] == "factor" and "no vale Aleatorio" in v["columnas"][0]["aviso"]


def test_error_en_la_funcion_para_la_descarga():
    b = _bytes(IMPORTES)
    a = tablas.analizar(b, "x.csv")
    r = tablas.reglas_por_defecto(a)
    r["columnas"][2] = {"tipo": "cifra", "regla": "funcion", "funcion": "x + y"}
    with pytest.raises(ValueError, match=r"Columna C \(Horas\): No conozco «y»"):
        tablas.anonimizar_bytes(b, a, r)
    v = tablas.previsualizar(a, r)
    assert v["errores"] == [{"columna": 2, "error": "No conozco «y». Vale x, k, round, abs, min, max."}]
    assert v["columnas"][2]["cambia"] is False


def test_muestras_de_la_funcion_en_la_vista_previa():
    b = _bytes(IMPORTES)
    a = tablas.analizar(b, "x.csv")
    r = tablas.reglas_por_defecto(a)
    r["columnas"][1] = {"tipo": "porcentaje", "regla": "funcion", "funcion": "12"}
    c = tablas.previsualizar(a, r)["columnas"][1]
    assert c["muestras"] == [["21 %", "12 %"], ["10 %", "12 %"], ["4 %", "12 %"]]
    assert c["aviso"] == "No usa x: todas las cifras saldrán iguales."


# ----------------------------------------------------------------------------------- categorías, a mano, respetar

def test_mano_y_valores_respetados():
    filas = [["Coche", "Área", "Horas"]]
    for i in range(30):
        filas.append(["AB"[i % 2], ["Acabado", "Montaje"][i % 2], "1.00"])
        filas.append(["AB"[i % 2], "Totales", "2.00"])
    _, s, _ = correr(filas, {0: {"regla": "mano", "mano": {"A": "Coche 1", "B": ""}}, 1: {"regla": "etq"}})
    assert columna(s, 0)[:2] == ["Coche 1", "Coche 1"] and columna(s, 0)[2] == "B"   # vacío: se queda
    assert columna(s, 1)[:4] == ["[AREA_1]", "Totales", "[AREA_2]", "Totales"]


def test_respetar_otro_valor():
    filas = [["Proyecto", "Horas"]] + [[f"PR-{1000 + i}", "1.00"] for i in range(30)] + [["Total", "30.00"]]
    a, s, _ = correr(filas, {1: {"regla": "factor"}}, respetar=["Total"])
    assert s[-1][0] == "Total" and a["respetar"] == ["Total"]
    a, s, _ = correr(filas, {1: {"regla": "factor"}}, respetar=[])
    assert s[-1][0] == "[PROYECTO_1]"


# ----------------------------------------------------------------------------------- código + descripción, texto mixto

def _horas(n=60):
    ops = ["0412-C1 - PINTURA CAJAS", "0415-C2 - LIJADO TECHOS", "2071-KITTING CAJAS - KIT GRAL 1", "1108-SOLDADURA BASTIDOR",
           "2074-MONTAJE BOGIES - LADO A", "1112-C3 - REPASO CORDONES", "2080-CABLEADO PUPITRE", "REPASO GENERAL"]
    proy = [("PR-4417", "(12+6) x8 Tranvía Lumen"), ("PR-3820", "10+4 x6 Metro Valdoria"), ("PR-5096", "x4 Regional Norvia"),
            ("PR-6120", "x6 Metro Lumen"), ("PR-7001", "x2 Tranvía Ostrela")]
    filas = [["Proyecto", "", "Operación descriptiva", "Horas"]]
    for i in range(n):
        p, d = proy[i % 5]
        filas.append([p, d, ops[(i * 3) % 8] if i % 7 else ops[i % 8], f"{i % 9}.50"])
    return filas


def test_codigo_y_descripcion():
    a, s, _ = correr(_horas(), detector=DetectorFalso())
    assert a["columnas"][2]["tipo"] == "opdesc"
    orig = [f[2] for f in _horas()[1:]]
    for o, x in zip(orig, columna(s, 2)):
        if o == "REPASO GENERAL":
            assert re.fullmatch(r"\[OPERACION_\d+\]", x)
            continue
        cod, sep, _ = fm.partir_opdesc(o)
        cod2, sep2, desc2 = fm.partir_opdesc(x.replace("[", "A").replace("]", "")) or (None, None, None)
        assert x.startswith(tuple("0123456789")) and sep in x
        assert ("-C" in cod) == ("-C" in x.split(sep)[0])       # «-C1» es fija
        assert re.search(r"\[OPERACION_\d+\]$", x)
    # el mismo código, el mismo sustituto; la misma descripción, la misma etiqueta
    assert len({x for o, x in zip(orig, columna(s, 2)) if o == orig[0]}) == 1


def test_codigo_con_descripcion_buscando_dentro():
    _, s, _ = correr(_horas(), {2: {"regla": "tal", "regla2": "buscar"}}, detector=DetectorFalso())
    assert columna(s, 2) == [f[2] for f in _horas()[1:]]       # en estas descripciones no hay nombres


def test_mixto_va_con_su_codigo():
    det = DetectorFalso()
    a, s, _ = correr(_horas(), detector=det)
    assert a["columnas"][1]["tipo"] == "mixto" and [(e["a"], e["b"]) for e in a["enlaces"]] == [(0, 1)]
    out = columna(s, 1)
    assert out[0] == "(12+6) x8 Tranvía [PROYECTO_1]" and out[1] == "10+4 x6 Metro [PROYECTO_2]"
    assert out[3] == "x6 Metro [PROYECTO_4]"      # otro proyecto con el mismo cliente: su propia etiqueta
    _, s, _ = correr(_horas(), detector=DetectorFalso(), enlaces=[False])
    out = columna(s, 1)
    assert out[0] == "(12+6) x8 Tranvía [ORGANIZACION_1]" and out[3] == "x6 Metro [ORGANIZACION_1]"


def test_mixto_entero():
    _, s, _ = correr(_horas(), {1: {"regla": "ent"}}, detector=DetectorFalso())
    assert columna(s, 1)[:2] == ["[DESCRIPCION_1]", "[DESCRIPCION_2]"]


# ----------------------------------------------------------------------------------- vista previa = archivo

def test_vista_previa_igual_que_el_archivo(pedidos_bytes):
    det = DetectorFalso()
    a = tablas.analizar(pedidos_bytes, "p.csv", det)
    v = tablas.previsualizar(a)
    out = tablas.anonimizar_bytes(pedidos_bytes, a, detector=det).decode()
    filas = list(csv.reader(io.StringIO(out), delimiter=";"))[1:16]
    assert [[c.get("s", c["r"]) for c in f["celdas"]] for f in v["filas"]] == filas
    assert v["cambian"] == 6 and v["total_columnas"] == 10
    assert v["filas"][0]["n"] == 2
    c = v["filas"][0]["celdas"]
    assert c[0]["t"] == "ident" and c[1] == {"r": filas[0][1]}       # la fecha va tal cual
    assert v["columnas"][0]["corto"] == "renumerado" and v["columnas"][0]["ejemplo"]["a"] == "PED-2025-000001"


def test_partes_en_texto_mixto():
    a = tablas.analizar(_bytes(_horas()), "x.csv", DetectorFalso())
    v = tablas.previsualizar(a)
    celda = v["filas"][0]["celdas"][1]
    assert celda["partes"] == [{"r": "(12+6) x8 Tranvía "}, {"r": "Lumen", "s": "[PROYECTO_1]", "t": "org"}]


def test_misma_semilla_mismo_resultado_otra_semilla_otro(pedidos_bytes):
    a = tablas.analizar(pedidos_bytes, "p.csv")
    uno = tablas.anonimizar_bytes(pedidos_bytes, a)
    assert tablas.anonimizar_bytes(pedidos_bytes, a) == uno
    assert tablas.anonimizar_bytes(pedidos_bytes, a, semilla="otra") != uno


def test_solo_ida_por_ahora(pedidos_bytes):
    a = tablas.analizar(pedidos_bytes, "p.csv")
    with pytest.raises(ValueError, match="solo ida"):
        tablas.anonimizar_bytes(pedidos_bytes, a, viaje="vuelta")


def test_cambiar_el_tipo_a_mano():
    vals = [f"PR-{1000 + i % 40}" for i in range(200)]
    _, s, _ = correr([["Proyecto"]] + [[v] for v in vals], {0: {"tipo": "categoria", "regla": "etq"}})
    assert columna(s, 0)[0] == "[PROYECTO_1]"
    _, s, _ = correr([["Proyecto"]] + [[v] for v in vals], {0: {"tipo": "libre", "regla": None}})
    assert columna(s, 0) == vals            # texto libre por defecto busca datos dentro: aquí no hay ninguno


def test_validar():
    b = _bytes(IMPORTES)
    a = tablas.analizar(b, "x.csv")
    r = tablas.reglas_por_defecto(a)
    assert tablas.validar(a, r) == []
    r["columnas"][0] = {"tipo": "importe", "regla": "inv"}
    r["columnas"][1] = {"tipo": "nada", "regla": "tal"}
    r["columnas"][2] = {"tipo": "cifra", "regla": "aleatorio", "aleatorio": {"min": 5, "max": 1}}
    errores = tablas.validar(a, r)
    assert [e["columna"] for e in errores] == [0, 1, 2]
    assert errores[2]["error"] == "El mínimo del aleatorio es mayor que el máximo."
