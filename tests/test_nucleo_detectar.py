"""Pruebas de detección (pieza A)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from anonimizador.nucleo import detectar
from anonimizador.nucleo.detectar import dni_valido, iban_valido, nss_valido

EJEMPLOS = Path(__file__).parent / "ejemplos"


def tipos_de(texto, **kw):
    hallazgos, _ = detectar(texto, **kw)
    return {(h.texto, h.tipo) for h in hallazgos}


# --- formato fijo con validación

@pytest.mark.parametrize("valor,ok", [
    ("99999915D", True), ("99999915J", False), ("99.999.908-W", True), ("99.999.908-A", False),
    ("Z9999904S", True), ("Z9999904G", False), ("Z-9999905-Q", True), ("z9999911e", True),
    ("X0000000T", True), ("X0000000D", False), ("Y-0000000-Z", True),   # las letras X e Y también cuentan
])
def test_dni_nie_letra_de_control(valor, ok):
    assert dni_valido(valor) is ok
    encontrado = ("DNI" in {t for _, t in tipos_de(f"Con DNI {valor} se identifica.")})
    assert encontrado is ok


@pytest.mark.parametrize("tel", [
    "762 345 678", "762345678", "+34 799 12 34 56", "0034 781-55-90-12", "76 683 22 47", "755.48.21.90",
    "775.31.77.08", "750-112-233", "+34750112233", "(+34) 762 345 678",
])
def test_telefonos(tel):
    assert (tel.replace("(+34) ", ""), "TELEFONO") in tipos_de(f"Llamar al {tel} por la tarde.") or (
        tel, "TELEFONO") in tipos_de(f"Llamar al {tel} por la tarde.")


def test_no_son_telefonos():
    t = tipos_de("Cobra 520 euros al mes desde 2019 y debe 1.250,00 euros; expediente aparte.")
    assert not any(tipo == "TELEFONO" for _, tipo in t)


def test_iban_mod97():
    assert iban_valido("ES85 1390 9960 2384 9182 6428")
    assert not iban_valido("ES86 1390 9960 2384 9182 6428")
    assert ("ES0921993518507975687390", "IBAN") in tipos_de("Cuenta: ES0921993518507975687390.")
    assert not any(t == "IBAN" for _, t in tipos_de("Cuenta: ES1021993518507975687390."))


def test_nss_con_separadores():
    for v in ["57/68202938/65", "57 19375836 47", "576820293865"]:
        assert nss_valido(v)
        assert (v, "NSS") in tipos_de(f"NSS {v}.")
    assert not nss_valido("57/68202938/66")


def test_correo():
    assert ("ana.p_87@example.com", "CORREO") in tipos_de("Escribir a ana.p_87@example.com mañana.")


def test_fecha_nacimiento_solo_con_contexto():
    t = tipos_de(
        "Fecha de la visita: 12/03/2025. Laura, nacida el 14/05/1987, F. nac.: 02-09-1993; "
        "fecha de nacimiento 3 de febrero de 1941. Próxima visita el 9 de abril de 2025."
    )
    fechas = {x for x, tipo in t if tipo == "FECHA_NAC"}
    assert fechas == {"14/05/1987", "02-09-1993", "3 de febrero de 1941"}


def test_expediente_por_contexto():
    t = tipos_de("Nº exp.: SS-2024/00871. Expediente nº 2024/3310. Exp. | DEP-46-2026-00981. Tiene 2024 euros.")
    exps = {x for x, tipo in t if tipo == "EXPEDIENTE"}
    assert exps == {"SS-2024/00871", "2024/3310", "DEP-46-2026-00981"}


# --- direcciones, centros, localidades

@pytest.mark.parametrize("texto,dir_", [
    ("Domicilio: C/ Olmo Viejo, 14, 2.º B, 28921 Alcorcón.", "C/ Olmo Viejo, 14, 2.º B, 28921"),
    ("Vive en Avda. de la Constitución 23, 4º izda., Getafe.", "Avda. de la Constitución 23, 4º izda."),
    ("convivía en la calle Pino Silvestre, 7, bajo A, de Getafe", "calle Pino Silvestre, 7, bajo A"),
    ("Ctra. de Toledo, km 3, nº 15, Burguillos.", "Ctra. de Toledo, km 3, nº 15"),
    ("Dirección: Avinguda al Vedat, 41, pta. 9, 46900 Torrent", "Avinguda al Vedat, 41, pta. 9, 46900"),
    ("dom: c/ esparraguera 9, 2º dcha, barrio", "c/ esparraguera 9, 2º dcha"),
])
def test_direcciones(texto, dir_):
    assert (dir_, "DIRECCION") in tipos_de(texto)


def test_centros_con_nombre_propio_si_genericos_no():
    t = tipos_de(
        "Los menores van al CEIP San Isidro y al Centro de Salud Las Margaritas. Se coordina con Servicios "
        "Sociales, la Unidad de Salud Mental y el colegio."
    )
    centros = {x for x, tipo in t if tipo == "CENTRO"}
    assert centros == {"CEIP San Isidro", "Centro de Salud Las Margaritas"}


def test_region_no_se_tapa():
    t = tipos_de("Recurso de la Comunidad de Madrid. Su hermana vive en Leganés.")
    assert ("Leganés", "LOCALIDAD") in t
    assert not any(x == "Madrid" for x, _ in t)


def test_falsos_positivos_tipicos():
    t = tipos_de(
        "Unidad familiar\nTitular: sin datos.\nMarzo ha sido un mes complicado. Domingo y lunes no recibe apoyo. "
        "Servicios Sociales valora la Renta Mínima de Inserción."
    )
    assert t == set()


# --- personas y agrupación

def test_agrupa_variantes_y_separa_hermanos():
    texto = (
        "La titular, Laura Pérez Gómez, vive con sus hijos Daniel Ruiz Pérez y Sara Ruiz Pérez. "
        "El padre, Javier Ruiz Martín, vive aparte. La Sra. Pérez refiere cansancio. Laura trabaja. "
        "Daniel estudia. Los Ruiz Pérez comparten habitación. Ruiz no paga la pensión."
    )
    hallazgos, datos = detectar(texto)
    id_de = {}
    for h in hallazgos:
        id_de.setdefault(h.texto, set()).add(h.dato_id)
    assert id_de["Laura Pérez Gómez"] == id_de["Laura"] == id_de["Pérez"]
    assert id_de["Daniel Ruiz Pérez"] == id_de["Daniel"]
    assert id_de["Daniel Ruiz Pérez"] != id_de["Sara Ruiz Pérez"]
    # «Ruiz» y «Ruiz Pérez» sueltos son ambiguos: se tapan, pero no se funden con nadie
    for ambiguo in ("Ruiz", "Ruiz Pérez"):
        assert ambiguo in id_de
        for persona in ("Daniel Ruiz Pérez", "Sara Ruiz Pérez", "Javier Ruiz Martín"):
            assert not (id_de[ambiguo] & id_de[persona])
    persona = next(d for d in datos if d.valor == "Laura Pérez Gómez")
    assert set(persona.variantes) == {"Laura Pérez Gómez", "Laura", "Pérez"}
    assert persona.apariciones == 3


def test_tratamiento_filtra_por_sexo():
    texto = "Ricardo Fuentes Albarracín vive con su hija Mercedes Fuentes Lucena. El Sr. Fuentes está mejor."
    hallazgos, _ = detectar(texto)
    ids = {h.texto: h.dato_id for h in hallazgos}
    assert ids["Fuentes"] == ids["Ricardo Fuentes Albarracín"]


def _ids(texto):
    hallazgos, _ = detectar(texto)
    ids: dict[str, list[str]] = {}
    for h in hallazgos:
        ids.setdefault(h.texto, []).append(h.dato_id)
    return ids


def test_tratamiento_y_apellido_ejemplo_05():
    # «el Sr. Domínguez» es Sergio: el hermano Óscar, con los mismos apellidos, sale después
    ids = _ids((EJEMPLOS / "05_salud_mental.txt").read_text(encoding="utf-8"))
    assert ids["Domínguez"] == ids["Sergio Domínguez Prieto"]
    assert ids["Domínguez"] != ids["Óscar Domínguez Prieto"]


def test_tratamiento_desempata_madre_e_hijo_por_sexo():
    ids = _ids(
        "Carmen Ruiz López vive con su hijo Pablo Ruiz López. La Sra. Ruiz trabaja de noche. "
        "El Sr. Ruiz estudia en Getafe."
    )
    carmen, pablo = ids["Carmen Ruiz López"][0], ids["Pablo Ruiz López"][0]
    assert carmen != pablo
    assert ids["Ruiz"] == [carmen, pablo]  # «la Sra. Ruiz», «el Sr. Ruiz», por orden


def test_tratamiento_no_funde_dos_hermanos():
    ids = _ids("Los hermanos Daniel Ruiz Pérez y Javier Ruiz Pérez viven juntos. El Sr. Ruiz no acude a la cita.")
    assert ids["Ruiz"][0] not in ids["Daniel Ruiz Pérez"] + ids["Javier Ruiz Pérez"]


def test_tratamiento_de_sexo_contrario_no_funde():
    # el único Ruiz detectado es una mujer: «el Sr. Ruiz» es otra persona (el marido, por ejemplo)
    ids = _ids("La usuaria, Carmen Ruiz López, vive sola. El Sr. Ruiz la visita los domingos.")
    assert ids["Ruiz"] != ids["Carmen Ruiz López"]


@pytest.mark.parametrize("texto,valor,variante", [
    ("Usuaria: Dña. Dolores Martín Sánchez. Su marido, D. Ricardo Fuentes Albarracín. Dña. Martín acude.",
     "Dolores Martín Sánchez", "Martín"),
    ("Usuaria: Dña. Dolores Martín Sánchez. Su marido, D. Ricardo Fuentes Albarracín. D. Fuentes acude.",
     "Ricardo Fuentes Albarracín", "Fuentes"),
    ("Acogida por Pilar Gracia Lahoz y Fernando Gracia Ruiz. La Sr.ª Gracia la llama.", "Pilar Gracia Lahoz", "Gracia"),
    ("Acogida por Pilar Gracia Lahoz y Fernando Gracia Ruiz. D.ª Gracia la llama.", "Pilar Gracia Lahoz", "Gracia"),
    ("Acogida por Pilar Gracia Lahoz y Fernando Gracia Ruiz. Doña Gracia la llama.", "Pilar Gracia Lahoz", "Gracia"),
    ("Acogida por Pilar Gracia Lahoz y Fernando Gracia Ruiz. Don Gracia la llama.", "Fernando Gracia Ruiz", "Gracia"),
])
def test_tratamientos_don_dona_y_abreviados(texto, valor, variante):
    ids = _ids(texto)
    assert ids[variante] == ids[valor][:1]


def test_hipocoristico():
    hallazgos, _ = detectar("Usuario: Manuel Ortega Pineda (Manolo), de 52 años. Manolo está cansado.")
    ids = {h.texto: h.dato_id for h in hallazgos}
    assert ids["Manolo"] == ids["Manuel Ortega Pineda"]


def test_siempre_tapar_sin_mayusculas_ni_tildes():
    t = tipos_de("Trabaja en la Peña El Olivo. La peña el olivo cierra. Olivos no.", siempre_tapar=["pena el olivo"])
    otros = [x for x, tipo in t if tipo == "OTRO"]
    assert sorted(otros) == ["Peña El Olivo", "peña el olivo"]


def test_hallazgos_no_se_solapan_y_cuadran_con_el_texto():
    for txt in EJEMPLOS.glob("*.txt"):
        texto = txt.read_text(encoding="utf-8")
        hallazgos, datos = detectar(texto)
        fin = -1
        for h in sorted(hallazgos, key=lambda h: h.inicio):
            assert h.inicio >= fin, (txt.name, h)
            assert texto[h.inicio:h.fin] == h.texto
            fin = h.fin
        assert {h.dato_id for h in hallazgos} == {d.id for d in datos}
        for d in datos:
            assert d.apariciones == sum(1 for h in hallazgos if h.dato_id == d.id)


# --- métricas sobre los informes de ejemplo

def test_recall_de_los_ejemplos():
    import sys

    sys.path.insert(0, str(Path(__file__).parent))
    import medir  # tests/medir.py

    r = medir.medir()
    rec = r["recall"]
    fijos = ["DNI", "TELEFONO", "CORREO", "IBAN", "NSS", "FECHA_NAC", "EXPEDIENTE"]
    for tipo in fijos:
        cub, _, tot = rec[tipo]
        assert cub == tot, f"recall de {tipo}: {cub}/{tot}"
    cub = sum(v[0] for v in rec.values())
    tot = sum(v[2] for v in rec.values())
    assert cub / tot >= 0.95
    prec = r["precision"]
    assert sum(v[0] for v in prec.values()) / sum(v[1] for v in prec.values()) >= 0.95


def test_esperados_bien_formados():
    for js in EJEMPLOS.glob("*.esperado.json"):
        texto = js.with_name(js.name.replace(".esperado.json", ".txt")).read_text(encoding="utf-8")
        for cadena, tipo in json.loads(js.read_text(encoding="utf-8"))["datos"]:
            assert re.search(rf"(?<![\w]){re.escape(cadena)}(?![\w])", texto), (js.name, cadena)


# --- propagación de valores exactos y palabras de inicio de frase


def _por_texto(hallazgos):
    salida = {}
    for h in hallazgos:
        salida.setdefault(h.texto, set()).add(h.dato_id)
    return salida


def test_valor_detectado_se_tapa_en_todas_sus_apariciones():
    t = ("Expediente SS-2024/00871 abierto en enero.\n\nREF\tSS-2024/00871\n\n"
         "Llamó María López Ruiz. Después López Ruiz volvió.\n\nMaría López Ruiz")
    hallazgos, datos = detectar(t)
    exp = [h for h in hallazgos if h.texto == "SS-2024/00871"]
    assert len(exp) == 2 and len({h.dato_id for h in exp}) == 1 and {h.tipo for h in exp} == {"EXPEDIENTE"}
    # «Después» no se pega al apellido; «López Ruiz» va con «María López Ruiz»
    assert not any(h.texto.startswith("Después") for h in hallazgos)
    por = _por_texto(hallazgos)
    assert por["López Ruiz"] == por["María López Ruiz"] and len(por["María López Ruiz"]) == 1
    assert sum(1 for h in hallazgos if h.texto == "María López Ruiz") == 2


def test_formato_fijo_se_propaga_con_otros_separadores():
    t = "Teléfono de contacto: 762 345 678.\nOtros\t762345678\nY el DNI 99999915D; copia: 99999915d."
    hallazgos, _ = detectar(t)
    por = _por_texto(hallazgos)
    assert por["762 345 678"] == por["762345678"]
    assert por["99999915D"] == por["99999915d"]


def test_propagar_no_pisa_un_hallazgo_mas_largo():
    t = "Vive en Calle Mayor 3, Alcorcón. Trabaja en Alcorcón. Va al CEIP Mayor de Alcorcón."
    hallazgos, _ = detectar(t)
    for a in hallazgos:  # sin solapes: lo más largo se queda y la propagación no lo parte
        assert not any(b is not a and a.inicio < b.fin and b.inicio < a.fin for b in hallazgos)
    assert sum(1 for h in hallazgos if h.texto == "Alcorcón") >= 1


@pytest.mark.parametrize("palabra", ["Después", "Luego", "Ayer", "Hoy", "Entonces", "Además", "También", "Ahora"])
def test_palabra_de_inicio_de_frase_no_es_parte_del_nombre(palabra):
    t = f"Acude Carmen Ortega Vidal a la cita. {palabra} Ortega Vidal pide cita con la trabajadora social."
    hallazgos, _ = detectar(t)
    assert not any(palabra in h.texto for h in hallazgos), [h.texto for h in hallazgos]
    por = _por_texto(hallazgos)
    assert por.get("Ortega Vidal") == por["Carmen Ortega Vidal"]


def test_valor_suelto_en_una_celda_de_word():
    """El caso real: en el Word, el número de expediente suelto en una celda de tabla (sin la palabra
    «expediente» al lado) no se detectaba aunque estuviera detectado en el encabezado."""
    import io

    import docx

    from anonimizador.documentos import leer

    d = docx.Document()
    d.sections[0].header.paragraphs[0].text = "Servicios Sociales · Expediente SS-2024/00871"
    tabla = d.add_table(rows=2, cols=2)
    tabla.cell(0, 0).text, tabla.cell(0, 1).text = "Menor", "Expediente"
    tabla.cell(1, 0).text, tabla.cell(1, 1).text = "Daniel Ruiz Pérez", "SS-2024/00871"
    b = io.BytesIO()
    d.save(b)
    texto = leer("a.docx", b.getvalue())
    hallazgos, _ = detectar(texto)
    exp = [h for h in hallazgos if h.texto == "SS-2024/00871"]
    assert len(exp) == 2 and len({h.dato_id for h in exp}) == 1
