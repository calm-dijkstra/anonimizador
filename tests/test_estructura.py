"""Estructura para la vista previa «como en Word» (documentos.leer_con_estructura y compañía) y
fidelidad del Word al anonimizar y al restaurar: solo cambian los textos y los autores. Datos
ficticios."""

from __future__ import annotations

import io
import re
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import docx
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from lxml import etree

from anonimizador import documentos
from anonimizador.documentos import (aplicar, aplicar_a_texto, estructura_de_texto, leer, leer_con_estructura,
                                     restaurar_docx, restaurar_docx_detalle, texto_a_docx)
from anonimizador.nucleo.restaurar import restaurar

import word_revisiones as wr
import word_rico as rico

RAIZ = Path(__file__).resolve().parent.parent
EJEMPLOS = Path(__file__).parent / "ejemplos"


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


# ---------------------------------------------------------------- recorrer la estructura


def _bloques_de(est: dict):
    def de(bloques):
        for b in bloques:
            yield b
            if b["tipo"] in ("cuadro", "nota"):
                yield from de(b["bloques"])
            elif b["tipo"] == "tabla":
                for fila in b["filas"]:
                    for celda in fila["celdas"]:
                        yield from de(celda["bloques"])
    for s in est["secciones"]:
        yield from de(s["bloques"])
    for c in est["comentarios"]:
        yield from de(c["bloques"])


def _parrafos(est: dict) -> list[dict]:
    return [b for b in _bloques_de(est) if b["tipo"] == "parrafo"]


def _trozos(est: dict) -> list[dict]:
    return [x for p in _parrafos(est) for x in p["contenido"] if "inicio" in x]


def _texto_parrafo(texto: str, p: dict) -> str:
    return "".join(texto[x["inicio"]:x["fin"]] for x in p["contenido"] if "inicio" in x)


def comprobar_cobertura(texto: str, est: dict, fuera: set[int] | None = None) -> None:
    """Cada carácter del documento, cubierto por un trozo exactamente una vez; sin cubrir, solo
    ``fuera`` (separadores y rótulos de un Word) o, en un texto, los saltos de línea."""
    assert est["largo"] == len(texto)
    veces = [0] * len(texto)
    for t in _trozos(est):
        assert 0 <= t["inicio"] < t["fin"] <= len(texto), t
        for i in range(t["inicio"], t["fin"]):
            veces[i] += 1
    assert max(veces, default=0) <= 1, "un carácter cubierto dos veces"
    sin_cubrir = {i for i, v in enumerate(veces) if v == 0}
    if fuera is None:
        assert all(texto[i] in "\r\n" for i in sin_cubrir), [texto[i] for i in sin_cubrir][:10]
    else:
        assert sin_cubrir == fuera, (sorted(sin_cubrir - fuera)[:10], sorted(fuera - sin_cubrir)[:10])


def _estructura_de_un_word(contenido: bytes) -> set[int]:
    """Posiciones de los separadores y rótulos (lo que no es del documento) en el texto leído."""
    tokens = documentos._Docx(contenido).tokens()
    fuera, pos = set(), 0
    for clase, _, t in tokens:
        if clase in ("S", "E"):
            fuera.update(range(pos, pos + len(t)))
        pos += len(t)
    return fuera


def comprobar_word(contenido: bytes) -> tuple[str, dict]:
    texto, est = leer_con_estructura("a.docx", contenido)
    assert texto == leer("a.docx", contenido)
    comprobar_cobertura(texto, est, _estructura_de_un_word(contenido))
    import json
    json.dumps(est)  # serializable
    return texto, est


# ---------------------------------------------------------------- los documentos de muestra


def _muestras_word() -> dict[str, bytes]:
    import test_documentos as td
    import test_integracion as ti

    muestras = {p.name: p.read_bytes() for p in (RAIZ / "ejemplos").glob("*.docx")}
    muestras["tutorial"] = (RAIZ / "src" / "anonimizador" / "web" / "tutorial" / "informe-ejemplo.docx").read_bytes()
    muestras["docx_ejemplo"] = td.docx_ejemplo()
    muestras["integracion"] = ti.informe_docx()
    original = wr.informe_con_revisiones()
    t = leer("a.docx", original)
    anon = aplicar("a.docx", original, rico.reemplazos_de(t, wr.TABLA, R))
    muestras["revisiones"] = original
    muestras["revisiones_anonimizado"] = anon
    muestras["respuesta_chatgpt"] = wr.respuesta_chatgpt(anon)
    rico_o = rico.informe_rico()
    rico_a = aplicar("a.docx", rico_o, rico.reemplazos_de(leer("a.docx", rico_o), rico.TABLA, R))
    muestras["rico"] = rico_o
    muestras["rico_anonimizado"] = rico_a
    muestras["rico_respuesta"] = rico.respuesta_rica(rico_a)
    muestras["markdown"] = texto_a_docx((EJEMPLOS / "01_familia_menores.txt").read_text(encoding="utf-8")
                                        + "\n\n## Lista\n\n- uno **dos**\n  - tres\n1. cuatro\n\n| a | b |\n|---|---|\n| c | d |\n")
    # tachados partidos, movimientos, fila borrada
    d = docx.Document()
    p = d.add_paragraph("A ")
    p._p.append(parse_xml(f'<w:del {nsdecls("w")} w:id="1" w:author="X"><w:r><w:delText>uno</w:delText></w:r>'
                          '<w:r><w:tab/><w:delText>dos</w:delText></w:r></w:del>'))
    p.add_run(" B ")
    p._p.append(parse_xml(f'<w:moveFrom {nsdecls("w")} w:id="2" w:author="X"><w:r><w:t>tres</w:t></w:r></w:moveFrom>'))
    tabla = d.add_table(rows=2, cols=1)
    tabla.cell(0, 0).text = "fila viva"
    tabla.cell(1, 0).text = "fila borrada"
    tabla.rows[1]._tr.get_or_add_trPr().append(parse_xml(f'<w:del {nsdecls("w")} w:id="3" w:author="X"/>'))
    muestras["tachados"] = _guardar(d)
    return muestras


