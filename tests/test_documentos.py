"""Pruebas de la pieza D (anonimizador.documentos). Datos ficticios."""

import io
import random
import re
import zipfile
from dataclasses import dataclass

import docx
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt, RGBColor

from anonimizador import documentos
from anonimizador.documentos import aplicar, aplicar_a_texto, leer, restaurar_docx, texto_a_docx
from anonimizador.nucleo.restaurar import restaurar

import word_revisiones as wr


@dataclass
class R:  # duck typing de nucleo.Reemplazo
    inicio: int
    fin: int
    nuevo: str
    dato_id: str | None = None


def _guardar(doc) -> bytes:
    b = io.BytesIO()
    doc.save(b)
    return b.getvalue()


def _hipervinculo(parrafo, texto_a, texto_b):
    """Hipervínculo con dos runs (el segundo en negrita)."""
    x = (
        f'<w:hyperlink {nsdecls("w", "r")} r:id="rId999">'
        f'<w:r><w:t xml:space="preserve">{texto_a}</w:t></w:r>'
        f"<w:r><w:rPr><w:b/></w:rPr><w:t>{texto_b}</w:t></w:r>"
        "</w:hyperlink>"
    )
    parrafo._p.append(parse_xml(x))


def _cuadro_de_texto(parrafo, texto):
    """Cuadro de texto moderno (mc:Choice) con su copia antigua (mc:Fallback)."""
    x = f"""<w:r {nsdecls("w")}
      xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"
      xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
      xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
      xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
      xmlns:v="urn:schemas-microsoft-com:vml">
      <mc:AlternateContent>
        <mc:Choice Requires="wps"><w:drawing><wp:anchor><a:graphic><a:graphicData>
          <wps:wsp><wps:txbx><w:txbxContent>
            <w:p><w:r><w:t>{texto}</w:t></w:r></w:p>
          </w:txbxContent></wps:txbx></wps:wsp>
        </a:graphicData></a:graphic></wp:anchor></w:drawing></mc:Choice>
        <mc:Fallback><w:pict><v:shape><v:textbox><w:txbxContent>
          <w:p><w:r><w:t>{texto}</w:t></w:r></w:p>
        </w:txbxContent></v:textbox></v:shape></w:pict></mc:Fallback>
      </mc:AlternateContent></w:r>"""
    parrafo._p.append(parse_xml(x))


def docx_ejemplo() -> bytes:
    doc = docx.Document()
    p = doc.add_paragraph("Paciente: ")
    p.add_run("La")
    p.add_run("ura").bold = True  # negrita a mitad de nombre
    p.add_run(" Pérez")
    p.add_run(" Gómez").italic = True
    p.add_run(".")

    p = doc.add_paragraph("DNI")
    p.add_run().add_tab()
    p.add_run("99999900V")
    p.add_run().add_break()
    p.add_run("Tel. 750 111 222")

    p = doc.add_paragraph()
    for trozo in ("Ana", " Mar", "tín"):
        p.add_run(trozo)

    tabla = doc.add_table(rows=2, cols=2)
    tabla.cell(0, 0).text = "Nombre"
    c = tabla.cell(0, 1).paragraphs[0]
    c.add_run("Car").bold = True
    c.add_run("los Ruiz")
    tabla.cell(1, 0).text = "Dirección"
    celda = tabla.cell(1, 1)
    celda.text = "Calle Falsa 1"
    anidada = celda.add_table(rows=1, cols=2)
    anidada.cell(0, 0).text = "Villarejo"
    anidada.cell(0, 1).text = "28001"

    p = doc.add_paragraph("Escribir a ")
    _hipervinculo(p, "Laura ", "Pérez")
    _cuadro_de_texto(p, "Nota de Carlos")

    doc.sections[0].header.paragraphs[0].text = "Centro San Ejemplo"
    pie = doc.sections[0].footer.paragraphs[0]
    pie.add_run("Exp.")
    pie.add_run().add_tab()
    pie.add_run("2024/001")
    return _guardar(doc)


TEXTO_EJEMPLO = (
    "Paciente: Laura Pérez Gómez.\n"
    "DNI\t99999900V\nTel. 750 111 222\n"
    "Ana Martín\n"
    "Nombre\tCarlos Ruiz\n"
    "Dirección\tCalle Falsa 1\nVillarejo\t28001\n"  # celda: párrafo y tabla anidada,
    "\n"  # y el párrafo vacío que python-docx deja al final de la celda
    "Escribir a Laura Pérez\n"
    "Nota de Carlos\n"  # cuadro de texto, tras su párrafo y una sola vez
    "Centro San Ejemplo\n"
    "Exp.\t2024/001"
)


