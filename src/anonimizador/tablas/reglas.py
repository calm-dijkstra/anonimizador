"""Reglas de cada columna: cómo se cambia cada valor.

Todo es determinista dentro de una pasada (la semilla de la tabla): el mismo valor da siempre el
mismo sustituto, también entre columnas («Marta Gil» en «Responsable» y dentro de un comentario
pasa al mismo nombre inventado) y entre columnas que van juntas (el CIF inventado de un
proveedor es siempre el mismo). Las etiquetas se numeran por orden de aparición, fila a fila y de
izquierda a derecha, así que la vista previa de las primeras filas y el archivo entero coinciden.
"""

from __future__ import annotations

import hashlib
import math
import random
import re
import unicodedata
from collections import defaultdict
from datetime import timedelta
from typing import Callable

from ..nucleo.nombres import plegar
from ..nucleo.sustituir import _Generador
from . import formatos as fm
from .catalogo import NUMERICOS, TIPOS, info_tipo, nombre_propio, prefijo_propio, reglas_validas
from .detectores import Detector, detector_reglas, tipo_tabla
from .expresion import ErrorExpresion
from .expresion import analizar as analizar_expresion
from .perfil import RE_SUFIJO_ORG

Parte = tuple[str, "str | None", "str | None"]    # (real, sustituto o None si no cambia, tipo para el color)

GRIEGAS = ["Alfa", "Beta", "Gamma", "Delta", "Épsilon", "Zeta", "Eta", "Theta", "Iota", "Kappa", "Lambda", "Mu", "Nu",
           "Xi", "Ómicron", "Pi", "Rho", "Sigma", "Tau", "Ípsilon", "Fi", "Ji", "Psi", "Omega"]
DOMINIOS_GENERICOS = {"gmail.com", "hotmail.com", "hotmail.es", "outlook.com", "outlook.es", "yahoo.com", "yahoo.es",
                      "icloud.com", "live.com", "msn.com", "protonmail.com", "telefonica.net", "gmx.es", "gmx.com"}
FX_DEFECTO = "x * k + 12"


