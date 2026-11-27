"""Tipos de columna y reglas de cada tipo (los mismos ids que la maqueta, mockup/tablas/maqueta.js).

La primera regla de cada tipo es la de por defecto. «mano» (cambiar cada valor a mano) se añade a
cualquier tipo salvo «opdesc» cuando la columna tiene menos de 10 valores distintos.
"""

from __future__ import annotations

import re
import unicodedata

TIPOS: dict[str, dict] = {
    "patron": {"nombre": "Código con patrón", "prefijo": "CODIGO"},
    "ident": {"nombre": "Identificador (UUID, correlativo)", "prefijo": "ID"},
    "persona": {"nombre": "Persona", "prefijo": "PERSONA"},
    "org": {"nombre": "Organización (cliente/proveedor)", "prefijo": "ORGANIZACION"},
    "nif": {"nombre": "NIF/CIF/NIE", "prefijo": "NIF"},
    "iban": {"nombre": "IBAN", "prefijo": "IBAN"},
    "correo": {"nombre": "Correo", "prefijo": "CORREO"},
    "telefono": {"nombre": "Teléfono", "prefijo": "TELEFONO"},
    "direccion": {"nombre": "Dirección / Código postal / Ciudad", "prefijo": "DIRECCION"},
    "fecha": {"nombre": "Fecha", "prefijo": "FECHA"},
    "importe": {"nombre": "Importe (moneda)", "prefijo": "IMPORTE"},
    "porcentaje": {"nombre": "Porcentaje", "prefijo": "PORCENTAJE"},
    "cifra": {"nombre": "Cifra (horas, cantidades)", "prefijo": "CIFRA"},
    "categoria": {"nombre": "Categoría", "prefijo": "VALOR"},
    "sino": {"nombre": "Sí/No", "prefijo": "VALOR"},
    "mixto": {"nombre": "Texto mixto", "prefijo": "DESCRIPCION"},
    "opdesc": {"nombre": "Código + descripción", "prefijo": "OPERACION"},
    "libre": {"nombre": "Texto libre", "prefijo": "TEXTO"},
}

NUMERICOS = ("importe", "porcentaje", "cifra")

# Tipos propios: los que se inventa la usuaria («Proyecto»). El id lleva el nombre dentro
# («propio:Proyecto»), así que una regla se entiende sola, aunque el tipo se borre de la lista guardada.
PROPIO = "propio:"
MAX_NOMBRE_PROPIO = 40


def limpiar_nombre(nombre: str) -> str:
    """Sin caracteres de control y con los espacios juntos: «  Centro   de coste » -> «Centro de coste»."""
    s = "".join(c if unicodedata.category(c)[0] != "C" else " " for c in str(nombre))
    return " ".join(s.split())


def prefijo_propio(nombre: str) -> str:
    """Prefijo de las etiquetas de un tipo propio: mayúsculas, sin tildes, espacios -> «_».
    «Centro de coste» -> CENTRO_DE_COSTE. Vacío si no hay letras ni cifras. Dos nombres con el
    mismo prefijo son el mismo tipo (no se distinguen por mayúsculas ni tildes)."""
    s = "".join(c for c in unicodedata.normalize("NFD", limpiar_nombre(nombre)) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Z0-9]+", "_", s.upper()).strip("_")


def es_propio(tipo) -> bool:
    return isinstance(tipo, str) and tipo.startswith(PROPIO)


def nombre_propio(tipo) -> str | None:
    """El nombre de un tipo propio («propio:Proyecto» -> «Proyecto»); None si no lo es o no vale."""
    if not es_propio(tipo):
        return None
    n = limpiar_nombre(tipo[len(PROPIO):])
    return n if n and len(n) <= MAX_NOMBRE_PROPIO and prefijo_propio(n) else None


def tipo_propio(nombre: str) -> str:
    return PROPIO + limpiar_nombre(nombre)


def info_tipo(tipo) -> dict | None:
    """{"nombre", "prefijo"} de un tipo del catálogo o de un tipo propio válido; None si no existe."""
    if tipo in TIPOS:
        return TIPOS[tipo]
    n = nombre_propio(tipo)
    return {"nombre": n, "prefijo": prefijo_propio(n), "propio": True} if n else None

