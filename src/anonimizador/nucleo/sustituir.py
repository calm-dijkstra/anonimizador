"""Tabla de sustitutos (etiquetas o seudónimos) y anonimización del texto.

Seudónimos de persona: se inventan por piezas. Cada nombre de pila real recibe un nombre
inventado del mismo sexo y cada apellido real un apellido inventado, siempre el mismo en todo
el informe. Así «Daniel Ruiz Pérez» y «Sara Ruiz Pérez» comparten apellidos inventados igual
que comparten los reales, «Ruiz» suelto se cambia por el mismo apellido inventado, y la IA ve
la misma estructura familiar.
"""

from __future__ import annotations

import hashlib
import random
import re
import unicodedata
from collections import defaultdict

from . import codigo
from .detectar import RE_CENTRO, RE_DIRECCION, RE_EMPRESA, Dato, Hallazgo, letra_dni, nss_control, partes_persona
from .nombres import (
    APELLIDOS_SEUDO,
    APELLIDOS_SET,
    CALLES_SEUDO,
    CENTROS_SEUDO,
    DOMINIO_CORREO,
    LOCALIDADES_SEUDO_A,
    LOCALIDADES_SEUDO_B,
    NOMBRES_AMBIGUOS,
    NOMBRES_F,
    NOMBRES_F_SEUDO,
    NOMBRES_M,
    NOMBRES_M_SEUDO,
    NOMBRES_NEUTROS,
    mismo_nombre_de_pila,
    plegar,
    sexo_de,
)
from .detectar import MESES

RE_ETIQUETA = codigo.RE_SUSTITUTO  # [K7Q-PERSONA_1] o [PERSONA_1]


def _es_etiqueta(s: str, tipo: str | None = None) -> bool:
    p = codigo.partes(s)
    return bool(p) and (tipo is None or p[1] == tipo)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", plegar(s)).strip()