@pytest.fixture(scope="module")
def muestras() -> dict[str, bytes]:
    return _muestras_word()


def test_cobertura_exacta_en_todos_los_word(muestras):
    for nombre, contenido in muestras.items():
        try:
            comprobar_word(contenido)
        except AssertionError as e:
            raise AssertionError(f"{nombre}: {e}") from e


@pytest.mark.parametrize("ruta", sorted(EJEMPLOS.glob("*.txt")), ids=lambda p: p.stem)
def test_cobertura_exacta_en_textos(ruta):
    contenido = ruta.read_bytes()
    for nombre in ("a.txt", "a.md"):
        texto, est = leer_con_estructura(nombre, contenido)
        assert texto == leer(nombre, contenido)
        comprobar_cobertura(texto, est)


def test_cobertura_markdown_con_todo():
    md = ("# Título **con negrita**\n\nUn párrafo con *cursiva*, ***las dos*** y `código`.\r\n"
          "- viñeta\n  - anidada\n3) numerada\n> cita **fuerte**\n---\n"
          "| Nombre | Notas |\n|:--|--:|\n| Laura | *ok* |\nsigue | sin tubo final\n"
          "```\ncódigo **sin** formato\n```\n   \n|solo\n")
    est = estructura_de_texto(md, "md")
    comprobar_cobertura(md, est)
    ps = _parrafos(est)
    titulo = ps[0]
    assert titulo["titulo"] == 1 and _texto_parrafo(md, titulo) == "# Título **con negrita**"
    negrita = [x for x in titulo["contenido"] if x.get("formato", {}).get("negrita")]
    assert [md[x["inicio"]:x["fin"]] for x in negrita] == ["con negrita"]
    marcas = [md[x["inicio"]:x["fin"]] for x in titulo["contenido"] if x.get("marca")]
    assert marcas == ["# ", "**", "**"]
    cursivas = {md[x["inicio"]:x["fin"]] for x in _trozos(est) if x.get("formato", {}).get("cursiva")}
    assert {"cursiva", "las dos", "ok"} <= cursivas
    listas = [p["lista"] for p in ps if "lista" in p]
    assert listas == [{"etiqueta": "•", "nivel": 0, "formato": "bullet"}, {"etiqueta": "•", "nivel": 1, "formato": "bullet"},
                      {"etiqueta": "3)", "nivel": 0, "formato": "decimal"}]
    tabla = next(b for b in _bloques_de(est) if b["tipo"] == "tabla")
    assert [f.get("separador", False) for f in tabla["filas"]] == [False, True, False]
    celdas = [[_texto_parrafo(md, c["bloques"][0]) for c in f["celdas"]] for f in tabla["filas"]]
    assert celdas[0] == ["| Nombre |", " Notas |"] and celdas[2] == ["| Laura |", " *ok* |"]
    cabecera = [x for x in tabla["filas"][0]["celdas"][0]["bloques"][0]["contenido"] if not x.get("marca")]
    assert [md[x["inicio"]:x["fin"]] for x in cabecera] == ["Nombre"] and cabecera[0]["formato"] == {"negrita": True}
    codigo = [p for p in ps if p.get("estilo") == "codigo"]
    assert _texto_parrafo(md, codigo[1]) == "código **sin** formato"
    assert codigo[1]["contenido"][0]["formato"] == {"fuente": "Consolas"}


def test_texto_plano_un_parrafo_por_linea():
    t = "Uno\r\n\r\nDos\tTres\n"
    est = estructura_de_texto(t, "txt")
    comprobar_cobertura(t, est)
    assert [_texto_parrafo(t, p) for p in _parrafos(est)] == ["Uno", "", "Dos\tTres", ""]
    assert est["formato"] == "txt" and est["comentarios"] == [] and est["rangos"]["tachado"] is None


# ---------------------------------------------------------------- lo que lleva un Word rico


@pytest.fixture(scope="module")
def rico_leido():
    return comprobar_word(rico.informe_rico())


def _parrafo_que_empieza(texto, est, inicio):
    return next(p for p in _parrafos(est) if _texto_parrafo(texto, p).startswith(inicio))


def test_formato_de_runs(rico_leido):
    texto, est = rico_leido
    p = _parrafo_que_empieza(texto, est, "Persona usuaria")
    fmt = {texto[x["inicio"]:x["fin"]]: x.get("formato", {}) for x in p["contenido"] if "inicio" in x}
    assert fmt["Ana Belén "] == {"negrita": True, "fuente": "Arial", "tamano": 12.0}
    assert fmt["Ruiz Lago"] == {"color": "1F4E79", "resaltado": "FFFF00"}
    assert fmt[", DNI 71234567K"] == {"fondo": "D9E2F3"}
    assert fmt[", tel. "] == {"versalitas": True}
    assert fmt["798 112 233"] == {"subrayado": "double"}
    assert fmt[" (ver nota)"] == {"posicion": "superindice"}
    assert p["alineacion"] == "justificado"
    assert est["por_defecto"]["tamano"] == 11.0 and est["por_defecto"]["fuente"]
    titulo = _parrafo_que_empieza(texto, est, "Informe de valoración")
    assert titulo["titulo"] == 1 and titulo["estilo"] == "Heading1"
    assert titulo["contenido"][0]["formato"]["negrita"] is True  # del estilo
    assert _parrafo_que_empieza(texto, est, "Datos de la unidad")["titulo"] == 2


