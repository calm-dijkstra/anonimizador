"""Pieza D: la estructura de un documento, para pintarlo como en Word en la vista previa.

Todo el texto va como posiciones ``[inicio, fin)`` sobre el texto que da ``documentos.leer`` de
ese mismo fichero; la estructura solo añade formato y forma (párrafos, tablas, listas, revisiones,
comentarios), nunca texto propio. Así las marcas que la página ya pinta por posiciones (datos
detectados, restaurados, avisos) se superponen sin más. El esquema está en docs/contrato.md.

Invariante (lo comprueba test_estructura.py): cada carácter del texto leído que es del documento
está cubierto por exactamente un trozo de texto de la estructura; quedan fuera solo los
separadores (entre bloques, celdas y filas, y los saltos de línea de un texto plano) y los rótulos
de las secciones de texto tachado y comentarios.

Se entra por ``documentos.leer_con_estructura``, ``documentos.estructura`` y
``documentos.estructura_de_texto``.
"""

from __future__ import annotations

import re
from typing import Any

from docx.oxml.ns import qn
from lxml import etree

from . import documentos as D

_NS_W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
_NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_NS_WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
_NS_V = "urn:schemas-microsoft-com:vml"
_W_VAL, _W_ID = qn("w:val"), qn("w:id")
_PPR, _RPR, _TBLPR, _TRPR, _TCPR = (qn(x) for x in ("w:pPr", "w:rPr", "w:tblPr", "w:trPr", "w:tcPr"))
_HIPERVINCULO = qn("w:hyperlink")
_CRS, _CRE, _CREF = qn("w:commentRangeStart"), qn("w:commentRangeEnd"), qn("w:commentReference")
_REVISION = {qn("w:ins"): "insercion", qn("w:del"): "borrado",
             qn("w:moveTo"): "movido_a", qn("w:moveFrom"): "movido_desde"}
_FORMULA = {f"{{{D._NS_MATH}}}oMath", f"{{{D._NS_MATH}}}oMathPara"}

ALINEACION = {"left": "izquierda", "start": "izquierda", "center": "centro", "right": "derecha",
              "end": "derecha", "both": "justificado", "distribute": "justificado"}
RESALTADO = {  # colores de resaltado de Word (w:highlight) en hexadecimal
    "yellow": "FFFF00", "green": "00FF00", "cyan": "00FFFF", "magenta": "FF00FF", "blue": "0000FF",
    "red": "FF0000", "darkBlue": "000080", "darkCyan": "008080", "darkGreen": "008000",
    "darkMagenta": "800080", "darkRed": "800000", "darkYellow": "808000", "darkGray": "808080",
    "lightGray": "C0C0C0", "black": "000000", "white": "FFFFFF",
}
_ACTIVABLES = {qn("w:b"): "negrita", qn("w:i"): "cursiva", qn("w:strike"): "tachado",
               qn("w:dstrike"): "doble_tachado", qn("w:caps"): "mayusculas",
               qn("w:smallCaps"): "versalitas", qn("w:vanish"): "oculto"}
_VIÑETAS = {"": "•", "": "▪", "": "➢", "": "✓", "": "❖", "": "◆"}


def _activo(el) -> bool:
    v = el.get(_W_VAL)
    return v is None or v.lower() not in ("0", "false", "off", "none")


def _pt(twips: str | None) -> float | None:
    try:
        return round(int(twips) / 20, 2) if twips is not None else None
    except ValueError:
        return None


def _hex(v: str | None) -> str | None:
    return v.upper() if v and v.lower() != "auto" and re.fullmatch(r"[0-9A-Fa-f]{6}", v) else None


def _raiz_de(d: "D._Docx", sufijo: str):
    """Raíz XML de la parte relacionada con el documento por una relación ``…/sufijo`` (o None)."""
    for rel in list(d.doc.part.rels.values()):
        if rel.reltype.endswith("/" + sufijo) and not rel.is_external:
            try:
                return d.raiz(rel.target_part, cambia=False)
            except etree.XMLSyntaxError:
                return None
    return None


# --------------------------------------------------------------------------------------------
# Estilos (con su herencia) y numeración
# --------------------------------------------------------------------------------------------


