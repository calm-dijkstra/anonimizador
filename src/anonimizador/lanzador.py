"""Arranque: servidor local + ventana de Microsoft Edge en modo aplicación.

- Servidor en 127.0.0.1, puerto libre aleatorio, token nuevo en cada arranque.
- Edge con perfil propio (%LOCALAPPDATA%\\Anonimizador\\perfil-edge). El proceso que se lanza no
  basta para saber si la ventana sigue abierta: si el perfil ya estaba abierto, Edge entrega la
  ventana al proceso existente y sale enseguida, y con un perfil recién creado (la primera vez en
  un PC) también puede salir antes de haber abierto el perfil. Por eso el programa solo termina
  cuando, además de haber salido ese proceso, Edge ya no tiene bloqueado el «lockfile» del perfil
  y la página lleva un rato sin hacer ninguna petición (con la ventana abierta, la página da
  señales de vida cada 15 s).
- Un solo arranque a la vez (mutex con nombre, en propiedad): el segundo abre otra ventana al mismo
  servidor. Si el primero muere sin cerrarse bien, el mutex queda libre o «abandonado» y el
  siguiente arranque lo toma y arranca normal, aunque quede un instancia.bin viejo.
- Si el arranque tarda, sale un aviso pequeño en la esquina (aviso.py) que se quita solo al abrirse
  la ventana: un doble clic nunca parece que «no hace nada». Y cada decisión de no abrir (o de
  esperar) queda en registro.txt con su motivo.
- Las descargas van siempre a la carpeta Descargas del usuario (se fija en el perfil de Edge), sin
  preguntar: así la página puede decir dónde se ha guardado cada archivo.
- Sin Edge: navegador por defecto con ?sin_edge=1 (la página avisa). Como no se sabe cuándo se
  cierra, el servidor se apaga tras un rato sin peticiones.
- Registro de errores en %LOCALAPPDATA%\\Anonimizador\\registro.txt, sin datos de los informes.
- Instalado con Setup.exe (Velopack): con la ventana ya abierta busca y descarga actualizaciones en
  segundo plano; la versión nueva se aplica lo último al cerrar, con el servidor ya parado
  (actualizaciones.py). Es la única conexión de red posible y no la hacen ni el servidor ni el modo
  preview. Si se abre mientras Update.exe aplica una versión, no arranca: se abre solo al terminar.
- Con una versión descargada, al cerrar la ventana no espera los 90 s de margen (SILENCIO_EDGE),
  sino SILENCIO_CON_ACTUALIZACION. Y si se vuelve a abrir antes, el arranque nuevo no reutiliza esa
  sesión: le pide por el servidor local (con su token) que se cierre y aplique, y se abre solo al
  terminar Update.exe, como arriba. Si su ventana sigue abierta, nunca se cierra (Sesion).
"""

from __future__ import annotations

import json
import logging
import logging.handlers
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from . import actualizaciones, version
from .aviso import Aviso, avisar_ventana_abierta
from .historial import Historial, carpeta_datos, cifrador_por_defecto
from .modulos import activos as modulos_activos, leer_lista

registro = logging.getLogger("anonimizador")

NOMBRE_MUTEX = "Local\\Anonimizador-instancia-unica"
ESPERA_SIN_EDGE = 4 * 60 * 60  # sin Edge: se apaga tras 4 h sin ninguna petición
# Con Edge: tras salir el proceso lanzado y soltar Edge el perfil, se apaga si no ha habido ninguna
# petición en este tiempo. La página da señales cada 15 s; el margen cubre que Edge las espacie
# (hasta 1 por minuto con la ventana minimizada mucho rato) y que la primera vez tarde en abrirla.
SILENCIO_EDGE = 90
# Con una actualización descargada se cierra antes para aplicarla: basta algo más que un latido de
# la página (15 s) por si el «lockfile» fallara con la ventana aún abierta.
SILENCIO_CON_ACTUALIZACION = 20
# Al pedirle cerrar, lo que se le da a Edge para soltar el perfil si la ventana se acaba de cerrar
ESPERA_SOLTAR_PERFIL = 5
ESPERA_ARRANQUE = 60          # lo que puede tardar el servidor en escuchar (la 1.ª vez el antivirus lo revisa todo)
ESPERA_OTRA_INSTANCIA = 120   # lo que espera un segundo doble clic a que la primera termine de arrancar
RETRASO_AVISO = 1.5           # si la ventana tarda más que esto en abrirse, sale el aviso de la esquina
ESPERA_PRIMERA_PETICION = 30  # el aviso se quita con la primera petición de la página (o tras esto)
TEXTO_ABRIENDO = "El Anonimizador se está abriendo. Espera un momento, no hace falta volver a pulsar."
TEXTO_BLOQUEADO = ("El Anonimizador no se ha podido abrir porque otra ventana suya se ha quedado "
                   "bloqueada.\n\nReinicia el ordenador y vuelve a abrirlo.")