def test_listas_con_su_etiqueta(rico_leido):
    texto, est = rico_leido
    etiquetas = [(_texto_parrafo(texto, p), p["lista"]["etiqueta"], p["lista"]["nivel"])
                 for p in _parrafos(est) if "lista" in p]
    assert etiquetas == [("Convive con su hijo Hugo Ruiz Lago.", "1.", 0), ("Su madre, Rosa Lago Peña, la apoya.", "2.", 0),
                         ("Ayuda de emergencia", "a)", 0), ("Alquiler", "i.", 1), ("Suministros", "ii.", 1),
                         ("Comedor escolar", "b)", 0)]
    alquiler = _parrafo_que_empieza(texto, est, "Alquiler")
    assert alquiler["sangria"] == {"izquierda": 72.0, "primera_linea": -18.0}


def test_tablas_unidas_y_anidadas(rico_leido):
    texto, est = rico_leido
    tabla = next(b for b in est["secciones"][1]["bloques"] if b["tipo"] == "tabla")
    assert tabla["bordes"] is True and len(tabla["columnas"]) == 3
    primera = tabla["filas"][0]["celdas"]
    assert len(primera) == 1 and primera[0]["colspan"] == 3
    assert tabla["filas"][1]["celdas"][0]["fondo"] == "E7E6E6"
    unida = tabla["filas"][2]["celdas"][2]
    assert unida["rowspan"] == 2 and unida["columna"] == 2
    anidada = next(b for b in unida["bloques"] if b["tipo"] == "tabla")
    assert [_texto_parrafo(texto, c["bloques"][0]) for c in anidada["filas"][0]["celdas"]] == ["Teléfono", "798 112 233"]
    sigue = tabla["filas"][3]["celdas"][2]
    assert sigue["continua"] is True and sigue["columna"] == 2
    borrada = tabla["filas"][4]
    assert est["revisiones"][borrada["revs"][0]]["tipo"] == "fila_borrada"
    trozo = borrada["celdas"][0]["bloques"][0]["contenido"][0]
    assert trozo["tachado"] is True and texto[trozo["inicio"]:trozo["fin"]] == "Fila quitada"


def test_secciones_notas_encabezado_y_pie(rico_leido):
    texto, est = rico_leido
    assert [s["tipo"] for s in est["secciones"]] == ["encabezado", "cuerpo", "notas_pie", "pie"]
    assert est["secciones"][1]["pagina"]["ancho"] > 500
    nota = est["secciones"][2]["bloques"][0]
    assert nota["numero"] == 1 and nota["id"] == "1"
    assert nota["bloques"][0]["contenido"][0] == {"objeto": "marca_nota", "numero": 1}
    referencia = next(x for p in _parrafos(est) for x in p["contenido"] if x.get("objeto") == "nota_pie")
    assert referencia == {"objeto": "nota_pie", "id": "1", "numero": 1}
    pie = est["secciones"][3]["bloques"][0]
    assert _texto_parrafo(texto, pie) == "Página 1" and pie["alineacion"] == "centro"


def test_revisiones_y_tachados_en_su_sitio(rico_leido):
    texto, est = rico_leido
    ini, fin = est["rangos"]["tachado"]
    assert texto[ini - len(documentos.ROTULO_TACHADO) - 1:ini - 1] == documentos.ROTULO_TACHADO
    p = _parrafo_que_empieza(texto, est, "Contacto")
    trozos = [x for x in p["contenido"] if "inicio" in x]
    tipos = [[est["revisiones"][r]["tipo"] for r in x.get("revs", [])] for x in trozos]
    assert tipos == [[], ["borrado"], ["insercion"], ["formato"]]
    tachado = trozos[1]
    assert tachado["tachado"] is True and ini <= tachado["inicio"] < fin
    assert texto[tachado["inicio"]:tachado["fin"]] == "798 112 233"
    assert est["revisiones"][p["revs"][0]]["tipo"] == "formato"  # pPrChange
    autores = [a["nombre"] for a in est["autores"]]
    assert {autores[r["autor"]] for r in est["revisiones"]} == {rico.AUTORA, rico.AUTOR}
    movido = _parrafo_que_empieza(texto, est, "Expediente")
    x = [x for x in movido["contenido"] if "inicio" in x][1]
    assert est["revisiones"][x["revs"][0]]["tipo"] == "movido_desde" and x["tachado"]
    movido = _parrafo_que_empieza(texto, est, "Referencia")
    x = [x for x in movido["contenido"] if "inicio" in x][1]
    assert est["revisiones"][x["revs"][0]]["tipo"] == "movido_a" and "tachado" not in x
    assert [r["id"] for r in est["revisiones"]] == list(range(len(est["revisiones"])))