class _Estilos:
    """Formato efectivo: valores por defecto ⊕ estilo de párrafo ⊕ estilo de carácter ⊕ directo.
    Las propiedades activables (negrita…) se toman como «la última manda», no como interruptor."""

    def __init__(self, d: "D._Docx") -> None:
        self.fuentes_tema = self._fuentes_tema(d)
        raiz = _raiz_de(d, "styles")
        self._el: dict[str, Any] = {}
        self._defecto: dict[str, str] = {}
        self._rpr_def: dict = {}
        self._ppr_def: dict = {}
        if raiz is not None:
            for st in raiz.iter(qn("w:style")):
                sid = st.get(qn("w:styleId"))
                if sid:
                    self._el[sid] = st
                    if _activo_attr(st.get(qn("w:default"))):
                        self._defecto.setdefault(st.get(qn("w:type")) or "paragraph", sid)
            defs = raiz.find(qn("w:docDefaults"))
            if defs is not None:
                self._rpr_def = self.rpr(defs.find(f"{qn('w:rPrDefault')}/{_RPR}"))
                self._ppr_def = self.ppr(defs.find(f"{qn('w:pPrDefault')}/{_PPR}"))
        self._cache_rpr: dict[str | None, dict] = {}
        self._cache_ppr: dict[str | None, dict] = {}
        self._cache_base: dict[tuple, dict] = {}
        self.por_defecto = self._limpio(self.base(self.defecto("paragraph"), None))

    @staticmethod
    def _fuentes_tema(d) -> dict[str, str]:
        tema = _raiz_de(d, "theme")
        fuentes = {}
        if tema is not None:
            for clave, etiqueta in (("major", "majorFont"), ("minor", "minorFont")):
                latin = tema.find(f".//{{{_NS_A}}}{etiqueta}/{{{_NS_A}}}latin")
                if latin is not None and latin.get("typeface"):
                    fuentes[clave] = latin.get("typeface")
        return fuentes

    def defecto(self, tipo: str) -> str | None:
        return self._defecto.get(tipo)

    def nombre(self, sid: str | None) -> str | None:
        st = self._el.get(sid) if sid else None
        n = st.find(qn("w:name")) if st is not None else None
        return n.get(_W_VAL) if n is not None else None

    def cadena(self, sid: str | None) -> list:
        """El estilo y los suyos de base, de la base al estilo."""
        salida, vistos = [], set()
        while sid and sid in self._el and sid not in vistos:
            vistos.add(sid)
            st = self._el[sid]
            salida.append(st)
            base = st.find(qn("w:basedOn"))
            sid = base.get(_W_VAL) if base is not None else None
        return salida[::-1]

    # -- lectura de propiedades
    def rpr(self, rpr) -> dict:
        d: dict = {}
        if rpr is None:
            return d
        for h in rpr:
            tag = h.tag
            if tag in _ACTIVABLES:
                d[_ACTIVABLES[tag]] = _activo(h)
            elif tag == qn("w:u"):
                v = h.get(_W_VAL) or "single"
                d["subrayado"] = None if v == "none" else v
            elif tag == qn("w:color"):
                d["color"] = _hex(h.get(_W_VAL))
            elif tag == qn("w:highlight"):
                d["resaltado"] = RESALTADO.get(h.get(_W_VAL) or "")
            elif tag == qn("w:shd"):
                d["fondo"] = _hex(h.get(qn("w:fill")))
            elif tag == qn("w:sz"):
                try:
                    d["tamano"] = int(h.get(_W_VAL)) / 2
                except (TypeError, ValueError):
                    pass
            elif tag == qn("w:rFonts"):
                fuente = h.get(qn("w:ascii")) or h.get(qn("w:hAnsi"))
                if not fuente:
                    tema = h.get(qn("w:asciiTheme")) or h.get(qn("w:hAnsiTheme")) or ""
                    fuente = self.fuentes_tema.get("major" if tema.startswith("major") else "minor") if tema else None
                if fuente:
                    d["fuente"] = fuente
            elif tag == qn("w:vertAlign"):
                d["posicion"] = {"superscript": "superindice", "subscript": "subindice"}.get(h.get(_W_VAL))
        return d

    def ppr(self, ppr) -> dict:
        d: dict = {}
        if ppr is None:
            return d
        for h in ppr:
            tag = h.tag
            if tag == qn("w:jc"):
                d["alineacion"] = ALINEACION.get(h.get(_W_VAL), "izquierda")
            elif tag == qn("w:ind"):
                for atributos, clave in ((("w:left", "w:start"), "izquierda"), (("w:right", "w:end"), "derecha")):
                    for a in atributos:
                        if h.get(qn(a)) is not None:
                            d[clave] = _pt(h.get(qn(a)))
                            break
                if h.get(qn("w:hanging")) is not None:
                    d["primera_linea"] = -(_pt(h.get(qn("w:hanging"))) or 0)
                elif h.get(qn("w:firstLine")) is not None:
                    d["primera_linea"] = _pt(h.get(qn("w:firstLine")))
            elif tag == qn("w:spacing"):
                for a, clave in (("w:before", "antes"), ("w:after", "despues")):
                    if h.get(qn(a)) is not None:
                        d[clave] = _pt(h.get(qn(a)))
                linea, regla = h.get(qn("w:line")), h.get(qn("w:lineRule")) or "auto"
                if linea is not None:
                    try:
                        if regla == "auto":
                            d["interlineado"] = round(int(linea) / 240, 2)
                            d.pop("interlineado_pt", None)
                        else:
                            d["interlineado_pt"] = _pt(linea)
                            d["regla_interlineado"] = "exacto" if regla == "exact" else "minimo"
                            d.pop("interlineado", None)
                    except ValueError:
                        pass
            elif tag == qn("w:outlineLvl"):
                try:
                    d["esquema"] = int(h.get(_W_VAL))
                except (TypeError, ValueError):
                    pass
            elif tag == qn("w:numPr"):
                ilvl, num = h.find(qn("w:ilvl")), h.find(qn("w:numId"))
                if num is not None:
                    d["num_id"] = num.get(_W_VAL)
                if ilvl is not None:
                    d["nivel_lista"] = int(ilvl.get(_W_VAL) or 0)
            elif tag == qn("w:pageBreakBefore"):
                d["salto_pagina_antes"] = _activo(h)
            elif tag == qn("w:shd"):
                d["fondo"] = _hex(h.get(qn("w:fill")))
        return d

    # -- resueltos con herencia (en caché)
    def rpr_estilo(self, sid: str | None) -> dict:
        if sid not in self._cache_rpr:
            d: dict = {}
            for st in self.cadena(sid):
                d.update(self.rpr(st.find(_RPR)))
            self._cache_rpr[sid] = d
        return self._cache_rpr[sid]

    def ppr_estilo(self, sid: str | None) -> dict:
        if sid not in self._cache_ppr:
            d = dict(self._ppr_def)
            for st in self.cadena(sid):
                d.update(self.ppr(st.find(_PPR)))
            self._cache_ppr[sid] = d
        return self._cache_ppr[sid]

    def base(self, estilo_parrafo: str | None, estilo_caracter: str | None) -> dict:
        clave = (estilo_parrafo, estilo_caracter)
        if clave not in self._cache_base:
            d = dict(self._rpr_def)
            d.update(self.rpr_estilo(estilo_parrafo))
            d.update(self.rpr_estilo(estilo_caracter or self.defecto("character")))
            self._cache_base[clave] = d
        return self._cache_base[clave]

    @staticmethod
    def _limpio(d: dict) -> dict:
        return {k: v for k, v in d.items() if v not in (None, False)}

    def formato_run(self, estilo_parrafo: str | None, rpr) -> dict:
        """Formato efectivo del run, como diferencias con ``por_defecto`` (null = quitado)."""
        rstyle = rpr.find(qn("w:rStyle")) if rpr is not None else None
        d = dict(self.base(estilo_parrafo, rstyle.get(_W_VAL) if rstyle is not None else None))
        d.update(self.rpr(rpr))
        efectivo = self._limpio(d)
        salida = {k: v for k, v in efectivo.items() if self.por_defecto.get(k) != v}
        for k in self.por_defecto:
            if k not in efectivo:
                salida[k] = None
        return salida

    def bordes_tabla(self, tbl_pr, sid: str | None) -> bool:
        def con_bordes(pr):
            b = pr.find(qn("w:tblBorders")) if pr is not None else None
            if b is None:
                return None
            return any((x.get(_W_VAL) or "nil") not in ("nil", "none") for x in b)
        propio = con_bordes(tbl_pr)
        if propio is not None:
            return propio
        for st in reversed(self.cadena(sid or self.defecto("table"))):
            heredado = con_bordes(st.find(_TBLPR))
            if heredado is not None:
                return heredado
        return False


