"""Que un doble clic nunca «no haga nada» sin explicarlo: aviso de la esquina, motivo en el
registro, instancia muerta que no hace esperar y relanzar de verdad tras Update.exe."""

from __future__ import annotations

import base64
import logging
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from anonimizador import actualizaciones as act
from anonimizador import lanzador
from anonimizador.aviso import Aviso

windows = pytest.mark.skipif(sys.platform != "win32", reason="solo Windows")


# ---------------------------------------------------------------- dobles

class _AvisoFalso:
    def __init__(self, texto="", retraso=0.0, maximo=0):
        self.texto, self.visto, self.cerrado = texto, False, False
        _AvisoFalso.ultimo = self

    def mostrar(self):
        return self

    def cerrar(self):
        self.cerrado = True


class _Instancia:
    """Mutex de otra instancia; `libre_en` = en qué intento queda libre (None: nunca)."""

    def __init__(self, info=None, libre_en=None, abandonado=False):
        self.info, self.libre_en, self.intentos = info, libre_en, 0
        self.abandonado_al_tomar = abandonado
        self.abandonado = False
        self.retirada = False

    def __call__(self, carpeta):
        return self

    def soy_la_primera(self):
        return False

    def tomar_si_libre(self):
        self.intentos += 1
        if self.libre_en is not None and self.intentos >= self.libre_en:
            self.abandonado = self.abandonado_al_tomar
            return True
        return False

    def leer(self):
        return self.info

    def retirar(self):
        self.retirada = True
        self.info = None


@pytest.fixture
def piezas(monkeypatch):
    """_main sin red, sin ventanas, sin esperas de verdad y con un reloj que avanza al dormir."""
    hecho: list = []
    reloj = {"t": 0.0}
    monkeypatch.setattr(lanzador, "Aviso", _AvisoFalso)
    monkeypatch.setattr(lanzador, "time", SimpleNamespace(
        monotonic=lambda: reloj["t"], sleep=lambda s: reloj.__setitem__("t", reloj["t"] + s)))
    monkeypatch.setattr(lanzador, "avisar", lambda texto: hecho.append(("mensaje", texto)))
    monkeypatch.setattr(lanzador, "abrir_ventana", lambda *a: hecho.append("ventana"))
    monkeypatch.setattr(lanzador, "avisar_ventana_abierta", lambda: hecho.append("señal"))
    monkeypatch.setattr(lanzador, "proceso_vivo", lambda pid: "ya no existe")
    monkeypatch.setattr(lanzador, "pedir_cierre_para_actualizar", lambda p, t: None)   # versión sin la ruta
    monkeypatch.setattr(act, "actualizando", lambda: [])
    monkeypatch.setattr(act, "relanzar_despues", lambda pids: hecho.append(("relanzar", pids)))
    return hecho, reloj


def test_segunda_instancia_con_servidor_abre_otra_ventana_y_lo_apunta(piezas, monkeypatch, caplog, tmp_path):
    hecho, _ = piezas
    monkeypatch.setattr(lanzador, "Instancia", _Instancia({"puerto": 1, "token": "t", "pid": 7}))
    monkeypatch.setattr(lanzador, "servidor_vivo", lambda p, t: True)
    with caplog.at_level(logging.WARNING, "anonimizador"):
        lanzador._main(tmp_path, tmp_path / "perfil")
    assert hecho == ["ventana", "señal"]
    assert "Ya estaba abierto (pid 7)" in caplog.text
    assert _AvisoFalso.ultimo.cerrado


def test_la_otra_termina_mientras_se_espera_y_se_arranca_normal(piezas, monkeypatch, caplog, tmp_path):
    hecho, _ = piezas
    inst = _Instancia({"puerto": 1, "token": "t", "pid": 7}, libre_en=3, abandonado=True)
    monkeypatch.setattr(lanzador, "Instancia", inst)
    monkeypatch.setattr(lanzador, "servidor_vivo", lambda p, t: False)
    # Lo de después del arranque no interesa aquí: se corta al ir a crear la app
    monkeypatch.setattr(lanzador, "Historial", lambda ruta: SimpleNamespace(ajustes=lambda: {}))
    monkeypatch.setattr("anonimizador.servidor.crear_app", lambda *a, **k: hecho.append("arranca") or 1 / 0)
    with caplog.at_level(logging.WARNING, "anonimizador"), pytest.raises(ZeroDivisionError):
        lanzador._main(tmp_path, tmp_path / "perfil")
    assert hecho == ["arranca"] and inst.retirada          # instancia.bin viejo descartado
    assert "aún no responde (instancia.bin del pid 7, ya no existe)" in caplog.text
    assert "ha terminado mientras se esperaba" in caplog.text and "a la fuerza" in caplog.text
    assert "Quedaba instancia.bin" in caplog.text