def test_comentarios_con_ancla_e_hilo(rico_leido):
    texto, est = rico_leido
    c1, c2 = est["comentarios"]
    assert texto[c1["ancla"]["inicio"]:c1["ancla"]["fin"]] == "Se propone seguimiento quincenal con Ana Belén Ruiz Lago."
    assert c2["padre"] == c1["id"] and c2["resuelto"] is True and c1["padre"] is None
    assert est["autores"][c1["autor"]] == {"nombre": rico.AUTORA, "iniciales": "ESM"}
    ini, fin = est["rangos"]["comentarios"]
    cuerpo = c1["bloques"][0]["contenido"][0]
    assert ini <= cuerpo["inicio"] and texto[cuerpo["inicio"]:cuerpo["fin"]] == "Confirmar la fecha con Ana Belén Ruiz Lago."
    p = _parrafo_que_empieza(texto, est, "Se propone")
    objetos = [x["objeto"] for x in p["contenido"] if "objeto" in x]
    assert objetos.count("comentario_inicio") == 2 and objetos.count("comentario") == 2


def test_respuesta_de_la_ia_con_sus_marcas(muestras):
    texto, est = comprobar_word(muestras["rico_respuesta"])
    p = _parrafo_que_empieza(texto, est, "Resumen")
    trozos = [x for x in p["contenido"] if "inicio" in x]
    chatgpt = [a["nombre"] for a in est["autores"]].index("ChatGPT")
    assert all(est["revisiones"][x["revs"][0]]["autor"] == chatgpt for x in trozos)
    assert est["revisiones"][p["revs"][0]]["tipo"] == "marca_insertada"
    assert trozos[1]["formato"] == {"resaltado": "00FF00"}
    assert trozos[2]["formato"] == {"color": "FF0000", "negrita": True}
    autores = [a["nombre"] for a in est["autores"]]
    assert set(autores) == {"Revisor 1", "Revisor 2", "ChatGPT"}  # por orden de aparición
    hilo = [c for c in est["comentarios"] if c["padre"] is not None]
    assert len(hilo) == 2  # la respuesta del personal y la de ChatGPT al primer comentario
    nombres = sorted(est["autores"][c["autor"]]["nombre"] for c in hilo)
    assert nombres[0] == "ChatGPT" and nombres[1].startswith("Revisor ")
    # la respuesta de ejemplo: cambios marcados solo con formato (resaltado, rojo) y una negrita
    texto, est = comprobar_word(muestras["Respuesta de la IA (ejemplo).docx"])
    fmt = {texto[x["inicio"]:x["fin"]]: x.get("formato", {}) for x in _trozos(est)}
    assert fmt["la primera semana de"] == {"resaltado": "FFFF00"}
    assert next(f for t, f in fmt.items() if t.endswith("según su tutora.")) == {"color": "C00000"}
    assert fmt["Propuesta concreta:"] == {"negrita": True}


# ---------------------------------------------------------------- restaurar: texto, posiciones y estructura


def test_restaurar_detalle_coincide_con_restaurar_docx(muestras):
    original = rico.informe_rico()
    respuesta = muestras["rico_respuesta"]
    texto = leer("r.docx", respuesta)
    sust = {v: k for k, v in rico.TABLA.items()}
    restaurado, rs, avisos = restaurar(texto, sust)
    det = restaurar_docx_detalle(respuesta, rs, original)
    assert det.contenido == restaurar_docx(respuesta, rs, original) or leer("r.docx", det.contenido) == restaurado
    assert det.texto == restaurado == leer("r.docx", det.contenido)
    comprobar_cobertura(det.texto, det.estructura, _estructura_de_un_word(det.contenido))
    for p in range(len(restaurado) + 1):
        assert det.posicion(p) == p and det.posicion(p, fin=True) == p
    assert {a["nombre"] for a in det.estructura["autores"]} == {rico.AUTORA, rico.AUTOR, "ChatGPT"}


def test_restaurar_etiqueta_partida_entre_parrafos_cuadra_posiciones():
    doc = docx.Document()
    doc.add_paragraph("Hablar con [K7Q-PERSONA")
    doc.add_paragraph("_1] mañana con [K7Q-PERSONA_2].")
    c = _guardar(doc)
    t = leer("r.docx", c)
    rs = [R(t.index("[K7Q-PERSONA\n"), t.index("_1]") + 3, "Laura Pérez Gómez"),
          R(t.index("[K7Q-PERSONA_2]"), t.index("[K7Q-PERSONA_2]") + 15, "Pilar Gómez")]
    estricto = aplicar_a_texto(t, rs)
    det = restaurar_docx_detalle(c, rs)
    assert det.texto == leer("r.docx", det.contenido) == "Hablar con Laura Pérez Gómez\n mañana con Pilar Gómez."
    assert estricto != det.texto
    # las marcas (posiciones sobre el texto estricto) caen sobre los valores en el texto del Word
    for valor in ("Laura Pérez Gómez", "Pilar Gómez"):
        i = estricto.index(valor)
        a, b = det.posicion(i), det.posicion(i + len(valor), fin=True)
        assert det.texto[a:b] == valor
    i = estricto.index("mañana")
    assert det.texto[det.posicion(i):det.posicion(i + 6, fin=True)] == "mañana"
    assert det.posicion(len(estricto)) == len(det.texto)
    comprobar_cobertura(det.texto, det.estructura, _estructura_de_un_word(det.contenido))


# ---------------------------------------------------------------- fidelidad del Word


_AUTORIA = {f"{{{wr.W}}}author", f"{{{wr.W}}}initials", f"{{{wr.W15}}}author"}
_T = {f"{{{wr.W}}}t", f"{{{wr.W}}}delText", f"{{{wr.W}}}instrText"}
_ESPACIO = "{http://www.w3.org/XML/1998/namespace}space"


