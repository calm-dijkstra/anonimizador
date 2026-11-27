"""Un Word «rico» (datos ficticios) para comprobar la estructura de la vista previa y que ni
anonimizar ni restaurar tocan nada del formato: resaltado, colores, fuentes y tamaños mezclados,
lista numerada (de estilo y propia «a)»), tabla anidada con celdas unidas en horizontal y en
vertical, fila borrada, encabezado y pie, nota al pie, comentarios con respuestas
(commentsExtended), movimientos y cambios de formato (rPrChange, pPrChange) con control de
cambios. Y la respuesta «de ChatGPT» a su versión anonimizada, con lo que suele hacer una IA en
modo revisión: inserciones y tachados con etiquetas, una etiqueta partida, texto resaltado y en
color para marcar diferencias, un cambio de formato y un comentario que responde a otro.
"""

from __future__ import annotations

import io
import re

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt, RGBColor
from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
W15 = "http://schemas.microsoft.com/office/word/2012/wordml"
FECHA = "2025-05-06T09:00:00Z"
FECHA_IA = "2025-05-07T11:00:00Z"
AUTORA, AUTOR = "Elena Soto Marín", "Raúl Pardo Vera"
INICIALES = {AUTORA: "ESM", AUTOR: "RPV"}

TABLA = {
    "Ana Belén Ruiz Lago": "[Q4M-PERSONA_1]",
    "Hugo Ruiz Lago": "[Q4M-PERSONA_2]",
    "Rosa Lago Peña": "[Q4M-PERSONA_3]",
    "71234567K": "[Q4M-DNI_1]",
    "798 112 233": "[Q4M-TELEFONO_1]",
    "Calle Olmo 14, 2.º B": "[Q4M-DIRECCION_1]",
    "Getafe": "[Q4M-LOCALIDAD_1]",
    "EXP-2025/0412": "[Q4M-EXPEDIENTE_1]",
    "ana.ruiz@example.com": "[Q4M-CORREO_1]",
}


def _run(texto: str, rpr: str = "") -> str:
    return f'<w:r>{rpr}<w:t xml:space="preserve">{texto}</w:t></w:r>'


def _envoltorio(etiqueta: str, n: int, autor: str, contenido: str, fecha: str = FECHA):
    return parse_xml(f'<w:{etiqueta} {nsdecls("w")} w:id="{n}" w:author="{autor}" w:date="{fecha}">'
                     f"{contenido}</w:{etiqueta}>")


def _del_run(texto: str, rpr: str = "") -> str:
    return f'<w:r>{rpr}<w:delText xml:space="preserve">{texto}</w:delText></w:r>'


def _parte(doc, nombre: str, tipo: str, rel: str, xml: str) -> None:
    parte = Part(PackURI(nombre), tipo, xml.encode("utf-8"), doc.part.package)
    doc.part.relate_to(parte, rel)


def _numeracion_propia(doc) -> str:
    """Añade a numbering.xml una lista «a)», «b)»… (con «i.» en el segundo nivel); da su numId."""
    numbering = doc.part.numbering_part.element
    abstracto = parse_xml(
        f'<w:abstractNum {nsdecls("w")} w:abstractNumId="90"><w:multiLevelType w:val="hybridMultilevel"/>'
        '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="lowerLetter"/><w:lvlText w:val="%1)"/>'
        '<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr></w:lvl>'
        '<w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="lowerRoman"/><w:lvlText w:val="%2."/>'
        '<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="1440" w:hanging="360"/></w:pPr></w:lvl>'
        '</w:abstractNum>')
    primero_num = numbering.find(qn("w:num"))
    if primero_num is not None:
        primero_num.addprevious(abstracto)
    else:
        numbering.append(abstracto)
    numbering.append(parse_xml(f'<w:num {nsdecls("w")} w:numId="90"><w:abstractNumId w:val="90"/></w:num>'))
    return "90"


def _con_lista(p, num_id: str, nivel: int = 0) -> None:
    p._p.get_or_add_pPr().append(parse_xml(
        f'<w:numPr {nsdecls("w")}><w:ilvl w:val="{nivel}"/><w:numId w:val="{num_id}"/></w:numPr>'))


def _ids_de_parrafo(doc) -> None:
    """w14:paraId en los párrafos de los comentarios (Word siempre los pone; los usa
    commentsExtended para saber qué comentario responde a cuál)."""
    for i, p in enumerate(doc.part._comments_part.element.iter(qn("w:p"))):
        if p.get(f"{{{W14}}}paraId") is None:
            p.set(f"{{{W14}}}paraId", f"{0x10A0B000 + i:08X}")


