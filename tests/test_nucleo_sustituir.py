"""Pruebas de tabla de sustitutos y anonimización (pieza A)."""

from __future__ import annotations

import re
from pathlib import Path

from anonimizador.nucleo import anonimizar, construir_tabla, detectar
from anonimizador.nucleo.detectar import Dato, dni_valido, iban_valido, nss_valido, partes_persona
from anonimizador.nucleo.nombres import plegar, sexo_de

EJEMPLOS = Path(__file__).parent / "ejemplos"
FAMILIA = (
    "La titular, Laura Pérez Gómez (DNI 99999915D), vive con sus hijos Daniel Ruiz Pérez y Sara Ruiz Pérez "
    "en C/ Olmo Viejo, 14, 2.º B, 28921 Alcorcón. Tel. 762 345 678. El padre, Javier Ruiz Martín, vive en "
    "Móstoles. La Sra. Pérez refiere cansancio. Laura trabaja; Daniel estudia en el CEIP San Isidro. "
    "Cuenta ES85 1390 9960 2384 9182 6428, NSS 57/68202938/65, nacida el 14/05/1987."
)


def _todo(texto, modo, **kw):
    h, d = detectar(texto)
    tabla = construir_tabla(d, modo, **kw)
    return h, d, tabla, anonimizar(texto, h, tabla)


def test_etiquetas_por_orden_de_aparicion_y_tipo():
    h, d, tabla, salida = _todo(FAMILIA, "etiquetas")
    por_valor = {x.valor: tabla[x.id] for x in d}
    assert por_valor["Laura Pérez Gómez"] == "[PERSONA_1]"
    assert por_valor["Daniel Ruiz Pérez"] == "[PERSONA_2]"
    assert por_valor["Sara Ruiz Pérez"] == "[PERSONA_3]"
    assert por_valor["99999915D"] == "[DNI_1]"
    assert por_valor["Alcorcón"] == "[LOCALIDAD_1]"
    assert "La Sra. [PERSONA_1] refiere" in salida
    assert "[PERSONA_1] trabaja" in salida


def test_no_queda_ningun_dato_real():
    for txt in EJEMPLOS.glob("*.txt"):
        texto = txt.read_text(encoding="utf-8")
        for modo in ("etiquetas", "seudonimos"):
            h, d, tabla, salida = _todo(texto, modo)
            for x in d:
                for v in x.variantes:
                    if len(v) >= 4:
                        assert not re.search(rf"(?<![\w]){re.escape(v)}(?![\w])", salida), (txt.name, modo, v)


def test_seudonimos_mismo_sexo_y_apellidos_coherentes():
    h, d, tabla, salida = _todo(FAMILIA, "seudonimos")
    s = {x.valor: tabla[x.id] for x in d}
    madre, hijo, hija, padre = (s[k].split() for k in
                                ("Laura Pérez Gómez", "Daniel Ruiz Pérez", "Sara Ruiz Pérez", "Javier Ruiz Martín"))
    assert sexo_de(madre[0]) == "F" and sexo_de(hija[0]) == "F"
    assert sexo_de(hijo[0]) == "M" and sexo_de(padre[0]) == "M"
    # hermanos: mismos apellidos inventados; el primero del padre, el segundo de la madre
    assert hijo[1:] == hija[1:]
    assert hijo[1] == padre[1]
    assert hijo[2] == madre[1]
    # variantes cortas → forma corta del seudónimo
    assert f"La Sra. {madre[1]} refiere" in salida
    assert f"{madre[0]} trabaja" in salida
    assert f"{hijo[0]} estudia" in salida


def test_seudonimos_con_formato_valido():
    h, d, tabla, salida = _todo(FAMILIA, "seudonimos")
    s = {x.tipo: tabla[x.id] for x in d}
    assert dni_valido(s["DNI"]) and s["DNI"] != "99999915D"
    assert iban_valido(s["IBAN"]) and re.fullmatch(r"ES\d\d( \d{4}){5}", s["IBAN"])
    assert nss_valido(s["NSS"]) and re.fullmatch(r"\d\d/\d{8}/\d\d", s["NSS"])
    assert re.fullmatch(r"7\d\d \d{3} \d{3}", s["TELEFONO"])  # misma forma y primera cifra que el original
    assert re.fullmatch(r"\d\d/\d\d/1987", s["FECHA_NAC"])  # se conserva el año (la edad importa)
    assert s["DIRECCION"].startswith("C/ ") and s["DIRECCION"].endswith(tuple(f"{n:03d}" for n in range(1000)))
    assert s["DIRECCION"][-5:-3] == "28"


