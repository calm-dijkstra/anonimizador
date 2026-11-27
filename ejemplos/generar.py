"""Genera los archivos de ejemplo (datos totalmente inventados) y el informe del tutorial.

    uv run python ejemplos/generar.py

Deja en ejemplos/:
- «Informe social de seguimiento (ejemplo).docx»: un informe como los de verdad (títulos, negritas,
  cursiva, una tabla, una lista, encabezado y pie con el número de página) y en modo revisión,
  como lo deja el equipo: inserciones y tachados de dos profesionales (uno de los tachados lleva
  un teléfono) y dos comentarios suyos, uno con el nombre de una persona.
- «Respuesta de la IA (ejemplo).docx»: lo que devolvería ChatGPT a ese informe anonimizado con
  «Etiquetas numeradas» (sin quitar ni añadir marcas): el mismo Word, con las revisiones del
  equipo (ya como «Revisor 1» y «Revisor 2») y además sus propios cambios con control de cambios
  y un comentario suyo en cada uno explicando por qué. Como hace a veces ChatGPT, marca otros dos
  cambios solo con formato, sin control de cambios (una frase cambiada con resaltado amarillo y una
  frase con un añadido en rojo), y pone en negrita «Propuesta concreta:» (como en
  mockup/revision/maqueta.js). Se hace con el programa de verdad, así que
  las etiquetas cuadran, con su código de informe ([K7Q-PERSONA_1]): el código sale del propio
  texto, de modo que el informe de ejemplo recibe ese mismo código la primera vez que se anonimiza
  (y con «Usar las mismas» después). Lleva a propósito una etiqueta sin código para que salga un
  aviso (exactamente uno: el generador lo comprueba restaurándola).
- LEEME.txt

Y copia el informe a src/anonimizador/web/tutorial/informe-ejemplo.docx, que es el que carga el
botón «Cargar el informe de ejemplo» del tutorial.

Ningún dato es de una persona real: nombres, DNI, teléfonos, correo y dirección son inventados.
"""

from __future__ import annotations

import io
import re
import sys
from pathlib import Path

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.enum.text import WD_COLOR_INDEX
from docx.shared import Pt, RGBColor
from docx.text.run import Run

RAIZ = Path(__file__).resolve().parent.parent
EJEMPLOS = RAIZ / "ejemplos"
WEB_TUTORIAL = RAIZ / "src" / "anonimizador" / "web" / "tutorial"
NOMBRE_INFORME = "Informe social de seguimiento (ejemplo).docx"
NOMBRE_RESPUESTA = "Respuesta de la IA (ejemplo).docx"

# Lo que se practica en el tutorial (paso 4):
# - un dato que el programa no detecta solo (la empresa donde trabaja): «Tapar esto también»;
# - una marca de más (el perro de la familia, que se marca como persona): «Quitar esta marca».
EMPRESA = "Limpiezas Brillante"
PERRO = "Canelo"

# El equipo que revisa el informe (inventado): la trabajadora social que lo firma y el coordinador
TRABAJADORA = ("Lucía Andrade Pons", "LAP")
COORDINADOR = ("Tomás Rivas Llorente", "TRL")
IA = ("ChatGPT", "AI")
FECHA_EQUIPO = "2025-03-04T09:30:00Z"
FECHA_IA = "2025-03-05T12:00:00Z"


# ---------------------------------------------------------------- piezas de Word


def _rpr(run_el) -> str:
    """El formato de un run, para copiarlo en los trozos que salen de él."""
    rpr = run_el.find(qn("w:rPr"))
    return "" if rpr is None else _xml(rpr)


def _xml(el) -> str:
    from lxml import etree
    return etree.tostring(el, encoding="unicode")