def _r(texto, buscado, nuevo, n=0):
    """Reemplazo de la n-ésima aparición de `buscado`."""
    pos = [m.start() for m in re.finditer(re.escape(buscado), texto)][n]
    return R(pos, pos + len(buscado), nuevo)


def _ida_y_vuelta(nombre, contenido, rs):
    salida = aplicar(nombre, contenido, rs)
    assert leer(nombre, salida) == aplicar_a_texto(leer(nombre, contenido), rs)
    return salida


def _abrir(contenido):
    return docx.Document(io.BytesIO(contenido))


# ---------------------------------------------------------------------------- leer


def test_leer_docx_convencion_de_separadores():
    assert leer("informe.docx", docx_ejemplo()) == TEXTO_EJEMPLO


def test_extension_en_mayusculas():
    assert leer("INFORME.DOCX", docx_ejemplo()) == TEXTO_EJEMPLO


@pytest.mark.parametrize("nombre", ["informe.doc", "informe.pdf", "informe"])
def test_extension_no_admitida(nombre):
    with pytest.raises(ValueError, match="no está admitido"):
        leer(nombre, b"x")
    with pytest.raises(ValueError, match="no está admitido"):
        aplicar(nombre, b"x", [])


def test_docx_danado():
    with pytest.raises(ValueError, match="dañado"):
        leer("roto.docx", b"esto no es un zip")


# ---------------------------------------------------------------- ficheros hostiles


def _docx_cambiado(cambios: dict[str, bytes], base: bytes | None = None) -> bytes:
    """Un .docx de verdad con piezas sustituidas o añadidas."""
    if base is None:
        d = docx.Document()
        d.add_paragraph("Texto de prueba")
        base = _guardar(d)
    salida = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(base)) as z, zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z2:
        for nombre in z.namelist():
            if nombre not in cambios:
                z2.writestr(nombre, z.read(nombre))
        for nombre, datos in cambios.items():
            z2.writestr(nombre, datos)
    return salida.getvalue()


def _todas_las_operaciones(contenido: bytes):
    """Cada forma en que un .docx de fuera llega a abrirse."""
    yield lambda: leer("x.docx", contenido)
    yield lambda: documentos.leer_con_estructura("x.docx", contenido)
    yield lambda: aplicar("x.docx", contenido, [])
    yield lambda: restaurar_docx(contenido, [])


def test_bomba_zip_por_proporcion(monkeypatch):
    # 8 MB de ceros se quedan en unos pocos KB: mucho más de MAX_PROPORCION
    bomba = _docx_cambiado({"word/media/image1.png": bytes(8 * 1024 * 1024)})
    assert len(bomba) < 100_000
    for operacion in _todas_las_operaciones(bomba):
        with pytest.raises(documentos.DocumentoNoAdmitido, match="ocupa demasiado"):
            operacion()
    # como original al restaurar tampoco se abre (y la restauración sigue, sin devolver autores)
    respuesta, abrir, abiertos = _docx_cambiado({}), docx.Document, []
    monkeypatch.setattr(docx, "Document", lambda *a: abiertos.append(a) or abrir(*a))
    assert restaurar_docx(respuesta, [], original=bomba)
    assert len(abiertos) == 1  # solo la respuesta


def test_bomba_zip_por_tamano_total(monkeypatch):
    # piezas que no comprimen (no salta la proporción): salta la suma
    rnd = random.Random(1)
    piezas = {f"word/media/image{i}.png": rnd.randbytes(1024 * 1024) for i in range(4)}
    monkeypatch.setattr(documentos, "MAX_DESCOMPRIMIDO", 4 * 1024 * 1024)
    with pytest.raises(documentos.DocumentoNoAdmitido):
        leer("x.docx", _docx_cambiado(piezas))
    del piezas["word/media/image3.png"]
    assert leer("x.docx", _docx_cambiado(piezas)) == "Texto de prueba"


def test_bomba_zip_por_numero_de_piezas():
    piezas = {f"word/media/p{i}.bin": b"" for i in range(documentos.MAX_PIEZAS)}
    with pytest.raises(documentos.DocumentoNoAdmitido):
        leer("x.docx", _docx_cambiado(piezas))


