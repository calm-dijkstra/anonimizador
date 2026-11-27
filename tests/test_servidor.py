"""API completa con dobles del núcleo y de documentos (no dependen de las piezas A y D)."""

from __future__ import annotations

import re
import socket
import threading
from dataclasses import dataclass

import httpx
import pytest
from fastapi.testclient import TestClient

from anonimizador.historial import CifradorNulo, Historial
from anonimizador.modulos import TODOS as TODOS_MODULOS
from anonimizador.servidor import Motor, crear_app

TOKEN = "token-de-prueba"

# ---------------------------------------------------------------- dobles


@dataclass
class Hallazgo:
    inicio: int
    fin: int
    texto: str
    tipo: str
    dato_id: str


@dataclass
class Dato:
    id: str
    tipo: str
    valor: str
    variantes: list
    apariciones: int


@dataclass
class Reemplazo:
    inicio: int
    fin: int
    nuevo: str
    dato_id: str | None


@dataclass
class Aviso:
    inicio: int
    fin: int
    tipo: str
    encontrado: str
    sugerencia_dato_id: str | None


# entidades que «detecta» el doble: valor -> (tipo, variantes)
CONOCIDAS = {
    "Laura Pérez Gómez": ("PERSONA", ["Laura Pérez Gómez", "Laura"]),
    "Youssef El Amrani": ("PERSONA", ["Youssef El Amrani"]),
    "Marta Gómez Herrero": ("PERSONA", ["Marta Gómez Herrero"]),
    "99999910G": ("DNI", ["99999910G"]),
    "Fuentecilla del Prado": ("LOCALIDAD", ["Fuentecilla del Prado"]),
}
SEUDONIMOS = {"PERSONA": ["Carmen Ortega Ruiz", "Karim Benali", "Rosa Martín Calvo", "Elena Marín Soto",
                          "Samir Haddad", "Pilar Vidal Rey", "Irene Gil Marín", "Hugo Navarro Ortega"],
              "DNI": ["99999918N", "Z9999907H", "50123456K", "60234567L"],
              "LOCALIDAD": ["Villamar de Arriba", "Robledo del Monte", "Vega Sur"],
              "OTRO": ["Entidad Uno", "Entidad Dos", "Entidad Tres"]}


def detectar(texto, siempre_tapar=[]):
    formas = []
    for valor, (tipo, variantes) in CONOCIDAS.items():
        formas += [(v, tipo, valor) for v in variantes]
    formas += [(s, "OTRO", s) for s in siempre_tapar]
    formas.sort(key=lambda f: -len(f[0]))
    ocupado = [False] * len(texto)
    hallazgos, datos = [], {}
    for forma, tipo, valor in formas:
        for m in re.finditer(r"(?<!\w)" + re.escape(forma) + r"(?!\w)", texto):
            if any(ocupado[m.start():m.end()]):
                continue
            ocupado[m.start():m.end()] = [True] * (m.end() - m.start())
            if valor not in datos:
                datos[valor] = Dato(f"d{len(datos) + 1}", tipo, valor, [], 0)
            d = datos[valor]
            d.apariciones += 1
            if forma not in d.variantes:
                d.variantes.append(forma)
            hallazgos.append(Hallazgo(m.start(), m.end(), forma, tipo, d.id))
    hallazgos.sort(key=lambda h: h.inicio)
    orden = list(dict.fromkeys(h.dato_id for h in hallazgos))  # por orden de aparición
    return hallazgos, sorted(datos.values(), key=lambda d: orden.index(d.id))


def construir_tabla(datos, modo, nombres_ocupados=set(), tabla_previa=None, codigo_informe=None):
    tabla, cuenta = {}, {}
    pre = f"{codigo_informe}-" if codigo_informe and modo == "etiquetas" else ""
    usados = set(nombres_ocupados)
    for d in datos:
        if tabla_previa and d.valor in tabla_previa:
            tabla[d.id] = re.sub(r"^\[(?:[A-Z2-9]{3}-)?", "[" + pre, tabla_previa[d.valor])
            continue
        if modo == "etiquetas":
            cuenta[d.tipo] = cuenta.get(d.tipo, 0) + 1
            tabla[d.id] = f"[{pre}{d.tipo}_{cuenta[d.tipo]}]"
        else:
            libre = next(s for s in SEUDONIMOS[d.tipo] if s not in usados)
            usados.add(libre)
            tabla[d.id] = libre
    return tabla


def _sustituto(h, tabla):
    s = tabla[h.dato_id]
    if not s.startswith("[") and len(h.texto.split()) == 1 and len(s.split()) > 1 and h.tipo == "PERSONA":
        return s.split()[0]  # forma corta
    return s


def anonimizar(texto, hallazgos, tabla):
    salida, pos = [], 0
    for h in sorted(hallazgos, key=lambda h: h.inicio):
        salida += [texto[pos:h.inicio], _sustituto(h, tabla)]
        pos = h.fin
    return "".join(salida) + texto[pos:]


def restaurar(texto_ia, sustitutos, correcciones={}, ids=None, codigos=()):
    pares = dict(sustitutos)
    sust_de = {s: s for s in sustitutos}
    for deformado, sust in correcciones.items():
        if sust in sustitutos:
            pares[deformado] = sustitutos[sust]
            sust_de[deformado] = sust
    ids = {s: (ids or {}).get(sust_de[s], s) for s in pares}
    patron = re.compile("|".join(re.escape(s) for s in sorted(pares, key=len, reverse=True)))
    reemplazos = [Reemplazo(m.start(), m.end(), pares[m.group()], ids[m.group()]) for m in patron.finditer(texto_ia)]
    salida, pos = [], 0
    for r in reemplazos:
        salida += [texto_ia[pos:r.inicio], r.nuevo]
        pos = r.fin
    restaurado = "".join(salida) + texto_ia[pos:]
    avisos = [Aviso(m.start(), m.end(), "desconocida", m.group(), None)
              for m in re.finditer(r"\[(?:[A-Z2-9]{3}-)?[A-Z_]+_\d+\]", restaurado)]
    return restaurado, reemplazos, avisos


# Documentos: un «docx» falso es b"DOCX:" + texto
def leer(nombre, contenido):
    if nombre.lower().endswith(".docx"):
        if not contenido.startswith(b"DOCX:"):
            raise ValueError("no es un docx")
        return contenido[5:].decode("utf-8")
    return contenido.decode("utf-8")


