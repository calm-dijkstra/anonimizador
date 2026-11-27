"""Lectura y escritura del CSV: codificación, separador, comillas, saltos de línea y cabecera."""

from __future__ import annotations

import codecs

import pytest

from anonimizador import tablas
from anonimizador.tablas import lectura

FILAS = [["Nombre", "Ciudad", "Importe"], ["Ana Mora", "Villarejo", "1.234,56 €"], ["Luis Peña", "Torrealba", "12,00 €"],
         ["Irene Sola", "Hontanar", "845,00 €"]]


def _csv(filas, sep=";", fin="\r\n", comillas=False, final=True) -> str:
    def celda(v):
        if comillas or sep in v or '"' in v or "\n" in v:
            return '"' + v.replace('"', '""') + '"'
        return v
    txt = fin.join(sep.join(celda(v) for v in f) for f in filas)
    return txt + (fin if final else "")


@pytest.mark.parametrize("codif,bom,esperada", [("utf-8", False, "utf-8"), ("utf-8", True, "utf-8-sig"),
                                                ("cp1252", False, "cp1252")])
def test_codificacion(codif, bom, esperada):
    b = _csv(FILAS).encode(codif)
    if bom:
        b = codecs.BOM_UTF8 + b
    assert lectura.detectar_codificacion(b) == esperada


@pytest.mark.parametrize("sep", [";", ",", "\t", "|"])
def test_separador(sep):
    assert lectura.detectar_formato(_csv(FILAS, sep).encode()).separador == sep


def test_coma_decimal_no_engana_al_separador():
    # con «;» y cifras «1.234,56 €», la coma no es el separador
    assert lectura.detectar_formato(_csv(FILAS, ";").encode()).separador == ";"


@pytest.mark.parametrize("fin", ["\r\n", "\n"])
@pytest.mark.parametrize("final", [True, False])
@pytest.mark.parametrize("comillas", [True, False])
@pytest.mark.parametrize("codif", ["utf-8", "utf-8-sig", "cp1252"])
def test_ida_y_vuelta_sin_cambios_deja_el_archivo_igual(fin, final, comillas, codif):
    filas = FILAS + [["Eva Rubio", "Casasola", "3,50 €"], ["", "Con; separador", "7,00 €"]]
    b = _csv(filas, ";", fin, comillas, final).encode(codif)
    a = tablas.analizar(b, "x.csv")
    f = a["archivo"]["formato"]
    assert (f["fin_linea"], f["salto_final"], f["comillas"]) == (fin, final, "todas" if comillas else "minimas")
    reglas = {"columnas": [{"regla": "tal"} for _ in a["columnas"]]}
    assert tablas.anonimizar_bytes(b, a, reglas) == b


def test_salida_con_cambios_conserva_codificacion_y_separador():
    b = _csv([["Responsable", "Horas"], ["José Núñez", "5.50"], ["María Peña", "3.25"], ["Íñigo Sáez", "1.00"]],
             "|").encode("cp1252")
    a = tablas.analizar(b, "x.csv")
    out = tablas.anonimizar_bytes(b, a)
    txt = out.decode("cp1252")        # sigue siendo Windows-1252
    assert txt.splitlines()[0] == "Responsable|Horas"
    assert all(len(linea.split("|")) == 2 for linea in txt.splitlines())
    assert "José Núñez" not in txt


def test_cabecera_bajo_una_fila_de_titulo_y_columna_sin_nombre():
    filas = [["", "", "", "Indicadores", "Total"], ["Coche", "Código", "", "Área", "Horas"]]
    filas += [["A", f"PR-{1000 + i}", "x4 Metro", "Montaje", f"{i}.50"] for i in range(30)]
    b = _csv(filas).encode()
    a = tablas.analizar(b, "x.csv")
    assert a["cabecera"]["fila"] == 2 and a["cabecera"]["detectada"] == 2
    assert "La fila 1 parece un título: solo tiene 2 celdas llenas" in a["cabecera"]["nota"]
    assert a["cabecera"]["notas"]["1"].startswith("Ojo: la fila 2 parece la cabecera")
    assert a["cabecera"]["notas"]["3"] == "Las filas 1 y 2 no se usarán. La fila 3 ya trae datos."
    assert [c["nombre"] for c in a["columnas"]] == ["Coche", "Código", "", "Área", "Horas"]
    assert a["columnas"][2]["letra"] == "C"
    assert a["vista_previa"]["titulo"] == [filas[0]]
    assert a["vista_previa"]["primera_fila"] == 3
    # la fila de título se escribe tal cual
    out = tablas.anonimizar_bytes(b, a).decode()
    assert out.splitlines()[0] == ";;;Indicadores;Total"


def test_elegir_otra_fila_de_cabecera():
    filas = [["", "", "", "Indicadores", "Total"], ["Coche", "Código", "", "Área", "Horas"]]
    filas += [["A", f"PR-{1000 + i}", "x4 Metro", "Montaje", f"{i}.50"] for i in range(30)]
    b = _csv(filas).encode()
    a = tablas.analizar(b, "x.csv", fila_cabecera=1)
    assert a["cabecera"]["fila"] == 1 and a["cabecera"]["detectada"] == 2
    assert a["archivo"]["filas"] == 31


def test_titulo_con_datos_se_tapa():
    filas = [["Informe de Marta Gil", "", "", ""], ["Código", "Horas", "Área", "Coche"]]
    filas += [[f"PR-{1000 + i}", f"{i}.50", "Montaje", "A"] for i in range(30)]
    b = _csv(filas).encode()
    a = tablas.analizar(b, "x.csv")
    assert a["cabecera"]["fila"] == 2
    out = tablas.anonimizar_bytes(b, a).decode()
    assert "Marta Gil" not in out.splitlines()[0] and out.splitlines()[0].startswith("Informe de ")


def test_filas_de_largo_distinto_se_respetan():
    txt = "Código;Horas;Nota\r\nPR-1001;1.50\r\nPR-1002;2.50;x;extra\r\n" + "".join(
        f"PR-{1003 + i};{i}.25;ok\r\n" for i in range(20))
    b = txt.encode()
    a = tablas.analizar(b, "x.csv")
    out = tablas.anonimizar_bytes(b, a).decode().splitlines()
    assert len(out[1].split(";")) == 2 and len(out[2].split(";")) == 4


def test_campos_con_saltos_de_linea_y_comillas():
    filas = [["Código", "Comentario"]] + [[f"PR-{1000 + i}", f'línea 1\nlínea "2" de {i}'] for i in range(15)]
    b = _csv(filas).encode()
    a = tablas.analizar(b, "x.csv")
    assert a["archivo"]["filas"] == 15
    reglas = {"columnas": [{"regla": "tal"}, {"regla": "tal"}]}
    assert tablas.anonimizar_bytes(b, a, reglas) == b


def test_archivo_vacio():
    with pytest.raises(ValueError):
        tablas.analizar(b"", "x.csv")


def test_otro_archivo_no_vale():
    b = _csv(FILAS).encode()
    a = tablas.analizar(b, "x.csv")
    with pytest.raises(ValueError, match="no es el que se analizó"):
        tablas.anonimizar_bytes(b + b"x;y;z\r\n", a)
