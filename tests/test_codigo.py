"""Código de informe ([K7Q-PERSONA_1]): generarlo, ponerlo en las etiquetas, reconocerlo en la
respuesta de la IA (también deformado) y saber por él de qué informe viene, sin dudas."""

from __future__ import annotations

import re
import sqlite3

import pytest

from anonimizador.coincidencia import InformeRef, puntuar
from anonimizador.historial import CifradorNulo, FilaTabla, Historial
from anonimizador.nucleo import codigo, construir_tabla, restaurar, sustituto_extra
from anonimizador.nucleo.detectar import Dato

from test_coincidencia import (ETIQ_A, ETIQ_B, ETIQ_C, REESCRITA_A, SEGUIMIENTO_C, VISITA_A, VISITA_B,
                               _historial)

# ---------------------------------------------------------------- generar


def test_codigo_del_alfabeto_estable_y_unico():
    c = codigo.generar("Informe de Laura")
    assert re.fullmatch(r"[A-HJ-NP-Z2-9]{3}", c) and not set(c) & set("01OI")
    assert codigo.generar("Informe  de\nLaura") == c          # mismo texto (espacios aparte), mismo código
    otro = codigo.generar("Informe de Laura", {c})
    assert otro != c and codigo.es_codigo(otro)                # si está usado, el siguiente de la cadena
    usados = {c}
    for _ in range(300):                                        # nunca repite uno usado
        n = codigo.generar("Informe de Laura", usados)
        assert n not in usados
        usados.add(n)


# ---------------------------------------------------------------- tabla


def _datos():
    return [Dato("d1", "PERSONA", "Laura Pérez Gómez", ["Laura Pérez Gómez", "Laura"], 2),
            Dato("d2", "DNI", "99999910G", ["99999910G"], 1),
            Dato("d3", "PERSONA", "Daniel Ruiz", ["Daniel Ruiz"], 1)]


def test_etiquetas_llevan_el_codigo_y_los_seudonimos_no():
    t = construir_tabla(_datos(), "etiquetas", codigo_informe="K7Q")
    assert t == {"d1": "[K7Q-PERSONA_1]", "d2": "[K7Q-DNI_1]", "d3": "[K7Q-PERSONA_2]"}
    s = construir_tabla(_datos(), "seudonimos", codigo_informe="K7Q")
    assert not any("K7Q" in v for v in s.values())
    assert construir_tabla(_datos(), "etiquetas") == {"d1": "[PERSONA_1]", "d2": "[DNI_1]", "d3": "[PERSONA_2]"}


def test_usar_las_mismas_conserva_numeros_y_pone_el_codigo():
    previa = {"Daniel Ruiz": "[K7Q-PERSONA_5]", "99999910G": "[K7Q-DNI_1]"}
    t = construir_tabla(_datos(), "etiquetas", tabla_previa=previa, codigo_informe="K7Q")
    assert t["d3"] == "[K7Q-PERSONA_5]" and t["d2"] == "[K7Q-DNI_1]"
    assert t["d1"] == "[K7Q-PERSONA_1]"                         # nuevo: número libre, mismo código
    # informe previo de antes de los códigos: mismos números, con el código nuevo delante
    viejo = construir_tabla(_datos(), "etiquetas", tabla_previa={"Daniel Ruiz": "[PERSONA_5]"}, codigo_informe="M2P")
    assert viejo["d3"] == "[M2P-PERSONA_5]"


# ---------------------------------------------------------------- restaurar

SUST = {"[K7Q-PERSONA_1]": "Laura Pérez Gómez", "[K7Q-PERSONA_2]": "Daniel Ruiz", "[K7Q-DNI_1]": "99999910G"}