def aplicar(nombre, contenido, reemplazos):
    texto = leer(nombre, contenido)
    for r in sorted(reemplazos, key=lambda r: r.inicio, reverse=True):
        texto = texto[:r.inicio] + r.nuevo + texto[r.fin:]
    return (b"DOCX:" if nombre.lower().endswith(".docx") else b"") + texto.encode("utf-8")


def texto_a_docx(texto):
    return b"DOCX:" + texto.encode("utf-8")


def motor_falso() -> Motor:
    return Motor(detectar, construir_tabla, anonimizar, restaurar, leer, aplicar, texto_a_docx,
                 Hallazgo, Dato, Reemplazo)


# ---------------------------------------------------------------- utilidades

INFORME = ("Informe de visita a domicilio.\n\nTitular: Laura Pérez Gómez, con DNI 99999910G, vive en "
           "Fuentecilla del Prado con su pareja, Youssef El Amrani. Laura se muestra colaboradora en la visita "
           "y refiere deudas con la compañía de la luz. La abuela materna, Marta Gómez Herrero, cuida de los "
           "niños por las tardes. Se propone tramitar una ayuda para suministros.")


@pytest.fixture
def web(tmp_path):
    carpeta = tmp_path / "web"
    carpeta.mkdir()
    (carpeta / "index.html").write_text("<!doctype html><title>Anonimizador</title>", encoding="utf-8")
    return carpeta


@pytest.fixture
def historial(tmp_path):
    h = Historial(tmp_path / "historial.sqlite", CifradorNulo())
    yield h
    h.cerrar()


@pytest.fixture
def cliente(historial, web):
    app = crear_app(historial, TOKEN, motor_falso, web)
    app.state.preparacion.listo.wait(5)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Token": TOKEN}) as c:
        yield c


def _ok(r, codigo=200):
    assert r.status_code == codigo, r.text
    return r.json() if r.headers.get("content-type", "").startswith("application/json") else r


def _anonimizar(c, texto=INFORME, nombre="Informe visita.txt", modo="seudonimos", **extra):
    a = _ok(c.post("/api/analizar", json={"texto": texto, "nombre": nombre}))
    cuerpo = {"documento_id": a["documento_id"], "modo": modo, "excluidos": [], "tapar": [], "quitar": [],
              "usar_previo": None, **extra}
    return a, _ok(c.post("/api/anonimizar", json=cuerpo))


# ---------------------------------------------------------------- seguridad


def test_api_exige_token_y_la_pagina_no(historial, web):
    app = crear_app(historial, TOKEN, motor_falso, web)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        assert c.get("/api/estado").status_code == 403
        assert c.get("/api/historial", headers={"X-Token": "otro"}).status_code == 403
        r = c.get("/api/estado", headers={"X-Token": TOKEN})
        assert r.status_code == 200
        assert "Abre el programa" in c.get("/api/ajustes").json()["detail"]
        pagina = c.get("/")
        assert pagina.status_code == 200 and "Anonimizador" in pagina.text


def test_cabeceras(cliente):
    csp = "default-src 'self'; connect-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'"
    api = cliente.get("/api/ajustes")
    pagina = cliente.get("/")
    for r in (api, pagina):
        assert r.headers["content-security-policy"] == csp
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["referrer-policy"] == "no-referrer"
    assert api.headers["cache-control"] == "no-store"
    assert cliente.get("/api/no-existe").status_code == 404


def test_estado_preparando_y_listo(historial, web):
    soltar = threading.Event()

    def lento():
        soltar.wait(5)
        return motor_falso()

    app = crear_app(historial, TOKEN, lento, web)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Token": TOKEN}) as c:
        e = c.get("/api/estado").json()
        assert e.pop("modulos")   # los de la edición (ver test_modulos.py)
        assert e.pop("version")   # la del programa (ver test_actualizaciones.py)
        assert e == {"listo": False, "error": None, "descargas": None}
        r = c.post("/api/analizar", json={"texto": "hola"})
        assert r.status_code == 503 and "preparando" in r.json()["detail"]
        assert c.get("/api/historial").status_code == 200  # el historial no espera al modelo
        soltar.set()
        app.state.preparacion.listo.wait(5)
        assert c.get("/api/estado").json()["listo"] is True


def test_fallo_al_cargar_el_motor(historial, web):
    def roto():
        raise ImportError("falta algo")

    app = crear_app(historial, TOKEN, roto, web)
    app.state.preparacion.listo.wait(5)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Token": TOKEN}) as c:
        e = c.get("/api/estado").json()
        assert e["listo"] is False and "Ciérralo" in e["error"]
        assert c.post("/api/analizar", json={"texto": "hola"}).status_code == 500


# ---------------------------------------------------------------- flujo completo