def _ultimo_para_id(comentario) -> str:
    return list(comentario._comment_elm.iter(qn("w:p")))[-1].get(f"{{{W14}}}paraId")  # noqa: SLF001


def _hilos(doc, pares: list[tuple[object, object | None, bool]]) -> None:
    """commentsExtended.xml: (comentario, al que responde | None, resuelto)."""
    _ids_de_parrafo(doc)
    filas = []
    for c, padre, hecho in pares:
        attrs = f'w15:paraId="{_ultimo_para_id(c)}" w15:done="{1 if hecho else 0}"'
        if padre is not None:
            attrs += f' w15:paraIdParent="{_ultimo_para_id(padre)}"'
        filas.append(f"<w15:commentEx {attrs}/>")
    xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
           f'<w15:commentsEx xmlns:w15="{W15}">{"".join(filas)}</w15:commentsEx>')
    partes = {p.partname: p for p in doc.part.package.iter_parts()}
    existente = partes.get("/word/commentsExtended.xml")
    if existente is not None:
        existente._blob = xml.encode("utf-8")
    else:
        _parte(doc, "/word/commentsExtended.xml",
               "application/vnd.openxmlformats-officedocument.wordprocessingml.commentsExtended+xml",
               "http://schemas.microsoft.com/office/2011/relationships/commentsExtended", xml)


def _people(doc, autores: list[str]) -> None:
    xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w15:people xmlns:w15="{W15}">'
           + "".join(f'<w15:person w15:author="{a}"><w15:presenceInfo w15:providerId="None" '
                     f'w15:userId="{a}"/></w15:person>' for a in autores)
           + "</w15:people>")
    _parte(doc, "/word/people.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.people+xml",
           "http://schemas.microsoft.com/office/2011/relationships/people", xml)


