"""Leer y escribir el CSV tal como venía: codificación, separador, comillas y saltos de línea.

Las filas se leen de una en una (sin cargar el archivo entero en listas) y se escriben a trozos,
para que 200.000 filas no ocupen más memoria de la necesaria.
"""

from __future__ import annotations

import codecs
import csv
import io
import sys
from dataclasses import dataclass
from typing import Iterable, Iterator

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))   # celdas largas (comentarios): sin el límite de 128 KB

NOMBRES_CODIFICACION = {"utf-8-sig": "UTF-8", "utf-8": "UTF-8", "cp1252": "Windows-1252", "latin-1": "Latin-1"}
SEPARADORES = (";", ",", "\t", "|")
NOMBRE_SEPARADOR = {";": "«;»", ",": "«,»", "\t": "tabulador", "|": "«|»"}
MUESTRA = 256 * 1024


@dataclass
class FormatoCSV:
    codificacion: str = "utf-8"     # utf-8-sig (con BOM), utf-8, cp1252 o latin-1
    separador: str = ";"
    comillas: str = "minimas"       # «minimas» (solo donde hace falta) o «todas»
    fin_linea: str = "\r\n"
    salto_final: bool = True        # el archivo acaba con un salto de línea

    def a_dict(self) -> dict:
        return {"codificacion": self.codificacion, "separador": self.separador, "comillas": self.comillas,
                "fin_linea": self.fin_linea, "salto_final": self.salto_final}

    @classmethod
    def de_dict(cls, d: dict) -> FormatoCSV:
        return cls(d["codificacion"], d["separador"], d["comillas"], d["fin_linea"], d["salto_final"])


def detectar_codificacion(contenido: bytes) -> str:
    if contenido.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    try:
        contenido.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        contenido.decode("cp1252")
        return "cp1252"
    except UnicodeDecodeError:
        return "latin-1"


def _muestra_texto(contenido: bytes, codificacion: str) -> str:
    trozo = contenido[:MUESTRA]
    texto = trozo.decode(codificacion, errors="ignore")
    if len(contenido) > MUESTRA:   # cortar en la última línea entera
        corte = max(texto.rfind("\n"), texto.rfind("\r"))
        if corte > 0:
            texto = texto[:corte + 1]
    return texto


def _separador(texto: str) -> str:
    mejor, mejor_puntos = ",", -1.0
    for sep in SEPARADORES:
        cuentas = []
        for i, fila in enumerate(csv.reader(io.StringIO(texto, newline=""), delimiter=sep)):
            if i >= 60:
                break
            if fila:
                cuentas.append(len(fila))
        if not cuentas:
            continue
        moda = max(set(cuentas), key=cuentas.count)
        if moda < 2:
            continue
        puntos = cuentas.count(moda) / len(cuentas) + min(moda, 50) / 1000
        if puntos > mejor_puntos + 1e-9:
            mejor, mejor_puntos = sep, puntos
    return mejor


def _fin_linea(texto: str) -> str:
    crlf = texto.count("\r\n")
    lf = texto.count("\n") - crlf
    cr = texto.count("\r") - crlf
    if crlf >= lf and crlf >= cr and crlf:
        return "\r\n"
    if cr > lf:
        return "\r"
    return "\n" if lf else "\r\n"


def _comillas(texto: str, sep: str) -> str:
    lineas = [x for x in texto.splitlines()[:30] if x.strip()]
    if not lineas:
        return "minimas"
    todas = all(x.startswith('"') and x.endswith('"') and x.count(f'"{sep}"') >= 1 for x in lineas)
    return "todas" if todas else "minimas"


def detectar_formato(contenido: bytes) -> FormatoCSV:
    cod = detectar_codificacion(contenido)
    texto = _muestra_texto(contenido, cod)
    if cod == "utf-8-sig":
        texto = texto.lstrip("﻿")
    sep = _separador(texto)
    final = contenido.rstrip(b"\x00")[-1:] in (b"\n", b"\r")
    return FormatoCSV(cod, sep, _comillas(texto, sep), _fin_linea(texto), final)