@pytest.mark.parametrize("escrito", [
    "[K7Q-PERSONA_1]", "[k7q-persona_1]", "K7Q-PERSONA_1", "K7Q_PERSONA_1", "(K7Q-PERSONA_1)", "{K7Q-PERSONA_1}",
    "[ K7Q-PERSONA_1 ]", "**K7Q-PERSONA_1**", "\\[K7Q-PERSONA\\_1\\]", "K7Q - PERSONA_1", "«K7Q-PERSONA_1»",
])
def test_con_codigo_se_restaura_sin_aviso(escrito):
    salida, rs, avisos = restaurar(f"Vino {escrito} ayer.", SUST)
    assert "Laura Pérez Gómez" in salida and not avisos, (salida, avisos)
    assert rs[0].dato_id == "[K7Q-PERSONA_1]"


@pytest.mark.parametrize("escrito", ["K7Q PERSONA 1", "k7q persona 1", "[K7Q-Persona 1]", "[K7Q-DIRECCIÓN_1]"])
def test_con_codigo_y_tipo_deformado_avisa(escrito):
    sust = {**SUST, "[K7Q-DIRECCION_1]": "C/ Olmo 14"}
    salida, _, avisos = restaurar(f"Vino {escrito} ayer.", sust)
    assert len(avisos) == 1 and avisos[0].tipo == "deformada" and avisos[0].sugerencia_dato_id
    assert "K7Q" not in salida.upper()


def test_sin_codigo_mezclado_se_restaura_con_aviso():
    """La IA quitó el código en unas etiquetas: se restauran con este informe y avisan."""
    texto = "[K7Q-PERSONA_1] habla con [PERSONA_2] y con Persona 2. DNI: [K7Q-DNI_1]."
    salida, _, avisos = restaurar(texto, SUST)
    assert salida == "Laura Pérez Gómez habla con Daniel Ruiz y con Daniel Ruiz. DNI: 99999910G."
    assert [(a.tipo, a.encontrado, a.sugerencia_dato_id) for a in avisos] == [
        ("deformada", "[PERSONA_2]", "[K7Q-PERSONA_2]"), ("deformada", "Persona 2", "[K7Q-PERSONA_2]")]


def test_codigo_de_otro_informe_no_se_toca():
    texto = "[K7Q-PERSONA_1] y [M2P-PERSONA_1] y m2p persona 2 y [ABC-PERSONA_2] y [K7Q-PERSONA_9]."
    salida, _, avisos = restaurar(texto, SUST, codigos={"M2P", "ABC"})
    assert salida == "Laura Pérez Gómez y [M2P-PERSONA_1] y m2p persona 2 y [ABC-PERSONA_2] y [K7Q-PERSONA_9]."
    assert [a.tipo for a in avisos] == ["desconocida"] * 4


def test_una_palabra_no_es_un_codigo():
    """«las persona 2»: «las» no es un código (no lo hay en el historial y no puede serlo escrito así)."""
    salida, _, _ = restaurar("Lo saben las PERSONA_2 y las persona 1.", SUST)
    assert salida == "Lo saben las Daniel Ruiz y las Laura Pérez Gómez."


def test_informe_antiguo_sin_codigo_sigue_igual():
    viejo = {"[PERSONA_1]": "Laura Pérez Gómez"}
    salida, _, avisos = restaurar("[PERSONA_1] y Persona 1.", viejo)
    assert salida == "Laura Pérez Gómez y Laura Pérez Gómez."
    assert [a.encontrado for a in avisos] == ["Persona 1"]
    # una etiqueta con código no es de este informe
    salida, _, avisos = restaurar("[K7Q-PERSONA_1]", viejo)
    assert salida == "[K7Q-PERSONA_1]" and avisos[0].tipo == "desconocida"


def test_textos_a_mano_cambian_todas_las_veces_sin_aviso():
    """Lo que la usuaria escribe en un aviso se pone tal cual, en todas las veces, sin aviso ni dato_id."""
    texto = "[K7Q-PERSONA_9] y [K7Q-PERSONA_1]. Luego [K7Q-PERSONA_9] llamó; X[K7Q-PERSONA_9] no."
    salida, rs, avisos = restaurar(texto, SUST, textos={"[K7Q-PERSONA_9]": "la educadora del centro"})
    assert salida == ("la educadora del centro y Laura Pérez Gómez. Luego la educadora del centro llamó; "
                      "X[K7Q-PERSONA_9] no.")
    assert [a.encontrado for a in avisos] == ["[K7Q-PERSONA_9]"]    # la pegada a una letra no es la misma
    a_mano = [r for r in rs if r.a_mano]
    assert len(a_mano) == 2 and all(r.dato_id is None and r.nuevo == "la educadora del centro" for r in a_mano)
    assert [r.dato_id for r in rs if not r.a_mano] == ["[K7Q-PERSONA_1]"]