def test_flujo_completo(cliente, historial):
    a = _ok(cliente.post("/api/analizar", json={"texto": INFORME, "nombre": "Informe visita.txt"}))
    assert a["formato"] == "txt" and a["texto"] == INFORME and a["previo"] is None
    laura = next(d for d in a["datos"] if d["valor"] == "Laura Pérez Gómez")
    assert laura["variantes"] == ["Laura Pérez Gómez", "Laura"] and laura["apariciones"] == 2
    C = a["codigo"]  # código de informe: va delante de cada etiqueta, no con nombres inventados
    assert re.fullmatch(r"[A-HJ-NP-Z2-9]{3}", C)
    assert a["tapado_a_mano"]["etiquetas"]["prefijo"] == C + "-" and a["tapado_a_mano"]["seudonimos"]["prefijo"] == ""
    assert laura["sustitutos"] == {"etiquetas": f"[{C}-PERSONA_1]", "seudonimos": "Carmen Ortega Ruiz"}
    for h in a["hallazgos"]:
        assert set(h) == {"inicio", "fin", "tipo", "dato_id", "sustitutos"}
    corta = next(h for h in a["hallazgos"] if INFORME[h["inicio"]:h["fin"]] == "Laura")
    assert corta["sustitutos"] == {"etiquetas": f"[{C}-PERSONA_1]", "seudonimos": "Carmen"}

    an = _ok(cliente.post("/api/anonimizar", json={
        "documento_id": a["documento_id"], "modo": "seudonimos", "excluidos": [], "tapar": [], "quitar": [],
        "usar_previo": None}))
    texto_anon = an["texto_anonimizado"]
    assert "Laura" not in texto_anon and "Carmen Ortega Ruiz" in texto_anon and "Carmen se muestra" in texto_anon
    assert {f["valor"]: f["sustituto"] for f in an["tabla"]}["99999910G"] == "99999918N"

    # descarga en el formato de entrada, igual que el texto mostrado
    d = cliente.get(f"/api/informes/{an['informe_id']}/anonimizado")
    assert d.status_code == 200 and d.content.decode("utf-8") == texto_anon
    assert "Informe%20visita%20%28anonimizado%29.txt" in d.headers["content-disposition"]

    lista = _ok(cliente.get("/api/historial"))
    assert lista[0]["informe_id"] == an["informe_id"] and lista[0]["n_datos"] == 5
    assert lista[0]["estado"] == "anonimizado" and lista[0]["modo"] == "seudonimos" and lista[0]["codigo"] == C

    # la IA reescribe; el programa adivina el informe
    respuesta = ("Informe de visita domiciliaria.\n\nLa titular, Carmen Ortega Ruiz (DNI 99999918N), reside en "
                 "Villamar de Arriba junto a su pareja, Karim Benali. Carmen se mostró colaboradora durante la "
                 "visita y refiere deudas con la compañía eléctrica. Rosa Martín Calvo, abuela materna, cuida de "
                 "los niños por las tardes. Se propone tramitar una ayuda para suministros.")
    r = _ok(cliente.post("/api/respuestas", json={"texto": respuesta}))
    cand = r["candidatos"][0]
    assert cand["informe_id"] == an["informe_id"] and cand["confianza"] == "muy_probable"
    assert set(cand) == {"informe_id", "nombre", "fecha", "codigo", "parecido", "etiquetas_coinciden",
                         "etiquetas_total", "confianza", "motivo"}
    assert 0 <= cand["parecido"] <= 1
    # con nombres inventados no hay código en el texto: plan B, por parecido (el código se guarda igual)
    assert cand["codigo"] == C and "código" not in cand["motivo"]

    rest = _ok(cliente.post(f"/api/respuestas/{r['respuesta_id']}/restaurar",
                            json={"informe_id": an["informe_id"], "correcciones": {}}))
    assert "Laura Pérez Gómez (DNI 99999910G)" in rest["texto"]
    assert "Fuentecilla del Prado" in rest["texto"]
    for m in rest["marcas"]:
        assert rest["texto"][m["inicio"]:m["fin"]] in {"Laura Pérez Gómez", "99999910G", "Fuentecilla del Prado",
                                                       "Youssef El Amrani", "Marta Gómez Herrero"}
    assert len(rest["marcas"]) == 5

    txt = cliente.get(f"/api/respuestas/{r['respuesta_id']}/restaurado?formato=txt")
    assert txt.content.decode("utf-8") == rest["texto"]
    docx = cliente.get(f"/api/respuestas/{r['respuesta_id']}/restaurado?formato=docx")
    assert docx.content == b"DOCX:" + rest["texto"].encode("utf-8")
    assert "wordprocessingml" in docx.headers["content-type"]
    assert "(restaurado).docx" in docx.headers["content-disposition"]

    det = _ok(cliente.get(f"/api/historial/{an['informe_id']}"))
    assert det["estado"] == "restaurado" and det["restaurado_en"] and det["texto_anonimizado"] == texto_anon
    assert len(det["tabla"]) == 5

    _ok(cliente.delete(f"/api/historial/{an['informe_id']}"))
    assert cliente.get(f"/api/historial/{an['informe_id']}").status_code == 404
    assert _ok(cliente.get("/api/historial")) == []


def test_word_subido_y_descargado_en_word(cliente):
    contenido = b"DOCX:" + INFORME.encode("utf-8")
    a = _ok(cliente.post("/api/analizar", files={"archivo": ("Visita Laura.docx", contenido)}))
    assert a["formato"] == "docx" and a["nombre"] == "Visita Laura.docx"
    an = _ok(cliente.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": "etiquetas"}))
    d = cliente.get(f"/api/informes/{an['informe_id']}/anonimizado")
    assert d.content == b"DOCX:" + an["texto_anonimizado"].encode("utf-8")
    assert "wordprocessingml" in d.headers["content-type"]
    assert f"[{a['codigo']}-PERSONA_1] se muestra" in an["texto_anonimizado"] and an["codigo"] == a["codigo"]


def test_excluir_tapar_y_quitar(cliente):
    a = _ok(cliente.post("/api/analizar", json={"texto": INFORME}))
    dni = next(d["id"] for d in a["datos"] if d["tipo"] == "DNI")
    laura_corta = next(h for h in a["hallazgos"] if INFORME[h["inicio"]:h["fin"]] == "Laura")
    i = INFORME.index("compañía de la luz")
    an = _ok(cliente.post("/api/anonimizar", json={
        "documento_id": a["documento_id"], "modo": "etiquetas", "excluidos": [dni],
        "tapar": [{"inicio": i, "fin": i + len("compañía de la luz")}],
        "quitar": [{"inicio": laura_corta["inicio"], "fin": laura_corta["fin"]}]}))
    t = an["texto_anonimizado"]
    assert "99999910G" in t  # excluido
    assert "Laura se muestra" in t  # quitado solo esa aparición
    assert f"[{a['codigo']}-PERSONA_1]," in t
    assert "compañía de la luz" not in t and f"[{a['codigo']}-OTRO_1]" in t
    tipos = {f["valor"]: f["tipo"] for f in an["tabla"]}
    assert tipos["compañía de la luz"] == "OTRO" and "99999910G" not in tipos


def test_marcas_fuera_del_texto(cliente):
    a = _ok(cliente.post("/api/analizar", json={"texto": "Laura Pérez Gómez"}))
    r = cliente.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": "etiquetas",
                                              "tapar": [{"inicio": 3, "fin": 999}]})
    assert r.status_code == 422 and "fuera del texto" in r.json()["detail"]


def test_seudonimos_no_se_repiten_entre_informes(cliente):
    _, a = _anonimizar(cliente)
    _, b = _anonimizar(cliente, texto="Informe de Youssef El Amrani.", nombre="Otro.txt")
    usados_a = {f["sustituto"] for f in a["tabla"]}
    assert not usados_a & {f["sustituto"] for f in b["tabla"]}


