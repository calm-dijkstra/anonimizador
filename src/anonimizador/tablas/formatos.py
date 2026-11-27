"""Formatos de una celda: cifras, fechas, NIF/CIF/NIE, IBAN, teléfonos y códigos con patrón.

Todo es puro y sin estado: leer un valor, decir si encaja y volver a escribirlo con el mismo
formato. Lo usan el perfil (para decidir el tipo de cada columna) y las reglas (para cambiar
los valores sin cambiar su aspecto).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ..nucleo.detectar import RE_CORREO, RE_TEL, iban_valido, letra_dni

# ----------------------------------------------------------------------------------- utilidades


def miles(n: int) -> str:
    """12430 -> «12.430» (como se escriben las cantidades en la pantalla)."""
    return f"{n:,}".replace(",", ".")


def pct(f: float) -> str:
    """0.98 -> «98 %», 0.999 -> «99,9 %», 1 -> «100 %», 0.004 -> «0,4 %»."""
    if f >= 1:
        return "100 %"
    p = f * 100
    if p >= 99 or p < 1:
        txt = f"{min(p, 99.9):.1f}".replace(".", ",").removesuffix(",0")
    else:
        txt = str(int(round(p)))
    return f"{txt} %"


# ----------------------------------------------------------------------------------- cifras

MONEDAS = ("€", "$", "£", "EUR", "USD", "GBP")
_RE_NUM = re.compile(
    r"^(?P<pre>(?:€|\$|£|EUR|USD|GBP)\s?)?"
    r"(?P<neg>[-−])?"
    r"(?P<pre2>(?:€|\$|£)\s?)?"
    r"(?P<cuerpo>\d(?:[\d.,'   ]*\d)?)"
    r"(?P<suf>\s?(?:€|\$|£|EUR|USD|GBP|%))?"
    r"(?P<negsuf>-)?$"
)


@dataclass
class Cifra:
    cuerpo: str        # «1.234,56»
    pre: str           # «€ » o «»
    suf: str           # « €», « %» o «»
    negativa: str      # «», «-», «−», «()», «-suf»


def trocear_cifra(v: str) -> Cifra | None:
    """Separa símbolo, signo y cuerpo de una cifra escrita; None si no lo es."""
    s = v.strip()
    neg = ""
    if len(s) > 2 and s[0] == "(" and s[-1] == ")":
        s, neg = s[1:-1].strip(), "()"
    m = _RE_NUM.match(s)
    if not m:
        return None
    if m.group("neg"):
        if neg:
            return None
        neg = m.group("neg")
    if m.group("negsuf"):
        if neg:
            return None
        neg = "-suf"
    pre = (m.group("pre") or "") + (m.group("pre2") or "")
    if m.group("pre") and m.group("pre2"):
        return None
    return Cifra(m.group("cuerpo"), pre, m.group("suf") or "", neg)


@dataclass
class FormatoNum:
    dec: int = 2
    dp: str = "."        # separador decimal
    miles: str = ""      # separador de miles («» = no lleva)
    pre: str = ""
    suf: str = ""
    neg: str = "-"       # «-», «−» o «()»

    def a_dict(self) -> dict:
        return {"dec": self.dec, "dp": self.dp, "miles": self.miles, "pre": self.pre, "suf": self.suf, "neg": self.neg}

    @classmethod
    def de_dict(cls, d: dict | None) -> FormatoNum | None:
        if not d:
            return None
        return cls(int(d.get("dec", 2)), d.get("dp", "."), d.get("miles", ""), d.get("pre", ""), d.get("suf", ""),
                   d.get("neg", "-"))

    def texto(self, ejemplo: str | None = None) -> str:
        """«5.50 · 2 decimales · punto decimal»."""
        partes = [ejemplo or escribir_num(1234.56, self)]
        partes.append(f"{self.dec} decimales" if self.dec > 1 else "1 decimal" if self.dec == 1 else "sin decimales")
        if self.dec:
            partes.append("punto decimal" if self.dp == "." else "coma decimal")
        if self.miles:
            partes.append({".": "punto de miles", ",": "coma de miles"}.get(self.miles, "espacio de miles"))
        return " · ".join(partes)


FORMATO_TIPO = {
    "cifra": FormatoNum(2, ".", "", "", "", "-"),
    "importe": FormatoNum(2, ",", ".", "", " €", "-"),
    "porcentaje": FormatoNum(0, ",", "", "", " %", "-"),
}


def _seps(cuerpo: str) -> list[str]:
    return [c for c in cuerpo if not c.isdigit()]


def _voto_decimal(cuerpo: str) -> tuple[str | None, bool]:
    """(separador decimal que sugiere, seguro). None: sin decimales a la vista."""
    seps = _seps(cuerpo)
    if not seps:
        return None, False
    distintos = set(seps)
    if len(distintos) >= 2:
        return seps[-1] if seps[-1] in ".," else None, True
    s = seps[0]
    if s not in ".,":
        return None, True            # espacio o apóstrofo: miles
    if len(seps) >= 2:
        return ("," if s == "." else "."), True   # 1.234.567: el que se repite es de miles
    ent, _, frac = cuerpo.rpartition(s)
    if len(frac) != 3 or ent in ("0", "-0"):
        return s, True
    return s, False                  # «1.234»: dudoso


def inferir_formato_num(items: list[tuple[str, int]]) -> tuple[FormatoNum, float] | None:
    """Formato de una columna de cifras a partir de (valor, veces). Devuelve (formato, fracción que
    se lee como cifra) o None si casi nada es una cifra."""
    total = sum(n for _, n in items) or 1
    trozos = [(trocear_cifra(v), n) for v, n in items]
    validos = [(c, n) for c, n in trozos if c]
    peso = sum(n for _, n in validos)
    if not validos or peso / total < 0.5:
        return None
    votos: Counter = Counter()
    dudosos: Counter = Counter()
    for c, n in validos:
        s, seguro = _voto_decimal(c.cuerpo)
        if s is None:
            continue
        (votos if seguro else dudosos)[s] += n
    if votos:
        dp = votos.most_common(1)[0][0]
    elif dudosos:
        # sin pruebas: «1.234» se lee como miles y «1,234» como decimales (costumbre española)
        dp = ","
    else:
        dp = None
    miles_: Counter = Counter()
    decs: Counter = Counter()
    for c, n in validos:
        cuerpo = c.cuerpo
        seps = _seps(cuerpo)
        ent, frac = cuerpo, ""
        voto, seguro = _voto_decimal(cuerpo)
        if seguro and voto and voto != dp:
            continue          # escrito con la otra convención: no cuenta para el formato
        if dp and seps and seps[-1] == dp and seps.count(dp) == 1:
            e, _, f = cuerpo.rpartition(dp)
            if dp == "," or len(f) != 3 or votos:
                ent, frac = e, f
        elif dp and dp in seps:
            continue          # no se lee con este separador decimal («5,50» en una columna de punto)
        decs[len(frac)] += n
        grupos = re.split(r"[^\d]", ent)
        if len(grupos) > 1 and 1 <= len(grupos[0]) <= 3 and all(len(g) == 3 for g in grupos[1:]):
            for x in set(_seps(ent)):
                miles_[x] += n
    dec = decs.most_common(1)[0][0] if decs else 0
    if dp is None:
        dp = ","
    mil = miles_.most_common(1)[0][0] if miles_ else ""
    if mil == dp:
        mil = ""
    pres = Counter()
    sufs = Counter()
    negs = Counter()
    for c, n in validos:
        pres[c.pre] += n
        sufs[c.suf] += n
        if c.negativa:
            negs["()" if c.negativa == "()" else ("−" if c.negativa == "−" else "-")] += n
    f = FormatoNum(min(dec, 6), dp, mil, pres.most_common(1)[0][0], sufs.most_common(1)[0][0],
                   negs.most_common(1)[0][0] if negs else "-")
    return f, peso / total


def leer_num(v: str, f: FormatoNum, estricto: bool = False) -> float | None:
    """Lee una cifra con el formato de su columna. Sin `estricto`, también entiende la otra
    convención («5,50» en una columna de punto decimal) si no hay duda."""
    c = trocear_cifra(v)
    if not c:
        return None
    if estricto and (c.pre.strip() != f.pre.strip() or c.suf.strip() != f.suf.strip()):
        return None
    x = _cuerpo_a_float(c.cuerpo, f.dp, f.miles)
    if x is None and not estricto:
        otro = "," if f.dp == "." else "."
        x = _cuerpo_a_float(c.cuerpo, otro, "" if f.miles == otro else f.miles)
        if x is None:
            x = _cuerpo_a_float(c.cuerpo, otro, f.dp)
    if x is None:
        return None
    return -x if c.negativa else x


def _cuerpo_a_float(cuerpo: str, dp: str, mil: str) -> float | None:
    s = cuerpo
    for esp in (" ", " ", " ", "'"):
        if esp != dp:
            s = s.replace(esp, "")
    if mil and mil != dp:
        partes = s.split(dp)
        if len(partes) > 2:
            return None
        ent = partes[0]
        if mil in ent:
            grupos = ent.split(mil)
            if not grupos[0] or len(grupos[0]) > 3 or any(len(g) != 3 for g in grupos[1:]):
                return None
            ent = "".join(grupos)
        s = ent + ("." + partes[1] if len(partes) == 2 else "")
    else:
        if s.count(dp) > 1:
            return None
        s = s.replace(dp, ".")
    if not re.fullmatch(r"\d+(?:\.\d+)?", s):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def escribir_num(x: float, f: FormatoNum) -> str:
    r = round(x, f.dec)
    neg = r < 0 and abs(r) >= 10 ** -(f.dec + 1)
    cuerpo = f"{abs(r):.{f.dec}f}"
    ent, _, frac = cuerpo.partition(".")
    if f.miles:
        g = []
        while len(ent) > 3:
            g.insert(0, ent[-3:])
            ent = ent[:-3]
        g.insert(0, ent)
        ent = f.miles.join(g)
    txt = f.pre + ent + (f.dp + frac if f.dec else "") + f.suf
    if not neg:
        return txt
    if f.neg == "()":
        return f"({txt})"
    return f.neg + txt


# ----------------------------------------------------------------------------------- fechas

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
_MES_IDX = {m: i + 1 for i, m in enumerate(MESES)} | {"setiembre": 9}
_ABR = {m[:3]: i + 1 for i, m in enumerate(MESES)}
EXCEL_0 = datetime(1899, 12, 30)

_RE_DMY = re.compile(r"^(\d{1,2})([/.\-])(\d{1,2})\2(\d{4}|\d{2})"
                     r"(?:([ T])(\d{1,2}):(\d{2})(?::(\d{2}))?)?$")
_RE_YMD = re.compile(r"^(\d{4})([/.\-])(\d{1,2})\2(\d{1,2})"
                     r"(?:([ T])(\d{1,2}):(\d{2})(?::(\d{2})(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?$")
_RE_TEXTO = re.compile(r"^(\d{1,2})\s+de\s+([a-záéíóú]+)\s+(de|del)\s+(\d{4})$", re.I)
_RE_ABR = re.compile(r"^(\d{1,2})([- ])([a-z]{3})[a-z]*\.?\2(\d{4}|\d{2})$", re.I)
_RE_EXCEL = re.compile(r"^(\d{5})(?:\.\d+)?$")


@dataclass(frozen=True)
class FormatoFecha:
    clase: str               # dmy | mdy | ymd | texto | abr | excel
    sep: str = "/"
    ancho_d: int = 2
    ancho_m: int = 2
    ancho_y: int = 4
    hora: str = ""           # «» o separador de la hora (« » o «T»)
    segundos: bool = False
    resto: str = ""          # fracción de segundo y zona, tal cual
    mayus: bool = False      # «Febrero» con mayúscula (fechas con el mes en letra)
    conector: str = "de"     # «de» o «del» antes del año

    def a_dict(self) -> dict:
        return {"clase": self.clase, "sep": self.sep, "ancho_d": self.ancho_d, "ancho_m": self.ancho_m,
                "ancho_y": self.ancho_y}

    def texto(self) -> str:
        d = "dd" if self.ancho_d == 2 else "d"
        m = "mm" if self.ancho_m == 2 else "m"
        y = "aaaa" if self.ancho_y == 4 else "aa"
        base = {
            "dmy": f"{d}{self.sep}{m}{self.sep}{y}", "mdy": f"{m}{self.sep}{d}{self.sep}{y}",
            "ymd": f"{y}{self.sep}{m}{self.sep}{d}", "texto": "d de mes de aaaa", "abr": f"dd{self.sep}mes{self.sep}{y}",
            "excel": "número de Excel",
        }[self.clase]
        return base + (" hh:mm" + (":ss" if self.segundos else "") if self.hora else "")


def leer_fecha(v: str, orden: str = "dmy", excel: bool = False) -> tuple[datetime, FormatoFecha] | None:
    s = v.strip()
    m = _RE_DMY.match(s)
    if m:
        a, b = int(m.group(1)), int(m.group(3))
        d, mes = (a, b) if orden != "mdy" else (b, a)
        y = int(m.group(4))
        if len(m.group(4)) == 2:
            y += 2000 if y < 50 else 1900
        hh = mm = ss = 0
        if m.group(5):
            hh, mm, ss = int(m.group(6)), int(m.group(7)), int(m.group(8) or 0)
        try:
            dt = datetime(y, mes, d, hh, mm, ss)
        except ValueError:
            return None
        clase = "mdy" if orden == "mdy" else "dmy"
        anchos = (len(m.group(1)), len(m.group(3))) if clase == "dmy" else (len(m.group(3)), len(m.group(1)))
        return dt, FormatoFecha(clase, m.group(2), anchos[0], anchos[1], len(m.group(4)), m.group(5) or "",
                                bool(m.group(8)))
    m = _RE_YMD.match(s)
    if m:
        hh = mm = ss = 0
        if m.group(5):
            hh, mm, ss = int(m.group(6)), int(m.group(7)), int(m.group(8) or 0)
        try:
            dt = datetime(int(m.group(1)), int(m.group(3)), int(m.group(4)), hh, mm, ss)
        except ValueError:
            return None
        return dt, FormatoFecha("ymd", m.group(2), len(m.group(4)), len(m.group(3)), 4, m.group(5) or "",
                                bool(m.group(8)), (m.group(9) or "") + (m.group(10) or ""))
    m = _RE_TEXTO.match(s)
    if m:
        mes = _MES_IDX.get(m.group(2).lower())
        if not mes:
            return None
        try:
            dt = datetime(int(m.group(4)), mes, int(m.group(1)))
        except ValueError:
            return None
        return dt, FormatoFecha("texto", " ", 1, 0, 4, mayus=m.group(2)[:1].isupper(), conector=m.group(3).lower())
    m = _RE_ABR.match(s)
    if m:
        mes = _ABR.get(m.group(3).lower())
        if not mes:
            return None
        y = int(m.group(4))
        if len(m.group(4)) == 2:
            y += 2000 if y < 50 else 1900
        try:
            dt = datetime(y, mes, int(m.group(1)))
        except ValueError:
            return None
        return dt, FormatoFecha("abr", m.group(2), len(m.group(1)), 3, len(m.group(4)), mayus=m.group(3)[:1].isupper())
    if excel:
        m = _RE_EXCEL.match(s)
        if m and 20000 <= int(m.group(1)) <= 80000:
            return EXCEL_0 + timedelta(days=int(m.group(1))), FormatoFecha("excel")
    return None


def es_serial_excel(v: str) -> bool:
    m = _RE_EXCEL.match(v.strip())
    return bool(m) and 20000 <= int(m.group(1)) <= 80000


def escribir_fecha(dt: datetime, f: FormatoFecha, que: str = "fecha") -> str:
    """`que`: «fecha» (completa), «mes» (mes y año) o «anio» (solo año)."""
    y = f"{dt.year:04d}" if f.ancho_y == 4 else f"{dt.year % 100:02d}"
    if que == "anio":
        return f"{dt.year:04d}"
    d = f"{dt.day:0{f.ancho_d}d}"
    mm = f"{dt.month:0{f.ancho_m}d}" if f.ancho_m in (1, 2) else f"{dt.month:02d}"
    if f.clase == "texto":
        mes = MESES[dt.month - 1]
        mes = mes.capitalize() if f.mayus else mes
        return f"{mes} de {dt.year}" if que == "mes" else f"{dt.day} de {mes} {f.conector} {dt.year}"
    if f.clase == "abr":
        mes = MESES[dt.month - 1][:3]
        mes = mes.capitalize() if f.mayus else mes
        return f"{mes}{f.sep}{y}" if que == "mes" else f"{d}{f.sep}{mes}{f.sep}{y}"
    if f.clase == "excel":
        if que == "mes":
            return f"{dt.month:02d}/{dt.year}"
        return str((dt - EXCEL_0).days)
    s = f.sep
    if que == "mes":
        return f"{y}{s}{mm}" if f.clase == "ymd" else f"{mm}{s}{y}"
    base = {"dmy": f"{d}{s}{mm}{s}{y}", "mdy": f"{mm}{s}{d}{s}{y}", "ymd": f"{y}{s}{mm}{s}{d}"}[f.clase]
    if f.hora:
        base += f"{f.hora}{dt.hour:02d}:{dt.minute:02d}" + (f":{dt.second:02d}" if f.segundos else "") + f.resto
    return base


def orden_fechas(valores: list[str]) -> str:
    """dd/mm o mm/dd: si alguna primera parte pasa de 12, es día; si la segunda, es mes/día."""
    primero = segundo = False
    for v in valores:
        m = _RE_DMY.match(v.strip())
        if m:
            primero |= int(m.group(1)) > 12
            segundo |= int(m.group(3)) > 12
    return "mdy" if segundo and not primero else "dmy"


# ----------------------------------------------------------------------------------- NIF, CIF, NIE

LETRAS_CIF = "ABCDEFGHJNPQRSUVW"
CONTROL_CIF = "JABCDEFGHI"


def control_cif(siete: str) -> int:
    a = sum(int(siete[i]) for i in (1, 3, 5))
    b = 0
    for i in (0, 2, 4, 6):
        x = int(siete[i]) * 2
        b += x // 10 + x % 10
    return (10 - (a + b) % 10) % 10


def normalizar_id(v: str) -> str:
    return re.sub(r"[\s.\-/]", "", v).upper()


def clase_nif(v: str) -> tuple[str | None, str]:
    """(«nif»|«nie»|«cif»|None, estado): estado «ok», «control» (control mal), «falta» (le falta
    el control), «no» (no tiene forma de NIF)."""
    t = normalizar_id(v)
    if re.fullmatch(r"\d{8}[A-Z]", t):
        return "nif", "ok" if letra_dni(int(t[:8])) == t[8] else "control"
    if re.fullmatch(r"[XYZ]\d{7}[A-Z]", t):
        return "nie", "ok" if letra_dni(int(str("XYZ".index(t[0])) + t[1:8])) == t[8] else "control"
    if re.fullmatch(rf"[{LETRAS_CIF}]\d{{7}}[0-9A-J]", t):
        c = control_cif(t[1:8])
        letra, ultimo = t[0], t[8]
        ok_num, ok_letra = ultimo == str(c), ultimo == CONTROL_CIF[c]
        if letra in "ABEH":
            ok = ok_num
        elif letra in "KPQSNW":
            ok = ok_letra
        else:
            ok = ok_num or ok_letra
        return "cif", "ok" if ok else "control"
    if re.fullmatch(rf"[{LETRAS_CIF}]\d{{7}}", t) or re.fullmatch(r"\d{8}", t) or re.fullmatch(r"[XYZ]\d{7}", t):
        return ("cif" if t[0].isalpha() and t[0] not in "XYZ" else "nie" if t[0] in "XYZ" else "nif"), "falta"
    return None, "no"


def nif_valido(v: str) -> bool:
    return clase_nif(v)[1] == "ok"


def rehacer_con_forma(original: str, nuevo_alnum: str) -> str:
    """Pone los caracteres de `nuevo_alnum` en las posiciones alfanuméricas de `original` (conserva
    guiones, puntos y espacios)."""
    it = iter(nuevo_alnum)
    out = []
    for c in original:
        out.append(next(it, c) if c.isalnum() else c)
    return "".join(out)


def nif_inventado(v: str, digitos: str) -> str | None:
    """Un NIF/NIE/CIF válido de la misma clase y letra inicial, con las cifras dadas (8 o más)."""
    clase, estado = clase_nif(v)
    if clase is None or estado == "falta":
        return None
    t = normalizar_id(v)
    if clase == "nif":
        num = digitos[:8]
        nuevo = num + letra_dni(int(num))
    elif clase == "nie":
        num = digitos[:7]
        nuevo = t[0] + num + letra_dni(int(str("XYZ".index(t[0])) + num))
    else:
        num = digitos[:7]
        c = control_cif(num)
        con_letra = t[0] in "KPQSNW" or (t[0] not in "ABEH" and t[8].isalpha())
        nuevo = t[0] + num + (CONTROL_CIF[c] if con_letra else str(c))
    return rehacer_con_forma(v.strip(), nuevo)


# ----------------------------------------------------------------------------------- IBAN, correo, teléfono

def es_iban(v: str) -> bool:
    return iban_valido(v)


def iban_inventado(v: str, digitos: str) -> str:
    alnum = [c for c in v if c.isalnum()]
    pais = "".join(alnum[:2]).upper()
    bban = (digitos * 4)[: len(alnum) - 4]
    num = "".join(str(int(c, 36)) for c in bban + pais + "00")
    cd = f"{98 - int(num) % 97:02d}"
    return rehacer_con_forma(v.strip(), pais + cd + bban)


_RE_CORREO_ENTERO = re.compile(r"^" + RE_CORREO.pattern + r"$")


def es_correo(v: str) -> bool:
    return bool(_RE_CORREO_ENTERO.match(v.strip()))


_RE_TEL_INT = re.compile(r"^\+?\(?\d{1,4}\)?(?:[ .\-]?\d{2,4}){2,5}$")


def es_telefono(v: str) -> bool:
    s = v.strip()
    m = RE_TEL.fullmatch(s)
    if m:
        return True
    return bool(_RE_TEL_INT.match(s)) and s.startswith(("+", "00")) and 9 <= len(re.sub(r"\D", "", s)) <= 15


# ----------------------------------------------------------------------------------- códigos con patrón

_RE_TROZO = re.compile(r"(?P<L>[A-ZÑ]+)|(?P<l>[a-zñ]+)|(?P<D>\d+)|(?P<S>.)", re.S)


def trozos(v: str) -> list[tuple[str, str]]:
    """«PR-4417» -> [('L','PR'), ('S','-'), ('D','4417')]."""
    return [(m.lastgroup, m.group()) for m in _RE_TROZO.finditer(v)]


def forma_de(tz: list[tuple[str, str]]) -> tuple:
    return tuple(k if k != "S" else "S" + t for k, t in tz)


@dataclass
class Pieza:
    clase: str               # L (mayúsculas), l (minúsculas), D (cifras), S (separador)
    d: str                   # cómo se enseña: «PR», «####», «-»
    re: str                  # su trozo de expresión regular
    fija: bool               # se queda tal cual
    sep: bool = False
    opcional: bool = False
    distintos: int = 0

    def a_dict(self) -> dict:
        return {"d": self.d, "re": self.re, "fija": self.fija, "sep": self.sep, "opcional": self.opcional,
                "distintos": self.distintos}


@dataclass
class Patron:
    piezas: list[Pieza]
    encaje: float            # fracción de filas que encajan
    _re: re.Pattern | None = field(default=None, repr=False)

    @property
    def texto(self) -> str:
        base = "".join(p.d for p in self.piezas if not p.opcional)
        opc = "".join(p.d for p in self.piezas if p.opcional)
        return base + (f"[{opc}]" if opc else "")

    def regex(self) -> re.Pattern:
        if self._re is None:
            base = "".join(f"({p.re})" for p in self.piezas if not p.opcional)
            opc = "".join(f"({p.re})" for p in self.piezas if p.opcional)
            self._re = re.compile("^" + base + (f"(?:{opc})?" if opc else "") + "$")
        return self._re

    def encaja(self, v: str) -> bool:
        return bool(self.regex().match(v))

    def a_dict(self) -> dict:
        return {"texto": self.texto, "encaje": round(self.encaje, 4), "piezas": [p.a_dict() for p in self.piezas]}

    @classmethod
    def de_dict(cls, d: dict | None) -> Patron | None:
        if not d:
            return None
        ps = [Pieza(x.get("clase", ""), x["d"], x["re"], bool(x["fija"]), bool(x.get("sep")), bool(x.get("opcional")),
                    int(x.get("distintos", 0))) for x in d["piezas"]]
        return cls(ps, float(d.get("encaje", 0)))


def _pieza(clase: str, valores: Counter, distintos_col: int, opcional: bool) -> Pieza:
    if clase.startswith("S"):
        c = clase[1:]
        return Pieza("S", c, re.escape(c), True, sep=True, opcional=opcional, distintos=1)
    largos = {len(v) for v in valores}
    lo, hi = min(largos), max(largos)
    rango = f"{{{lo}}}" if lo == hi else f"{{{lo},{hi}}}"
    clase_re = {"L": "[A-ZÑ]", "l": "[a-zñ]", "D": r"\d"}[clase]
    n = len(valores)
    # Fija: un solo valor, o muy pocos para una columna con muchos (decimales .00/.01, sufijos -C1/-C2)
    fija = n == 1 or (distintos_col >= 10 and n <= 3 and n <= 0.1 * distintos_col)
    if n == 1:
        d = next(iter(valores))
    else:
        simbolo = {"L": "A", "l": "a", "D": "#"}[clase]
        d = simbolo * lo if lo == hi else simbolo * lo + "…"
    return Pieza(clase, d, clase_re + rango, fija, opcional=opcional, distintos=n)


def inferir_patron(items: list[tuple[str, int]]) -> Patron | None:
    """Patrón de un código («PR-####», «CC#####.##») a partir de (valor, veces). None si no hay uno
    claro, si parece texto (espacios, palabras en minúscula) o si no tiene nada que cambie."""
    total = sum(n for _, n in items)
    if not total:
        return None
    por_forma: dict[tuple, list[tuple[list, int]]] = {}
    pesos: Counter = Counter()
    for v, n in items:
        tz = trozos(v)
        f = forma_de(tz)
        pesos[f] += n
        lst = por_forma.setdefault(f, [])
        if len(lst) < 50000:
            lst.append((tz, n))
    comunes = pesos.most_common(3)
    base, w = comunes[0]
    cola: tuple = ()
    for otra, w2 in comunes[1:]:
        if w2 / total < 0.03:
            continue
        if otra[: len(base)] == base and len(otra) > len(base):
            cola = otra[len(base):]
            w += w2
            break
        if base[: len(otra)] == otra and len(base) > len(otra):
            cola = base[len(otra):]
            base = otra
            w += w2
            break
    if w / total < 0.5:
        return None
    forma = base + cola
    if any(k == "S " or k == "l" for k in forma) or len(forma) > 12:
        return None
    if not any(k in ("L", "D") for k in base):
        return None
    grupos = [tz_n for f in ([base, base + cola] if cola else [base]) for tz_n in por_forma.get(f, [])]
    # Largo de cada pieza: si uno manda (≥ 95 % de las filas), solo vale ese («PED-25-0123» no
    # ensancha «PED-2025-######»: no encaja)
    largos: list[Counter] = [Counter() for _ in forma]
    for tz, n in grupos:
        for i, (_, t) in enumerate(tz):
            largos[i][len(t)] += n
    fijo_largo: list[int | None] = []
    for c in largos:
        top = c.most_common(1)
        fijo_largo.append(top[0][0] if top and top[0][1] >= 0.95 * sum(c.values()) else None)
    valores_pos: list[Counter] = [Counter() for _ in forma]
    for tz, n in grupos:
        if any(fijo_largo[i] is not None and len(t) != fijo_largo[i] for i, (_, t) in enumerate(tz)):
            continue
        for i, (_, t) in enumerate(tz):
            valores_pos[i][t] += n
    if not any(valores_pos[0].values()):
        return None
    distintos_col = len(items)
    piezas = [_pieza(k, valores_pos[i], distintos_col, i >= len(base)) for i, k in enumerate(forma)]
    if all(p.fija for p in piezas):
        return None
    pat = Patron(piezas, 0.0)
    rx = pat.regex()
    pat.encaje = sum(n for v, n in items if rx.match(v)) / total
    return pat


def es_uuid(v: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", v.strip()))


# ----------------------------------------------------------------------------------- código + descripción

RE_OPDESC = re.compile(
    r"^(?P<cod>[A-Z0-9]*\d[A-Z0-9]*(?:[.\-/][A-Z0-9]*\d[A-Z0-9]*)*)(?P<sep>\s*[-–:]\s*)(?P<desc>[^\W\d_].*)$"
)


def partir_opdesc(v: str) -> tuple[str, str, str] | None:
    m = RE_OPDESC.match(v.strip())
    if not m:
        return None
    return m.group("cod"), m.group("sep"), m.group("desc")


def es_cp_texto(v: str) -> bool:
    """Código postal español (01000–52999)."""
    return bool(re.fullmatch(r"(?:0[1-9]|[1-4]\d|5[0-2])\d{3}", v.strip()))