def test_textos_a_mano_no_cambian_las_correcciones():
    texto = "Vino Persona 2 con [K7Q-PERSONA_9] y el tal Pepe."
    corr = {"Persona 2": "[K7Q-PERSONA_2]", "Pepe": "no está en la tabla"}
    sin, rs_sin, av_sin = restaurar(texto, SUST, corr)
    con, rs_con, av_con = restaurar(texto, SUST, corr, textos={"[K7Q-PERSONA_9]": "Ana"})
    assert sin == "Vino Daniel Ruiz con [K7Q-PERSONA_9] y el tal Pepe."
    assert con == "Vino Daniel Ruiz con Ana y el tal Pepe."
    assert [a.tipo for a in av_sin] == ["desconocida"] and not av_con
    assert [(r.nuevo, r.dato_id, r.a_mano) for r in rs_con] == [("Daniel Ruiz", "[K7Q-PERSONA_2]", False),
                                                                 ("Ana", None, True)]


@pytest.mark.parametrize("tratamiento,esperado", [
    ("el Sr.", "Pérez Gómez"), ("la Sra.", "Pérez Gómez"), ("la señora", "Pérez Gómez"),
    ("La Señora", "Pérez Gómez"), ("el señor", "Pérez Gómez"), ("la señorita", "Pérez Gómez"),
    ("la senora", "Pérez Gómez"), ("doña", "Laura Pérez Gómez"), ("don", "Laura Pérez Gómez"),
    ("D.ª", "Laura Pérez Gómez"), ("Dña.", "Laura Pérez Gómez"), ("con", "Laura Pérez Gómez"),
])
def test_tratamiento_escrito_con_palabras(tratamiento, esperado):
    """Tras «señor/señora/señorita» (como tras «Sr./Sra.») vuelven los apellidos; tras «don/doña», el nombre."""
    salida, _, _ = restaurar(f"Habló {tratamiento} [K7Q-PERSONA_1] ayer.", SUST)
    assert salida == f"Habló {tratamiento} {esperado} ayer."


# ---------------------------------------------------------------- de qué informe viene


def _con_codigo(texto: str, etiquetas: list[str], cod: str) -> tuple[str, list[str]]:
    return re.sub(r"\[([A-Z_]+_\d+)\]", rf"[{cod}-\1]", texto), [e.replace("[", f"[{cod}-") for e in etiquetas]


def _historial_con_codigos():
    a, ea = _con_codigo(VISITA_A, ETIQ_A, "K7Q")
    b, eb = _con_codigo(VISITA_B, ETIQ_B, "M2P")
    c, ec = _con_codigo(SEGUIMIENTO_C, ETIQ_C, "R5T")
    return [
        InformeRef("A", "Informe visita 10-11.docx", "2026-11-10T13:05:00", a, ea, "etiquetas", "K7Q"),
        InformeRef("B", "Informe visita 28-10.docx", "2026-10-29T10:05:00", b, eb, "etiquetas", "M2P"),
        InformeRef("C", "Seguimiento caso escolar.docx", "2026-11-15T12:30:00", c, ec, "etiquetas", "R5T"),
        *_historial()[3:],  # D y E: nombres inventados, de antes de los códigos
    ]