def test_previo_y_usar_las_mismas(cliente):
    _, primero = _anonimizar(cliente, nombre="Visita.txt")
    a = _ok(cliente.post("/api/analizar", json={"texto": INFORME + " Próxima visita en diciembre.",
                                                "nombre": "visita.TXT"}))
    assert a["previo"]["informe_id"] == primero["informe_id"]
    an = _ok(cliente.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": "seudonimos",
                                                   "usar_previo": primero["informe_id"]}))
    assert {f["valor"]: f["sustituto"] for f in an["tabla"]} == {f["valor"]: f["sustituto"] for f in primero["tabla"]}
    # mismo texto con otro nombre también es previo
    a2 = _ok(cliente.post("/api/analizar", json={"texto": INFORME, "nombre": "Copia.txt"}))
    assert a2["previo"]["informe_id"] == primero["informe_id"]


def test_busqueda_en_el_historial(cliente):
    _, an = _anonimizar(cliente, nombre="Seguimiento.txt")
    r = _ok(cliente.get("/api/historial", params={"q": "perez gomez"}))
    assert r[0]["informe_id"] == an["informe_id"] and r[0]["coincidencia_contenido"] == "Laura Pérez Gómez"
    assert _ok(cliente.get("/api/historial", params={"q": "SEGUIMIENTO"}))[0]["informe_id"] == an["informe_id"]
    assert _ok(cliente.get("/api/historial", params={"q": "nadie"})) == []


def test_ajustes_y_siempre_tapar(cliente):
    assert _ok(cliente.get("/api/ajustes"))["borrar_tras_dias"] == 30
    nuevo = _ok(cliente.put("/api/ajustes", json={"siempre_tapar": ["Mancomunidad Ribera Norte"],
                                                  "recordar_modo": True}))
    assert nuevo["siempre_tapar"] == ["Mancomunidad Ribera Norte"]
    r = cliente.put("/api/ajustes", json={"modo_defecto": "raro"})
    assert r.status_code == 422 and "etiquetas" in r.json()["detail"]
    a, _ = _anonimizar(cliente, texto="Reunión en la Mancomunidad Ribera Norte.", modo="seudonimos")
    assert [d["tipo"] for d in a["datos"]] == ["OTRO"]
    assert _ok(cliente.get("/api/ajustes"))["modo_defecto"] == "seudonimos"  # recordar_modo


def test_errores_comprensibles(cliente):
    r = cliente.post("/api/analizar", files={"archivo": ("viejo.doc", b"xx")})
    assert r.status_code == 415 and ".docx" in r.json()["detail"]
    r = cliente.post("/api/analizar", files={"archivo": ("roto.docx", b"PK basura")})
    assert r.status_code == 422 and "Word" in r.json()["detail"]
    r = cliente.post("/api/anonimizar", json={"documento_id": "no-existe", "modo": "etiquetas"})
    assert r.status_code == 404 and "Vuelve a abrir" in r.json()["detail"]
    assert cliente.post("/api/analizar", json={"texto": "  "}).status_code == 400
    r = cliente.post("/api/respuestas/xx/restaurar", json={"informe_id": "x"})
    assert r.status_code == 404 and "pegar" in r.json()["detail"]
    r = _ok(cliente.post("/api/respuestas", json={"texto": "algo"}))
    assert cliente.get(f"/api/respuestas/{r['respuesta_id']}/restaurado").status_code == 409
    assert _ok(cliente.post("/api/respuestas", json={"texto": "nada que ver"}))["candidatos"] == []


# DNS rebinding: una web ajena que resuelve su nombre a 127.0.0.1 manda su propio Host
@pytest.mark.parametrize("host", ["evil.example", "evil.example:80", "127.0.0.1:8080", "localhost:1",
                                  "127.0.0.1.evil.example", "pc.ejemplo.ts.net", "[::1]", ""])
def test_host_ajeno_se_rechaza(cliente, host):
    for ruta in ("/", "/api/estado"):
        r = cliente.get(ruta, headers={"Host": host})
        assert r.status_code == 403 and "Abre el programa" in r.json()["detail"], (host, ruta)
        assert r.headers["Content-Security-Policy"]


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.1:80", "localhost", "LOCALHOST:80"])
def test_host_local_se_admite(cliente, host):
    assert cliente.get("/api/estado", headers={"Host": host}).status_code == 200


def test_host_admitido():
    from anonimizador.servidor import host_admitido

    assert host_admitido("127.0.0.1:8470", 8470) and host_admitido("localhost:8470", 8470)
    assert not host_admitido("127.0.0.1:8471", 8470) and not host_admitido("localhost", 8470)
    assert not host_admitido("evil.example:8470", 8470) and not host_admitido("127.0.0.1:8470:1", 8470)
    extra = (".ts.net", "proxy.lan")
    assert host_admitido("pc.ejemplo.ts.net", 8470, extra) and host_admitido("pc.ejemplo.ts.net:8443", 8470, extra)
    assert host_admitido("proxy.lan:9000", 8470, extra)
    assert not host_admitido("ts.net.evil.example", 8470, extra) and not host_admitido("evilts.net", 8470, extra)
    assert not host_admitido("x.proxy.lan", 8470, extra)  # sin «.» delante, solo ese nombre


def test_preview_admite_la_red_privada_y_nada_mas(historial, web):
    from anonimizador.lanzador import HOSTS_PREVIEW

    app = crear_app(historial, TOKEN, motor_falso, web, exigir_token=False, hosts_extra=HOSTS_PREVIEW)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        assert c.get("/api/ajustes").status_code == 200
        assert c.get("/api/ajustes", headers={"Host": "pc.ejemplo.ts.net"}).status_code == 200
        assert c.get("/", headers={"Host": "pc.ejemplo.ts.net:8470"}).status_code == 200
        assert c.get("/api/ajustes", headers={"Host": "evil.example"}).status_code == 403
    # el programa normal no admite la red privada
    app = crear_app(historial, TOKEN, motor_falso, web)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Token": TOKEN}) as c:
        assert c.get("/api/estado", headers={"Host": "pc.ejemplo.ts.net"}).status_code == 403


