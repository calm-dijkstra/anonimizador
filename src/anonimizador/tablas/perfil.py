"""Perfil de cada columna: qué tipo de dato lleva, por qué, con qué formato y qué no encaja.

Todo se decide sobre los valores distintos con sus recuentos (una pasada por el archivo entero
para contar), nunca celda a celda. La cabecera da pistas («Proveedor», «Fecha», «CIF»…), pero
mandan los valores.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from ..nucleo.detectar import RE_DIRECCION
from ..nucleo.nombres import APELLIDOS_SET, NOMBRES_SET, plegar
from . import formatos as fm
from .catalogo import NUMERICOS, TIPOS, opciones, regla_defecto
from .detectores import tipo_tabla

MUESTRA_MAX = 20000

TOTALES = {"total", "totales", "subtotal", "subtotales", "total general", "totales generales", "suma",
           "suma total", "gran total"}

PISTAS = {
    "persona": ["nombre", "nombres", "responsable", "contacto", "empleado", "empleada", "trabajador", "trabajadora",
                "persona", "apellido", "apellidos", "titular", "comercial", "tecnico", "tecnica", "usuario", "usuaria",
                "paciente", "alumno", "alumna", "solicitante", "operario", "operaria", "autor", "autora", "firmante",
                "jefe", "jefa", "encargado", "encargada", "name"],
    "org": ["proveedor", "proveedores", "cliente", "clientes", "empresa", "razon social", "organizacion", "compania",
            "acreedor", "deudor", "entidad", "sociedad", "supplier", "vendor", "customer", "company"],
    "nif": ["nif", "cif", "dni", "nie", "vat", "id fiscal", "identificacion fiscal"],
    "iban": ["iban", "cuenta", "ccc", "cuenta bancaria"],
    "correo": ["correo", "email", "e-mail", "mail"],
    "telefono": ["telefono", "tlf", "tfno", "movil", "phone", "fax", "tel"],
    "direccion": ["direccion", "domicilio", "calle", "codigo postal", "cp", "ciudad", "localidad", "municipio",
                  "poblacion", "provincia", "address", "city"],
    "fecha": ["fecha", "date", "dia", "vencimiento", "alta", "baja"],
    "importe": ["importe", "precio", "coste", "costo", "euros", "eur", "€", "cuantia", "base imponible", "pago",
                "cobro", "amount", "price"],
    "porcentaje": ["%", "porcentaje", "iva", "tasa", "descuento", "dto"],
    "ident": ["id", "uuid", "nº", "n º", "numero", "num", "pedido", "factura", "referencia", "ref", "expediente"],
    "libre": ["comentario", "comentarios", "observacion", "observaciones", "nota", "notas", "detalle", "motivo"],
}

SINO = {"si", "no", "s", "n", "yes", "y", "true", "false", "verdadero", "falso", "x", "sí"}

RE_SUFIJO_ORG = re.compile(
    r"(?i)[\s,]+(s\.?\s?a\.?\s?u\.?|s\.?\s?l\.?\s?u\.?|s\.?\s?l\.?\s?l\.?|s\.?\s?l\.?|s\.?\s?a\.?|s\.?\s?coop\.?"
    r"|s\.\s?c\.|c\.\s?b\.|gmbh|ltd\.?|limited|inc\.?|llc|s\.?\s?r\.?\s?l\.?|s\.?\s?p\.?\s?a\.?|b\.?\s?v\.?"
    r"|n\.\s?v\.|ag|sas|sarl|plc)$"
)
PALABRAS_ORG = {plegar(p) for p in """Talleres Suministros Hermanos Grupo Industrias Transportes Construcciones Fundación
Asociación Ayuntamiento Hospital Universidad Distribuciones Servicios Comercial Instalaciones Montajes Ingeniería
Consultores Consultoría Laboratorios Electro Fundiciones Mecanizados Logística Asesores Cooperativa""".split()}
CONECTORES = {"de", "del", "la", "las", "los", "y", "i", "da", "do", "dos", "das", "van", "von", "el"}

TRADUCE = {"project": "PROYECTO", "customer": "CLIENTE", "client": "CLIENTE", "supplier": "PROVEEDOR",
           "vendor": "PROVEEDOR", "order": "PEDIDO", "code": "CODIGO", "name": "NOMBRE", "date": "FECHA",
           "amount": "IMPORTE", "price": "PRECIO", "company": "EMPRESA"}
SALTAR = {"n", "no", "nº", "num", "numero", "de", "del", "la", "el", "los", "las", "y", "cod", "codigo", "id"}

NOMBRE_DATO = {"persona": "personas", "org": "empresas", "lugar": "lugares", "direccion": "direcciones",
               "telefono": "teléfonos", "correo": "correos", "nif": "NIF", "iban": "cuentas", "fecha": "fechas",
               "otro": "otros datos"}


def palabras_cabecera(h: str) -> list[str]:
    return re.findall(r"[a-z0-9º%€]+", plegar(h or ""))


def pistas(h: str) -> set[str]:
    p = plegar(h or "")
    ws = set(palabras_cabecera(h))
    out = set()
    for tipo, lista in PISTAS.items():
        for x in lista:
            if (" " in x and x in p) or x in ws or (x in ("%", "€") and x in p):
                out.add(tipo)
                break
    return out


def prefijo_de(h: str, tipo: str) -> str:
    """Prefijo de las etiquetas de una columna, sacado de su cabecera: «Project code» -> PROYECTO."""
    if tipo == "persona":
        return "PERSONA"
    for w in palabras_cabecera(h):
        if w in SALTAR or not re.search(r"[a-z]", w):
            continue
        if w in TRADUCE:
            return TRADUCE[w]
        p = re.sub(r"[^A-Z]", "", w.upper())
        if len(p) >= 2:
            return p[:20]
    return TIPOS[tipo]["prefijo"]


def letra(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def es_total(v: str) -> bool:
    return plegar(v.strip()) in TOTALES


def parece_persona(v: str) -> bool:
    if any(c.isdigit() for c in v) or "@" in v:
        return False
    if "," in v:
        ap, _, nom = v.partition(",")
        ws = nom.split()
        return bool(ws) and plegar(ws[0]) in NOMBRES_SET and 1 <= len(ap.split()) <= 3
    ws = v.split()
    if not 2 <= len(ws) <= 5:
        return False
    if not all(w[:1].isupper() or w.lower() in CONECTORES for w in ws):
        return False
    if plegar(ws[0]) in NOMBRES_SET:
        return True
    return sum(1 for w in ws if plegar(w) in APELLIDOS_SET) >= 2


def sufijo_org(v: str) -> str | None:
    m = RE_SUFIJO_ORG.search(v)
    return m.group(1) if m and m.start() > 0 else None


def parece_org(v: str) -> bool:
    if sufijo_org(v):
        return True
    ws = v.split()
    return bool(ws) and plegar(ws[0]) in PALABRAS_ORG


def capitalizado(v: str) -> bool:
    ws = v.split()
    return bool(ws) and len(ws) <= 6 and not any(c.isdigit() for c in v) and \
        all(w[:1].isupper() or w.lower() in CONECTORES for w in ws)


es_cp = fm.es_cp_texto


# ----------------------------------------------------------------------------------- perfil

@dataclass
class Columna:
    indice: int
    nombre: str
    vacios: int = 0
    respetados: int = 0
    items: list[tuple[str, int]] = field(default_factory=list)      # (valor sin espacios, filas)
    total: int = 0                                                  # filas con valor (sin vacíos ni respetados)
    tipo: str = "libre"
    confianza: float = 0.0
    razon: str = ""
    puntos: dict = field(default_factory=dict)
    formato: fm.FormatoNum | None = None
    formato_ok: float = 0.0
    fecha: dict | None = None
    patron: fm.Patron | None = None
    patron_codigo: fm.Patron | None = None
    minimo: float | None = None
    maximo: float | None = None
    hallados: list[dict] = field(default_factory=list)
    extra: dict = field(default_factory=dict)

    @property
    def distintos(self) -> int:
        return len(self.items)


def _muestra(items: list[tuple[str, int]]) -> list[tuple[str, int]]:
    if len(items) <= MUESTRA_MAX:
        return items
    orden = sorted(items, key=lambda x: -x[1])
    top, resto = orden[: MUESTRA_MAX // 2], orden[MUESTRA_MAX // 2:]
    paso = max(1, len(resto) // (MUESTRA_MAX // 2))
    return top + resto[::paso]


def _frac(items, total, pred) -> float:
    if not total:
        return 0.0
    return sum(n for v, n in items if pred(v)) / total


def preparar(indice: int, nombre: str, cont: Counter, respetar: set[str]) -> Columna:
    c = Columna(indice, nombre)
    limpio: Counter = Counter()
    for v, n in cont.items():
        s = v.strip()
        if not s:
            c.vacios += n
        elif s in respetar:
            c.respetados += n
        else:
            limpio[s] += n
    c.items = list(limpio.items())
    c.total = sum(limpio.values())
    return c


def clasificar(c: Columna) -> None:
    """Decide el tipo de la columna (sin detector de nombres; ver `afinar_con_detector`)."""
    items = _muestra(c.items)
    total = sum(n for _, n in items)
    h = pistas(c.nombre)
    pts: dict[str, float] = {}
    if not total:
        c.tipo, c.confianza, c.razon = "categoria", 1.0, "columna vacía"
        return
    f = lambda pred: _frac(items, total, pred)  # noqa: E731
    dist = c.distintos
    repetida = dist <= 12 and total / max(dist, 1) >= 3

    pts["correo"] = f(fm.es_correo)
    pts["iban"] = f(fm.es_iban)
    clases = Counter()
    ok = 0
    forma_nif = 0
    for v, n in items:
        cl, est = fm.clase_nif(v)
        if cl:
            forma_nif += n
            if est == "ok":
                ok += n
                clases[cl] += n
    pts["nif"] = ok / total + (0.1 if "nif" in h else 0)
    orden = fm.orden_fechas([v for v, _ in items[:2000]])
    f_txt = f(lambda v: fm.leer_fecha(v, orden) is not None)
    f_xl = f(fm.es_serial_excel)
    pts["fecha"] = f_txt + (f_xl if (f_txt >= 0.5 or "fecha" in h) else 0)
    pts["telefono"] = f(fm.es_telefono)
    sino_ok = dist <= 3 and all(plegar(v).lower() in SINO for v, _ in items)
    pts["sino"] = 1.0 if sino_ok else 0.0
    num = fm.inferir_formato_num(items)
    f_num = num[1] if num else 0.0
    if num:
        c.formato, c.formato_ok = num
    pct_share = f(lambda v: v.rstrip().endswith("%")) if num else 0
    mon_share = f(lambda v: any(m in v for m in fm.MONEDAS)) if num else 0
    pts["porcentaje"] = f_num * (1 if pct_share >= 0.8 else 0.5 if "porcentaje" in h and not mon_share else 0)
    pts["importe"] = f_num * (1 if mon_share >= 0.8 else 0.6 if "importe" in h and not pct_share else 0)
    pts["cifra"] = f_num * (0.9 if not pct_share and not mon_share else 0.3)
    pts["org"] = f(parece_org) + (0.3 * f(capitalizado) if "org" in h else 0)
    pts["persona"] = f(parece_persona) + (0.3 * f(capitalizado) if "persona" in h else 0)
    pts["direccion"] = max(f(lambda v: bool(RE_DIRECCION.match(v))),
                           f(es_cp) if "direccion" in h else 0,
                           f(capitalizado) * 0.8 if "direccion" in h else 0)
    pts["opdesc"] = f(lambda v: fm.partir_opdesc(v) is not None)
    pat = fm.inferir_patron(items)
    c.patron = pat
    pts["patron"] = pat.encaje if pat else 0.0
    pts["categoria"] = 1.0 if repetida else 0.6 if dist <= 30 and total / dist >= 5 else 0.0
    palabras = sum(len(v.split()) * n for v, n in items) / total
    largo = sum(len(v) * n for v, n in items) / total
    f_mezcla = f(lambda v: any(ch.isdigit() for ch in v) and any(ch.isalpha() for ch in v))
    f_frase = f(es_frase)
    pts["libre"] = 1.0 if f_frase >= 0.5 or palabras >= 8 or largo >= 60 else 0.3
    pts["mixto"] = 0.6 + 0.3 * f_mezcla if pts["libre"] < 1 else 0.3
    unico = dist / total if total else 0
    pts["ident"] = 0.0
    c.puntos = pts

    def poner(tipo: str, conf: float, razon: str) -> None:
        c.tipo, c.confianza, c.razon = tipo, max(0.0, min(conf, 0.99)), razon

    if pts["correo"] >= 0.8 or (pts["correo"] >= 0.5 and "correo" in h):
        return poner("correo", pts["correo"], f"{fm.pct(pts['correo'])} nombre@dominio")
    if pts["iban"] >= 0.8:
        return poner("iban", pts["iban"], f"{fm.pct(pts['iban'])} IBAN con control válido")
    if ok / total >= 0.6 or (forma_nif / total >= 0.8 and "nif" in h):
        nombre = "/".join(x.upper() for x, _ in clases.most_common(2)) or "NIF"
        return poner("nif", ok / total + 0.05, f"{fm.pct(ok / total)} {nombre} con control válido")
    if (f_txt >= 0.5 or "fecha" in h) and f_txt + f_xl >= 0.85:
        dom = Counter()
        for v, n in items:
            r = fm.leer_fecha(v, orden)
            if r:
                dom[r[1]] += n
        ff = dom.most_common(1)[0][0] if dom else fm.FormatoFecha("dmy")
        c.fecha = {"orden": orden, "formato": ff.a_dict(), "texto": ff.texto()}
        c.extra["formato_fecha"] = ff
        frac_dom = (dom.most_common(1)[0][1] / total) if dom else f_txt
        return poner("fecha", f_txt + f_xl, f"{fm.pct(frac_dom)} {ff.texto()}" + (" y números de Excel" if f_xl else ""))
    if pts["telefono"] >= 0.8:
        return poner("telefono", pts["telefono"], f"{fm.pct(pts['telefono'])} teléfonos")
    if sino_ok:
        vals = sorted((v for v, _ in items), key=lambda v: plegar(v) != "si")
        return poner("sino", 0.95, "solo " + " y ".join(f"«{v}»" for v in vals))
    if "direccion" in h and f(es_cp) >= 0.9:
        return poner("direccion", f(es_cp), f"cabecera «{c.nombre}» + códigos postales")
    ceros = f(lambda v: len(v) > 1 and v[0] == "0" and v[1].isdigit())
    if num and f_num >= 0.9 and ceros < 0.1:        # «00123» es un código, no una cifra
        _min_max(c)
        if pts["porcentaje"] >= 0.5:
            vals = sorted({fm.leer_num(v, c.formato) for v, _ in items} - {None})
            razon = (f"{len(vals)} valores: " + ", ".join(fm.escribir_num(x, c.formato) for x in vals)) if len(vals) <= 4 \
                else f"cifras con %, {_txt_dec(c.formato)}"
            return poner("porcentaje", f_num, razon)
        if pts["importe"] >= 0.5:
            simb = (c.formato.pre + c.formato.suf).strip() or "moneda"
            return poner("importe", f_num, f"{'coma' if c.formato.dp == ',' else 'punto'} decimal y {simb}")
        enteros = c.formato.dec == 0 and all(
            float(x).is_integer() for x in (fm.leer_num(v, c.formato) for v, _ in items[:2000]) if x is not None)
        if enteros and repetida:
            lo, hi = int(c.minimo), int(c.maximo)
            return poner("categoria", 0.9, f"{dist} valor{'es' if dist != 1 else ''}, del {lo} al {hi}")
        if enteros and unico >= 0.98 and dist >= 20 and ("ident" in h or _correlativo(items)):
            return poner("ident", 0.85, "números distintos, uno por fila")
        return poner("cifra", f_num, "números enteros" if enteros and c.formato.dec == 0 else _txt_dec(c.formato))
    if f(fm.es_uuid) >= 0.9:
        return poner("ident", f(fm.es_uuid), f"{fm.pct(f(fm.es_uuid))} UUID")
    if pts["org"] >= 0.5 or ("org" in h and pts["org"] >= 0.4):
        sufs = Counter()
        for v, n in items:
            s = sufijo_org(v)
            if s:
                sufs[_norm_sufijo(s)] += n
        lista = " / ".join(s for s, _ in sufs.most_common(2))
        if "org" in h:
            razon = f"cabecera «{c.nombre}»" + (f" + {lista}" if lista else " + nombres de empresa")
        else:
            razon = f"{fm.pct(f(parece_org))} acaban en {lista or 'S.L., S.A.'}"
        return poner("org", pts["org"], razon)
    if pts["persona"] >= 0.6 or ("persona" in h and pts["persona"] >= 0.45):
        razon = f"cabecera «{c.nombre}» + nombres conocidos" if "persona" in h \
            else f"{fm.pct(f(parece_persona))} nombres conocidos"
        return poner("persona", pts["persona"], razon)
    if pts["direccion"] >= 0.6 and ("direccion" in h or pts["direccion"] >= 0.8):
        razon = f"cabecera «{c.nombre}»" if "direccion" in h else f"{fm.pct(pts['direccion'])} direcciones"
        return poner("direccion", pts["direccion"], razon)
    if pts["opdesc"] >= 0.75:
        cods = Counter()
        for v, n in items:
            p = fm.partir_opdesc(v)
            if p:
                cods[p[0]] += n
        c.patron_codigo = fm.inferir_patron(list(cods.items()))
        txt = c.patron_codigo.texto if c.patron_codigo else "####"
        return poner("opdesc", pts["opdesc"], f"{fm.pct(pts['opdesc'])} empieza por un código {txt}")
    codigo = bool(pat and pat.encaje >= 0.85 and any(p.clase == "D" and not p.fija and len(p.d) >= 2 for p in pat.piezas))
    # pocos valores repetidos: categoría, salvo que sean frases o códigos con cifras (PR-4417)
    if repetida and not codigo and not (pts["libre"] >= 1.0 or (f_mezcla >= 0.5 and palabras >= 3)):
        solo_letras = all(v.isalpha() and len(v) <= 3 for v, _ in items)
        return poner("categoria", 0.9, f"{dist} valor{'es' if dist != 1 else ''}, siempre letras" if solo_letras
                     else f"{dist} valor{'es' if dist != 1 else ''} repetido{'s' if dist != 1 else ''}")
    if pat and pat.encaje >= 0.85:
        if unico >= 0.95 and pat.piezas[-1].clase == "D" and not pat.piezas[-1].fija:
            return poner("ident", pat.encaje, f"correlativo · {fm.pct(pat.encaje)} encaja en {pat.texto}")
        return poner("patron", pat.encaje, f"{fm.pct(pat.encaje)} encaja en {pat.texto}")
    if pts["categoria"] >= 0.6 and pts["libre"] < 1.0 and f_mezcla < 0.5:
        return poner("categoria", 0.6, f"{dist} valores repetidos")
    if pts["libre"] >= 1.0 or "libre" in h:
        return poner("libre", 0.8, "frases")
    return poner("mixto", pts["mixto"], "cifras y palabras mezcladas" if f_mezcla >= 0.5 else "texto corto")


_RE_PALABRA_MIN = re.compile(r"(?<![\w])[a-záéíóúñü]{2,}(?![\w])")


def es_frase(v: str) -> bool:
    """Texto de frase: tres palabras o más y alguna en minúscula corriente («falta un palé»)."""
    return len(v.split()) >= 3 and bool(_RE_PALABRA_MIN.search(v))


def _correlativo(items) -> bool:
    try:
        nums = sorted(int(float(v)) for v, _ in items[:5000])
    except ValueError:
        return False
    return bool(nums) and nums[-1] - nums[0] <= 1.2 * len(nums)


def _txt_dec(f: fm.FormatoNum) -> str:
    if f.dec == 0:
        return "números enteros"
    return "decimales con punto" if f.dp == "." else "decimales con coma"


def _norm_sufijo(s: str) -> str:
    t = re.sub(r"[\s.]", "", s).upper()
    return {"SL": "S.L.", "SA": "S.A.", "SLU": "S.L.U.", "SAU": "S.A.U.", "SLL": "S.L.L.", "SCOOP": "S.Coop.",
            "CB": "C.B.", "SC": "S.C."}.get(t, s)


def _min_max(c: Columna) -> None:
    vals = [fm.leer_num(v, c.formato) for v, _ in c.items]
    vals = [x for x in vals if x is not None]
    if vals:
        c.minimo, c.maximo = min(vals), max(vals)


def textuales(c: Columna) -> bool:
    """Columnas en las que tiene sentido preguntar al detector."""
    return c.tipo in ("mixto", "libre", "categoria", "patron", "opdesc") and c.formato is None


def afinar_con_detector(c: Columna, trozos: dict[str, list]) -> None:
    """Con lo que el detector ha visto en una muestra de valores: una columna de texto corto cuyos
    valores son enteros nombres de persona o de empresa pasa a ese tipo; en las de texto, lo hallado
    explica la razón («frases; dentro hay personas y teléfonos»)."""
    vistos = [(v, n) for v, n in c.items if v in trozos]
    if not vistos:
        return
    total = sum(n for _, n in vistos)
    enteros: Counter = Counter()
    hallados: Counter = Counter()
    for v, n in vistos:
        tz = trozos[v]
        for ini, fin, t in tz:
            hallados[(v[ini:fin], tipo_tabla(t))] += n
        if len(tz) == 1 and tz[0][0] == 0 and tz[0][1] >= len(v.rstrip(" .")):
            enteros[tipo_tabla(tz[0][2])] += n
    if c.tipo in ("mixto", "categoria") and enteros:
        t, n = enteros.most_common(1)[0]
        if t in ("persona", "org") and n / total >= 0.6 and not (c.tipo == "categoria" and t == "org" and c.distintos <= 3):
            c.tipo, c.confianza = t, n / total
            c.razon = f"{fm.pct(n / total)} {'nombres de persona' if t == 'persona' else 'nombres de empresa'}"
            return
    if c.tipo in ("mixto", "libre", "opdesc"):
        tipos = Counter()
        for (v, t), n in hallados.items():
            tipos[t] += n
        c.hallados = [{"v": v, "t": t, "n": n} for (v, t), n in hallados.most_common(30)]
        if tipos and c.tipo != "opdesc":
            nombres = [NOMBRE_DATO.get(t, t) for t, _ in tipos.most_common(3)]
            lista = nombres[0] if len(nombres) == 1 else ", ".join(nombres[:-1]) + " y " + nombres[-1]
            if c.tipo == "libre":
                c.razon = f"frases; dentro hay {lista}"
            elif any(t in ("persona", "org", "lugar") for t in tipos):
                c.razon = "cantidades + nombres propios" if c.puntos.get("mixto", 0) > 0.75 else f"texto con {lista}"


# ----------------------------------------------------------------------------------- lo que no encaja

def no_encajan(c: Columna, maximo: int = 5) -> tuple[list[dict], int]:
    """Ejemplos de valores que no encajan en el tipo (con lo que se hará con ellos) y cuántas filas son."""
    malos: list[tuple[str, int, str]] = []
    t = c.tipo
    rx = c.patron.regex() if c.patron else None
    ff = c.extra.get("formato_fecha")
    orden = (c.fecha or {}).get("orden", "dmy")
    for v, n in c.items:
        nota = None
        if t == "patron":
            if rx and not rx.match(v):
                nota = "no encaja: se tapa entero"
        elif t == "ident":
            if rx and not rx.match(v):
                nota = "otro formato: se renumera igual" if re.search(r"\d$", v) else "no encaja: se tapa entero"
        elif t == "nif":
            cl, est = fm.clase_nif(v)
            if est == "falta":
                nota = "le falta el dígito de control: se tapa entero"
            elif est == "control":
                nota = "control no válido: se tapa entero"
            elif est == "no":
                nota = "no es un NIF: se tapa entero"
        elif t == "iban":
            if not fm.es_iban(v):
                nota = "control no válido: se tapa entero"
        elif t == "correo":
            if not fm.es_correo(v):
                nota = "no es un correo: se tapa entero"
        elif t == "telefono":
            if not fm.es_telefono(v):
                nota = "no parece un teléfono: se cambian sus cifras"
        elif t == "fecha":
            r = fm.leer_fecha(v, orden)
            if r is None:
                r2 = fm.leer_fecha(v, orden, excel=True)
                if r2:
                    nota = f"número de Excel: se lee como fecha ({fm.escribir_fecha(r2[0], ff or fm.FormatoFecha('dmy'))})"
                else:
                    nota = "no se entiende como fecha: se tapa si se cambian las fechas"
        elif t in NUMERICOS and c.formato:
            if fm.leer_num(v, c.formato, estricto=True) is None:
                x = fm.leer_num(v, c.formato)
                if x is not None:
                    nota = f"{_por_que(v, c.formato)}: se lee como {fm.escribir_num(x, c.formato)}"
                elif any(ch.isdigit() for ch in v):
                    nota = "no es una cifra: se tapa si se cambian las cifras"
                else:
                    nota = "sin cifras: se queda igual"
        elif t == "opdesc":
            if fm.partir_opdesc(v) is None:
                nota = "sin código: se tapa como descripción"
        if nota:
            malos.append((v, n, nota))
    total = sum(n for _, n, _ in malos)
    malos.sort(key=lambda x: -x[1])
    out = [{"valor": v, "filas": n, "nota": nota} for v, n, nota in malos[:maximo]]
    if c.vacios:
        out.append({"valor": "(vacío)", "filas": c.vacios,
                    "nota": f"en {fm.miles(c.vacios)} fila{'s' if c.vacios != 1 else ''}: se queda vacío"})
    return out, total


def _por_que(v: str, f: fm.FormatoNum) -> str:
    c = fm.trocear_cifra(v)
    if c and f.dp == "." and "," in c.cuerpo and "." not in c.cuerpo:
        return "coma decimal"
    if c and f.dp == "," and "." in c.cuerpo and "," not in c.cuerpo:
        return "punto decimal"
    if c and (c.pre.strip() != f.pre.strip() or c.suf.strip() != f.suf.strip()):
        return "otro símbolo" if (c.pre + c.suf).strip() else f"sin {(f.pre + f.suf).strip()}"
    return "otro formato"


# ----------------------------------------------------------------------------------- resumen para la pantalla

def a_dict(c: Columna, n_filas: int, respetar: set[str], cont_original: Counter | None = None) -> dict:
    tipo = c.tipo
    pref = prefijo_de(c.nombre, tipo)
    if tipo in NUMERICOS and c.formato and c.minimo is not None:
        resumen = f"de {fm.escribir_num(c.minimo, c.formato)} a {fm.escribir_num(c.maximo, c.formato)}"
    elif c.distintos and c.distintos == c.total and c.total > 1 and c.total >= 0.95 * n_filas:
        resumen = f"{fm.miles(c.distintos)} valores distintos (uno por fila)"
    else:
        resumen = f"{fm.miles(c.distintos)} valor{'es' if c.distintos != 1 else ''} distinto{'s' if c.distintos != 1 else ''}"
    malos, n_malos = no_encajan(c)
    valores = None
    if cont_original is not None:
        todos = Counter()
        for v, n in cont_original.items():
            if v.strip():
                todos[v.strip()] += n
        if len(todos) <= 50:
            valores = [[v, n] for v, n in todos.most_common()]
    regla, regla2 = regla_defecto(tipo)
    pref_cab = prefijo_de(c.nombre, "categoria")
    alternativas = sorted(((t, p) for t, p in c.puntos.items() if t != tipo and p >= 0.3), key=lambda x: -x[1])[:3]
    d = {
        "indice": c.indice, "letra": letra(c.indice), "nombre": c.nombre, "tipo": tipo,
        "tipo_nombre": TIPOS[tipo]["nombre"], "razon": c.razon, "confianza": round(c.confianza, 3),
        "alternativas": [{"tipo": t, "puntos": round(min(p, 1.0), 3)} for t, p in alternativas],
        "distintos": c.distintos, "filas": c.total, "vacios": c.vacios, "respetados": c.respetados,
        "resumen": resumen, "no_encajan": malos, "no_encajan_filas": n_malos,
        "valores": valores, "prefijo": pref,
        "prefijo_cabecera": pref_cab if pref_cab != TIPOS["categoria"]["prefijo"] else None,
        "patron": c.patron.a_dict() if c.patron and tipo in ("patron", "ident") else None,
        "patron_codigo": c.patron_codigo.a_dict() if c.patron_codigo else None,
        "prefijo_codigo": ("OP" if "operacion" in plegar(c.nombre) else "CODIGO") if tipo == "opdesc" else None,
        "formato": c.formato.a_dict() if c.formato else None,
        "formato_texto": None, "min": c.minimo, "max": c.maximo, "fecha": c.fecha,
        "hallados": c.hallados, "regla": regla, "regla2": regla2,
        "reglas_posibles": opciones(tipo, pref, c.distintos),
        "reglas_codigo": opciones(tipo, "CODIGO", cual="cod") if tipo == "opdesc" else None,
        "reglas_descripcion": opciones(tipo, pref, cual="desc") if tipo == "opdesc" else None,
        "mano_sugerido": _mano(c, tipo) if c.distintos < 10 else None,
    }
    if c.formato and tipo in NUMERICOS:
        ej = next((v for v, _ in c.items if fm.leer_num(v, c.formato, estricto=True) is not None), None)
        d["formato_texto"] = c.formato.texto(ej)
    # Para cambiar de tipo a mano: lo que haría falta de cada tipo, aunque no sea el elegido
    if c.patron and tipo not in ("patron", "ident"):
        d["patron_alternativo"] = c.patron.a_dict()
    if c.formato and tipo not in NUMERICOS:
        d["formato_alternativo"] = c.formato.a_dict()
    return d


def _mano(c: Columna, tipo: str) -> dict:
    base = "Tipo" if tipo == "porcentaje" else "Estado" if tipo == "sino" else \
        ((c.nombre.split() or ["Valor"])[0].capitalize() if c.nombre.strip() else "Valor")
    orden = sorted(c.items, key=lambda x: -x[1])
    return {v: f"{base} {i + 1}" for i, (v, _) in enumerate(orden)}


# ----------------------------------------------------------------------------------- columnas que van juntas

LIDER_SEGUIDOR = {
    "persona": {"correo", "telefono", "nif", "direccion", "iban"},
    "org": {"nif", "correo", "telefono", "direccion", "iban"},
    "patron": {"mixto", "libre", "opdesc"},
    "ident": {"mixto", "libre"},
}
PRIORIDAD_LIDER = {"nif": ["org", "persona"], "iban": ["org", "persona"], "direccion": ["org", "persona"],
                   "correo": ["persona", "org"], "telefono": ["persona", "org"]}
PRIORIDAD_DEFECTO = ["persona", "org", "patron", "ident"]


def candidatos_enlace(cols: list[Columna]) -> list[tuple[int, int]]:
    out = []
    for a in cols:
        for b in cols:
            if a is b or b.tipo not in LIDER_SEGUIDOR.get(a.tipo, ()):
                continue
            if a.distintos < 3 or b.distintos < 2 or b.distintos < 0.5 * a.distintos:
                continue
            if a.distintos >= 0.95 * max(a.total, 1) and a.tipo in ("ident",):
                continue
            out.append((a.indice, b.indice))
    return out


def texto_enlace(a: Columna, b: Columna) -> str:
    if a.tipo in ("patron", "ident"):
        lider = "cada código"
    elif a.tipo == "persona":
        lider = "cada persona"
    else:
        lider = f"cada {a.nombre.strip().lower() or 'empresa'}"
    seg = {"mixto": "la misma descripción", "libre": "el mismo texto", "opdesc": "la misma operación",
           "nif": f"el mismo {b.nombre.strip() or 'NIF'}", "correo": "el mismo correo", "telefono": "el mismo teléfono",
           "direccion": "la misma dirección", "iban": "la misma cuenta"}[b.tipo]
    return f"{lider} tiene siempre {seg}"


def elegir_enlaces(cols: list[Columna], pares: dict[tuple[int, int], Counter]) -> list[dict]:
    """De los pares contados, los que son dependencia funcional (≥ 98 % de filas): un valor de la
    columna que manda va siempre con el mismo valor de la otra. Cada columna sigue a una como mucho."""
    elegidos: dict[int, tuple] = {}
    for (ia, ib), cont in pares.items():
        por_a: dict[str, Counter] = {}
        for (va, vb), n in cont.items():
            por_a.setdefault(va, Counter())[vb] += n
        total = sum(cont.values())
        if not total:
            continue
        buenos = sum(c.most_common(1)[0][1] for c in por_a.values())
        prop = buenos / total
        if prop < 0.98:
            continue
        a, b = cols[ia], cols[ib]
        # Manda la columna con un número de valores más parecido (proveedor 87 ↔ CIF 87 antes que
        # responsable 112 -> CIF 87); a igualdad, la empresa para el CIF y la persona para el correo.
        cerca = round(abs(a.distintos - b.distintos) / max(a.distintos, b.distintos, 1), 2)
        orden = PRIORIDAD_LIDER.get(b.tipo, PRIORIDAD_DEFECTO)
        clave = (cerca, orden.index(a.tipo) if a.tipo in orden else 9, -prop)
        if ib not in elegidos or clave < elegidos[ib][0]:
            elegidos[ib] = (clave, ia, prop)
    out = []
    for ib, (_, ia, prop) in sorted(elegidos.items(), key=lambda x: (x[1][1], x[0])):
        out.append({"a": ia, "b": ib, "texto": texto_enlace(cols[ia], cols[ib]), "proporcion": round(prop, 4)})
    return out