def filas(contenido: bytes, formato: FormatoCSV) -> Iterator[list[str]]:
    """Las filas del archivo, una a una."""
    flujo = io.TextIOWrapper(io.BytesIO(contenido), encoding=formato.codificacion, errors="replace", newline="")
    try:
        yield from csv.reader(flujo, delimiter=formato.separador, quotechar='"')
    finally:
        flujo.detach()


def escribir(filas_: Iterable[list[str]], formato: FormatoCSV, trozo: int = 256 * 1024) -> Iterator[bytes]:
    """El CSV escrito a trozos de bytes, con el formato del original. Lo que no cabe en la
    codificación (no debería pasar: los sustitutos son texto corriente) sale como «?»."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=formato.separador, quotechar='"', lineterminator=formato.fin_linea,
                   quoting=csv.QUOTE_ALL if formato.comillas == "todas" else csv.QUOTE_MINIMAL)
    cod = codecs.getincrementalencoder(formato.codificacion)(errors="replace")
    for fila in filas_:
        if buf.tell() >= trozo:   # se vacía antes de escribir: la última fila queda siempre en el búfer
            yield cod.encode(buf.getvalue())
            buf.seek(0)
            buf.truncate()
        w.writerow(fila)
    resto = buf.getvalue()
    if not formato.salto_final and resto.endswith(formato.fin_linea):
        resto = resto[: -len(formato.fin_linea)]
    yield cod.encode(resto, final=True)


# ----------------------------------------------------------------------------------- fila de cabecera

def es_titulo(fila: list[str], ncols: int) -> bool:
    """Una fila de título suelta: pocas celdas llenas para el ancho de la tabla."""
    llenas = sum(1 for v in fila if v.strip())
    return llenas < ncols / 2 if ncols >= 3 else llenas == 0


def detectar_cabecera(primeras: list[list[str]], ncols: int) -> int:
    """Índice (desde 0) de la fila de cabecera: la primera que no es un título suelto."""
    filas = primeras[:10]
    for i, fila in enumerate(filas):
        if not es_titulo(fila, ncols):
            return i
    return 0      # todas escasas: no hay títulos, es una tabla con muchos huecos


def notas_cabecera(primeras: list[list[str]], ncols: int, detectada: int) -> dict[int, str]:
    """Qué decir según la fila que se elija como cabecera (1, 2, 3…; hasta 4 opciones)."""
    notas: dict[int, str] = {}
    for j in range(1, min(len(primeras), max(3, detectada + 2)) + 1):
        i = j - 1
        if i == detectada:
            titulos = [k for k in range(i) if es_titulo(primeras[k], ncols)]
            if titulos:
                llenas = sum(1 for v in primeras[titulos[0]] if v.strip())
                filas_t = _lista_filas([k + 1 for k in titulos])
                verbo = "parece un título" if len(titulos) == 1 else "parecen títulos"
                extra = f": solo tiene {llenas} celda{'s' if llenas != 1 else ''} llena{'s' if llenas != 1 else ''}" \
                    if len(titulos) == 1 else ""
                notas[j] = f"Detectada sola. {filas_t[0].upper() + filas_t[1:]} {verbo}{extra}."
            else:
                notas[j] = f"Detectada sola. Una sola fila de cabecera; la {j + 1} ya trae datos."
        elif i < detectada:
            notas[j] = f"Ojo: la fila {detectada + 1} parece la cabecera de verdad (todo texto, nombres de columna)."
        else:
            antes = _lista_filas(list(range(1, j)))
            txt = f"{antes[0].upper() + antes[1:]} no se usará{'n' if j > 2 else ''}."
            txt += f" La fila {j} ya trae datos."   # después de la cabecera detectada todo son datos
            notas[j] = txt
    return notas


def _lista_filas(nums: list[int]) -> str:
    if len(nums) == 1:
        return f"la fila {nums[0]}"
    return "las filas " + ", ".join(str(n) for n in nums[:-1]) + f" y {nums[-1]}"
