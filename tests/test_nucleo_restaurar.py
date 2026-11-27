"""Ida y vuelta: anonimizar → respuesta simulada de la IA → restaurar (pieza A)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from anonimizador.nucleo import anonimizar, construir_tabla, detectar, restaurar
from anonimizador.nucleo.detectar import partes_persona

EJEMPLOS = Path(__file__).parent / "ejemplos"
TEXTO = (EJEMPLOS / "01_familia_menores.txt").read_text(encoding="utf-8")
RE_SR = re.compile(r"(?<![\w])(?:Sra|Srta|Sr\.?ª|Sr)\.?\s*$", re.IGNORECASE)


def _preparar(modo, texto=TEXTO):
    h, d = detectar(texto)
    tabla = construir_tabla(d, modo)
    real = {x.id: x.valor for x in d}
    sustitutos = {tabla[i]: real[i] for i in tabla}
    ids = {tabla[i]: i for i in tabla}
    por_valor = {x.valor: tabla[x.id] for x in d}
    return anonimizar(texto, h, tabla), sustitutos, ids, por_valor


def _igual_salvo_hipocoristicos(a: str, b: str) -> bool:
    import difflib

    from anonimizador.nucleo.nombres import mismo_nombre_de_pila

    wa, wb = a.split(), b.split()
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=wa, b=wb, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        if op == "insert" and all(re.fullmatch(r"[A-Za-zÁÉÍÓÚáéíóú]\.", w) for w in wb[j1:j2]):
            continue  # las iniciales reales («r. vidal») no se pasan a la IA y no vuelven
        if op != "replace":
            return False
        restaurado = " ".join(wa[i1:i2]).strip("(),.;:«»")
        original = " ".join(wb[j1:j2]).strip("(),.;:«»")
        if not mismo_nombre_de_pila(original, restaurado):
            return False
    return True


def _aplicar(texto, reemplazos):
    out = texto
    for r in sorted(reemplazos, key=lambda r: r.inicio, reverse=True):
        out = out[:r.inicio] + r.nuevo + out[r.fin:]
    return out


def test_etiquetas_exactas_y_deformadas():
    _, sust, ids, v = _preparar("etiquetas")
    assert v["Laura Pérez Gómez"] == "[PERSONA_1]"
    ia = (
        "## Resumen\n[PERSONA_1] cuida de (PERSONA_2) y de persona_3. La madre, PERSONA_1, vive en "
        "\\[LOCALIDAD\\_1\\]. Llamar a Persona 1 al [TELEFONO_1]. Domicilio: [DIRECCIÓN_1]. "
        "Otra: [PERSONA_99]. Sin relación: la persona 7 de la lista."
    )
    salida, reemplazos, avisos = restaurar(ia, sust, ids=ids)
    assert salida.startswith("## Resumen\nLaura Pérez Gómez cuida de Daniel Ruiz Pérez y de Sara Ruiz Pérez.")
    assert "La madre, Laura Pérez Gómez, vive en Alcorcón." in salida
    assert "Llamar a Laura Pérez Gómez al 762 345 678." in salida
    assert "Domicilio: C/ Olmo Viejo, 14, 2.º B, 28921." in salida
    assert "la persona 7 de la lista" in salida  # forma débil y no está en la tabla: no se toca
    por_tipo = {(a.tipo, a.encontrado) for a in avisos}
    assert ("deformada", "Persona 1") in por_tipo
    assert ("deformada", "[DIRECCIÓN_1]") in por_tipo
    assert ("desconocida", "[PERSONA_99]") in por_tipo
    assert not any(a.encontrado in ("(PERSONA_2)", "persona_3", "PERSONA_1") for a in avisos)
    # avisos sobre el texto de salida; reemplazos sobre el de entrada
    for a in avisos:
        if a.tipo == "deformada":
            assert salida[a.inicio:a.fin] in sust.values()
            assert a.sugerencia_dato_id in ids.values()
        else:
            assert salida[a.inicio:a.fin] == a.encontrado and a.sugerencia_dato_id is None
    assert _aplicar(ia, reemplazos) == salida
    assert {r.dato_id for r in reemplazos} <= set(ids.values())


def test_seudonimos_reescritura_y_abreviaturas():
    anon, sust, ids, v = _preparar("seudonimos")
    madre = v["Laura Pérez Gómez"].split()
    hijo = v["Daniel Ruiz Pérez"].split()
    hija = v["Sara Ruiz Pérez"].split()
    tel = v["762 345 678"]
    ia = (
        f"**{' '.join(madre)}** es madre de {hijo[0]} y de {hija[0]} {hija[1]}. La Sra. {madre[1]} debe "
        f"llamar al {tel.replace(' ', '')}. {madre[0].upper()} firmará. {madre[0]} {madre[1][0]}. lo confirma. "
        f"{hijo[0]} {madre[2]} no existe. Colegio: {v['CEIP San Isidro']}. Vive en {v['Alcorcón']}."
    )
    salida, reemplazos, avisos = restaurar(ia, sust, ids=ids)
    assert "**Laura Pérez Gómez** es madre de Daniel y de Sara Ruiz." in salida
    assert "La Sra. Pérez debe llamar al 762 345 678." in salida
    assert "LAURA firmará." in salida
    assert "Laura Pérez lo confirma." in salida
    assert "Colegio: CEIP San Isidro. Vive en Alcorcón." in salida
    deformadas = {a.encontrado: a for a in avisos if a.tipo == "deformada"}
    assert f"{madre[0]} {madre[1][0]}." in deformadas
    assert deformadas[f"{madre[0]} {madre[1][0]}."].sugerencia_dato_id == ids[v["Laura Pérez Gómez"]]
    assert f"{hijo[0]} {madre[2]}" in deformadas  # mezcla piezas de dos personas: restaurada con aviso
    assert _aplicar(ia, reemplazos) == salida


def test_trozos_de_lugar_y_centro():
    _, sust, ids, v = _preparar("seudonimos")
    centro = v["CEIP San Isidro"].split(" ", 1)[1]  # «Valle Verde» sin «CEIP»
    salida, _, avisos = restaurar(f"En el colegio {centro} lo saben.", sust, ids=ids)
    assert salida == "En el colegio San Isidro lo saben."
    assert avisos[0].tipo == "deformada" and avisos[0].sugerencia_dato_id == ids[v["CEIP San Isidro"]]


def test_correcciones_del_usuario():
    _, sust, ids, v = _preparar("etiquetas")
    ia = "La P1 vive con PERSONA-2. El tal Pepe no cuenta."
    salida, _, avisos = restaurar(ia, sust, correcciones={"P1": "[PERSONA_1]", "Pepe": "nada"}, ids=ids)
    assert salida.startswith("La Laura Pérez Gómez vive con Daniel Ruiz Pérez.")
    assert "Pepe" in salida
    assert [a.encontrado for a in avisos] == ["PERSONA-2"]


def test_sin_ids_el_campo_lleva_el_sustituto():
    _, sust, _, v = _preparar("etiquetas")
    _, reemplazos, _ = restaurar("Hola [PERSONA_1].", sust)
    assert reemplazos[0].dato_id == "[PERSONA_1]"


def test_ida_y_vuelta_de_todos_los_ejemplos():
    for txt in sorted(EJEMPLOS.glob("*.txt")):
        texto = txt.read_text(encoding="utf-8")
        for modo in ("etiquetas", "seudonimos"):
            anon, sust, ids, _ = _preparar(modo, texto)
            salida, reemplazos, avisos = restaurar(anon, sust, ids=ids)
            assert not [a for a in avisos if a.tipo == "desconocida"], (txt.name, modo)
            if modo == "seudonimos":
                # las formas cortas vuelven a su forma corta real; un hipocorístico («Manolo»)
                # comparte seudónimo con su nombre («Manuel») y vuelve como el nombre
                assert _igual_salvo_hipocoristicos(salida, texto), (txt.name, modo)
            else:
                # una etiqueta no sabe si era «Laura» o «Laura Pérez Gómez»: vuelve el valor completo
                h, d = detectar(texto)
                valor = {x.id: x.valor for x in d}
                # salvo tras «Sr.»/«Sra.»: ahí vuelven solo los apellidos («el Sr. Domínguez Prieto»)
                esperado = texto
                for x in sorted(h, key=lambda x: x.inicio, reverse=True):
                    v = valor[x.dato_id]
                    if x.tipo == "PERSONA" and RE_SR.search(texto[max(0, x.inicio - 8):x.inicio]):
                        nombre, apellidos = partes_persona(v)
                        v = " ".join(apellidos) if nombre and apellidos else v
                    esperado = esperado[:x.inicio] + v + esperado[x.fin:]
                assert salida == esperado, (txt.name, modo)


def test_tratamiento_vuelve_con_el_apellido_real():
    texto = (EJEMPLOS / "05_salud_mental.txt").read_text(encoding="utf-8")
    # seudónimos: «el Sr. Ortega» vuelve como «el Sr. Domínguez», no con el nombre completo
    anon, sust, ids, v = _preparar("seudonimos", texto)
    falso = v["Sergio Domínguez Prieto"].split()[1]
    assert f"el Sr. {falso} se muestra" in anon
    salida, _, avisos = restaurar(f"Conviene que el Sr. {falso} retome la medicación.", sust, ids=ids)
    assert salida == "Conviene que el Sr. Domínguez retome la medicación."
    assert not avisos
    salida, _, _ = restaurar(anon, sust, ids=ids)
    assert "el Sr. Domínguez se muestra desconfiado" in salida
    # etiquetas: la etiqueta es de Sergio; tras «Sr.» vuelven sus apellidos, tras «D.» el nombre entero
    anon, sust, ids, v = _preparar("etiquetas", texto)
    et = v["Sergio Domínguez Prieto"]
    assert f"el Sr. {et} se muestra" in anon
    salida, _, _ = restaurar(f"El Sr. {et} y su madre. D. {et} firma. {et} acude.", sust, ids=ids)
    assert salida == ("El Sr. Domínguez Prieto y su madre. D. Sergio Domínguez Prieto firma. "
                      "Sergio Domínguez Prieto acude.")


def test_sin_red():
    """El motor se carga y analiza con los sockets bloqueados en un proceso limpio."""
    codigo = (
        "import socket\n"
        "def no(*a, **k): raise RuntimeError('intento de red')\n"
        "socket.socket.connect = no; socket.create_connection = no; socket.getaddrinfo = no\n"
        "from anonimizador.nucleo import detectar\n"
        "h, d = detectar('Laura Pérez Gómez vive en Getafe, en la calle Mayor 3.')\n"
        "print(sorted({x.tipo for x in h}))\n"
    )
    env = dict(os.environ, HF_HUB_OFFLINE="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "PERSONA" in r.stdout and "LOCALIDAD" in r.stdout