@pytest.mark.parametrize("deformar", [
    lambda t: t, str.lower, lambda t: t.replace("K7Q-", "K7Q_"), lambda t: t.replace("K7Q-", "K7Q "),
    lambda t: re.sub(r"\[(K7Q-[A-Z_]+_\d+)\]", r"\1", t), lambda t: re.sub(r"\[(K7Q-[A-Z_]+_\d+)\]", r"(\1)", t),
])
def test_por_codigo_es_seguro_aunque_se_deforme(deformar):
    """Basta un trozo con una etiqueta: el código dice de dónde viene, aunque el texto se parezca a otro."""
    trozo = deformar("Se acuerda hacer seguimiento con el colegio sobre la asistencia de [K7Q-PERSONA_3].")
    cands = puntuar(trozo, _historial_con_codigos())
    assert cands[0].informe_id == "A" and cands[0].confianza == "seguro", trozo
    assert cands[0].codigo == "K7Q" and cands[0].motivo == "lleva el código K7Q"
    assert sum(c.confianza == "seguro" for c in cands) == 1


def test_codigos_de_dos_informes_se_dice_y_elige_ella():
    texto = "Reunión: [K7Q-PERSONA_1] y [K7Q-PERSONA_3] con [M2P-PERSONA_2]."
    cands = puntuar(texto, _historial_con_codigos())
    seguros = [c for c in cands if c.confianza == "seguro"]
    assert [c.informe_id for c in seguros] == ["A", "B"]          # el de más etiquetas primero
    assert {c.codigo for c in seguros} == {"K7Q", "M2P"}


def test_sin_codigo_plan_b_por_parecido():
    """La IA quitó todos los códigos: se reconoce por el parecido, como antes (sin «seguro»)."""
    sin = re.sub(r"\[[A-Z2-9]{3}-", "[", REESCRITA_A)
    cands = puntuar(sin, _historial_con_codigos())
    assert cands[0].informe_id == "A" and cands[0].confianza == "muy_probable"
    assert cands[0].codigo == "K7Q" and "código" not in cands[0].motivo
    assert cands[0].etiquetas_total == len(ETIQ_A)


def test_varios_informes_con_el_mismo_codigo_gana_el_que_tiene_sus_etiquetas():
    """«Usar las mismas»: comparten código; vale el que tiene las etiquetas de la respuesta y, si
    empatan, el más reciente."""
    viejo = InformeRef("V", "Visita.docx", "2026-11-01T10:00:00", "[K7Q-PERSONA_1]", ["[K7Q-PERSONA_1]"], "etiquetas", "K7Q")
    nuevo = InformeRef("N", "Visita.docx", "2026-11-05T10:00:00", "[K7Q-PERSONA_1] [K7Q-PERSONA_2]",
                       ["[K7Q-PERSONA_1]", "[K7Q-PERSONA_2]"], "etiquetas", "K7Q")
    assert puntuar("Hola [K7Q-PERSONA_2].", [viejo, nuevo])[0].informe_id == "N"
    assert puntuar("Hola [K7Q-PERSONA_1].", [viejo, nuevo])[0].informe_id == "N"
    assert puntuar("Hola [K7Q-PERSONA_1].", [nuevo, viejo])[0].informe_id == "N"


def test_informes_antiguos_sin_codigo_siguen_por_parecido():
    cands = puntuar(REESCRITA_A, _historial())
    assert cands[0].informe_id == "A" and cands[0].confianza == "muy_probable" and cands[0].codigo is None


# ---------------------------------------------------------------- tapado a mano con tipo


def test_tapado_a_mano_con_tipo_no_cambia_los_demas():
    datos = _datos()
    t = construir_tabla(datos, "seudonimos")
    p = sustituto_extra(datos, t, "Marta Salinas", "PERSONA", "seudonimos")
    assert p not in t.values() and len(p.split()) == 2 and "Marta" not in p
    # «Pérez» suelto: el mismo apellido inventado que en «Laura Pérez Gómez»
    ap = sustituto_extra(datos, t, "Pérez", "PERSONA", "seudonimos")
    assert ap == t["d1"].split()[1]
    assert sustituto_extra(datos, t, "Calle Mayor 3", "DIRECCION", "seudonimos") not in ("Calle Mayor 3", "")
    e = construir_tabla(datos, "etiquetas", codigo_informe="K7Q")
    assert sustituto_extra(datos, e, "Marta Salinas", "PERSONA", "etiquetas", codigo_informe="K7Q") == "[K7Q-PERSONA_3]"
    assert sustituto_extra(datos, e, "Limpiezas Brillo", "CENTRO", "etiquetas", codigo_informe="K7Q",
                           extras=[("Otra", "CENTRO", "[K7Q-CENTRO_1]")]) == "[K7Q-CENTRO_2]"


