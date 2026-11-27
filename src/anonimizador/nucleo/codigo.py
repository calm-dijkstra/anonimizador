"""Código de informe: tres caracteres que van delante de cada etiqueta (``[K7Q-PERSONA_1]``).

Con él se sabe sin dudas de qué informe viene una respuesta de la IA. Solo se usa en el modo
«etiquetas»; los seudónimos ya son únicos por informe y no lo llevan.

- Alfabeto sin 0/O ni 1/I, que se confunden al leerlos o al copiarlos.
- ``generar`` da el primer código libre de una cadena que sale del propio texto: el mismo
  documento propone siempre el mismo código (así la respuesta de ejemplo de ``ejemplos/`` cuadra)
  y, si ya está usado en el historial, el siguiente de la cadena.
- ``etiquetas_libres`` encuentra etiquetas en lo que escribe la IA, con o sin código y con sus
  deformaciones: minúsculas, espacios, otro separador (``K7Q_PERSONA_1``, ``K7Q PERSONA 1``),
  sin corchetes o con otros, tipo con tilde («DIRECCIÓN»), Markdown escapado (``\\[K7Q-PERSONA\\_1\\]``).
"""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass
from typing import Iterable, Iterator

from .detectar import TIPOS
from .nombres import plegar

ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
LARGO = 3
_TOTAL = len(ALFABETO) ** LARGO

# Sustituto de la tabla: [K7Q-PERSONA_1] o, sin código (informes antiguos, seudónimos), [PERSONA_1]
RE_SUSTITUTO = re.compile(r"^\[(?:(?P<codigo>[A-HJ-NP-Z2-9]{3})-)?(?P<tipo>[A-Z_]+)_(?P<num>\d+)\]$")


def etiqueta(tipo: str, num: int | str, codigo: str | None = None) -> str:
    return f"[{codigo}-{tipo}_{num}]" if codigo else f"[{tipo}_{num}]"


def partes(sustituto: str) -> tuple[str | None, str, int] | None:
    """(código, tipo, número) de un sustituto que es etiqueta; None si no lo es."""
    m = RE_SUSTITUTO.match(sustituto or "")
    return (m.group("codigo"), m.group("tipo"), int(m.group("num"))) if m else None


def codigo_de(sustitutos: Iterable[str]) -> str | None:
    """El código que llevan las etiquetas de una tabla (el más repetido), o None."""
    cuenta: dict[str, int] = {}
    for s in sustitutos:
        p = partes(s)
        if p and p[0]:
            cuenta[p[0]] = cuenta.get(p[0], 0) + 1
    return max(cuenta, key=cuenta.get) if cuenta else None


def es_codigo(c: str | None) -> bool:
    return bool(c) and len(c) == LARGO and all(x in ALFABETO for x in c)