class Revisiones:
    """Inserciones, tachados y comentarios con control de cambios (ids únicos en el documento)."""

    def __init__(self, d, primer_id: int = 100):
        self.d = d
        self.n = primer_id

    def _id(self) -> int:
        self.n += 1
        return self.n

    def ins(self, autor, fecha, texto, rpr=""):
        return parse_xml(f'<w:ins {nsdecls("w")} w:id="{self._id()}" w:author="{autor[0]}" w:date="{fecha}">'
                         f'<w:r>{rpr}<w:t xml:space="preserve">{texto}</w:t></w:r></w:ins>')

    def tachado(self, autor, fecha, texto, rpr=""):
        return parse_xml(f'<w:del {nsdecls("w")} w:id="{self._id()}" w:author="{autor[0]}" w:date="{fecha}">'
                         f'<w:r>{rpr}<w:delText xml:space="preserve">{texto}</w:delText></w:r></w:del>')

    def cambiar(self, parrafo, buscado: str, nuevo: str | None, autor, fecha):
        """Tacha `buscado` (dentro de un run del párrafo) y, si hay `nuevo`, lo inserta detrás, con
        el mismo formato. Devuelve (tachado, inserción | None)."""
        t = next(t for t in parrafo._p.iter(qn("w:t")) if buscado in (t.text or ""))
        r = t.getparent()
        rpr = _rpr(r)
        antes, despues = t.text.split(buscado, 1)
        t.text = antes
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        cola = parse_xml(f'<w:r {nsdecls("w")}>{rpr}<w:t xml:space="preserve">{despues}</w:t></w:r>')
        r.addnext(cola)
        tachado = self.tachado(autor, fecha, buscado, rpr)
        r.addnext(tachado)
        insercion = None
        if nuevo:
            insercion = self.ins(autor, fecha, nuevo, rpr)
            tachado.addnext(insercion)
        if not antes:
            r.getparent().remove(r)
        return tachado, insercion

    def parrafo_insertado(self, parrafo, autor, fecha) -> None:
        """Marca el párrafo entero como insertado (también su marca de párrafo)."""
        p = parrafo._p
        ppr = p.get_or_add_pPr()
        marca = parse_xml(f'<w:rPr {nsdecls("w")}><w:ins w:id="{self._id()}" w:author="{autor[0]}" '
                          f'w:date="{fecha}"/></w:rPr>')
        ppr.append(marca)
        for r in [x for x in p if x.tag == qn("w:r")]:
            envoltorio = parse_xml(f'<w:ins {nsdecls("w")} w:id="{self._id()}" w:author="{autor[0]}" '
                                   f'w:date="{fecha}"/>')
            r.addprevious(envoltorio)
            envoltorio.append(r)

    def comentar(self, primero, ultimo, texto: str, autor) -> None:
        """Comentario sobre los elementos de `primero` a `ultimo` (hermanos en un párrafo)."""
        c = self.d.comments.add_comment(text=texto, author=autor[0], initials=autor[1])
        n = c.comment_id
        primero.addprevious(parse_xml(f'<w:commentRangeStart {nsdecls("w")} w:id="{n}"/>'))
        referencia = parse_xml(f'<w:r {nsdecls("w")}><w:commentReference w:id="{n}"/></w:r>')
        ultimo.addnext(referencia)
        ultimo.addnext(parse_xml(f'<w:commentRangeEnd {nsdecls("w")} w:id="{n}"/>'))


def _parrafo(d, *trozos):
    """Párrafo con trozos: texto, o (texto, "b"|"i"|"bi")."""
    p = d.add_paragraph()
    for t in trozos:
        texto, estilo = (t, "") if isinstance(t, str) else t
        r = p.add_run(texto)
        r.bold = "b" in estilo or None
        r.italic = "i" in estilo or None
    return p


def _con(d, texto: str):
    return next(p for p in d.paragraphs if texto in p.text)


def _run_con(p, texto: str):
    return next(r._r for r in p.runs if texto in r.text)