def test_otro_siempre_con_etiqueta():
    h, d = detectar("Trabaja en la Peña El Olivo con Laura Pérez.", siempre_tapar=["Peña El Olivo"])
    tabla = construir_tabla(d, "seudonimos")
    otro = next(x for x in d if x.tipo == "OTRO")
    assert tabla[otro.id] == "[OTRO_1]"


def test_no_repite_valores_reales_ni_ocupados():
    # el texto contiene nombres que el generador podría elegir: no deben salir como seudónimo
    texto = "Carmen López vive con Marta Gómez, Lucía Sanz y Laura Gil. Raquel Ortiz es la vecina."
    h, d = detectar(texto)
    reales = {plegar(w) for x in d for w in x.valor.split()}
    ocupados = {"Elena Cebrián", "Paula Godoy"}
    tabla = construir_tabla(d, "seudonimos", nombres_ocupados=ocupados)
    for x in d:
        s = tabla[x.id]
        assert not ({plegar(w) for w in s.split()} & reales), s
        assert s not in ocupados
    assert len(set(tabla.values())) == len(tabla)


def test_tabla_previa_se_reutiliza():
    h, d = detectar(FAMILIA)
    primera = construir_tabla(d, "seudonimos")
    previa = {x.valor: primera[x.id] for x in d}
    # otro informe de la misma familia, con una persona nueva que comparte apellido
    texto2 = "Seguimiento: Laura Pérez Gómez y su hija Sara Ruiz Pérez. Nuevo: Pedro Ruiz Pérez, hermano."
    h2, d2 = detectar(texto2)
    segunda = construir_tabla(d2, "seudonimos", tabla_previa=previa)
    s2 = {x.valor: segunda[x.id] for x in d2}
    assert s2["Laura Pérez Gómez"] == previa["Laura Pérez Gómez"]
    assert s2["Sara Ruiz Pérez"] == previa["Sara Ruiz Pérez"]
    # el hermano nuevo hereda los apellidos inventados de la familia
    assert s2["Pedro Ruiz Pérez"].split()[1:] == previa["Sara Ruiz Pérez"].split()[1:]
    # en modo etiquetas también se reutilizan y las nuevas no pisan números
    et1 = construir_tabla(d, "etiquetas")
    prev_et = {x.valor: et1[x.id] for x in d}
    et2 = construir_tabla(d2, "etiquetas", tabla_previa=prev_et)
    e2 = {x.valor: et2[x.id] for x in d2}
    assert e2["Laura Pérez Gómez"] == prev_et["Laura Pérez Gómez"]
    assert e2["Pedro Ruiz Pérez"] not in prev_et.values()


def test_determinista():
    h, d = detectar(FAMILIA)
    assert construir_tabla(d, "seudonimos") == construir_tabla(d, "seudonimos")


def test_nombre_dudoso_recibe_neutro_o_etiqueta():
    d = [Dato("d1", "PERSONA", "Xochitl Benali", ["Xochitl Benali"], 1)]
    s = construir_tabla(d, "seudonimos")["d1"]
    assert partes_persona(s)[0] in {"Alex", "Cruz", "Ariel", "Sasha", "Noa", "Eli"}


def test_mayusculas_se_conservan():
    texto = "NOMBRE: Laura Pérez Gómez. Firma: LAURA PÉREZ GÓMEZ."
    h, d, tabla, salida = _todo(texto, "seudonimos")
    s = next(tabla[x.id] for x in d if x.tipo == "PERSONA")
    assert s.upper() in salida


def test_tratamiento_con_apellido_lleva_el_apellido_inventado():
    # ejemplo 05: «el Sr. Domínguez» es Sergio Domínguez Prieto
    texto = (EJEMPLOS / "05_salud_mental.txt").read_text(encoding="utf-8")
    _, d, tabla, salida = _todo(texto, "seudonimos")
    s = {x.valor: tabla[x.id] for x in d}
    sergio = s["Sergio Domínguez Prieto"].split()
    assert f"el Sr. {sergio[1]} se muestra" in salida
    _, d, tabla, salida = _todo(texto, "etiquetas")
    e = {x.valor: tabla[x.id] for x in d}
    assert f"el Sr. {e['Sergio Domínguez Prieto']} se muestra" in salida
    assert e["Sergio Domínguez Prieto"] != e["Óscar Domínguez Prieto"]
