"""Punta a punta con las piezas reales (núcleo, documentos, historial, coincidencia, servidor), sin dobles.

Un Word con formato hecho aquí a partir de tests/ejemplos/01 (datos ficticios) recorre todo el
camino: analizar → anonimizar en los dos modos → descargar (sin ningún dato real, tampoco en
metadatos, cabecera ni pie) → respuesta de la IA con deformaciones → de qué informe viene →
restaurar con corrección → descargar Word y texto con los datos reales.

El mismo flujo se repite con el servidor de verdad (uvicorn) vigilando que, desde la carga del
modelo hasta el final, no se abre ningún socket ni se resuelve ningún nombre fuera de 127.0.0.1.
"""

from __future__ import annotations

import importlib
import io
import json
import re
import socket
import zipfile
from pathlib import Path
from urllib.parse import unquote

import docx
import httpx
import pytest
from docx.shared import Pt
from fastapi.testclient import TestClient

from anonimizador.historial import CifradorNulo, Historial
from anonimizador.servidor import crear_app

import word_revisiones as wr

EJEMPLOS = Path(__file__).parent / "ejemplos"
TOKEN = "token-integracion"
LOCALES = {"127.0.0.1", "::1", "localhost", None}

TEXTO = (EJEMPLOS / "01_familia_menores.txt").read_text(encoding="utf-8")
REALES = [v for v, _ in json.loads((EJEMPLOS / "01_familia_menores.esperado.json").read_text(encoding="utf-8"))["datos"]]


# ---------------------------------------------------------------- el Word de prueba


def informe_docx() -> bytes:
    """El ejemplo 01 en Word: títulos, negritas y cursivas que parten nombres en varios runs, una
    tabla, cabecera y pie con datos, y metadatos (autor, título, comentarios) con datos reales."""
    d = docx.Document()
    lineas = TEXTO.split("\n")
    d.add_heading(lineas[0], level=1)
    for linea in lineas[1:]:
        if not linea.strip():
            continue
        if len(linea) < 30 and not any(c.isdigit() for c in linea):
            d.add_heading(linea, level=2)
            continue
        p = d.add_paragraph()
        # «Laura Pérez Gómez» partida en tres runs con formatos distintos
        trozos = re.split(r"(Laura Pérez Gómez)", linea)
        for t in trozos:
            if t == "Laura Pérez Gómez":
                p.add_run("Laura ").bold = True
                r = p.add_run("Pérez")
                r.italic = True
                r.font.size = Pt(12)
                p.add_run(" Gómez").bold = True
            elif t:
                p.add_run(t)
    tabla = d.add_table(rows=2, cols=2)
    tabla.cell(0, 0).text, tabla.cell(0, 1).text = "Menor", "Centro"
    tabla.cell(1, 0).text, tabla.cell(1, 1).text = "Daniel Ruiz Pérez", "CEIP San Isidro"
    sec = d.sections[0]
    sec.header.paragraphs[0].text = "Expediente SS-2024/00871 · Laura Pérez Gómez"
    sec.footer.paragraphs[0].text = "Teléfono de contacto: 762 345 678"
    props = d.core_properties
    props.author = "Laura Pérez Gómez"
    props.last_modified_by = "Javier Ruiz Martín"
    props.title = "Informe de Laura Pérez Gómez"
    props.subject = "Alcorcón"
    props.comments = "DNI 99999915D"
    props.keywords = "Daniel Ruiz Pérez"
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def partes_xml(contenido: bytes) -> dict[str, str]:
    with zipfile.ZipFile(io.BytesIO(contenido)) as z:
        return {n: z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.endswith((".xml", ".rels"))}


def texto_xml(xml: str) -> str:
    """Texto de una parte: sin etiquetas y con los runs de un párrafo unidos."""
    xml = re.sub(r"</w:p>", "\n", xml)
    return re.sub(r"<[^>]+>", "", xml)


def aparece(valor: str, texto: str) -> bool:
    return re.search(r"(?<!\w)" + re.escape(valor) + r"(?!\w)", texto) is not None


def texto_docx(contenido: bytes) -> str:
    d = docx.Document(io.BytesIO(contenido))
    trozos = [p.text for p in d.paragraphs]
    for t in d.tables:
        trozos += [c.text for fila in t.rows for c in fila.cells]
    return "\n".join(trozos)