def test_limites_holgados_para_un_informe_real():
    """Un Word largo con imágenes (que no comprimen) y XML repetitivo se abre sin problema."""
    rnd = random.Random(2)
    d = docx.Document()
    for i in range(3000):
        d.add_paragraph(f"Párrafo {i}: el texto de un informe largo con tablas y repeticiones.")
    piezas = {f"word/media/image{i}.png": rnd.randbytes(2 * 1024 * 1024) for i in range(10)}
    assert leer("x.docx", _docx_cambiado(piezas, _guardar(d))).startswith("Párrafo 0")


def _xxe(fichero) -> bytes:
    """document.xml que intenta meter el contenido de un fichero local con una entidad externa."""
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<!DOCTYPE w:document [<!ENTITY xxe SYSTEM "{fichero.as_uri()}">]>'
            f'<w:document {nsdecls("w")}><w:body><w:p><w:r><w:t>Antes &xxe; después</w:t></w:r></w:p>'
            f"</w:body></w:document>").encode("utf-8")


def _sin_fuga(operacion, marca: str) -> None:
    try:
        salida = operacion()
    except ValueError:
        return  # rechazarlo también vale
    assert marca not in repr(salida)


def test_xxe_no_lee_ficheros_locales(tmp_path):
    secreto = tmp_path / "secreto.txt"
    secreto.write_text("SECRETO-XXE", encoding="utf-8")
    contenido = _docx_cambiado({"word/document.xml": _xxe(secreto)})
    for operacion in _todas_las_operaciones(contenido):
        _sin_fuga(operacion, "SECRETO-XXE")


def test_xxe_en_una_parte_generica(tmp_path):
    """Las partes que abre documentos (no python-docx: notas, people.xml, app.xml) usan el parser seguro."""
    from lxml import etree

    secreto = tmp_path / "secreto.txt"
    secreto.write_text("SECRETO-XXE", encoding="utf-8")
    assert "SECRETO-XXE" not in "".join(documentos._xml(_xxe(secreto)).itertext())
    # la prueba tiene sentido: un parser que resuelve entidades sí lo leería
    inseguro = etree.XMLParser(resolve_entities=True, load_dtd=True)
    assert "SECRETO-XXE" in "".join(etree.fromstring(_xxe(secreto), inseguro).itertext())


def test_billion_laughs_no_se_expande():
    entidades = '<!ENTITY a "aaaaaaaaaa">' + "".join(
        f'<!ENTITY {chr(98 + i)} "{("&" + chr(97 + i) + ";") * 10}">' for i in range(9))
    xml = (f'<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE w:document [{entidades}]>'
           f'<w:document {nsdecls("w")}><w:body><w:p><w:r><w:t>&j;</w:t></w:r></w:p></w:body></w:document>')
    contenido = _docx_cambiado({"word/document.xml": xml.encode("utf-8")})
    for operacion in _todas_las_operaciones(contenido):
        _sin_fuga(operacion, "a" * 1000)


def test_todo_el_xml_se_abre_con_parser_seguro():
    """Ningún etree.fromstring/XML/parse suelto en el código: todo pasa por documentos._xml o por
    el parser de python-docx, que tampoco resuelve entidades."""
    from pathlib import Path

    import docx.opc.oxml
    import docx.oxml.parser

    carpeta = Path(documentos.__file__).parent
    sueltos = [f"{f.name}:{n}" for f in carpeta.rglob("*.py")
               for n, linea in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
               if re.search(r"etree\.(fromstring|XML|parse|iterparse)\(", linea) and "_XML_SEGURO" not in linea]
    assert sueltos == []
    # si una versión nueva de python-docx cambiara su parser, salta aquí
    for modulo in (docx.oxml.parser, docx.opc.oxml):
        assert "resolve_entities=False" in Path(modulo.__file__).read_text(encoding="utf-8")


def test_leer_texto_codificaciones_y_saltos():
    assert leer("a.txt", "Señora García\r\nlínea 2\rfin".encode("utf-8")) == "Señora García\nlínea 2\nfin"
    assert leer("a.md", b"\xef\xbb\xbf# T\xc3\xadtulo") == "# Título"
    assert leer("a.txt", "Peña".encode("cp1252")) == "Peña"