def test_host_con_servidor_real(historial, web):
    """Con uvicorn el puerto que se compara es el del socket de verdad."""
    from anonimizador.lanzador import ServidorLocal

    servidor = ServidorLocal(crear_app(historial, TOKEN, motor_falso, web))
    servidor.arrancar()
    try:
        p = servidor.puerto
        with httpx.Client(base_url=f"http://127.0.0.1:{p}", headers={"X-Token": TOKEN}, trust_env=False,
                          timeout=10) as c:
            assert c.get("/api/estado").status_code == 200
            assert c.get("/api/estado", headers={"Host": f"localhost:{p}"}).status_code == 200
            assert c.get("/api/estado", headers={"Host": f"evil.example:{p}"}).status_code == 403
            assert c.get("/api/estado", headers={"Host": f"127.0.0.1:{p + 1}"}).status_code == 403
    finally:
        servidor.parar()


def test_bomba_zip_se_rechaza_con_su_mensaje(historial, web):
    """Con las piezas de documentos reales: el .docx se rechaza antes de abrirlo, con 413."""
    import dataclasses
    import io
    import zipfile

    from anonimizador import documentos

    motor = dataclasses.replace(motor_falso(), leer=documentos.leer,
                                leer_estructura=documentos.leer_con_estructura)
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"\0" * (4 * 1024 * 1024))
    app = crear_app(historial, TOKEN, lambda: motor, web)
    app.state.preparacion.listo.wait(5)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Token": TOKEN}) as c:
        for ruta in ("/api/analizar", "/api/respuestas"):
            r = c.post(ruta, files={"archivo": ("bomba.docx", b.getvalue())})
            assert r.status_code == 413 and r.json()["detail"] == documentos.MSG_DOCX_EXCESIVO, ruta


def test_subida_demasiado_grande(cliente, monkeypatch):
    import anonimizador.servidor as srv

    monkeypatch.setattr(srv, "MAX_SUBIDA", 1000)
    r = cliente.post("/api/analizar", files={"archivo": ("grande.txt", b"x" * 200_000)})
    assert r.status_code == 413 and "demasiado grande" in r.json()["detail"]


def test_avisos_con_sugerencia(cliente):
    _, an = _anonimizar(cliente, modo="etiquetas")
    C = an["codigo"]
    r = _ok(cliente.post("/api/respuestas", json={"texto": f"[{C}-PERSONA_1] y [{C}-PERSONA_9] y Persona 2."}))
    rest = _ok(cliente.post(f"/api/respuestas/{r['respuesta_id']}/restaurar",
                            json={"informe_id": an["informe_id"], "correcciones": {"Persona 2": f"[{C}-PERSONA_2]"}}))
    assert rest["texto"].startswith(f"Laura Pérez Gómez y [{C}-PERSONA_9] y Youssef El Amrani.")
    assert rest["avisos"][0]["encontrado"] == f"[{C}-PERSONA_9]" and rest["avisos"][0]["sugerencia"] is None


@pytest.mark.parametrize("textos", [["x"], "x", {"[PERSONA_9]": ""}, {"[PERSONA_9]": "   "}, {"[PERSONA_9]": 3},
                                    {"": "Ana"}])
def test_textos_a_mano_mal_formados(cliente, textos):
    _, an = _anonimizar(cliente, modo="etiquetas")
    r = _ok(cliente.post("/api/respuestas", json={"texto": "Vino [PERSONA_9]."}))
    res = cliente.post(f"/api/respuestas/{r['respuesta_id']}/restaurar",
                       json={"informe_id": an["informe_id"], "textos": textos})
    assert res.status_code == 422 and "Cambiar por" in res.json()["detail"]


# ---------------------------------------------------------------- nada sale del PC


def test_ningun_socket_sale_de_127_0_0_1(historial, web, monkeypatch):
    """Servidor real (uvicorn en un hilo) + cliente HTTP real; cualquier conexión o
    resolución de nombres hacia fuera de 127.0.0.1 hace fallar la prueba."""
    from anonimizador.lanzador import ServidorLocal

    destinos, nombres = [], []
    connect_orig, connect_ex_orig, gai_orig = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

    def vigilar(direccion):
        destinos.append(direccion)
        if isinstance(direccion, tuple) and direccion[0] not in ("127.0.0.1",):
            raise AssertionError(f"conexión hacia fuera: {direccion}")

    def connect(self, direccion):
        vigilar(direccion)
        return connect_orig(self, direccion)

    def connect_ex(self, direccion):
        vigilar(direccion)
        return connect_ex_orig(self, direccion)

    def getaddrinfo(host, *a, **k):
        nombres.append(host)
        if host not in ("127.0.0.1", None):
            raise AssertionError(f"resolución de nombre: {host}")
        return gai_orig(host, *a, **k)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)

    app = crear_app(historial, TOKEN, motor_falso, web)
    servidor = ServidorLocal(app)
    assert servidor.sock.getsockname()[0] == "127.0.0.1"
    servidor.arrancar()
    try:
        base = f"http://127.0.0.1:{servidor.puerto}"
        with httpx.Client(base_url=base, headers={"X-Token": TOKEN}, trust_env=False, timeout=10) as c:
            assert c.get("/").status_code == 200
            while not c.get("/api/estado").json()["listo"]:
                pass
            a = c.post("/api/analizar", files={"archivo": ("v.docx", b"DOCX:" + INFORME.encode())}).json()
            an = c.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": "seudonimos"}).json()
            assert c.get(f"/api/informes/{an['informe_id']}/anonimizado").status_code == 200
            r = c.post("/api/respuestas", json={"texto": an["texto_anonimizado"]}).json()
            assert r["candidatos"][0]["informe_id"] == an["informe_id"]
            c.post(f"/api/respuestas/{r['respuesta_id']}/restaurar", json={"informe_id": an["informe_id"]})
            assert c.get(f"/api/respuestas/{r['respuesta_id']}/restaurado?formato=docx").status_code == 200
            assert c.get("/api/historial", params={"q": "laura"}).json()
            assert c.put("/api/ajustes", json={"borrar_tras_dias": 15}).status_code == 200
    finally:
        servidor.parar()
    assert destinos and all(d[0] == "127.0.0.1" for d in destinos)


# ---------------------------------------------------------------- integración (lo que acordaron piezas y web)