# ---------------------------------------------------------------- el flujo


def _ok(r, codigo=200):
    assert r.status_code == codigo, r.text
    return r.json() if r.headers.get("content-type", "").startswith("application/json") else r


def rehacer(texto: str, hallazgos: list[dict], campo: str, modo: str) -> str:
    """Lo que pinta la vista previa: cada aparición por su sustituto (sin solapes)."""
    partes, pos = [], 0
    for h in sorted(hallazgos, key=lambda h: (h["inicio"], -h["fin"])):
        if h["inicio"] < pos:
            continue
        partes += [texto[pos:h["inicio"]], h[campo][modo]]
        pos = h["fin"]
    return "".join(partes) + texto[pos:]


def flujo(c) -> None:
    contenido = informe_docx()
    assert "Laura Pérez Gómez" in texto_xml(partes_xml(contenido)["docProps/core.xml"])

    a = _ok(c.post("/api/analizar", files={"archivo": ("Visita Laura Pérez.docx", contenido)}))
    assert a["formato"] == "docx" and a["previo"] is None
    cod = a["codigo"]
    assert re.fullmatch(r"[A-HJ-NP-Z2-9]{3}", cod)
    encontrados = {a["texto"][h["inicio"]:h["fin"]] for h in a["hallazgos"]}
    assert {"Laura Pérez Gómez", "99999915D", "762 345 678", "CEIP San Isidro"} <= encontrados

    # vista previa == lo que se guarda, en los dos modos; con un tapado a mano
    i = a["texto"].index("dependienta")
    tapado = {"inicio": i, "fin": i + len("dependienta")}
    informes = {}
    for modo in ("etiquetas", "seudonimos"):
        an = _ok(c.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": modo,
                                                 "excluidos": [], "tapar": [tapado], "quitar": [],
                                                 "usar_previo": None}))
        etq = f"[{a['tapado_a_mano'][modo]['prefijo']}OTRO_{a['tapado_a_mano'][modo]['desde']}]"
        esperado = rehacer(a["texto"][:i] + "\x01" * len("dependienta") + a["texto"][i + len("dependienta"):],
                           a["hallazgos"], "sustitutos", modo).replace("\x01" * len("dependienta"), etq)
        assert an["texto_anonimizado"] == esperado
        assert an["codigo"] == cod
        # etiquetas: todas con el código delante; nombres inventados: ninguna lo lleva
        etiquetas = re.findall(r"\[[^\]\s]+_\d+\]", an["texto_anonimizado"])
        if modo == "etiquetas":
            assert etiquetas and all(x.startswith(f"[{cod}-") for x in etiquetas)
        else:
            assert f"[{cod}-" not in an["texto_anonimizado"]
        for d in a["datos"]:  # la tabla guarda la forma completa que enseña el panel
            fila = next(f for f in an["tabla"] if f["dato_id"] == d["id"])
            assert fila["sustituto"] == d["sustitutos"][modo]
        informes[modo] = an

        # descarga: ningún dato real en ninguna parte del Word (texto, cabecera, pie, metadatos)
        des = c.get(f"/api/informes/{an['informe_id']}/anonimizado")
        assert des.status_code == 200 and "wordprocessingml" in des.headers["content-type"]
        # el nombre del archivo también va a la IA: sin el nombre real
        nombre_descarga = unquote(des.headers["content-disposition"].split("filename*=UTF-8''")[1])
        assert nombre_descarga.endswith("(anonimizado).docx") and "Laura" not in nombre_descarga
        assert "Pérez" not in nombre_descarga and "Perez" not in nombre_descarga
        for nombre, xml in partes_xml(des.content).items():
            plano = texto_xml(xml)
            for real in REALES + ["dependienta"]:
                assert not aparece(real, plano), f"«{real}» sigue en {nombre} ({modo})"
        # el formato se conserva: el sustituto de la titular sigue repartido en runs con negrita
        doc_xml = partes_xml(des.content)["word/document.xml"]
        sust = next(f["sustituto"] for f in an["tabla"] if f["valor"] == "Laura Pérez Gómez")
        assert re.search(r"<w:b/>.*?<w:t[^>]*>" + re.escape(sust.split()[0]), doc_xml)
        assert texto_docx(des.content).count(sust) >= 2

    seu = informes["seudonimos"]
    t = {f["valor"]: f["sustituto"] for f in seu["tabla"]}
    titular, centro = t["Laura Pérez Gómez"], t["CEIP San Isidro"]
    nombre_f, ape1 = titular.split()[0], titular.split()[1]

    # respuesta de la IA en seudónimos, reescrita y con deformaciones
    respuesta = (
        "# Informe de seguimiento\n\n"
        f"**{titular.upper()}**, con DNI {t['99999915D']}, vive en {t['Alcorcón']} ({t['Madrid']}).\n\n"
        f"- {nombre_f} trabaja de [OTRO_1] y la llamamos al {t['762 345 678'].replace(' ', '')}.\n"
        f"- Su hijo {t['Daniel Ruiz Pérez'].split()[0]} va al colegio {centro.split(maxsplit=1)[1]}.\n"
        f"- {nombre_f} {ape1[0]}. pide ayuda; {titular.split()[0]} {titular.split()[2]} insiste.\n"
        f"- Tutora: {t['Inmaculada Lozano']}. Expediente {t['SS-2024/00871']}. Y [PERSONA_9], que no está.\n"
    )
    r = _ok(c.post("/api/respuestas", json={"texto": respuesta}))
    assert r["texto"] == respuesta
    assert r["candidatos"][0]["informe_id"] == seu["informe_id"]

    rest = _ok(c.post(f"/api/respuestas/{r['respuesta_id']}/restaurar",
                      json={"informe_id": seu["informe_id"], "correcciones": {}}))
    ids = {f["dato_id"] for f in seu["tabla"]}
    assert rest["marcas"] and all(m["dato_id"] in ids for m in rest["marcas"] if m["dato_id"] is not None)
    assert all(a_["sugerencia"] is None or a_["sugerencia"]["dato_id"] in ids for a_ in rest["avisos"])
    texto = rest["texto"]
    assert "LAURA PÉREZ GÓMEZ" in texto and "99999915D" in texto and "762 345 678" in texto
    assert "Alcorcón (Madrid)" in texto and "Su hijo Daniel" in texto and "San Isidro" in texto
    assert "Inmaculada Lozano" in texto and "SS-2024/00871" in texto and "trabaja de dependienta" in texto
    assert any(a_["tipo"] == "desconocida" and a_["encontrado"] == "[PERSONA_9]" for a_ in rest["avisos"])
    salteado = f"{titular.split()[0]} {titular.split()[2]}"
    aviso = next(a_ for a_ in rest["avisos"] if a_["encontrado"] == salteado)
    assert aviso["tipo"] == "deformada" and aviso["sugerencia"]["valor"] == "Laura Pérez Gómez"

    # la usuaria confirma la sugerencia (como hace la página: texto deformado -> sustituto)
    fila = next(f for f in seu["tabla"] if f["dato_id"] == aviso["sugerencia"]["dato_id"])
    rest2 = _ok(c.post(f"/api/respuestas/{r['respuesta_id']}/restaurar",
                       json={"informe_id": seu["informe_id"], "correcciones": {salteado: fila["sustituto"]}}))
    assert not any(a_["encontrado"] == salteado for a_ in rest2["avisos"])
    assert "Laura Pérez Gómez insiste" in rest2["texto"]
    for s in (titular, t["99999915D"], t["Inmaculada Lozano"], t["SS-2024/00871"]):
        assert s not in rest2["texto"]

    # descargas con las últimas correcciones
    txt = c.get(f"/api/respuestas/{r['respuesta_id']}/restaurado?formato=txt")
    assert txt.status_code == 200 and txt.content.decode("utf-8") == rest2["texto"]
    dx = c.get(f"/api/respuestas/{r['respuesta_id']}/restaurado?formato=docx")
    assert dx.status_code == 200 and "%28restaurado%29.docx" in dx.headers["content-disposition"]
    plano = texto_docx(dx.content)
    assert "Informe de seguimiento" in plano and "**" not in plano
    for real in ("LAURA PÉREZ GÓMEZ", "99999915D", "Laura Pérez Gómez insiste", "Inmaculada Lozano"):
        assert real in plano

    # respuesta en etiquetas, con etiquetas deformadas; se reconoce su informe
    e = {f["valor"]: f["sustituto"] for f in informes["etiquetas"]["tabla"]}
    num = lambda s: s.strip("[]").split("_")[-1]  # noqa: E731
    resp_e = (f"Resumen: {e['Laura Pérez Gómez']} (DNI {e['99999915D']}) tiene dos hijos, "
              f"PERSONA_{num(e['Daniel Ruiz Pérez'])} y Persona {num(e['Sara Ruiz Pérez'])}. "
              f"Viven en {e['Alcorcón']}. El padre, \\[PERSONA\\_{num(e['Javier Ruiz Martín'])}\\], también.")
    r_e = _ok(c.post("/api/respuestas", json={"texto": resp_e}))
    assert r_e["candidatos"][0]["informe_id"] == informes["etiquetas"]["informe_id"]
    assert r_e["candidatos"][0]["confianza"] == "seguro" and r_e["candidatos"][0]["codigo"] == cod
    assert r_e["candidatos"][0]["motivo"] == f"lleva el código {cod}"
    rest_e = _ok(c.post(f"/api/respuestas/{r_e['respuesta_id']}/restaurar",
                        json={"informe_id": informes["etiquetas"]["informe_id"]}))
    for real in ("Laura Pérez Gómez", "99999915D", "Daniel Ruiz Pérez", "Sara Ruiz Pérez", "Alcorcón",
                 "Javier Ruiz Martín"):
        assert real in rest_e["texto"]
    assert "[" not in rest_e["texto"] and "PERSONA" not in rest_e["texto"].upper().replace("PÉREZ", "")
    ids_e = {f["dato_id"] for f in informes["etiquetas"]["tabla"]}
    sara = next(f["dato_id"] for f in informes["etiquetas"]["tabla"] if f["valor"] == "Sara Ruiz Pérez")
    assert {m["dato_id"] for m in rest_e["marcas"]} <= ids_e
    assert any(a_["tipo"] == "deformada" and a_["sugerencia"] and a_["sugerencia"]["dato_id"] == sara
               for a_ in rest_e["avisos"])

    # el mismo informe otra vez: «usar las mismas» se ve y se guarda igual
    a2 = _ok(c.post("/api/analizar", files={"archivo": ("Visita Laura Pérez.docx", contenido)}))
    assert a2["previo"] and a2["previo"]["informe_id"] in {seu["informe_id"], informes["etiquetas"]["informe_id"]}
    # el código nuevo no repite ninguno del historial; el de «usar las mismas» es el del previo si
    # sus etiquetas lo llevan
    assert a2["codigo"] != cod
    assert (a2["previo"]["codigo"] == cod) == (a2["previo"]["modo"] == "etiquetas")
    for modo in ("etiquetas", "seudonimos"):
        an2 = _ok(c.post("/api/anonimizar", json={"documento_id": a2["documento_id"], "modo": modo,
                                                  "usar_previo": a2["previo"]["informe_id"]}))
        assert an2["texto_anonimizado"] == rehacer(a2["texto"], a2["hallazgos"], "sustitutos_previo", modo)
    previo_modo = a2["previo"]["modo"]
    previo_tabla = {f["valor"]: f["sustituto"] for f in informes[previo_modo]["tabla"]}
    for d in a2["datos"]:
        assert d["sustitutos_previo"][previo_modo] == previo_tabla[d["valor"]]

    assert _ok(c.get("/api/historial"))[0]["estado"] in {"anonimizado", "restaurado"}