def test_la_otra_se_cierra_para_actualizarse_y_se_relanza(piezas, monkeypatch, caplog, tmp_path):
    hecho, _ = piezas
    monkeypatch.setattr(lanzador, "Instancia", _Instancia(None))
    monkeypatch.setattr(lanzador, "servidor_vivo", lambda p, t: False)
    monkeypatch.setattr(act, "actualizando", lambda: [4242])
    with caplog.at_level(logging.WARNING, "anonimizador"):
        lanzador._main(tmp_path, tmp_path / "perfil")
    assert hecho == [("relanzar", [4242])]
    assert "No se abre la ventana: la instancia abierta se ha cerrado para actualizarse" in caplog.text
    assert "4242" in caplog.text and _AvisoFalso.ultimo.cerrado


def test_otra_bloqueada_se_rinde_con_un_mensaje_y_el_motivo(piezas, monkeypatch, caplog, tmp_path):
    hecho, reloj = piezas
    monkeypatch.setattr(lanzador, "Instancia", _Instancia({"puerto": 1, "token": "t", "pid": 7}))
    monkeypatch.setattr(lanzador, "servidor_vivo", lambda p, t: False)
    monkeypatch.setattr(lanzador, "proceso_vivo", lambda pid: "vivo")
    with caplog.at_level(logging.WARNING, "anonimizador"):
        lanzador._main(tmp_path, tmp_path / "perfil")
    assert hecho == [("mensaje", lanzador.TEXTO_BLOQUEADO)]
    assert reloj["t"] >= lanzador.ESPERA_OTRA_INSTANCIA
    assert "no responde en 120 s (instancia.bin del pid 7, vivo)" in caplog.text
    assert caplog.text.count("se espera hasta") == 1   # una línea al empezar a esperar, no una cada medio segundo


def test_primera_con_update_aplicando_no_arranca_y_lo_apunta(piezas, monkeypatch, caplog, tmp_path):
    hecho, _ = piezas
    inst = _Instancia(None)
    inst.soy_la_primera = lambda: True
    monkeypatch.setattr(lanzador, "Instancia", inst)
    monkeypatch.setattr(act, "actualizando", lambda: [99, 100])
    with caplog.at_level(logging.WARNING, "anonimizador"):
        lanzador._main(tmp_path, tmp_path / "perfil")
    assert hecho == [("relanzar", [99, 100])]
    assert "se ha abierto mientras se instalaba una versión nueva (Update.exe, pid 99,100" in caplog.text


def test_el_registro_apunta_los_avisos_del_lanzador(tmp_path):
    raiz = logging.getLogger()
    manejadores, nivel = raiz.handlers[:], raiz.level
    try:
        lanzador.configurar_registro(tmp_path)
        lanzador.registro.warning("prueba de motivo")
        for h in raiz.handlers:
            h.flush()
        assert "WARNING anonimizador: prueba de motivo" in (tmp_path / "registro.txt").read_text(encoding="utf-8")
    finally:
        for h in raiz.handlers:
            h.close()
        raiz.handlers[:] = manejadores
        raiz.setLevel(nivel)


# ---------------------------------------------------------------- el mutex de verdad (Windows)

