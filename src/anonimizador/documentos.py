"""Pieza D: traducción entre ficheros (.docx, .txt, .md) y texto plano con posiciones exactas.

``leer`` saca el texto; ``aplicar`` escribe los reemplazos (posiciones sobre ese texto) en el
fichero original conservando el formato; ``restaurar_docx`` hace lo mismo en el Word de una
respuesta de la IA, a la vuelta; ``texto_a_docx`` convierte markdown sencillo en Word.
``leer_con_estructura`` da además la forma del documento (párrafos, tablas, listas, formato,
revisiones, comentarios) con posiciones sobre ese mismo texto, para la vista previa; el recorrido
está en ``anonimizador.estructura``.

Garantía: ``leer(n, aplicar(n, c, rs)) == aplicar_a_texto(leer(n, c), rs)``. A la vuelta
(``restaurar_docx``, tolerante) el Word puede quedarse con un salto que el reemplazo cruzaba;
``restaurar_docx_detalle`` da su texto y cómo pasar las posiciones a él.

Convención de separadores del texto de un .docx
------------------------------------------------
- Bloques (párrafos y tablas) de un mismo contenedor: ``\\n`` entre uno y otro.
- Tabla: celdas de una fila separadas por ``\\t``; filas por ``\\n``. El contenido de una celda
  son sus bloques (párrafos y tablas anidadas) unidos también por ``\\n``.
- Dentro de un párrafo: ``w:tab`` y ``w:ptab`` → ``\\t``; ``w:br`` y ``w:cr`` → ``\\n``;
  ``w:noBreakHyphen`` → ``-``. Hipervínculos, campos simples, controles de contenido e
  inserciones con control de cambios cuentan con su texto visible. Los códigos de campo y las
  fórmulas matemáticas no cuentan.
- Cuadros de texto: sus párrafos van como bloques justo después del párrafo que los ancla.
- Orden: cuerpo; después encabezados y pies (en el orden en que los citan las secciones, cada
  uno una vez); después notas al pie y notas al final. Las partes sin ningún texto se omiten.
- Lo de arriba es el texto vigente (con los cambios aceptados). Detrás, si los hay:
  1. el rótulo ``ROTULO_TACHADO`` y los fragmentos tachados con control de cambios (w:del,
     w:moveFrom y filas borradas), uno por línea, en el orden de las partes de arriba (y los de
     los comentarios al final). Un fragmento es cada tramo seguido de texto tachado de un
     párrafo; las filas borradas dan un fragmento por párrafo.
  2. el rótulo ``ROTULO_COMENTARIOS`` y el texto de los comentarios (un bloque por párrafo, en
     el orden de comments.xml).
  Los rótulos van entre una línea en blanco y un salto; no están en el Word.

Los separadores entre bloques, celdas y filas y los rótulos son estructura: un reemplazo que
los cruce da ValueError (uno que quede entero dentro de un rótulo se ignora: no hay nada que
escribir en el Word). Los tabuladores y saltos de línea dentro de un párrafo sí se pueden
reemplazar.

Lo que ``aplicar`` hace además en la salida .docx (puede llevar nombres reales)
------------------------------------------------------------------------------
- Control de cambios y comentarios se conservan (inserciones, tachados, movimientos, cambios
  de formato, comentarios con sus respuestas), con su texto anonimizado como el resto.
- Autores de revisiones y comentarios (w:author, w:initials y people.xml): «Revisor 1»,
  «Revisor 2»… (iniciales «R1», «R2»…) por orden de aparición; se quita la identidad de cuenta
  de people.xml (presenceInfo). ``restaurar_docx`` los devuelve con el original.
- Fuera del texto: lo reemplazado se cambia también donde aparezca tal cual en destinos de
  hipervínculos, códigos de campo y textos alternativos de imágenes.
- Propiedades del documento: autor, última modificación por, título, asunto, comentarios,
  palabras clave y categoría (core); empresa y responsable (app.xml).
- Cuadros de texto: fuera la copia antigua (mc:Fallback), que no se reescribe.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import PurePath
from typing import Callable, Iterable, Iterator, Protocol

import docx
from docx.oxml.ns import qn
from lxml import etree

__all__ = ["leer", "aplicar", "aplicar_a_texto", "restaurar_docx", "texto_a_docx", "EXTENSIONES",
           "ROTULO_TACHADO", "ROTULO_COMENTARIOS", "leer_con_estructura", "estructura", "estructura_de_texto",
           "restaurar_docx_detalle", "Restauracion", "DocumentoNoAdmitido"]

EXTENSIONES = (".docx", ".txt", ".md")

# Límites del .docx por dentro (un .docx es un zip): contra las «bombas zip», que ocupan poco
# subidas y muchísimo al abrirlas. Holgados para un informe real, con imágenes incluidas.
MAX_DESCOMPRIMIDO = 200 * 1024 * 1024  # suma de lo que ocupan las piezas una vez abiertas
MAX_PIEZAS = 2000                      # un Word normal tiene unas decenas; con muchas imágenes, cientos
MAX_PROPORCION = 200                   # abierta / comprimida, en las piezas de más de...
PIEZA_GRANDE = 1024 * 1024             # ...1 MB (las pequeñas pueden comprimir mucho sin peligro)

MSG_DOCX_EXCESIVO = ("Este Word no se puede abrir: por dentro ocupa demasiado o está hecho de una forma "
                     "extraña. Si tiene muchas imágenes, guarda una copia sin ellas o copia y pega el texto.")

# Parser para el XML de las partes del .docx que se abren aquí (las que python-docx no trae ya
# abiertas). Mismo criterio que el de python-docx (docx.oxml.parser): sin resolver entidades, sin
# cargar DTD ni nada de la red y con los límites normales de libxml2 (huge_tree=False): ni XXE
# ni «billion laughs». Todo el XML que llega de un fichero se abre con este parser o con el suyo.
_XML_SEGURO = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True, huge_tree=False)


class DocumentoNoAdmitido(ValueError):
    """El fichero se rechaza antes de abrirlo; el mensaje es para la usuaria."""


def _xml(datos: bytes):
    return etree.fromstring(datos, _XML_SEGURO)


def _comprobar_paquete(contenido: bytes) -> None:
    """Rechaza un .docx que al abrirse ocuparía demasiado, antes de que python-docx lo abra.

    Se fía de los tamaños declarados en el índice del zip: ``zipfile`` nunca entrega de una pieza
    más bytes de los que declara (si el contenido real es mayor, corta y falla el CRC), y
    python-docx lee las piezas con ``ZipFile.read``. Lanza ``zipfile.BadZipFile`` si no es un zip."""
    with zipfile.ZipFile(io.BytesIO(contenido)) as z:
        piezas = z.infolist()
        if len(piezas) > MAX_PIEZAS:
            raise DocumentoNoAdmitido(MSG_DOCX_EXCESIVO)
        total = 0
        for p in piezas:
            total += p.file_size
            if total > MAX_DESCOMPRIMIDO:
                raise DocumentoNoAdmitido(MSG_DOCX_EXCESIVO)
            if p.file_size > PIEZA_GRANDE and p.file_size > MAX_PROPORCION * max(p.compress_size, 1):
                raise DocumentoNoAdmitido(MSG_DOCX_EXCESIVO)


class _Reemplazo(Protocol):
    inicio: int
    fin: int
    nuevo: str


# --------------------------------------------------------------------------------------------
# Utilidades comunes
# --------------------------------------------------------------------------------------------


def _extension(nombre: str) -> str:
    ext = PurePath(nombre or "").suffix.lower()
    if ext not in EXTENSIONES:
        mostrada = ext or "sin extensión"
        raise ValueError(
            f"No se puede abrir «{nombre}»: el formato ({mostrada}) no está admitido. "
            "Usa un documento Word (.docx) o un texto (.txt, .md). "
            "Si es un .doc antiguo o un PDF, ábrelo en Word y guárdalo como .docx."
        )
    return ext


def _validar(reemplazos: Iterable[_Reemplazo], longitud: int) -> list[_Reemplazo]:
    """Ordena los reemplazos y comprueba que caben en el texto y no se solapan."""
    rs = sorted(reemplazos, key=lambda r: (r.inicio, r.fin))
    anterior = None
    for r in rs:
        if not (0 <= r.inicio <= r.fin <= longitud):
            raise ValueError(
                f"Reemplazo fuera del texto: [{r.inicio}, {r.fin}) con longitud {longitud}."
            )
        if anterior is not None and r.inicio < anterior.fin:
            raise ValueError(
                f"Reemplazos solapados: [{anterior.inicio}, {anterior.fin}) y [{r.inicio}, {r.fin})."
            )
        anterior = r
    return rs


def aplicar_a_texto(texto: str, reemplazos: Iterable[_Reemplazo]) -> str:
    """Aplica los reemplazos (posiciones sobre ``texto``) y devuelve el texto resultante."""
    partes, cursor = [], 0
    for r in _validar(reemplazos, len(texto)):
        partes.append(texto[cursor : r.inicio])
        partes.append(r.nuevo)
        cursor = r.fin
    partes.append(texto[cursor:])
    return "".join(partes)


# --------------------------------------------------------------------------------------------
# Texto plano (.txt, .md)
# --------------------------------------------------------------------------------------------


def _decodificar(contenido: bytes) -> tuple[str, str]:
    """Devuelve (texto sin normalizar, codificación usada)."""
    if contenido.startswith(b"\xef\xbb\xbf"):
        return contenido[3:].decode("utf-8", errors="replace"), "utf-8-sig"
    try:
        return contenido.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return contenido.decode("cp1252", errors="replace"), "cp1252"


def _normalizar_saltos(texto: str) -> str:
    return texto.replace("\r\n", "\n").replace("\r", "\n")


def _leer_texto(contenido: bytes) -> str:
    return _normalizar_saltos(_decodificar(contenido)[0])


def _aplicar_texto(contenido: bytes, reemplazos) -> bytes:
    bruto, codificacion = _decodificar(contenido)
    resultado = aplicar_a_texto(_normalizar_saltos(bruto), reemplazos)
    if "\r\n" in bruto:  # se conserva el estilo de salto de línea de Windows
        resultado = resultado.replace("\n", "\r\n")
    if codificacion == "cp1252":
        try:
            return resultado.encode("cp1252")
        except UnicodeEncodeError:  # un sustituto no cabe en cp1252: se pasa a UTF-8 con BOM
            codificacion = "utf-8-sig"
    return resultado.encode(codificacion)


# --------------------------------------------------------------------------------------------
# Word (.docx): recorrido
# --------------------------------------------------------------------------------------------

_NS_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
_NS_MATH = "http://schemas.openxmlformats.org/officeDocument/2006/math"
_NS_W15 = "http://schemas.microsoft.com/office/word/2012/wordml"
_FALLBACK = f"{{{_NS_MC}}}Fallback"
_ESPACIO = "{http://www.w3.org/XML/1998/namespace}space"

_T, _TAB, _BR, _CR, _PTAB, _NBH = (qn(x) for x in ("w:t", "w:tab", "w:br", "w:cr", "w:ptab", "w:noBreakHyphen"))
_P, _TBL, _TR, _TC, _R = (qn(x) for x in ("w:p", "w:tbl", "w:tr", "w:tc", "w:r"))
_SDT, _SDT_CONTENT, _CUSTOM_XML = qn("w:sdt"), qn("w:sdtContent"), qn("w:customXml")
_TXBX = qn("w:txbxContent")
_DEL_TEXT, _INSTR, _DEL_INSTR = qn("w:delText"), qn("w:instrText"), qn("w:delInstrText")
_TEXTO = {_T, _DEL_TEXT}
_BORRADO = {qn("w:del"), qn("w:moveFrom")}  # su texto va aparte, como fragmento tachado
_COMENTARIO = qn("w:comment")
_INLINE_CARACTER = {_TAB: "\t", _PTAB: "\t", _BR: "\n", _CR: "\n", _NBH: "-"}
# Dentro de un párrafo, lo que no es texto (en rPr, w:ins y w:del son marcas vacías):
_SIN_TEXTO = {qn(x) for x in ("w:pPr", "w:rPr", "w:sdtPr", "w:sdtEndPr")}

# Rótulos de las secciones que no son texto vigente. No están en el Word: solo en el texto leído.
# Escritos de modo que el detector no marque nada en ellos (comprobado con el núcleo real).
ROTULO_TACHADO = "(texto tachado con control de cambios)"
ROTULO_COMENTARIOS = "(comentarios del documento)"

# Un token es (clase, elemento, texto). Clases:
#   "T": un w:t o w:delText, editable;  "I": tab/salto/guion dentro de un párrafo, sustituible;
#   "S": separador estructural (entre bloques, celdas, filas), no editable;
#   "E": rótulo de sección (no está en el Word), no editable.
_Token = tuple[str, object, str]
_ESTRUCTURA = ("S", "E")


def _unir(listas: Iterable[list[_Token]], sep: str) -> list[_Token]:
    salida: list[_Token] = []
    for i, lista in enumerate(listas):
        if i:
            salida.append(("S", None, sep))
        salida.extend(lista)
    return salida


def _con_texto(tokens: list[_Token]) -> bool:
    return any(clase not in _ESTRUCTURA for clase, _, _ in tokens)


def _buscar_cuadros(el, cuadros: list, borrado: bool) -> None:
    """Cuadros de texto (w:txbxContent) dentro de un elemento de run, sin la copia de Fallback."""
    for hijo in el:
        if hijo.tag == _FALLBACK:
            continue
        if hijo.tag == _TXBX:
            cuadros.append((hijo, borrado))
        else:
            _buscar_cuadros(hijo, cuadros, borrado)


def _run(r, tokens: list[_Token], cuadros: list, borrado: bool) -> None:
    for hijo in r:
        if hijo.tag in _TEXTO:
            tokens.append(("T", hijo, hijo.text or ""))
        elif hijo.tag in _INLINE_CARACTER:
            tokens.append(("I", hijo, _INLINE_CARACTER[hijo.tag]))
        elif hijo.tag != qn("w:rPr"):
            _buscar_cuadros(hijo, cuadros, borrado)


def _hijos(el, etiqueta):
    """Hijos con esa etiqueta, atravesando envoltorios sdt/customXml (filas o celdas envueltas)."""
    for hijo in el:
        if hijo.tag == etiqueta:
            yield hijo
        elif hijo.tag == _SDT:
            contenido = hijo.find(_SDT_CONTENT)
            if contenido is not None:
                yield from _hijos(contenido, etiqueta)
        elif hijo.tag == _CUSTOM_XML:
            yield from _hijos(hijo, etiqueta)


def _fila_borrada(tr) -> bool:
    tr_pr = tr.find(qn("w:trPr"))
    return tr_pr is not None and tr_pr.find(qn("w:del")) is not None


class _Lector:
    """Recorre bloques separando el texto vigente (el que se ve con los cambios aceptados) de los
    fragmentos tachados con control de cambios, que va guardando en ``borrados``."""

    def __init__(self) -> None:
        self.borrados: list[list[_Token]] = []

    def bloques(self, contenedor, borrado: bool = False) -> Iterator[list[_Token]]:
        for hijo in contenedor:
            if hijo.tag == _P:
                tokens, cuadros = self._parrafo(hijo, borrado)
                yield tokens
                for cuadro, b in cuadros:
                    yield from self.bloques(cuadro, b)
            elif hijo.tag == _TBL:
                yield self._tabla(hijo, borrado)
            elif hijo.tag == _SDT:
                contenido = hijo.find(_SDT_CONTENT)
                if contenido is not None:
                    yield from self.bloques(contenido, borrado)
            elif hijo.tag == _CUSTOM_XML:
                yield from self.bloques(hijo, borrado)

    def _parrafo(self, p, borrado: bool) -> tuple[list[_Token], list]:
        """(tokens del texto vigente, cuadros de texto anclados). Lo tachado, a ``borrados``:
        un fragmento por tramo seguido (lo corta el texto vigente que haya en medio)."""
        tokens: list[_Token] = []
        cuadros: list = []
        fragmento: list[_Token] | None = None

        def recorrer(el, b: bool) -> None:
            nonlocal fragmento
            for hijo in el:
                etiqueta = hijo.tag
                if (not isinstance(etiqueta, str)  # comentarios XML, instrucciones de proceso
                        or etiqueta in _SIN_TEXTO or etiqueta == _FALLBACK
                        or etiqueta.startswith(f"{{{_NS_MATH}}}")):
                    continue
                if etiqueta == _R:
                    propios: list[_Token] = []
                    _run(hijo, propios, cuadros, b)
                    if not propios:
                        continue
                    if b:
                        if fragmento is None:
                            fragmento = []
                            self.borrados.append(fragmento)
                        fragmento.extend(propios)
                    else:
                        fragmento = None
                        tokens.extend(propios)
                elif etiqueta in _BORRADO:
                    recorrer(hijo, True)
                else:  # hyperlink, ins, moveTo, fldSimple, smartTag, sdt/sdtContent, customXml, ...
                    recorrer(hijo, b)

        recorrer(p, borrado)
        return tokens, cuadros

    def _tabla(self, tbl, borrado: bool) -> list[_Token]:
        filas = []
        for tr in _hijos(tbl, _TR):
            if borrado or _fila_borrada(tr):  # fila borrada: su texto, a los fragmentos tachados
                for tc in _hijos(tr, _TC):
                    for _ in self.bloques(tc, True):
                        pass
                continue
            celdas = [_unir(self.bloques(tc), "\n") for tc in _hijos(tr, _TC)]
            filas.append(_unir(celdas, "\t"))
        return _unir(filas, "\n")


class _Docx:
    """Documento abierto con las raíces XML de las partes que se leen, en orden."""

    def __init__(self, contenido: bytes):
        try:
            _comprobar_paquete(contenido)
            self.doc = docx.Document(io.BytesIO(contenido))
        except DocumentoNoAdmitido:
            raise
        except (zipfile.BadZipFile, KeyError, ValueError, etree.XMLSyntaxError) as e:
            raise ValueError(
                "El fichero no parece un documento Word (.docx) válido o está dañado."
            ) from e
        self._genericas: dict[int, tuple[object, object]] = {}  # id(parte) -> (parte, raíz)
        self._cambiadas: set[int] = set()  # partes genéricas que se reescriben al guardar
        self.secundarias = list(self._raices_secundarias())
        self.comentarios = self._raiz_comentarios()
        self.raices = [self.doc.element.body, *self.secundarias,
                       *([self.comentarios] if self.comentarios is not None else [])]

    def raiz(self, parte, cambia: bool = True):
        """Raíz XML de una parte. Las genéricas (sin clase propia en python-docx) se reescriben al
        guardar si ``cambia``; las demás las guarda python-docx."""
        if hasattr(parte, "_element"):
            return parte._element
        if id(parte) not in self._genericas:
            self._genericas[id(parte)] = (parte, _xml(parte.blob))
        if cambia:
            self._cambiadas.add(id(parte))
        return self._genericas[id(parte)][1]

    def cambiada(self, parte) -> None:
        if id(parte) in self._genericas:
            self._cambiadas.add(id(parte))

    def _raices_secundarias(self):
        parte_doc = self.doc.part
        vistas: set[int] = set()
        for sect_pr in self.doc.element.body.iter(qn("w:sectPr")):
            for etiqueta in ("w:headerReference", "w:footerReference"):
                for ref in sect_pr.findall(qn(etiqueta)):
                    parte = parte_doc.related_parts.get(ref.get(qn("r:id")))
                    if parte is not None and id(parte) not in vistas:
                        vistas.add(id(parte))
                        yield self.raiz(parte)
        for sufijo in ("/footnotes", "/endnotes"):
            for rel in list(parte_doc.rels.values()):
                if rel.reltype.endswith(sufijo) and not rel.is_external:
                    yield self.raiz(rel.target_part)

    def _raiz_comentarios(self):
        for rel in list(self.doc.part.rels.values()):
            if rel.reltype.endswith("/comments") and not rel.is_external:
                return self.raiz(rel.target_part)
        return None

    def partes(self) -> list:
        """Todas las partes del paquete, en un orden fijo (el del grafo de relaciones)."""
        return list(self.doc.part.package.iter_parts())

    def partes_wml(self, contiene: Iterable[bytes] = ()) -> Iterator[tuple[object, object]]:
        """(parte, raíz) de las partes de WordprocessingML (documento, encabezados, notas,
        comentarios, people.xml, estilos…). Las genéricas que aún no se han abierto solo se abren
        si su XML lleva alguno de los textos de ``contiene`` (sin ellos, todas)."""
        contiene = list(contiene)
        for parte in self.partes():
            if "wordprocessingml" not in (parte.content_type or ""):
                continue
            if not hasattr(parte, "_element") and id(parte) not in self._genericas:
                if contiene and not any(c in parte.blob for c in contiene):
                    continue
                try:
                    self.raiz(parte, cambia=False)
                except etree.XMLSyntaxError:
                    continue
            yield parte, self.raiz(parte, cambia=False)

    def tokens(self) -> list[_Token]:
        lector = _Lector()
        grupos = [_unir(lector.bloques(self.doc.element.body), "\n")]
        for raiz in self.secundarias:
            if raiz.tag in (qn("w:footnotes"), qn("w:endnotes")):
                notas = [
                    n for n in raiz
                    if n.tag in (qn("w:footnote"), qn("w:endnote"))
                    and n.get(qn("w:type")) in (None, "normal")
                ]
                grupo = _unir((_unir(lector.bloques(n), "\n") for n in notas), "\n")
            else:
                grupo = _unir(lector.bloques(raiz), "\n")
            if _con_texto(grupo):
                grupos.append(grupo)
        comentarios: list[_Token] = []
        if self.comentarios is not None:  # antes de juntar lo tachado: también puede tenerlo
            comentarios = _unir((_unir(lector.bloques(c), "\n") for c in _hijos(self.comentarios, _COMENTARIO)),
                                "\n")
        if lector.borrados:
            grupos.append([("E", None, f"\n{ROTULO_TACHADO}\n"), *_unir(lector.borrados, "\n")])
        if _con_texto(comentarios):
            grupos.append([("E", None, f"\n{ROTULO_COMENTARIOS}\n"), *comentarios])
        return _unir(grupos, "\n")

    def guardar(self) -> bytes:
        for clave in self._cambiadas:
            parte, raiz = self._genericas[clave]
            parte._blob = etree.tostring(raiz, xml_declaration=True, encoding="UTF-8", standalone=True)
        salida = io.BytesIO()
        self.doc.save(salida)
        return salida.getvalue()


def _leer_docx(contenido: bytes) -> str:
    return "".join(texto for _, _, texto in _Docx(contenido).tokens())


# --------------------------------------------------------------------------------------------
# Word (.docx): escribir
# --------------------------------------------------------------------------------------------


def _nuevo_t(texto: str, tachado: bool):
    t = etree.Element(_DEL_TEXT if tachado else _T)
    t.text = texto
    t.set(_ESPACIO, "preserve")
    return t


class _Mapa:
    """Posiciones del texto que daría ``aplicar_a_texto`` (los reemplazos tal cual) → posiciones
    del texto que de verdad queda en el Word (``leer`` del resultado). Solo difieren cuando, en
    modo tolerante, un reemplazo cruza estructura (se conserva) o no tiene dónde escribirse."""

    def __init__(self, rs: list, colocados: dict[int, int], final_de: list[int], hueco: list[int],
                 texto_final: str) -> None:
        self.texto = texto_final
        self._final_de = final_de      # carácter original (fuera de reemplazos) -> posición final
        self._hueco = hueco            # índice original -> posición final antes de lo que se escribe ahí
        self._piezas = []              # (inicio estricto, largo nuevo, inicio original, fin original, final | None)
        estricto = desfase = 0
        for j, r in enumerate(rs):
            estricto = r.inicio + desfase
            self._piezas.append((estricto, len(r.nuevo), r.inicio, r.fin, colocados.get(j)))
            desfase += len(r.nuevo) - (r.fin - r.inicio)

    def _original(self, q: int) -> int:
        """Índice original del carácter estricto ``q`` (que no está dentro de ningún texto nuevo)."""
        o = q
        for s, largo, ini, fin, _ in self._piezas:
            if s + largo <= q:
                o += (fin - ini) - largo
            else:
                break
        return o

    def posicion(self, p: int, fin: bool = False) -> int:
        """``p`` es un inicio de rango (``fin=False``) o un final (``fin=True``)."""
        for s, largo, ini, _, final in self._piezas:
            if (s <= p < s + largo) if not fin else (s < p <= s + largo):
                if final is None:  # no se pudo escribir: se queda donde iba
                    return self._hueco[ini]
                return final + (p - s)
        if not fin:
            o = self._original(p)
            return self._final_de[o] if o < len(self._final_de) else len(self.texto)
        if p <= 0:
            return 0
        return self._final_de[self._original(p - 1)] + 1


def _escribir(documento: _Docx, reemplazos, tolerante: bool = False) -> tuple[dict[str, str], _Mapa]:
    """Escribe los reemplazos (posiciones sobre el texto leído) en el XML del documento.

    El texto nuevo va en el primer carácter reemplazado que sea del Word (con el formato de su
    run y dentro de la revisión —w:ins, w:del— donde empieza) y se vacían los trozos reemplazados
    de los demás runs. Si cruza un separador o un rótulo: con ``tolerante`` (a la vuelta, una
    etiqueta partida entre párrafos) la estructura se respeta y el resto se reescribe igual; si
    no, ValueError. Devuelve {texto reemplazado: nuevo} para barrer lo de fuera del texto y el
    mapa de posiciones hacia el texto que queda (el que dará ``leer`` del resultado)."""
    tokens = documento.tokens()
    texto = "".join(t for _, _, t in tokens)
    rs = _validar(reemplazos, len(texto))

    # Dueño de cada carácter del texto (índice de token).
    dueno: list[int] = []
    for i, (_, _, t) in enumerate(tokens):
        dueno.extend([i] * len(t))

    borrado = [False] * len(texto)
    antes: dict[int, list[tuple[int, str]]] = {}    # (reemplazo, texto) que va delante del carácter i
    despues: dict[int, list[tuple[int, str]]] = {}  # (reemplazo, texto) que va detrás del carácter i
    cambios: dict[str, str] = {}

    def es_estructura(pos: int) -> bool:
        return tokens[dueno[pos]][0] in _ESTRUCTURA

    for j, r in enumerate(rs):
        if r.fin > r.inicio:
            if tokens[dueno[r.inicio]][0] == "E" and dueno[r.inicio] == dueno[r.fin - 1]:
                continue  # dentro de un rótulo: no está en el Word
            editables = [pos for pos in range(r.inicio, r.fin) if not es_estructura(pos)]
            if len(editables) < r.fin - r.inicio:
                if not tolerante:
                    raise ValueError(
                        f"El reemplazo [{r.inicio}, {r.fin}) cruza un salto de párrafo o de "
                        "celda del Word; no se puede escribir en un único trozo de texto."
                    )
                if not editables:
                    continue
            else:
                cambios.setdefault(texto[r.inicio:r.fin], r.nuevo)
            for pos in editables:
                borrado[pos] = True
            antes.setdefault(editables[0], []).append((j, r.nuevo))
        elif r.nuevo:  # inserción: tras el carácter anterior o, si no se puede, ante el siguiente
            if r.inicio > 0 and not es_estructura(r.inicio - 1):
                despues.setdefault(r.inicio - 1, []).append((j, r.nuevo))
            elif r.inicio < len(texto) and not es_estructura(r.inicio):
                antes.setdefault(r.inicio, []).append((j, r.nuevo))
            elif tolerante:
                continue
            else:
                raise ValueError(
                    f"No se puede insertar texto en la posición {r.inicio}: no hay texto del "
                    "Word junto a ella (párrafo vacío)."
                )

    # Texto que queda y, para el mapa, dónde cae cada carácter original y cada texto nuevo
    final_de = [0] * len(texto)
    hueco = [0] * (len(texto) + 1)
    colocados: dict[int, int] = {}
    partes_final: list[str] = []
    largo = 0
    pos = 0
    for clase, el, original in tokens:
        inicio, pos = pos, pos + len(original)
        if clase in _ESTRUCTURA:
            for i in range(inicio, pos):
                hueco[i] = final_de[i] = largo + (i - inicio)
            partes_final.append(original)
            largo += len(original)
            continue
        trozos = []
        for i in range(inicio, pos):
            hueco[i] = largo
            for j, s in antes.get(i, ()):
                colocados[j] = largo
                trozos.append(s)
                largo += len(s)
            final_de[i] = largo
            if not borrado[i]:
                trozos.append(texto[i])
                largo += 1
            for j, s in despues.get(i, ()):
                colocados[j] = largo
                trozos.append(s)
                largo += len(s)
        nuevo = "".join(trozos)
        partes_final.append(nuevo)
        if nuevo == original:
            continue
        if clase == "T":
            el.text = nuevo
            el.set(_ESPACIO, "preserve")
        else:  # tab o salto sustituido: un w:t (w:delText si está tachado) en su sitio, en el mismo run
            tachado = any(a.tag in _BORRADO for a in el.iterancestors())
            el.getparent().replace(el, _nuevo_t(nuevo, tachado))
    hueco[len(texto)] = largo
    return cambios, _Mapa(rs, colocados, final_de, hueco, "".join(partes_final))


# Atributos que llevan texto libre (textos alternativos, campos simples, ayudas de hipervínculo)
_ATRIBUTOS_LIBRES = {"descr", "title", "tooltip", "instr"}


def _barrer(documento: _Docx, cambios: dict[str, str]) -> None:
    """Lo reemplazado en el texto, también donde aparezca tal cual fuera de él: destinos de
    hipervínculos (mailto:…), códigos de campo y textos alternativos."""
    cambios = {k: v for k, v in cambios.items() if len(k.strip()) >= 3}
    if not cambios:
        return
    patron = re.compile(
        r"(?<!\w)(?:" + "|".join(re.escape(k) for k in sorted(cambios, key=len, reverse=True)) + r")(?!\w)")

    def cambiar(s: str | None) -> str | None:
        return patron.sub(lambda m: cambios[m.group(0)], s) if s else s

    paquete = documento.doc.part.package
    for origen in [paquete, *documento.partes()]:
        for rel in origen.rels.values():
            if rel.is_external and isinstance(rel._target, str):
                rel._target = cambiar(rel._target)
    buscados = [k.encode("utf-8") for k in cambios]
    for parte, raiz in documento.partes_wml(buscados):
        cambiada = False
        for el in raiz.iter(_INSTR, _DEL_INSTR):
            nuevo = cambiar(el.text)
            if nuevo != el.text:
                el.text, cambiada = nuevo, True
        for el in raiz.iter(etree.Element):
            for atributo, valor in list(el.attrib.items()):
                if etree.QName(atributo).localname in _ATRIBUTOS_LIBRES:
                    nuevo = cambiar(valor)
                    if nuevo != valor:
                        el.set(atributo, nuevo)
                        cambiada = True
        if cambiada:
            documento.cambiada(parte)


# --------------------------------------------------------------------------------------------
# Word (.docx): autores de revisiones y comentarios
# --------------------------------------------------------------------------------------------

_AUTOR, _INICIALES = qn("w:author"), qn("w:initials")
_PERSONA_W15, _AUTOR_W15 = f"{{{_NS_W15}}}person", f"{{{_NS_W15}}}author"
_PRESENCIA_W15 = f"{{{_NS_W15}}}presenceInfo"


def _atributo_autor(el) -> str:
    return _AUTOR_W15 if el.tag == _PERSONA_W15 else _AUTOR


def _autores(documento: _Docx) -> list[tuple[str, str | None]]:
    """Autores (revisiones, comentarios, people.xml) por orden de primera aparición, con las
    iniciales que llevan en sus comentarios (None si no hay)."""
    vistos: dict[str, str | None] = {}
    for _, raiz in documento.partes_wml([b"author"]):
        for el in raiz.iter(etree.Element):
            autor = el.get(_atributo_autor(el))
            if not autor:
                continue
            iniciales = el.get(_INICIALES)
            if autor not in vistos or (vistos[autor] is None and iniciales):
                vistos[autor] = iniciales
    return list(vistos.items())


def _seudonimo_autor(n: int) -> tuple[str, str]:
    return f"Revisor {n}", f"R{n}"


def _iniciales_de(nombre: str) -> str:
    return "".join(p[0] for p in nombre.split() if p[:1].isalpha())[:4].upper() or nombre[:2]


def _cambiar_autores(documento: _Docx, mapa: dict[str, tuple[str, str]], quitar_cuentas: bool) -> None:
    """Cambia autor e iniciales según ``mapa`` (autor -> (nuevo autor, nuevas iniciales)).
    ``quitar_cuentas``: fuera la identidad de cuenta de people.xml (presenceInfo)."""
    for parte, raiz in documento.partes_wml([b"author"]):
        cambiada = False
        for el in list(raiz.iter(etree.Element)):  # (se quitan hijos por el camino)
            atributo = _atributo_autor(el)
            autor = el.get(atributo)
            if autor in mapa:
                nuevo, iniciales = mapa[autor]
                el.set(atributo, nuevo)
                if el.get(_INICIALES) is not None:
                    el.set(_INICIALES, iniciales)
                cambiada = True
            if quitar_cuentas and el.tag == _PERSONA_W15:
                for presencia in el.findall(_PRESENCIA_W15):
                    el.remove(presencia)
                    cambiada = True
        if cambiada:
            documento.cambiada(parte)


def _seudonimizar_autores(documento: _Docx) -> None:
    _cambiar_autores(documento, {real: _seudonimo_autor(n) for n, (real, _) in enumerate(_autores(documento), 1)},
                     quitar_cuentas=True)


def _devolver_autores(documento: _Docx, original: bytes) -> None:
    """«Revisor n» → el autor real n del documento original (con sus iniciales)."""
    try:
        autores = _autores(_Docx(original))
    except ValueError:  # el informe no era un Word: no hay autores que devolver
        return
    mapa = {}
    for n, (real, iniciales) in enumerate(autores, 1):
        mapa[_seudonimo_autor(n)[0]] = (real, iniciales or _iniciales_de(real))
    if mapa:
        _cambiar_autores(documento, mapa, quitar_cuentas=False)


# --------------------------------------------------------------------------------------------
# Word (.docx): limpieza
# --------------------------------------------------------------------------------------------


def _quitar_copias_de_cuadros(documento: _Docx) -> None:
    """La copia antigua (Fallback) de los cuadros de texto no se reescribe: fuera."""
    for raiz in documento.raices:
        for fallback in list(raiz.iter(_FALLBACK)):
            if next(fallback.iter(_TXBX), None) is not None:
                fallback.getparent().remove(fallback)


def _vaciar_propiedades(doc) -> None:
    props = doc.core_properties
    for campo in ("author", "last_modified_by", "title", "subject", "comments", "keywords", "category"):
        setattr(props, campo, "")
    for rel in doc.part.package.rels.values():
        if rel.reltype.endswith("/extended-properties") and not rel.is_external:
            app = rel.target_part
            raiz = _xml(app.blob)
            for el in raiz:
                if etree.QName(el).localname in ("Company", "Manager"):
                    el.text = ""
            app._blob = etree.tostring(raiz, xml_declaration=True, encoding="UTF-8", standalone=True)


def _aplicar_docx(contenido: bytes, reemplazos) -> bytes:
    documento = _Docx(contenido)
    cambios, _ = _escribir(documento, reemplazos)
    _barrer(documento, cambios)
    _seudonimizar_autores(documento)
    _quitar_copias_de_cuadros(documento)
    _vaciar_propiedades(documento.doc)
    return documento.guardar()


# --------------------------------------------------------------------------------------------
# API pública
# --------------------------------------------------------------------------------------------


def leer(nombre: str, contenido: bytes) -> str:
    """Texto plano del fichero. Sus posiciones son las que usan los reemplazos de ``aplicar``."""
    if _extension(nombre) == ".docx":
        return _leer_docx(contenido)
    return _leer_texto(contenido)


def aplicar(nombre: str, contenido: bytes, reemplazos: list[_Reemplazo]) -> bytes:
    """Aplica los reemplazos (posiciones sobre ``leer``) en el fichero, en su mismo formato.

    En .docx el texto nuevo va en el run del primer carácter reemplazado (con su formato) y se
    vacían los trozos reemplazados de los demás runs. Ver el docstring del módulo para lo que
    se hace además (autores, propiedades, hipervínculos).
    """
    if _extension(nombre) == ".docx":
        return _aplicar_docx(contenido, reemplazos)
    return _aplicar_texto(contenido, reemplazos)


def leer_con_estructura(nombre: str, contenido: bytes) -> tuple[str, dict]:
    """(``leer(nombre, contenido)``, su estructura para pintarlo como en Word), con una sola
    lectura del fichero. Las posiciones de la estructura son sobre ese mismo texto. Esquema en
    docs/contrato.md; el recorrido, en ``anonimizador.estructura``."""
    from . import estructura as _e

    ext = _extension(nombre)
    if ext == ".docx":
        return _e.de_docx(_Docx(contenido))
    texto = _leer_texto(contenido)
    return texto, _e.de_texto(texto, markdown=(ext == ".md"))


def estructura(nombre: str, contenido: bytes) -> dict:
    """La estructura de ``leer_con_estructura``, sin el texto."""
    return leer_con_estructura(nombre, contenido)[1]


def estructura_de_texto(texto: str, formato: str = "md") -> dict:
    """Estructura de un texto que ya se tiene (una respuesta pegada, un texto restaurado):
    ``formato`` "txt" (un párrafo por línea) o "md" (el markdown que entiende ``texto_a_docx``)."""
    from . import estructura as _e

    return _e.de_texto(texto, markdown=(formato == "md"))


@dataclass
class Restauracion:
    """Resultado de ``restaurar_docx_detalle``."""

    contenido: bytes                      # el Word restaurado (lo mismo que ``restaurar_docx``)
    texto: str                            # ``leer`` de ese Word
    estructura: dict                      # su estructura, con posiciones sobre ``texto``
    posicion: Callable[..., int]          # posicion(p, fin=False): de ``aplicar_a_texto`` a ``texto``


def restaurar_docx_detalle(contenido: bytes, reemplazos: list[_Reemplazo],
                           original: bytes | None = None) -> Restauracion:
    """``restaurar_docx`` y, además, el texto del Word que sale, su estructura y cómo pasar a ese
    texto las posiciones calculadas sobre ``aplicar_a_texto(leer(respuesta), reemplazos)``.

    Casi siempre los dos textos son iguales y ``posicion`` es la identidad. Difieren cuando un
    reemplazo cruza estructura del Word (una etiqueta partida entre párrafos: el salto se queda)
    o no tiene dónde escribirse; entonces manda el Word. ValueError si no cuadran (no debería)."""
    salida, mapa = _restaurar_docx(contenido, reemplazos, original)
    from . import estructura as _e

    texto, est = _e.de_docx(_Docx(salida))
    if texto != mapa.texto:
        raise ValueError("El texto del Word restaurado no cuadra con el calculado.")
    return Restauracion(salida, texto, est, mapa.posicion)


def restaurar_docx(contenido: bytes, reemplazos: list[_Reemplazo], original: bytes | None = None) -> bytes:
    """El Word de una respuesta de la IA con los reemplazos de la restauración (posiciones sobre
    ``leer`` de ese mismo Word), conservando todo lo demás: formato, control de cambios (también
    dentro de lo tachado) y comentarios.

    Una etiqueta partida entre runs o entre una revisión y el texto de al lado se escribe entera
    donde empieza; si cruza un párrafo, se escribe en el primero y se vacía el resto sin tocar
    la estructura. Con ``original`` (el Word del informe), los autores «Revisor n» vuelven a ser
    los reales; los demás (los de la IA) se quedan como están.
    """
    return _restaurar_docx(contenido, reemplazos, original)[0]


def _restaurar_docx(contenido: bytes, reemplazos, original: bytes | None) -> tuple[bytes, _Mapa]:
    documento = _Docx(contenido)
    cambios, mapa = _escribir(documento, reemplazos, tolerante=True)
    _barrer(documento, cambios)
    if original is not None:
        _devolver_autores(documento, original)
    _quitar_copias_de_cuadros(documento)
    return documento.guardar(), mapa


# --------------------------------------------------------------------------------------------
# Markdown sencillo → Word
# --------------------------------------------------------------------------------------------

_INLINE = re.compile(
    r"\*\*\*(?P<bi>.+?)\*\*\*"
    r"|\*\*(?P<b>.+?)\*\*"
    r"|__(?P<b2>.+?)__"
    r"|\*(?P<i>[^\s*](?:.*?[^\s*])?)\*"
    r"|`(?P<c>[^`]+)`"
)
_TITULO = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_VINETA = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_NUMERO = re.compile(r"^(\s*)\d+[.)]\s+(.*)$")
_SEPARADOR_TABLA = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_REGLA = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")


def _en_linea_md(parrafo, texto: str, negrita=False, cursiva=False) -> None:
    cursor = 0
    for m in _INLINE.finditer(texto):
        if m.start() > cursor:
            _run_md(parrafo, texto[cursor : m.start()], negrita, cursiva)
        if m.group("bi") is not None:
            _en_linea_md(parrafo, m.group("bi"), True, True)
        elif m.group("b") is not None or m.group("b2") is not None:
            _en_linea_md(parrafo, m.group("b") or m.group("b2"), True, cursiva)
        elif m.group("i") is not None:
            _en_linea_md(parrafo, m.group("i"), negrita, True)
        else:
            run = _run_md(parrafo, m.group("c"), negrita, cursiva)
            run.font.name = "Consolas"
        cursor = m.end()
    if cursor < len(texto):
        _run_md(parrafo, texto[cursor:], negrita, cursiva)


def _run_md(parrafo, texto, negrita, cursiva):
    run = parrafo.add_run(texto)
    if negrita:
        run.bold = True
    if cursiva:
        run.italic = True
    return run


def _celdas_md(linea: str) -> list[str]:
    linea = linea.strip()
    if linea.startswith("|"):
        linea = linea[1:]
    if linea.endswith("|"):
        linea = linea[:-1]
    return [c.strip() for c in linea.split("|")]


def texto_a_docx(texto: str) -> bytes:
    """Markdown sencillo (el habitual de una IA) → .docx con los estilos estándar de Word.

    Admite títulos ``#``/``##``/``###`` (hasta 6), ``**negrita**``, ``*cursiva*``, ``***ambas***``,
    ``código``, listas ``-``/``*``/``+`` y ``1.`` (con un nivel de sangría), tablas con ``|``,
    citas ``>``, bloques de código entre ``` y párrafos (líneas seguidas se unen con un espacio).
    """
    doc = docx.Document()
    lineas = _normalizar_saltos(texto or "").split("\n")
    parrafo_pendiente: list[str] = []

    def volcar_parrafo():
        if parrafo_pendiente:
            _en_linea_md(doc.add_paragraph(), " ".join(parrafo_pendiente))
            parrafo_pendiente.clear()

    i = 0
    while i < len(lineas):
        linea = lineas[i]
        limpia = linea.strip()

        if limpia.startswith("```"):
            volcar_parrafo()
            i += 1
            while i < len(lineas) and not lineas[i].strip().startswith("```"):
                p = doc.add_paragraph(style="No Spacing")
                p.add_run(lineas[i]).font.name = "Consolas"
                i += 1
            i += 1
            continue

        if limpia.startswith("|"):
            volcar_parrafo()
            filas = []
            while i < len(lineas) and lineas[i].strip().startswith("|"):
                if not _SEPARADOR_TABLA.match(lineas[i]):
                    filas.append(_celdas_md(lineas[i]))
                i += 1
            columnas = max(len(f) for f in filas)
            tabla = doc.add_table(rows=len(filas), cols=columnas)
            tabla.style = "Table Grid"
            for f, fila in enumerate(filas):
                for c in range(columnas):
                    celda = tabla.cell(f, c)
                    _en_linea_md(celda.paragraphs[0], fila[c] if c < len(fila) else "", negrita=(f == 0))
            continue

        if not limpia:
            volcar_parrafo()
        elif m := _TITULO.match(limpia):
            volcar_parrafo()
            nivel = len(m.group(1))
            _en_linea_md(doc.add_paragraph(style=f"Heading {nivel}"), m.group(2))
        elif _REGLA.match(limpia):
            volcar_parrafo()
        elif (m := _VINETA.match(linea)) or (m := _NUMERO.match(linea)):
            volcar_parrafo()
            base = "List Number" if m.re is _NUMERO else "List Bullet"
            estilo = f"{base} 2" if len(m.group(1).expandtabs(4)) >= 2 else base
            _en_linea_md(doc.add_paragraph(style=estilo), m.group(2).strip())
        elif limpia.startswith(">"):
            volcar_parrafo()
            _en_linea_md(doc.add_paragraph(style="Quote"), limpia.lstrip(">").strip())
        else:
            parrafo_pendiente.append(limpia)
        i += 1

    volcar_parrafo()
    salida = io.BytesIO()
    doc.save(salida)
    return salida.getvalue()

