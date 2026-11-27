"""¿De qué informe del historial viene esta respuesta de la IA?

Primero, el **código de informe**: si la respuesta trae etiquetas con el código de un informe
(``[K7Q-PERSONA_1]``, también deformadas: ``k7q persona 1``…), viene de ese, sin dudas
(confianza «seguro»). Si trae códigos de varios, salen todos como «seguro» y elige la usuaria.
Varios informes pueden compartir código («Usar las mismas»): de esos, el que tenga más etiquetas
de la respuesta y, a igualdad, el más reciente.

Si no aparece ningún código conocido (la IA los quitó todos, nombres inventados, informes de
antes de los códigos), plan B: el parecido. Combina tres señales por informe:

- **Texto**: cuánto del contenido de la respuesta está en el texto anonimizado guardado.
  Dos medidas que aguantan reescrituras y reordenaciones: contención de palabras y pares de
  palabras ponderada por rareza (las palabras de plantilla, comunes a muchos informes, pesan
  poco) y parecido por párrafos con rapidfuzz (token_sort_ratio, mejor párrafo del informe).
- **Sustitutos**: los seudónimos son únicos por informe → señal fuerte (cada uno pesa
  1/nº de informes que lo usan). Las etiquetas [PERSONA_1] se repiten entre informes: cuenta
  sobre todo el conjunto (que todas las de la respuesta existan en el informe).
- **Nombre del fichero** de la respuesta, si lo hay: pista débil.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from .historial import normalizar
from .nucleo import codigo as cod

MUY_PROBABLE = 0.8
PROBABLE = 0.5
MARGEN_DESTACADO = 0.15  # distancia mínima al segundo para «muy_probable»
MINIMO_CANDIDATO = 0.15
MAX_CANDIDATOS = 5
BASE_PARRAFOS = 0.45
# Una reescritura completa por la IA conserva en torno a la mitad de los rasgos (palabras y
# pares); un texto sin relación, menos de 0,15. Curva logística centrada entre ambos.
CENTRO_TEXTO = 0.30
PENDIENTE_TEXTO = 12.0

# [PERSONA_1], [DIRECCIÓN 1]… y con código delante ([K7Q-PERSONA_1]), que en el plan B no cuenta
_ETIQUETA = re.compile(r"\[\s*(?:[A-Za-z2-9]{3}\s*[-_]\s*)?([A-Za-zÁÉÍÓÚÜÑáéíóúüñ_]+?)[\s_]*(\d+)\s*\]")
_PALABRA = re.compile(r"\w+")
_VACIAS = set(
    "de la el en y a los las del que se con por un una para su sus al es lo como mas pero sus le ya o "
    "este esta estos estas ese esa son fue ha han muy sin sobre entre tambien hay desde hasta donde "
    "cuando porque segun".split()
)


@dataclass
class InformeRef:
    informe_id: str
    nombre: str
    fecha: str
    texto_anonimizado: str
    sustitutos: list[str]
    modo: str = "etiquetas"
    codigo: str | None = None


@dataclass
class Candidato:
    informe_id: str
    nombre: str
    fecha: str
    parecido: float
    etiquetas_coinciden: int
    etiquetas_total: int
    confianza: str = "poco_probable"  # "seguro" (por código) | "muy_probable" | "probable" | "poco_probable"
    codigo: str | None = None
    motivo: str = ""
    detalle: dict = field(default_factory=dict)

    def a_dict(self) -> dict:
        return {
            "informe_id": self.informe_id, "nombre": self.nombre, "fecha": self.fecha, "codigo": self.codigo,
            "parecido": round(self.parecido, 3), "etiquetas_coinciden": self.etiquetas_coinciden,
            "etiquetas_total": self.etiquetas_total, "confianza": self.confianza, "motivo": self.motivo,
        }


# ---------------------------------------------------------------- utilidades


def _clave_etiqueta(texto: str) -> str | None:
    m = _ETIQUETA.fullmatch(texto.strip())
    if not m:
        return None
    return f"[{normalizar(m.group(1)).upper()}_{int(m.group(2))}]"


def etiquetas_en(texto: str) -> set[str]:
    """Etiquetas del texto, normalizadas: [DIRECCIÓN_1], [ Direccion 1 ] → [DIRECCION_1]."""
    return {f"[{normalizar(m.group(1)).upper()}_{int(m.group(2))}]" for m in _ETIQUETA.finditer(texto)}


def _tokens(texto: str) -> list[str]:
    texto = _ETIQUETA.sub(" ", texto)  # las etiquetas se miden aparte
    # raíz pobre: los 6 primeros caracteres («realiza», «realizada» → «realiz»)
    return [t[:6] for t in _PALABRA.findall(normalizar(texto)) if len(t) > 2 and t not in _VACIAS and not t.isdigit()]


def _rasgos(tokens: list[str]) -> set[str]:
    return set(tokens) | {a + " " + b for a, b in zip(tokens, tokens[1:])}


def _contencion(resp: set[str], inf: set[str], idf) -> float:
    """Parte (ponderada por rareza) de los rasgos de la respuesta que están en el informe."""
    total = sum(idf(t) for t in resp)
    return sum(idf(t) for t in resp & inf) / total if total else 0.0


def _parrafos(texto: str) -> list[str]:
    trozos = [p for p in re.split(r"\n\s*\n|\n(?=\s*[#\-*])|(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ\[])", texto)]
    return [" ".join(_tokens(p)) for p in trozos if len(_tokens(p)) >= 4]


def _contiene(sustituto: str, texto_norm: str) -> bool:
    s = normalizar(sustituto).strip()
    if not s:
        return False
    return re.search(r"(?<!\w)" + re.escape(s) + r"(?!\w)", texto_norm) is not None


# ---------------------------------------------------------------- puntuación


def _motivo(c: Candidato) -> str:
    if not c.etiquetas_total:
        return ""
    if c.etiquetas_coinciden == c.etiquetas_total:
        return "coincide su dato tapado" if c.etiquetas_total == 1 else f"coinciden sus {c.etiquetas_total} datos tapados"
    return f"coinciden {c.etiquetas_coinciden} de sus {c.etiquetas_total} datos tapados"


def por_codigo(texto_respuesta: str, informes: list[InformeRef]) -> list[Candidato]:
    """Informes cuyo código sale en las etiquetas de la respuesta (uno por código), con más
    etiquetas primero. Vacío si no sale ningún código conocido."""
    conocidos = {i.codigo for i in informes if i.codigo}
    if not conocidos:
        return []
    hallados = cod.codigos_en(texto_respuesta, conocidos)
    salida = []
    for c, etiquetas in hallados.items():
        familia = [i for i in informes if i.codigo == c]
        mejor = max(familia, key=lambda i: (len(etiquetas & set(i.sustitutos)), i.fecha))
        propias = [s for s in mejor.sustitutos if cod.partes(s)]
        salida.append(Candidato(
            mejor.informe_id, mejor.nombre, mejor.fecha, 1.0, len(etiquetas & set(propias)), len(propias),
            confianza="seguro", codigo=c, motivo=f"lleva el código {c}", detalle={"etiquetas_respuesta": len(etiquetas)}))
    salida.sort(key=lambda x: -x.detalle["etiquetas_respuesta"])
    return salida


def puntuar(texto_respuesta: str, informes: list[InformeRef], nombre_respuesta: str | None = None) -> list[Candidato]:
    """Candidatos: primero los que trae por código («seguro»); después, por parecido, de más a
    menos (solo los que superan un mínimo)."""
    if not informes or not texto_respuesta.strip():
        return []
    seguros = por_codigo(texto_respuesta, informes)
    resto = _por_parecido(texto_respuesta, informes, nombre_respuesta)
    ya = {c.informe_id for c in seguros}
    return seguros + [c for c in resto if c.informe_id not in ya][:max(0, MAX_CANDIDATOS - len(seguros))]


def _por_parecido(texto_respuesta: str, informes: list[InformeRef], nombre_respuesta: str | None) -> list[Candidato]:

    n = len(informes)
    rasgos_inf = [_rasgos(_tokens(i.texto_anonimizado)) for i in informes]
    df: dict[str, int] = {}
    for r in rasgos_inf:
        for t in r:
            df[t] = df.get(t, 0) + 1
    idf_max = math.log(n + 1) + 1

    def idf(t: str) -> float:
        return math.log((n + 1) / (df.get(t, 0) + 0.5)) + 1 if t in df else idf_max

    rasgos_resp = _rasgos(_tokens(texto_respuesta))
    uni_resp = {t for t in rasgos_resp if " " not in t}
    bi_resp = rasgos_resp - uni_resp
    parrafos_resp = _parrafos(texto_respuesta)

    etiq_resp = etiquetas_en(texto_respuesta)
    resp_norm = normalizar(texto_respuesta)
    # cuántos informes usan cada sustituto (seudónimo o etiqueta)
    usos: dict[str, int] = {}
    sust_inf: list[tuple[set[str], set[str]]] = []
    for inf in informes:
        etiq, seud = set(), set()
        for s in inf.sustitutos:
            clave = _clave_etiqueta(s)
            if clave:
                etiq.add(clave)
            elif s.strip():
                seud.add(s.strip())
        sust_inf.append((etiq, seud))
        for s in etiq | {normalizar(x) for x in seud}:
            usos[s] = usos.get(s, 0) + 1

    candidatos: list[Candidato] = []
    for inf, rasgos, (etiq, seud) in zip(informes, rasgos_inf, sust_inf):
        # texto
        contencion = 0.65 * _contencion(uni_resp, rasgos, idf) + 0.35 * _contencion(bi_resp, rasgos, idf)
        parr_inf = _parrafos(inf.texto_anonimizado)
        if parrafos_resp and parr_inf:
            pesos = [len(p) for p in parrafos_resp]
            # token_sort_ratio da ~45 entre párrafos sin relación: se reescala desde ahí
            mejores = [max(0.0, (max(fuzz.token_sort_ratio(p, q) for q in parr_inf) / 100 - BASE_PARRAFOS)
                           / (1 - BASE_PARRAFOS)) for p in parrafos_resp]
            por_parrafos = sum(w * m for w, m in zip(pesos, mejores)) / sum(pesos)
        else:
            por_parrafos = contencion
        bruto = 0.65 * contencion + 0.35 * por_parrafos
        s_texto = 1 / (1 + math.exp(-(bruto - CENTRO_TEXTO) * PENDIENTE_TEXTO))

        # seudónimos: cada uno pesa 1/(informes que lo usan)
        hallados = [s for s in seud if _contiene(s, resp_norm)]
        evidencia = sum(1 / usos.get(normalizar(s), 1) for s in hallados)
        s_seud = 1 - 0.5 ** evidencia

        # etiquetas: que todas las de la respuesta estén en el informe, y su número
        comunes = etiq_resp & etiq
        if etiq_resp:
            precision = len(comunes) / len(etiq_resp)
            cobertura = len(comunes) / len(etiq) if etiq else 0.0
            rareza = sum(1 / usos.get(e, 1) for e in comunes) / len(comunes) if comunes else 0.0
            s_etiq = precision * (0.6 + 0.2 * cobertura + 0.2 * rareza)
        else:
            s_etiq = 0.0

        # las etiquetas pesan más cuantas más coinciden (el conjunto y su número)
        peso_etiq = 0.5 * min(1.0, len(comunes) / 8)
        parecido = 1 - (1 - s_texto) * (1 - 0.85 * s_seud) * (1 - peso_etiq * s_etiq)
        # si la respuesta trae etiquetas que el informe no tiene, es mala señal
        if etiq_resp and len(comunes) < len(etiq_resp):
            parecido *= 0.75 + 0.25 * (len(comunes) / len(etiq_resp))
        if nombre_respuesta:
            parecido += 0.05 * fuzz.token_set_ratio(normalizar(nombre_respuesta), normalizar(inf.nombre)) / 100
        parecido = max(0.0, min(1.0, parecido))

        total = len(etiq) if inf.modo == "etiquetas" or (etiq and not seud) else len(etiq) + len(seud)
        coinciden = len(comunes) if total == len(etiq) else len(comunes) + len(hallados)
        candidatos.append(Candidato(
            inf.informe_id, inf.nombre, inf.fecha, parecido, coinciden, total, codigo=inf.codigo,
            detalle={"texto": s_texto, "contencion": contencion, "parrafos": por_parrafos,
                     "seudonimos": s_seud, "etiquetas": s_etiq},
        ))

    candidatos.sort(key=lambda c: c.parecido, reverse=True)
    candidatos = [c for c in candidatos if c.parecido >= MINIMO_CANDIDATO][:MAX_CANDIDATOS]
    for i, c in enumerate(candidatos):
        if c.parecido >= MUY_PROBABLE:
            segundo = candidatos[1].parecido if len(candidatos) > 1 else 0.0
            c.confianza = "muy_probable" if i == 0 and c.parecido - segundo >= MARGEN_DESTACADO else "probable"
        elif c.parecido >= PROBABLE:
            c.confianza = "probable"
        else:
            c.confianza = "poco_probable"
        c.motivo = _motivo(c)
    return candidatos
