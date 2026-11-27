"""Modo tutorial: la respuesta «de la IA» que se simula a partir del informe anonimizado.

Se parte del texto anonimizado de verdad (el de la sesión del tutorial), se le da forma de
respuesta de una IA (títulos, listas, un tono más cercano, un par de apartados nuevos) y se
conservan todos los sustitutos tal cual, salvo uno que se escribe a propósito de otra manera
(«[PERSONA_1]» sin el código en vez de «[K7Q-PERSONA_1]», «Carmen O.» en vez de «Carmen Ortega
Ruiz»), para que al restaurar salga exactamente un aviso y la usuaria practique a resolverlo. Las
demás etiquetas conservan el código, así que se sabe sin dudas de qué informe viene.

Vale para etiquetas y para seudónimos: la deformación se elige probando con el `restaurar` real
hasta dar con una que produzca un único aviso con sugerencia.
"""

from __future__ import annotations

import re
from typing import Callable, Iterable

from .nucleo import codigo

INTRO = ("Aquí tienes el informe revisado. He mantenido todos los datos tal como venían y he "
         "suavizado algunas expresiones para que el tono sea más cercano y respetuoso con la familia. "
         "Al final te propongo algunos pasos para el seguimiento.")
CIERRE = ("Espero que te sirva. Si quieres, puedo preparar también una versión más breve "
          "para la próxima reunión de coordinación.")


def _como_respuesta(texto: str) -> str:
    """Le da al texto anonimizado la forma típica de una respuesta de IA (markdown sencillo)."""
    lineas = [l.rstrip() for l in texto.replace("\r\n", "\n").split("\n")]
    salida: list[str] = []
    primera = True
    for i, l in enumerate(lineas):
        if not l.strip():
            continue
        if "\t" in l:  # fila de una tabla de Word: «- Campo: valor»
            celdas = [c.strip() for c in l.split("\t") if c.strip()]
            if len(celdas) >= 2:
                salida.append(f"- **{celdas[0]}:** " + " · ".join(celdas[1:]))
            elif celdas:
                salida.append("- " + celdas[0])
            continue
        if salida and salida[-1].startswith("- "):
            salida.append("")
        corto = len(l) <= 60 and not re.search(r"[.:;,!?)»\]]$", l.strip())
        siguiente = next((x for x in lineas[i + 1:] if x.strip()), "")
        if primera and corto:
            salida += [f"# {l.strip()}", ""]
        elif corto and siguiente and not l.lstrip().startswith(("-", "*", "#")):
            salida += [f"## {l.strip()}", ""]
        else:
            salida += [l, ""]
        primera = False
    return "\n".join(salida).strip()


def _deformaciones(sustituto: str) -> Iterable[str]:
    """Formas en que una IA suele estropear un sustituto, de la más a la menos probable."""
    p = codigo.partes(sustituto)
    if p:
        cod, tipo, num = p
        legible = tipo.replace("_", " ").capitalize()
        if cod:
            yield f"[{tipo}_{num}]"         # [K7Q-PERSONA_1] -> [PERSONA_1] (sin el código)
        yield f"{legible} {num}"            # -> Persona 1
        yield f"{tipo.lower()}_{num}"       # -> persona_1
        yield f"[{legible} {num}]"          # -> [Persona 1]
        return
    piezas = sustituto.split()
    if len(piezas) >= 2:
        yield f"{piezas[0]} {piezas[1][0]}."            # Carmen Ortega Ruiz -> Carmen O.
        if len(piezas) >= 3:
            yield f"{piezas[0]} {piezas[-1]}"           # -> Carmen Ruiz


def _componer(cuerpo: str, completo: str, deformado: str) -> str:
    return "\n".join([
        INTRO, "", cuerpo, "",
        "## Puntos fuertes", "",
        f"- {completo} muestra una actitud colaboradora y mucha implicación en el bienestar de los suyos.",
        "- La red de apoyo familiar es un recurso valioso que conviene reforzar.", "",
        "## Propuestas para el seguimiento", "",
        f"1. Mantener una entrevista mensual con {deformado} para revisar cómo evoluciona la situación.",
        "2. Coordinarse con el colegio para recibir un breve informe cada trimestre.",
        "3. Explorar recursos de conciliación y de orientación laboral.", "",
        CIERRE,
    ])


def simular_respuesta(texto_anonimizado: str, tabla: list, restaurar: Callable) -> str:
    """`tabla`: filas con `dato_id`, `tipo`, `valor`, `sustituto` (las del historial).
    `restaurar`: la función del núcleo, para comprobar que sale exactamente un aviso."""
    cuerpo = _como_respuesta(texto_anonimizado)
    presentes = [f for f in tabla if f.sustituto and f.sustituto in texto_anonimizado]
    presentes.sort(key=lambda f: texto_anonimizado.find(f.sustituto))
    personas = [f for f in presentes if f.tipo == "PERSONA"]
    candidatas = personas + [f for f in presentes if f.tipo != "PERSONA"]
    por_sust = {f.sustituto: f.valor for f in tabla}
    ids = {f.sustituto: f.dato_id for f in tabla}

    def avisos(texto: str) -> list:
        return restaurar(texto, por_sust, {}, ids)[2]

    for f in candidatas:
        for deformado in _deformaciones(f.sustituto):
            texto = _componer(cuerpo, f.sustituto, deformado)
            a = avisos(texto)
            if len(a) == 1 and a[0].sugerencia_dato_id == f.dato_id:
                return texto
    # Sin nada que deformar (informe sin datos tapados): una respuesta sin avisos
    nombre = personas[0].sustituto if personas else "la persona atendida"
    return _componer(cuerpo, nombre, nombre)