def _partir(parrafo, buscado: str):
    """Aísla `buscado` (dentro de un run del párrafo) en un run propio con el mismo formato y lo
    devuelve."""
    from copy import deepcopy
    t = next(t for t in parrafo._p.iter(qn("w:t")) if buscado in (t.text or ""))
    r = t.getparent()
    assert [c.tag for c in r] in ([qn("w:t")], [qn("w:rPr"), qn("w:t")]), "run con más que texto"
    antes, despues = t.text.split(buscado, 1)
    piezas = []
    for texto in (antes, buscado, despues):
        copia = deepcopy(r)
        tc = copia.find(qn("w:t"))
        tc.text = texto
        tc.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        piezas.append(copia)
    for copia in reversed(piezas):
        r.addnext(copia)
    medio = piezas[1]
    for copia in (piezas[0], piezas[2], r):
        if copia is r or not copia.find(qn("w:t")).text:
            copia.getparent().remove(copia)
    return medio


def _run_al_lado(r_el, texto: str, antes: bool = True):
    """Un run nuevo con el formato de `r_el`, delante (o detrás) de él. Devuelve el Run."""
    from copy import deepcopy
    nuevo = deepcopy(r_el)
    nuevo.find(qn("w:t")).text = texto
    nuevo.find(qn("w:t")).set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    (r_el.addprevious if antes else r_el.addnext)(nuevo)
    return Run(nuevo, None)


def _modo_revision(d) -> None:
    """Word abre el documento con «Control de cambios» activado (w:trackRevisions en settings.xml,
    en su sitio del esquema: antes de w:defaultTabStop)."""
    ajustes = d.settings.element
    marca = parse_xml(f'<w:trackRevisions {nsdecls("w")}/>')
    tope = ajustes.find(qn("w:defaultTabStop"))
    if tope is not None:
        tope.addprevious(marca)
    else:
        ajustes.insert(0, marca)


def _pie_con_pagina(seccion) -> None:
    p = seccion.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Informe social de seguimiento · Página ")
    r.font.size = Pt(9)
    p._p.append(parse_xml(f'<w:fldSimple {nsdecls("w")} w:instr=" PAGE "><w:r><w:rPr><w:sz w:val="18"/></w:rPr>'
                          '<w:t>1</w:t></w:r></w:fldSimple>'))


# ---------------------------------------------------------------- el informe