def informe_rico() -> bytes:
    s = TABLA
    d = docx.Document()
    d.add_heading("Informe de valoración social", level=1)
    d.add_paragraph("Datos de la unidad familiar", style="Heading 2")

    # fuentes, tamaños, colores, resaltado, sombreado, subrayado doble, versalitas, superíndice
    p = d.add_paragraph("Persona usuaria: ")
    r = p.add_run("Ana Belén ")
    r.bold, r.font.name, r.font.size = True, "Arial", Pt(12)
    r = p.add_run("Ruiz Lago")
    r.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
    r._r.get_or_add_rPr().append(parse_xml(f'<w:highlight {nsdecls("w")} w:val="yellow"/>'))
    r = p.add_run(", DNI 71234567K")
    r._r.get_or_add_rPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="D9E2F3"/>'))
    r = p.add_run(", tel. ")
    r.font.small_caps = True
    r = p.add_run("798 112 233")
    r._r.get_or_add_rPr().append(parse_xml(f'<w:u {nsdecls("w")} w:val="double"/>'))
    r = p.add_run(" (ver nota)")
    r.font.superscript = True
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    # nota al pie
    p = d.add_paragraph("Domicilio en Calle Olmo 14, 2.º B, Getafe")
    p._p.append(parse_xml(f'<w:r {nsdecls("w")}><w:rPr><w:vertAlign w:val="superscript"/></w:rPr>'
                          '<w:footnoteReference w:id="1"/></w:r>'))
    p.add_run(".")

    # lista numerada de estilo y una propia «a)» con segundo nivel «i.»
    for texto in ("Convive con su hijo Hugo Ruiz Lago.", "Su madre, Rosa Lago Peña, la apoya."):
        d.add_paragraph(texto, style="List Number")
    propia = _numeracion_propia(d)
    for texto, nivel in (("Ayuda de emergencia", 0), ("Alquiler", 1), ("Suministros", 1), ("Comedor escolar", 0)):
        _con_lista(d.add_paragraph(texto), propia, nivel)

    # control de cambios del personal: tachado, inserción, movimiento, cambio de formato de run y de párrafo
    p = d.add_paragraph("Contacto: ")
    p._p.append(_envoltorio("del", 21, AUTORA, _del_run("798 112 233")))
    p._p.append(_envoltorio("ins", 22, AUTORA, _run("ana.ruiz@example.com", "<w:rPr><w:i/></w:rPr>")))
    r = p.add_run(" (preferente)")
    r.bold = True
    r._r.get_or_add_rPr().append(parse_xml(
        f'<w:rPrChange {nsdecls("w")} w:id="23" w:author="{AUTOR}" w:date="{FECHA}"><w:rPr/></w:rPrChange>'))
    p._p.get_or_add_pPr().append(parse_xml(
        f'<w:pPrChange {nsdecls("w")} w:id="24" w:author="{AUTOR}" w:date="{FECHA}"><w:pPr/></w:pPrChange>'))
    p = d.add_paragraph("Expediente ")
    p._p.append(_envoltorio("moveFrom", 25, AUTOR, _run("EXP-2025/0412")))
    p = d.add_paragraph("Referencia: ")
    p._p.append(_envoltorio("moveTo", 26, AUTOR, _run("EXP-2025/0412")))

    # tabla: celdas unidas en horizontal y en vertical, una tabla anidada y una fila borrada
    t = d.add_table(rows=4, cols=3)
    t.style = "Table Grid"
    t.cell(0, 0).merge(t.cell(0, 2)).text = "Miembros de la unidad familiar"
    t.cell(1, 0).text, t.cell(1, 1).text, t.cell(1, 2).text = "Nombre", "Relación", "Observaciones"
    t.cell(2, 0).text, t.cell(2, 1).text = "Hugo Ruiz Lago", "Hijo"
    t.cell(3, 0).text, t.cell(3, 1).text = "Rosa Lago Peña", "Madre"
    unida = t.cell(2, 2).merge(t.cell(3, 2))
    unida.paragraphs[0].text = "Viven en Getafe"
    anidada = unida.add_table(rows=1, cols=2)
    anidada.style = "Table Grid"
    anidada.cell(0, 0).text, anidada.cell(0, 1).text = "Teléfono", "798 112 233"
    tcpr = t.cell(1, 0)._tc.get_or_add_tcPr()
    tcpr.append(parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="E7E6E6"/>'))
    fila = t.add_row()
    fila.cells[0].text = "Fila quitada"
    fila._tr.get_or_add_trPr().append(parse_xml(f'<w:del {nsdecls("w")} w:id="27" w:author="{AUTORA}" w:date="{FECHA}"/>'))

    p = d.add_paragraph("Se propone seguimiento quincenal con Ana Belén Ruiz Lago.")
    c1 = d.add_comment(p.runs[0], text="Confirmar la fecha con Ana Belén Ruiz Lago.", author=AUTORA,
                       initials=INICIALES[AUTORA])
    c2 = d.add_comment(p.runs[0], text="Hecho: llamada el lunes.", author=AUTOR, initials=INICIALES[AUTOR])

    seccion = d.sections[0]
    seccion.header.paragraphs[0].text = "Servicios Sociales · EXP-2025/0412"
    pie = seccion.footer.paragraphs[0]
    pie.text = "Página "
    pie.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pie._p.append(parse_xml(f'<w:fldSimple {nsdecls("w")} w:instr=" PAGE "><w:r><w:t>1</w:t></w:r></w:fldSimple>'))

    _parte(d, "/word/footnotes.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml",
           RT.FOOTNOTES,
           f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:footnotes xmlns:w="{W}">'
           '<w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>'
           '<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/></w:r></w:p>'
           '</w:footnote><w:footnote w:id="1"><w:p><w:pPr><w:pStyle w:val="FootnoteText"/></w:pPr>'
           '<w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:footnoteRef/></w:r>'
           '<w:r><w:t xml:space="preserve"> Según el padrón; lo confirma Rosa Lago Peña.</w:t></w:r></w:p></w:footnote>'
           "</w:footnotes>")
    _hilos(d, [(c1, None, False), (c2, c1, True)])
    _people(d, [AUTORA, AUTOR])
    d.core_properties.author = AUTORA
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def respuesta_rica(anonimizado: bytes, s: dict[str, str] = TABLA) -> bytes:
    """Lo que devolvería ChatGPT revisando el Word anonimizado en modo revisión."""
    d = docx.Document(io.BytesIO(anonimizado))
    titular, tel, exp_ = s["Ana Belén Ruiz Lago"], s["798 112 233"], s["EXP-2025/0412"]
    parrafos = d.paragraphs

    # 1. un párrafo nuevo, insertado entero, con una etiqueta resaltada en verde y texto en rojo
    p = parrafos[3].insert_paragraph_before()
    p._p.append(_envoltorio("ins", 801, "ChatGPT", _run("Resumen: ") + _run(
        titular, '<w:rPr><w:highlight w:val="green"/></w:rPr>') + _run(
        " necesita apoyo urgente", '<w:rPr><w:color w:val="FF0000"/><w:b/></w:rPr>') + _run("."), FECHA_IA))
    # la marca de párrafo también es nueva
    p._p.get_or_add_pPr().append(parse_xml(
        f'<w:rPr {nsdecls("w")}><w:ins w:id="802" w:author="ChatGPT" w:date="{FECHA_IA}"/></w:rPr>'))

    # 2. «Se propone…»: tacha la etiqueta y la escribe partida en dos runs con otro formato
    p = next(x for x in d.paragraphs if x.text.startswith("Se propone"))
    t = next(t for t in p._p.iter(qn("w:t")) if titular in (t.text or ""))
    antes, despues = t.text.split(titular)
    t.text = antes
    r = t.getparent()
    corte = len(titular) // 2
    r.addnext(parse_xml(f'<w:r {nsdecls("w")}><w:t xml:space="preserve">{despues}</w:t></w:r>'))
    r.addnext(_envoltorio("ins", 803, "ChatGPT",
                          _run(titular[:corte], '<w:rPr><w:color w:val="C00000"/></w:rPr>')
                          + _run(titular[corte:], '<w:rPr><w:color w:val="C00000"/><w:u w:val="single"/></w:rPr>'),
                          FECHA_IA))
    r.addnext(_envoltorio("del", 804, "ChatGPT", _del_run(titular), FECHA_IA))
    p._p.append(_envoltorio("ins", 805, "ChatGPT", _run(f" Llamar al {tel}."), FECHA_IA))

    # 3. cambio de formato: pone en cursiva el expediente del encabezado de la tabla de contactos
    p = next(x for x in d.paragraphs if x.text.startswith("Referencia"))
    for r in p._p.iter(qn("w:r")):
        rpr = r.find(qn("w:rPr"))
        if rpr is None:
            rpr = parse_xml(f'<w:rPr {nsdecls("w")}/>')
            r.insert(0, rpr)
        rpr.append(parse_xml(f'<w:i {nsdecls("w")}/>'))
        rpr.append(parse_xml(f'<w:rPrChange {nsdecls("w")} w:id="{806 + len(list(p._p.iter(qn("w:rPrChange"))))}" '
                             f'w:author="ChatGPT" w:date="{FECHA_IA}"><w:rPr/></w:rPrChange>'))

    # 4. comentario de ChatGPT que responde al primero del personal, y otro suyo nuevo
    comentarios = list(d.comments)
    p = next(x for x in d.paragraphs if x.text.startswith("Se propone"))
    c3 = d.add_comment(p.runs[0], text=f"Propongo citar a {titular} el martes.", author="ChatGPT", initials="AI")
    p = next(x for x in d.paragraphs if x.text.startswith("Contacto"))
    c4 = d.add_comment(p.runs[0], text=f"Revisar el expediente {exp_}.", author="ChatGPT", initials="AI")
    ext = {pp.partname: pp for pp in d.part.package.iter_parts()}.get("/word/commentsExtended.xml")
    raiz = etree.fromstring(ext.blob)
    _ids_de_parrafo(d)
    for c, padre in ((c3, comentarios[0]), (c4, None)):
        el = etree.SubElement(raiz, f"{{{W15}}}commentEx")
        el.set(f"{{{W15}}}paraId", _ultimo_para_id(c))
        if padre is not None:
            el.set(f"{{{W15}}}paraIdParent", _ultimo_para_id(padre))
        el.set(f"{{{W15}}}done", "0")
    ext._blob = etree.tostring(raiz, xml_declaration=True, encoding="UTF-8", standalone=True)

    # 5. en la nota al pie, ChatGPT tacha el nombre
    for parte in d.part.package.iter_parts():
        if str(parte.partname) == "/word/footnotes.xml":
            raiz = etree.fromstring(parte.blob)
            t = next(t for t in raiz.iter(qn("w:t")) if s["Rosa Lago Peña"] in (t.text or ""))
            antes, despues = t.text.split(s["Rosa Lago Peña"])
            t.text = antes
            r = t.getparent()
            r.addnext(etree.fromstring(f'<w:r xmlns:w="{W}"><w:t xml:space="preserve">{despues}</w:t></w:r>'))
            r.addnext(etree.fromstring(f'<w:del xmlns:w="{W}" w:id="850" w:author="ChatGPT" w:date="{FECHA_IA}">'
                                       f'<w:r><w:delText>{s["Rosa Lago Peña"]}</w:delText></w:r></w:del>'))
            parte._blob = etree.tostring(raiz, xml_declaration=True, encoding="UTF-8", standalone=True)
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def reemplazos_de(texto: str, tabla: dict[str, str], clase) -> list:
    rs = []
    for real, sust in tabla.items():
        rs += [clase(m.start(), m.end(), sust) for m in re.finditer(re.escape(real), texto)]
    return sorted(rs, key=lambda r: r.inicio)
