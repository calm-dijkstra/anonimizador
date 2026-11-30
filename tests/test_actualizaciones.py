"""Actualizaciones (Velopack): apagadas sin instalar o sin origen, configuración de compilación y
expansión de variables, directiva de la organización y ajuste, cadencia con espera creciente, que
solo se aplican al cerrar, y que ni el modo preview ni el servidor las tocan."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

from anonimizador import actualizaciones as act
from anonimizador.actualizaciones import Origen, Resultado

SRC = Path(__file__).resolve().parents[1] / "src" / "anonimizador"


@pytest.fixture
def sin_velopack(monkeypatch):
    """Cualquier `import velopack` falla: así se ve que no se carga."""
    monkeypatch.setitem(sys.modules, "velopack", None)


@pytest.fixture(autouse=True)
def sin_pendiente(monkeypatch):
    """Cada prueba empieza sin ninguna actualización pendiente de la anterior."""
    monkeypatch.setattr(act, "_pendiente", None)


def _instalacion(tmp_path: Path, con_update=True, carpeta="current") -> Path:
    exe = tmp_path / "AnonimizadorApp" / carpeta / "Anonimizador.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    if con_update:
        (tmp_path / "AnonimizadorApp" / "Update.exe").write_bytes(b"")
    return exe


def _config(tmp_path: Path, datos: dict | str) -> Path:
    ruta = tmp_path / "actualizaciones.json"
    ruta.write_text(datos if isinstance(datos, str) else json.dumps(datos), encoding="utf-8")
    return ruta


# ---------------------------------------------------------------- ¿instalado?

def test_sin_congelar_nunca_esta_instalado(tmp_path):
    assert not act.instalado(_instalacion(tmp_path), congelado=False)
    assert not act.instalado()   # las pruebas, `uv run anonimizador`, --preview


def test_instalado_solo_con_la_estructura_de_velopack(tmp_path):
    assert act.instalado(_instalacion(tmp_path / "a"), congelado=True)
    assert not act.instalado(_instalacion(tmp_path / "b", con_update=False), congelado=True)    # zip portable
    assert not act.instalado(_instalacion(tmp_path / "c", carpeta="Anonimizador"), congelado=True)


# ---------------------------------------------------------------- configuración

def test_compilacion_por_defecto_sin_origen():
    assert act.config_de_compilacion() == {"origen": None}
    assert act.config_de_compilacion("", "") == {"origen": None}
    assert act.config_de_compilacion("carpeta", r"%OneDrive%\x") == {"origen": "carpeta", "ubicacion": r"%OneDrive%\x",
                                                                     "exigir_firma": False}
    with pytest.raises(ValueError):
        act.config_de_compilacion("ftp", "x")
    with pytest.raises(ValueError):
        act.config_de_compilacion("github", "")


def test_sin_fichero_o_sin_origen_apagadas(tmp_path):
    assert act.leer_origen(tmp_path / "no-esta.json") is None
    assert act.leer_origen(_config(tmp_path, {"origen": None})) is None
    assert act.leer_origen(_config(tmp_path, act.config_de_compilacion())) is None


def test_carpeta_con_variables_de_entorno(tmp_path):
    ruta = _config(tmp_path, {"origen": "carpeta", "ubicacion": r"%OneDrive%\INTERCAMBIO\anonimizador-actualizaciones"})
    entorno = {"ONEDRIVE": r"C:\Users\ana\OneDrive"}   # Windows no distingue mayúsculas
    assert act.leer_origen(ruta, entorno) == Origen("carpeta", r"C:\Users\ana\OneDrive\INTERCAMBIO\anonimizador-actualizaciones")


def test_variable_que_no_existe_apaga(tmp_path):
    ruta = _config(tmp_path, {"origen": "carpeta", "ubicacion": r"%OneDrive%\INTERCAMBIO"})
    assert act.leer_origen(ruta, {}) is None
    assert act.leer_origen(ruta, {"OneDrive": ""}) is None


def test_expandir():
    assert act.expandir(r"%A%\x\%b%", {"a": "1", "B": "2"}) == r"1\x\2"
    assert act.expandir("sin variables", {}) == "sin variables"
    assert act.expandir("%NO%", {}) is None


def test_github_y_nada_de_http(tmp_path):
    gh = _config(tmp_path, {"origen": "github", "ubicacion": "https://github.com/cuenta/anonimizador"})
    assert act.leer_origen(gh, {}) == Origen("github", "https://github.com/cuenta/anonimizador")
    for malo in ("http://github.com/cuenta/repo", "https://github.com/cuenta", "https://otro.com/a/b"):
        assert act.leer_origen(_config(tmp_path, {"origen": "github", "ubicacion": malo}), {}) is None
    # El origen web genérico de Velopack manda versión, id y un identificador de la instalación: no se admite
    assert act.leer_origen(_config(tmp_path, {"origen": "http", "ubicacion": "https://ejemplo.invalid/a"}), {}) is None
    with pytest.raises(ValueError):
        act.config_de_compilacion("http", "https://ejemplo.invalid/a")


def test_configuracion_rara_apaga(tmp_path):
    assert act.leer_origen(_config(tmp_path, "{no es json"), {}) is None
    assert act.leer_origen(_config(tmp_path, {"origen": "ftp", "ubicacion": "x"}), {}) is None
    assert act.leer_origen(_config(tmp_path, {"origen": "carpeta", "ubicacion": r"relativa\x"}), {}) is None
    assert act.leer_origen(_config(tmp_path, {"origen": "carpeta"}), {}) is None


# ---------------------------------------------------------------- apagadas sin instalar o sin origen

def test_sin_instalar_no_hace_nada_ni_carga_velopack(tmp_path, sin_velopack):
    assert act.origen_activo() is None
    sesion = act.para_esta_sesion()
    assert sesion.arrancar() is None and sesion.estado()["disponible"] is False
    assert sesion.buscar() == "no_disponible" and sesion.buscar_ahora()["estado"] == "sin_comprobar"
    act.arrancar_velopack()   # sin instalar: ni siquiera importa velopack
    salida = []
    assert act.comprobar(salida.append) == 1
    assert "no está instalado" in salida[0]


def test_instalado_sin_origen_apagadas(tmp_path, sin_velopack):
    exe = _instalacion(tmp_path)
    assert act.origen_activo(exe, True, tmp_path / "no-esta.json") is None
    assert act.origen_activo(exe, True, _config(tmp_path, {"origen": None})) is None
    assert act.origen_activo(exe, True, _config(tmp_path, {"origen": "github",
                                                            "ubicacion": "https://github.com/a/b"})) \
        == Origen("github", "https://github.com/a/b")


# ---------------------------------------------------------------- flujo (con un gestor falso)

class _Asset:
    def __init__(self, version, notas=""):
        self.Version, self.NotesMarkdown, self.FileName = version, notas, f"AnonimizadorApp-{version}-full.nupkg"


class _Info:
    def __init__(self, version, notas=""):
        self.TargetFullRelease = _Asset(version, notas)
        self.DeltasToTarget = []


class _Gestor:
    def __init__(self, nueva=None, pendiente=None, notas=""):
        self.nueva, self.pendiente, self.notas, self.hecho = nueva, pendiente, notas, []

    def __call__(self, fuente):
        self.fuente = fuente
        return self

    def get_current_version(self):
        return "0.1.0"

    def check_for_updates(self):
        self.hecho.append("buscar")
        return _Info(self.nueva, self.notas) if self.nueva else None

    def get_update_pending_restart(self):
        return _Asset(self.pendiente) if self.pendiente else None

    def download_updates(self, info):
        self.hecho.append(("descargar", info.TargetFullRelease.Version))

    def wait_exit_then_apply_updates(self, update, silent=False, restart=True):
        self.hecho.append(("al_cerrar", silent, restart))


class _Roto(_Gestor):
    def check_for_updates(self):
        self.hecho.append("buscar")
        raise OSError("sin conexión")


ORIGEN = Origen("carpeta", r"C:\feed")


def test_sin_version_nueva_no_descarga():
    g = _Gestor()
    assert act.buscar_y_preparar(ORIGEN, g) == Resultado("0.1.0")
    assert g.hecho == ["buscar"] and g.fuente == r"C:\feed"


def test_version_nueva_se_descarga_y_solo_se_aplica_al_salir_sin_reiniciar():
    g = _Gestor(nueva="0.1.1", notas="### Corregido\n- Algo")
    r = act.buscar_y_preparar(ORIGEN, g)
    assert r == Resultado("0.1.0", "0.1.1", notas="### Corregido\n- Algo") and "0.1.1" in r.texto()
    # Descargada, nada lanzado: Update.exe cerraría el programa en uso al minuto
    assert g.hecho == ["buscar", ("descargar", "0.1.1")] and act.hay_pendiente()
    assert act.aplicar_al_salir() is True
    assert g.hecho[-1] == ("al_cerrar", True, False)
    assert act.aplicar_al_salir() is False and not act.hay_pendiente()   # una sola vez


def test_descargada_antes_y_sin_aplicar_se_aplica_al_salir():
    g = _Gestor(pendiente="0.1.1")
    assert act.buscar_y_preparar(ORIGEN, g).nueva == "0.1.1"
    assert g.hecho == ["buscar"]
    act.aplicar_al_salir()
    assert g.hecho[-1] == ("al_cerrar", True, False)


def test_sin_nada_pendiente_al_salir_no_lanza_nada(sin_velopack):
    assert act.aplicar_al_salir() is False


def test_si_falla_al_aplicar_solo_queda_en_el_registro(caplog):
    class Roto(_Gestor):
        def wait_exit_then_apply_updates(self, *a, **k):
            raise OSError("no está el paquete")

    act.buscar_y_preparar(ORIGEN, Roto(nueva="0.1.1"))
    with caplog.at_level("INFO", logger="anonimizador.actualizaciones"):
        assert act.aplicar_al_salir() is False
    assert any("No se ha podido aplicar" in r.getMessage() for r in caplog.records)


def test_exigir_firma_sin_firma_no_instala_nada():
    g = _Gestor(nueva="0.1.1")
    with pytest.raises(RuntimeError, match="firma"):
        act.buscar_y_preparar(Origen("carpeta", r"C:\feed", exigir_firma=True), g)
    assert not act.hay_pendiente()   # falla cerrado: descargada pero nunca se aplica


def test_cada_paso_queda_en_el_registro_sin_rutas(caplog):
    with caplog.at_level("INFO", logger="anonimizador.actualizaciones"):
        act.buscar_y_preparar(ORIGEN, _Gestor(nueva="0.1.1"))
        act.aplicar_al_salir()
    textos = [r.getMessage() for r in caplog.records]
    for paso in ("Buscando", "disponible: descargando", "Descargada", "Al cerrar"):
        assert any(paso in t for t in textos), paso
    assert not any("feed" in t for t in textos)   # el origen se nombra por su tipo, no por su ruta


def test_intento_anterior_aplicado_o_no(tmp_path, caplog):
    f = tmp_path / "actualizacion-intentada.txt"
    assert act.revisar_intento_anterior("0.1.1", f) is None
    f.write_text("0.1.1", encoding="utf-8")
    with caplog.at_level("INFO", logger="anonimizador.actualizaciones"):
        assert act.revisar_intento_anterior("0.1.1", f) == "0.1.1"
    assert "aplicada" in caplog.records[-1].getMessage() and not f.exists()
    f.write_text("0.1.2", encoding="utf-8")
    with caplog.at_level("INFO", logger="anonimizador.actualizaciones"):
        act.revisar_intento_anterior("0.1.1", f)
    assert "no se aplicó" in caplog.records[-1].getMessage()


# ---------------------------------------------------------------- directiva de la organización

def test_directiva_del_equipo_manda_y_la_del_usuario_tambien_apaga():
    assert act.directiva(lambda raiz: None) is None
    assert act.directiva(lambda raiz: 0) is None
    assert act.directiva(lambda raiz: {"HKLM": 1}.get(raiz)) == "equipo"
    assert act.directiva(lambda raiz: {"HKCU": 1}.get(raiz)) == "usuario"
    assert act.directiva(lambda raiz: 1) == "equipo"

    def rota(raiz):
        raise OSError

    assert act.directiva(rota) is None


def test_directiva_real_solo_lee_y_por_defecto_no_hay():
    assert act.directiva() in (None, "equipo", "usuario")   # en este PC no hay ninguna puesta


# ---------------------------------------------------------------- el actualizador de una sesión

def _actualizador(g, **k):
    return act.Actualizador(ORIGEN, gestor_de=g, politica=k.pop("politica", lambda: None), **k)


def test_estados_y_notas_de_la_version_nueva():
    vistos = []
    g = _Gestor(nueva="0.1.1", notas="- Novedad")
    a = _actualizador(g)
    original = g.download_updates
    g.download_updates = lambda info: (vistos.append(a.estado()["estado"]), original(info))
    assert a.estado()["estado"] == "sin_comprobar"
    assert a.buscar() == "lista"
    assert vistos == ["descargando"]
    e = a.estado()
    assert e["estado"] == "lista" and e["version_nueva"] == "0.1.1" and e["notas_nueva"] == "- Novedad"
    assert e["ultima_comprobacion"] and e["error"] is None and e["disponible"] and e["gestionado"] is None
    assert a.buscar() == "lista" and g.hecho.count("buscar") == 1   # ya descargada: no vuelve a buscar


def test_la_directiva_apaga_hasta_buscar_ahora():
    g = _Gestor(nueva="0.1.1")
    a = _actualizador(g, politica=lambda: "equipo")
    assert a.buscar() == "sin_comprobar" and a.buscar(manual=True) == "sin_comprobar"
    assert a.buscar_ahora()["gestionado"] == "equipo" and g.hecho == []


def test_el_ajuste_apaga_la_busqueda_automatica_pero_no_buscar_ahora():
    g = _Gestor()
    a = _actualizador(g, automatico=lambda: False)
    assert a.buscar() == "sin_comprobar" and g.hecho == []
    assert a.estado()["automatico"] is False
    assert a.buscar(manual=True) == "al_dia" and g.hecho == ["buscar"]


def test_espera_creciente_tras_fallos_y_sin_bucles():
    g = _Roto()
    a = _actualizador(g, cada=4 * 3600, reintento_min=15 * 60)
    esperas = []
    for _ in range(6):
        assert a.buscar() == "error"
        esperas.append(a.siguiente_espera())
    assert esperas == [900, 1800, 3600, 7200, 14400, 14400]
    assert a.estado()["error"] == "OSError"
    g.__class__ = _Gestor   # vuelve la conexión
    assert a.buscar() == "al_dia" and a.siguiente_espera() == 4 * 3600 and a.fallos == 0


def test_el_hilo_busca_al_poco_de_abrir_y_buscar_ahora_lo_despierta():
    import time

    g = _Gestor()
    a = _actualizador(g, espera_inicial=0.05, cada=3600)
    a.arrancar()
    try:
        limite = time.monotonic() + 5
        while g.hecho.count("buscar") < 1 and time.monotonic() < limite:
            time.sleep(0.02)
        assert g.hecho.count("buscar") == 1      # la primera, al poco de abrir
        a.buscar_ahora()                         # «Buscar ahora»: sin esperar las 4 h
        while g.hecho.count("buscar") < 2 and time.monotonic() < limite:
            time.sleep(0.02)
        assert g.hecho.count("buscar") == 2
        time.sleep(0.2)
        assert g.hecho.count("buscar") == 2      # y no sigue buscando en bucle
    finally:
        a.detener()


# ---------------------------------------------------------------- el lanzador solo aplica al final del cierre

class _Proceso:
    def wait(self):
        return 0


class _ActualizadorSincrono(act.Actualizador):
    """Busca en el momento de arrancar (sin hilo), para ver el orden en las pruebas."""

    def arrancar(self):
        self.buscar()


def _lanzador_falso(monkeypatch, orden: list, actualizando=(), gestor=None):
    """_main con las piezas de verdad sustituidas por dobles que apuntan el orden de lo que pasa."""
    from anonimizador import lanzador

    class Instancia:
        abandonado = False

        def __init__(self, carpeta):
            pass

        def soy_la_primera(self):
            return True

        def leer(self):
            return None

        def anunciar(self, puerto, token):
            pass

        def retirar(self):
            orden.append("retirar")

    class Servidor:
        def __init__(self, app, puerto=0):
            self.puerto = 1

        def arrancar(self):
            orden.append("servidor arranca")

        def parar(self):
            orden.append("servidor para")

    class HistorialFalso:
        def __init__(self, ruta):
            pass

        def ajustes(self):
            return {"buscar_actualizaciones": True}

        def cerrar(self):
            orden.append("historial cierra")

    class App:
        def middleware(self, tipo):
            return lambda f: f

    def crear_app(*a, **k):
        orden.append("app con actualizador" if k.get("actualizaciones") is not None else "app")
        return App()

    monkeypatch.setattr(lanzador, "Instancia", Instancia)
    monkeypatch.setattr(lanzador, "ServidorLocal", Servidor)
    monkeypatch.setattr(lanzador, "Historial", HistorialFalso)
    monkeypatch.setattr(lanzador, "buscar_edge", lambda: None)
    monkeypatch.setattr("anonimizador.servidor.crear_app", crear_app)
    monkeypatch.setattr(lanzador, "abrir_ventana", lambda *a: orden.append("ventana") or _Proceso())
    monkeypatch.setattr(act, "actualizando", lambda: list(actualizando))
    monkeypatch.setattr(act, "relanzar_despues", lambda pids: orden.append(f"relanzar tras {pids}"))
    monkeypatch.setattr(act, "para_esta_sesion",
                        lambda automatico: _ActualizadorSincrono(ORIGEN, automatico, lambda: None, gestor))
    return lanzador


def test_el_lanzador_solo_aplica_lo_ultimo_al_cerrar(monkeypatch, tmp_path):
    orden: list = []
    g = _Gestor(nueva="0.1.1")
    lanzador = _lanzador_falso(monkeypatch, orden, gestor=g)

    def sesion(proceso, perfil, ultima, **k):
        orden.append("sesión abierta")
        assert act.hay_pendiente() and ("al_cerrar", True, False) not in g.hecho   # nada lanzado en uso
        assert k["pendiente"]()   # con la descargada, el cierre no espera el margen de siempre
        return "cerrada_con_actualizacion"

    monkeypatch.setattr(lanzador, "esperar_cierre_edge", sesion)
    real = act.aplicar_al_salir
    monkeypatch.setattr(act, "aplicar_al_salir", lambda: orden.append("aplicar") or real())
    lanzador._main(tmp_path, tmp_path / "perfil")
    assert orden == ["app con actualizador", "servidor arranca", "ventana", "sesión abierta", "retirar",
                     "servidor para", "historial cierra", "aplicar"]
    assert g.hecho == ["buscar", ("descargar", "0.1.1"), ("al_cerrar", True, False)]


def test_arranque_mientras_update_aplica_no_arranca_y_se_relanza(monkeypatch, tmp_path):
    orden: list = []
    lanzador = _lanzador_falso(monkeypatch, orden, actualizando=[4242], gestor=_Gestor())
    lanzador._main(tmp_path, tmp_path / "perfil")
    assert orden == ["relanzar tras [4242]"]   # ni servidor ni ventana: Update.exe lo cerraría


def test_actualizando_busca_el_update_de_la_instalacion(tmp_path):
    exe = _instalacion(tmp_path)
    raiz = exe.parent.parent
    procesos = [(10, str(raiz / "Update.exe").upper()), (11, str(raiz / "current" / "Anonimizador.exe")),
                (12, r"C:\otro\Update.exe")]
    assert act.actualizando(exe, True, lambda: procesos) == [10]
    assert act.actualizando(exe, False, lambda: procesos) == []   # sin instalar: nunca


# ---------------------------------------------------------------- nunca en preview ni en el servidor

def test_preview_nunca_busca_actualizaciones(tmp_path, monkeypatch, sin_velopack):
    from anonimizador import lanzador

    def prohibido(*a, **k):
        raise AssertionError("las actualizaciones no pueden tocarse en preview")

    for nombre in ("para_esta_sesion", "comprobar", "arrancar_velopack", "buscar_y_preparar", "origen_activo",
                   "aplicar_al_salir", "actualizando", "relanzar_despues", "simular_sesion", "directiva"):
        monkeypatch.setattr(act, nombre, prohibido)
    monkeypatch.setattr(act.Actualizador, "__init__", prohibido)

    class ServidorFalso:
        def __init__(self, app, puerto=0):
            self.puerto = puerto

            class Hilo:
                def is_alive(self):
                    return False
            self.hilo = Hilo()

        def arrancar(self):
            pass

        def parar(self):
            pass

    monkeypatch.setattr(lanzador, "ServidorLocal", ServidorFalso)
    monkeypatch.setattr(lanzador, "carpeta_datos", lambda nombre="x": tmp_path)
    monkeypatch.setattr(lanzador, "configurar_registro", lambda carpeta: None)
    vistos = {}
    monkeypatch.setattr("anonimizador.servidor.crear_app", lambda *a, **k: vistos.update(k) or object())

    class HistorialFalso:
        def __init__(self, ruta):
            pass

        def cerrar(self):
            pass

    monkeypatch.setattr(lanzador, "Historial", HistorialFalso)
    lanzador.main(["--preview", "--puerto", "0"])   # vuelve sin tocar nada de actualizaciones
    assert vistos.get("actualizaciones") is None


def test_comprobar_desde_la_linea_de_ordenes_sin_instalar(sin_velopack, capsys):
    from anonimizador import lanzador

    with pytest.raises(SystemExit) as fin:
        lanzador.main(["--comprobar-actualizaciones"])
    assert fin.value.code == 1
    with pytest.raises(SystemExit) as fin:
        lanzador.main(["--simular-sesion", "1"])
    assert fin.value.code == 1


def test_solo_el_lanzador_usa_las_actualizaciones():
    """La red de las actualizaciones vive en el lanzador: el servidor y el tratamiento de documentos
    no importan ni actualizaciones.py ni velopack (el servidor solo recibe el objeto del lanzador)."""
    patron = re.compile(r"^\s*(from|import)\b[^\n]*\b(actualizaciones|velopack)\b", re.MULTILINE)
    usan = sorted(str(p.relative_to(SRC)) for p in SRC.rglob("*.py")
                  if p.name != "actualizaciones.py" and patron.search(p.read_text(encoding="utf-8")))
    assert usan == ["lanzador.py"]


# ---------------------------------------------------------------- la página: estado, «Buscar ahora», novedades

def _cliente(tmp_path, actualizador=None):
    from fastapi.testclient import TestClient

    from anonimizador.historial import CifradorNulo, Historial
    from anonimizador.servidor import crear_app

    def sin_motor():
        raise RuntimeError("sin motor en esta prueba")

    h = Historial(tmp_path / "historial.sqlite", CifradorNulo())
    return h, TestClient(base_url="http://127.0.0.1", app=crear_app(h, "t", sin_motor, actualizaciones=actualizador), headers={"X-Token": "t"})


def test_api_sin_actualizador_dice_no_disponible_y_el_ajuste(tmp_path):
    h, c = _cliente(tmp_path)
    try:
        with c:
            e = c.get("/api/actualizaciones").json()
            assert e["estado"] == "no_disponible" and e["disponible"] is False and e["automatico"] is True
            assert e["version_actual"] and "novedades" in e
            c.put("/api/ajustes", json={"buscar_actualizaciones": False})
            assert c.get("/api/actualizaciones").json()["automatico"] is False
            assert c.post("/api/actualizaciones/buscar").json()["estado"] == "no_disponible"
    finally:
        h.cerrar()


def test_api_con_actualizador_buscar_ahora_y_gestionado(tmp_path):
    g = _Gestor(nueva="0.1.1", notas="- Novedad")
    a = _actualizador(g, espera_inicial=3600)
    h, c = _cliente(tmp_path, a)
    try:
        with c:
            assert c.get("/api/actualizaciones").json()["estado"] == "sin_comprobar"
            r = c.post("/api/actualizaciones/buscar").json()
            assert r["estado"] in ("buscando", "descargando", "lista")
            import time

            limite = time.monotonic() + 5
            while c.get("/api/actualizaciones").json()["estado"] != "lista" and time.monotonic() < limite:
                time.sleep(0.02)
            e = c.get("/api/actualizaciones").json()
            assert e["estado"] == "lista" and e["version_nueva"] == "0.1.1" and e["notas_nueva"] == "- Novedad"
            a._politica = lambda: "equipo"
            assert c.get("/api/actualizaciones").json()["gestionado"] == "equipo"
    finally:
        a.detener()
        h.cerrar()


def test_novedades_del_changelog():
    import tomllib

    from anonimizador.novedades import changelog, notas_de

    texto = "# Novedades\n\n## [Sin publicar]\n\n## [0.2.0] - 2026-12-01\n### Añadido\n- Una cosa\n\n## [0.1.0] - 2026-11-20\n- Otra\n"
    assert notas_de("0.2.0", texto) == "### Añadido\n- Una cosa"
    assert notas_de("0.1.0", texto) == "- Otra"
    assert notas_de("9.9.9", texto) == ""
    # Cada versión publicada tiene su sección, en SemVer, y la de pyproject.toml está
    real = changelog()
    versiones = re.findall(r"^## \[([^\]]+)\]", real, re.MULTILINE)
    assert all(re.fullmatch(r"\d+\.\d+\.\d+", v) for v in versiones if v != "Sin publicar")
    actual = tomllib.loads((SRC.parents[1] / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert notas_de(actual, real)


# ---------------------------------------------------------------- la versión, a la vista

def test_la_version_sale_en_el_estado_y_en_la_pagina(tmp_path):
    import tomllib

    from fastapi.testclient import TestClient

    from anonimizador import version
    from anonimizador.historial import CifradorNulo, Historial
    from anonimizador.servidor import crear_app

    esperada = tomllib.loads((SRC.parents[1] / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert version() == esperada
    h = Historial(tmp_path / "historial.sqlite", CifradorNulo())
    try:
        def sin_motor():
            raise RuntimeError("sin motor en esta prueba")

        with TestClient(base_url="http://127.0.0.1", app=crear_app(h, "t", sin_motor)) as c:
            assert c.get("/api/estado", headers={"X-Token": "t"}).json()["version"] == esperada
    finally:
        h.cerrar()
    # se ve en Ajustes › Acerca de (y en Actualizaciones › Versión instalada)
    assert 'id="aj-vv"' in (SRC / "web" / "index.html").read_text(encoding="utf-8")
    assert "`Versión ${a.version" in (SRC / "web" / "ajustes.js").read_text(encoding="utf-8")


# ---------------------------------------------------------------- el aviso de la primera vez

GITHUB = Origen("github", "https://github.com/cuenta/repo")


def _cliente_aviso(tmp_path, origen=GITHUB, politica=lambda: None):
    """Como el lanzador: el actualizador lee la búsqueda automática de los ajustes del historial."""
    from fastapi.testclient import TestClient

    from anonimizador.historial import CifradorNulo, Historial
    from anonimizador.servidor import crear_app

    def sin_motor():
        raise RuntimeError("sin motor en esta prueba")

    h = Historial(tmp_path / "historial.sqlite", CifradorNulo())
    a = act.Actualizador(origen, lambda: h.ajustes()["buscar_actualizaciones"], politica=politica,
                         gestor_de=_Gestor(), espera_inicial=3600)
    return h, TestClient(base_url="http://127.0.0.1", app=crear_app(h, "t", sin_motor, actualizaciones=a),
                         headers={"X-Token": "t"})


def test_solo_github_sale_a_internet():
    assert act.Actualizador(GITHUB).estado()["red"] is True
    assert act.Actualizador(ORIGEN).estado()["red"] is False      # carpeta: sin red
    assert act.Actualizador(None).estado()["red"] is False


def test_el_aviso_sale_instalado_con_github_y_se_quita_con_entendido(tmp_path):
    h, c = _cliente_aviso(tmp_path)
    try:
        with c:
            assert c.get("/api/actualizaciones").json()["aviso_red"] is True
            e = c.post("/api/actualizaciones/aviso-visto").json()
            assert e["aviso_red"] is False and c.get("/api/actualizaciones").json()["aviso_red"] is False
            assert c.get("/api/ajustes").json()["aviso_red_visto"] is True
            # «Restablecer ajustes» no lo vuelve a sacar; guardar otro ajuste tampoco
            c.post("/api/ajustes/restablecer")
            c.put("/api/ajustes", json={"borrar_tras_dias": 7})
            assert c.get("/api/actualizaciones").json()["aviso_red"] is False
        assert h.ajustes()["aviso_red_visto"] is True   # guardado con los ajustes del historial
    finally:
        h.cerrar()


def test_el_aviso_no_sale_si_no_va_a_salir_a_internet(tmp_path):
    casos = [
        (None, lambda: None, True),          # sin instalar o compilación sin origen
        (ORIGEN, lambda: None, True),        # origen carpeta: sin red
        (GITHUB, lambda: "equipo", True),    # directiva de la organización
        (GITHUB, lambda: "usuario", True),
        (GITHUB, lambda: None, False),       # búsqueda automática desactivada
    ]
    for n, (origen, politica, auto) in enumerate(casos):
        (tmp_path / str(n)).mkdir()
        h, c = _cliente_aviso(tmp_path / str(n), origen, politica)
        try:
            with c:
                c.put("/api/ajustes", json={"buscar_actualizaciones": auto})
                assert c.get("/api/actualizaciones").json()["aviso_red"] is False, n
        finally:
            h.cerrar()


def test_sin_actualizador_no_hay_aviso_y_el_ajuste_se_valida(tmp_path):
    h, c = _cliente(tmp_path)
    try:
        with c:
            assert c.get("/api/actualizaciones").json()["aviso_red"] is False
            assert c.get("/api/ajustes").json()["aviso_red_visto"] is False
            assert c.put("/api/ajustes", json={"aviso_red_visto": "si"}).status_code == 422
    finally:
        h.cerrar()


def test_entendido_va_siempre_a_los_ajustes_reales(tmp_path):
    h, c = _cliente_aviso(tmp_path)
    try:
        with c:
            c.post("/api/tutorial")
            c.post("/api/actualizaciones/aviso-visto", headers={"X-Tutorial": "1"})
            assert h.ajustes()["aviso_red_visto"] is True
            assert c.get("/api/ajustes", headers={"X-Tutorial": "1"}).json()["aviso_red_visto"] is False
            c.delete("/api/tutorial")
    finally:
        h.cerrar()


def test_el_aviso_esta_en_la_pagina_con_su_enlace_y_su_boton():
    html = (SRC / "web" / "index.html").read_text(encoding="utf-8")
    assert 'id="aviso-red"' in html and 'id="aviso-red-ok"' in html and ">Entendido<" in html
    assert "solo se conecta a internet para ver si hay una versión nueva (en GitHub)" in html
    assert "Tus documentos nunca salen del PC." in html
    assert 'data-ir-ajustes="actualizaciones"' in html
    js = (SRC / "web" / "ajustes.js").read_text(encoding="utf-8")
    assert "/api/actualizaciones/aviso-visto" in js and "a.aviso_red" in js
    assert ".tut-on .aviso-red" in (SRC / "web" / "estilos.css").read_text(encoding="utf-8")