def _ascii(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def slug(s: str, sep: str) -> str:
    return re.sub(r"[^a-z0-9]+", sep, _ascii(s).lower()).strip(sep)


def forma(txt: str, rng: random.Random, desde: int = 0) -> str:
    """Cifras por cifras y mayúsculas por mayúsculas (desde la posición alfanumérica `desde`)."""
    out, i = [], 0
    for ch in txt:
        if "0" <= ch <= "9":
            out.append(ch if i < desde else str(rng.randrange(10)))
            i += 1
        elif "A" <= ch <= "Z":
            out.append(ch if i < desde else chr(65 + rng.randrange(26)))
            i += 1
        else:
            out.append(ch)
    return "".join(out)


def _h(*partes) -> int:
    return int.from_bytes(hashlib.blake2b("|".join(map(str, partes)).encode("utf-8"), digest_size=8).digest(), "big")


class Registro:
    """Lo que se reparte en una pasada: números de etiqueta, sustitutos únicos y nombres inventados."""

    def __init__(self, semilla: str, codigo: str | None = None):
        self.semilla = semilla
        self.prefijo = f"{codigo}-" if codigo else ""
        self.numeros: dict[str, dict] = defaultdict(dict)
        self.unicos: dict[str, dict] = defaultdict(dict)
        self.usados: dict[str, set] = defaultdict(set)
        self.gen = _Generador(random.Random(f"{semilla}|personas"), set(), set())
        self.gen_dir = _Generador(random.Random(f"{semilla}|direcciones"), set(), set())

    def num(self, espacio: str, clave) -> int:
        d = self.numeros[espacio]
        n = d.get(clave)
        if n is None:
            n = d[clave] = len(d) + 1
        return n

    def etiqueta(self, pref: str, espacio: str, clave) -> str:
        return f"[{self.prefijo}{pref}_{self.num(espacio, clave)}]"

    def tapada(self, pref: str) -> str:
        return f"[{self.prefijo}{pref}]"

    def rng(self, *partes) -> random.Random:
        return random.Random(_h(self.semilla, *partes))

    def unico(self, espacio: str, clave, original: str, fabricar: Callable[[random.Random], str | None]) -> str | None:
        d = self.unicos[espacio]
        if clave in d:
            return d[clave]
        usados = self.usados[espacio]
        s = None
        for intento in range(80):
            s = fabricar(self.rng(espacio, clave, intento))
            if s is None or (s != original and s not in usados):
                break
        d[clave] = s
        if s is not None:
            usados.add(s)
        return s

    # -- personas y empresas
    def persona(self, valor: str) -> str | None:
        clave = re.sub(r"\s+", " ", plegar(valor)).strip()
        d = self.unicos["persona"]
        if clave not in d:
            try:
                s = self.gen.persona(valor.title() if valor.isupper() else valor)
            except Exception:  # noqa: BLE001 — nombre raro: que lo tape una etiqueta
                s = ""
            d[clave] = (s.upper() if valor.isupper() else s) or None
        return d[clave]

    def clave_org(self, valor: str) -> str:
        m = RE_SUFIJO_ORG.search(valor)
        base = valor[: m.start()] if m and m.start() > 0 else valor
        return re.sub(r"\s+", " ", plegar(base)).strip(" ,")

    def org(self, valor: str) -> str:
        m = RE_SUFIJO_ORG.search(valor)
        sufijo = valor[m.start():] if m and m.start() > 0 else ""
        n = self.num("org-inv", self.clave_org(valor))
        base = f"Empresa {GRIEGAS[(n - 1) % len(GRIEGAS)]}" + (f" {(n - 1) // len(GRIEGAS) + 1}" if n > len(GRIEGAS) else "")
        return (base.upper() if valor.isupper() else base) + sufijo

    def dominio(self, dominio: str) -> str:
        n = self.num("org-inv", "dom:" + dominio.lower())
        base = f"Empresa {GRIEGAS[(n - 1) % len(GRIEGAS)]}" + (f" {(n - 1) // len(GRIEGAS) + 1}" if n > len(GRIEGAS) else "")
        return slug(base, "-") + ".es"

    def telefono(self, valor: str) -> str:
        digitos = re.sub(r"\D", "", valor)
        prefijo = len(digitos) - 9 if len(digitos) > 9 else 0
        return self.unico("telefono", digitos, valor, lambda r: forma(valor, r, desde=prefijo + 1)) or valor

    def nif(self, valor: str, clave=None) -> str | None:
        return self.unico("nif", clave if clave is not None else fm.normalizar_id(valor), valor,
                          lambda r: fm.nif_inventado(valor, "".join(str(r.randrange(10)) for _ in range(8))))

    def iban(self, valor: str, clave=None) -> str | None:
        return self.unico("iban", clave if clave is not None else re.sub(r"\W", "", valor).upper(), valor,
                          lambda r: fm.iban_inventado(valor, "".join(str(r.randrange(10)) for _ in range(34))))


# ----------------------------------------------------------------------------------- regla de una columna

def _parte(r: str, s: str | None, t: str | None) -> Parte:
    return (r, None if s is None or s == r else s, t)


class Columna:
    def __init__(self, motor: "Motor", i: int, info: dict, regla: dict):
        self.m, self.i, self.info = motor, i, info
        self.tipo = regla.get("tipo") or info["tipo"]
        detectado = self.tipo == info["tipo"]
        self.regla = regla.get("regla") or ("var" if self.tipo == "opdesc" else "tal")
        self.regla2 = regla.get("regla2") or ("etq" if self.tipo == "opdesc" else None)
        self.mano = {str(k): str(v) for k, v in (regla.get("mano") or {}).items()} if self.regla == "mano" else {}
        # prefijo de las etiquetas: el de la cabecera («Project code» -> PROYECTO) aunque se cambie
        # el tipo a mano; sin cabecera que lo diga, el del tipo
        # tipo propio («Proyecto»): el prefijo sale siempre de su nombre (PROYECTO)
        self.nombre_propio = nombre_propio(self.tipo)
        if self.nombre_propio:
            self.pref = prefijo_propio(self.nombre_propio)
        else:
            self.pref = regla.get("prefijo") or ("PERSONA" if self.tipo == "persona" else None) or \
                (info.get("prefijo") if detectado else info.get("prefijo_cabecera")) or \
                (info_tipo(self.tipo) or {}).get("prefijo", "VALOR")
        self.pref_cod = info.get("prefijo_codigo") or "CODIGO"
        # espacio de numeración; las columnas del mismo tipo propio lo comparten (mismo valor, misma etiqueta)
        self.esp = "persona" if self.tipo == "persona" else "org" if self.tipo == "org" else \
            f"propio:{self.pref}" if self.nombre_propio else f"C{i}"
        self.lider: int | None = None
        self.cache: dict = {}
        # patrón (con las piezas fijas que haya elegido el usuario)
        pat = info.get("patron") or info.get("patron_alternativo")
        if self.tipo == "opdesc":
            pat = info.get("patron_codigo")
        self.patron = fm.Patron.de_dict(pat)
        if self.patron and regla.get("piezas") is not None:
            fijas = list(regla["piezas"])
            for p, f in zip(self.patron.piezas, fijas):
                if not p.sep:
                    p.fija = bool(f)
        # cifras
        self.formato = fm.FormatoNum.de_dict(info.get("formato") or info.get("formato_alternativo")) \
            or fm.FORMATO_TIPO.get(self.tipo) or fm.FORMATO_TIPO["cifra"]
        self.fx = None
        if self.regla == "funcion":
            self.fx = analizar_expresion(regla.get("funcion") or FX_DEFECTO)
        self.k = 0.6 + (_h(motor.semilla, "k", i) % 1400) / 1000
        al = regla.get("aleatorio") or {}
        lo = info.get("min") if info.get("min") is not None else 0.0
        hi = info.get("max") if info.get("max") is not None else 1.0
        self.al_min = float(al["min"]) if al.get("min") is not None else float(lo)
        self.al_max = float(al["max"]) if al.get("max") is not None else float(hi)
        self.al_fijo = bool(al.get("fijo", True))
        # fechas
        fe = info.get("fecha") or {}
        self.orden = fe.get("orden", "dmy")
        ff = fe.get("formato") or {}
        self.fmt_fecha = fm.FormatoFecha(ff.get("clase", "dmy"), ff.get("sep", "/"), ff.get("ancho_d", 2),
                                         ff.get("ancho_m", 2), ff.get("ancho_y", 4))
        self.cambia = self.regla != "tal" or (self.tipo == "opdesc" and self.regla2 not in (None, "tal"))
        self.por_fila = self.regla == "aleatorio" and not self.al_fijo
        self.con_contexto = False   # lo pone el motor: el sustituto depende de otras celdas de la fila

    # -- claves
    def clave_lider(self, fila: list[str]):
        L = self.lider
        if L is None or L >= len(fila):
            return None
        v = fila[L].strip()
        if not v or v in self.m.respetar:
            return None
        return self.m.cols[L].esp, self.m.cols[L].clave(v), v

    def clave(self, v: str):
        if self.tipo == "persona":
            return re.sub(r"\s+", " ", plegar(v)).strip()
        if self.tipo == "org":
            return self.m.reg.clave_org(v)
        return v

    def etiqueta(self, s: str, fila: list[str]) -> str:
        cl = self.clave_lider(fila)
        if cl:
            return self.m.reg.etiqueta(self.pref, cl[0], cl[1])
        return self.m.reg.etiqueta(self.pref, self.esp, self.clave(s))

    # -- entrada
    def aplicar(self, v: str, fila: list[str], n: int) -> str:
        if self.por_fila:
            return _unir(self.partes(v, fila, n))
        k = (v, *self.m.contexto(self, fila)) if self.con_contexto else v
        r = self.cache.get(k)
        if r is None:
            r = self.cache[k] = _unir(self.partes(v, fila, n))
        return r

    def partes(self, v: str, fila: list[str], n: int = 0) -> list[Parte]:
        s = v.strip()
        if not s or s in self.m.respetar:
            return [(v, None, None)]
        if self.regla == "mano":
            nuevo = self.mano.get(s) or self.mano.get(v)
            return [_parte(v, nuevo or None, self.tipo)]
        if s != v:
            ini = v[: len(v) - len(v.lstrip())]
            fin = v[len(v.rstrip()):]
            return [p for p in [(ini, None, None), *self._partes(s, fila, n), (fin, None, None)] if p[0] or p[1]]
        return self._partes(s, fila, n)

    def _partes(self, s: str, fila: list[str], n: int) -> list[Parte]:
        t, R, reg = self.tipo, self.regla, self.m.reg
        entero = lambda: [(s, self.etiqueta(s, fila), t)]  # noqa: E731
        uno = lambda x: [_parte(s, x, t)] if x is not None else entero()  # noqa: E731
        if t == "opdesc":
            return self._opdesc(s, fila)
        if R == "tal":
            return [(s, None, None)]
        if t in NUMERICOS:
            return [_parte(s, self._numero(s, n), t)]
        if R in ("ent", "etq") and t != "persona":
            return entero()
        if t == "patron":
            return uno(self._variable(s))
        if t == "ident":
            m = re.match(r"^(.*?)(\d+)$", s)
            if not m:
                return entero()
            num = reg.num(f"R{self.i}", s)
            return uno(m.group(1) + str(num).zfill(len(m.group(2))))
        if t == "persona":
            if R == "ini":
                return uno(iniciales(s))
            if R == "inv":
                return uno(reg.persona(s))
            return [(s, reg.etiqueta("PERSONA", "persona", self.clave(s)), t)]
        if t == "org":
            return uno(reg.org(s))
        if self.nombre_propio:
            return uno(self._inventado(s, fila)) if R == "inv" else [(s, None, None)]
        if t == "nif":
            if not fm.nif_valido(s):
                return entero()
            cl = self.clave_lider(fila)
            return uno(reg.nif(s, ("L", cl[0], cl[1]) if cl else None))
        if t == "iban":
            if not fm.es_iban(s):
                return entero()
            cl = self.clave_lider(fila)
            return uno(reg.iban(s, ("L", cl[0], cl[1]) if cl else None))
        if t == "correo":
            return uno(self._correo(s, fila))
        if t == "telefono":
            return uno(reg.telefono(s))
        if t == "direccion":
            return uno(self._direccion(s))
        if t == "fecha":
            return uno(self._fecha(s))
        if t in ("mixto", "libre") and R == "buscar":
            return self.m.buscar(s, self, fila)
        return [(s, None, None)]

    # -- piezas de cada tipo
    def _variable(self, s: str, patron: fm.Patron | None = None, esp: str | None = None) -> str | None:
        pat = patron if patron is not None else self.patron
        esp = esp or f"P{self.i}"
        reg = self.m.reg
        if pat is None:
            return reg.unico(f"{esp}:todo", s, s, lambda r: forma(s, r))
        m = pat.regex().match(s)
        if not m:
            return None
        out = []
        for k, p in enumerate(pat.piezas):
            trozo = m.group(k + 1) or ""
            if p.fija or p.sep or not trozo:
                out.append(trozo)
            else:
                out.append(reg.unico(f"{esp}:{k}", trozo, trozo, lambda r, x=trozo: forma(x, r)) or trozo)
        return "".join(out)

    def _opdesc(self, s: str, fila: list[str]) -> list[Parte]:
        reg, t = self.m.reg, self.tipo
        trozos = fm.partir_opdesc(s)

        def desc(d: str) -> list[Parte]:
            if self.regla2 == "etq":
                return [(d, reg.etiqueta(self.pref, f"D{self.i}", d), t)]
            if self.regla2 == "buscar":
                return self.m.buscar(d, self, fila)
            return [(d, None, None)]

        if not trozos:
            return desc(s)
        cod, sep, d = trozos
        if self.regla == "ent":
            pc = [(cod, reg.etiqueta(self.pref_cod, f"K{self.i}", cod), t)]
        elif self.regla == "var":
            x = self._variable(cod, self.patron, f"K{self.i}")
            pc = [_parte(cod, x, t)] if x is not None else [(cod, reg.etiqueta(self.pref_cod, f"K{self.i}", cod), t)]
        else:
            pc = [(cod, None, None)]
        return pc + [(sep, None, None)] + desc(d)

    def _inventado(self, s: str, fila: list[str]) -> str:
        """Tipo propio, «Nombre inventado»: Proyecto 1, Proyecto 2… por orden de aparición. Si la
        columna va junta con otra, el número sigue al valor de la otra (como las etiquetas)."""
        cl = self.clave_lider(fila)
        clave = ("L", cl[0], cl[1]) if cl else self.clave(s)
        return f"{self.nombre_propio} {self.m.reg.num(f'inv:{self.pref}', clave)}"

    def _correo(self, s: str, fila: list[str]) -> str | None:
        m = re.match(r"^([^@]+)@(.+)$", s)
        if not m:
            return None
        local, dom = m.group(1), m.group(2)
        reg = self.m.reg
        if self.regla == "dom":
            return f"usuario{reg.num(f'U{self.i}', s.lower())}@{dom}"
        # dominio: el de la empresa inventada de la fila, si hay una columna de empresa
        if dom.lower() in DOMINIOS_GENERICOS:
            dom2 = dom
        else:
            io = self.m.col_org
            v_org = fila[io].strip() if io is not None and io < len(fila) else ""
            if v_org and v_org not in self.m.respetar:
                base = reg.org(v_org)
                m2 = RE_SUFIJO_ORG.search(base)
                dom2 = slug(base[: m2.start()] if m2 and m2.start() > 0 else base, "-") + ".es"
            else:
                dom2 = reg.dominio(dom)
        cl = self.clave_lider(fila)
        lider_persona = cl is not None and self.m.cols[self.lider].tipo == "persona"
        if lider_persona:
            nombre = reg.persona(cl[2])
            base_local = slug(nombre, ".") if nombre else None
        else:
            base_local = None
        if not base_local:
            base_local = reg.unico("correo-local", local.lower(), local, lambda r: _local_inventado(r))
        clave = ("L", cl[1]) if lider_persona else s.lower()
        return reg.unico("correo", clave, s, lambda r, b=base_local, d=dom2, k=[0]: _numerado(b, d, k))

    def _direccion(self, s: str) -> str | None:
        reg = self.m.reg
        if fm.es_cp_texto(s):
            return reg.unico("cp", s, s, lambda r: forma(s, r, desde=2))
        lugar = any(w in plegar(self.info.get("nombre", "")) for w in ("ciudad", "localidad", "municipio", "poblacion",
                                                                        "provincia", "city"))
        f = reg.gen_dir.localidad if lugar else reg.gen_dir.direccion
        return reg.unico("direccion", plegar(s), s, lambda r: f(s))

    def _fecha(self, s: str) -> str | None:
        r = fm.leer_fecha(s, self.orden, excel=True)
        if r is None:
            return None
        dt, ff = r
        if ff.clase == "excel":
            ff = self.fmt_fecha if self.fmt_fecha.clase != "excel" else fm.FormatoFecha("dmy")
        if self.regla == "desp":
            return fm.escribir_fecha(dt + timedelta(days=self.m.dias), ff)
        if self.regla == "mes":
            return fm.escribir_fecha(dt, ff, "mes")
        if self.regla == "anio":
            return fm.escribir_fecha(dt, ff, "anio")
        return None

    def _numero(self, s: str, n: int) -> str | None:
        R, f = self.regla, self.formato
        x = fm.leer_num(s, f)
        reg = self.m.reg
        pref = TIPOS[self.tipo]["prefijo"]
        if x is None:
            return s if not any(c.isdigit() for c in s) else reg.tapada(pref)
        if R == "factor":
            return fm.escribir_num(x * self.m.factor, f)
        if R == "funcion":
            y = self.fx(x, self.k)
            return fm.escribir_num(y, f) if math.isfinite(y) else reg.tapada(pref)
        if R == "rangos":
            return tramo(self.tipo, x, f)
        if R == "tapar":
            return reg.tapada(pref)
        if R == "aleatorio":
            u = reg.rng("al", self.i, s, "" if self.al_fijo else n).random()
            return fm.escribir_num(self.al_min + u * (self.al_max - self.al_min), f)
        return None


def _local_inventado(r: random.Random) -> str:
    from ..nucleo.sustituir import _APELLIDOS_SEUDO, _NOMBRES_F_SEUDO, _NOMBRES_M_SEUDO
    return slug(r.choice(_NOMBRES_F_SEUDO + _NOMBRES_M_SEUDO), ".") + "." + slug(r.choice(_APELLIDOS_SEUDO), ".")


def _numerado(base: str, dom: str, k: list[int]) -> str:
    """nombre.apellido@dom, y si ya está dado, nombre.apellido2@dom, 3…"""
    k[0] += 1
    return f"{base}{'' if k[0] == 1 else k[0]}@{dom}"


def iniciales(s: str) -> str:
    return " ".join(p[0] + "." for p in re.split(r"[\s,]+", s) if p and p[0].isalpha())


def tramo(tipo: str, x: float, f: fm.FormatoNum) -> str:
    mil = f.miles or ("." if f.dp == "," else "")
    g = lambda n: f"{n:,}".replace(",", mil) if mil else str(n)  # noqa: E731
    if x < 0:
        return "menos de 0" if tipo != "importe" else f"menos de {f.pre}0{f.suf}"
    if tipo == "importe":
        for lim, ant in ((100, 0), (1000, 100), (10000, 1000)):
            if x < lim:
                return f"{f.pre}{g(ant)}–{g(lim)}{f.suf}"
        return f"más de {f.pre}{g(10000)}{f.suf}"
    if tipo == "porcentaje":
        suf = f.suf or " %"
        return f"0–5{suf}" if x < 5 else f"5–15{suf}" if x < 15 else f"15{suf} o más"
    for lim, txt in ((1, "0–1"), (5, "1–5"), (10, "5–10"), (25, "10–25"), (50, "25–50")):
        if x < lim:
            return txt
    return "50 o más"


def _unir(partes: list[Parte]) -> str:
    return "".join(s if s is not None else r for r, s, _ in partes)


# ----------------------------------------------------------------------------------- el motor de una pasada

class Motor:
    def __init__(self, analisis: dict, reglas: dict, semilla: str, viaje: str = "ida",
                 trozos: dict[str, list] | None = None, detector: Detector | None = None, codigo: str | None = None):
        self.analisis = analisis
        self.semilla = semilla
        self.viaje = viaje
        self.respetar = {str(x).strip() for x in reglas.get("respetar", analisis.get("respetar", []))}
        self.no_tapar = {plegar(str(x)).strip() for x in reglas.get("no_tapar", [])}
        self.reg = Registro(semilla, codigo if viaje == "vuelta" else None)
        self.trozos: dict[str, list] = dict(trozos or {})
        self.detector = detector
        p = random.Random(_h(semilla, "parametros"))
        self.factor = 1.0
        while 0.9 <= self.factor <= 1.1:
            self.factor = round(p.uniform(0.55, 1.95), 4)
        self.dias = p.randint(9, 75) * p.choice((-1, 1))
        info = analisis["columnas"]
        cols_reglas = reglas_columnas(analisis, reglas)
        self.cols = [Columna(self, i, info[i], cols_reglas[i]) for i in range(len(info))]
        enl = reglas.get("enlaces")
        for k, e in enumerate(analisis.get("enlaces", [])):
            junta = True if enl is None else (enl[k] if isinstance(enl, list) and k < len(enl) else
                                              enl.get(str(k), True) if isinstance(enl, dict) else True)
            if junta and e["b"] < len(self.cols) and e["a"] < len(self.cols):
                self.cols[e["b"]].lider = e["a"]
        self.col_org = next((c.i for c in self.cols if c.tipo == "org"), None)
        self.col_persona = next((c for c in self.cols if c.tipo == "persona"), None)
        self.col_org_c = next((c for c in self.cols if c.tipo == "org"), None)
        for c in self.cols:
            c.con_contexto = c.lider is not None or self.depende_de_fila(c)
        self.activas = [c for c in self.cols if c.cambia]
        self.copiar = any(c.lider is not None or (c.tipo == "correo" and c.regla == "coh") for c in self.activas)

    def depende_de_fila(self, c: Columna) -> bool:
        return c.tipo == "correo" and c.regla == "coh" and self.col_org is not None

    def contexto(self, c: Columna, fila: list[str]) -> tuple:
        out = []
        if c.lider is not None:
            out.append(fila[c.lider] if c.lider < len(fila) else "")
        if self.depende_de_fila(c):
            out.append(fila[self.col_org] if self.col_org < len(fila) else "")
        return tuple(out)

    # -- una fila
    def fila(self, fila: list[str], n: int) -> list[str]:
        orig = fila[:] if self.copiar else fila
        out = list(fila)
        for c in self.activas:
            if c.i < len(fila):
                out[c.i] = c.aplicar(fila[c.i], orig, n)
        return out

    def partes_fila(self, fila: list[str], n: int) -> list[list[Parte]]:
        out = []
        for i, v in enumerate(fila):
            if i < len(self.cols) and self.cols[i].cambia:
                c = self.cols[i]
                ps = c.partes(v, fila, n)
                if not c.por_fila:   # que el archivo luego use exactamente lo mismo
                    k = (v, *self.contexto(c, fila)) if c.con_contexto else v
                    c.cache.setdefault(k, _unir(ps))
                out.append(ps)
            else:
                out.append([(v, None, None)])
        return out

    def titulo(self, fila: list[str]) -> list[list[Parte]]:
        """Filas de título (encima de la cabecera): se quedan como están salvo lo que el detector
        encuentre dentro (un nombre, un teléfono…)."""
        out = []
        for v in fila:
            s = v.strip()
            if not s or s in self.respetar or not any(ch.isalpha() or ch.isdigit() for ch in s):
                out.append([(v, None, None)])
                continue
            ini, fin = v[: len(v) - len(v.lstrip())], v[len(v.rstrip()):]
            ps = [p for p in [(ini, None, None), *self.buscar(s, None, fila), (fin, None, None)] if p[0]]
            out.append(ps)
        return out

    # -- buscar datos dentro de un texto
    def trozos_de(self, s: str) -> list:
        tz = self.trozos.get(s)
        if tz is None:
            det = self.detector or detector_reglas
            tz = self.trozos[s] = [tuple(x) for x in det([s])[0]]
        return tz

    def buscar(self, s: str, col: Columna | None, fila: list[str]) -> list[Parte]:
        tz = self.trozos_de(s)
        if not tz:
            return [(s, None, None)]
        out, pos = [], 0
        for ini, fin, tn in sorted(tz):
            if ini < pos or fin > len(s):
                continue
            if ini > pos:
                out.append((s[pos:ini], None, None))
            trozo = s[ini:fin]
            t = tipo_tabla(tn)
            out.append(_parte(trozo, self.hallado(trozo, t, col, fila), t))
            pos = fin
        if pos < len(s):
            out.append((s[pos:], None, None))
        return out

    def hallado(self, v: str, t: str, col: Columna | None, fila: list[str]) -> str | None:
        if plegar(v).strip() in self.no_tapar:
            return None
        reg = self.reg
        if col is not None and col.lider is not None and t in ("org", "lugar"):
            cl = col.clave_lider(fila)
            if cl:
                return reg.etiqueta(self.cols[col.lider].pref, cl[0], cl[1])
        if t == "persona":
            estilo = self.col_persona.regla if self.col_persona else "etq"
            if estilo == "inv":
                return reg.persona(v) or reg.etiqueta("PERSONA", "persona", plegar(v))
            if estilo == "ini":
                return iniciales(v)
            return reg.etiqueta("PERSONA", "persona", re.sub(r"\s+", " ", plegar(v)).strip())
        if t == "org":
            c = self.col_org_c
            if c and c.regla == "inv":
                return reg.org(v)
            return reg.etiqueta(c.pref if c else "ORGANIZACION", "org", reg.clave_org(v))
        if t == "telefono":
            return reg.telefono(v)
        if t == "nif":
            return reg.nif(v) if fm.nif_valido(v) else reg.etiqueta("NIF", "nif-t", fm.normalizar_id(v))
        if t == "iban":
            return reg.iban(v) if fm.es_iban(v) else reg.etiqueta("IBAN", "iban-t", v)
        pref = {"correo": "CORREO", "lugar": "LOCALIDAD", "direccion": "DIRECCION", "fecha": "FECHA"}.get(t, "DATO")
        return reg.etiqueta(pref, f"t-{t}", plegar(v))


# ----------------------------------------------------------------------------------- reglas en JSON

def reglas_columnas(analisis: dict, reglas: dict | None) -> list[dict]:
    """Las reglas de cada columna: las que mande el usuario y, si faltan, las de por defecto."""
    cols = analisis["columnas"]
    dadas = (reglas or {}).get("columnas")
    out = []
    for i, c in enumerate(cols):
        r = None
        if isinstance(dadas, list) and i < len(dadas):
            r = dadas[i]
        elif isinstance(dadas, dict):
            r = dadas.get(str(i)) if str(i) in dadas else dadas.get(i)
        base = {"tipo": c["tipo"], "regla": c["regla"], "regla2": c.get("regla2")}
        if r:
            if r.get("tipo") and r["tipo"] != c["tipo"] and not r.get("regla"):
                from .catalogo import regla_defecto
                base["regla"], base["regla2"] = regla_defecto(r["tipo"])
            base.update({k: v for k, v in r.items() if v is not None})
        out.append(base)
    return out


def validar(analisis: dict, reglas: dict | None, viaje: str = "ida") -> list[dict]:
    """Problemas que impiden anonimizar: [{"columna": i, "error": "…"}]. Vacía: todo bien."""
    errores = []
    if viaje not in ("ida", "vuelta"):
        errores.append({"columna": None, "error": f"Viaje desconocido: «{viaje}»."})
    for i, r in enumerate(reglas_columnas(analisis, reglas)):
        t = r.get("tipo")
        info = info_tipo(t)
        if info is None:
            errores.append({"columna": i, "error": f"Tipo desconocido: «{t}»."})
            continue
        validas = reglas_validas(t, "cod" if t == "opdesc" else "") | {"mano"}
        if t == "opdesc":
            validas.discard("mano")
        if r.get("regla") not in validas:
            errores.append({"columna": i, "error": f"La regla «{r.get('regla')}» no vale para {info['nombre'].lower()}."})
        if t == "opdesc" and r.get("regla2") not in reglas_validas(t, "desc"):
            errores.append({"columna": i, "error": f"La regla «{r.get('regla2')}» no vale para la descripción."})
        if r.get("regla") == "funcion":
            try:
                analizar_expresion(r.get("funcion") or FX_DEFECTO)
            except ErrorExpresion as e:
                errores.append({"columna": i, "error": str(e)})
        if r.get("regla") == "aleatorio":
            if viaje == "vuelta":
                errores.append({"columna": i, "error": "Con «Ida y vuelta» no vale Aleatorio."})
            al = r.get("aleatorio") or {}
            try:
                lo, hi = al.get("min"), al.get("max")
                if lo is not None and hi is not None and float(lo) > float(hi):
                    errores.append({"columna": i, "error": "El mínimo del aleatorio es mayor que el máximo."})
            except (TypeError, ValueError):
                errores.append({"columna": i, "error": "El mínimo y el máximo del aleatorio tienen que ser cifras."})
    return errores