@windows
def test_mutex_abandonado_por_una_instancia_muerta_se_toma(tmp_path, monkeypatch):
    """Otro proceso toma el mutex (como el programa) y se le mata sin soltarlo: el que esperaba lo
    recibe abandonado y arranca; sin nadie esperando, desaparece y el siguiente es el primero."""
    nombre = f"Local\\Anonimizador-prueba-{os.getpid()}-{time.monotonic_ns()}"
    monkeypatch.setattr(lanzador, "NOMBRE_MUTEX", nombre)
    codigo = ("import ctypes,sys,time; k=ctypes.WinDLL('kernel32'); k.CreateMutexW.restype=ctypes.c_void_p;"
              f"k.CreateMutexW(None, True, {nombre!r}); print('listo', flush=True); time.sleep(60)")
    otro = subprocess.Popen([sys.executable, "-c", codigo], stdout=subprocess.PIPE, text=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        assert otro.stdout.readline().strip() == "listo"
        segunda = lanzador.Instancia(tmp_path)
        assert not segunda.soy_la_primera()          # vivo: es de otro
        assert not segunda.tomar_si_libre()
        otro.kill()
        otro.wait()
        assert segunda.tomar_si_libre() and segunda.abandonado
    finally:
        otro.kill()


@windows
def test_proceso_vivo():
    assert lanzador.proceso_vivo(os.getpid()) == "vivo"
    p = subprocess.Popen([sys.executable, "-c", "pass"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    p.wait()
    assert lanzador.proceso_vivo(p.pid) in ("ya no existe", "vivo, pero no es el Anonimizador")


# ---------------------------------------------------------------- el aviso

def test_aviso_que_se_cierra_antes_del_retraso_no_sale():
    a = Aviso("Abriendo…", retraso=5).mostrar()
    a.cerrar()
    if a._hilo:
        a._hilo.join(2)
        assert not a._hilo.is_alive()
    assert not a.visto


def test_textos_para_quien_lo_usa():
    for texto in (lanzador.TEXTO_ABRIENDO, act.TEXTO_ACTUALIZANDO, act.TEXTO_ABRIENDO_TRAS):
        assert "Anonimizador" in texto and len(texto) < 100
    assert "pulsar" in lanzador.TEXTO_ABRIENDO   # que no vuelva a hacer doble clic


def test_el_aviso_se_quita_con_la_primera_peticion(monkeypatch):
    senales = []
    monkeypatch.setattr(lanzador, "avisar_ventana_abierta", lambda: senales.append(1))
    aviso, ultimo = _AvisoFalso(), {"t": 10.0}
    lanzador._quitar_aviso_al_abrirse(aviso, ultimo, desde=10.0, maximo=5)
    time.sleep(0.3)
    assert not aviso.cerrado
    ultimo["t"] = 11.0   # la página ha pedido algo: la ventana está abierta
    for _ in range(20):
        if aviso.cerrado and senales:
            break
        time.sleep(0.1)
    assert aviso.cerrado and senales == [1]


# ---------------------------------------------------------------- relanzar tras Update.exe

def _script(argv: list[str]) -> str:
    return base64.b64decode(argv[argv.index("-EncodedCommand") + 1]).decode("utf-16-le")


def test_relanzar_espera_a_update_y_abre_el_mismo_exe_fuera_de_la_instalacion(monkeypatch, caplog, tmp_path):
    llamadas = []

    class Popen:
        pid = 555

        def __init__(self, argv, **k):
            llamadas.append((argv, k))

    monkeypatch.setattr(act.subprocess, "Popen", Popen)
    exe = tmp_path / "Anon O'Brien" / "current" / "Anonimizador.exe"
    with caplog.at_level(logging.WARNING, "anonimizador"):
        act.relanzar_despues([10, 11], exe)
    (argv, k), = llamadas
    assert argv[0].lower().endswith(r"windowspowershell\v1.0\powershell.exe")
    assert "-NoProfile" in argv and "-NonInteractive" in argv and "Hidden" in argv
    s = _script(argv)
    assert "$ids = @(10,11)" in s
    assert "Get-Process -Id $ids" in s and f"}} {act.ESPERA_UPDATE}" in s
    assert "$exe = '" + str(exe).replace("'", "''") + "'" in s          # comillas escapadas
    assert s.index("Get-Process -Id $ids") < s.rindex("Start-Process -FilePath $exe")   # primero espera
    assert "-WorkingDirectory (Split-Path -Parent $exe)" in s
    assert act.TEXTO_ACTUALIZANDO in s and act.TEXTO_ABRIENDO_TRAS in s
    assert "Local\\Anonimizador-ventana-abierta" in s
    assert "} catch { $f = $null }" in s          # sin aviso, relanza igual
    # Ni consola ni carpeta de trabajo dentro de la instalación (bloquearía el cambio de current\)
    assert k["creationflags"] == 0x08000000 and k["cwd"]   # CREATE_NO_WINDOW; DETACHED_PROCESS no corre nada
    assert str(exe.parent) not in k["cwd"]
    assert "Update.exe (pid 10,11)" in caplog.text and "PowerShell pid 555" in caplog.text


def test_relanzar_sin_aviso_no_carga_winforms(monkeypatch, tmp_path):
    s = act.orden_relanzar([1], tmp_path / "A.exe", aviso=False)
    assert "Windows.Forms" not in s.split("function Esperar")[0] and "Start-Process" in s


@windows
def test_relanzar_de_verdad_tras_terminar_el_proceso(tmp_path, monkeypatch):
    """Sin el programa: un proceso dormido hace de Update.exe y un pythonw.exe (que solo apunta su
    carpeta de trabajo y la hora, vía sitecustomize) hace de Anonimizador.exe."""
    pythonw = Path(sys.base_prefix) / "pythonw.exe"
    if not pythonw.is_file():
        pytest.skip("sin pythonw.exe")
    marca = tmp_path / "relanzado.txt"
    sitio = tmp_path / "sitio"
    sitio.mkdir()
    (sitio / "sitecustomize.py").write_text(
        "import os, time\n"
        f"open({str(marca)!r}, 'w').write(os.getcwd() + '|' + repr(time.time()))\n"
        "os._exit(0)\n", encoding="utf-8")
    update = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(3)"],
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    monkeypatch.setenv("PYTHONPATH", str(sitio))   # después: el falso Update.exe no lo lleva
    ps = act.relanzar_despues([update.pid], pythonw, aviso=False)
    time.sleep(1.5)
    assert not marca.exists()                  # Update.exe sigue: aún no se abre
    update.wait()
    fin_update = time.time()
    ps.wait(timeout=30)
    for _ in range(100):   # Start-Process no espera a que el programa arranque
        if marca.exists() and marca.read_text():
            break
        time.sleep(0.1)
    assert marca.exists()
    carpeta, cuando = marca.read_text().split("|")
    assert os.path.normcase(carpeta.rstrip("\\")) == os.path.normcase(str(pythonw.parent))
    assert float(cuando) >= fin_update - 0.5