def flujo_word_con_revisiones(c) -> None:
    """Un Word en modo revisión (inserciones y tachados de dos autores, comentarios con datos,
    people.xml, hipervínculo mailto) → anonimizado con sus revisiones y comentarios, sin ningún dato
    real en ninguna parte y con lo mismo que enseña la vista previa → respuesta de ChatGPT en Word
    con sus propios cambios → restaurado sobre ese Word, con los autores reales de vuelta."""
    from anonimizador.documentos import leer

    original = wr.informe_con_revisiones()
    a = _ok(c.post("/api/analizar", files={"archivo": ("Seguimiento.docx", original)}))
    encontrados = {a["texto"][h["inicio"]:h["fin"]] for h in a["hallazgos"]}
    assert set(wr.TABLA) <= encontrados  # también lo tachado y lo de los comentarios
    an = _ok(c.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": "etiquetas",
                                             "excluidos": [], "tapar": [], "quitar": [], "usar_previo": None}))
    assert an["texto_anonimizado"] == rehacer(a["texto"], a["hallazgos"], "sustitutos", "etiquetas")

    des = c.get(f"/api/informes/{an['informe_id']}/anonimizado")
    assert des.status_code == 200
    wr.comprobar_estructura(des.content)
    assert leer("x.docx", des.content) == an["texto_anonimizado"]  # lo que se ve es lo que se escribe
    todo = wr.texto_de_todo(des.content)
    for real in wr.REALES:
        assert not wr.aparece(real, todo), real
    doc = docx.Document(io.BytesIO(des.content))
    assert [cm.author for cm in doc.comments] == ["Revisor 1", "Revisor 2"]
    assert "<w:del " in partes_xml(des.content)["word/document.xml"]

    s = {f["valor"]: f["sustituto"] for f in an["tabla"]}
    respuesta = wr.respuesta_chatgpt(des.content, s)
    r = _ok(c.post("/api/respuestas", files={"archivo": ("Seguimiento revisado.docx", respuesta)}))
    assert r["candidatos"][0]["informe_id"] == an["informe_id"] and r["candidatos"][0]["confianza"] == "seguro"
    rest = _ok(c.post(f"/api/respuestas/{r['respuesta_id']}/restaurar", json={"informe_id": an["informe_id"]}))
    assert rest["avisos"] == []
    assert "Resumen: Laura Pérez Gómez y su familia mantienen el contacto con Pilar Gómez Herrero." in rest["texto"]

    dx = c.get(f"/api/respuestas/{r['respuesta_id']}/restaurado?formato=docx")
    assert dx.status_code == 200
    wr.comprobar_estructura(dx.content)
    assert leer("x.docx", dx.content) == rest["texto"]
    assert f"[{an['codigo']}-" not in wr.texto_de_todo(dx.content)
    doc = docx.Document(io.BytesIO(dx.content))
    assert [cm.author for cm in doc.comments] == [wr.AUTORA, wr.AUTOR, "ChatGPT"]
    xml = partes_xml(dx.content)["word/document.xml"]
    assert set(re.findall(r'w:author="([^"]*)"', xml)) == {wr.AUTORA, wr.AUTOR, "ChatGPT"}
    assert "su tía Carmen Vidal Soto (DNI 99999900V)" in xml  # el tachado del personal, restaurado
    assert doc.paragraphs[1].runs[1].bold and doc.paragraphs[1].runs[1].text == "Laura Pérez Gómez"