def test_tapado_a_mano_sigue_a_siempre_tapar(cliente):
    """La [OTRO_n] de lo tapado a mano es la que anuncia analizar (tapado_a_mano.desde)."""
    _ok(cliente.put("/api/ajustes", json={"siempre_tapar": ["Fuentecilla del Prado"]}))
    a = _ok(cliente.post("/api/analizar", json={"texto": INFORME + " Fuentecilla del Prado otra vez."}))
    assert a["tapado_a_mano"]["etiquetas"]["desde"] == 1  # el doble no da OTRO a la localidad conocida
    i = INFORME.index("compañía de la luz")
    j = INFORME.index("ayuda para suministros")
    an = _ok(cliente.post("/api/anonimizar", json={
        "documento_id": a["documento_id"], "modo": "etiquetas",
        "tapar": [{"inicio": j, "fin": j + 22}, {"inicio": i, "fin": i + 18}]}))
    # numeradas por orden de aparición, no por orden de llegada
    C = a["codigo"]
    assert an["texto_anonimizado"].index(f"[{C}-OTRO_1]") < an["texto_anonimizado"].index(f"[{C}-OTRO_2]")


def test_respuesta_de_word_devuelve_su_texto(cliente):
    r = _ok(cliente.post("/api/respuestas", files={"archivo": ("respuesta.docx", b"DOCX:Hola [PERSONA_1].")}))
    assert r["texto"] == "Hola [PERSONA_1]."


def test_errores_en_espanol(cliente):
    for r in (cliente.get("/no-existe.js"), cliente.post("/api/anonimizar", content=b"{roto",
                                                         headers={"content-type": "application/json"})):
        assert r.status_code in (404, 422)
        detalle = r.json()["detail"]
        assert isinstance(detalle, str) and "Not Found" not in detalle
        assert "programa" in detalle or "existe" in detalle


def test_estaticos(historial):
    from anonimizador.servidor import carpeta_web

    app = crear_app(historial, TOKEN, motor_falso, carpeta_web())
    with TestClient(app, base_url="http://127.0.0.1") as c:
        for ruta, tipo in (("/", "text/html"), ("/app.js", "javascript"), ("/estilos.css", "text/css"),
                           ("/icono.svg", "image/svg+xml"), ("/favicon.ico", "image")):
            r = c.get(ruta)
            assert r.status_code == 200 and tipo in r.headers["content-type"] and r.content, ruta


def test_preview_sin_token(historial, web):
    app = crear_app(historial, TOKEN, motor_falso, web, exigir_token=False)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        assert c.get("/api/ajustes").status_code == 200
    app = crear_app(historial, TOKEN, motor_falso, web)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        assert c.get("/api/ajustes").status_code == 403


def test_borrar_nunca(cliente):
    assert _ok(cliente.put("/api/ajustes", json={"borrar_tras_dias": None}))["borrar_tras_dias"] is None
    assert _ok(cliente.get("/api/ajustes"))["borrar_tras_dias"] is None


# ---------------------------------------------------------------- modo tutorial

TUT = {"X-Tutorial": "1"}


def test_tutorial_no_toca_el_historial_ni_los_ajustes_reales(cliente, historial):
    _anonimizar(cliente)  # un informe real previo
    _ok(cliente.put("/api/ajustes", json={"siempre_tapar": ["Fuentecilla"], "recordar_modo": True}))
    antes_hist, antes_aj = _ok(cliente.get("/api/historial")), _ok(cliente.get("/api/ajustes"))

    _ok(cliente.post("/api/tutorial"))
    # sandbox vacía, con los ajustes por defecto (sin «Siempre tapar» ni modo recordado)
    assert _ok(cliente.get("/api/historial", headers=TUT)) == []
    aj = _ok(cliente.get("/api/ajustes", headers=TUT))
    assert aj["siempre_tapar"] == [] and aj["recordar_modo"] is False
    # el mismo informe en el tutorial: no se ve el previo real ni se usan sus seudónimos
    a = _ok(cliente.post("/api/analizar", headers=TUT, json={"texto": INFORME, "nombre": "Informe visita.txt"}))
    assert a["previo"] is None
    assert not any(d["valor"] == "Fuentecilla" and d["tipo"] == "OTRO" for d in a["datos"])
    r = _ok(cliente.post("/api/anonimizar", headers=TUT, json={
        "documento_id": a["documento_id"], "modo": "seudonimos", "excluidos": [], "tapar": [], "quitar": [],
        "usar_previo": None}))
    _ok(cliente.put("/api/ajustes", headers=TUT, json={"borrar_tras_dias": 7, "siempre_tapar": ["Otra"]}))
    resp = _ok(cliente.post("/api/respuestas", headers=TUT, json={"texto": r["texto_anonimizado"]}))
    _ok(cliente.post(f"/api/respuestas/{resp['respuesta_id']}/restaurar", headers=TUT,
                     json={"informe_id": r["informe_id"], "correcciones": {}}))
    assert [i["informe_id"] for i in _ok(cliente.get("/api/historial", headers=TUT))] == [r["informe_id"]]

    # lo real, intacto
    assert _ok(cliente.get("/api/historial")) == antes_hist
    assert _ok(cliente.get("/api/ajustes")) == antes_aj
    assert historial.obtener(r["informe_id"]) is None
    # y los ids del tutorial no sirven fuera de él (ni al revés)
    assert cliente.get(f"/api/historial/{r['informe_id']}").status_code == 404
    assert cliente.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": "etiquetas"}).status_code == 404
    assert cliente.get(f"/api/respuestas/{resp['respuesta_id']}/restaurado").status_code == 404
    real = antes_hist[0]["informe_id"]
    assert cliente.get(f"/api/historial/{real}", headers=TUT).status_code == 404
    assert cliente.delete(f"/api/historial/{real}", headers=TUT).status_code == 404
    assert historial.obtener(real) is not None


def test_tutorial_al_salir_se_descarta_y_al_empezar_esta_vacio(cliente):
    _ok(cliente.post("/api/tutorial"))
    a = _ok(cliente.post("/api/analizar", headers=TUT, json={"texto": INFORME, "nombre": "x.txt"}))
    _ok(cliente.post("/api/anonimizar", headers=TUT, json={"documento_id": a["documento_id"], "modo": "etiquetas"}))
    assert len(_ok(cliente.get("/api/historial", headers=TUT))) == 1
    _ok(cliente.delete("/api/tutorial"))
    assert _ok(cliente.get("/api/historial", headers=TUT)) == []
    a = _ok(cliente.post("/api/analizar", headers=TUT, json={"texto": INFORME, "nombre": "x.txt"}))
    _ok(cliente.post("/api/anonimizar", headers=TUT, json={"documento_id": a["documento_id"], "modo": "etiquetas"}))
    _ok(cliente.post("/api/tutorial"))
    assert _ok(cliente.get("/api/historial", headers=TUT)) == []
    assert _ok(cliente.get("/api/historial")) == []