def _activo_attr(v: str | None) -> bool:
    return v is not None and v.lower() in ("1", "true", "on")


def _numero(n: int, formato: str) -> str:
    if formato in ("bullet", "none"):
        return ""
    if formato == "decimalZero":
        return f"{n:02d}"
    if formato in ("lowerLetter", "upperLetter"):
        letra = chr(ord("a") + (n - 1) % 26) * ((n - 1) // 26 + 1) if n > 0 else str(n)
        return letra.upper() if formato == "upperLetter" else letra
    if formato in ("lowerRoman", "upperRoman"):
        if n <= 0:
            return str(n)
        romano, resto = "", n
        for valor, cifra in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
                             (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
            while resto >= valor:
                romano, resto = romano + cifra, resto - valor
        return romano.upper() if formato == "upperRoman" else romano
    if formato == "ordinal":
        return f"{n}º"
    return str(n)


class _Numeracion:
    """Etiquetas de lista («1.», «a)», «•») calculadas con numbering.xml, en el orden del documento.
    Los contadores van por lista abstracta (como Word: dos listas con la misma continúan); un
    ``startOverride`` reinicia el nivel la primera vez que se usa su lista."""

    def __init__(self, d: "D._Docx", estilos: _Estilos) -> None:
        self.estilos = estilos
        self.abstractas: dict[str, dict[int, dict]] = {}
        self.enlaces: dict[str, str] = {}   # abstracta -> estilo de numeración enlazado
        self.listas: dict[str, tuple[str, dict[int, int], dict[int, dict]]] = {}
        raiz = _raiz_de(d, "numbering")
        if raiz is not None:
            for a in raiz.findall(qn("w:abstractNum")):
                aid = a.get(qn("w:abstractNumId"))
                self.abstractas[aid] = {int(l.get(qn("w:ilvl")) or 0): self._nivel(l) for l in a.findall(qn("w:lvl"))}
                enlace = a.find(qn("w:numStyleLink"))
                if enlace is not None:
                    self.enlaces[aid] = enlace.get(_W_VAL)
            for n in raiz.findall(qn("w:num")):
                ab = n.find(qn("w:abstractNumId"))
                if ab is None:
                    continue
                inicios, niveles = {}, {}
                for o in n.findall(qn("w:lvlOverride")):
                    ilvl = int(o.get(qn("w:ilvl")) or 0)
                    so = o.find(qn("w:startOverride"))
                    if so is not None:
                        inicios[ilvl] = int(so.get(_W_VAL) or 0)
                    lvl = o.find(qn("w:lvl"))
                    if lvl is not None:
                        niveles[ilvl] = self._nivel(lvl)
                self.listas[n.get(qn("w:numId"))] = (ab.get(_W_VAL), inicios, niveles)
        self.contadores: dict[str, list[int | None]] = {}
        self.vistas: set[str] = set()

    def _nivel(self, lvl) -> dict:
        def val(etiqueta, defecto=None):
            el = lvl.find(qn(etiqueta))
            return el.get(_W_VAL) if el is not None else defecto
        fuente = None
        rfonts = lvl.find(f"{_RPR}/{qn('w:rFonts')}")
        if rfonts is not None:
            fuente = rfonts.get(qn("w:ascii")) or rfonts.get(qn("w:hAnsi"))
        try:
            inicio = int(val("w:start", "1"))
        except ValueError:
            inicio = 1
        return {"inicio": inicio, "formato": val("w:numFmt", "decimal"), "texto": val("w:lvlText", ""),
                "legal": lvl.find(qn("w:isLgl")) is not None, "fuente": fuente,
                "ppr": self.estilos.ppr(lvl.find(_PPR))}

    def _abstracta(self, num_id: str) -> tuple[str | None, dict[int, int], dict[int, dict]]:
        if num_id not in self.listas:
            return None, {}, {}
        aid, inicios, niveles = self.listas[num_id]
        enlace = self.enlaces.get(aid)
        if enlace:  # la abstracta solo apunta a un estilo de numeración: la de ese estilo
            ppr = self.estilos.ppr_estilo(enlace)
            otra = ppr.get("num_id")
            if otra and otra in self.listas and otra != num_id:
                aid = self.listas[otra][0]
        return aid, inicios, niveles

    def etiqueta(self, num_id: str | None, ilvl: int) -> tuple[dict | None, dict]:
        """(información de lista del párrafo, propiedades de párrafo del nivel)."""
        if not num_id or num_id == "0":
            return None, {}
        aid, inicios, niveles = self._abstracta(num_id)
        if aid is None or aid not in self.abstractas:
            return None, {}
        definicion = {**self.abstractas[aid], **niveles}
        if ilvl not in definicion:
            return None, {}
        cont = self.contadores.setdefault(aid, [None] * 9)
        if num_id not in self.vistas:
            self.vistas.add(num_id)
            for nivel in inicios:
                if 0 <= nivel < 9:
                    cont[nivel] = None
        ilvl = max(0, min(ilvl, 8))
        nivel = definicion[ilvl]
        inicio_de = lambda k: inicios.get(k, definicion.get(k, {}).get("inicio", 1))  # noqa: E731
        cont[ilvl] = inicio_de(ilvl) if cont[ilvl] is None else cont[ilvl] + 1
        for k in range(ilvl + 1, 9):
            cont[k] = None
        if nivel["formato"] == "bullet":
            texto = nivel["texto"]
            texto = "".join(_VIÑETAS.get(c, "•" if "" <= c <= "" else c) for c in texto) or "•"
        else:
            def cifra(m):
                k = int(m.group(1)) - 1
                n = cont[k] if cont[k] is not None else inicio_de(k)
                fmt = definicion.get(k, {}).get("formato", "decimal")
                return _numero(n, "decimal" if nivel["legal"] and fmt != "bullet" else fmt)
            texto = re.sub(r"%([1-9])", cifra, nivel["texto"])
        return {"etiqueta": texto, "nivel": ilvl, "formato": nivel["formato"], "id": num_id}, nivel["ppr"]


# --------------------------------------------------------------------------------------------
# Word: recorrido
# --------------------------------------------------------------------------------------------


class _Constructor:
    def __init__(self, documento: "D._Docx", tokens: list) -> None:
        self.d = documento
        self.pos: dict[Any, int] = {}
        off = 0
        rotulos: list[tuple[int, int]] = []
        for clase, el, t in tokens:
            if clase in ("T", "I"):
                self.pos[el] = off
            elif clase == "E":
                rotulos.append((off, off + len(t), t))
            off += len(t)
        self.largo = off
        self.rangos: dict[str, list[int] | None] = {"vigente": [0, off], "tachado": None, "comentarios": None}
        for k, (ini, fin, t) in enumerate(rotulos):
            if k == 0:
                self.rangos["vigente"] = [0, ini - 1]  # el «\n» separador delante del rótulo
            final = rotulos[k + 1][0] - 1 if k + 1 < len(rotulos) else off
            self.rangos["tachado" if D.ROTULO_TACHADO in t else "comentarios"] = [fin, final]
        self.estilos = _Estilos(documento)
        self.numeracion = _Numeracion(documento, self.estilos)
        self.autores = list(D._autores(documento))
        self._autor_idx = {n: i for i, (n, _) in enumerate(self.autores)}
        self.revisiones: list[dict] = []
        self._rev_idx: dict[Any, int] = {}
        self.notas: dict[tuple[str, str], int] = {}
        self.anclas: dict[str, list] = {}
        self._pendientes: list[str] = []   # comentarios abiertos a la espera de texto vigente
        self._cursor: int | None = None
        self._en_principal = True          # fuera de los comentarios: se siguen las anclas

    # -- autores y revisiones
    def _autor(self, nombre: str | None) -> int | None:
        if not nombre:
            return None
        if nombre not in self._autor_idx:
            self._autor_idx[nombre] = len(self.autores)
            self.autores.append((nombre, None))
        return self._autor_idx[nombre]

    def _rev(self, el, tipo: str) -> int:
        if el not in self._rev_idx:
            self._rev_idx[el] = len(self.revisiones)
            rev = {"id": len(self.revisiones), "tipo": tipo, "autor": self._autor(el.get(qn("w:author"))),
                   "fecha": el.get(qn("w:date"))}
            self.revisiones.append(rev)
        return self._rev_idx[el]

    # -- anclas de comentarios
    def _vigente(self, inicio: int, fin: int) -> None:
        if not self._en_principal:
            return
        for cid in self._pendientes:
            self.anclas[cid][0] = inicio
            if self.anclas[cid][1] == -1:  # se cerró sin texto vigente: vacío aquí
                self.anclas[cid][1] = inicio
        self._pendientes.clear()
        self._cursor = fin

    def _marca_comentario(self, el) -> None:
        if not self._en_principal:
            return
        cid = el.get(_W_ID)
        if cid is None:
            return
        if el.tag == _CRS:
            self.anclas[cid] = [None, None]
            self._pendientes.append(cid)
        elif el.tag == _CRE:
            if cid not in self.anclas:
                self.anclas[cid] = [self._cursor, self._cursor]
            elif cid in self._pendientes:
                if self._cursor is not None:
                    self._pendientes.remove(cid)
                    self.anclas[cid] = [self._cursor, self._cursor]
                else:
                    self.anclas[cid][1] = -1
            else:
                self.anclas[cid][1] = self._cursor
        elif cid not in self.anclas:  # solo la referencia, sin rango
            self.anclas[cid] = [self._cursor, self._cursor]
            if self._cursor is None:
                self.anclas[cid][1] = -1
                self._pendientes.append(cid)

    def _cerrar_seccion(self) -> None:
        for cid in self._pendientes:
            c = self._cursor if self._cursor is not None else 0
            self.anclas[cid] = [c, c]
        self._pendientes.clear()
        self._cursor = None

    # -- bloques
    def bloques(self, contenedor) -> list[dict]:
        salida: list[dict] = []
        for hijo in contenedor:
            tag = hijo.tag
            if tag == D._P:
                bloque, cuadros = self.parrafo(hijo)
                salida.append(bloque)
                for cuadro in cuadros:
                    salida.append({"tipo": "cuadro", "bloques": self.bloques(cuadro)})
            elif tag == D._TBL:
                salida.append(self.tabla(hijo))
            elif tag == D._SDT:
                contenido = hijo.find(D._SDT_CONTENT)
                if contenido is not None:
                    salida.extend(self.bloques(contenido))
            elif tag == D._CUSTOM_XML:
                salida.extend(self.bloques(hijo))
            elif tag in (_CRS, _CRE):
                self._marca_comentario(hijo)
        return salida

    def parrafo(self, p) -> tuple[dict, list]:
        ppr = p.find(_PPR)
        directo = self.estilos.ppr(ppr)
        estilo = None
        if ppr is not None and ppr.find(qn("w:pStyle")) is not None:
            estilo = ppr.find(qn("w:pStyle")).get(_W_VAL)
        estilo = estilo or self.estilos.defecto("paragraph")
        props = dict(self.estilos.ppr_estilo(estilo))
        num_id = directo.get("num_id", props.get("num_id"))
        nivel = directo.get("nivel_lista", props.get("nivel_lista", 0))
        lista, ppr_nivel = self.numeracion.etiqueta(num_id, nivel)
        props.update(ppr_nivel)
        props.update(directo)

        bloque: dict = {"tipo": "parrafo"}
        if estilo:
            bloque["estilo"] = estilo
            nombre = self.estilos.nombre(estilo)
            if nombre:
                bloque["estilo_nombre"] = nombre
            m = re.fullmatch(r"heading (\d)", (nombre or "").lower())
            if m:
                bloque["titulo"] = int(m.group(1))
        if "titulo" not in bloque and isinstance(props.get("esquema"), int) and 0 <= props["esquema"] < 9:
            bloque["titulo"] = props["esquema"] + 1
        if props.get("alineacion") not in (None, "izquierda"):
            bloque["alineacion"] = props["alineacion"]
        sangria = {k: props[k] for k in ("izquierda", "derecha", "primera_linea") if props.get(k)}
        if sangria:
            bloque["sangria"] = sangria
        espaciado = {k: props[k] for k in ("antes", "despues", "interlineado", "interlineado_pt",
                                           "regla_interlineado") if props.get(k) is not None}
        if espaciado:
            bloque["espaciado"] = espaciado
        if lista:
            bloque["lista"] = lista
        if props.get("fondo"):
            bloque["fondo"] = props["fondo"]
        if props.get("salto_pagina_antes"):
            bloque["salto_pagina_antes"] = True
        revs = []
        if ppr is not None:
            marca = ppr.find(_RPR)
            if marca is not None:
                for etiqueta, tipo in (("w:ins", "marca_insertada"), ("w:del", "marca_borrada"),
                                       ("w:moveTo", "marca_insertada"), ("w:moveFrom", "marca_borrada")):
                    el = marca.find(qn(etiqueta))
                    if el is not None:
                        revs.append(self._rev(el, tipo))
            cambio = ppr.find(qn("w:pPrChange"))
            if cambio is not None:
                revs.append(self._rev(cambio, "formato"))
            sect = ppr.find(qn("w:sectPr"))
            if sect is not None:
                tipo = sect.find(qn("w:type"))
                bloque["salto_seccion"] = tipo.get(_W_VAL) if tipo is not None else "nextPage"
        if revs:
            bloque["revs"] = revs
        contenido: list[dict] = []
        cuadros: list = []
        self._contenido(p, (), False, contenido, cuadros, estilo)
        bloque["contenido"] = contenido
        return bloque, [c for c, _ in cuadros]

    def _contenido(self, el, revs: tuple, enlace: bool, out: list, cuadros: list, estilo) -> None:
        for hijo in el:
            tag = hijo.tag
            if not isinstance(tag, str) or tag in D._SIN_TEXTO or tag == D._FALLBACK:
                continue
            if tag.startswith(f"{{{D._NS_MATH}}}"):
                if tag in _FORMULA:
                    out.append({"objeto": "formula"})
                continue
            if tag == D._R:
                self._run(hijo, revs, enlace, out, cuadros, estilo)
            elif tag in _REVISION:
                self._contenido(hijo, revs + (self._rev(hijo, _REVISION[tag]),), enlace, out, cuadros, estilo)
            elif tag == _HIPERVINCULO:
                self._contenido(hijo, revs, True, out, cuadros, estilo)
            elif tag in (_CRS, _CRE):
                if self._en_principal:
                    out.append({"objeto": "comentario_inicio" if tag == _CRS else "comentario_fin",
                                "id": hijo.get(_W_ID)})
                self._marca_comentario(hijo)
            else:  # fldSimple, smartTag, sdt/sdtContent, customXml…: lo de dentro cuenta
                self._contenido(hijo, revs, enlace, out, cuadros, estilo)

    def _run(self, r, revs: tuple, enlace: bool, out: list, cuadros: list, estilo) -> None:
        rpr = r.find(_RPR)
        formato = self.estilos.formato_run(estilo, rpr)
        revs_run = list(revs)
        if rpr is not None:
            cambio = rpr.find(qn("w:rPrChange"))
            if cambio is not None:
                revs_run.append(self._rev(cambio, "formato"))
        actual: dict | None = None
        for hijo in r:
            tag = hijo.tag
            if tag in D._TEXTO or tag in D._INLINE_CARACTER:
                inicio = self.pos.get(hijo)
                largo = len(hijo.text or "") if tag in D._TEXTO else 1
                if inicio is None or not largo:
                    continue
                if actual is not None and actual["fin"] == inicio:
                    actual["fin"] += largo
                else:
                    actual = {"inicio": inicio, "fin": inicio + largo}
                    if formato:
                        actual["formato"] = formato
                    if revs_run:
                        actual["revs"] = revs_run
                    if enlace:
                        actual["enlace"] = True
                    if self._en_rango("tachado", inicio):
                        actual["tachado"] = True
                    out.append(actual)
                if tag == D._BR and hijo.get(qn("w:type")) == "page":
                    actual["salto_pagina"] = True
                if "tachado" not in actual and self._en_rango("vigente", inicio):
                    self._vigente(inicio, inicio + largo)
            elif tag == _RPR or not isinstance(tag, str):
                continue
            else:
                objeto = self._objeto(hijo, cuadros)
                if objeto is not None:
                    if revs_run:
                        objeto["revs"] = revs_run
                    out.append(objeto)
                    actual = None

    def _en_rango(self, nombre: str, pos: int) -> bool:
        rango = self.rangos.get(nombre)
        return rango is not None and rango[0] <= pos < rango[1]

    def _objeto(self, el, cuadros: list) -> dict | None:
        tag = el.tag
        if tag in (qn("w:footnoteReference"), qn("w:endnoteReference")):
            tipo = "nota_pie" if tag == qn("w:footnoteReference") else "nota_final"
            clave = (tipo, el.get(_W_ID))
            if clave not in self.notas:
                self.notas[clave] = 1 + sum(1 for t, _ in self.notas if t == tipo)
            return {"objeto": tipo, "id": el.get(_W_ID), "numero": self.notas[clave]}
        if tag in (qn("w:footnoteRef"), qn("w:endnoteRef")):
            return {"objeto": "marca_nota", **({"numero": self._nota_actual} if self._nota_actual else {})}
        if tag == _CREF:
            if self._en_principal:
                self._marca_comentario(el)
                return {"objeto": "comentario", "id": el.get(_W_ID)}
            return None
        if tag == qn("w:sym"):
            return {"objeto": "simbolo", "codigo": el.get(qn("w:char")), "fuente": el.get(qn("w:font"))}
        if tag in (qn("w:drawing"), qn("w:pict"), qn("w:object"), f"{{{D._NS_MC}}}AlternateContent"):
            propios: list = []
            D._buscar_cuadros(el, propios, False)
            if propios:
                cuadros.extend(propios)
                return {"objeto": "cuadro"}
            if next(el.iter(f"{{{_NS_A}}}blip", f"{{{_NS_V}}}imagedata"), None) is not None:
                objeto: dict = {"objeto": "imagen"}
                ext = next(el.iter(f"{{{_NS_WP}}}extent"), None)
                if ext is not None:
                    try:
                        objeto["ancho"] = round(int(ext.get("cx")) / 12700, 1)
                        objeto["alto"] = round(int(ext.get("cy")) / 12700, 1)
                    except (TypeError, ValueError):
                        pass
                return objeto
            return {"objeto": "dibujo"}
        return None

    _nota_actual: int | None = None

    def tabla(self, tbl) -> dict:
        tbl_pr = tbl.find(_TBLPR)
        estilo = None
        if tbl_pr is not None and tbl_pr.find(qn("w:tblStyle")) is not None:
            estilo = tbl_pr.find(qn("w:tblStyle")).get(_W_VAL)
        bloque: dict = {"tipo": "tabla"}
        if estilo:
            bloque["estilo"] = estilo
        grid = tbl.find(qn("w:tblGrid"))
        if grid is not None:
            bloque["columnas"] = [_pt(g.get(qn("w:w"))) for g in grid.findall(qn("w:gridCol"))]
        bloque["bordes"] = self.estilos.bordes_tabla(tbl_pr, estilo)
        if tbl_pr is not None and tbl_pr.find(qn("w:tblPrChange")) is not None:
            bloque["revs"] = [self._rev(tbl_pr.find(qn("w:tblPrChange")), "formato")]
        filas: list[dict] = []
        uniones: list[list[tuple[dict, str | None]]] = []
        for tr in D._hijos(tbl, D._TR):
            fila: dict = {}
            tr_pr = tr.find(_TRPR)
            col = 0
            if tr_pr is not None:
                revs = []
                for etiqueta, tipo in (("w:ins", "fila_insertada"), ("w:del", "fila_borrada"),
                                       ("w:trPrChange", "formato")):
                    el = tr_pr.find(qn(etiqueta))
                    if el is not None:
                        revs.append(self._rev(el, tipo))
                if revs:
                    fila["revs"] = revs
                if tr_pr.find(qn("w:tblHeader")) is not None and _activo(tr_pr.find(qn("w:tblHeader"))):
                    fila["encabezado"] = True
                antes = tr_pr.find(qn("w:gridBefore"))
                if antes is not None:
                    col = int(antes.get(_W_VAL) or 0)
            celdas, union_fila = [], []
            for tc in D._hijos(tr, D._TC):
                tc_pr = tc.find(_TCPR)
                tramo, vmerge, celda = 1, None, {"columna": col}
                if tc_pr is not None:
                    gs = tc_pr.find(qn("w:gridSpan"))
                    if gs is not None:
                        tramo = max(1, int(gs.get(_W_VAL) or 1))
                    vm = tc_pr.find(qn("w:vMerge"))
                    if vm is not None:
                        vmerge = "inicio" if vm.get(_W_VAL) == "restart" else "sigue"
                    shd = tc_pr.find(qn("w:shd"))
                    if shd is not None and _hex(shd.get(qn("w:fill"))):
                        celda["fondo"] = _hex(shd.get(qn("w:fill")))
                    revs = []
                    for etiqueta, tipo in (("w:cellIns", "celda_insertada"), ("w:cellDel", "celda_borrada"),
                                           ("w:tcPrChange", "formato")):
                        el = tc_pr.find(qn(etiqueta))
                        if el is not None:
                            revs.append(self._rev(el, tipo))
                    if revs:
                        celda["revs"] = revs
                if tramo > 1:
                    celda["colspan"] = tramo
                if vmerge == "sigue":
                    celda["continua"] = True
                celda["bloques"] = self.bloques(tc)
                celdas.append(celda)
                union_fila.append((celda, vmerge))
                col += tramo
            fila["celdas"] = celdas
            filas.append(fila)
            uniones.append(union_fila)
        for i, union_fila in enumerate(uniones):  # celdas unidas en vertical: rowspan en la primera
            for celda, vmerge in union_fila:
                if vmerge != "inicio":
                    continue
                n = 1
                for siguiente in uniones[i + 1:]:
                    if any(c["columna"] == celda["columna"] and v == "sigue" for c, v in siguiente):
                        n += 1
                    else:
                        break
                if n > 1:
                    celda["rowspan"] = n
        bloque["filas"] = filas
        return bloque

    # -- documento entero
    def construir(self) -> dict:
        d = self.d
        body = d.doc.element.body
        parte_doc = d.doc.part
        encabezados, pies, vistos = [], [], set()
        for sect_pr in body.iter(qn("w:sectPr")):
            for etiqueta, lista in (("w:headerReference", encabezados), ("w:footerReference", pies)):
                for ref in sect_pr.findall(qn(etiqueta)):
                    parte = parte_doc.related_parts.get(ref.get(qn("r:id")))
                    if parte is not None and id(parte) not in vistos:
                        vistos.add(id(parte))
                        lista.append((d.raiz(parte, cambia=False), ref.get(qn("w:type")) or "default"))
        secciones: list[dict] = []

        def seccion(tipo: str, bloques: list[dict], **extra) -> None:
            self._cerrar_seccion()
            if bloques:
                secciones.append({"tipo": tipo, **extra, "bloques": bloques})

        for raiz, variante in encabezados:
            seccion("encabezado", self.bloques(raiz), variante=variante)
        cuerpo = self.bloques(body)
        self._cerrar_seccion()
        pagina = self._pagina(body.find(qn("w:sectPr")))
        secciones.append({"tipo": "cuerpo", **({"pagina": pagina} if pagina else {}), "bloques": cuerpo})
        for raiz in d.secundarias:
            if raiz.tag not in (qn("w:footnotes"), qn("w:endnotes")):
                continue
            tipo = "nota_pie" if raiz.tag == qn("w:footnotes") else "nota_final"
            notas = []
            for n in raiz:
                if n.tag not in (qn("w:footnote"), qn("w:endnote")) or n.get(qn("w:type")) not in (None, "normal"):
                    continue
                clave = (tipo, n.get(_W_ID))
                if clave not in self.notas:
                    self.notas[clave] = 1 + sum(1 for t, _ in self.notas if t == tipo)
                self._nota_actual = self.notas[clave]
                notas.append({"tipo": "nota", "id": n.get(_W_ID), "numero": self.notas[clave],
                              "bloques": self.bloques(n)})
            self._nota_actual = None
            seccion("notas_pie" if tipo == "nota_pie" else "notas_final", notas)
        for raiz, variante in pies:
            seccion("pie", self.bloques(raiz), variante=variante)

        comentarios = self._comentarios()
        return {
            "version": 1, "formato": "docx", "largo": self.largo, "rangos": self.rangos,
            "por_defecto": self.estilos.por_defecto, "secciones": secciones, "comentarios": comentarios,
            "autores": [{"nombre": n, "iniciales": i} for n, i in self.autores],
            "revisiones": self.revisiones,
        }

    @staticmethod
    def _pagina(sect_pr) -> dict:
        if sect_pr is None:
            return {}
        pagina: dict = {}
        tam = sect_pr.find(qn("w:pgSz"))
        if tam is not None:
            pagina["ancho"], pagina["alto"] = _pt(tam.get(qn("w:w"))), _pt(tam.get(qn("w:h")))
            if tam.get(qn("w:orient")) == "landscape":
                pagina["horizontal"] = True
        mar = sect_pr.find(qn("w:pgMar"))
        if mar is not None:
            pagina["margenes"] = {k: _pt(mar.get(qn(f"w:{a}"))) for k, a in
                                  (("arriba", "top"), ("derecha", "right"), ("abajo", "bottom"), ("izquierda", "left"))}
        return {k: v for k, v in pagina.items() if v is not None}

    def _comentarios(self) -> list[dict]:
        raiz = self.d.comentarios
        if raiz is None:
            return []
        self._en_principal = False
        hilos: dict[str, tuple[str | None, bool]] = {}
        extendidos = _raiz_de(self.d, "commentsExtended")
        if extendidos is not None:
            for ex in extendidos.iter(f"{{{D._NS_W15}}}commentEx"):
                hilos[ex.get(f"{{{D._NS_W15}}}paraId")] = (ex.get(f"{{{D._NS_W15}}}paraIdParent"),
                                                         _activo_attr(ex.get(f"{{{D._NS_W15}}}done")))
        salida, por_parrafo = [], {}
        for c in D._hijos(raiz, D._COMENTARIO):
            cid = c.get(_W_ID)
            item = {"id": cid, "autor": self._autor(c.get(qn("w:author"))), "iniciales": c.get(qn("w:initials")),
                    "fecha": c.get(qn("w:date")), "padre": None, "resuelto": False, "ancla": None,
                    "bloques": self.bloques(c)}
            ancla = self.anclas.get(cid)
            if ancla and ancla[0] is not None:
                fin = ancla[1] if isinstance(ancla[1], int) and ancla[1] >= ancla[0] else ancla[0]
                item["ancla"] = {"inicio": ancla[0], "fin": fin}
            parrafos = list(c.iter(D._P))
            if parrafos:
                pid = parrafos[-1].get(f"{{{_NS_W14}}}paraId")
                if pid:
                    por_parrafo[pid] = item
                    item["_pid"] = pid
            salida.append(item)
        for item in salida:
            pid = item.pop("_pid", None)
            if pid in hilos:
                padre, hecho = hilos[pid]
                item["resuelto"] = hecho
                if padre and padre in por_parrafo:
                    item["padre"] = por_parrafo[padre]["id"]
        self._en_principal = True
        return salida


def de_docx(documento: "D._Docx") -> tuple[str, dict]:
    """(texto de ``leer``, estructura) de un Word ya abierto, con un solo recorrido de lectura."""
    tokens = documento.tokens()
    texto = "".join(t for _, _, t in tokens)
    return texto, _Constructor(documento, tokens).construir()


# --------------------------------------------------------------------------------------------
# Texto plano y markdown
# --------------------------------------------------------------------------------------------

_SALTO = re.compile(r"\r\n|\r|\n")


def _lineas(texto: str) -> list[tuple[int, int]]:
    salida, inicio = [], 0
    for m in _SALTO.finditer(texto):
        salida.append((inicio, m.start()))
        inicio = m.end()
    salida.append((inicio, len(texto)))
    return salida


def _trozo(inicio: int, fin: int, formato: dict | None = None) -> dict:
    t: dict = {"inicio": inicio, "fin": fin}
    if formato:
        t["formato"] = dict(formato)
    return t


def _marca(inicio: int, fin: int) -> list[dict]:
    return [{"inicio": inicio, "fin": fin, "marca": True}] if fin > inicio else []


def _en_linea(texto: str, a: int, b: int, formato: dict, out: list) -> None:
    """Negrita, cursiva y código (lo que entiende ``texto_a_docx``); las marcas, como ``marca``."""
    cursor = a
    for m in D._INLINE.finditer(texto, a, b):
        if m.start() > cursor:
            out.append(_trozo(cursor, m.start(), formato))
        for grupo, extra in (("bi", {"negrita": True, "cursiva": True}), ("b", {"negrita": True}),
                             ("b2", {"negrita": True}), ("i", {"cursiva": True}), ("c", {"fuente": "Consolas"})):
            if m.group(grupo) is not None:
                s, e = m.span(grupo)
                out.extend(_marca(m.start(), s))
                if grupo == "c":
                    out.append(_trozo(s, e, {**formato, **extra}))
                else:
                    _en_linea(texto, s, e, {**formato, **extra}, out)
                out.extend(_marca(e, m.end()))
                break
        cursor = m.end()
    if cursor < b:
        out.append(_trozo(cursor, b, formato))


def _parrafo(contenido: list, **extra) -> dict:
    return {"tipo": "parrafo", **extra, "contenido": contenido}


def _fila_md(texto: str, a: int, b: int, formato: dict) -> dict:
    linea = texto[a:b]
    tubos = [a + k for k, c in enumerate(linea) if c == "|"]
    tramos = [(tubos[i] + 1, tubos[i + 1]) for i in range(len(tubos) - 1)]
    cola = (tubos[-1] + 1, b)
    if len(tubos) == 1 or texto[cola[0]:cola[1]].strip():
        tramos.append(cola)
        cola = None
    celdas = []
    for k, (s, e) in enumerate(tramos):
        contenido: list = []
        if k == 0:
            contenido += _marca(a, s)
        seg = texto[s:e]
        s2, e2 = s + len(seg) - len(seg.lstrip()), e - (len(seg) - len(seg.rstrip()))
        if e2 < s2:
            e2 = s2
        contenido += _marca(s, s2)
        if e2 > s2:
            _en_linea(texto, s2, e2, formato, contenido)
        contenido += _marca(e2, e)
        if k < len(tramos) - 1 or cola is not None:
            contenido += _marca(e, e + 1)  # el «|» que cierra la celda
        if k == len(tramos) - 1 and cola is not None:
            contenido += _marca(*cola)
        celdas.append({"columna": k, "bloques": [_parrafo(contenido)]})
    return {"celdas": celdas}


def _bloques_md(texto: str) -> list[dict]:
    lineas = _lineas(texto)
    bloques: list[dict] = []
    en_codigo = False
    i = 0
    while i < len(lineas):
        a, b = lineas[i]
        linea = texto[a:b]
        limpia = linea.strip()
        lead = len(linea) - len(linea.lstrip())
        if limpia.startswith("```"):
            bloques.append(_parrafo(_marca(a, b), estilo="codigo"))
            en_codigo = not en_codigo
            i += 1
            continue
        if en_codigo:
            bloques.append(_parrafo([_trozo(a, b, {"fuente": "Consolas"})] if b > a else [], estilo="codigo"))
            i += 1
            continue
        if limpia.startswith("|"):
            filas, cabecera = [], True
            while i < len(lineas) and texto[lineas[i][0]:lineas[i][1]].strip().startswith("|"):
                a, b = lineas[i]
                if D._SEPARADOR_TABLA.match(texto[a:b]):
                    filas.append({"separador": True, "celdas": [{"columna": 0, "bloques": [_parrafo(_marca(a, b))]}]})
                else:
                    filas.append(_fila_md(texto, a, b, {"negrita": True} if cabecera else {}))
                    cabecera = False
                i += 1
            bloques.append({"tipo": "tabla", "bordes": True, "filas": filas})
            continue
        contenido: list = []
        if not limpia:
            if b > a:
                contenido.append(_trozo(a, b))
            bloques.append(_parrafo(contenido))
        elif m := D._TITULO.match(limpia):
            s, e = a + lead + m.start(2), a + lead + m.end(2)
            contenido += _marca(a, s)
            _en_linea(texto, s, e, {}, contenido)
            contenido += _marca(e, b)
            nivel = len(m.group(1))
            bloques.append(_parrafo(contenido, estilo=f"Heading{nivel}", titulo=nivel))
        elif D._REGLA.match(limpia):
            bloques.append(_parrafo(_marca(a, b), regla=True))
        elif (m := D._VINETA.match(linea)) or (m := D._NUMERO.match(linea)):
            s = a + m.start(2)
            contenido += _marca(a, s)
            _en_linea(texto, s, b, {}, contenido)
            numerada = m.re is D._NUMERO
            etiqueta = linea[len(m.group(1)):m.start(2)].strip() if numerada else "•"
            nivel = 1 if len(m.group(1).expandtabs(4)) >= 2 else 0
            bloques.append(_parrafo(contenido, lista={"etiqueta": etiqueta, "nivel": nivel,
                                                       "formato": "decimal" if numerada else "bullet"}))
        elif limpia.startswith(">"):
            resto = linea[lead + 1:]
            s = a + lead + 1 + len(resto) - len(resto.lstrip())
            contenido += _marca(a, s)
            _en_linea(texto, s, b, {}, contenido)
            bloques.append(_parrafo(contenido, estilo="Quote"))
        else:
            _en_linea(texto, a, b, {}, contenido)
            bloques.append(_parrafo(contenido))
        i += 1
    return bloques


def de_texto(texto: str, markdown: bool) -> dict:
    """Estructura de un texto plano (un párrafo por línea) o de markdown sencillo (el que entiende
    ``texto_a_docx``: las marcas de sintaxis van como trozos con ``marca: true``)."""
    if markdown:
        bloques = _bloques_md(texto)
    else:
        bloques = [_parrafo([_trozo(a, b)] if b > a else []) for a, b in _lineas(texto)]
    return {"version": 1, "formato": "md" if markdown else "txt", "largo": len(texto),
            "rangos": {"vigente": [0, len(texto)], "tachado": None, "comentarios": None},
            "por_defecto": {}, "secciones": [{"tipo": "cuerpo", "bloques": bloques}],
            "comentarios": [], "autores": [], "revisiones": []}