def _tipos(contenido_tipos: bytes) -> dict[str, str]:
    raiz = etree.fromstring(contenido_tipos)
    defecto = {e.get("Extension").lower(): e.get("ContentType") for e in raiz if e.tag.endswith("Default")}
    propios = {e.get("PartName"): e.get("ContentType") for e in raiz if e.tag.endswith("Override")}
    return defecto, propios


def comparar_paquetes(antes: bytes, despues: bytes, texto_puede_cambiar, libres: set[str] = frozenset(),
                      sin_cuentas: bool = False) -> list[str]:
    """Compara parte por parte. En el XML (tras canonicalizar) solo pueden cambiar: el texto de
    w:t / w:delText / w:instrText que ``texto_puede_cambiar`` acepte, w:author / w:initials /
    w15:author, y el destino de las relaciones externas (mailto:) que lo acepte. ``libres``: partes
    que pueden cambiar entero (propiedades del documento). Devuelve los cambios vistos."""
    a, b = wr.partes(antes), wr.partes(despues)
    assert set(a) == set(b), (set(a) ^ set(b))
    vistos: list[str] = []
    for nombre in sorted(a):
        if nombre in libres:
            continue
        if nombre == "[Content_Types].xml":
            ta, tb = _tipos(a[nombre]), _tipos(b[nombre])
            for parte in [n for n in a if n != nombre]:
                ext = parte.rsplit(".", 1)[-1].lower()
                assert ta[1].get("/" + parte, ta[0].get(ext)) == tb[1].get("/" + parte, tb[0].get(ext)), parte
            continue
        if not nombre.endswith((".xml", ".rels")):
            assert a[nombre] == b[nombre], nombre
            continue
        ra, rb = etree.fromstring(a[nombre]), etree.fromstring(b[nombre])
        cambios_parte: list[str] = []

        def igual(x, y, ruta):
            assert x.tag == y.tag, (nombre, ruta, x.tag, y.tag)
            ax, ay = dict(x.attrib), dict(y.attrib)
            for atr in _AUTORIA & (set(ax) | set(ay)):
                assert (atr in ax) == (atr in ay), (nombre, ruta, atr)
                if ax.pop(atr, None) != ay.pop(atr, None):
                    cambios_parte.append(f"autor {ruta}")
            if x.tag in _T:
                ax.pop(_ESPACIO, None), ay.pop(_ESPACIO, None)
                if (x.text or "") != (y.text or ""):
                    assert texto_puede_cambiar(x.text or ""), (nombre, ruta, x.text, y.text)
                    cambios_parte.append(f"texto {x.text!r} -> {y.text!r}")
            else:
                assert (x.text or "") == (y.text or ""), (nombre, ruta, x.text, y.text)
            if nombre.endswith(".rels") and ax.get("TargetMode") == "External" and ax.get("Target") != ay.get("Target"):
                assert texto_puede_cambiar(ax["Target"]), (nombre, ax["Target"])
                cambios_parte.append(f"destino {ax['Target']!r}")
                ax.pop("Target"), ay.pop("Target")
            for atr in [k for k in ax if etree.QName(k).localname in documentos._ATRIBUTOS_LIBRES]:
                if ax[atr] != ay.get(atr):  # textos alternativos, ayudas de hipervínculo, campos simples
                    assert texto_puede_cambiar(ax[atr]), (nombre, ruta, atr, ax[atr])
                    cambios_parte.append(f"atributo {ax[atr]!r}")
                    ax.pop(atr), ay.pop(atr, None)
            assert ax == ay, (nombre, ruta, ax, ay)
            assert (x.tail or "") == (y.tail or ""), (nombre, ruta)
            hx = [h for h in x if not (sin_cuentas and h.tag == f"{{{wr.W15}}}presenceInfo")]
            hy = list(y)
            assert len(hx) == len(hy), (nombre, ruta, [h.tag for h in hx], [h.tag for h in hy])
            for i, (h1, h2) in enumerate(zip(hx, hy)):
                igual(h1, h2, f"{ruta}/{etree.QName(h1).localname if isinstance(h1.tag, str) else '?'}[{i}]")

        igual(ra, rb, etree.QName(ra).localname)
        if not cambios_parte and not (sin_cuentas and nombre == "word/people.xml"):
            # sin nada que pueda cambiar: idéntica tras canonicalizar
            assert etree.tostring(ra, method="c14n") == etree.tostring(rb, method="c14n"), nombre
        vistos += [f"{nombre}: {c}" for c in cambios_parte]
    return vistos


def _fragmentos(valores) -> re.Pattern:
    """Un texto «puede cambiar» si lleva algún trozo de un valor (una etiqueta partida entre runs
    deja trozos como «[Q4M-PERS» y «ONA_1]»)."""
    trozos = set()
    for v in valores:
        for n in range(4, len(v) + 1):
            trozos.update(v[i:i + n] for i in range(len(v) - n + 1))
    return re.compile("|".join(re.escape(t) for t in sorted(trozos, key=len, reverse=True)))


def test_anonimizar_solo_cambia_textos_y_autores():
    original = rico.informe_rico()
    texto = leer("a.docx", original)
    anon = aplicar("a.docx", original, rico.reemplazos_de(texto, rico.TABLA, R))
    patron = _fragmentos(rico.TABLA)
    cambios = comparar_paquetes(original, anon, lambda s: bool(patron.search(s)),
                                libres={"docProps/core.xml", "docProps/app.xml"}, sin_cuentas=True)
    assert any("texto" in c for c in cambios) and any("autor" in c for c in cambios)
    assert any(c.startswith("word/footnotes.xml") for c in cambios)  # la nota al pie también se tapa
    # y lo que no tenía datos sigue idéntico byte a byte tras canonicalizar: estilos, numeración, ajustes…
    assert not any(c.startswith(("word/styles.xml", "word/numbering.xml", "word/settings.xml",
                                 "word/commentsExtended.xml", "word/_rels")) for c in cambios)