def test_campo_simple_y_control_de_cambios():
    doc = docx.Document()
    p = doc.add_paragraph("Firma: ")
    p._p.append(parse_xml(
        f'<w:fldSimple {nsdecls("w")} w:instr="AUTHOR"><w:r><w:t>Luis Sanz</w:t></w:r></w:fldSimple>'))
    p._p.append(parse_xml(
        f'<w:del {nsdecls("w")} w:id="1" w:author="Revisora Inventada">'
        "<w:r><w:delText>Pedro Mora</w:delText></w:r></w:del>"))
    p._p.append(parse_xml(
        f'<w:ins {nsdecls("w")} w:id="2" w:author="Revisora Inventada">'
        '<w:r><w:t xml:space="preserve"> y Eva Gil</w:t></w:r></w:ins>'))
    c = _guardar(doc)
    texto = leer("a.docx", c)
    # el texto vigente; lo tachado, aparte, tras su rótulo
    assert texto == f"Firma: Luis Sanz y Eva Gil\n\n{documentos.ROTULO_TACHADO}\nPedro Mora"
    salida = _ida_y_vuelta("a.docx", c, [_r(texto, "Eva Gil", "[PERSONA_2]"), _r(texto, "Pedro Mora", "[PERSONA_3]")])
    xml = _abrir(salida).element.xml
    assert "Pedro Mora" not in xml and "Revisora Inventada" not in xml
    assert "<w:ins " in xml and "[PERSONA_3]</w:delText>" in xml  # las revisiones se quedan
    assert 'w:author="Revisor 1"' in xml


# ---------------------------------------------------------------------------- aplicar docx


def test_reemplazo_que_cruza_runs_conserva_negrita_del_primero():
    c = docx_ejemplo()
    t = leer("a.docx", c)
    salida = _ida_y_vuelta("a.docx", c, [_r(t, "ura Pérez", "XXX")])  # empieza en «ura» (negrita)
    runs = _abrir(salida).paragraphs[0].runs
    assert [r.text for r in runs] == ["Paciente: ", "La", "XXX", "", " Gómez", "."]
    assert runs[2].bold is True and runs[4].italic is True


def test_nombre_completo_partido_en_runs():
    c = docx_ejemplo()
    t = leer("a.docx", c)
    salida = _ida_y_vuelta("a.docx", c, [_r(t, "Laura Pérez Gómez", "Carmen Ruiz Soto")])
    runs = _abrir(salida).paragraphs[0].runs
    assert runs[1].text == "Carmen Ruiz Soto" and not runs[1].bold
    assert [r.text for r in runs[2:]] == ["", "", "", "."]


def test_limites_exactos_de_run():
    c = docx_ejemplo()
    t = leer("a.docx", c)
    rs = [
        _r(t, "ura", "URA"),          # empieza y acaba justo en los límites del run
        _r(t, "Ana Mar", "Eva Sol"),  # acaba en el límite de « Mar»
        _r(t, "tín", "es"),           # empieza en el límite de «tín»
    ]
    doc = _abrir(_ida_y_vuelta("a.docx", c, rs))
    assert doc.paragraphs[0].runs[2].text == "URA" and doc.paragraphs[0].runs[2].bold
    assert doc.paragraphs[2].text == "Eva Soles"


def test_celdas_anidadas_encabezado_pie_cuadro_e_hipervinculo():
    c = docx_ejemplo()
    t = leer("a.docx", c)
    rs = [
        _r(t, "Carlos Ruiz", "[PERSONA_2]"),        # celda, cruza runs con negrita
        _r(t, "Calle Falsa 1", "[DIRECCION_1]"),
        _r(t, "Villarejo", "[LOCALIDAD_1]"),        # tabla anidada
        _r(t, "Laura Pérez", "[PERSONA_1]", n=1),   # hipervínculo, cruza dos runs
        _r(t, "Carlos", "[PERSONA_2]", n=1),        # cuadro de texto
        _r(t, "San Ejemplo", "[CENTRO_1]"),         # encabezado
        _r(t, "2024/001", "[EXPEDIENTE_1]"),        # pie
    ]
    doc = _abrir(_ida_y_vuelta("a.docx", c, rs))
    assert doc.tables[0].cell(0, 1).paragraphs[0].runs[0].bold
    assert doc.tables[0].cell(1, 1).tables[0].cell(0, 0).text == "[LOCALIDAD_1]"
    assert doc.sections[0].header.paragraphs[0].text == "Centro [CENTRO_1]"
    assert "Carlos" not in doc.element.xml  # tampoco en la copia Fallback del cuadro de texto


def test_reemplazo_que_cruza_tabulador_y_salto_de_linea():
    c = docx_ejemplo()
    t = leer("a.docx", c)
    _ida_y_vuelta("a.docx", c, [_r(t, "DNI\t9999", "D"), _r(t, "V\nTel.", "V Tel.")])
    _ida_y_vuelta("a.docx", c, [_r(t, "\t2024", "-2025")])  # empieza en el propio tabulador