# Texto corto de cada regla (la etiqueta pequeña bajo el nombre de la columna en la rejilla)
CORTO = {
    "var": "parte variable", "renum": "renumerado", "ent": "entero", "tal": "tal cual", "buscar": "datos dentro",
    "etq": "etiqueta", "inv": "inventado", "ini": "iniciales", "coh": "inventado", "dom": "solo dominio",
    "factor": "× factor", "rangos": "rangos", "tapar": "tapada", "desp": "desplazada", "mes": "mes y año",
    "anio": "solo año", "funcion": "f(x)", "aleatorio": "aleatorio", "mano": "a mano",
}

TRAMOS = {
    "cifra": "0–1, 1–5, 5–10, 10–25, 25–50, 50 o más",
    "importe": "0–100 €, 100–1.000 €, 1.000–10.000 €, más de 10.000 €",
    "porcentaje": "0–5 %, 5–15 %, 15 % o más",
}

_TAL = {"v": "tal", "t": "Dejar tal cual", "d": "Se queda como está."}


def _etq(p: str, d: str = "Cada valor distinto pasa a una etiqueta numerada.") -> dict:
    return {"v": "etq", "t": f"Etiqueta → {p}", "d": d}


def _ent(p: str, d: str = "El valor entero pasa a una etiqueta numerada.") -> dict:
    return {"v": "ent", "t": f"Entero → {p}", "d": d}


