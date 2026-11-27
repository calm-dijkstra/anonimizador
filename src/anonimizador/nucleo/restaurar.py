"""Restauración: devuelve los datos reales a la respuesta de la IA.

Qué se reconoce, por orden de preferencia cuando dos cosas se solapan:

1. ``correcciones`` del usuario (texto deformado → sustituto confirmado). Si el sustituto
   no está en la tabla, ese texto se deja tal cual y sin aviso (el usuario lo descarta).
   ``textos`` del usuario (texto encontrado → texto literal que escribe ella): se pone ese
   texto tal cual, sin aviso; su ``Reemplazo`` lleva ``dato_id`` ``None`` y ``a_mano``.
2. Etiquetas: ``[K7Q-PERSONA_1]`` y deformaciones (``k7q_persona_1``, ``(K7Q PERSONA 1)``,
   ``PERSONA_1``, ``Persona 1``, ``\\[PERSONA\\_1\\]``, ``[DIRECCIÓN_1]``…; ver ``codigo.py``).
   Con el código del informe (si lo tiene), guion bajo y el tipo bien escrito → segura. Sin el
   código, con espacio, sin separador o con el tipo con tilde → se restaura y deja aviso
   «deformada». Con el código de otro informe → aviso «desconocida» y no se toca.
   Etiqueta con forma clara (corchetes o guion bajo) que no está en la tabla → aviso
   «desconocida» y no se toca. Formas débiles («persona 7» en prosa) que no están → se ignoran.
   Una etiqueta de persona tras «Sr.», «Sra.», «Srta.» o «Sr.ª» se restaura solo con los
   apellidos («el Sr. [PERSONA_1]» → «el Sr. Domínguez Prieto»).
3. Seudónimos completos, sin distinguir mayúsculas y con espacios flexibles; los de
   formato numérico (DNI, teléfono, IBAN…) también con otros separadores («765477821»).
4. Piezas de seudónimos de persona («Carmen», «Ortega», «Carmen Ortega»): cada nombre y
   apellido inventado corresponde a uno real (la tabla se construye así), de modo que una
   secuencia de piezas se restaura pieza a pieza. Si la secuencia es un trozo seguido de un
   seudónimo conocido → segura; si salta piezas («Carmen Ríos» de «Carmen Ortega Ríos») →
   restaurada con aviso «deformada». Abreviaturas («Carmen O.») → se completan si solo
   encaja una persona, con aviso «deformada».
5. Trozos de seudónimos de lugar/centro/dirección («Los Almendros» de «CEIP Los Almendros»,
   «C/ del Pinar» de «C/ del Pinar 12, 3.º A») → restaurados con aviso «deformada».

``Reemplazo.dato_id`` y ``Aviso.sugerencia_dato_id`` llevan el dato_id si se pasa ``ids``
(sustituto → dato_id); si no, llevan el propio sustituto, que identifica el dato igual de bien.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from .codigo import codigo_de, etiqueta, etiquetas_libres
from .detectar import RE_CENTRO, RE_DIRECCION, partes_persona
from .nombres import LOCALIDADES_SEUDO_A, plegar
from .sustituir import APELLIDOS_SEUDO_SET, NOMBRES_SEUDO_SET, RE_ETIQUETA


@dataclass
class Reemplazo:  # sobre el texto de ENTRADA
    inicio: int
    fin: int
    nuevo: str
    dato_id: str | None
    a_mano: bool = False  # texto escrito por la usuaria (no es un dato de la tabla)


@dataclass
class Aviso:  # posiciones sobre el texto de SALIDA restaurado
    inicio: int
    fin: int
    tipo: str  # "desconocida" | "deformada"
    encontrado: str
    sugerencia_dato_id: str | None


@dataclass
class _M:
    inicio: int
    fin: int
    prio: int
    nuevo: str | None  # None → no se toca
    clave: str | None  # sustituto (para dato_id)
    aviso: str | None  # None | "deformada" | "desconocida"
    sugerencia: str | None = None  # sustituto sugerido
    a_mano: bool = False  # texto literal de la usuaria


# «Sr.», «Sra.», «Srta.», «Sr.ª» y «señor», «señora», «señorita» van con el apellido:
# «el Sr. [PERSONA_1]» o «la señora [PERSONA_1]» → «… Domínguez Prieto».
# «D.», «Dña.», «Don», «Doña» van con el nombre completo y no se tocan.
RE_TRATAMIENTO_APELLIDO = re.compile(
    r"(?<![\w])(?:Sra|Srta|Sr\.?ª|Sr|se[ñn]ora|se[ñn]orita|se[ñn]or)\.?\s*$", re.IGNORECASE)


def _solo_apellidos(texto: str, ini: int, tipo: str, real: str) -> str:
    """Valor real de una etiqueta de persona: solo los apellidos si va tras «Sr.», «Sra.», «señora»…"""
    if tipo != "PERSONA" or not RE_TRATAMIENTO_APELLIDO.search(texto[max(0, ini - 12):ini]):
        return real
    nombre, apellidos = partes_persona(real)
    return " ".join(apellidos) if nombre and apellidos else real


def _etiquetas(texto: str, sustitutos: dict[str, str], codigos: Iterable[str] = ()) -> list[_M]:
    propio = codigo_de(sustitutos)
    conocidos = {c.upper() for c in codigos if c} | ({propio} if propio else set())
    out = []
    for e in etiquetas_libres(texto, conocidos, debiles={propio} if propio else ()):
        if e.codigo and e.codigo != propio:
            # de otro informe (o de uno que ya no está): no se toca
            out.append(_M(e.inicio, e.fin, 1, None, None, "desconocida"))
            continue
        canon = next((c for c in dict.fromkeys([etiqueta(e.tipo, e.num, propio), etiqueta(e.tipo, e.num)])
                      if c in sustitutos), None)
        if canon:
            # sin deformar: con su código (si el informe lo tiene), guion bajo y el tipo bien escrito
            seguro = e.bien_escrita and (e.codigo is not None or propio is None)
            nuevo = _solo_apellidos(texto, e.inicio, e.tipo, sustitutos[canon])
            out.append(_M(e.inicio, e.fin, 1, nuevo, canon, None if seguro else "deformada", canon))
        elif e.fuerte:
            out.append(_M(e.inicio, e.fin, 1, None, None, "desconocida"))
    return out


def _flex(s: str) -> str:
    """Patrón de un sustituto: espacios flexibles; si es numérico, separadores flexibles."""
    digitos = sum(c.isdigit() for c in s)
    letras = sum(c.isalpha() for c in s)
    if digitos >= 6 and letras <= 4:  # DNI, teléfono, IBAN, NSS, expediente
        alnum = [c for c in s if c.isalnum()]
        prefijo = ""
        m = re.match(r"\s*(?:\+|00)34[\s.\-]?", s)
        if m:  # teléfono con prefijo: la IA puede quitarlo o cambiarlo
            alnum = [c for c in s[m.end():] if c.isalnum()]
            prefijo = r"(?:(?:\+|00)34[\s.\-]?)?"
        return prefijo + r"[\s.\-/]?".join(re.escape(c) for c in alnum)
    return r"\s+".join(re.escape(p) for p in s.split())


def _estilo(modelo: str, real: str) -> str:
    """Escribe «real» con el mismo estilo de mayúsculas que «modelo» (lo que puso la IA)."""
    letras = [c for c in modelo if c.isalpha()]
    if len(letras) > 1 and all(c.isupper() for c in letras):
        return real.upper()
    if letras and all(c.islower() for c in letras):
        return real.lower()
    if real.isupper() and len(real) > 1:  # «GARCÍA» escrito por la IA como «García»
        return " ".join(w if w.lower() in {"de", "del", "la", "i", "y"} else w[:1] + w[1:].lower() for w in real.split())
    return real


def _completos(texto: str, sustitutos: dict[str, str]) -> list[_M]:
    out = []
    for s, real in sustitutos.items():
        if RE_ETIQUETA.match(s) or not s.strip():
            continue
        pat = re.compile(r"(?<![\w+])" + _flex(s) + r"(?![\w])", re.IGNORECASE)
        for m in pat.finditer(texto):
            t = m.group(0)
            nuevo = real
            if any(c.isalpha() for c in s) and (t.isupper() or t.islower()) and t != s:
                nuevo = _estilo(t, real)
            out.append(_M(m.start(), m.end(), 2, nuevo, s, None))
    return out


def _es_seudo_persona(s: str) -> bool:
    ws = s.split()
    if not ws or any(not w[:1].isupper() or any(c.isdigit() for c in w) for w in ws):
        return False
    return all(plegar(w) in NOMBRES_SEUDO_SET | APELLIDOS_SEUDO_SET for w in ws)


def _personas(texto: str, sustitutos: dict[str, str]) -> list[_M]:
    personas = []  # (sustituto, piezas falsas, piezas reales)
    mapa: dict[str, set[str]] = {}
    for s, real in sustitutos.items():
        if not _es_seudo_persona(s):
            continue
        nombre, apellidos = partes_persona(real)
        piezas_r = ([nombre] if nombre else []) + apellidos
        piezas_f = s.split()
        if len(piezas_r) != len(piezas_f):
            continue
        personas.append((s, piezas_f, piezas_r))
        for f, r in zip(piezas_f, piezas_r):
            mapa.setdefault(f, set()).add(r)
    if not mapa:
        return []
    alt = "|".join(re.escape(f) for f in sorted(mapa, key=len, reverse=True))
    alt_may = "|".join(re.escape(f.upper()) for f in sorted(mapa, key=len, reverse=True))
    alt_min = "|".join(re.escape(f.lower()) for f in sorted(mapa, key=len, reverse=True))
    pat = re.compile(
        rf"(?<![\w])(?P<run>(?:{alt})(?:\s+(?:{alt}))*|(?:{alt_may})(?:\s+(?:{alt_may}))*"
        rf"|(?:{alt_min})(?:\s+(?:{alt_min}))*)(?![\w])"
        r"(?P<abr>\s+[A-ZÁÉÍÓÚÑ]\.)?"
    )
    forma = {f.upper(): f for f in mapa} | {f.lower(): f for f in mapa} | {f: f for f in mapa}
    out = []
    for m in pat.finditer(texto):
        fichas_txt = m.group("run").split()
        mayus = fichas_txt[0].isupper() and len(fichas_txt[0]) > 1
        fichas = [forma[f] for f in fichas_txt]
        if any(len(mapa[f]) > 1 for f in fichas):
            # una pieza inventada que corresponde a dos reales distintas: no se adivina
            out.append(_M(m.start("run"), m.end("run"), 3, None, None, "deformada"))
            continue
        reales = [_estilo(t, next(iter(mapa[f]))) for t, f in zip(fichas_txt, fichas)]
        nuevo = " ".join(reales)
        # ¿trozo seguido de alguna persona?
        contiene = [
            p for p in personas
            if any(p[1][i:i + len(fichas)] == fichas for i in range(len(p[1]) - len(fichas) + 1))
        ]
        abr = m.group("abr")
        if abr:
            inicial = plegar(abr.strip()[0])
            cands = []
            for s, pf, pr in personas:
                for i in range(len(pf) - len(fichas)):
                    if pf[i:i + len(fichas)] == fichas and plegar(pf[i + len(fichas)])[0] == inicial:
                        cands.append((s, pr[i + len(fichas)]))
            if len({c[1] for c in cands}) == 1:
                completo = nuevo + " " + (cands[0][1].upper() if mayus else cands[0][1])
                sug = cands[0][0] if len({c[0] for c in cands}) == 1 else None
                out.append(_M(m.start(), m.end(), 3, completo, sug, "deformada", sug))
            else:
                out.append(_M(m.start("run"), m.end("run"), 3, nuevo, None, "deformada", None))
            continue
        if contiene:
            clave = contiene[0][0] if len({p[0] for p in contiene}) == 1 else None
            out.append(_M(m.start("run"), m.end("run"), 3, nuevo, clave, None))
        else:
            sub = [p for p in personas if all(f in p[1] for f in fichas)]
            sug = sub[0][0] if len(sub) == 1 else None
            out.append(_M(m.start("run"), m.end("run"), 3, nuevo, sug, "deformada", sug))
    return out


def _trozos(texto: str, sustitutos: dict[str, str]) -> list[_M]:
    """Trozos reconocibles de seudónimos que no son de persona."""
    pares = []  # (trozo falso, trozo real, sustituto)
    for s, real in sustitutos.items():
        if RE_ETIQUETA.match(s) or _es_seudo_persona(s):
            continue
        mc_s, mc_r = RE_CENTRO.match(s), RE_CENTRO.match(real)
        md_s, md_r = RE_DIRECCION.match(s), RE_DIRECCION.match(real)
        if md_s and md_r:
            pares.append((f"{md_s.group('via')} {md_s.group('nombre')}", f"{md_r.group('via')} {md_r.group('nombre')}", s))
            pares.append((md_s.group("nombre"), md_r.group("nombre"), s))
        elif mc_s and mc_r:
            pares.append((mc_s.group("nombre").strip(), mc_r.group("nombre").strip(), s))
        elif s.split() and s.split()[0] in LOCALIDADES_SEUDO_A and len(s.split()) > 1:
            pares.append((s.split()[0], real, s))
    out = []
    for falso, real, s in pares:
        if len(falso) < 4:
            continue
        pat = re.compile(r"(?<![\w])" + r"\s+".join(re.escape(p) for p in falso.split()) + r"(?![\w])")
        for m in pat.finditer(texto):
            out.append(_M(m.start(), m.end(), 4, real, s, "deformada", s))
    return out


def _correcciones(texto: str, sustitutos: dict[str, str], correcciones: dict[str, str]) -> list[_M]:
    out = []
    for deformado, sust in (correcciones or {}).items():
        if not deformado:
            continue
        pat = re.compile(r"(?<![\w])" + re.escape(deformado) + r"(?![\w])")
        for m in pat.finditer(texto):
            if sust in sustitutos:
                out.append(_M(m.start(), m.end(), 0, sustitutos[sust], sust, None))
            else:
                out.append(_M(m.start(), m.end(), 0, None, None, None))
    return out


def _textos(texto: str, textos: dict[str, str]) -> list[_M]:
    """Lo que la usuaria ha decidido escribir a mano en lugar de un texto encontrado: tal cual."""
    out = []
    for encontrado, nuevo in (textos or {}).items():
        if not encontrado or not nuevo:
            continue
        pat = re.compile(r"(?<![\w])" + re.escape(encontrado) + r"(?![\w])")
        out += [_M(m.start(), m.end(), 0, nuevo, None, None, a_mano=True) for m in pat.finditer(texto)]
    return out


def restaurar(
    texto_ia: str,
    sustitutos: dict[str, str],
    correcciones: dict[str, str] = {},
    ids: dict[str, str] | None = None,
    codigos: Iterable[str] = (),
    textos: dict[str, str] | None = None,
) -> tuple[str, list[Reemplazo], list[Aviso]]:
    """``sustitutos``: sustituto → valor real. ``ids`` (opcional): sustituto → dato_id.
    ``codigos`` (opcional): códigos de los demás informes del historial, para reconocer sus
    etiquetas aunque vengan deformadas (``k7q persona 1``) y no confundirlas con las de este.
    ``textos`` (opcional): texto encontrado → texto literal que escribe la usuaria."""
    cands = (
        _textos(texto_ia, textos)
        + _correcciones(texto_ia, sustitutos, correcciones)
        + _etiquetas(texto_ia, sustitutos, codigos)
        + _completos(texto_ia, sustitutos)
        + _personas(texto_ia, sustitutos)
        + _trozos(texto_ia, sustitutos)
    )
    ocupado = bytearray(len(texto_ia))
    elegidos: list[_M] = []
    for c in sorted(cands, key=lambda c: (c.prio, -(c.fin - c.inicio), c.inicio)):
        if any(ocupado[c.inicio:c.fin]):
            continue
        ocupado[c.inicio:c.fin] = b"\x01" * (c.fin - c.inicio)
        elegidos.append(c)
    elegidos.sort(key=lambda c: c.inicio)

    def _id(s: str | None) -> str | None:
        if s is None:
            return None
        return ids.get(s, s) if ids is not None else s

    partes, reemplazos, avisos = [], [], []
    pos, salida_len = 0, 0
    for c in elegidos:
        trozo = texto_ia[pos:c.inicio]
        partes.append(trozo)
        salida_len += len(trozo)
        original = texto_ia[c.inicio:c.fin]
        nuevo = original if c.nuevo is None else c.nuevo
        if c.nuevo is not None:
            reemplazos.append(Reemplazo(c.inicio, c.fin, nuevo, _id(c.clave), c.a_mano))
        if c.aviso:
            avisos.append(Aviso(salida_len, salida_len + len(nuevo), c.aviso, original, _id(c.sugerencia)))
        partes.append(nuevo)
        salida_len += len(nuevo)
        pos = c.fin
    partes.append(texto_ia[pos:])
    return "".join(partes), reemplazos, avisos