def test_restaurar_solo_cambia_textos_y_autores(muestras):
    original = rico.informe_rico()
    respuesta = muestras["rico_respuesta"]
    texto = leer("r.docx", respuesta)
    sust = {v: k for k, v in rico.TABLA.items()}
    _, rs, _ = restaurar(texto, sust)
    salida = restaurar_docx(respuesta, rs, original)
    wr.comprobar_estructura(salida)
    patron = _fragmentos(rico.TABLA.values())
    cambios = comparar_paquetes(respuesta, salida, lambda s: bool(patron.search(s)))
    assert any("autor" in c for c in cambios) and any("texto" in c for c in cambios)
    assert any(c.startswith("word/people.xml: autor") for c in cambios)
    # la etiqueta partida en dos runs con formato distinto: entera en el primero, el segundo vacío
    ps = wr.partes(salida)["word/document.xml"].decode("utf-8")
    assert "Ana Belén Ruiz Lago</w:t>" in ps
    for formato in ('<w:highlight w:val="green"/>', '<w:color w:val="FF0000"/>', '<w:u w:val="single"/>',
                    "<w:rPrChange ", "<w:pPrChange ", "<w:moveFrom ", "<w:moveTo ", "<w:gridSpan ", "<w:vMerge"):
        assert formato in ps, formato


def test_respuesta_chatgpt_basica_tambien_es_fiel():
    original = wr.informe_con_revisiones()
    texto = leer("a.docx", original)
    anon = aplicar("a.docx", original, rico.reemplazos_de(texto, wr.TABLA, R))
    comparar_paquetes(original, anon, lambda s: bool(_fragmentos(wr.TABLA).search(s)),
                      libres={"docProps/core.xml", "docProps/app.xml"}, sin_cuentas=True)
    respuesta = wr.respuesta_chatgpt(anon)
    _, rs, _ = restaurar(leer("r.docx", respuesta), {v: k for k, v in wr.TABLA.items()})
    salida = restaurar_docx(respuesta, rs, original)
    comparar_paquetes(respuesta, salida, lambda s: bool(_fragmentos(wr.TABLA.values()).search(s)))


# ---------------------------------------------------------------- rapidez


def test_un_informe_de_diez_paginas_va_rapido():
    d = docx.Document()
    for i in range(30):
        d.add_heading(f"Apartado {i + 1}", level=2)
        for j in range(5):
            p = d.add_paragraph("Texto normal de un informe social con ")
            p.add_run("negrita").bold = True
            p.add_run(" y ")
            p.add_run("cursiva en varios runs").italic = True
            p.add_run(" que se repite para llenar páginas. " * 3)
        d.add_paragraph("Punto de una lista", style="List Number")
        t = d.add_table(rows=3, cols=3)
        for c in t._cells:
            c.text = "celda"
    contenido = _guardar(d)
    texto, est = leer_con_estructura("a.docx", contenido)
    assert len(texto) > 28000
    inicio = time.perf_counter()
    for _ in range(3):
        leer_con_estructura("a.docx", contenido)
    por_vez = (time.perf_counter() - inicio) / 3
    lectura = time.perf_counter()
    leer("a.docx", contenido)
    lectura = time.perf_counter() - lectura
    assert por_vez < max(1.0, 6 * lectura), (por_vez, lectura)


def test_la_comparacion_detecta_un_cambio_de_formato(muestras):
    """La comprobación de fidelidad no deja pasar un cambio en un estilo."""
    respuesta = muestras["rico_respuesta"]
    b = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(respuesta)) as z, zipfile.ZipFile(b, "w") as z2:
        for n in z.namelist():
            datos = z.read(n)
            if n == "word/styles.xml":
                datos = datos.replace(b'w:val="365F91"', b'w:val="365F92"', 1)
            z2.writestr(n, datos)
    with pytest.raises(AssertionError):
        comparar_paquetes(respuesta, b.getvalue(), lambda s: True)


# ---------------------------------------------------------------- por la API


@pytest.fixture
def api(tmp_path):
    """Servidor con documentos de verdad y el núcleo de mentira de test_servidor (sin modelo)."""
    import test_servidor as ts
    yield from _servidor(tmp_path, ts.restaurar)


@pytest.fixture
def api_nucleo(tmp_path):
    """Como «api», pero restaurando con el núcleo de verdad (que no necesita el modelo)."""
    yield from _servidor(tmp_path, restaurar)


def _servidor(tmp_path, restaurar_con):
    from fastapi.testclient import TestClient

    import test_servidor as ts
    from anonimizador.historial import CifradorNulo, Historial
    from anonimizador.servidor import Motor, crear_app

    def motor():
        return Motor(ts.detectar, ts.construir_tabla, ts.anonimizar, restaurar_con, documentos.leer,
                     documentos.aplicar, documentos.texto_a_docx, ts.Hallazgo, ts.Dato, ts.Reemplazo,
                     restaurar_docx=documentos.restaurar_docx, leer_estructura=documentos.leer_con_estructura,
                     estructura_texto=documentos.estructura_de_texto,
                     restaurar_docx_detalle=documentos.restaurar_docx_detalle)

    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html><title>x</title>", encoding="utf-8")
    historial = Historial(tmp_path / "h.sqlite", CifradorNulo())
    app = crear_app(historial, ts.TOKEN, motor, web)
    app.state.preparacion.listo.wait(5)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Token": ts.TOKEN}) as c:
        yield c
    historial.cerrar()