def _ascii(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _candidatos_nombre(lista: list[str]) -> list[str]:
    """Nombres aptos para seudónimo: una sola palabra, sin ambigüedad con palabras comunes ni apellidos."""
    vistos, out = set(), []
    for n in lista:
        p = plegar(n)
        if p in vistos or p in NOMBRES_AMBIGUOS or p in APELLIDOS_SET or len(n) < 3:
            continue
        vistos.add(p)
        out.append(n)
    return out


_NOMBRES_F_SEUDO = _candidatos_nombre(NOMBRES_F_SEUDO)
_NOMBRES_M_SEUDO = _candidatos_nombre(NOMBRES_M_SEUDO)
_APELLIDOS_SEUDO = [a for a in APELLIDOS_SEUDO if plegar(a) not in {plegar(n) for n in NOMBRES_F + NOMBRES_M}]

# Conjuntos que la restauración usa para reconocer piezas de seudónimos de persona.
NOMBRES_SEUDO_SET = {plegar(n) for n in _NOMBRES_F_SEUDO + _NOMBRES_M_SEUDO + NOMBRES_NEUTROS}
APELLIDOS_SEUDO_SET = {plegar(a) for a in _APELLIDOS_SEUDO}


class _Generador:
    def __init__(self, rng: random.Random, reales: set[str], ocupados: set[str]):
        self.rng = rng
        self.reales = reales  # valores y palabras reales del texto (plegados)
        self.ocupados = ocupados  # seudónimos del historial (plegados)
        self.usados: set[str] = set()  # sustitutos ya dados en esta tabla (plegados)
        self.map_nombre: dict[str, str] = {}
        self.map_apellido: dict[str, str] = {}

    # -- utilidades
    def _libre(self, s: str) -> bool:
        p = _norm(s)
        return p not in self.reales and p not in self.ocupados and p not in self.usados

    def _elige(self, lista: list[str], prohibidos: set[str]) -> str:
        opciones = [x for x in lista if plegar(x) not in prohibidos and plegar(x) not in self.reales]
        if not opciones:
            opciones = [x for x in lista if plegar(x) not in self.reales] or lista
        return self.rng.choice(opciones)

    def _digitos(self, s: str, conservar: int = 0, primero_no_cero: bool = True) -> str:
        out, n = [], 0
        for c in s:
            if c.isdigit():
                if n < conservar:
                    out.append(c)
                elif n == 0 and primero_no_cero and c != "0":
                    out.append(str(self.rng.randint(1, 9)))
                else:
                    out.append(str(self.rng.randint(0, 9)))
                n += 1
            else:
                out.append(c)
        return "".join(out)

    def _repite(self, f, original: str, intentos: int = 50) -> str:
        for _ in range(intentos):
            s = f()
            if self._libre(s) and _norm(s) != _norm(original):
                return s
        return s

    # -- personas
    def aprender_persona(self, valor: str, sustituto: str) -> None:
        nombre, apellidos = partes_persona(valor)
        piezas_r = ([nombre] if nombre else []) + apellidos
        piezas_f = sustituto.split()
        if len(piezas_r) != len(piezas_f):
            return
        if nombre:
            self.map_nombre.setdefault(plegar(nombre), piezas_f[0])
            piezas_f = piezas_f[1:]
        for a, f in zip(apellidos, piezas_f):
            self.map_apellido.setdefault(plegar(a), f)

    def _nombre_falso(self, nombre: str, sexo: str | None, evitar: set[str]) -> str:
        lista = _NOMBRES_F_SEUDO if sexo == "F" else _NOMBRES_M_SEUDO if sexo == "M" else NOMBRES_NEUTROS
        return self._elige(lista, evitar | {plegar(nombre)})

    def persona(self, valor: str) -> str:
        nombre, apellidos = partes_persona(valor)
        sexo = sexo_de(nombre) if nombre else None
        falsos_ap = []
        for a in apellidos:
            k = plegar(a)
            if k not in self.map_apellido:
                ya = {plegar(x) for x in self.map_apellido.values()}
                self.map_apellido[k] = self._elige(_APELLIDOS_SEUDO, ya)
            falsos_ap.append(self.map_apellido[k])
        if not nombre:
            s = " ".join(falsos_ap)
            self.usados.add(_norm(s))
            return s
        k = plegar(nombre)
        if k in self.map_nombre:
            s = " ".join([self.map_nombre[k]] + falsos_ap)
            self.usados.add(_norm(s))
            return s
        ya = {plegar(x) for x in self.map_nombre.values()}
        for _ in range(40):
            f = self._nombre_falso(nombre, sexo, ya)
            s = " ".join([f] + falsos_ap)
            if self._libre(s) and plegar(f) not in self.ocupados_nombres:
                break
        else:
            for _ in range(40):
                f = self._nombre_falso(nombre, sexo, ya)
                s = " ".join([f] + falsos_ap)
                if self._libre(s):
                    break
        self.map_nombre[k] = f
        self.usados.add(_norm(s))
        return s

    @property
    def ocupados_nombres(self) -> set[str]:
        # nombres de pila que ya aparecen en seudónimos del historial: se evitan si se puede
        if not hasattr(self, "_oc_n"):
            self._oc_n = {o.split()[0] for o in self.ocupados if o.split()}
        return self._oc_n

    # -- datos con formato
    def dni(self, v: str) -> str:
        def f():
            s = list(v)
            nie = v.strip()[:1].upper() in "XYZ"
            s = list(self._digitos(v, primero_no_cero=not nie))
            letras = [i for i, c in enumerate(s) if c.isalpha()]
            if not letras:
                return "".join(s)
            dig = "".join(c for c in s if c.isdigit())
            if nie:
                dig = str("XYZ".index(s[letras[0]].upper())) + dig
            l = letra_dni(int(dig))
            i = letras[-1]
            s[i] = l if s[i].isupper() else l.lower()
            return "".join(s)
        return self._repite(f, v)

    def telefono(self, v: str) -> str:
        d = re.sub(r"\D", "", v)
        prefijo = len(d) - 9 if len(d) > 9 else 0
        return self._repite(lambda: self._digitos(v, conservar=prefijo + 1), v)

    def iban(self, v: str) -> str:
        alnum = [c for c in v if c.isalnum()]
        pais = "".join(alnum[:2]).upper()

        def f():
            bban = "".join(str(self.rng.randint(0, 9)) for _ in range(len(alnum) - 4))
            num = "".join(str(int(c, 36)) for c in bban + pais + "00")
            cd = f"{98 - int(num) % 97:02d}"
            nuevo = iter(pais + cd + bban)
            return "".join(next(nuevo) if c.isalnum() else c for c in v)
        return self._repite(f, v)

    def nss(self, v: str) -> str:
        def f():
            prov = self.rng.randint(1, 52)
            num = self.rng.randint(10**7, 10**8 - 1)
            dig = iter(f"{prov:02d}{num:08d}{nss_control(prov, num):02d}")
            return "".join(next(dig) if c.isdigit() else c for c in v)
        return self._repite(f, v)

    def correo(self, v: str) -> str:
        def f():
            n = _ascii(self.rng.choice(_NOMBRES_F_SEUDO + _NOMBRES_M_SEUDO)).lower()
            a = _ascii(self.rng.choice(_APELLIDOS_SEUDO)).lower()
            return f"{n}.{a}{self.rng.randint(1, 99)}@{DOMINIO_CORREO}"
        return self._repite(f, v)

    def fecha(self, v: str) -> str:
        m = re.fullmatch(r"(\d{1,2})([/.\-])(\d{1,2})([/.\-])(\d{2,4})", v.strip())
        if m:
            def f():
                d, mes = self.rng.randint(1, 28), self.rng.randint(1, 12)
                dd = f"{d:0{len(m.group(1))}d}" if len(m.group(1)) == 2 else str(d)
                mm = f"{mes:0{len(m.group(3))}d}" if len(m.group(3)) == 2 else str(mes)
                return f"{dd}{m.group(2)}{mm}{m.group(4)}{m.group(5)}"
            return self._repite(f, v)
        m = re.fullmatch(r"(?i)(\d{1,2})(\s+de\s+)([a-záéíóú]+)(\s+(?:de|del)\s+)(\d{4})", v.strip())
        if m:
            def f():
                mes = self.rng.choice(MESES[:8] + MESES[9:])
                if m.group(3)[:1].isupper():
                    mes = mes.capitalize()
                return f"{self.rng.randint(1, 28)}{m.group(2)}{mes}{m.group(4)}{m.group(5)}"
            return self._repite(f, v)
        m = re.fullmatch(r"(?i)([a-záéíóú]+)(\s+de\s+)(\d{4})", v.strip())
        if m:
            return self._repite(lambda: f"{self.rng.choice(MESES[:8] + MESES[9:])}{m.group(2)}{m.group(3)}", v)
        m = re.fullmatch(r"\d{4}", v.strip())
        if m:
            return self._repite(lambda: str(int(v) + self.rng.choice([-2, -1, 1, 2])), v)
        return self._repite(lambda: self._digitos(v), v)

    def expediente(self, v: str) -> str:
        return self._repite(lambda: self._digitos(v, primero_no_cero=False), v)

    def direccion(self, v: str) -> str:
        m = RE_DIRECCION.match(v)
        if m:
            def f():
                calle = self.rng.choice(CALLES_SEUDO)
                via = m.group("via")
                num = self._digitos(m.group("num"))
                piso = re.sub(r"(?<![A-Za-z])[A-H](?![A-Za-z])", lambda _: self.rng.choice("ABCD"), self._digitos(m.group("piso")))
                cp = self._digitos(m.group("cp") or "", conservar=2)
                return f"{via} {calle}{num}{piso}{cp}"
            return self._repite(f, v)
        if re.fullmatch(r"\d{5}", v.strip()):
            return self._repite(lambda: self._digitos(v, conservar=2), v)
        return self._repite(lambda: f"C/ {self.rng.choice(CALLES_SEUDO)} {self.rng.randint(1, 60)}", v)

    def localidad(self, v: str) -> str:
        def f():
            a = self.rng.choice(LOCALIDADES_SEUDO_A)
            return a if self.rng.random() < 0.4 else f"{a} {self.rng.choice(LOCALIDADES_SEUDO_B)}"
        return self._repite(f, v)

    def centro(self, v: str) -> str:
        m = RE_EMPRESA.search(v)
        if m and m.start() == 0:
            sufijo = v[m.end("nombre"):]
            primera = m.group("nombre").split()[0]
            return self._repite(lambda: f"{primera} {self.rng.choice(CENTROS_SEUDO)}{sufijo}", v)
        m = RE_CENTRO.match(v)
        clave = m.group("clave") if m else "Centro"
        return self._repite(lambda: f"{clave} {self.rng.choice(CENTROS_SEUDO)}", v)

    def para(self, d: Dato) -> str:
        f = {
            "PERSONA": self.persona, "DNI": self.dni, "TELEFONO": self.telefono, "IBAN": self.iban, "NSS": self.nss,
            "CORREO": self.correo, "FECHA_NAC": self.fecha, "EXPEDIENTE": self.expediente,
            "DIRECCION": self.direccion, "LOCALIDAD": self.localidad, "CENTRO": self.centro,
        }.get(d.tipo)
        s = f(d.valor) if f else None
        if s is not None:
            self.usados.add(_norm(s))
        return s


def construir_tabla(
    datos: list[Dato],
    modo: str,
    nombres_ocupados: set[str] = set(),
    tabla_previa: dict[str, str] | None = None,
    codigo_informe: str | None = None,
) -> dict[str, str]:
    """dato_id → sustituto. ``modo``: "etiquetas" | "seudonimos".

    ``codigo_informe``: en modo etiquetas va delante de cada una (``[K7Q-PERSONA_1]``); las
    etiquetas que vienen de ``tabla_previa`` se reescriben con él (mismo tipo y número). En modo
    seudónimos no se usa: lo tapado a mano lleva ``[OTRO_n]`` sin código."""
    if modo not in ("etiquetas", "seudonimos"):
        raise ValueError(f"modo desconocido: {modo!r}")
    cod = codigo_informe if modo == "etiquetas" else None

    def con_codigo(s: str) -> str:
        p = codigo.partes(s)
        return codigo.etiqueta(p[1], p[2], cod) if p else s

    reales: set[str] = set()
    for d in datos:
        for v in [d.valor, *d.variantes]:
            reales.add(_norm(v))
            if d.tipo == "PERSONA":
                reales.update(plegar(w) for w in v.split())
    semilla = hashlib.sha256("|".join(sorted(_norm(d.valor) for d in datos)).encode()).hexdigest()
    gen = _Generador(random.Random(semilla), reales, {_norm(x) for x in nombres_ocupados})

    tabla: dict[str, str] = {}
    previa = {_norm(k): v for k, v in (tabla_previa or {}).items()}
    usados_etiqueta: dict[str, set[int]] = defaultdict(set)
    # las etiquetas del informe anterior no se reparten a datos nuevos (la IA puede tener los dos)
    for v in (tabla_previa or {}).values():
        p = codigo.partes(v)
        if p:
            usados_etiqueta[p[1]].add(p[2])
    for d in datos:
        for v in [d.valor, *d.variantes]:
            s = previa.get(_norm(v))
            if not s:
                continue
            quiere_etiqueta = modo == "etiquetas" or d.tipo == "OTRO"
            if quiere_etiqueta != _es_etiqueta(s, d.tipo):
                continue
            s = con_codigo(s)
            if _norm(s) in {_norm(x) for x in tabla.values()}:
                continue
            tabla[d.id] = s
            if _es_etiqueta(s):
                usados_etiqueta[d.tipo].add(codigo.partes(s)[2])
            else:
                gen.usados.add(_norm(s))
                if d.tipo == "PERSONA":
                    gen.aprender_persona(d.valor, s)
            break

    contador: dict[str, int] = defaultdict(int)
    for d in datos:  # los datos vienen en orden de primera aparición
        if d.id in tabla:
            continue
        if modo == "etiquetas" or d.tipo == "OTRO":
            n = contador[d.tipo] + 1
            while n in usados_etiqueta[d.tipo]:
                n += 1
            contador[d.tipo] = n
            tabla[d.id] = codigo.etiqueta(d.tipo, n, cod)
        else:
            s = gen.para(d)
            tabla[d.id] = s if s is not None else codigo.etiqueta(d.tipo, len(tabla) + 1)
    return tabla


def sustituto_extra(
    datos: list[Dato],
    tabla: dict[str, str],
    valor: str,
    tipo: str,
    modo: str,
    nombres_ocupados: set[str] = set(),
    codigo_informe: str | None = None,
    extras: list[tuple[str, str, str]] = (),
) -> str:
    """Sustituto de un dato tapado a mano con su tipo (persona, dirección, localidad, centro…),
    sin cambiar ninguno de ``tabla`` (dato_id → sustituto de ``datos``, la de construir_tabla).

    Etiquetas: la siguiente libre de su tipo (``[K7Q-PERSONA_4]``). Seudónimos: inventado como los
    demás (persona del mismo sexo si se sabe por el nombre, si no neutro; apellidos coherentes con
    los ya inventados: «Pérez» suelto recibe el mismo apellido que en «Laura Pérez Gómez»).
    ``extras``: (valor, tipo, sustituto) de otros tapados a mano de este informe, para no repetir."""
    if modo == "etiquetas" or tipo == "OTRO":
        cod = codigo_informe if modo == "etiquetas" else None
        usados = {p[2] for s in [*tabla.values(), *(e[2] for e in extras)]
                  if (p := codigo.partes(s)) and p[1] == tipo}
        return codigo.etiqueta(tipo, max(usados, default=0) + 1, cod)
    reales: set[str] = set()
    for v in [*(x for d in datos for x in [d.valor, *d.variantes]), *(e[0] for e in extras), valor]:
        reales.add(_norm(v))
    for d in datos:
        if d.tipo == "PERSONA":
            for v in [d.valor, *d.variantes]:
                reales.update(plegar(w) for w in v.split())
    if tipo == "PERSONA":
        reales.update(plegar(w) for w in valor.split())
    semilla = hashlib.sha256(("|".join(sorted(_norm(d.valor) for d in datos)) + "|extra|" + _norm(valor)).encode()).hexdigest()
    gen = _Generador(random.Random(semilla), reales, {_norm(x) for x in nombres_ocupados})
    por_id = {d.id: d for d in datos}
    aprendidos = [(por_id[i].valor, por_id[i].tipo, s) for i, s in tabla.items() if i in por_id] + list(extras)
    for v, t, s in aprendidos:
        if s and not _es_etiqueta(s):
            gen.usados.add(_norm(s))
            if t == "PERSONA":
                gen.aprender_persona(v, s)
    s = gen.para(Dato(id="extra", tipo=tipo, valor=valor, variantes=[valor], apariciones=1))
    return s if s is not None else codigo.etiqueta(tipo, 1)


# --------------------------------------------------------------------------------------

def piezas_persona(valor: str) -> list[str]:
    nombre, apellidos = partes_persona(valor)
    return ([nombre] if nombre else []) + apellidos


def forma_corta(variante: str, valor: str, sustituto: str, tipo: str) -> str:
    """Sustituto para una variante: «Laura» → «Carmen» si «Laura Pérez Gómez» → «Carmen Ortega Ríos»."""
    if _es_etiqueta(sustituto) or tipo != "PERSONA" or _norm(variante) == _norm(valor):
        s = sustituto
    else:
        reales = piezas_persona(valor)
        falsas = sustituto.split()
        s = sustituto
        if len(reales) == len(falsas):
            rp = [plegar(x) for x in reales]
            vp = [plegar(x) for x in piezas_persona(variante)] or [plegar(variante)]
            # ¿la variante es un trozo seguido del valor?
            for i in range(len(rp) - len(vp) + 1):
                if rp[i:i + len(vp)] == vp:
                    s = " ".join(falsas[i:i + len(vp)])
                    break
            else:
                idx = []
                for p in vp:
                    if p in rp:
                        idx.append(rp.index(p))
                    elif rp and mismo_nombre_de_pila(p, rp[0]) and partes_persona(valor)[0]:  # «Manolo», «José»
                        idx.append(0)
                    else:
                        idx = []
                        break
                if idx:
                    s = " ".join(falsas[i] for i in idx)
    if variante.isupper() and len(variante) > 1 and not _es_etiqueta(s):
        s = s.upper()
    elif variante.islower() and tipo in ("PERSONA", "LOCALIDAD") and not _es_etiqueta(s):
        s = s.lower()
    return s


def anonimizar(texto: str, hallazgos: list[Hallazgo], tabla: dict[str, str]) -> str:
    valor_de: dict[str, str] = {}
    for h in hallazgos:
        v = valor_de.get(h.dato_id)
        if v is None or (len(piezas_persona(h.texto)), len(h.texto)) > (len(piezas_persona(v)), len(v)):
            valor_de[h.dato_id] = h.texto
    partes = []
    pos = 0
    for h in sorted(hallazgos, key=lambda h: h.inicio):
        s = tabla.get(h.dato_id)
        if s is None or h.inicio < pos:
            continue
        partes.append(texto[pos:h.inicio])
        partes.append(forma_corta(h.texto, valor_de[h.dato_id], s, h.tipo))
        pos = h.fin
    partes.append(texto[pos:])
    return "".join(partes)
