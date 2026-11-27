"""API del módulo de tablas: analizar, previsualizar y anonimizar un CSV. Contrato en
docs/contrato-tablas.md."""

from __future__ import annotations

import hashlib
import re
import secrets
from collections import Counter
from itertools import islice
from typing import Iterator

from ..nucleo.nombres import plegar
from . import formatos as fm
from . import lectura, perfil
from .catalogo import CORTO, NUMERICOS, TIPOS, nombre_propio, opciones, prefijo_propio, regla_defecto, tipo_propio
from .detectores import Detector, detector_reglas
from .expresion import ErrorExpresion
from .expresion import analizar as analizar_expresion
from .reglas import FX_DEFECTO, Motor, reglas_columnas, validar

VERSION = 1
FILAS_VISTA = 15
TROZO = 5000
MUESTRA_DETECTOR = 200


def _huella(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def _rellenar(fila: list[str], n: int) -> list[str]:
    return fila if len(fila) >= n else fila + [""] * (n - len(fila))


def _hay_texto(v: str) -> bool:
    return any(ch.isalpha() for ch in v)


def clave_columna(nombres: list[str], i: int) -> str | None:
    """Con qué se recuerda el tipo propio de una columna en otros archivos: su cabecera, sin
    mayúsculas, tildes ni signos («Proyecto», «PROYECTO.» -> «proyecto»). Una columna sin nombre se
    recuerda por su posición y las cabeceras de sus vecinas («#3|codigo|horas»); si tampoco tienen
    nombre, no se recuerda (None)."""
    def norm(h: str) -> str:
        return " ".join(re.sub(r"[^\w%€]+", " ", plegar(h or "")).split())
    if not 0 <= i < len(nombres):
        return None
    propia = norm(nombres[i])
    if propia:
        return propia
    izq = norm(nombres[i - 1]) if i > 0 else ""
    der = norm(nombres[i + 1]) if i + 1 < len(nombres) else ""
    return f"#{i}|{izq}|{der}" if izq or der else None


def analizar(contenido: bytes, nombre: str = "tabla.csv", detector: Detector | None = None,
             fila_cabecera: int | None = None, semilla: str | None = None,
             recordados: dict[str, str] | None = None) -> dict:
    """Lee el CSV entero una vez (dos si hay columnas que pueden ir juntas) y devuelve el análisis:
    formato del archivo, cabecera, tipo y formato de cada columna, enlaces, valores que se
    respetan, primeras filas y reglas por defecto. `fila_cabecera` (desde 1) fuerza la cabecera.
    `recordados`: clave de columna (clave_columna) -> nombre de un tipo propio que la usuaria le
    puso a una columna así en otro archivo; esa columna sale ya con ese tipo («recordado»)."""
    detector = detector or detector_reglas
    formato = lectura.detectar_formato(contenido)
    primeras = list(islice(lectura.filas(contenido, formato), 12))
    if not primeras:
        raise ValueError("El archivo está vacío.")
    largos = Counter(len(f) for f in primeras)
    ncols = max(max(largos, key=lambda n: (largos[n], n)), 1)
    detectada = lectura.detectar_cabecera(primeras, ncols)
    cab = detectada if not fila_cabecera else max(0, min(int(fila_cabecera) - 1, len(primeras) - 1))
    cabecera = _rellenar(primeras[cab], ncols)
    ncols = max(ncols, len(cabecera))
    cabecera = [h.strip() for h in cabecera[:ncols]]

    # 1.ª pasada: valores distintos con sus recuentos, columna a columna
    contadores = [Counter() for _ in range(ncols)]
    vista: list[list[str]] = []
    n_filas = 0
    filas_it = lectura.filas(contenido, formato)
    titulo = [next(filas_it) for _ in range(cab)]
    next(filas_it, None)
    while True:
        trozo = [_rellenar(f, ncols) for f in islice(filas_it, TROZO)]
        if not trozo:
            break
        if len(vista) < FILAS_VISTA:
            vista.extend(trozo[: FILAS_VISTA - len(vista)])
        n_filas += len(trozo)
        for i, col in enumerate(zip(*trozo)):
            if i < ncols:
                contadores[i].update(col)

    respetar = sorted({v.strip() for c in contadores for v in c if perfil.es_total(v)})
    resp = set(respetar)
    cols = [perfil.preparar(i, cabecera[i], contadores[i], resp) for i in range(ncols)]
    for c in cols:
        perfil.clasificar(c)

    # Detector: una sola llamada con todos los valores distintos que hace falta mirar
    mirar: dict[str, None] = {}
    for fila in titulo:
        for v in fila:
            if _hay_texto(v):
                mirar[v.strip()] = None
    for fila in vista:
        for v in fila:
            if _hay_texto(v) and v.strip() not in resp:
                mirar[v.strip()] = None
    for c in cols:
        if perfil.textuales(c) or c.tipo in ("mixto", "libre"):
            for v, _ in sorted(c.items, key=lambda x: -x[1])[:MUESTRA_DETECTOR]:
                if _hay_texto(v):
                    mirar[v] = None
    valores = list(mirar)
    trozos = dict(zip(valores, (sorted(tuple(x) for x in t) for t in detector(valores)))) if valores else {}
    for c in cols:
        perfil.afinar_con_detector(c, trozos)

    # 2.ª pasada (si hace falta): columnas que van juntas
    candidatos = perfil.candidatos_enlace(cols)
    enlaces: list[dict] = []
    if candidatos:
        pares = {p: Counter() for p in candidatos}
        filas_it = lectura.filas(contenido, formato)
        for _ in islice(filas_it, cab + 1):
            pass
        while True:
            trozo = [_rellenar(f, ncols) for f in islice(filas_it, TROZO)]
            if not trozo:
                break
            columnas = list(zip(*trozo))
            for (a, b), cont in pares.items():
                cont.update(zip(columnas[a], columnas[b]))
        limpios = {}
        for p, cont in pares.items():
            lim = Counter()
            for (va, vb), n in cont.items():
                va, vb = va.strip(), vb.strip()
                if va and vb and va not in resp and vb not in resp:
                    lim[(va, vb)] += n
            limpios[p] = lim
        enlaces = perfil.elegir_enlaces(cols, limpios)

    columnas_d = [perfil.a_dict(c, n_filas, resp, contadores[c.indice]) for c in cols]
    for c in columnas_d:
        c["recordado"] = None
        k = clave_columna(cabecera, c["indice"]) if recordados else None
        if k and k in recordados and nombre_propio(tipo_propio(recordados[k])):
            c["recordado"] = tipo_propio(recordados[k])
    notas = lectura.notas_cabecera(primeras, ncols, detectada)
    nom_cod = lectura.NOMBRES_CODIFICACION.get(formato.codificacion, formato.codificacion)
    meta = [f"{fm.miles(n_filas)} fila{'s' if n_filas != 1 else ''}", f"{ncols} columna{'s' if ncols != 1 else ''}",
            f"separador {lectura.NOMBRE_SEPARADOR.get(formato.separador, formato.separador)}", nom_cod]
    analisis = {
        "version": VERSION,
        "archivo": {"nombre": nombre, "bytes": len(contenido), "huella": _huella(contenido), "filas": n_filas,
                    "columnas": ncols, "formato": formato.a_dict(), "codificacion_nombre": nom_cod, "meta": meta,
                    "nombre_salida": _nombre_salida(nombre)},
        "cabecera": {"fila": cab + 1, "detectada": detectada + 1, "nota": notas.get(cab + 1, ""),
                     "notas": {str(k): v for k, v in notas.items()}, "opciones": sorted(notas)},
        "columnas": columnas_d,
        "enlaces": enlaces,
        "respetar": respetar,
        "vista_previa": {"titulo": titulo, "cabecera": primeras[cab], "filas": vista, "primera_fila": cab + 2},
        "semilla": semilla or secrets.token_hex(8),
        "trozos": {v: [list(x) for x in t] for v, t in trozos.items()},
    }
    analisis["reglas"] = reglas_por_defecto(analisis)
    return analisis


def _nombre_salida(nombre: str) -> str:
    """Como en documentos: «horas por operación (anonimizado).csv»."""
    base = nombre[:-4] if nombre.lower().endswith(".csv") else nombre
    return f"{base.strip() or 'Tabla'} (anonimizado).csv"


def reglas_por_defecto(analisis: dict) -> dict:
    """Las del tipo detectado de cada columna; si la columna tiene un tipo propio recordado, ese."""
    def col(c: dict) -> dict:
        if c.get("recordado"):
            return {"tipo": c["recordado"], "regla": regla_defecto(c["recordado"])[0], "regla2": None}
        return {"tipo": c["tipo"], "regla": c["regla"], "regla2": c.get("regla2")}
    return {
        "respetar": list(analisis.get("respetar", [])),
        "no_tapar": [],
        "enlaces": [True] * len(analisis.get("enlaces", [])),
        "columnas": [col(c) for c in analisis["columnas"]],
    }


# ----------------------------------------------------------------------------------- vista previa

def _celda(ps) -> dict:
    real = "".join(r for r, _, _ in ps)
    if all(s is None for _, s, _ in ps):
        return {"r": real}
    d = {"r": real, "s": "".join(s if s is not None else r for r, s, _ in ps)}
    if len(ps) > 1:
        d["partes"] = [{"r": r, **({"s": s, "t": t} if s is not None else {})} for r, s, t in ps]
    else:
        d["t"] = ps[0][2]
    return d


def _reglas_seguras(analisis: dict, reglas: dict | None, viaje: str) -> tuple[dict, dict[int, str], dict[int, str]]:
    """Las reglas con las que se puede pintar ya: lo que tiene un error se queda «tal cual» (con
    su error) y Aleatorio con ida y vuelta pasa a factor (con un aviso), como en la maqueta."""
    reglas = dict(reglas or analisis.get("reglas") or {})
    cols = reglas_columnas(analisis, reglas)
    errores: dict[int, str] = {}
    avisos: dict[int, str] = {}
    for e in validar(analisis, {**reglas, "columnas": cols}, viaje):
        i = e["columna"]
        if i is None:
            continue
        if cols[i].get("regla") == "aleatorio" and viaje == "vuelta":
            cols[i] = {**cols[i], "regla": "factor"}
            avisos[i] = "Con «Ida y vuelta» no vale Aleatorio: ahora se multiplica por un factor oculto."
        else:
            errores[i] = e["error"]
            cols[i] = {**cols[i], "regla": "tal", "regla2": "tal" if cols[i].get("tipo") == "opdesc" else None}
    reglas["columnas"] = cols
    return reglas, errores, avisos


def previsualizar(analisis: dict, reglas: dict | None = None, viaje: str = "ida", detector: Detector | None = None,
                  codigo: str | None = None) -> dict:
    """Las primeras filas como quedarán (y lo que cambia de cada una), sin leer el archivo."""
    reglas_ok, errores, avisos = _reglas_seguras(analisis, reglas, viaje)
    m = Motor(analisis, reglas_ok, analisis["semilla"], viaje, _trozos(analisis), detector, codigo)
    vp = analisis["vista_previa"]
    titulo = [[_celda(ps) for ps in m.titulo(f)] for f in vp["titulo"]]
    filas = []
    for k, f in enumerate(vp["filas"]):
        n = vp["primera_fila"] + k
        filas.append({"n": n, "celdas": [_celda(ps) for ps in m.partes_fila(f, n)]})
    cols = []
    for c in m.cols:
        d: dict = {"indice": c.i, "tipo": c.tipo, "regla": c.regla, "regla2": c.regla2, "cambia": c.cambia,
                   "corto": CORTO.get(c.regla2 if c.regla == "tal" and c.regla2 else c.regla, c.regla),
                   "lider": c.lider, "error": errores.get(c.i), "aviso": avisos.get(c.i)}
        ej = next(((k, f) for k, f in enumerate(vp["filas"])
                   if c.i < len(f) and f[c.i].strip() and f[c.i].strip() not in m.respetar), None)
        ej_var = "…"
        if ej:
            k, f = ej
            ps = filas[k]["celdas"][c.i]
            d["ejemplo"] = {"de": f[c.i], "a": ps.get("s")}
            if c.tipo == "opdesc" and ps.get("partes"):      # el código, sin la descripción
                p0 = ps["partes"][0]
                ej_var = p0.get("s", p0["r"])
            elif ps.get("s"):
                ej_var = ps["s"]
        else:
            d["ejemplo"] = None
        if c.tipo in NUMERICOS and c.regla == "funcion":
            muestras = []
            for f in vp["filas"]:
                v = f[c.i] if c.i < len(f) else ""
                if v and fm.leer_num(v, c.formato) is not None and v not in [x[0] for x in muestras]:
                    muestras.append([v, c.aplicar(v, f, 0)])
                if len(muestras) >= 3:
                    break
            d["muestras"] = muestras
            if c.fx and c.fx.aviso:
                d["aviso"] = c.fx.aviso
            elif c.fx and viaje == "vuelta" and not c.fx.invertible:
                d["aviso"] = "Esta función no se puede deshacer: al restaurar, estas cifras se quedarán como vengan."
        distintos = analisis["columnas"][c.i].get("distintos")
        if c.tipo == "opdesc":
            d["opciones_codigo"] = opciones(c.tipo, c.pref_cod, cual="cod", ejemplo=ej_var,
                                            viaje=viaje, codigo=codigo)
            d["opciones_descripcion"] = opciones(c.tipo, c.pref, cual="desc", viaje=viaje, codigo=codigo)
        else:
            d["opciones"] = opciones(c.tipo, c.pref, distintos, ejemplo=ej_var,
                                     viaje=viaje, codigo=codigo)
        cols.append(d)
    return {
        "titulo": titulo,
        "cabecera": vp["cabecera"],
        "filas": filas,
        "columnas": cols,
        "cambian": sum(1 for c in m.cols if c.cambia),
        "total_columnas": len(m.cols),
        "errores": [{"columna": i, "error": e} for i, e in sorted(errores.items())],
    }


def _trozos(analisis: dict) -> dict[str, list]:
    return {v: [tuple(x) for x in t] for v, t in (analisis.get("trozos") or {}).items()}


# ----------------------------------------------------------------------------------- anonimizar

def anonimizar(contenido: bytes, analisis: dict, reglas: dict | None = None, viaje: str = "ida",
               semilla: str | None = None, detector: Detector | None = None) -> Iterator[bytes]:
    """El CSV anonimizado, a trozos de bytes (mismo formato que el original). Comprueba las reglas
    y pasa el detector antes de devolver el primer trozo: si algo falla, lanza ValueError aquí."""
    if viaje != "ida":
        raise ValueError("Con tablas, por ahora solo hay viaje de solo ida.")
    if analisis.get("archivo", {}).get("huella") not in (None, _huella(contenido)):
        raise ValueError("El archivo no es el que se analizó.")
    reglas = reglas if reglas is not None else analisis.get("reglas") or {}
    errores = validar(analisis, reglas, viaje)
    if errores:
        e = errores[0]
        col = analisis["columnas"][e["columna"]] if e["columna"] is not None else None
        donde = f"Columna {col['letra']}{' (' + col['nombre'] + ')' if col and col['nombre'] else ''}: " if col else ""
        raise ValueError(donde + e["error"])
    detector = detector or detector_reglas
    formato = lectura.FormatoCSV.de_dict(analisis["archivo"]["formato"])
    cab = analisis["cabecera"]["fila"] - 1
    m = Motor(analisis, reglas, semilla or analisis["semilla"], viaje, _trozos(analisis), detector)

    # Pasada previa: los textos en los que hay que buscar, una vez por valor distinto
    buscar = [c.i for c in m.cols if (c.tipo in ("mixto", "libre") and c.regla == "buscar")
              or (c.tipo == "opdesc" and c.regla2 == "buscar")]
    if buscar:
        pendientes: dict[str, None] = {}
        it = lectura.filas(contenido, formato)
        for _ in islice(it, cab + 1):
            pass
        for fila in it:
            for i in buscar:
                if i < len(fila):
                    v = fila[i].strip()
                    if m.cols[i].tipo == "opdesc":
                        t = fm.partir_opdesc(v)
                        v = t[2] if t else v
                    if v and v not in m.trozos and _hay_texto(v):
                        pendientes[v] = None
        lista = list(pendientes)
        if lista:
            for v, t in zip(lista, detector(lista)):
                m.trozos[v] = [tuple(x) for x in t]
    return lectura.escribir(_filas_salida(contenido, formato, cab, m), formato)


def _filas_salida(contenido: bytes, formato: lectura.FormatoCSV, cab: int, m: Motor) -> Iterator[list[str]]:
    it = lectura.filas(contenido, formato)
    for _ in range(cab):
        fila = next(it, None)
        if fila is None:
            return
        yield ["".join(s if s is not None else r for r, s, _ in ps) for ps in m.titulo(fila)]
    fila = next(it, None)
    if fila is None:
        return
    yield fila
    n = cab + 2
    for fila in it:
        yield m.fila(fila, n)
        n += 1


def anonimizar_bytes(contenido: bytes, analisis: dict, reglas: dict | None = None, viaje: str = "ida",
                     semilla: str | None = None, detector: Detector | None = None) -> bytes:
    return b"".join(anonimizar(contenido, analisis, reglas, viaje, semilla, detector))


def tipo_propio_catalogo(nombre: str) -> dict:
    """Un tipo propio como sale en el catálogo: {"id": "propio:Proyecto", "nombre", "prefijo", "reglas", …}."""
    t = tipo_propio(nombre)
    n = nombre_propio(t) or nombre
    return {"id": t, "nombre": n, "prefijo": prefijo_propio(n), "propio": True,
            "reglas": opciones(t, distintos=0), "defecto": regla_defecto(t)[0]}


def catalogo(propios: list[str] | None = None) -> dict:
    """Tipos y reglas para la pantalla (el menú de tipos y los textos cortos). `propios`: los
    nombres de los tipos que se ha creado la usuaria; van también en «tipos» (con "propio": true)
    y, en orden, en «propios»."""
    tipos = {k: {**v, "reglas": opciones(k, distintos=0), "defecto": regla_defecto(k)[0]} for k, v in TIPOS.items()}
    ids = []
    for n in propios or []:
        if nombre_propio(tipo_propio(n)):
            d = tipo_propio_catalogo(n)
            tipos[d.pop("id")] = d
            ids.append(tipo_propio(n))
    return {"tipos": tipos, "propios": ids, "corto": CORTO, "funcion_defecto": FX_DEFECTO}


def probar_funcion(texto: str) -> dict:
    """Para el campo f(x) de la pantalla: {"ok": True, "aviso", "invertible"} o {"ok": False, "error"}."""
    try:
        e = analizar_expresion(texto)
    except ErrorExpresion as err:
        return {"ok": False, "error": str(err)}
    return {"ok": True, "aviso": e.aviso, "invertible": e.invertible}