def informe_docx() -> bytes:
    d = docx.Document()
    estilo = d.styles["Normal"]
    estilo.font.name = "Calibri"
    estilo.font.size = Pt(11)
    rev = Revisiones(d)

    seccion = d.sections[0]
    cab = seccion.header.paragraphs[0]
    cab.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = cab.add_run("Servicios Sociales Comunitarios · Zona Norte")
    r.font.size, r.font.color.rgb = Pt(9), RGBColor(0x59, 0x59, 0x59)
    _pie_con_pagina(seccion)

    t = d.add_heading("Informe social de seguimiento", level=1)
    t.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p = _parrafo(d, "Servicios Sociales Comunitarios · Fecha del informe: 3 de marzo de 2025")
    p.runs[0].font.color.rgb = RGBColor(0x59, 0x59, 0x59)

    d.add_heading("Datos de identificación", level=2)
    filas = [
        ("Persona titular", "Rosalía Ferrer Ibáñez"),
        ("DNI", "99999999R"),
        ("Domicilio", "Calle de los Almendros 14, 2.º B"),
        ("Localidad", "Alcalá de Guadaíra"),
        ("Teléfono", "762 48 73 90"),
        ("Correo", "rosalia.ferrer@example.com"),
        ("Nº de expediente", "SS-2025/01473"),
    ]
    tabla = d.add_table(rows=len(filas), cols=2)
    tabla.style = "Table Grid"
    for i, (k, v) in enumerate(filas):
        tabla.cell(i, 0).text = k
        tabla.cell(i, 0).paragraphs[0].runs[0].bold = True
        tabla.cell(i, 1).text = v

    d.add_heading("Composición familiar", level=2)
    p = _parrafo(d, ("Rosalía Ferrer Ibáñez", "b"), " (38 años) vive con sus dos hijos, ", ("Iker", "b"),
                 " (9 años) y ", ("Noa", "b"), " (6 años), en un piso de alquiler. El padre de los menores, "
                 "Javier Molina Ruiz, con teléfono 755 21 98 47, vive en otra ciudad y mantiene contacto con "
                 "ellos cada dos semanas.")
    # el coordinador quita el teléfono del padre: queda tachado (y hay que taparlo igual)
    rev.cambiar(p, ", con teléfono 755 21 98 47", None, COORDINADOR, FECHA_EQUIPO)
    _parrafo(d, f"Con ellos vive también su perro, {PERRO}, al que los niños están muy unidos.")

    d.add_heading("Situación actual", level=2)
    p = _parrafo(d, f"Rosalía trabaja a media jornada en {EMPRESA}, una empresa de limpieza del polígono. Refiere ",
                 ("dificultades para pagar el alquiler", "b"),
                 " desde que le redujeron las horas en enero. Los dos menores están escolarizados en el "
                 "CEIP Los Olivos; su tutora, Marta Salinas Vega, informa de buena adaptación. "
                 "Iker ha mejorado mucho en lectura este trimestre.")
    rev.cambiar(p, "en enero", "a principios de enero", TRABAJADORA, FECHA_EQUIPO)
    _parrafo(d, "En la entrevista lo resume así: ", ("«Lo que más me preocupa es que los niños no noten nada»", "i"),
             ".")

    d.add_heading("Intervención realizada", level=2)
    for texto in ("Ayuda de emergencia para el alquiler, ya tramitada.",
                  "Derivación al programa de refuerzo escolar de Cáritas: Iker y Noa empezarán en abril.",
                  f"Rosalía ha pedido en {EMPRESA} volver a la jornada completa."):
        d.add_paragraph(texto, style="List Bullet")
    nuevo = d.add_paragraph("Orientación sobre el bono social de electricidad.", style="List Bullet")
    rev.parrafo_insertado(nuevo, TRABAJADORA, FECHA_EQUIPO)

    d.add_heading("Valoración y propuesta", level=2)
    p = _parrafo(d, "La familia cuenta con el apoyo de la abuela materna, Pilar Ibáñez Soler, que vive en el "
                    "mismo barrio y recoge a los niños del colegio. Se propone ",
                 ("seguimiento mensual", "b"), " y revisar la situación económica dentro de tres meses.")
    seguimiento = _run_con(p, "seguimiento mensual")
    seguimiento.addnext(rev.ins(COORDINADOR, FECHA_EQUIPO, ", con coordinación trimestral con el colegio,"))
    rev.comentar(p.runs[0]._r, p.runs[0]._r,
                 "Confirmar con Pilar Ibáñez Soler si puede seguir recogiendo a los niños cuando Rosalía "
                 "vuelva a la jornada completa.", TRABAJADORA)
    rev.comentar(seguimiento, seguimiento.getnext(),
                 "De acuerdo. Lo revisamos en la reunión de coordinación de mayo.", COORDINADOR)
    _parrafo(d, ("Trabajadora social: ", "b"), "Lucía Andrade Pons")

    _modo_revision(d)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- la respuesta de la IA