# ---------------------------------------------------------------- historial


def test_historial_guarda_busca_y_migra(tmp_path):
    ruta = tmp_path / "h.sqlite"
    # un historial de antes de los códigos (sin la columna)
    db = sqlite3.connect(ruta)
    db.executescript("""CREATE TABLE informes (id TEXT PRIMARY KEY, creado TEXT NOT NULL, nombre BLOB NOT NULL,
        formato TEXT NOT NULL, modo TEXT NOT NULL, original BLOB NOT NULL, texto_anon BLOB NOT NULL,
        reemplazos BLOB NOT NULL, huella_nombre TEXT NOT NULL, huella_texto TEXT NOT NULL, n_datos INTEGER NOT NULL,
        estado TEXT NOT NULL DEFAULT 'anonimizado', restaurado_en TEXT);""")
    db.execute("INSERT INTO informes VALUES ('viejo', '2026-11-01T10:00:00', ?, 'txt', 'etiquetas', ?, ?, ?,"
               " 'h', 'h', 0, 'anonimizado', NULL)", (b"Viejo.txt", b"x", b"x", b"[]"))
    db.commit()
    db.close()
    h = Historial(ruta, CifradorNulo())
    assert h.listar()[0]["codigo"] is None and h.codigos() == set()
    fila = [FilaTabla("d1", "PERSONA", "Laura", "[K7Q-PERSONA_1]")]
    nuevo = h.guardar(nombre="Visita.txt", formato="txt", modo="etiquetas", original=b"x", texto_original="Laura",
                      texto_anonimizado="[K7Q-PERSONA_1]", tabla=fila, reemplazos=[], codigo="K7Q")
    assert nuevo.codigo == "K7Q" and h.obtener(nuevo.informe_id).resumen()["codigo"] == "K7Q"
    assert h.codigos() == {"K7Q"}
    for q in ("K7Q", "k7q", "[K7Q-PERSONA_1]"):
        r = h.listar(q)
        assert [x["informe_id"] for x in r] == [nuevo.informe_id] and r[0]["coincidencia_codigo"], q
    h.guardar_ajustes({"siempre_tapar": ["Castrolouro"]})
    assert h.borrar_todo() == 2
    assert h.listar() == [] and h.ajustes()["siempre_tapar"] == ["Castrolouro"]   # los ajustes se quedan
    h.cerrar()


def test_el_codigo_propio_vale_en_minusculas_y_con_espacio():
    """«gfv persona_2»: el código de este informe, en minúsculas y separado con espacio, vale."""
    sust = {"[GFV-PERSONA_1]": "Laura Pérez Gómez", "[GFV-PERSONA_2]": "Daniel Ruiz"}
    salida, _, avisos = restaurar("Bien gfv persona_2 y gfv persona 1.", sust)
    assert salida == "Bien Daniel Ruiz y Laura Pérez Gómez."
    assert [a.encontrado for a in avisos] == ["gfv persona 1"]          # el tipo deformado sí avisa


def test_un_codigo_que_parece_palabra_solo_cuenta_si_sale_firme_alguna_vez():
    las = InformeRef("L", "Las.docx", "2026-11-01T10:00:00", "[LAS-PERSONA_1] [LAS-PERSONA_2]",
                     ["[LAS-PERSONA_1]", "[LAS-PERSONA_2]"], "etiquetas", "LAS")
    assert all(c.confianza != "seguro" for c in puntuar("Lo saben las persona 1 y otras.", [las]))
    cands = puntuar("Lo saben las persona 1 y [LAS-PERSONA_2].", [las])
    assert cands[0].confianza == "seguro" and cands[0].etiquetas_coinciden == 2