def generar(texto: str, usados: Iterable[str] = ()) -> str:
    """Primer código libre de la cadena que sale del texto (sin datos legibles: 15 bits de un hash)."""
    ocupados = {u.upper() for u in usados if u}
    if len(ocupados) >= _TOTAL:
        raise RuntimeError("No quedan códigos libres.")
    base = " ".join(texto.split()).encode("utf-8")
    for i in range(2000):
        n = int.from_bytes(hashlib.sha256(b"anonimizador/codigo/%d/" % i + base).digest()[:4], "big") % _TOTAL
        c = "".join(ALFABETO[(n // len(ALFABETO) ** k) % len(ALFABETO)] for k in range(LARGO))
        if c not in ocupados:
            return c
    while True:  # historial casi lleno: al azar
        c = "".join(secrets.choice(ALFABETO) for _ in range(LARGO))
        if c not in ocupados:
            return c


# ---------------------------------------------------------------- etiquetas en texto libre


def _patron_tipo(tipo: str) -> str:
    tildes = {"O": "[OÓoó]", "E": "[EÉeé]", "A": "[AÁaá]", "I": "[IÍií]", "U": "[UÚuú]"}
    trozos = []
    for c in tipo:
        if c == "_":
            trozos.append(r"(?:\\?_|\s+|-)?")
        else:
            trozos.append(tildes.get(c, f"[{c}{c.lower()}]"))
    return "".join(trozos)


_GUIONES = "-_‐–—"
RE_ETIQ_LIBRE = re.compile(
    r"(?P<abre>\\?[\[\(\{<«【]\s*)?"
    # código opcional: tres caracteres y un separador (guion, guion bajo, espacios o nada)
    r"(?:(?<![\w])(?P<cod>[A-Za-z2-9]{3})(?P<csep>\s*\\?[" + _GUIONES + r"]\s*|\s+|))?"
    r"(?(cod)|(?<![\w]))"
    r"(?P<tipo>" + "|".join(_patron_tipo(t) for t in sorted(TIPOS, key=len, reverse=True)) + r")"
    r"(?P<sep>\\?_|\s+|-)?(?P<num>[1-9]\d{0,2})(?!\d)(?![ .\-/]?\d)"
    r"(?P<cierra>\s*\\?[\]\)\}>»】])?"
)


def tipo_canonico(t: str) -> str | None:
    p = re.sub(r"[\s\\_-]+", "_", plegar(t)).upper()
    p = p.replace("FECHANAC", "FECHA_NAC")
    return p if p in TIPOS else None


@dataclass
class EtiquetaLibre:
    inicio: int
    fin: int
    tipo: str            # canónico: PERSONA, DIRECCION…
    num: int
    codigo: str | None   # en mayúsculas; None si no lleva
    bien_escrita: bool   # tipo sin deformar y guion bajo antes del número
    fuerte: bool         # forma clara de etiqueta: con código, con guion bajo o entre corchetes
    firme: bool = True   # el código no puede ser una palabra (dígito, guion o mayúsculas)


def _codigo(cod: str, csep: str, conocidos: set[str], debiles: set[str]) -> tuple[bool, bool]:
    """(¿es un código?, ¿firme?) para tres caracteres delante de un tipo («las PERSONA_1» no lo es)."""
    c = cod.upper()
    if not es_codigo(c):
        return False, False
    digito = any(x.isdigit() for x in c)
    guion = any(g in csep for g in _GUIONES)
    firme = digito or guion or cod == c
    if c in debiles:  # el del propio informe: en cualquier forma («k7q persona 1», «abc persona 1»)
        return True, firme
    if c in conocidos:  # otro que existe: con guion, con un dígito o escrito en mayúsculas
        return firme, firme
    # de un informe que no está (borrado…): con un dígito, o en mayúsculas y pegado con guion
    return digito or (cod == c and csep.replace("\\", "") in tuple(_GUIONES)), True


def etiquetas_libres(texto: str, conocidos: Iterable[str] = (), debiles: Iterable[str] = ()) -> Iterator[EtiquetaLibre]:
    """Etiquetas que se reconocen en un texto. ``conocidos``: códigos que existen (valen con
    minúsculas o espacios si además llevan un dígito, un guion o van en mayúsculas); ``debiles``:
    códigos que valen escritos de cualquier forma, aunque parezcan una palabra («gfv persona 2»);
    los demás, solo si no pueden confundirse con una palabra."""
    debiles = {c.upper() for c in debiles if c}
    conocidos = {c.upper() for c in conocidos if c} | debiles
    for m in RE_ETIQ_LIBRE.finditer(texto):
        tipo = tipo_canonico(m.group("tipo"))
        if not tipo:
            continue
        cod, ini = m.group("cod"), m.start()
        abre = m.group("abre")
        es, firme = _codigo(cod, m.group("csep") or "", conocidos, debiles) if cod is not None else (False, True)
        if cod is not None and not es:
            # no es un código: la etiqueta empieza en el tipo, si ahí empieza palabra
            ini = m.start("tipo")
            if ini > 0 and (texto[ini - 1].isalnum() or texto[ini - 1] == "_"):
                continue
            cod, abre = None, None
        sep = (m.group("sep") or "").replace("\\", "")
        tipo_txt = m.group("tipo").replace("\\", "")
        guion = sep == "_"
        yield EtiquetaLibre(
            inicio=ini, fin=m.end(), tipo=tipo, num=int(m.group("num")),
            codigo=cod.upper() if cod else None,
            bien_escrita=guion and tipo_txt in (tipo, tipo.lower()),
            fuerte=bool(cod) or guion or bool(abre and m.group("cierra")),
            firme=firme,
        )


def codigos_en(texto: str, conocidos: Iterable[str]) -> dict[str, set[str]]:
    """Códigos conocidos que salen en el texto → etiquetas canónicas con ese código."""
    conocidos = {c.upper() for c in conocidos if c}
    salida: dict[str, set[str]] = {}
    firmes: set[str] = set()
    # escritos de cualquier forma («gfv persona 2»), pero solo cuenta un código si al menos una vez
    # sale de forma que no puede ser una palabra: «las persona 1» no hace seguro al informe LAS
    for e in etiquetas_libres(texto, conocidos, debiles=conocidos):
        if e.codigo and e.codigo in conocidos:
            salida.setdefault(e.codigo, set()).add(etiqueta(e.tipo, e.num, e.codigo))
            if e.firme:
                firmes.add(e.codigo)
    return {c: v for c, v in salida.items() if c in firmes}