def test_inserciones_y_reemplazo_vacio():
    c = docx_ejemplo()
    t = leer("a.docx", c)
    g = t.index("Gómez")
    _ida_y_vuelta("a.docx", c, [R(0, 0, ">> "), R(g, g + 5, ""), R(len(t), len(t), " <<")])


def test_cruzar_parrafo_o_celda_es_error():
    c = docx_ejemplo()
    t = leer("a.docx", c)
    with pytest.raises(ValueError, match="cruza"):
        aplicar("a.docx", c, [_r(t, "Gómez.\nDNI", "x")])
    with pytest.raises(ValueError, match="cruza"):
        aplicar("a.docx", c, [_r(t, "Nombre\tCarlos", "x")])


def test_solapes_y_limites_son_error():
    c = docx_ejemplo()
    with pytest.raises(ValueError, match="solapados"):
        aplicar("a.docx", c, [R(10, 15, "a"), R(14, 20, "b")])
    with pytest.raises(ValueError, match="fuera"):
        aplicar("a.docx", c, [R(0, 10_000, "a")])
    with pytest.raises(ValueError, match="solapados"):
        aplicar_a_texto("abcdef", [R(1, 4, "x"), R(2, 2, "y")])


def test_ida_y_vuelta_aleatoria():
    c = docx_ejemplo()
    t = leer("a.docx", c)
    estructura, pos = set(), 0  # posiciones de separadores estructurales: no se pueden cruzar
    for clase, _, s in documentos._Docx(c).tokens():
        if clase == "S":
            estructura.add(pos)
        pos += len(s)
    azar = random.Random(7)
    for _ in range(150):
        rs, cursor = [], 0
        while cursor < len(t):
            ini = azar.randint(cursor, min(len(t), cursor + 8))
            fin = min(len(t), ini + azar.randint(0, 6))
            while any(ini <= e < fin for e in estructura):
                fin -= 1
            # (insertar en un párrafo vacío, entre dos separadores, no se admite)
            vacio = (ini == 0 or ini - 1 in estructura) and (ini == len(t) or ini in estructura)
            if fin > ini or (azar.random() < 0.2 and not vacio):
                rs.append(R(ini, fin, azar.choice(["", "X", "Nombre Inventado", "[PERSONA_1]"])))
            cursor = fin + 1
        _ida_y_vuelta("a.docx", c, rs)


def test_salida_limpia_propiedades_y_anonimiza_comentarios():
    doc = _abrir(docx_ejemplo())
    props = doc.core_properties
    props.author = props.last_modified_by = "Laura Pérez"
    props.title, props.subject, props.comments = "Informe de Laura", "Laura", "de Laura"
    doc.add_comment(doc.paragraphs[0].runs[1:3], text="Revisar a Laura", author="Laura Pérez", initials="LP")
    c = _guardar(doc)
    t = leer("a.docx", c)
    assert t.endswith(f"\n\n{documentos.ROTULO_COMENTARIOS}\nRevisar a Laura")
    rs = [_r(t, "Laura", "[PERSONA_1]", n=i) for i in range(3)]
    salida = _ida_y_vuelta("a.docx", c, rs)
    nuevo = _abrir(salida)
    p = nuevo.core_properties
    assert (p.author, p.last_modified_by, p.title, p.subject, p.comments) == ("", "", "", "", "")
    assert "commentReference" in nuevo.element.xml  # el comentario se queda, anonimizado
    assert [(c.author, c.initials, c.text) for c in nuevo.comments] == [("Revisor 1", "R1", "Revisar a [PERSONA_1]")]
    with zipfile.ZipFile(io.BytesIO(salida)) as z:
        assert not any("Laura" in z.read(n).decode("utf-8", "ignore") for n in z.namelist())


# ---------------------------------------------------------------------------- control de cambios


def _reemplazos_de(texto, tabla):
    """Lo que haría el servidor con lo detectado: cada aparición de cada valor por su sustituto."""
    rs = []
    for real, sust in tabla.items():
        rs += [R(m.start(), m.end(), sust) for m in re.finditer(re.escape(real), texto)]
    return rs


@pytest.fixture(scope="module")
def con_revisiones():
    original = wr.informe_con_revisiones()
    texto = leer("a.docx", original)
    rs = _reemplazos_de(texto, wr.TABLA)
    return original, texto, rs, _ida_y_vuelta("a.docx", original, rs)


