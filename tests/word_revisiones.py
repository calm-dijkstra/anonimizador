"""Words de prueba con control de cambios y comentarios (datos ficticios), y comprobaciones de que
un .docx está bien formado. Lo usan test_documentos.py y test_integracion.py."""

from __future__ import annotations

import io
import re
import zipfile

import docx
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt, RGBColor
from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W15 = "http://schemas.microsoft.com/office/word/2012/wordml"
FECHA = "2025-03-03T10:00:00Z"

# Autores reales (personal del servicio, inventados) y sus iniciales
AUTORA, AUTOR = "Marta Ruiz Gil", "Jorge Blanco Díaz"
CUENTA = "marta.ruiz@ayto.example.org"   # identidad de cuenta en people.xml
CORREO = "laura.perez@example.com"

# Lo que hay que tapar (lo que el detector encontraría) y el sustituto de cada cosa
TABLA = {
    "Laura Pérez Gómez": "[K7Q-PERSONA_1]",
    "99999915D": "[K7Q-DNI_1]",
    "Carmen Vidal Soto": "[K7Q-PERSONA_2]",
    "99999900V": "[K7Q-DNI_2]",
    "Pilar Gómez Herrero": "[K7Q-PERSONA_3]",
    "762 345 678": "[K7Q-TELEFONO_1]",
    "Daniel Ruiz Pérez": "[K7Q-PERSONA_4]",
    "SS-2024/00871": "[K7Q-EXPEDIENTE_1]",
    CORREO: "[K7Q-CORREO_1]",
    "Alcorcón": "[K7Q-LOCALIDAD_1]",
}
REALES = [*TABLA, AUTORA, AUTOR, CUENTA, "MRG", "JBD"]


def _ins(autor, n, xml_runs):
    return parse_xml(f'<w:ins {nsdecls("w")} w:id="{n}" w:author="{autor}" w:date="{FECHA}">{xml_runs}</w:ins>')


def _del(autor, n, texto, rpr=""):
    return parse_xml(f'<w:del {nsdecls("w")} w:id="{n}" w:author="{autor}" w:date="{FECHA}">'
                     f'<w:r>{rpr}<w:delText xml:space="preserve">{texto}</w:delText></w:r></w:del>')


def _run(texto, rpr=""):
    return f'<w:r>{rpr}<w:t xml:space="preserve">{texto}</w:t></w:r>'


def _people(doc, personas):
    """people.xml con identidad de cuenta (presenceInfo), como lo deja Word con Microsoft 365."""
    xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w15:people xmlns:w15="{W15}">'
           + "".join(f'<w15:person w15:author="{a}"><w15:presenceInfo w15:providerId="AD" '
                     f'w15:userId="S::{u}::0f1e2d3c"/></w15:person>' for a, u in personas)
           + "</w15:people>").encode("utf-8")
    parte = Part(PackURI("/word/people.xml"),
                 "application/vnd.openxmlformats-officedocument.wordprocessingml.people+xml", xml, doc.part.package)
    doc.part.relate_to(parte, "http://schemas.microsoft.com/office/2011/relationships/people")