def opciones(tipo: str, prefijo: str | None = None, distintos: int | None = None, ejemplo: str = "…",
             cual: str = "", viaje: str = "ida", codigo: str | None = None) -> list[dict]:
    """Reglas que se pueden elegir para una columna, en orden (la primera es la de por defecto).
    `cual`: «cod» o «desc» para las dos partes de una columna «opdesc». `ejemplo`: cómo quedaría
    el primer valor (para el texto de «Solo la parte variable → PR-8203»)."""
    pre = f"{codigo}-" if codigo and viaje == "vuelta" else ""
    pref = prefijo or (info_tipo(tipo) or {}).get("prefijo", "VALOR")
    p = f"[{pre}{pref}_1]"
    clave = "patron" if cual == "cod" else "desc" if cual == "desc" else ("propio" if es_propio(tipo) else tipo)
    lista: list[dict]
    if clave == "propio":
        nom = nombre_propio(tipo) or "Valor"
        lista = [_etq(p, "Cada valor distinto pasa a una etiqueta numerada; el mismo valor, siempre la misma."),
                 {"v": "inv", "t": f"Nombre inventado → {nom} 1",
                  "d": f"{nom} 1, {nom} 2…: se lee mejor que una etiqueta. El mismo valor, siempre el mismo."},
                 _TAL]
    elif clave == "patron":
        lista = [{"v": "var", "t": f"Solo la parte variable → {ejemplo}",
                  "d": "Mismo formato: cambian las piezas variables y las fijas se quedan."}, _ent(p), _TAL]
    elif clave == "desc":
        lista = [_etq(p, "La misma descripción, siempre la misma etiqueta."),
                 {"v": "buscar", "t": "Buscar datos dentro", "d": "Se tapan solo los nombres que aparezcan."},
                 {**_TAL, "d": "Nombres de operaciones: irían tal cual a la IA."}]
    elif clave == "ident":
        lista = [{"v": "renum", "t": f"Renumerar → {ejemplo}",
                  "d": "Mismo formato y prefijo; el número pasa a 1, 2, 3… por orden de aparición."}, _ent(p), _TAL]
    elif clave == "persona":
        lista = [{"v": "inv", "t": "Nombre inventado",
                  "d": "La misma persona, siempre el mismo nombre inventado, también dentro de los textos."},
                 _etq(f"[{pre}PERSONA_1]"),
                 {"v": "ini", "t": "Iniciales → M. G.", "d": "Poco seguro si hay pocas personas: se las reconoce."}, _TAL]
    elif clave == "org":
        lista = [{"v": "inv", "t": "Nombre inventado → Empresa Alfa",
                  "d": "Conserva la forma (S.L., S.A.). La misma empresa, siempre el mismo nombre."}, _etq(p), _TAL]
    elif clave == "nif":
        lista = [{"v": "inv", "t": "Inventado válido (misma letra)",
                  "d": "Misma letra inicial y control correcto: pasa las validaciones."}, _etq(p), _TAL]
    elif clave == "iban":
        lista = [{"v": "inv", "t": "Inventado válido (mismo país)",
                  "d": "Cuenta inventada con sus dígitos de control correctos."}, _etq(p), _TAL]
    elif clave == "correo":
        lista = [{"v": "coh", "t": "Inventado coherente con el nombre",
                  "d": "nombre.apellido inventados y el dominio de la empresa inventada."}, _etq(p),
                 {"v": "dom", "t": "Solo el dominio se queda", "d": "Se tapa el usuario; el dominio dice de qué empresa es."},
                 _TAL]
    elif clave == "telefono":
        lista = [{"v": "inv", "t": "Inventado (mismo formato)",
                  "d": "Mismo prefijo y espacios; el resto de cifras, inventadas."}, _etq(p), _TAL]
    elif clave == "direccion":
        lista = [_etq(p), {"v": "inv", "t": "Inventada (C/ de los Almendros 7)",
                           "d": "Direcciones inventadas; la misma, siempre igual."}, _TAL]
    elif clave == "fecha":
        lista = [{**_TAL, "t": "Tal cual", "d": "Las fechas van como están."},
                 {"v": "desp", "t": "Desplazar N días ocultos",
                  "d": "Todas se mueven los mismos días: se mantienen los intervalos. N no sale en el archivo."},
                 {"v": "mes", "t": "Solo mes y año", "d": "03/02/2025 → 02/2025."},
                 {"v": "anio", "t": "Solo año", "d": "03/02/2025 → 2025."}]
    elif clave in NUMERICOS:
        vuelta = viaje == "vuelta"
        lista = [{**_TAL, "d": "Van como están."},
                 {"v": "factor", "t": "Multiplicar por un factor oculto",
                  "d": "Mantiene proporciones y sumas. El factor no sale en el archivo."},
                 {"v": "funcion", "t": "Función personalizada",
                  "d": "Tú pones la cuenta. El resultado sale con el formato de la columna."},
                 {"v": "rangos", "t": "Pasar a rangos", "d": f"Cada cifra pasa a su tramo: {TRAMOS[clave]}."},
                 {"v": "tapar", "t": "Tapar", "d": f"Ninguna sale: todas pasan a [{pre}{TIPOS[clave]['prefijo']}]."},
                 {"v": "aleatorio", "t": "Aleatorio (solo con viaje de solo ida)" if vuelta else "Aleatorio",
                  "dis": vuelta, "d": "Las filas de totales dejarán de cuadrar con sus partes."}]
    elif clave == "categoria":
        lista = [{**_TAL, "d": "Pocos valores, no parecen datos sensibles."}, _etq(p)]
    elif clave == "sino":
        lista = [{**_TAL, "d": "Sí y No no dicen nada de nadie."}, _etq(p)]
    elif clave == "mixto":
        lista = [{"v": "buscar", "t": "Buscar datos dentro",
                  "d": "Se tapan solo los nombres; cantidades y tipo se quedan."},
                 _ent(f"[{pre}DESCRIPCION_1]", "Toda la descripción pasa a una etiqueta: la IA no verá cantidades ni tipo."),
                 {**_TAL, "d": "Se queda como está: los nombres que haya irían a la IA."}]
    elif clave == "libre":
        lista = [{"v": "buscar", "t": "Buscar datos dentro",
                  "d": "Se tapan las personas, teléfonos, correos… que aparezcan; el resto se queda."}, _ent(p),
                 {**_TAL, "d": "Se queda como está: lo que haya dentro iría a la IA."}]
    elif clave == "opdesc":
        lista = [{"v": "var", "t": "Código y descripción por separado", "d": "Ver «Código» y «Descripción»."}]
    else:
        lista = [_TAL]
    if not cual and tipo != "opdesc" and distintos is not None and distintos < 10:
        lista.append({"v": "mano", "t": "Cambiar cada valor a mano",
                      "d": "Escribe por qué se cambia cada valor; vacío = se queda igual."})
    return lista


def reglas_validas(tipo: str, cual: str = "") -> set[str]:
    return {o["v"] for o in opciones(tipo, distintos=0, cual=cual)}


def regla_defecto(tipo: str) -> tuple[str, str | None]:
    """(regla, regla de la descripción). Solo «opdesc» tiene la segunda."""
    if tipo == "opdesc":
        return "var", "etq"
    return opciones(tipo)[0]["v"], None