def test_leer_con_revisiones_y_comentarios(con_revisiones):
    _, texto, _, _ = con_revisiones
    vigente, resto = texto.split(f"\n\n{documentos.ROTULO_TACHADO}\n")
    tachado, comentarios = resto.split(f"\n\n{documentos.ROTULO_COMENTARIOS}\n")
    # el texto vigente: inserciones dentro, tachado fuera
    assert "Vive con su abuela, Pilar Gómez Herrero, que la ayuda" in vigente
    assert "Carmen Vidal" not in vigente and "Teléfono: 762 345 678 (solo mañanas)" in vigente
    assert "Daniel Ruiz Pérez\tSS-2024/00871" in vigente  # inserción en una celda
    assert tachado == "su tía Carmen Vidal Soto (DNI 99999900V)"
    assert comentarios == ("Confirmar con Laura Pérez Gómez el teléfono 762 345 678.\n"
                           "¿Seguro que el DNI es 99999915D?")


def test_tachados_partidos_y_filas_borradas():
    """Un fragmento por tramo seguido de texto tachado; una fila borrada da un fragmento por párrafo."""
    doc = docx.Document()
    p = doc.add_paragraph("A ")
    p._p.append(parse_xml(f'<w:del {nsdecls("w")} w:id="1" w:author="X"><w:r><w:delText>uno</w:delText></w:r>'
                          '<w:r><w:tab/><w:delText>dos</w:delText></w:r></w:del>'))
    p.add_run(" B ")
    p._p.append(parse_xml(f'<w:moveFrom {nsdecls("w")} w:id="2" w:author="X"><w:r><w:t>tres</w:t></w:r></w:moveFrom>'))
    tabla = doc.add_table(rows=2, cols=1)
    tabla.cell(0, 0).text = "fila viva"
    tabla.cell(1, 0).text = "fila borrada"
    tabla.rows[1]._tr.get_or_add_trPr().append(parse_xml(f'<w:del {nsdecls("w")} w:id="3" w:author="X"/>'))
    c = _guardar(doc)
    t = leer("a.docx", c)
    assert t == f"A  B \nfila viva\n\n{documentos.ROTULO_TACHADO}\nuno\tdos\ntres\nfila borrada"
    # el tabulador tachado sustituido pasa a w:delText, no a w:t
    salida = _ida_y_vuelta("a.docx", c, [_r(t, "uno\tdos", "X Y"), _r(t, "borrada", "[OTRO_1]")])
    wr.comprobar_estructura(salida)


def test_reemplazo_dentro_de_un_rotulo_se_ignora():
    doc = docx.Document()
    p = doc.add_paragraph("Hola ")
    p._p.append(parse_xml(f'<w:del {nsdecls("w")} w:id="1" w:author="X"><w:r><w:delText>adiós</w:delText></w:r></w:del>'))
    c = _guardar(doc)
    t = leer("a.docx", c)
    i = t.index("tachado")
    assert leer("a.docx", aplicar("a.docx", c, [R(i, i + 7, "[OTRO_1]")])) == t
    with pytest.raises(ValueError, match="cruza"):  # cruzar el rótulo sí es error
        aplicar("a.docx", c, [R(i, t.index("adiós") + 2, "x")])


def test_anonimizado_conserva_revisiones_y_comentarios(con_revisiones):
    _, _, _, salida = con_revisiones
    wr.comprobar_estructura(salida)
    ps = wr.partes(salida)
    xml = ps["word/document.xml"].decode("utf-8")
    assert xml.count("<w:ins ") == 3 and xml.count("<w:del ") == 1 and "<w:rPrChange " in xml
    assert '<w:delText xml:space="preserve">su tía [K7Q-PERSONA_2] (DNI [K7Q-DNI_2])</w:delText>' in xml
    assert "commentRangeStart" in xml and "commentReference" in xml
    doc = _abrir(salida)
    assert [(c.author, c.initials) for c in doc.comments] == [("Revisor 1", "R1"), ("Revisor 2", "R2")]
    assert doc.comments.get(0).text == "Confirmar con [K7Q-PERSONA_1] el teléfono [K7Q-TELEFONO_1]."
    assert set(re.findall(r'w:author="([^"]*)"', xml)) == {"Revisor 1", "Revisor 2"}
    gente = ps["word/people.xml"].decode("utf-8")
    assert 'w15:author="Revisor 1"' in gente and 'w15:author="Revisor 2"' in gente and "presenceInfo" not in gente
    # el formato de los runs sigue: negrita, cursiva con tamaño, color
    p = doc.paragraphs[1]
    assert p.runs[1].text == "[K7Q-PERSONA_1]" and p.runs[1].bold
    assert p.runs[2].italic and p.runs[2].font.size == Pt(13) and p.runs[3].font.color.rgb == RGBColor(0xC0, 0, 0)
    # el hipervínculo (destino y ayuda) apunta al sustituto, no al correo
    assert "mailto:[K7Q-CORREO_1]" in ps["word/_rels/document.xml.rels"].decode("utf-8")
    assert 'w:tooltip="Escribir a [K7Q-CORREO_1]"' in xml