def test_tutorial_respuesta_simulada_solo_en_el_tutorial(cliente):
    _, r = _anonimizar(cliente)
    assert cliente.post("/api/tutorial/respuesta", json={"informe_id": r["informe_id"]}).status_code == 404
    # con la cabecera, pero el informe es del historial real: tampoco
    assert cliente.post("/api/tutorial/respuesta", headers=TUT, json={"informe_id": r["informe_id"]}).status_code == 404
    a = _ok(cliente.post("/api/analizar", headers=TUT, json={"texto": INFORME, "nombre": "x.txt"}))
    t = _ok(cliente.post("/api/anonimizar", headers=TUT, json={"documento_id": a["documento_id"], "modo": "etiquetas"}))
    texto = _ok(cliente.post("/api/tutorial/respuesta", headers=TUT, json={"informe_id": t["informe_id"]}))["texto"]
    assert f"[{t['codigo']}-PERSONA_1]" in texto and "Laura" not in texto


def test_pagina_trae_el_informe_del_tutorial(historial):
    from anonimizador.servidor import carpeta_web

    app = crear_app(historial, TOKEN, motor_falso, carpeta_web())
    with TestClient(app, base_url="http://127.0.0.1") as c:
        r = c.get("/tutorial/informe-ejemplo.docx")
        assert r.status_code == 200 and r.content[:2] == b"PK"
        assert c.get("/tutorial.js").status_code == 200


# ---------------------------------------------------------------- código de informe


def test_codigo_unico_y_estable_con_usar_las_mismas(cliente):
    a, an = _anonimizar(cliente, modo="etiquetas")
    C = a["codigo"]
    assert an["codigo"] == C and _ok(cliente.get("/api/historial"))[0]["codigo"] == C
    # el mismo informe: «usar las mismas» reutiliza su código; «empezar de nuevo» lleva otro
    a2 = _ok(cliente.post("/api/analizar", json={"texto": INFORME, "nombre": "Informe visita.txt"}))
    assert a2["previo"]["codigo"] == C and a2["codigo"] != C
    assert a2["previo"]["tapado_a_mano"]["etiquetas"]["prefijo"] == C + "-"
    laura = next(d for d in a2["datos"] if d["valor"] == "Laura Pérez Gómez")
    assert laura["sustitutos_previo"]["etiquetas"] == f"[{C}-PERSONA_1]"
    assert laura["sustitutos"]["etiquetas"] == f"[{a2['codigo']}-PERSONA_1]"
    mismas = _ok(cliente.post("/api/anonimizar", json={"documento_id": a2["documento_id"], "modo": "etiquetas",
                                                       "usar_previo": a2["previo"]["informe_id"]}))
    assert mismas["codigo"] == C and f"[{C}-PERSONA_1]" in mismas["texto_anonimizado"]
    nuevas = _ok(cliente.post("/api/anonimizar", json={"documento_id": a2["documento_id"], "modo": "etiquetas"}))
    assert nuevas["codigo"] == a2["codigo"]
    # otro informe distinto: código distinto de todos los del historial (y de los analizados sin guardar)
    otro = _ok(cliente.post("/api/analizar", json={"texto": "Otro informe de Laura Pérez Gómez.", "nombre": "b.txt"}))
    assert otro["codigo"] not in {C, a2["codigo"]}


def test_codigo_reservado_para_lo_analizado_sin_guardar(cliente, monkeypatch):
    """Dos informes distintos analizados a la vez no reciben el mismo código aunque su cadena empiece igual."""
    import anonimizador.servidor as srv

    real = srv.codigos.generar
    monkeypatch.setattr(srv.codigos, "generar", lambda texto, usados=(): real("igual", usados))
    a = _ok(cliente.post("/api/analizar", json={"texto": "Informe uno de Laura Pérez Gómez.", "nombre": "a.txt"}))
    b = _ok(cliente.post("/api/analizar", json={"texto": "Informe dos de Laura Pérez Gómez.", "nombre": "b.txt"}))
    assert a["codigo"] != b["codigo"]
    a2 = _ok(cliente.post("/api/analizar", json={"texto": "Informe uno de Laura Pérez Gómez.", "nombre": "a.txt"}))
    assert a2["codigo"] == a["codigo"]  # el mismo texto, sin guardar todavía: el mismo


def test_respuesta_con_codigo_es_segura_y_restaura_sin_dudas(cliente):
    _, an = _anonimizar(cliente, modo="etiquetas")
    _anonimizar(cliente, texto=INFORME + " Otra visita.", nombre="Otra.txt", modo="etiquetas")
    C = an["codigo"]
    r = _ok(cliente.post("/api/respuestas", json={"texto": f"Resumen: {C.lower()}-persona_1 vino."}))
    cand = r["candidatos"][0]
    assert cand["informe_id"] == an["informe_id"] and cand["confianza"] == "seguro"
    assert cand["codigo"] == C and cand["motivo"] == f"lleva el código {C}"


def test_borrar_todo_el_historial(cliente):
    _anonimizar(cliente)
    _anonimizar(cliente, texto=INFORME + " Otra.", nombre="Otra.txt")
    _ok(cliente.put("/api/ajustes", json={"siempre_tapar": ["Castrolouro"]}))
    assert _ok(cliente.delete("/api/historial")) == {"ok": True, "borrados": 2}
    assert _ok(cliente.get("/api/historial")) == []
    assert _ok(cliente.get("/api/ajustes"))["siempre_tapar"] == ["Castrolouro"]