def _ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def _informe_word() -> bytes:
    import test_servidor as ts
    d = docx.Document()
    d.add_heading("Informe de visita", level=1)
    p = d.add_paragraph("Titular: ")
    p.add_run("Laura Pérez").bold = True
    p.add_run(" Gómez, con DNI 99999910G.")
    d.add_paragraph(ts.INFORME.split("\n")[-1])
    p = d.add_paragraph("Visto por ")
    p._p.append(parse_xml(f'<w:ins {nsdecls("w")} w:id="5" w:author="Marta" w:date="2025-01-01T00:00:00Z">'
                          '<w:r><w:t>Youssef El Amrani</w:t></w:r></w:ins>'))
    return _guardar(d)


def test_api_da_la_estructura_en_cada_paso(api):
    original = _informe_word()
    a = _ok(api.post("/api/analizar", files={"archivo": ("Visita.docx", original)}))
    comprobar_cobertura(a["texto"], a["estructura"], _estructura_de_un_word(original))
    an = _ok(api.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": "etiquetas"}))
    descarga = api.get(f"/api/informes/{an['informe_id']}/anonimizado").content
    texto_d, est_d = leer_con_estructura("a.docx", descarga)
    assert texto_d == an["texto_anonimizado"] and an["estructura"] == est_d

    # la IA parte una etiqueta entre dos párrafos: el Word manda y las posiciones se pasan a su texto
    codigo = an["codigo"]
    d = docx.Document(io.BytesIO(descarga))
    d.add_paragraph(f"Hablar con [{codigo}-PERSO")
    d.add_paragraph("NA_1] mañana.")
    respuesta = _guardar(d)
    r = _ok(api.post("/api/respuestas", files={"archivo": ("Respuesta.docx", respuesta)}))
    comprobar_cobertura(r["texto"], r["estructura"], _estructura_de_un_word(respuesta))
    etiqueta = f"[{codigo}-PERSONA_1]"
    rest = _ok(api.post(f"/api/respuestas/{r['respuesta_id']}/restaurar",
                        json={"informe_id": an["informe_id"], "correcciones": {f"[{codigo}-PERSO\nNA_1]": etiqueta}}))
    word = api.get(f"/api/respuestas/{r['respuesta_id']}/restaurado?formato=docx").content
    texto_w, est_w = leer_con_estructura("r.docx", word)
    assert rest["texto"] == texto_w and rest["estructura"] == est_w
    assert "Hablar con Laura Pérez Gómez\n mañana." in rest["texto"]
    valores = {rest["texto"][m["inicio"]:m["fin"]] for m in rest["marcas"]}
    assert {"Laura Pérez Gómez", "99999910G", "Youssef El Amrani"} <= valores
    assert api.get(f"/api/respuestas/{r['respuesta_id']}/restaurado?formato=txt").content.decode() == rest["texto"]
    # el formato del informe sigue en la estructura restaurada (negrita del titular)
    negritas = {rest["texto"][x["inicio"]:x["fin"]] for x in _trozos(rest["estructura"])
                if x.get("formato", {}).get("negrita")}
    assert "Laura Pérez Gómez" in negritas


def test_api_respuesta_pegada_como_markdown(api):
    a = _ok(api.post("/api/analizar", json={"texto": "Visita a Laura Pérez Gómez.\nDNI 99999910G."}))
    comprobar_cobertura(a["texto"], a["estructura"])
    assert a["estructura"]["formato"] == "txt"
    an = _ok(api.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": "etiquetas"}))
    comprobar_cobertura(an["texto_anonimizado"], an["estructura"])
    pegada = f"## Resumen\n\n- **{an['tabla'][0]['sustituto']}** está bien.\r\n"
    r = _ok(api.post("/api/respuestas", json={"texto": pegada}))
    assert r["estructura"]["formato"] == "md"
    comprobar_cobertura(r["texto"], r["estructura"])
    rest = _ok(api.post(f"/api/respuestas/{r['respuesta_id']}/restaurar", json={"informe_id": an["informe_id"]}))
    comprobar_cobertura(rest["texto"], rest["estructura"])
    m = rest["marcas"][0]
    negrita = [x for x in _trozos(rest["estructura"]) if x.get("formato", {}).get("negrita")]
    assert (negrita[0]["inicio"], negrita[0]["fin"]) == (m["inicio"], m["fin"])


MANO = "la educadora del centro"


def test_api_textos_a_mano_en_texto_pegado(api_nucleo):
    """«Cambiar por…» con texto libre: todas las veces, sin aviso, marcas a mano y la descarga igual."""
    a = _ok(api_nucleo.post("/api/analizar", json={"texto": "Visita a Laura Pérez Gómez.\nDNI 99999910G."}))
    an = _ok(api_nucleo.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": "etiquetas"}))
    c = an["codigo"]
    raro, laura = f"[{c}-PERSONA_9]", f"[{c}-PERSONA_1]"
    r = _ok(api_nucleo.post("/api/respuestas", json={"texto": f"Hablé con {raro} y con {laura}. Luego {raro} llamó."}))
    url = f"/api/respuestas/{r['respuesta_id']}/restaurar"
    antes = _ok(api_nucleo.post(url, json={"informe_id": an["informe_id"]}))
    assert [x["encontrado"] for x in antes["avisos"]] == [raro, raro]
    rest = _ok(api_nucleo.post(url, json={"informe_id": an["informe_id"], "textos": {raro: MANO}}))
    assert rest["texto"] == f"Hablé con {MANO} y con Laura Pérez Gómez. Luego {MANO} llamó."
    assert rest["avisos"] == []
    a_mano = [m for m in rest["marcas"] if m.get("a_mano")]
    assert len(a_mano) == 2 and all(m["dato_id"] is None and rest["texto"][m["inicio"]:m["fin"]] == MANO for m in a_mano)
    otra = next(m for m in rest["marcas"] if not m.get("a_mano"))
    assert otra["dato_id"] == an["tabla"][0]["dato_id"] and "a_mano" not in otra
    descarga = f"/api/respuestas/{r['respuesta_id']}/restaurado"
    assert api_nucleo.get(descarga + "?formato=txt").content.decode() == rest["texto"]
    word = api_nucleo.get(descarga + "?formato=docx")
    assert word.status_code == 200 and MANO in leer("r.docx", word.content) and raro not in leer("r.docx", word.content)


def test_api_textos_a_mano_en_un_word_con_revisiones_y_comentarios(api_nucleo):
    """En un Word de la IA, el texto a mano entra también dentro de una inserción marcada y de un
    comentario; la descarga es ese mismo Word."""
    original = _informe_word()
    a = _ok(api_nucleo.post("/api/analizar", files={"archivo": ("Visita.docx", original)}))
    an = _ok(api_nucleo.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": "etiquetas"}))
    descarga = api_nucleo.get(f"/api/informes/{an['informe_id']}/anonimizado").content
    raro = f"[{an['codigo']}-PERSONA_9]"
    d = docx.Document(io.BytesIO(descarga))
    d.add_paragraph(f"Hablar con {raro} mañana.")
    p = d.add_paragraph("Visto por ")
    p._p.append(parse_xml(f'<w:ins {nsdecls("w")} w:id="901" w:author="ChatGPT" w:date="2025-01-01T00:00:00Z">'
                          f'<w:r><w:t xml:space="preserve">{raro} y su madre</w:t></w:r></w:ins>'))
    d.add_comment(d.paragraphs[1].runs[0], text=f"Confirmar con {raro}.", author="ChatGPT", initials="AI")
    respuesta = _guardar(d)
    r = _ok(api_nucleo.post("/api/respuestas", files={"archivo": ("Respuesta.docx", respuesta)}))
    assert r["texto"].count(raro) == 3
    rest = _ok(api_nucleo.post(f"/api/respuestas/{r['respuesta_id']}/restaurar",
                               json={"informe_id": an["informe_id"], "textos": {raro: MANO}}))
    assert rest["texto"].count(MANO) == 3 and raro not in rest["texto"] and rest["avisos"] == []
    assert sum(1 for m in rest["marcas"] if m.get("a_mano")) == 3
    resp = api_nucleo.get(f"/api/respuestas/{r['respuesta_id']}/restaurado?formato=docx")
    assert resp.status_code == 200
    word = resp.content
    assert leer("r.docx", word) == rest["texto"]
    todo = wr.texto_de_todo(word)
    assert raro not in todo and MANO in todo
    xml = wr.partes(word)
    ins = etree.fromstring(xml["word/document.xml"]).findall(f".//{{{wr.W}}}ins")
    assert any(MANO in "".join(t.text or "" for t in i.iter(f"{{{wr.W}}}t")) for i in ins)
    assert MANO in xml["word/comments.xml"].decode("utf-8")


def test_mapa_de_posiciones_aleatorio():
    """Reemplazos al azar (también cruzando párrafos, celdas y tabuladores, e inserciones): cada
    texto nuevo cae entero en su sitio del Word y lo que no se toca sigue igual."""
    import random

    d = docx.Document()
    d.add_paragraph("Primer párrafo con algo de texto")
    p = d.add_paragraph("Segundo")
    p.add_run().add_tab()
    p.add_run("con tabulador y más")
    t = d.add_table(rows=2, cols=2)
    for i, c in enumerate(t._cells):
        c.text = f"celda número {i}"
    d.add_paragraph("")
    d.add_paragraph("Último párrafo del documento")
    c = _guardar(d)
    texto = leer("r.docx", c)
    azar = random.Random(7)
    for _ in range(30):
        rs, pos = [], 0
        while pos < len(texto):
            pos += azar.randint(0, 12)
            if pos >= len(texto):
                break
            largo = azar.choice([0, 1, 3, 8, 15])
            fin = min(len(texto), pos + largo)
            rs.append(R(pos, fin, azar.choice(["X", "Laura Pérez", "", "[DATO]"]) if fin > pos else "+ins+"))
            pos = fin + 1
        det = restaurar_docx_detalle(c, rs)
        estricto = aplicar_a_texto(texto, rs)
        assert det.texto == leer("r.docx", det.contenido)
        desfase = 0
        tocados = set()
        for r in rs:
            s = r.inicio + desfase
            if r.nuevo:
                a, b = det.posicion(s), det.posicion(s + len(r.nuevo), fin=True)
                assert det.texto[a:b] in (r.nuevo, ""), (r, det.texto[a:b])
            tocados.update(range(s, s + len(r.nuevo)))
            desfase += len(r.nuevo) - (r.fin - r.inicio)
        for q in range(len(estricto)):
            if q not in tocados:
                assert det.texto[det.posicion(q)] == estricto[q]
                assert det.texto[det.posicion(q + 1, fin=True) - 1] == estricto[q]