# ---------------------------------------------------------------- las dos pasadas


@pytest.fixture
def historial(tmp_path):
    h = Historial(tmp_path / "historial.sqlite", CifradorNulo())
    yield h
    h.cerrar()


def test_punta_a_punta(historial):
    app = crear_app(historial, TOKEN)
    assert app.state.preparacion.listo.wait(180)
    assert app.state.preparacion.error is None
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Token": TOKEN}) as c:
        flujo(c)
        flujo_word_con_revisiones(c)


def test_punta_a_punta_sin_salir_de_127_0_0_1(historial, monkeypatch):
    """Servidor real y cliente HTTP real. El modelo se vuelve a cargar con la vigilancia puesta."""
    from anonimizador.lanzador import ServidorLocal
    modulo_detectar = importlib.import_module("anonimizador.nucleo.detectar")

    fuera: list = []
    connect, connect_ex = socket.socket.connect, socket.socket.connect_ex
    create_connection, getaddrinfo = socket.create_connection, socket.getaddrinfo

    def vigilar(direccion):
        host = direccion[0] if isinstance(direccion, tuple) else direccion
        if host not in LOCALES:
            fuera.append(direccion)
            raise AssertionError(f"conexión hacia fuera: {direccion}")

    def p_connect(self, direccion):
        vigilar(direccion)
        return connect(self, direccion)

    def p_connect_ex(self, direccion):
        vigilar(direccion)
        return connect_ex(self, direccion)

    def p_create_connection(direccion, *a, **k):
        vigilar(direccion)
        return create_connection(direccion, *a, **k)

    def p_getaddrinfo(host, *a, **k):
        if host not in LOCALES:
            fuera.append(host)
            raise AssertionError(f"resolución de nombre: {host}")
        return getaddrinfo(host, *a, **k)

    monkeypatch.setattr(socket.socket, "connect", p_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", p_connect_ex)
    monkeypatch.setattr(socket, "create_connection", p_create_connection)
    monkeypatch.setattr(socket, "getaddrinfo", p_getaddrinfo)
    monkeypatch.setattr(modulo_detectar, "_motor", None)  # que la carga del modelo ocurra aquí dentro
    with pytest.raises(AssertionError):  # la vigilancia funciona
        socket.create_connection(("192.0.2.1", 80), timeout=0.1)
    with pytest.raises(AssertionError):
        socket.getaddrinfo("example.com", 443)
    fuera.clear()

    app = crear_app(historial, TOKEN)
    servidor = ServidorLocal(app)
    assert servidor.sock.getsockname()[0] == "127.0.0.1"
    servidor.arrancar()
    try:
        assert app.state.preparacion.listo.wait(180)
        assert app.state.preparacion.error is None
        with httpx.Client(base_url=f"http://127.0.0.1:{servidor.puerto}", headers={"X-Token": TOKEN},
                          trust_env=False, timeout=120) as c:
            assert c.get("/").status_code == 200
            flujo(c)
            flujo_word_con_revisiones(c)
    finally:
        servidor.parar()
    assert not fuera
    assert modulo_detectar._motor is not None


def test_tapado_a_mano_con_tipo_con_el_nucleo_real(historial):
    """«Tapar esto también» eligiendo el tipo: en nombres inventados, un nombre del mismo sexo (o
    una calle, localidad o centro inventados); en etiquetas, la de su tipo con el código."""
    from anonimizador.nucleo.nombres import NOMBRES_F, plegar

    app = crear_app(historial, TOKEN)
    assert app.state.preparacion.listo.wait(180)
    texto = ("Visita a Laura Pérez Gómez. Su vecina Begoña le ayuda con la compra; "
             "trabaja en Limpiezas Brillo.")
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Token": TOKEN}) as c:
        a = _ok(c.post("/api/analizar", json={"texto": texto, "nombre": "v.txt"}))
        antes = {d["id"]: d["sustitutos"] for d in a["datos"]}
        p = _ok(c.post("/api/tapado", json={"documento_id": a["documento_id"], "texto": "Begoña", "tipo": "PERSONA"}))
        e = _ok(c.post("/api/tapado", json={"documento_id": a["documento_id"], "texto": "Limpiezas Brillo",
                                             "tipo": "CENTRO"}))
        nombre = p["sustitutos"]["seudonimos"]
        assert nombre != "Begoña" and plegar(nombre.split()[0]) in {plegar(n) for n in NOMBRES_F}
        assert p["sustitutos"]["etiquetas"].startswith(f"[{a['codigo']}-PERSONA_")
        assert e["sustitutos"]["etiquetas"] == f"[{a['codigo']}-CENTRO_1]" and e["sustitutos"]["seudonimos"] != "Limpiezas Brillo"
        tapar = [{"inicio": texto.index(t), "fin": texto.index(t) + len(t), "tipo": ty}
                 for t, ty in (("Begoña", "PERSONA"), ("Limpiezas Brillo", "CENTRO"))]
        for modo in ("etiquetas", "seudonimos"):
            an = _ok(c.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": modo, "tapar": tapar}))
            assert "Begoña" not in an["texto_anonimizado"] and "Brillo" not in an["texto_anonimizado"]
            assert p["sustitutos"][modo] in an["texto_anonimizado"] and e["sustitutos"][modo] in an["texto_anonimizado"]
            for d in a["datos"]:  # lo demás, igual que en la vista previa (si no lo pisa lo tapado a mano)
                fila = next((f for f in an["tabla"] if f["dato_id"] == d["id"]), None)
                assert fila is None or fila["sustituto"] == antes[d["id"]][modo]
            assert any(f["valor"] == "Laura Pérez Gómez" for f in an["tabla"])