def test_tapado_a_mano_con_tipo(cliente):
    a = _ok(cliente.post("/api/analizar", json={"texto": INFORME, "nombre": "x.txt"}))
    C = a["codigo"]
    i = INFORME.index("compañía de la luz")
    t = _ok(cliente.post("/api/tapado", json={"documento_id": a["documento_id"], "texto": "compañía de la luz",
                                               "tipo": "CENTRO"}))
    assert t["sustitutos"]["etiquetas"] == f"[{C}-CENTRO_1]" and "sustitutos_previo" not in t
    assert cliente.post("/api/tapado", json={"documento_id": a["documento_id"], "texto": "x",
                                             "tipo": "RARO"}).status_code == 422
    an = _ok(cliente.post("/api/anonimizar", json={
        "documento_id": a["documento_id"], "modo": "etiquetas",
        "tapar": [{"inicio": i, "fin": i + 18, "tipo": "CENTRO"}]}))
    assert f"[{C}-CENTRO_1]" in an["texto_anonimizado"]
    fila = next(f for f in an["tabla"] if f["valor"] == "compañía de la luz")
    assert fila["tipo"] == "CENTRO" and fila["sustituto"] == f"[{C}-CENTRO_1]"
    # con un tipo que no se pidió antes, no se inventa nada
    r = cliente.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": "etiquetas",
                                              "tapar": [{"inicio": i, "fin": i + 18, "tipo": "PERSONA"}]})
    assert r.status_code == 409 and "vuelve a taparlo" in r.json()["detail"]


def test_estado_dice_donde_van_las_descargas(historial, web):
    app = crear_app(historial, TOKEN, motor_falso, web, descargas="Descargas")
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Token": TOKEN}) as c:
        assert c.get("/api/estado").json()["descargas"] == "Descargas"


def test_respuesta_en_word_se_restaura_sobre_su_propio_word(historial, web):
    """Una respuesta que llega como .docx se restaura sobre ese mismo Word (motor.restaurar_docx, con
    los reemplazos de la última restauración y el Word original para los autores); pegada o en .txt,
    con texto_a_docx. Si restaurar_docx falla, también texto_a_docx (mejor sin formato que nada)."""
    llamadas = []

    def restaurar_docx(contenido, reemplazos, original):
        llamadas.append((contenido, list(reemplazos), original))
        if contenido.endswith(b"ROMPER"):
            raise ValueError("roto")
        return b"WORD:" + aplicar("r.docx", contenido, reemplazos)

    def motor():
        m = motor_falso()
        m.restaurar_docx = restaurar_docx
        return m

    app = crear_app(historial, TOKEN, motor, web)
    app.state.preparacion.listo.wait(5)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Token": TOKEN}) as c:
        original = b"DOCX:" + INFORME.encode("utf-8")
        a = _ok(c.post("/api/analizar", files={"archivo": ("Visita.docx", original)}))
        an = _ok(c.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": "seudonimos"}))

        def restaurar(nombre, contenido):
            r = _ok(c.post("/api/respuestas", files={"archivo": (nombre, contenido)}))
            rest = _ok(c.post(f"/api/respuestas/{r['respuesta_id']}/restaurar", json={"informe_id": an["informe_id"]}))
            return rest, c.get(f"/api/respuestas/{r['respuesta_id']}/restaurado?formato=docx")

        word = b"DOCX:" + an["texto_anonimizado"].encode("utf-8")
        rest, dx = restaurar("Respuesta.docx", word)
        assert dx.status_code == 200 and dx.content == b"WORD:DOCX:" + rest["texto"].encode("utf-8")
        contenido, reemplazos, orig = llamadas[-1]
        assert contenido == word and orig == original and reemplazos
        assert "Laura Pérez Gómez" in rest["texto"]

        rest, dx = restaurar("Respuesta.docx", word + b"ROMPER")
        assert dx.content == b"DOCX:" + rest["texto"].encode("utf-8")  # texto_a_docx

        n = len(llamadas)
        rest, dx = restaurar("Respuesta.txt", an["texto_anonimizado"].encode("utf-8"))
        assert dx.content == b"DOCX:" + rest["texto"].encode("utf-8") and len(llamadas) == n


def test_word_que_no_dice_lo_guardado_no_se_entrega(historial, web):
    """Si el Word rehecho no dice lo mismo que el texto anonimizado guardado (se leyó con otra versión:
    p. ej., uno de antes de tapar también lo tachado y los comentarios), 409 en vez de entregarlo."""
    def motor():
        m = motor_falso()
        m.aplicar = lambda nombre, contenido, rs: aplicar(nombre, contenido, rs) + " sin tapar".encode()
        return m

    app = crear_app(historial, TOKEN, motor, web)
    app.state.preparacion.listo.wait(5)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Token": TOKEN}) as c:
        a = _ok(c.post("/api/analizar", files={"archivo": ("Visita.docx", b"DOCX:" + INFORME.encode("utf-8"))}))
        an = _ok(c.post("/api/anonimizar", json={"documento_id": a["documento_id"], "modo": "etiquetas"}))
        r = c.get(f"/api/informes/{an['informe_id']}/anonimizado")
        assert r.status_code == 409 and "versión anterior" in r.json()["detail"]


# ---------------------------------------------------------------- módulos de la edición


def _cliente_con(historial, web, modulos):
    app = crear_app(historial, TOKEN, motor_falso, web, modulos=modulos)
    app.state.preparacion.listo.wait(5)
    return TestClient(base_url="http://127.0.0.1", app=app, headers={"X-Token": TOKEN})


def test_estado_dice_los_modulos_activos(historial, web):
    documentos = [m for m in TODOS_MODULOS if m.id == "documentos"]
    with _cliente_con(historial, web, documentos) as c:
        assert c.get("/api/estado").json()["modulos"] == [
            {"id": "documentos", "nombre": "Documentos", "extensiones": [".docx", ".txt", ".md"]}]
    with _cliente_con(historial, web, list(TODOS_MODULOS)) as c:
        assert [m["id"] for m in c.get("/api/estado").json()["modulos"]] == [m.id for m in TODOS_MODULOS]


def test_archivo_de_un_modulo_inactivo_415(historial, web):
    documentos = [m for m in TODOS_MODULOS if m.id == "documentos"]
    with _cliente_con(historial, web, documentos) as c:
        for ruta in ("/api/analizar", "/api/respuestas"):
            r = c.post(ruta, files={"archivo": ("Usuarios.CSV", b"nombre;dni\nLaura;99999910G\n")})
            assert r.status_code == 415
            assert r.json()["detail"] == "Esta versión del programa no abre archivos .csv (tablas)."
        _ok(c.post("/api/analizar", files={"archivo": ("Visita.txt", INFORME.encode("utf-8"))}))
    with _cliente_con(historial, web, []) as c:   # sin documentos, tampoco un Word
        r = c.post("/api/analizar", files={"archivo": ("Visita.docx", b"DOCX:" + INFORME.encode("utf-8"))})
        assert r.status_code == 415 and "(documentos)" in r.json()["detail"]