def test_anonimizado_sin_ningun_dato_real_en_ninguna_parte(con_revisiones):
    _, _, _, salida = con_revisiones
    todo = wr.texto_de_todo(salida)
    for real in wr.REALES:
        assert not wr.aparece(real, todo), real


def test_restaurar_respuesta_de_chatgpt_en_su_word(con_revisiones):
    original, _, _, anonimizado = con_revisiones
    respuesta = wr.respuesta_chatgpt(anonimizado)
    texto = leer("r.docx", respuesta)
    assert "Resumen: [K7Q-PERSONA_1] y su familia" in texto  # la etiqueta partida, entera en el texto
    sust = {s: real for real, s in wr.TABLA.items()}
    restaurado_txt, rs, avisos = restaurar(texto, sust)
    assert avisos == []
    salida = restaurar_docx(respuesta, rs, original)
    wr.comprobar_estructura(salida)
    assert leer("r.docx", salida) == restaurado_txt
    assert "K7Q" not in wr.texto_de_todo(salida)

    ps = wr.partes(salida)
    xml = ps["word/document.xml"].decode("utf-8")
    doc = _abrir(salida)
    # etiqueta partida en dos runs: entera en el primero (con su formato), el segundo vacío
    p = doc.paragraphs[1]
    assert [r.text for r in p.runs[:3]] == ["Titular: ", "Laura Pérez Gómez", ""] and p.runs[1].bold
    assert p.runs[3].italic and p.runs[3].font.size == Pt(13)
    # etiqueta partida en el borde de una inserción: entera en el run de fuera, donde empieza;
    # la inserción de ChatGPT se queda con el resto (y su etiqueta restaurada)
    resumen = doc.paragraphs[2]
    assert resumen.runs[1].text == "Laura Pérez Gómez"
    ins = resumen._p.find(qn("w:ins"))
    assert ins.get(qn("w:author")) == "ChatGPT"
    assert "".join(t.text for t in ins.iter(qn("w:t"))) == " y su familia mantienen el contacto con Pilar Gómez Herrero"
    assert ins.find(f'{qn("w:r")}/{qn("w:rPr")}/{qn("w:b")}') is not None
    # tachados restaurados, los del personal y los de ChatGPT, cada uno con su autor
    tachados = {"".join(t.text for t in d.iter(qn("w:delText"))): d.get(qn("w:author"))
                for d in doc.element.iter(qn("w:del")) if d.getparent().tag != qn("w:rPr")}
    assert tachados == {"su tía Carmen Vidal Soto (DNI 99999900V)": wr.AUTORA, "99999915D": "ChatGPT",
                        " Llamar a Laura Pérez Gómez al 762 345 678.": "ChatGPT"}
    assert set(re.findall(r'w:author="([^"]*)"', xml)) == {wr.AUTORA, wr.AUTOR, "ChatGPT"}
    assert [(c.author, c.initials) for c in doc.comments] == [(wr.AUTORA, "MRG"), (wr.AUTOR, "JBD"), ("ChatGPT", "AI")]
    assert doc.comments.get(0).text == "Confirmar con Laura Pérez Gómez el teléfono 762 345 678."
    assert doc.comments.get(2).text == ("He añadido el contacto de Laura Pérez Gómez "
                                        "(laura.perez@example.com) para el seguimiento.")
    assert "<w:rPrChange " in xml and xml.count("<w:ins ") == 5
    assert doc.tables[0].cell(1, 0).paragraphs[0]._p.find(qn("w:ins")) is not None
    assert f"mailto:{wr.CORREO}" in ps["word/_rels/document.xml.rels"].decode("utf-8")
    assert f'w15:author="{wr.AUTORA}"' in ps["word/people.xml"].decode("utf-8")