def informe_con_revisiones() -> bytes:
    """Informe en modo revisión: inserciones y tachados de dos autores (uno con un DNI y un nombre
    tachados), un cambio de formato, comentarios con datos personales, runs con formato distinto,
    una tabla con una inserción, encabezado, hipervínculo mailto y people.xml."""
    d = docx.Document()
    d.add_heading("Informe de seguimiento", level=1)

    p = d.add_paragraph("Titular: ")
    p.add_run("Laura ").bold = True
    r = p.add_run("Pérez")
    r.italic = True
    r.font.size = Pt(13)
    r = p.add_run(" Gómez")
    r.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
    p.add_run(", DNI 99999915D, vecina de Alcorcón.")

    # tachado (con un nombre y un DNI) e inserción de la trabajadora social
    p = d.add_paragraph("Vive con ")
    p._p.append(_del(AUTORA, 11, "su tía Carmen Vidal Soto (DNI 99999900V)"))
    p._p.append(_ins(AUTORA, 12, _run("su abuela, Pilar Gómez Herrero")))
    p.add_run(", que la ayuda con los niños.")

    # inserción y cambio de formato del coordinador
    p = d.add_paragraph("Teléfono: ")
    p._p.append(_ins(AUTOR, 13, _run("762 345 678")))
    r = p.add_run(" (solo mañanas)")
    r.italic = True
    r._r.get_or_add_rPr().append(parse_xml(
        f'<w:rPrChange {nsdecls("w")} w:id="14" w:author="{AUTOR}" w:date="{FECHA}"><w:rPr/></w:rPrChange>'))

    p = d.add_paragraph("Correo: ")
    rid = d.part.relate_to(f"mailto:{CORREO}", RT.HYPERLINK, is_external=True)
    p._p.append(parse_xml(f'<w:hyperlink {nsdecls("w", "r")} r:id="{rid}" w:tooltip="Escribir a {CORREO}">'
                          f'{_run(CORREO, "<w:rPr><w:u w:val=\"single\"/></w:rPr>")}</w:hyperlink>'))

    tabla = d.add_table(rows=2, cols=2)
    tabla.style = "Table Grid"
    tabla.cell(0, 0).text, tabla.cell(0, 1).text = "Menor", "Expediente"
    celda = tabla.cell(1, 0).paragraphs[0]
    celda._p.append(_ins(AUTORA, 15, _run("Daniel Ruiz Pérez", "<w:rPr><w:b/></w:rPr>")))
    tabla.cell(1, 1).text = "SS-2024/00871"  # suelto en la celda: se tapa por ser el del encabezado

    p = d.add_paragraph("Se propone seguimiento mensual.")
    d.add_comment(p.runs[0], text="Confirmar con Laura Pérez Gómez el teléfono 762 345 678.",
                  author=AUTORA, initials="MRG")
    d.add_comment(d.paragraphs[1].runs[1:4], text="¿Seguro que el DNI es 99999915D?", author=AUTOR,
                  initials="JBD")

    d.sections[0].header.paragraphs[0].text = "Servicios Sociales · Expediente SS-2024/00871"
    props = d.core_properties
    props.author, props.last_modified_by = AUTORA, AUTOR
    props.title = "Informe de Laura Pérez Gómez"
    _people(d, [(AUTORA, CUENTA), (AUTOR, "jorge.blanco@ayto.example.org")])
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


# ---------------------------------------------------------------- la respuesta «de ChatGPT»


def _partir(t_el, corte: int, rpr_segundo: str):
    """Parte el w:t `t_el` en dos runs en `corte`; el segundo con otro formato."""
    r = t_el.getparent()
    texto = t_el.text
    t_el.text = texto[:corte]
    t_el.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    nuevo = parse_xml(f'<w:r {nsdecls("w")}>{rpr_segundo}<w:t xml:space="preserve">{texto[corte:]}</w:t></w:r>')
    r.addnext(nuevo)
    return nuevo