# Flags de Edge. Las de --disable-features se han comprobado contra msedge.dll (Edge 157):
# un nombre desconocido se ignora sin error, así que no rompen en otras versiones.
FUNCIONES_DESACTIVADAS = [
    "msImplicitSignin",          # no iniciar sesión sola con la cuenta de Windows
    "msEdgeTranslate", "Translate",  # traducción (manda el texto a un servicio)
    "SpellcheckService",         # corrector en la nube
    "msSpellCheck",              # corrector de Microsoft (Editor)
    "OptimizationHints",         # consultas de «optimization guide»
    "MediaRouter", "DialMediaRouteProvider",  # búsqueda de dispositivos de emisión en la red local
    "msEdgeShoppingUI",          # compras
    "EdgeCollections",
    # SmartScreen no va aquí: desactivarlo por flag saca una barra amarilla de «seguridad en peligro».
    # Se apaga en las preferencias del perfil, y para 127.0.0.1 no consulta nada.
]
FLAGS_EDGE = [
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-extensions",
    "--disable-sync",
    "--disable-background-networking",   # sin descargas ni consultas en segundo plano
    "--disable-component-update",
    "--disable-default-apps",
    "--disable-domain-reliability",
    "--disable-client-side-phishing-detection",
    "--disable-breakpad", "--disable-crash-reporter",
    "--metrics-recording-only",          # métricas: no se envían
    "--no-pings",
    "--no-service-autorun",
    "--disable-features=" + ",".join(FUNCIONES_DESACTIVADAS),
]
# Preferencias del perfil propio (refuerzan las flags; nombres comprobados en msedge.dll)
PREFERENCIAS = {
    "browser": {"enable_spellchecking": False, "enable_text_prediction_v2": False},
    "spellcheck": {"use_spelling_service": False, "dictionaries": []},
    "translate": {"enabled": False},
    "search": {"suggest_enabled": False},
    "alternate_error_pages": {"enabled": False},
    "signin": {"allowed": False, "allowed_on_next_startup": False},
    "sync": {"disabled": True},
    "credentials_enable_service": False,
    "autofill": {"profile_enabled": False, "credit_card_enabled": False},
    "profile": {"password_manager_enabled": False},
    "smartscreen": {"enabled": False},
}
ESTADO_LOCAL = {"user_experience_metrics": {"reporting_enabled": False}}


# ---------------------------------------------------------------- registro


def configurar_registro(carpeta: Path) -> None:
    manejador = logging.handlers.RotatingFileHandler(carpeta / "registro.txt", maxBytes=512 * 1024,
                                                     backupCount=1, encoding="utf-8")
    manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    raiz = logging.getLogger()
    raiz.handlers[:] = [manejador]
    raiz.setLevel(logging.WARNING)
    for nombre in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(nombre)
        lg.handlers[:] = []
        lg.propagate = True
    logging.getLogger("uvicorn.access").setLevel(logging.CRITICAL)  # las rutas no se apuntan


