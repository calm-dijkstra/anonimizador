"""Una actualización descargada se aplica aunque se cierre y se vuelva a abrir enseguida: con la
descargada el cierre no espera los 90 s, y un arranque nuevo pide a la sesión sin ventana que se
cierre para aplicarla (nunca a una con la ventana abierta). Sin Edge, sin red y sin el programa."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from anonimizador import actualizaciones as act
from anonimizador import lanzador
from anonimizador.historial import CifradorNulo, Historial
from anonimizador.servidor import RUTA_CIERRE, crear_app

TOKEN = "token-de-prueba"


# ---------------------------------------------------------------- dobles

class _Reloj:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.t += s


class _Edge:
    """El Edge lanzado: sigue vivo mientras `vivo`."""

    def __init__(self, vivo=False):
        self.vivo = vivo

    def poll(self):
        return None if self.vivo else 0

    def wait(self):
        return 0


def _sesion(reloj, en_uso=lambda p: False, pendiente="0.1.3", edge=None):
    s = lanzador.Sesion(Path("perfil"), pendiente=lambda: pendiente, en_uso=en_uso, reloj=reloj,
                        dormir=reloj.dormir, espera=5)
    s.proceso, s.con_edge = (edge or _Edge()), True
    return s


# ---------------------------------------------------------------- la sesión abierta decide

def test_sin_ventana_y_con_la_descargada_se_cierra(caplog):
    s = _sesion(_Reloj())
    with caplog.at_level(logging.WARNING, "anonimizador"):
        r = s.pedir_cierre()
    assert r["cierra"] and r["version"] == "0.1.3" and s.cerrar.is_set()
    assert "ya no tiene ventana, para aplicar la 0.1.3: se cierra ya" in caplog.text


def test_con_la_ventana_abierta_nunca_se_cierra(caplog):
    reloj = _Reloj()
    s = _sesion(reloj, en_uso=lambda p: True)       # Edge tiene el perfil: hay ventana
    with caplog.at_level(logging.WARNING, "anonimizador"):
        r = s.pedir_cierre()
    assert r == {"cierra": False, "motivo": "ventana_abierta", "version": "0.1.3"}
    assert not s.cerrar.is_set()
    assert 5 <= reloj.t - 1000 <= 5.5                   # le dio a Edge su margen y no más
    assert "la ventana sigue abierta: no se cierra" in caplog.text


def test_con_el_edge_lanzado_vivo_tampoco():
    s = _sesion(_Reloj(), edge=_Edge(vivo=True))
    assert s.pedir_cierre()["motivo"] == "ventana_abierta" and not s.cerrar.is_set()


def test_ventana_recien_cerrada_espera_a_que_edge_suelte_el_perfil():
    reloj = _Reloj()
    s = _sesion(reloj, en_uso=lambda p: reloj.t - 1000 < 2)   # Edge tarda 2 s en salir
    assert s.pedir_cierre()["cierra"] and s.cerrar.is_set()


def test_sin_nada_descargado_no_se_cierra(caplog):
    s = _sesion(_Reloj(), pendiente=None)
    with caplog.at_level(logging.WARNING, "anonimizador"):
        assert s.pedir_cierre() == {"cierra": False, "motivo": "sin_actualizacion"}
    assert not s.cerrar.is_set() and "no hay ninguna versión descargada" in caplog.text


def test_sin_edge_no_se_sabe_si_hay_pestana_y_no_se_cierra():
    s = _sesion(_Reloj())
    s.proceso, s.con_edge = None, False
    assert s.pedir_cierre()["motivo"] == "sin_edge" and not s.cerrar.is_set()


def test_si_ya_se_esta_cerrando_dice_que_si_otra_vez():
    s = _sesion(_Reloj())
    s.pedir_cierre()
    s._en_uso = lambda p: True    # aunque alguien volviera a abrir Edge, ya está decidido
    assert s.pedir_cierre()["cierra"]


# ---------------------------------------------------------------- el cierre no espera los 90 s

def _esperar(reloj, en_uso, pendiente=lambda: False, parar=None, ultimo=None):
    ultimo = reloj.t if ultimo is None else ultimo
    motivo = lanzador.esperar_cierre_edge(_Edge(), Path("perfil"), lambda: ultimo, paso=1.0,
                                          pendiente=pendiente, parar=parar, en_uso=en_uso,
                                          reloj=reloj, dormir=reloj.dormir)
    return motivo, reloj.t - 1000


def test_con_la_descargada_se_cierra_a_los_20_s_y_no_a_los_90():
    assert _esperar(_Reloj(), lambda p: False) == ("cerrada", lanzador.SILENCIO_EDGE)
    motivo, tardo = _esperar(_Reloj(), lambda p: False, pendiente=lambda: True)
    assert motivo == "cerrada_con_actualizacion" and tardo == lanzador.SILENCIO_CON_ACTUALIZACION
    assert lanzador.SILENCIO_CON_ACTUALIZACION > 15   # más que un latido de la página


def test_con_la_descargada_pero_la_ventana_abierta_sigue():
    reloj = _Reloj()
    motivo, tardo = _esperar(reloj, lambda p: reloj.t - 1000 < 600, pendiente=lambda: True)
    assert motivo == "cerrada_con_actualizacion" and tardo >= 600


def test_otro_arranque_lo_pide_y_vuelve_enseguida():
    reloj, parar = _Reloj(), threading.Event()

    def en_uso(p):
        if reloj.t - 1000 >= 3:
            parar.set()
        return False

    motivo, tardo = _esperar(reloj, en_uso, parar=parar)
    assert motivo == "pedido" and tardo <= 4    # a lo sumo un paso después, no a los 90 s


# ---------------------------------------------------------------- el arranque nuevo

class _AvisoFalso:
    def __init__(self, texto="", retraso=0.0, maximo=0):
        self.texto, self.visto, self.cerrado = texto, False, False
        _AvisoFalso.ultimo = self

    def mostrar(self):
        return self

    def cambiar(self, texto):
        self.texto = texto

    def cerrar(self):
        self.cerrado = True


class _Instancia:
    """El mutex es de otra instancia, que se lo queda hasta que la última pieza la deja terminar."""

    abandonado = False

    def __init__(self, info):
        self.info = info

    def __call__(self, carpeta):
        return self

    def soy_la_primera(self):
        return False

    def tomar_si_libre(self):
        return False

    def leer(self):
        return self.info

    def retirar(self):
        pass


@pytest.fixture
def piezas(monkeypatch):
    hecho: list = []
    reloj = {"t": 0.0}
    monkeypatch.setattr(lanzador, "Aviso", _AvisoFalso)
    monkeypatch.setattr(lanzador, "time", SimpleNamespace(
        monotonic=lambda: reloj["t"], sleep=lambda s: reloj.__setitem__("t", reloj["t"] + s)))
    monkeypatch.setattr(lanzador, "avisar", lambda texto: hecho.append(("mensaje", texto)))
    monkeypatch.setattr(lanzador, "abrir_ventana", lambda *a: hecho.append("ventana"))
    monkeypatch.setattr(lanzador, "avisar_ventana_abierta", lambda: hecho.append("señal"))
    monkeypatch.setattr(lanzador, "proceso_vivo", lambda pid: "vivo")
    monkeypatch.setattr(lanzador, "Instancia", _Instancia({"puerto": 1, "token": "t", "pid": 7}))
    monkeypatch.setattr(act, "actualizando", lambda: [])
    monkeypatch.setattr(act, "relanzar_despues", lambda pids: hecho.append(("relanzar", pids)))
    return hecho, reloj


def test_reabrir_enseguida_cierra_la_sesion_sin_ventana_y_se_abre_la_nueva(piezas, monkeypatch, caplog, tmp_path):
    """El caso visto en un PC: se cierra la ventana y se vuelve a abrir antes de 90 s."""
    hecho, reloj = piezas
    vivo = {"servidor": True}

    def pedir(puerto, token):
        hecho.append(("pedir cierre", puerto, token))
        vivo["servidor"] = False      # la sesión vieja para su servidor y lanza Update.exe
        return {"cierra": True, "version": "0.1.3", "pid": 7}

    monkeypatch.setattr(lanzador, "servidor_vivo", lambda p, t: vivo["servidor"])
    monkeypatch.setattr(lanzador, "pedir_cierre_para_actualizar", pedir)
    # Update.exe aparece al poco (lo lanza la sesión vieja lo último antes de terminar)
    monkeypatch.setattr(act, "actualizando", lambda: [4242] if reloj["t"] >= 1.5 else [])
    with caplog.at_level(logging.WARNING, "anonimizador"):
        lanzador._main(tmp_path, tmp_path / "perfil")
    assert hecho == [("pedir cierre", 1, "t"), ("relanzar", [4242])]   # ninguna ventana a la versión vieja
    assert _AvisoFalso.ultimo.texto == act.TEXTO_ACTUALIZANDO and _AvisoFalso.ultimo.cerrado
    assert "Ya estaba abierto (pid 7), sin ventana y con la 0.1.3 descargada: se ha cerrado" in caplog.text
    assert "se ha cerrado para actualizarse (a petición de este arranque)" in caplog.text
    assert "aún no responde" not in caplog.text


def test_con_su_ventana_abierta_se_abre_otra_como_siempre(piezas, monkeypatch, caplog, tmp_path):
    hecho, _ = piezas
    monkeypatch.setattr(lanzador, "servidor_vivo", lambda p, t: True)
    monkeypatch.setattr(lanzador, "pedir_cierre_para_actualizar",
                        lambda p, t: {"cierra": False, "motivo": "ventana_abierta", "version": "0.1.3"})
    with caplog.at_level(logging.WARNING, "anonimizador"):
        lanzador._main(tmp_path, tmp_path / "perfil")
    assert hecho == ["ventana", "señal"]
    assert "tiene la 0.1.3 descargada, pero no se cierra (ventana_abierta)" in caplog.text
    assert "Ya estaba abierto (pid 7): se abre otra ventana" in caplog.text


@pytest.mark.parametrize("respuesta", [None, {"cierra": False, "motivo": "sin_actualizacion"}])
def test_sin_descargada_o_version_anterior_sin_la_ruta_se_abre_otra_ventana(piezas, monkeypatch, caplog,
                                                                             tmp_path, respuesta):
    hecho, _ = piezas
    monkeypatch.setattr(lanzador, "servidor_vivo", lambda p, t: True)
    monkeypatch.setattr(lanzador, "pedir_cierre_para_actualizar", lambda p, t: respuesta)
    with caplog.at_level(logging.WARNING, "anonimizador"):
        lanzador._main(tmp_path, tmp_path / "perfil")
    assert hecho == ["ventana", "señal"] and "descargada" not in caplog.text


# ---------------------------------------------------------------- la ruta del servidor

@pytest.fixture
def historial(tmp_path):
    h = Historial(tmp_path / "historial.sqlite", CifradorNulo())
    yield h
    h.cerrar()


def _app(historial, tmp_path, cierre):
    web = tmp_path / "web"
    web.mkdir(exist_ok=True)
    (web / "index.html").write_text("<!doctype html><title>Anonimizador</title>", encoding="utf-8")
    return crear_app(historial, TOKEN, lambda: SimpleNamespace(preparar=None), web, cierre=cierre)


def test_la_ruta_exige_el_token_y_llama_a_la_sesion(historial, tmp_path):
    llamadas = []
    app = _app(historial, tmp_path, lambda: llamadas.append(1) or {"cierra": True, "version": "0.1.3"})
    with TestClient(app, base_url="http://127.0.0.1") as c:
        assert c.post(RUTA_CIERRE).status_code == 403
        assert c.post(RUTA_CIERRE, headers={"X-Token": "otro"}).status_code == 403
        assert llamadas == []
        r = c.post(RUTA_CIERRE, headers={"X-Token": TOKEN})
        assert r.status_code == 200 and r.json() == {"cierra": True, "version": "0.1.3"} and llamadas == [1]
        assert c.get(RUTA_CIERRE, headers={"X-Token": TOKEN}).status_code == 404   # solo POST
        assert llamadas == [1]


def test_sin_sesion_la_ruta_nunca_cierra(historial, tmp_path):
    with TestClient(_app(historial, tmp_path, None), base_url="http://127.0.0.1",
                    headers={"X-Token": TOKEN}) as c:
        assert c.post(RUTA_CIERRE).json() == {"cierra": False, "motivo": "no_disponible"}


def test_pedir_cierre_de_verdad_por_127_0_0_1(historial, tmp_path):
    """Con uvicorn de verdad: la petición del arranque nuevo llega con el token; con otro, nada."""
    llamadas = []
    servidor = lanzador.ServidorLocal(_app(historial, tmp_path, lambda: llamadas.append(1) or {"cierra": True}))
    servidor.arrancar()
    try:
        assert lanzador.pedir_cierre_para_actualizar(servidor.puerto, "otro") is None
        assert llamadas == []
        assert lanzador.pedir_cierre_para_actualizar(servidor.puerto, TOKEN) == {"cierra": True}
        assert llamadas == [1]
    finally:
        servidor.parar()
    assert lanzador.pedir_cierre_para_actualizar(servidor.puerto, TOKEN) is None   # ya no contesta


def test_version_pendiente_para_el_registro(monkeypatch):
    monkeypatch.setattr(act, "_pendiente", None)
    assert act.version_pendiente() is None
    info = SimpleNamespace(TargetFullRelease=SimpleNamespace(Version="0.1.3"))
    monkeypatch.setattr(act, "_pendiente", (object(), info))
    assert act.version_pendiente() == "0.1.3" and act.hay_pendiente()