def respuesta_chatgpt(anonimizado: bytes, s: dict[str, str] = TABLA) -> bytes:
    """Lo que devolvería ChatGPT con «revisa este Word en modo revisión»: conserva lo del personal
    y añade sus propias inserciones, tachados y comentarios alrededor de las etiquetas. Además:
    una etiqueta partida en dos runs y otra partida justo en el borde de una inserción.
    `s`: valor real -> sustituto (el que ha puesto el programa al anonimizar)."""
    d = docx.Document(io.BytesIO(anonimizado))
    cuerpo = d.paragraphs
    titular, abuela = s["Laura Pérez Gómez"], s["Pilar Gómez Herrero"]
    dni, tel, exp_, correo = s["99999915D"], s["762 345 678"], s["SS-2024/00871"], s[CORREO]

    # 1. «Titular: …» — la etiqueta, partida en dos runs con formato distinto («[K7Q-PER» + «SONA_1]»)
    p = cuerpo[1]
    t = next(t for t in p._p.iter(qn("w:t")) if titular in (t.text or ""))
    _partir(t, t.text.index(titular) + len(titular) // 2, '<w:rPr><w:i/><w:color w:val="1F4E79"/></w:rPr>')

    # 2. Párrafo nuevo de ChatGPT: «[K7Q-PERSO» normal + inserción «NA_1] y su familia…»
    corte = len(titular) - 4
    nuevo = cuerpo[2].insert_paragraph_before("Resumen: ")
    nuevo._p.append(parse_xml(f'<w:r {nsdecls("w")}><w:t xml:space="preserve">{titular[:corte]}</w:t></w:r>'))
    nuevo._p.append(_ins("ChatGPT", 901, _run(f"{titular[corte:]} y su familia mantienen el contacto con {abuela}",
                                              "<w:rPr><w:b/></w:rPr>")))
    nuevo._p.append(parse_xml(f'<w:r {nsdecls("w")}><w:t xml:space="preserve">.</w:t></w:r>'))

    # 3. «Se propone seguimiento mensual.»: ChatGPT tacha una frase con etiquetas e inserta otra
    p = next(x for x in d.paragraphs if x.text.startswith("Se propone"))
    p._p.append(_del("ChatGPT", 902, f" Llamar a {titular} al {tel}."))
    p._p.append(_ins("ChatGPT", 903, _run(f" Revisar con {titular} el expediente {exp_}.")))
    run = p.add_run(f" Contacto: {tel}.")
    d.add_comment(run, text=f"He añadido el contacto de {titular} ({correo}) para el seguimiento.",
                  author="ChatGPT", initials="AI")

    # 4. El tachado del personal se queda; ChatGPT tacha además la etiqueta del DNI de la titular
    p = cuerpo[1]
    t = next(t for t in p._p.iter(qn("w:t")) if dni in (t.text or ""))
    antes, despues = t.text.split(dni)
    t.text = antes
    r = t.getparent()
    r.addnext(parse_xml(f'<w:r {nsdecls("w")}><w:t xml:space="preserve">{despues}</w:t></w:r>'))
    r.addnext(_del("ChatGPT", 904, dni))
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


# ---------------------------------------------------------------- comprobaciones


def partes(contenido: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(contenido)) as z:
        return {n: z.read(n) for n in z.namelist()}


def comprobar_estructura(contenido: bytes) -> None:
    """Lo que hace saltar «contenido ilegible» en Word: XML mal formado, comentarios cuyos ids no
    cuadran entre document.xml y comments.xml, ids de revisión repetidos, relaciones rotas,
    texto suelto (w:t dentro de w:del o w:delText fuera de él)."""
    ps = partes(contenido)
    arboles = {}
    for nombre, datos in ps.items():
        if nombre.endswith((".xml", ".rels")):
            arboles[nombre] = etree.fromstring(datos)  # bien formado
    doc = arboles["word/document.xml"]
    w = lambda x: f"{{{W}}}{x}"  # noqa: E731
    marcas = {e.get(w("id")) for e in doc.iter(w("commentRangeStart"), w("commentReference"))}
    fines = {e.get(w("id")) for e in doc.iter(w("commentRangeEnd"))}
    if marcas:
        comentarios = {e.get(w("id")) for e in arboles["word/comments.xml"].iter(w("comment"))}
        assert marcas == comentarios, (marcas, comentarios)
        inicios = {e.get(w("id")) for e in doc.iter(w("commentRangeStart"))}
        assert inicios == fines
    for nombre, raiz in arboles.items():
        if not nombre.startswith("word/") or nombre.endswith(".rels"):
            continue
        ids = [e.get(w("id")) for e in raiz.iter(w("ins"), w("del"), w("rPrChange"), w("pPrChange"))
               if e.getparent() is not None and e.getparent().tag not in (w("rPr"), w("trPr"))]
        assert len(ids) == len(set(ids)), f"ids de revisión repetidos en {nombre}"
        for d_ in raiz.iter(w("del")):
            assert not list(d_.iter(w("t"))), f"w:t dentro de w:del en {nombre}"
        for dt in raiz.iter(w("delText")):
            assert any(a.tag in (w("del"), w("moveFrom")) for a in dt.iterancestors()), nombre
    # cada relación interna apunta a una parte que existe
    for nombre, raiz in arboles.items():
        if not nombre.endswith(".rels"):
            continue
        base = nombre.replace("_rels/", "").removesuffix(".rels").rsplit("/", 1)[0] if "/" in nombre else ""
        for rel in raiz:
            if rel.get("TargetMode") == "External":
                continue
            destino = rel.get("Target")
            ruta = destino.lstrip("/") if destino.startswith("/") else (f"{base}/{destino}" if base else destino)
            partes_ruta = []
            for trozo in ruta.split("/"):
                if trozo == "..":
                    partes_ruta.pop()
                elif trozo and trozo != ".":
                    partes_ruta.append(trozo)
            assert "/".join(partes_ruta) in ps, f"{nombre}: {destino} no existe"
    docx.Document(io.BytesIO(contenido))  # python-docx lo abre


def texto_de_todo(contenido: bytes) -> str:
    """Todo el texto del paquete: cada parte XML (texto y atributos, sin escapes) y los .rels."""
    salida = []
    for nombre, datos in partes(contenido).items():
        if nombre.endswith((".xml", ".rels")):
            raiz = etree.fromstring(datos)
            for el in raiz.iter():
                if isinstance(el.tag, str):
                    salida += [v for v in el.attrib.values()]
                salida.append(el.text or "")
                salida.append(el.tail or "")
            salida.append(datos.decode("utf-8", "ignore"))
        else:
            salida.append(nombre)
    return "\n".join(salida)


def aparece(valor: str, texto: str) -> bool:
    return re.search(r"(?<!\w)" + re.escape(valor) + r"(?!\w)", texto) is not None