def _salidas_sin_consola() -> None:
    """En el exe sin consola, sys.stdout/stderr son None: cualquier print rompería."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115


# ---------------------------------------------------------------- servidor


class ServidorLocal:
    def __init__(self, app, puerto: int = 0) -> None:
        import uvicorn

        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.bind(("127.0.0.1", puerto))
        self.puerto = self.sock.getsockname()[1]
        config = uvicorn.Config(app, log_config=None, access_log=False, lifespan="off", ws="none",
                                server_header=False, date_header=False)
        self.uv = uvicorn.Server(config)
        self.hilo = threading.Thread(target=self.uv.run, kwargs={"sockets": [self.sock]},
                                     name="servidor", daemon=True)

    def arrancar(self, espera: float = ESPERA_ARRANQUE) -> None:
        self.hilo.start()
        limite = time.monotonic() + espera
        while not self.uv.started:
            if not self.hilo.is_alive() or time.monotonic() > limite:
                raise RuntimeError("El servidor local no ha arrancado")
            time.sleep(0.05)

    def parar(self) -> None:
        self.uv.should_exit = True
        self.hilo.join(timeout=10)
        try:
            self.sock.close()
        except OSError:
            pass


# ---------------------------------------------------------------- una sola instancia


class Instancia:
    """Mutex con nombre de Windows + fichero con puerto, token y pid (cifrado con DPAPI).

    El mutex se crea en propiedad y no se suelta hasta que termina el proceso (también durante el
    cierre, hasta lanzar Update.exe). Windows lo suelta solo si el proceso muere o lo matan: si
    nadie más lo tenía abierto desaparece y el siguiente lo crea de nuevo; si otro arranque estaba
    esperando con él abierto, le llega «abandonado» (WAIT_ABANDONED) y lo toma. Así un
    instancia.bin que haya quedado de una sesión muerta nunca hace esperar a nadie."""

    def __init__(self, carpeta: Path) -> None:
        self.fichero = carpeta / "instancia.bin"
        self._cif = cifrador_por_defecto()
        self._mutex = None
        self.abandonado = False   # se tomó de una instancia que terminó sin soltarlo

    @staticmethod
    def _k32():
        import ctypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = ctypes.c_void_p
        k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k32.WaitForSingleObject.restype = ctypes.c_uint32
        return ctypes, k32

    def soy_la_primera(self) -> bool:
        if sys.platform != "win32":
            return True
        ctypes, k32 = self._k32()
        self._mutex = k32.CreateMutexW(None, True, NOMBRE_MUTEX)
        if not self._mutex or ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
            return True
        return self.tomar_si_libre()

    def tomar_si_libre(self) -> bool:
        """Con el mutex de otra instancia abierto: True (y queda en propiedad) si ya no lo tiene nadie."""
        if sys.platform != "win32" or not self._mutex:
            return True
        _, k32 = self._k32()
        r = k32.WaitForSingleObject(self._mutex, 0)
        if r == 0x80:   # WAIT_ABANDONED: el dueño terminó sin soltarlo (lo cerraron a la fuerza)
            self.abandonado = True
            return True
        return r == 0   # WAIT_OBJECT_0; WAIT_TIMEOUT (0x102): sigue siendo de otra

    def anunciar(self, puerto: int, token: str) -> None:
        datos = json.dumps({"puerto": puerto, "token": token, "pid": os.getpid()}).encode()
        self.fichero.write_bytes(self._cif.cifrar(datos))

    def retirar(self) -> None:
        try:
            self.fichero.unlink()
        except OSError:
            pass

    def leer(self) -> dict | None:
        try:
            return json.loads(self._cif.descifrar(self.fichero.read_bytes()))
        except Exception:  # noqa: BLE001
            return None


def proceso_vivo(pid: int) -> str:
    """Para el registro: «vivo», «vivo, pero no es el Anonimizador», «ya no existe» o «sin saber»."""
    if sys.platform != "win32":
        return "sin saber"
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    h = k32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return "ya no existe" if ctypes.get_last_error() == 87 else "sin saber"  # ERROR_INVALID_PARAMETER
    try:
        codigo = wintypes.DWORD()
        if k32.GetExitCodeProcess(h, ctypes.byref(codigo)) and codigo.value != 259:  # STILL_ACTIVE
            return "ya no existe"
        buf = ctypes.create_unicode_buffer(1024)
        n = wintypes.DWORD(len(buf))
        if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            if Path(buf.value).name.lower() != Path(sys.executable).name.lower():
                return "vivo, pero no es el Anonimizador"
        return "vivo"
    finally:
        k32.CloseHandle(h)


def _describir(info: dict | None) -> str:
    if not info:
        return "sin instancia.bin"
    pid = info.get("pid")
    return f"instancia.bin del pid {pid}, {proceso_vivo(pid)}" if pid else "instancia.bin sin pid"


def servidor_vivo(puerto: int, token: str) -> bool:
    peticion = urllib.request.Request(f"http://127.0.0.1:{puerto}/api/estado", headers={"X-Token": token})
    sin_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with sin_proxy.open(peticion, timeout=2) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def pedir_cierre_para_actualizar(puerto: int, token: str) -> dict | None:
    """A la instancia abierta: que se cierre para aplicar la actualización descargada si ya no tiene
    ventana (Sesion.pedir_cierre). Su respuesta, o None si no contesta o no sabe hacerlo (versión
    anterior sin esta ruta): entonces se sigue como siempre."""
    from .servidor import RUTA_CIERRE

    peticion = urllib.request.Request(f"http://127.0.0.1:{puerto}{RUTA_CIERRE}", data=b"", method="POST",
                                      headers={"X-Token": token})
    sin_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with sin_proxy.open(peticion, timeout=ESPERA_SOLTAR_PERFIL + 5) as r:
            respuesta = json.loads(r.read().decode("utf-8"))
        return respuesta if isinstance(respuesta, dict) else None
    except Exception:  # noqa: BLE001
        return None


class Sesion:
    """Lo que comparten el hilo principal, que espera a que se cierre la ventana, y el servidor,
    al que otro arranque puede pedir que la sesión se cierre para aplicar la actualización
    descargada. Solo se cierra así si hay una descargada y no queda ninguna ventana: el Edge
    lanzado ha salido y nadie tiene el perfil (ni otra ventana abierta desde otro arranque, que usa
    el mismo perfil). Sin Edge (navegador por defecto) no se sabe si la pestaña sigue: nunca."""

    def __init__(self, perfil: Path, *, pendiente: Callable[[], str | None] | None = None,
                 en_uso: Callable[[Path], bool] | None = None,
                 reloj: Callable[[], float] | None = None, dormir: Callable[[float], None] | None = None,
                 espera: float = ESPERA_SOLTAR_PERFIL) -> None:
        self.perfil = perfil
        self.proceso = None        # el Edge lanzado
        self.con_edge = False      # se sabe si hay ventana (abierta con Edge, no con el navegador)
        self.cerrar = threading.Event()
        self._pendiente = pendiente or actualizaciones.version_pendiente
        self._en_uso = en_uso or perfil_en_uso
        self._reloj = reloj or time.monotonic
        self._dormir = dormir or time.sleep
        self._espera = espera

    def ventana_abierta(self) -> bool:
        """Si la ventana se acaba de cerrar, Edge tarda un poco en salir y soltar el perfil: se le
        da hasta `espera` segundos antes de dar la ventana por abierta."""
        fin = self._reloj() + self._espera
        while True:
            edge_sigue = self.proceso is not None and self.proceso.poll() is None
            if not edge_sigue and not self._en_uso(self.perfil):
                return False
            if self._reloj() >= fin:
                return True
            self._dormir(0.25)

    def pedir_cierre(self) -> dict:
        version_nueva = self._pendiente()
        if not version_nueva:
            registro.warning("Otro arranque pregunta si esta sesión se cierra para actualizarse: no hay "
                             "ninguna versión descargada, sigue abierta")
            return {"cierra": False, "motivo": "sin_actualizacion"}
        if self.cerrar.is_set():
            return {"cierra": True, "version": version_nueva, "pid": os.getpid()}
        if not self.con_edge:
            registro.warning("Otro arranque pide cerrar esta sesión para aplicar la %s, pero sin Edge no se "
                             "sabe si la ventana sigue abierta: sigue abierta", version_nueva)
            return {"cierra": False, "motivo": "sin_edge", "version": version_nueva}
        if self.ventana_abierta():
            registro.warning("Otro arranque pide cerrar esta sesión para aplicar la %s, pero la ventana "
                             "sigue abierta: no se cierra (se aplicará al cerrarla)", version_nueva)
            return {"cierra": False, "motivo": "ventana_abierta", "version": version_nueva}
        registro.warning("Otro arranque pide cerrar esta sesión, que ya no tiene ventana, para aplicar la %s: "
                         "se cierra ya", version_nueva)
        self.cerrar.set()
        return {"cierra": True, "version": version_nueva, "pid": os.getpid()}


# ---------------------------------------------------------------- Edge


def buscar_edge() -> Path | None:
    candidatas: list[Path] = []
    if sys.platform == "win32":
        try:
            import winreg

            for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                try:
                    with winreg.OpenKey(raiz, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe") as k:
                        candidatas.append(Path(winreg.QueryValue(k, None)))
                except OSError:
                    pass
        except ImportError:
            pass
    for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base:
            candidatas.append(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    return next((c for c in candidatas if c.is_file()), None)


def perfil_en_uso(perfil: Path) -> bool:
    """Edge mantiene <perfil>/lockfile abierto en exclusiva mientras corre (y lo borra al salir)."""
    lf = perfil / "lockfile"
    if not lf.exists():
        return False
    try:
        fd = os.open(lf, os.O_RDWR)
    except PermissionError:
        return True
    except OSError:
        return False
    os.close(fd)
    return False


def _mezclar(destino: dict, origen: dict) -> dict:
    for k, v in origen.items():
        if isinstance(v, dict) and isinstance(destino.get(k), dict):
            _mezclar(destino[k], v)
        else:
            destino[k] = v
    return destino


def carpeta_descargas() -> Path | None:
    """La carpeta Descargas del usuario (aunque esté movida a otro sitio), o None si no se sabe."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                        ("Data4", ctypes.c_ubyte * 8)]

        # FOLDERID_Downloads {374DE290-123F-4565-9164-39C4925E467B}
        guid = GUID(0x374DE290, 0x123F, 0x4565, (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
        ruta = ctypes.c_wchar_p()
        shell32, ole32 = ctypes.windll.shell32, ctypes.windll.ole32
        if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(ruta)) != 0:
            return None
        try:
            return Path(ruta.value) if ruta.value else None
        finally:
            ole32.CoTaskMemFree(ruta)
    except Exception:  # noqa: BLE001
        return None


def preferencias(descargas: Path | None) -> dict:
    if descargas is None:
        return PREFERENCIAS
    carpeta = str(descargas)
    return _mezclar(json.loads(json.dumps(PREFERENCIAS)), {
        "download": {"default_directory": carpeta, "prompt_for_download": False, "directory_upgrade": True},
        "savefile": {"default_directory": carpeta},
    })


def hora_chrome(ahora: datetime | None = None) -> str:
    """Formato de hora de Chrome/Edge en Local State: microsegundos desde 1601-01-01 UTC, como texto."""
    ahora = ahora or datetime.now(timezone.utc)
    return str((ahora - datetime(1601, 1, 1, tzinfo=timezone.utc)) // timedelta(microseconds=1))


def _sin_sondeo_de_contrasena(estado: dict, ahora: datetime | None = None) -> None:
    """Con un perfil nuevo, Edge comprueba si la cuenta de Windows tiene la contraseña vacía
    intentando entrar con una vacía: Windows lo cuenta como inicio de sesión fallido y, si se repite,
    bloquea la cuenta. No lo hace si `os_password_last_changed` es posterior al último cambio de
    contraseña: se pone «ahora», solo si no estaba (si ya lo había escrito Edge, se respeta)."""
    gestor = estado.setdefault("password_manager", {})
    if isinstance(gestor, dict) and "os_password_last_changed" not in gestor:
        gestor["os_password_last_changed"] = hora_chrome(ahora)


def preparar_perfil(perfil: Path, descargas: Path | None = None) -> None:
    """Escribe las preferencias de privacidad (y la carpeta de descargas) en el perfil (solo con Edge cerrado)."""
    for ruta, prefs in ((perfil / "Default" / "Preferences", preferencias(descargas)),
                        (perfil / "Local State", ESTADO_LOCAL)):
        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            actual = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
            nuevo = _mezclar(actual, prefs)
            if ruta.name == "Local State":
                _sin_sondeo_de_contrasena(nuevo)
            ruta.write_text(json.dumps(nuevo), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            registro.warning("No se han podido fijar las preferencias de Edge: %s", type(e).__name__)


def argumentos_edge(edge: Path, url: str, perfil: Path) -> list[str]:
    return [str(edge), f"--app={url}", f"--user-data-dir={perfil}", *FLAGS_EDGE]


def abrir_edge(edge: Path, url: str, perfil: Path) -> subprocess.Popen:
    if not perfil_en_uso(perfil):
        preparar_perfil(perfil, carpeta_descargas())
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(argumentos_edge(edge, url, perfil), creationflags=flags,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def esperar_cierre_edge(proceso, perfil: Path, ultima_peticion: Callable[[], float], *,
                        silencio: float = SILENCIO_EDGE, paso: float = 1.0,
                        silencio_con_actualizacion: float = SILENCIO_CON_ACTUALIZACION,
                        pendiente: Callable[[], object] = lambda: False,
                        parar: threading.Event | None = None,
                        en_uso: Callable[[Path], bool] = perfil_en_uso,
                        reloj: Callable[[], float] = time.monotonic,
                        dormir: Callable[[float], None] = time.sleep) -> str:
    """Vuelve cuando la ventana se ha cerrado: el proceso lanzado ha salido, Edge no tiene el perfil
    bloqueado y no ha llegado ninguna petición en `silencio` segundos (`ultima_peticion` da el
    instante de la última, en el reloj `reloj`). No basta con que salga el proceso: puede ser solo
    el que entregó la ventana a otro, o, la primera vez en un PC, salir antes de que Edge bloquee
    el perfil. Si hay una actualización descargada (`pendiente()`), el silencio es
    `silencio_con_actualizacion`, para aplicarla enseguida. Con `parar` puesto (otro arranque lo ha
    pedido, Sesion.pedir_cierre) vuelve ya. Devuelve «cerrada», «cerrada_con_actualizacion» o «pedido»."""
    proceso.wait()
    while not (parar is not None and parar.is_set()):
        con_actualizacion = bool(pendiente())
        limite = min(silencio, silencio_con_actualizacion) if con_actualizacion else silencio
        if not en_uso(perfil) and reloj() - ultima_peticion() >= limite:
            return "cerrada_con_actualizacion" if con_actualizacion else "cerrada"
        dormir(paso)
    return "pedido"


def url_de(puerto: int, token: str, sin_edge: bool = False) -> str:
    return f"http://127.0.0.1:{puerto}/{'?sin_edge=1' if sin_edge else ''}#t={token}"


def abrir_ventana(puerto: int, token: str, perfil: Path) -> subprocess.Popen | None:
    edge = buscar_edge()
    if edge:
        return abrir_edge(edge, url_de(puerto, token), perfil)
    webbrowser.open(url_de(puerto, token, sin_edge=True))
    return None


# ---------------------------------------------------------------- principal


def _lista_modulos(texto: str) -> str:
    import argparse

    try:
        leer_lista(texto)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None
    return texto


def argumentos(args: list[str] | None = None):
    import argparse

    p = argparse.ArgumentParser(prog="anonimizador", description="Anonimizador local.")
    p.add_argument("--preview", action="store_true",
                   help="Modo de prueba: no abre Edge, no pide token y guarda los datos aparte "
                        "(%%LOCALAPPDATA%%\\Anonimizador-preview). Para probarlo desde otro aparato de una red privada.")
    p.add_argument("--puerto", type=int, default=8470, help="Puerto fijo en 127.0.0.1 del modo preview (8470).")
    p.add_argument("--modulos", type=_lista_modulos, default=None, metavar="documentos,tablas",
                   help="Módulos activos (para desarrollo y preview). Sin ella: los de la edición "
                        "empaquetada (edicion.json) o, si no hay, todos los que existen.")
    p.add_argument("--comprobar-actualizaciones", action="store_true",
                   help="Solo con el programa instalado: busca una versión nueva en el origen de esta "
                        "compilación, la descarga si la hay (se aplica al terminar) y escribe el resultado. "
                        "No abre la ventana ni arranca el servidor.")
    # Solo para probar las actualizaciones instalado: una sesión sin servidor ni ventana de N segundos
    p.add_argument("--simular-sesion", type=float, default=None, metavar="SEGUNDOS", help=argparse.SUPPRESS)
    p.add_argument("--host", action="append", default=[], metavar="NOMBRE",
                   help="Solo en preview: otro nombre de host admitido en la cabecera Host, además de "
                        "127.0.0.1, localhost y los de la red privada (*.ts.net); p. ej., el del proxy "
                        "que lo publica. «.dominio» admite sus subdominios. Se puede repetir.")
    return p.parse_args(args)


def abierto_desde_el_zip(exe: Path, temporal: str | None) -> bool:
    """Doble clic dentro del zip: Windows lo saca a una carpeta temporal que luego desaparece."""
    if any(parte.lower().endswith(".zip") for parte in exe.parts[:-1]):
        return True
    if temporal:
        try:
            exe.resolve().relative_to(Path(temporal).resolve())
            return True
        except (ValueError, OSError):
            pass
    return False


def avisar(texto: str) -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, texto, "Anonimizador", 0x40)  # MB_ICONINFORMATION


def _consola_del_padre() -> None:
    """El .exe no tiene consola: para --comprobar-actualizaciones escribe en la de quien lo lanza."""
    if sys.stdout is not None or sys.platform != "win32":
        return
    import ctypes

    if ctypes.windll.kernel32.AttachConsole(-1):  # ATTACH_PARENT_PROCESS
        sys.stdout = open("CONOUT$", "w", encoding="utf-8")  # noqa: SIM115
        sys.stderr = sys.stdout


def main(args: list[str] | None = None) -> None:
    args = list(args if args is not None else sys.argv[1:])
    if "--comprobar-actualizaciones" in args or "--simular-sesion" in args:
        _consola_del_padre()
    _salidas_sin_consola()
    opciones = argumentos(args)
    if opciones.comprobar_actualizaciones:
        raise SystemExit(actualizaciones.comprobar())
    if opciones.simular_sesion is not None:
        raise SystemExit(actualizaciones.simular_sesion(opciones.simular_sesion,
                                                        lambda t: print(t, flush=True)))
    if opciones.preview:
        preview(opciones.puerto, opciones.modulos, tuple(opciones.host))
        return
    if opciones.host:
        raise SystemExit("--host solo vale con --preview.")
    if getattr(sys, "frozen", False) and abierto_desde_el_zip(Path(sys.executable), os.environ.get("TEMP")):
        avisar("Primero hay que descomprimir el zip.\n\n"
               "Cierra esta ventana, pulsa con el botón derecho sobre Anonimizador.zip y elige "
               "«Extraer todo…». Después abre Anonimizador.exe desde la carpeta que se crea.")
        return
    carpeta = carpeta_datos()
    configurar_registro(carpeta)
    perfil = carpeta / "perfil-edge"
    try:
        _main(carpeta, perfil, opciones.modulos)
    except Exception as e:  # noqa: BLE001
        from .servidor import _registrar_excepcion

        _registrar_excepcion("al arrancar", e)
        raise SystemExit(1) from None


def _main(carpeta: Path, perfil: Path, modulos: str | None = None) -> None:
    # Si tarda en abrirse la ventana, sale el aviso de la esquina; si no, no se llega a ver.
    aviso = Aviso(TEXTO_ABRIENDO, retraso=RETRASO_AVISO).mostrar()
    try:
        _arrancar(carpeta, perfil, modulos, aviso)
    finally:
        aviso.cerrar()


def _aplazar(pids: list[int], aviso: Aviso, motivo: str) -> None:
    """Update.exe aplica una versión y cerraría este proceso: no se abre ahora. El PowerShell que
    lo vuelve a abrir al terminar enseña su propio aviso (este proceso termina ya)."""
    aviso.cerrar()
    registro.warning("No se abre la ventana: %s (Update.exe, pid %s, está aplicando una actualización); "
                     "se abrirá sola cuando termine", motivo, ",".join(map(str, pids)))
    actualizaciones.relanzar_despues(pids)


def _otra_instancia(instancia: Instancia, perfil: Path, aviso: Aviso) -> bool:
    """El mutex es de otra instancia. True si ya está resuelto (otra ventana a su servidor, relanzar
    tras la actualización o se rinde); False si la otra ha terminado y este arranque sigue como
    el primero."""
    limite = time.monotonic() + ESPERA_OTRA_INSTANCIA
    esperando = False
    cerrando = False   # se le ha pedido que se cierre para aplicar una actualización y ha dicho que sí
    info = None
    while time.monotonic() < limite:
        info = instancia.leer()
        if info and not cerrando and servidor_vivo(info["puerto"], info["token"]):
            respuesta = pedir_cierre_para_actualizar(info["puerto"], info["token"])
            if respuesta and respuesta.get("cierra"):
                registro.warning("Ya estaba abierto (pid %s), sin ventana y con la %s descargada: se ha cerrado "
                                 "para aplicarla y se abrirá la versión nueva en cuanto termine",
                                 info.get("pid"), respuesta.get("version"))
                cerrando = True
                aviso.cambiar(actualizaciones.TEXTO_ACTUALIZANDO)
                limite = time.monotonic() + ESPERA_OTRA_INSTANCIA
                continue
            if respuesta and respuesta.get("version"):
                registro.warning("La instancia abierta (pid %s) tiene la %s descargada, pero no se cierra (%s): "
                                 "se aplicará al cerrarla", info.get("pid"), respuesta.get("version"),
                                 respuesta.get("motivo"))
            registro.warning("Ya estaba abierto (pid %s): se abre otra ventana con el mismo servidor",
                             info.get("pid"))
            abrir_ventana(info["puerto"], info["token"], perfil)
            avisar_ventana_abierta()
            if aviso.visto:
                time.sleep(2)   # que dé tiempo a salir la ventana antes de quitar el aviso
            return True
        pids = actualizaciones.actualizando()
        if pids:
            _aplazar(pids, aviso, "la instancia abierta se ha cerrado para actualizarse"
                     + (" (a petición de este arranque)" if cerrando else ""))
            return True
        if instancia.tomar_si_libre():
            registro.warning("La otra instancia ha terminado mientras se esperaba (%s%s): se arranca normal",
                             _describir(info), "; se cerró a la fuerza" if instancia.abandonado else "")
            return False
        if not esperando and not cerrando:
            registro.warning("Hay otra instancia que aún no responde (%s): se espera hasta %d s",
                             _describir(info), ESPERA_OTRA_INSTANCIA)
            esperando = True
        time.sleep(0.5)
    registro.error("Hay otra instancia pero no responde en %d s (%s): no se abre la ventana",
                   ESPERA_OTRA_INSTANCIA, _describir(info))
    aviso.cerrar()
    avisar(TEXTO_BLOQUEADO)
    return True


def _quitar_aviso_al_abrirse(aviso: Aviso, ultimo: dict, desde: float,
                             maximo: float = ESPERA_PRIMERA_PETICION) -> None:
    """En segundo plano: con la primera petición de la página (la ventana ya está abierta), quita el
    aviso propio y el del PowerShell que relanza tras una actualización, si lo hay."""
    def vigilar() -> None:
        fin = time.monotonic() + maximo
        while ultimo["t"] <= desde and time.monotonic() < fin and not aviso.cerrado:
            time.sleep(0.2)
        aviso.cerrar()
        avisar_ventana_abierta()

    threading.Thread(target=vigilar, name="aviso-al-abrir", daemon=True).start()


def _arrancar(carpeta: Path, perfil: Path, modulos: str | None, aviso: Aviso) -> None:
    instancia = Instancia(carpeta)
    if not instancia.soy_la_primera() and _otra_instancia(instancia, perfil, aviso):
        return
    if instancia.abandonado:
        registro.warning("La sesión anterior terminó sin cerrarse bien (mutex abandonado): se arranca normal")
    anterior = instancia.leer()
    if anterior:
        # Con el mutex en la mano, un instancia.bin solo puede ser de una sesión que ya no existe
        registro.warning("Quedaba instancia.bin de una sesión que no se cerró bien (%s): se descarta",
                         _describir(anterior))
        instancia.retirar()

    pids = actualizaciones.actualizando()
    if pids:
        _aplazar(pids, aviso, "se ha abierto mientras se instalaba una versión nueva")
        return

    from .servidor import crear_app, nuevo_token

    token = nuevo_token()
    historial = Historial(carpeta / "historial.sqlite")
    # Con Edge, las descargas van a Descargas (preparar_perfil): la página puede decirlo
    descargas = "Descargas" if buscar_edge() and carpeta_descargas() else None
    # Actualizaciones: solo instalado y con origen; la búsqueda automática, según el ajuste de la usuaria
    actualizador = actualizaciones.para_esta_sesion(lambda: historial.ajustes()["buscar_actualizaciones"])
    actualizaciones.revisar_intento_anterior(version())
    sesion = Sesion(perfil)
    app = crear_app(historial, token, descargas=descargas, modulos=modulos_activos(modulos),
                    actualizaciones=actualizador, cierre=sesion.pedir_cierre)
    ultimo = {"t": time.monotonic()}
    from .servidor import RUTA_CIERRE

    @app.middleware("http")
    async def _actividad(request, call_next):
        if request.url.path != RUTA_CIERRE:   # la pide otro arranque, no la página
            ultimo["t"] = time.monotonic()
        return await call_next(request)

    servidor = ServidorLocal(app)
    servidor.arrancar()
    instancia.anunciar(servidor.puerto, token)
    try:
        _quitar_aviso_al_abrirse(aviso, ultimo, time.monotonic())
        proceso = abrir_ventana(servidor.puerto, token, perfil)
        sesion.proceso, sesion.con_edge = proceso, proceso is not None
        actualizador.arrancar()   # busca y descarga en segundo plano; no aplica nada con el programa abierto
        if proceso is not None:
            motivo = esperar_cierre_edge(proceso, perfil, lambda: ultimo["t"],
                                         pendiente=actualizaciones.hay_pendiente, parar=sesion.cerrar)
            if motivo == "cerrada_con_actualizacion":
                registro.warning("Ventana cerrada con la %s descargada: se cierra a los %d s sin peticiones "
                                 "(no a los %d) para aplicarla", actualizaciones.version_pendiente(),
                                 SILENCIO_CON_ACTUALIZACION, SILENCIO_EDGE)
        else:
            while time.monotonic() - ultimo["t"] < ESPERA_SIN_EDGE:
                time.sleep(5)
    finally:
        actualizador.detener()
        instancia.retirar()
        servidor.parar()
        historial.cerrar()
        actualizaciones.aplicar_al_salir()   # lo último: Update.exe espera a que termine este proceso


# Hosts que admite el preview además de 127.0.0.1/localhost: los nombres de la red privada, por si
# su proxy pasa la cabecera Host original. Esos nombres solo los resuelve el servicio de esa red, y
# ninguna web de fuera puede hacer que apunten a 127.0.0.1: no abre la puerta al DNS rebinding.
HOSTS_PREVIEW = (".ts.net",)


def preview(puerto: int, modulos: str | None = None, hosts_extra: tuple[str, ...] = ()) -> None:
    """Servidor en 127.0.0.1:<puerto> sin token ni Edge, con datos en Anonimizador-preview.
    Solo escucha en local: para verlo desde otro aparato hay que publicarlo en una red privada
    (un proxy inverso o una VPN que solo vean tus aparatos), nunca en internet."""
    from .servidor import crear_app

    carpeta = carpeta_datos("Anonimizador-preview")
    configurar_registro(carpeta)
    historial = Historial(carpeta / "historial.sqlite")
    activos = modulos_activos(modulos)
    app = crear_app(historial, exigir_token=False, modulos=activos,
                    hosts_extra=HOSTS_PREVIEW + hosts_extra)
    servidor = ServidorLocal(app, puerto)
    servidor.arrancar()
    ids = ", ".join(m.id for m in activos) or "ninguno"
    print(f"Anonimizador (preview) en http://127.0.0.1:{servidor.puerto}/ · datos en {carpeta} · módulos: {ids} "
          "· Ctrl+C para parar", flush=True)
    try:
        while servidor.hilo.is_alive():
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        servidor.parar()
        historial.cerrar()


if __name__ == "__main__":
    main()