def test_restaurar_etiqueta_partida_entre_parrafos():
    """La IA parte una etiqueta con un salto de párrafo: se escribe en el primero y el resto se
    vacía, sin romper la estructura."""
    doc = docx.Document()
    doc.add_paragraph("Hablar con [K7Q-PERSONA")
    doc.add_paragraph("_1] mañana.")
    c = _guardar(doc)
    t = leer("r.docx", c)
    salida = restaurar_docx(c, [R(t.index("[K7Q"), t.index("]") + 1, "Laura Pérez Gómez")])
    wr.comprobar_estructura(salida)
    assert [p.text for p in _abrir(salida).paragraphs] == ["Hablar con Laura Pérez Gómez", " mañana."]


def test_restaurar_sin_original_deja_los_autores(con_revisiones):
    salida = restaurar_docx(wr.respuesta_chatgpt(con_revisiones[3]), [])
    assert {cm.author for cm in _abrir(salida).comments} == {"Revisor 1", "Revisor 2", "ChatGPT"}


# ---------------------------------------------------------------------------- aplicar texto


def test_aplicar_txt_conserva_crlf_y_codificacion():
    original = "Paciente: Laura Pérez\r\nDNI 99999900V\r\n".encode("cp1252")
    t = leer("a.txt", original)
    salida = _ida_y_vuelta("a.txt", original, [_r(t, "Laura Pérez", "[PERSONA_1]")])
    assert salida == "Paciente: [PERSONA_1]\r\nDNI 99999900V\r\n".encode("cp1252")


def test_aplicar_md_utf8_con_bom():
    original = b"\xef\xbb\xbf# Informe\n\nLaura P\xc3\xa9rez\n"
    t = leer("a.md", original)
    salida = _ida_y_vuelta("a.md", original, [_r(t, "Laura Pérez", "Carmen Ruiz")])
    assert salida == b"\xef\xbb\xbf# Informe\n\nCarmen Ruiz\n"


def test_cp1252_con_sustituto_fuera_de_cp1252_pasa_a_utf8():
    salida = _ida_y_vuelta("a.txt", "Peña".encode("cp1252"), [R(0, 4, "Łukasz")])
    assert salida.startswith(b"\xef\xbb\xbf")


# ---------------------------------------------------------------------------- texto_a_docx


def test_texto_a_docx():
    md = (
        "# Informe\n\n"
        "## Datos\n"
        "Texto con **negrita**, *cursiva* y ***ambas***\n"
        "que sigue en la misma línea.\n\n"
        "### Lista\n"
        "- uno con **[PERSONA_1]**\n"
        "  - anidado\n"
        "1. primero\n"
        "2. segundo\n\n"
        "| Campo | Valor |\n"
        "|---|:---:|\n"
        "| Nombre | *Carmen* |\n"
        "| DNI | 1 |\n\n"
        "> cita\n"
    )
    doc = _abrir(texto_a_docx(md))
    assert [(p.style.name, p.text) for p in doc.paragraphs] == [
        ("Heading 1", "Informe"),
        ("Heading 2", "Datos"),
        ("Normal", "Texto con negrita, cursiva y ambas que sigue en la misma línea."),
        ("Heading 3", "Lista"),
        ("List Bullet", "uno con [PERSONA_1]"),
        ("List Bullet 2", "anidado"),
        ("List Number", "primero"),
        ("List Number", "segundo"),
        ("Quote", "cita"),
    ]
    runs = doc.paragraphs[2].runs
    assert [(r.text, bool(r.bold), bool(r.italic)) for r in runs[:6]] == [
        ("Texto con ", False, False), ("negrita", True, False), (", ", False, False),
        ("cursiva", False, True), (" y ", False, False), ("ambas", True, True),
    ]
    tabla = doc.tables[0]
    assert [[c.text for c in f.cells] for f in tabla.rows] == [["Campo", "Valor"], ["Nombre", "Carmen"], ["DNI", "1"]]
    assert tabla.rows[0].cells[0].paragraphs[0].runs[0].bold
    assert tabla.rows[1].cells[1].paragraphs[0].runs[0].italic
    assert "Nombre\tCarmen" in leer("r.docx", texto_a_docx(md))


def test_texto_a_docx_vacio_y_asteriscos_sueltos():
    assert _abrir(texto_a_docx("2 * 3 = 6 y 4*5\n")).paragraphs[0].text == "2 * 3 = 6 y 4*5"
    assert _abrir(texto_a_docx("")).paragraphs == []