def respuesta_docx(anonimizado: bytes, tabla: dict[str, str]) -> bytes:
    """El Word anonimizado, revisado por ChatGPT en modo revisión: sus cambios, cada uno con un
    comentario que explica el porqué. Una etiqueta va a propósito sin el código ([PERSONA_1])."""
    d = docx.Document(io.BytesIO(anonimizado))
    rev = Revisiones(d, primer_id=900)
    titular = tabla["Rosalía Ferrer Ibáñez"]
    sin_codigo = re.sub(r"^\[[A-Z2-9]{3}-", "[", titular)   # [K7Q-PERSONA_1] -> [PERSONA_1]
    assert sin_codigo != titular

    # 1. «Refiere» → «Cuenta que tiene» (tono menos clínico)
    p = _con(d, "una empresa de limpieza del polígono")
    tachado, insercion = rev.cambiar(p, "Refiere ", "Cuenta que tiene ", IA, FECHA_IA)
    rev.comentar(tachado, insercion, "Cambio «refiere» por una expresión más cercana: es probable que la "
                                     "familia lea el informe y así suena menos a expediente.", IA)

    # 2. Una fortaleza de la familia al final de la valoración
    p = _con(d, "La familia cuenta con el apoyo")
    insercion = rev.ins(IA, FECHA_IA, f" {titular} se muestra muy implicada en el bienestar de sus hijos, "
                                      "lo que es un buen punto de partida.")
    p._p.append(insercion)
    rev.comentar(insercion, insercion, "Añado una fortaleza: conviene que la valoración recoja también los "
                                       "recursos de la familia, no solo las dificultades.", IA)

    # 3. Una propuesta concreta, en un párrafo nuevo (con la etiqueta sin código: el aviso del ejemplo),
    #    con «Propuesta concreta:» en negrita y la fecha en negrita y resaltada
    firma = _con(d, "Trabajadora social")
    nuevo = firma.insert_paragraph_before()
    nuevo.add_run("Propuesta concreta:").bold = True
    nuevo.add_run(f" entrevista mensual con {sin_codigo} en el centro y revisión de la situación económica ")
    junio = nuevo.add_run("en junio")
    junio.bold, junio.font.highlight_color = True, WD_COLOR_INDEX.YELLOW
    nuevo.add_run(".")
    rev.parrafo_insertado(nuevo, IA, FECHA_IA)
    inss = nuevo._p.findall(qn("w:ins"))
    rev.comentar(inss[0], inss[-1], "Concreto la propuesta con una fecha para que el seguimiento sea fácil de "
                                    "comprobar en la próxima revisión.", IA)

    # Cambios marcados solo con formato, sin control de cambios (ChatGPT lo hace a veces):
    # 4. una frase cambiada, con lo añadido resaltado en amarillo
    p = _con(d, "Derivación al programa de refuerzo escolar")
    abril = _partir(p, "abril.")
    _run_al_lado(abril, "la primera semana de").font.highlight_color = WD_COLOR_INDEX.YELLOW
    _run_al_lado(abril, " ")
    # 5. una frase con un añadido, toda en rojo
    frase = f"{tabla['Iker']} ha mejorado mucho en lectura este trimestre."
    p = _con(d, "ha mejorado mucho en lectura")
    roja = _partir(p, frase)
    roja.find(qn("w:t")).text = frase[:-1] + ", según su tutora."
    Run(roja, None).font.color.rgb = RGBColor(0xC0, 0x00, 0x00)

    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


LEEME = """ARCHIVOS DE EJEMPLO DEL ANONIMIZADOR
=====================================

Estos archivos sirven para practicar sin usar informes de verdad.
Todos los nombres y datos son inventados.

1. «{informe}»
   Un informe en modo revisión, como lo deja el equipo: tiene cambios
   marcados (texto añadido y tachado) de dos profesionales y dos comentarios.
   Ábrelo en el Anonimizador (paso 1, «Anonimizar»).
   Verás también el texto tachado y los comentarios, al final: se tapan
   igual que el resto.
   Elige «Etiquetas numeradas» y no quites ni añadas ninguna marca.
   Copia o descarga el resultado: el Word anonimizado conserva los cambios
   marcados y los comentarios, y los nombres de quien los hizo pasan a ser
   «Revisor 1» y «Revisor 2».
   Fíjate en el código del informe (paso 1, junto al nombre): tres letras
   o números que van delante de cada etiqueta, como [{codigo}-PERSONA_1].
   Si el programa te dice que ya lo anonimizaste, elige «Usar las mismas».

2. «{respuesta}»
   Es lo que contestaría ChatGPT a ese Word anonimizado: el mismo documento,
   con sus propios cambios marcados y un comentario suyo en cada uno.
   Como hace a veces ChatGPT, otros dos cambios no van marcados como
   cambios sino con formato: una frase con un añadido resaltado en amarillo
   («Intervención realizada») y otra en rojo («Situación actual»). Y pone
   en negrita «Propuesta concreta:» en el párrafo que añade.
   Arrástralo a «Restaurar» (o ábrelo con «Elegir Word»).
   El programa sabrá de qué informe viene por el código de las etiquetas
   («Viene de: … (código {codigo})») y devolverá los nombres reales.
   El Word restaurado conserva el formato (también el resaltado y el rojo),
   los cambios marcados y los comentarios, con los nombres reales también
   dentro de ellos y con quien hizo cada cambio («Revisor 1» vuelve a ser
   su nombre).
   Verás un aviso a propósito: la IA ha quitado el código a una etiqueta.
   Pulsa el botón del aviso para arreglarlo.

Si usas «Nombres inventados» en vez de «Etiquetas numeradas», la respuesta de
ejemplo no encajará. Para practicar con nombres inventados, usa el tutorial
(botón «¿Cómo funciona?», arriba en el programa): allí la respuesta de la IA
se prepara para la forma que elijas.

Recuerda: con informes reales, revisa siempre lo que se ha marcado antes de
copiarlo a la IA.
"""


