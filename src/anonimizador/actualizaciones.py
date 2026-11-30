"""Actualizaciones automáticas con Velopack, solo con el programa instalado con su Setup.exe.

Es la única conexión de red que puede hacer el programa, y vive en el lanzador: nada del servidor
ni del tratamiento de documentos importa este módulo (el servidor solo recibe un objeto para
consultar el estado y pedir «Buscar ahora»). Lo único que sale es la petición de la lista de
versiones al origen configurado y, si hay una nueva, su descarga, sin identificadores propios; la
petición revela la IP del PC a quien aloja el origen (GitHub). Con un origen «carpeta» (local o
sincronizada) no hay red. El proxy: el de las variables HTTPS_PROXY / HTTP_PROXY / ALL_PROXY /
NO_PROXY (lo que lee la biblioteca HTTP de Velopack, ureq); el proxy del sistema (WinINET/PAC) no.

Apagado del todo (sin cargar velopack): sin instalar (desarrollo, `--preview`, pruebas, zip
portable) o sin origen en el `actualizaciones.json` del paquete (la compilación por defecto).
Además se apaga con la directiva de la organización (DesactivarActualizaciones=1 en
HKLM o HKCU\\Software\\Policies\\Anonimizador; manda sobre todo) y la búsqueda automática con el
ajuste «buscar_actualizaciones» (por defecto, sí; «Buscar ahora» sigue funcionando).

Flujo, sin pantallas nuevas:
- Con la ventana ya abierta, un hilo busca al poco de arrancar y luego cada CADA segundos; si falla,
  vuelve a probar con espera creciente (REINTENTO_MIN, el doble cada vez, hasta CADA).
- Si hay una versión nueva, la descarga (Velopack comprueba su SHA-256 con la lista de versiones) y
  la deja pendiente. Nada más mientras el programa está abierto.
- Lo último del cierre (servidor ya parado, justo antes de terminar el proceso) es lanzar Update.exe
  para aplicarla, sin reiniciar. Velopack la aplica sin romper la versión que había: la descomprime
  aparte, cambia la carpeta current\\ por la nueva y, si el cambio falla, deja la anterior.
- Con una versión descargada, el cierre no espera el margen de siempre tras cerrar la ventana; y si
  se vuelve a abrir mientras la sesión anterior sigue en marcha sin ventana, el arranque nuevo le
  pide que se cierre para aplicarla y se abre solo al terminar (lanzador.py, Sesion). Si la ventana
  sigue abierta, nunca se cierra: se abre otra ventana con la sesión que había.

Por qué no antes: Update.exe «apply --waitPid» espera como mucho 60 s a que termine el proceso y
después cierra a la fuerza todo lo que corre desde la carpeta de instalación (shared::operation_wait
y force_stop_package en el código de Velopack). Lanzado con la ventana abierta, cerraba el programa
en uso al minuto. Por lo mismo, un arranque nuevo mientras Update.exe aplica una versión no
arranca (lo cerraría): deja encargado volver a abrir el programa cuando termine (relanzar_despues).

Cada paso queda en el registro (registro.txt), sin rutas ni datos de quien lo usa.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Callable, Mapping

registro = logging.getLogger("anonimizador.actualizaciones")
registro.setLevel(logging.INFO)   # cada paso al registro (el resto del programa solo apunta avisos)

CONFIG = Path(__file__).resolve().parent / "actualizaciones.json"
# Sin «http» a propósito: el origen web genérico de Velopack añade a la petición la versión, el id
# del programa y un identificador propio de cada instalación (?localVersion=…&id=…&stagingId=…).
# El de GitHub solo pide la lista de Releases y sus ficheros.
TIPOS = ("carpeta", "github")
_VARIABLE = re.compile(r"%([^%]+)%")

CADA = 4 * 60 * 60            # con el programa abierto, busca cada 4 h
ESPERA_INICIAL = 20           # la primera, poco después de abrir la ventana
REINTENTO_MIN = 15 * 60       # tras un fallo: 15 min, 30, 60… hasta CADA

CLAVE_DIRECTIVA = r"Software\Policies\Anonimizador"
VALOR_DIRECTIVA = "DesactivarActualizaciones"


# ---------------------------------------------------------------- configuración (de compilación)


@dataclass(frozen=True)
class Origen:
    tipo: str        # "carpeta" (ruta local o sincronizada) o "github" (Releases de un repo público)
    ubicacion: str   # ya con las variables de entorno expandidas
    exigir_firma: bool = False   # ver firma_valida()

    def fuente(self):
        """El origen tal como lo pide velopack.UpdateManager (siempre explícito: sin él, Velopack
        usaría su servicio en la nube)."""
        import velopack

        if self.tipo == "github":
            return velopack.GithubSource(self.ubicacion, None, False)
        return self.ubicacion  # carpeta: Velopack la reconoce como ruta local (FileSource, sin red)


def config_de_compilacion(tipo: str | None = None, ubicacion: str | None = None,
                          exigir_firma: bool = False) -> dict:
    """Lo que empaquetar.spec escribe como actualizaciones.json. Sin tipo: actualizaciones apagadas."""
    tipo = (tipo or "").strip().lower()
    if not tipo:
        return {"origen": None}
    if tipo not in TIPOS:
        raise ValueError(f"Origen de actualizaciones desconocido: {tipo!r} (hay: {', '.join(TIPOS)})")
    if not (ubicacion or "").strip():
        raise ValueError(f"Falta la ubicación del origen de actualizaciones {tipo!r}")
    return {"origen": tipo, "ubicacion": ubicacion.strip(), "exigir_firma": bool(exigir_firma)}


def expandir(texto: str, entorno: Mapping[str, str] | None = None) -> str | None:
    """Sustituye %VARIABLE% (sin distinguir mayúsculas, como Windows). None si falta alguna."""
    entorno = os.environ if entorno is None else entorno
    valores = {k.upper(): v for k, v in entorno.items()}
    faltan = []

    def poner(m: re.Match) -> str:
        valor = valores.get(m.group(1).upper())
        if not valor:
            faltan.append(m.group(1))
            return m.group(0)
        return valor

    resultado = _VARIABLE.sub(poner, texto)
    return None if faltan else resultado


def leer_origen(ruta: Path | None = None, entorno: Mapping[str, str] | None = None) -> Origen | None:
    """El origen del actualizaciones.json del paquete, o None si no hay (o no vale)."""
    ruta = CONFIG if ruta is None else ruta
    if not ruta.is_file():
        return None
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        tipo = datos.get("origen")
        if not tipo:
            return None
        if tipo not in TIPOS:
            raise ValueError(f"origen desconocido: {tipo!r}")
        ubicacion = expandir(str(datos.get("ubicacion") or "").strip(), entorno)
        if not ubicacion:
            raise ValueError("ubicación vacía o con una variable de entorno que no existe")
        if tipo == "github" and not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/?", ubicacion):
            raise ValueError("el origen github tiene que ser https://github.com/<cuenta>/<repo>")
        if tipo == "carpeta" and not PureWindowsPath(ubicacion).is_absolute():
            raise ValueError("la carpeta de actualizaciones tiene que ser una ruta completa")
        exigir = datos.get("exigir_firma", False)
        if not isinstance(exigir, bool):
            raise ValueError("exigir_firma tiene que ser true o false")
    except Exception as e:  # noqa: BLE001 — mal configurado: sin actualizaciones, el programa sigue
        registro.warning("actualizaciones.json no vale (%s): sin actualizaciones", e)
        return None
    return Origen(tipo, ubicacion, exigir)


# ---------------------------------------------------------------- directiva de la organización


def _leer_directiva(raiz: str) -> object:
    import winreg

    hive = winreg.HKEY_LOCAL_MACHINE if raiz == "HKLM" else winreg.HKEY_CURRENT_USER
    try:
        with winreg.OpenKey(hive, CLAVE_DIRECTIVA, 0, winreg.KEY_READ) as k:
            return winreg.QueryValueEx(k, VALOR_DIRECTIVA)[0]
    except OSError:
        return None


def directiva(leer: Callable[[str], object] | None = None) -> str | None:
    """«equipo» (HKLM) o «usuario» (HKCU) si la organización ha desactivado las actualizaciones
    (DesactivarActualizaciones = 1); None si no. Solo lectura; la del equipo manda."""
    if leer is None:
        if sys.platform != "win32":
            return None
        leer = _leer_directiva
    for raiz, quien in (("HKLM", "equipo"), ("HKCU", "usuario")):
        try:
            valor = leer(raiz)
        except Exception:  # noqa: BLE001
            valor = None
        if valor is not None and str(valor).strip() not in ("", "0"):
            return quien
    return None


# ---------------------------------------------------------------- ¿instalado con Velopack?


def instalado(exe: Path | None = None, congelado: bool | None = None) -> bool:
    """Instalado con Setup.exe de Velopack: el .exe empaquetado vive en <raíz>\\current\\ y
    <raíz>\\Update.exe está al lado. Solo mira ficheros: no carga velopack."""
    congelado = getattr(sys, "frozen", False) if congelado is None else congelado
    if not congelado:
        return False
    carpeta = (Path(sys.executable) if exe is None else exe).parent
    return carpeta.name.lower() == "current" and (carpeta.parent / "Update.exe").is_file()


def _raiz_instalacion() -> Path:
    return Path(sys.executable).parent.parent


def origen_activo(exe: Path | None = None, congelado: bool | None = None,
                  config: Path | None = None) -> Origen | None:
    """El origen si las actualizaciones pueden funcionar (instalado y con origen), si no None."""
    if not instalado(exe, congelado):
        return None
    return leer_origen(config)


def arrancar_velopack() -> None:
    """Lo primero al arrancar el .exe: atiende los avisos de Velopack al instalar, actualizar o
    desinstalar (y en ese caso termina el proceso). Sin instalar no hace nada.
    Sin aplicar al arrancar las versiones ya descargadas: Velopack cerraría el programa que ya
    está abierto si se hace un segundo doble clic. Se aplican al cerrar (aplicar_al_salir)."""
    if not instalado():
        return
    try:
        import velopack

        velopack.App().set_auto_apply_on_startup(False).run()
    except Exception:  # noqa: BLE001 — si Velopack falla, el programa se abre igual (aún sin registro)
        pass


# ---------------------------------------------------------------- integridad y firma


def firma_valida(paquete: Path) -> bool:
    """Autenticidad del paquete descargado (además del SHA-256 que ya comprueba Velopack con la
    lista de versiones, que solo prueba que el paquete es el que dice la lista).
    Aún no hay firma de código: cuando la haya (p. ej. SignPath), aquí se comprobará con
    WinVerifyTrust la firma Authenticode del Anonimizador.exe de dentro del paquete y que el editor
    es el esperado. Mientras, si una compilación pide exigir_firma, no se instala nada (falla
    cerrado) en vez de instalar sin comprobar."""
    registro.warning("La comprobación de firma aún no está hecha: no se instala %s", paquete.name)
    return False


# ---------------------------------------------------------------- buscar y descargar (en uso); aplicar (al salir)


@dataclass(frozen=True)
class Resultado:
    actual: str
    nueva: str | None = None   # versión descargada, pendiente de aplicar al cerrar
    pendiente: bool = False    # ya estaba descargada de antes (sin poder mirar el origen o igual)
    notas: str = ""            # notas de la versión nueva (Markdown, del CHANGELOG)

    def texto(self) -> str:
        if self.nueva:
            return (f"versión instalada {self.actual}; descargada la {self.nueva}, "
                    "se aplicará al cerrar el programa")
        return f"versión instalada {self.actual}; no hay ninguna más nueva"


_bloqueo = threading.Lock()
_pendiente: tuple | None = None   # (gestor de Velopack, versión a aplicar) hasta el cierre


def buscar_y_preparar(origen: Origen, gestor_de: Callable | None = None,
                      al_descargar: Callable[[str], None] | None = None) -> Resultado:
    """Mira el origen y, si hay una versión más nueva, la descarga y la deja pendiente. No lanza
    nada: se aplica con aplicar_al_salir(), al final del cierre. Lanza la excepción de Velopack si
    algo falla (también si el SHA-256 del paquete no cuadra con la lista de versiones)."""
    global _pendiente
    if gestor_de is None:
        import velopack

        gestor_de = velopack.UpdateManager
    gestor = gestor_de(origen.fuente())
    actual = gestor.get_current_version()
    registro.info("Buscando actualizaciones (origen %s; instalada %s)", origen.tipo, actual)
    info = gestor.check_for_updates()
    if info is None:
        # Descargada en otra sesión que no llegó a aplicarla (p. ej. se apagó el PC con el programa abierto)
        pendiente = gestor.get_update_pending_restart()
        if pendiente is None:
            registro.info("Al día: no hay ninguna versión más nueva que la %s", actual)
            return Resultado(actual)
        registro.info("La %s ya estaba descargada: se aplicará al cerrar", pendiente.Version)
        with _bloqueo:
            _pendiente = (gestor, pendiente)
        return Resultado(actual, pendiente.Version, pendiente=True, notas=_notas(pendiente))
    nueva = info.TargetFullRelease
    registro.info("Versión %s disponible: descargando (%s)", nueva.Version,
                  "delta" if getattr(info, "DeltasToTarget", None) else "completa")
    if al_descargar:
        al_descargar(nueva.Version)
    gestor.download_updates(info)
    registro.info("Descargada la %s (SHA-256 comprobado por Velopack)", nueva.Version)
    if origen.exigir_firma and not firma_valida(Path(nueva.FileName)):
        raise RuntimeError(f"la {nueva.Version} no tiene una firma válida: no se instala")
    with _bloqueo:
        _pendiente = (gestor, info)
    return Resultado(actual, nueva.Version, notas=_notas(nueva))


def _notas(asset) -> str:
    return str(getattr(asset, "NotesMarkdown", "") or "")


def hay_pendiente() -> bool:
    with _bloqueo:
        return _pendiente is not None


def _nombre(version) -> str:
    return str(getattr(getattr(version, "TargetFullRelease", version), "Version", "?"))


def version_pendiente() -> str | None:
    """La versión descargada que se aplicará al cerrar (para el registro), o None si no hay."""
    with _bloqueo:
        pendiente = _pendiente
    return None if pendiente is None else _nombre(pendiente[1])


def aplicar_al_salir() -> bool:
    """Lo último antes de terminar el proceso (con el servidor ya parado): si esta sesión dejó una
    versión descargada, lanza Update.exe para aplicarla en cuanto termine el proceso, sin reiniciar
    ni mostrar nada. Update.exe espera a este proceso: hay que salir enseguida después."""
    global _pendiente
    with _bloqueo:
        pendiente, _pendiente = _pendiente, None
    if pendiente is None:
        return False
    gestor, version = pendiente
    nombre = _nombre(version)
    try:
        gestor.wait_exit_then_apply_updates(version, silent=True, restart=False)
        registro.info("Al cerrar: Update.exe aplicará la %s en cuanto termine el programa", nombre)
        _apuntar_intento(nombre)
        return True
    except Exception as e:  # noqa: BLE001 — se volverá a intentar en la próxima sesión
        registro.warning("No se ha podido aplicar la actualización: %s: %s", type(e).__name__, str(e)[:300])
        return False


# Para saber en el arranque siguiente si se aplicó: un fichero en la carpeta de instalación (no en
# la de datos), que la desinstalación borra con todo lo demás.
def _fichero_intento() -> Path | None:
    return _raiz_instalacion() / "actualizacion-intentada.txt" if instalado() else None


def _apuntar_intento(version: str) -> None:
    f = _fichero_intento()
    if f is not None:
        try:
            f.write_text(version, encoding="utf-8")
        except OSError:
            pass


def revisar_intento_anterior(actual: str, fichero: Path | None = None) -> str | None:
    """Al arrancar: si la sesión anterior encargó aplicar una versión, deja en el registro si se
    aplicó o si sigue la anterior (Velopack la conserva si el cambio falla). Devuelve la intentada."""
    fichero = _fichero_intento() if fichero is None else fichero
    if fichero is None or not fichero.is_file():
        return None
    try:
        intentada = fichero.read_text(encoding="utf-8").strip()
        fichero.unlink()
    except OSError:
        return None
    if intentada == actual:
        registro.info("Actualización aplicada: ahora es la %s", actual)
    else:
        registro.warning("La actualización a la %s no se aplicó; sigue funcionando la %s "
                         "(se volverá a intentar)", intentada, actual)
    return intentada


# ---------------------------------------------------------------- el actualizador de una sesión


def _ahora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Actualizador:
    """Las actualizaciones de una sesión del programa: busca al poco de abrir y cada CADA segundos
    (con espera creciente tras un fallo), atiende «Buscar ahora» y da su estado a la página.
    Estados: «sin_comprobar», «buscando», «descargando», «al_dia», «lista» (descargada, se instala
    al cerrar) y «error». Sin origen (sin instalar o compilación sin origen) no hace nada."""

    def __init__(self, origen: Origen | None, automatico: Callable[[], bool] = lambda: True,
                 politica: Callable[[], str | None] = directiva, gestor_de: Callable | None = None,
                 espera_inicial: float = ESPERA_INICIAL, cada: float = CADA,
                 reintento_min: float = REINTENTO_MIN) -> None:
        self.origen = origen
        self._automatico, self._politica, self._gestor_de = automatico, politica, gestor_de
        self.espera_inicial, self.cada, self.reintento_min = espera_inicial, cada, reintento_min
        self._estado = "sin_comprobar"
        self._ultima: str | None = None
        self._error: str | None = None
        self._actual: str | None = None
        self._nueva: str | None = None
        self._notas = ""
        self.fallos = 0
        self._cerrojo = threading.Lock()
        self._despertar = threading.Event()
        self._parar = threading.Event()
        self._manual = False
        self._hilo: threading.Thread | None = None

    # --- lo que ve la página
    def gestionado(self) -> str | None:
        try:
            return self._politica()
        except Exception:  # noqa: BLE001
            return None

    def automatico(self) -> bool:
        try:
            return bool(self._automatico())
        except Exception:  # noqa: BLE001
            return True

    def estado(self) -> dict:
        with self._cerrojo:
            return {
                "disponible": self.origen is not None,
                # ¿Buscar sale a internet? Solo con el origen de GitHub; una carpeta no es red
                "red": self.origen is not None and self.origen.tipo == "github",
                "gestionado": self.gestionado(),          # «equipo» / «usuario» / None
                "automatico": self.automatico(),
                "estado": self._estado,
                "ultima_comprobacion": self._ultima,
                "version_nueva": self._nueva,
                "notas_nueva": self._notas,
                "error": self._error,
            }

    def _poner(self, **cambios) -> None:
        with self._cerrojo:
            for k, v in cambios.items():
                setattr(self, "_" + k, v)

    # --- buscar una vez
    def buscar(self, manual: bool = False) -> str:
        """Una búsqueda (y descarga si hay versión nueva). Devuelve el estado en que queda."""
        if self.origen is None:
            return "no_disponible"
        quien = self.gestionado()
        if quien:
            registro.info("Actualizaciones desactivadas por la organización (directiva del %s): no se busca", quien)
            return self._estado
        if not manual and not self.automatico():
            registro.info("Búsqueda automática desactivada en los ajustes: no se busca")
            return self._estado
        if self._estado == "lista":
            return "lista"   # ya hay una descargada: se instala al cerrar
        self._poner(estado="buscando", error=None)
        try:
            r = buscar_y_preparar(self.origen, self._gestor_de,
                                  al_descargar=lambda v: self._poner(estado="descargando", nueva=v))
        except Exception as e:  # noqa: BLE001 — sin conexión, origen que no existe…: solo el registro
            self.fallos += 1
            registro.warning("No se ha podido buscar actualizaciones (%s.º fallo seguido): %s: %s",
                             self.fallos, type(e).__name__, str(e)[:300])
            self._poner(estado="error", error=type(e).__name__, ultima=_ahora_iso(), nueva=None)
            return "error"
        self.fallos = 0
        estado = "lista" if r.nueva else "al_dia"
        self._poner(estado=estado, ultima=_ahora_iso(), actual=r.actual, nueva=r.nueva, notas=r.notas)
        return estado

    def siguiente_espera(self) -> float:
        if self.fallos:
            return min(self.cada, self.reintento_min * 2 ** (self.fallos - 1))
        return self.cada

    # --- en segundo plano
    def _bucle(self) -> None:
        espera = self.espera_inicial
        while not self._parar.is_set():
            self._despertar.wait(espera)
            if self._parar.is_set():
                break
            self._despertar.clear()
            with self._cerrojo:
                manual, self._manual = self._manual, False
            try:
                self.buscar(manual=manual)
            except Exception as e:  # noqa: BLE001 — el hilo no se muere por nada
                registro.warning("Fallo inesperado al buscar actualizaciones: %s", type(e).__name__)
            espera = self.siguiente_espera()

    def arrancar(self) -> threading.Thread | None:
        if self.origen is None or self._hilo is not None:
            return self._hilo
        self._hilo = threading.Thread(target=self._bucle, name="actualizaciones", daemon=True)
        self._hilo.start()
        return self._hilo

    def buscar_ahora(self) -> dict:
        """«Buscar ahora»: despierta al hilo (no espera a que termine). Respeta la directiva."""
        if self.origen is not None and not self.gestionado() and self._estado not in ("buscando", "descargando"):
            with self._cerrojo:
                self._manual = True
                if self._estado != "lista":
                    self._estado = "buscando"
            self.arrancar()
            self._despertar.set()
        return self.estado()

    def detener(self) -> None:
        self._parar.set()
        self._despertar.set()


def para_esta_sesion(automatico: Callable[[], bool] = lambda: True) -> Actualizador:
    """El actualizador del lanzador: con origen solo si está instalado y la compilación lo trae.
    Sin origen no carga velopack ni hace nada, pero sigue diciendo si lo gestiona la organización."""
    try:
        origen = origen_activo()
    except Exception as e:  # noqa: BLE001 — nunca impide usar el programa
        registro.warning("No se ha podido leer el origen de actualizaciones: %s", type(e).__name__)
        origen = None
    return Actualizador(origen, automatico)


# ---------------------------------------------------------------- arranque mientras se aplica una versión


def _rutas_de_procesos() -> list[tuple[int, str]]:
    """(pid, ruta del ejecutable) de los procesos de este usuario que se dejan consultar."""
    import ctypes
    from ctypes import wintypes

    psapi, k32 = ctypes.WinDLL("psapi"), ctypes.WinDLL("kernel32")
    k32.OpenProcess.restype = wintypes.HANDLE
    pids = (wintypes.DWORD * 4096)()
    devueltos = wintypes.DWORD()
    if not psapi.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(devueltos)):
        return []
    salida = []
    for pid in pids[: devueltos.value // ctypes.sizeof(wintypes.DWORD)]:
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            continue
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = wintypes.DWORD(len(buf))
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                salida.append((int(pid), buf.value))
        finally:
            k32.CloseHandle(h)
    return salida


def actualizando(exe: Path | None = None, congelado: bool | None = None,
                 procesos: Callable[[], list[tuple[int, str]]] | None = None) -> list[int]:
    """Pids del Update.exe de esta instalación que están en marcha (aplicando una versión, o
    parcheando una descarga). Vacío sin instalar."""
    if not instalado(exe, congelado):
        return []
    update = os.path.normcase(str((Path(sys.executable) if exe is None else exe).parent.parent / "Update.exe"))
    try:
        lista = (procesos or _rutas_de_procesos)()
    except Exception:  # noqa: BLE001
        return []
    return [pid for pid, ruta in lista if pid != os.getpid() and os.path.normcase(ruta) == update]


TEXTO_ACTUALIZANDO = "Actualizando el Anonimizador. Se abrirá solo en cuanto termine."
TEXTO_ABRIENDO_TRAS = "Ya está actualizado. Abriendo el Anonimizador…"
ESPERA_UPDATE = 600      # lo más que se espera a Update.exe antes de abrir igualmente
ESPERA_VENTANA = 60      # con aviso: lo más que sigue el aviso tras abrir el programa


def _ps(texto: str) -> str:
    return "'" + texto.replace("'", "''") + "'"


def orden_relanzar(pids: list[int], exe: Path, aviso: bool = True) -> str:
    """El PowerShell que espera a Update.exe y vuelve a abrir el programa. Con `aviso`, enseña en
    la esquina el mismo aviso pequeño que el programa (WinForms de Windows, sin botones) y lo
    quita cuando el programa nuevo avisa de que tiene la ventana abierta (evento con nombre de
    aviso.py) o al minuto. Si el aviso falla (p. ej. PowerShell restringido por la organización),
    se relanza igual."""
    from .aviso import EVENTO_VENTANA_ABIERTA, TITULO, tema_oscuro

    oscuro = "$true" if tema_oscuro() else "$false"
    lineas = [
        "$ErrorActionPreference = 'SilentlyContinue'",
        f"$ids = @({','.join(str(int(p)) for p in pids)})",
        f"$exe = {_ps(str(exe))}",
        "$f = $null; $t = $null",
    ]
    if aviso:
        lineas += [
            "try {",
            "  Add-Type -AssemblyName System.Windows.Forms, System.Drawing",
            "  $f = New-Object System.Windows.Forms.Form",
            "  $f.FormBorderStyle = 'FixedSingle'; $f.ControlBox = $false; $f.Text = ''",
            "  $f.ShowInTaskbar = $false; $f.TopMost = $true; $f.StartPosition = 'Manual'",
            "  $f.ClientSize = New-Object System.Drawing.Size(380, 92)",
            f"  if ({oscuro}) {{ $f.BackColor = [System.Drawing.Color]::FromArgb(43,43,43); "
            "$f.ForeColor = [System.Drawing.Color]::White } "
            "else { $f.BackColor = [System.Drawing.Color]::FromArgb(249,249,249); "
            "$f.ForeColor = [System.Drawing.Color]::FromArgb(26,26,26) }",
            "  $c = New-Object System.Windows.Forms.Label; $c.AutoSize = $true",
            f"  $c.Text = {_ps(TITULO)}",
            "  $c.Font = New-Object System.Drawing.Font('Segoe UI', 10.5, [System.Drawing.FontStyle]::Bold)",
            "  $c.Location = New-Object System.Drawing.Point(14, 12)",
            "  $t = New-Object System.Windows.Forms.Label; $t.AutoSize = $false",
            f"  $t.Text = {_ps(TEXTO_ACTUALIZANDO)}",
            "  $t.Font = New-Object System.Drawing.Font('Segoe UI', 10.5)",
            "  $t.Location = New-Object System.Drawing.Point(14, 38); $t.Size = New-Object System.Drawing.Size(352, 46)",
            "  $f.Controls.Add($c); $f.Controls.Add($t)",
            "  $a = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea",
            "  $f.Location = New-Object System.Drawing.Point(($a.Right - $f.Width - 16), ($a.Bottom - $f.Height - 16))",
            "  $f.Show(); [System.Windows.Forms.Application]::DoEvents()",
            "} catch { $f = $null }",
        ]
    lineas += [
        "function Esperar([scriptblock]$sigue, [int]$segundos) {",
        "  $fin = (Get-Date).AddSeconds($segundos)",
        "  while ((& $sigue) -and ((Get-Date) -lt $fin)) {",
        "    if ($f) { [System.Windows.Forms.Application]::DoEvents() }; Start-Sleep -Milliseconds 200 }",
        "}",
        f"Esperar {{ Get-Process -Id $ids -ErrorAction SilentlyContinue }} {ESPERA_UPDATE}",
        "$ev = $null",
        "if ($f) {",
        f"  $t.Text = {_ps(TEXTO_ABRIENDO_TRAS)}; [System.Windows.Forms.Application]::DoEvents()",
        f"  try {{ $ev = New-Object System.Threading.EventWaitHandle($false, 'ManualReset', {_ps(EVENTO_VENTANA_ABIERTA)}); "
        "$null = $ev.Reset() } catch { $ev = $null }",
        "}",
        "Start-Process -FilePath $exe -WorkingDirectory (Split-Path -Parent $exe)",
        f"if ($ev) {{ Esperar {{ -not $ev.WaitOne(0) }} {ESPERA_VENTANA} }}",
        "if ($f) { $f.Close() }",
    ]
    return "\n".join(lineas)


def relanzar_despues(pids: list[int], exe: Path | None = None, aviso: bool = True) -> subprocess.Popen:
    """Este arranque coincide con Update.exe aplicando una versión, que cerraría a la fuerza todo lo
    que corre desde la carpeta de instalación: se encarga a un proceso de fuera de esa carpeta
    (PowerShell de Windows, sin consola) que vuelva a abrir el programa cuando Update.exe termine,
    y este proceso termina sin abrir nada. Mientras, ese PowerShell enseña el aviso de la esquina.
    Arranca con la carpeta de Windows como carpeta de trabajo: si se quedara en la de instalación
    (la de quien lo lanza, que con el acceso directo es current\\), Update.exe no podría cambiarla."""
    import base64

    exe = Path(sys.executable) if exe is None else exe
    ps = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    codificada = base64.b64encode(orden_relanzar(pids, exe, aviso).encode("utf-16-le")).decode("ascii")
    proceso = subprocess.Popen(
        [str(ps), "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
         "-EncodedCommand", codificada],
        cwd=str(ps.parent) if ps.parent.is_dir() else None,
        # Consola oculta, no «DETACHED_PROCESS»: sin consola, powershell.exe sale al momento sin
        # ejecutar nada (comprobado), y así nunca se relanzaba el programa.
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    registro.warning("Arranque mientras Update.exe (pid %s) aplica una actualización: se volverá a abrir "
                     "cuando termine (PowerShell pid %s)", ",".join(map(str, pids)), proceso.pid)
    return proceso


# ---------------------------------------------------------------- comprobaciones sin ventana


def _origen_para_comprobar(escribir: Callable[[str], None]) -> Origen | None:
    if not instalado():
        escribir("Actualizaciones: el programa no está instalado con Setup.exe; no se busca nada.")
        return None
    origen = leer_origen()
    if origen is None:
        escribir("Actualizaciones: esta compilación no tiene origen de actualizaciones; no se busca nada.")
        return None
    quien = directiva()
    if quien:
        escribir(f"Actualizaciones: desactivadas por la organización (directiva del {quien}).")
        return None
    return origen


def comprobar(escribir: Callable[[str], None] = print) -> int:
    """--comprobar-actualizaciones: mira el origen, descarga si hay una nueva y, como lo último
    antes de terminar, encarga aplicarla; escribe el resultado. Sin servidor ni ventana.
    Devuelve el código de salida."""
    origen = _origen_para_comprobar(escribir)
    if origen is None:
        return 1
    try:
        r = buscar_y_preparar(origen)
    except Exception as e:  # noqa: BLE001
        escribir(f"Actualizaciones: no se ha podido buscar en {origen.tipo} {origen.ubicacion}: "
                 f"{type(e).__name__}: {e}")
        return 1
    escribir(f"Actualizaciones ({origen.tipo} {origen.ubicacion}): {r.texto()}")
    if r.notas:
        escribir("Novedades de la " + str(r.nueva) + ":\n" + r.notas)
    aplicar_al_salir()
    return 0


def simular_sesion(segundos: float, escribir: Callable[[str], None] = print) -> int:
    """Solo para probar (opción oculta --simular-sesion): lo mismo que una sesión con la ventana
    abierta, sin servidor ni ventana. El actualizador busca y descarga en segundo plano como al
    abrir el programa (la primera a los 2 s), el proceso sigue vivo `segundos` diciendo en qué
    estado está y al final aplica como al cerrar."""
    if _origen_para_comprobar(escribir) is None:
        return 1
    act = Actualizador(leer_origen(), espera_inicial=2)
    escribir(f"Sesión simulada (pid {os.getpid()}): {segundos:.0f} s")
    act.arrancar()
    inicio = time.monotonic()
    while time.monotonic() - inicio < segundos:
        time.sleep(min(15.0, segundos))
        e = act.estado()
        escribir(f"  {time.monotonic() - inicio:5.0f} s: sigo vivo; estado {e['estado']}"
                 f"{' (' + e['version_nueva'] + ')' if e['version_nueva'] else ''}")
    act.detener()
    escribir("Cierre: " + ("se aplica la actualización al terminar" if aplicar_al_salir() else "nada que aplicar"))
    return 0