def respuesta_ia(informe: bytes) -> tuple[bytes, str]:
    """Anonimiza el informe con el programa de verdad (sin tocar marcas, «Etiquetas numeradas») en
    un historial en memoria, descarga el Word anonimizado y le pone los cambios «de ChatGPT».
    Comprueba que la respuesta se reconoce por el código y que al restaurarla sale un único aviso.
    Devuelve (Word de la respuesta, código)."""
    from fastapi.testclient import TestClient

    from anonimizador.historial import CifradorNulo, Historial
    from anonimizador.servidor import crear_app

    h = Historial(":memory:", CifradorNulo())
    app = crear_app(h, exigir_token=False)
    app.state.preparacion.listo.wait(600)
    tut = {"X-Tutorial": "1"}
    with TestClient(app) as c:
        assert c.post("/api/tutorial").status_code == 200
        a = c.post("/api/analizar", headers=tut, files={"archivo": (NOMBRE_INFORME, informe)})
        a.raise_for_status()
        a = a.json()
        r = c.post("/api/anonimizar", headers=tut, json={
            "documento_id": a["documento_id"], "modo": "etiquetas", "excluidos": [], "tapar": [],
            "quitar": [], "usar_previo": None})
        r.raise_for_status()
        r = r.json()
        anon = c.get(f"/api/informes/{r['informe_id']}/anonimizado", headers=tut)
        anon.raise_for_status()
        respuesta = respuesta_docx(anon.content, {f["valor"]: f["sustituto"] for f in r["tabla"]})

        # comprobación: se reconoce por el código y sale exactamente un aviso
        s = c.post("/api/respuestas", headers=tut, files={"archivo": (NOMBRE_RESPUESTA, respuesta)})
        s.raise_for_status()
        s = s.json()
        assert s["candidatos"][0]["informe_id"] == r["informe_id"] and s["candidatos"][0]["confianza"] == "seguro"
        rest = c.post(f"/api/respuestas/{s['respuesta_id']}/restaurar", headers=tut,
                      json={"informe_id": r["informe_id"]}).json()
        assert len(rest["avisos"]) == 1, rest["avisos"]
        return respuesta, r["codigo"]


def main() -> None:
    sys.path.insert(0, str(RAIZ / "src"))
    informe = informe_docx()
    EJEMPLOS.mkdir(exist_ok=True)
    WEB_TUTORIAL.mkdir(parents=True, exist_ok=True)
    (EJEMPLOS / NOMBRE_INFORME).write_bytes(informe)
    (WEB_TUTORIAL / "informe-ejemplo.docx").write_bytes(informe)
    respuesta, codigo = respuesta_ia(informe)
    (EJEMPLOS / NOMBRE_RESPUESTA).write_bytes(respuesta)
    leeme = LEEME.format(informe=NOMBRE_INFORME, respuesta=NOMBRE_RESPUESTA, codigo=codigo)
    (EJEMPLOS / "LEEME.txt").write_text(leeme.replace("\n", "\r\n"), encoding="utf-8-sig", newline="")
    print("Hecho:", ", ".join(p.name for p in sorted(EJEMPLOS.iterdir()) if p.suffix in (".docx", ".txt")),
          f"(código {codigo})")


if __name__ == "__main__":
    main()
