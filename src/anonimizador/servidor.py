"""Servidor local: la API del contrato (docs/contrato.md) y la página de web/.

Solo escucha en 127.0.0.1. Cada arranque tiene un token aleatorio que la página manda en
la cabecera X-Token; sin él, /api/* responde 403. Y solo atiende peticiones dirigidas a
127.0.0.1:<puerto> o localhost:<puerto> (cabecera Host): una web que se haga pasar por local
cambiando su DNS (DNS rebinding) recibe 403. Los documentos analizados y las respuestas
de la IA se guardan solo en memoria y caducan; lo que se anonimiza va al historial (cifrado).
"""

from __future__ import annotations

import logging
import re
import secrets
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.concurrency import run_in_threadpool

from . import acerca, coincidencia, tutorial, version
from .novedades import novedades
from .historial import CifradorNulo, FilaTabla, Historial
from .modulos import TODOS as TODOS_MODULOS, Modulo, activos as modulos_activos
from .nucleo import codigo as codigos

registro = logging.getLogger("anonimizador")

CSP = "default-src 'self'; connect-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'"
MAX_SUBIDA = 25 * 1024 * 1024  # 25 MB: un informe de Word con imágenes cabe de sobra
# La pide otro arranque del programa (lanzador), con el token: no cuenta como actividad de la página
RUTA_CIERRE = "/api/sesion/cerrar-para-actualizar"
MAX_SUBIDA_TABLAS = 64 * 1024 * 1024  # 64 MB: un CSV de cientos de miles de filas (servidor_tablas.py)
CADUCIDAD = 3 * 60 * 60  # segundos que se guardan en memoria documentos y respuestas
MAX_PENDIENTES = 50
FORMATOS = {".docx": "docx", ".txt": "txt", ".md": "md"}
TIPOS_MIME = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
}

MSG_ACCESO = "Acceso no permitido. Abre el programa desde su icono."
MSG_PREPARANDO = "El programa todavía se está preparando. Espera unos segundos y vuelve a probar."
MSG_FALLO_CARGA = "El programa no ha podido prepararse. Ciérralo y vuelve a abrirlo; si se repite, avisa a quien te lo instaló."
MSG_INESPERADO = "Algo ha fallado. Vuelve a intentarlo; si se repite, cierra el programa y ábrelo de nuevo."
MSG_DOC_CADUCADO = "Este documento ya no está cargado. Vuelve a abrir el informe."
MSG_RESP_CADUCADA = "Esa respuesta ya no está cargada. Vuelve a pegar la respuesta de la IA."
MSG_NO_INFORME = "Ese informe ya no está en el historial."
MSG_MARCAS = "No se han podido aplicar tus marcas sobre el informe. Vuelve a abrir el informe y repítelas."
MSG_SOLO_TUTORIAL = "Esto solo funciona dentro del tutorial."
MSG_TAPADO = "No se ha podido tapar ese texto. Quita la marca y vuelve a taparlo."
MSG_VERSION_ANTERIOR = ("Este informe se anonimizó con una versión anterior del programa y su Word tiene partes "
                        "(texto tachado o comentarios) que ahora también se tapan. Vuelve a abrir el Word original "
                        "y anonimízalo otra vez.")
TIPOS_TAPADO = ("PERSONA", "DIRECCION", "LOCALIDAD", "CENTRO", "OTRO")  # tipos que se pueden elegir al tapar a mano
MSG_PETICION = ("El programa no ha entendido lo que le ha llegado. Vuelve a intentarlo; si se repite, "
                "cierra el programa y ábrelo de nuevo.")


_GENERICOS = {"Not Found", "Method Not Allowed", "Bad Request", "Internal Server Error", "Unprocessable Entity",
              "Unprocessable Content", "Request Entity Too Large", "Content Too Large", "Forbidden", "Unauthorized"}


# ---------------------------------------------------------------- motor (núcleo + documentos)


@dataclass
class Motor:
    """Lo que el servidor usa de las piezas A (núcleo) y D (documentos)."""

    detectar: Callable
    construir_tabla: Callable
    anonimizar: Callable
    restaurar: Callable
    leer: Callable
    aplicar: Callable
    texto_a_docx: Callable
    Hallazgo: type
    Dato: type
    Reemplazo: type
    preparar: Callable[[], None] | None = None
    sustituto_extra: Callable | None = None  # tapado a mano con tipo; sin él, etiqueta de su tipo
    # restaurar sobre el Word de la respuesta (conserva formato, revisiones y comentarios);
    # sin él, el Word restaurado se rehace desde el texto con texto_a_docx
    restaurar_docx: Callable | None = None
    # estructura para la vista previa «como en Word» (documentos.leer_con_estructura y compañía);
    # sin ellas, las respuestas llevan "estructura": null y la página pinta el texto plano
    leer_estructura: Callable | None = None          # (nombre, contenido) -> (texto, estructura)
    estructura_texto: Callable | None = None         # (texto, "txt" | "md") -> estructura
    restaurar_docx_detalle: Callable | None = None   # como restaurar_docx, con texto, estructura y posiciones


def cargar_motor_real() -> Motor:
    """Importa las piezas reales. Lento (modelo de lenguaje): se llama en segundo plano."""
    import importlib

    from . import documentos, nucleo

    def coger(nombre: str, *submodulos: str):
        if hasattr(nucleo, nombre):
            return getattr(nucleo, nombre)
        for sub in submodulos:
            mod = importlib.import_module(f"{nucleo.__name__}.{sub}")
            if hasattr(mod, nombre):
                return getattr(mod, nombre)
        raise ImportError(f"nucleo.{nombre} no existe")

    detectar = coger("detectar", "detectar")
    preparar = None
    for nombre in ("cargar_motor", "preparar", "cargar_modelo"):
        try:
            preparar = coger(nombre, "detectar")
            break
        except ImportError:
            continue
    if preparar is None:
        def preparar() -> None:  # calienta el modelo con un texto inocuo
            detectar("Texto de prueba para preparar el programa.")

    return Motor(
        detectar=detectar,
        construir_tabla=coger("construir_tabla", "sustituir"),
        anonimizar=coger("anonimizar", "sustituir"),
        restaurar=coger("restaurar", "restaurar"),
        leer=documentos.leer,
        aplicar=documentos.aplicar,
        texto_a_docx=documentos.texto_a_docx,
        Hallazgo=coger("Hallazgo", "detectar"),
        Dato=coger("Dato", "detectar"),
        Reemplazo=coger("Reemplazo", "restaurar", "sustituir"),
        preparar=preparar,
        sustituto_extra=coger("sustituto_extra", "sustituir"),
        restaurar_docx=documentos.restaurar_docx,
        leer_estructura=documentos.leer_con_estructura,
        estructura_texto=documentos.estructura_de_texto,
        restaurar_docx_detalle=documentos.restaurar_docx_detalle,
    )


class Preparacion:
    """Carga del motor una sola vez, en segundo plano."""

    def __init__(self, cargar: Callable[[], Motor]) -> None:
        self.motor: Motor | None = None
        self.error: str | None = None
        self.listo = threading.Event()
        self._hilo = threading.Thread(target=self._cargar, args=(cargar,), name="preparar-motor", daemon=True)
        self._hilo.start()

    def _cargar(self, cargar: Callable[[], Motor]) -> None:
        try:
            motor = cargar()
            if motor.preparar:
                motor.preparar()
            self.motor = motor
        except Exception as e:  # noqa: BLE001
            self.error = MSG_FALLO_CARGA
            _registrar_excepcion("cargando el motor", e)
        finally:
            self.listo.set()

    def exigir(self) -> Motor:
        if self.motor is not None:
            return self.motor
        if self.error:
            raise HTTPException(500, self.error)
        raise HTTPException(503, MSG_PREPARANDO)


# ---------------------------------------------------------------- memoria temporal


class Caducable:
    """Diccionario en memoria con caducidad y tope de elementos."""

    def __init__(self, segundos: float = CADUCIDAD, maximo: int = MAX_PENDIENTES, reloj=time.monotonic) -> None:
        self._d: dict[str, tuple[float, Any]] = {}
        self._seg, self._max, self._reloj = segundos, maximo, reloj
        self._lock = threading.Lock()

    def _limpiar(self) -> None:
        ahora = self._reloj()
        for k in [k for k, (t, _) in self._d.items() if ahora - t > self._seg]:
            del self._d[k]
        while len(self._d) > self._max:
            del self._d[min(self._d, key=lambda k: self._d[k][0])]

    def poner(self, valor: Any) -> str:
        clave = secrets.token_hex(8)
        with self._lock:
            self._d[clave] = (self._reloj(), valor)
            self._limpiar()
        return clave

    def coger(self, clave: str) -> Any | None:
        with self._lock:
            self._limpiar()
            par = self._d.get(clave)
            return par[1] if par else None


@dataclass
class Sustituciones:
    """Lo que se pondrá en un modo y una variante («nuevas» o «previas»), calculado al analizar.

    La vista previa de la página pinta exactamente esto y /api/anonimizar lo aplica tal cual:
    así lo que se ve es lo que se guarda."""

    tabla: dict[str, str]                 # dato_id -> sustituto (forma completa, la de la tabla)
    formas: list[str]                     # paralela a DocPendiente.hallazgos: lo que va en cada aparición
    otro_desde: int                       # primera [OTRO_n] libre para lo tapado a mano
    otros_previos: dict[str, str]         # clave de texto tapado -> etiqueta que ya tenía en el informe previo
    codigo: str | None = None             # código que llevan las etiquetas ([K7Q-OTRO_1]); None con seudónimos


@dataclass
class DocPendiente:
    nombre: str
    formato: str
    contenido: bytes
    texto: str
    hallazgos: list
    datos: list
    nuevas: dict[str, Sustituciones]      # modo -> sustituciones nuevas
    previas: dict[str, Sustituciones] | None = None  # modo -> «usar las mismas» que el informe previo
    previo_id: str | None = None
    codigo: str | None = None             # código de informe con sustituciones nuevas
    codigo_previo: str | None = None      # el de «usar las mismas» (el del informe previo)
    # tapado a mano con tipo: clave de texto -> {tipo, valor, nuevas: {modo: sust}, previas: {modo: sust} | None}
    manuales: dict = field(default_factory=dict)


@dataclass
class RespPendiente:
    nombre: str | None
    texto: str
    contenido: bytes | None = None   # el Word de la respuesta, si llegó como .docx
    restaurado: str | None = None
    reemplazos: list | None = None   # los de la restauración guardada (sobre `texto`), para el Word
    docx_restaurado: bytes | None = None  # el Word de esa restauración, si ya se hizo al restaurar
    informe_id: str | None = None
    pedidas: int = 0      # restauraciones pedidas
    aplicada: int = 0     # número de la última que ha quedado guardada (la descarga usa esa)


@dataclass
class Espacio:
    """Dónde guarda una petición: el historial real o, en el tutorial, uno en memoria aparte."""

    historial: Historial
    documentos: Caducable
    respuestas: Caducable
    # códigos dados al analizar y aún sin guardar: código -> huella del texto (otro texto no lo recibe)
    reservados: dict[str, str] = field(default_factory=dict)


def espacio_tutorial() -> Espacio:
    """Caja de arena del tutorial: historial y ajustes en memoria, vacíos. Nada llega al disco."""
    return Espacio(Historial(":memory:", CifradorNulo()), Caducable(), Caducable())


def _huella(texto: str) -> str:
    import hashlib
    return hashlib.sha256(" ".join(texto.split()).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- utilidades


def carpeta_web() -> Path:
    """web/ en desarrollo o dentro del ejecutable de PyInstaller (sys._MEIPASS)."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        for candidata in (Path(base) / "anonimizador" / "web", Path(base) / "web"):
            if candidata.is_dir():
                return candidata
    return Path(__file__).resolve().parent / "web"


def _registrar_excepcion(donde: str, e: BaseException) -> None:
    """Al registro van el tipo y dónde falló, nunca el mensaje (podría llevar datos del informe)."""
    pila = "".join(traceback.format_list(traceback.extract_tb(e.__traceback__)))
    registro.error("Error %s: %s\n%s", donde, type(e).__name__, pila)


_HOST = re.compile(r"([a-z0-9.-]+)(?::(\d{1,5}))?")
_LOCALES = ("127.0.0.1", "localhost")


def host_admitido(cabecera: str, puerto: int | None, extra: tuple[str, ...] = ()) -> bool:
    """¿La cabecera Host es la del servidor local (127.0.0.1 o localhost con su puerto) o uno de
    los nombres de `extra` (cualquier puerto; «.dominio» admite sus subdominios)? Contra DNS
    rebinding. Sin puerto en la cabecera vale el 80, como en HTTP. `puerto` None: no se sabe en
    qué puerto escucha (no pasa con uvicorn) y no se compara."""
    m = _HOST.fullmatch(cabecera.strip().lower())
    if m is None:
        return False
    nombre, su_puerto = m.group(1), int(m.group(2) or 80)
    if nombre in _LOCALES:
        return puerto is None or su_puerto == puerto
    return any(nombre == e or (e.startswith(".") and nombre.endswith(e)) for e in (x.lower() for x in extra))


def _formato(nombre: str, inactivas: dict[str, Modulo] | None = None) -> str:
    """`inactivas`: extensión -> módulo que la abriría pero no va activo en esta edición."""
    nombre_l = nombre.lower().strip()
    for ext, modulo in (inactivas or {}).items():
        if nombre_l.endswith(ext):
            raise HTTPException(415, f"Esta versión del programa no abre archivos {ext} "
                                     f"({modulo.nombre.lower()}).")
    for ext, fmt in FORMATOS.items():
        if nombre_l.endswith(ext):
            return fmt
    if nombre_l.endswith(".csv"):
        raise HTTPException(415, "Los archivos .csv son tablas: se anonimizan de solo ida y todavía no se "
                                 "pueden restaurar.")
    if nombre_l.endswith(".doc"):
        raise HTTPException(415, "Este Word es del formato antiguo (.doc). Ábrelo en Word y guárdalo como .docx.")
    if nombre_l.endswith(".pdf"):
        raise HTTPException(415, "Los PDF no se pueden abrir. Abre el original en Word o copia y pega el texto.")
    raise HTTPException(415, "Solo se pueden abrir documentos de Word (.docx) o de texto (.txt, .md).")


def _descarga(contenido: bytes, nombre: str, formato: str) -> Response:
    ascii_ = nombre.encode("ascii", "replace").decode().replace('"', "").replace("?", "_")
    disp = f"attachment; filename=\"{ascii_}\"; filename*=UTF-8''{quote(nombre)}"
    return Response(contenido, media_type=TIPOS_MIME[formato], headers={"Content-Disposition": disp})


def _nombre_anonimizado(tronco: str, tabla: list[FilaTabla]) -> str:
    """El nombre del archivo también llega a la IA («Visita Laura Pérez.docx»): se le aplican las
    sustituciones de la tabla. Valores completos primero; en personas, también cada pieza
    («Pérez» → su apellido inventado o, con etiquetas, la etiqueta)."""
    def cambiar(texto: str, buscado: str, nuevo: str) -> str:
        if len(buscado.strip()) < 3:
            return texto
        patron = r"(?<!\w)" + r"\s+".join(re.escape(p) for p in buscado.split()) + r"(?!\w)"
        return re.sub(patron, lambda _: nuevo, texto, flags=re.IGNORECASE)

    def sin_tildes(s: str) -> str:
        import unicodedata
        return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))

    salida = tronco
    for f in sorted(tabla, key=lambda f: -len(f.valor)):
        for v in dict.fromkeys([f.valor, sin_tildes(f.valor)]):
            salida = cambiar(salida, v, f.sustituto)
    for f in tabla:
        if f.tipo != "PERSONA":
            continue
        reales, falsas = f.valor.split(), f.sustituto.split()
        pares = zip(reales, falsas) if len(reales) == len(falsas) else ((r, f.sustituto) for r in reales)
        for r, nuevo in pares:
            for v in dict.fromkeys([r, sin_tildes(r)]):
                salida = cambiar(salida, v, nuevo)
    salida = re.sub(r"(\[[\w-]+\])(?:\s+\1)+", r"\1", salida)  # «[K7Q-PERSONA_1] [K7Q-PERSONA_1]» -> una vez
    return re.sub(r'[\\/:*?"<>|]+', "-", salida).strip() or "Informe"


def _tronco(nombre: str) -> str:
    p = Path(nombre)
    return p.stem if p.suffix.lower() in FORMATOS else nombre


async def _entrada(request: Request) -> tuple[str | None, bytes | None, dict]:
    """Lee multipart (`archivo`) o JSON. Devuelve (nombre, contenido, json)."""
    tipo = request.headers.get("content-type", "")
    if tipo.startswith("multipart/form-data"):
        try:
            form = await request.form(max_files=1, max_fields=10)
        except Exception:  # noqa: BLE001
            raise HTTPException(400, "No se ha podido recibir el archivo. Vuelve a intentarlo.") from None
        archivo = form.get("archivo")
        if archivo is None or isinstance(archivo, str):
            raise HTTPException(400, "No ha llegado ningún archivo.")
        contenido = await archivo.read()
        if len(contenido) > MAX_SUBIDA:
            raise HTTPException(413, _msg_grande())
        if not contenido:
            raise HTTPException(400, "El archivo está vacío.")
        return archivo.filename or "documento", contenido, {}
    try:
        cuerpo = await request.json()
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "No ha llegado ningún texto ni archivo.") from None
    if not isinstance(cuerpo, dict):
        raise HTTPException(400, "No ha llegado ningún texto ni archivo.")
    return None, None, cuerpo


def _msg_grande() -> str:
    return f"El archivo es demasiado grande (máximo {MAX_SUBIDA // (1024 * 1024)} MB)."


def _msg_grande_tabla() -> str:
    return f"La tabla es demasiado grande (máximo {MAX_SUBIDA_TABLAS // (1024 * 1024)} MB)."


def _reemplazos(motor: Motor, lista: list[dict]) -> list:
    return [motor.Reemplazo(inicio=r["inicio"], fin=r["fin"], nuevo=r["nuevo"], dato_id=r["dato_id"]) for r in lista]


def _rechazado(e: Exception) -> HTTPException | None:
    """El documento se ha rechazado antes de abrirlo (p. ej., bomba zip): su mensaje es para la usuaria."""
    from .documentos import DocumentoNoAdmitido

    return HTTPException(413, str(e)) if isinstance(e, DocumentoNoAdmitido) else None


def _leer(motor: Motor, nombre: str, contenido: bytes) -> str:
    try:
        return motor.leer(nombre, contenido)
    except Exception as e:  # noqa: BLE001
        if (rechazo := _rechazado(e)) is not None:
            raise rechazo from None
        _registrar_excepcion("leyendo un documento", e)
        raise HTTPException(422, "No se ha podido leer el documento. Comprueba que se abre bien en Word "
                                 "o copia y pega el texto.") from None


def _leer_y_estructura(motor: Motor, nombre: str, contenido: bytes) -> tuple[str, dict | None]:
    """(texto, estructura para la vista previa). Si la estructura falla, el texto sigue sirviendo
    (la página pinta el texto plano): solo se registra."""
    if motor.leer_estructura is not None:
        try:
            return motor.leer_estructura(nombre, contenido)
        except Exception as e:  # noqa: BLE001
            if (rechazo := _rechazado(e)) is not None:
                raise rechazo from None
            _registrar_excepcion("leyendo la estructura de un documento", e)
    return _leer(motor, nombre, contenido), None


def _estructura_texto(motor: Motor, texto: str, formato: str = "md") -> dict | None:
    if motor.estructura_texto is None:
        return None
    try:
        return motor.estructura_texto(texto, formato)
    except Exception as e:  # noqa: BLE001
        _registrar_excepcion("leyendo la estructura de un texto", e)
        return None


def _rangos(lista: Any, longitud: int) -> list[tuple[int, int]]:
    if lista is None:
        return []
    if not isinstance(lista, list):
        raise HTTPException(422, MSG_MARCAS)
    salida = []
    for r in lista:
        try:
            i, f = int(r["inicio"]), int(r["fin"])
        except (KeyError, TypeError, ValueError):
            raise HTTPException(422, MSG_MARCAS) from None
        if not 0 <= i < f <= longitud:
            raise HTTPException(422, "Alguna marca queda fuera del texto. Vuelve a abrir el informe.")
        salida.append((i, f))
    return salida


def _solapa(a: int, b: int, rangos: list[tuple[int, int]]) -> bool:
    return any(a < f and i < b for i, f in rangos)


def _formas(motor: Motor, texto: str, hallazgos: list, tabla: dict) -> list[str]:
    """Qué pone el núcleo en cada aparición (forma corta «Carmen», mayúsculas…), paralela a `hallazgos`.

    `anonimizar` decide la forma por el texto del hallazgo y el conjunto de hallazgos del dato, no
    por lo que lo rodea: se le pasan todos los fragmentos unidos por un separador y se trocea el
    resultado. Se calcula una vez con TODOS los hallazgos, para que quitar una aparición no cambie
    la forma de las demás."""
    if not hallazgos:
        return []
    sep = "\x00"
    sinteticos, p = [], 0
    for h in hallazgos:
        frag = texto[h.inicio:h.fin]
        sinteticos.append(motor.Hallazgo(inicio=p, fin=p + len(frag), texto=frag, tipo=h.tipo, dato_id=h.dato_id))
        p += len(frag) + len(sep)
    nuevos = motor.anonimizar(sep.join(texto[h.inicio:h.fin] for h in hallazgos), sinteticos, tabla).split(sep)
    if len(nuevos) != len(hallazgos):
        raise RuntimeError("anonimizar no ha respetado los fragmentos")
    return nuevos


RE_OTRO = re.compile(r"^\[(?:[A-Z2-9]{3}-)?OTRO_(\d+)\]$")


def clave_tapado(texto: str) -> str:
    """Lo tapado a mano con el mismo texto (sin contar espacios ni mayúsculas) es un mismo dato.
    La página usa la misma regla: `t.trim().split(/\\s+/).join(' ').toLowerCase()`."""
    return " ".join(texto.split()).lower()


def _sustituciones(motor: Motor, texto: str, hallazgos: list, tabla: dict[str, str],
                   previa: dict[str, str] | None = None, codigo: str | None = None) -> Sustituciones:
    """`codigo`: el que llevan las etiquetas en este modo (None con seudónimos)."""
    usadas = [int(m.group(1)) for v in [*tabla.values(), *(previa or {}).values()] if (m := RE_OTRO.match(v or ""))]
    otros = {clave_tapado(v): codigos.etiqueta("OTRO", RE_OTRO.match(s).group(1), codigo)
             for v, s in (previa or {}).items() if RE_OTRO.match(s or "")}
    return Sustituciones(tabla=tabla, formas=_formas(motor, texto, hallazgos, tabla),
                         otro_desde=max(usadas, default=0) + 1, otros_previos=otros, codigo=codigo)


def etiquetas_tapado(grupos: list[str], sust: Sustituciones) -> dict[str, str]:
    """Etiqueta de cada texto tapado a mano como «Otro» (claves en orden de primera aparición en
    el texto): la que ya tenía en el informe previo o la siguiente [K7Q-OTRO_n] libre."""
    salida, n = {}, sust.otro_desde
    for clave in grupos:
        if clave in sust.otros_previos:
            salida[clave] = sust.otros_previos[clave]
        else:
            salida[clave] = codigos.etiqueta("OTRO", n, sust.codigo)
            n += 1
    return salida


# ---------------------------------------------------------------- aplicación


def crear_app(historial: Historial, token: str | None = None,
              cargar_motor: Callable[[], Motor] = cargar_motor_real,
              web: Path | None = None, exigir_token: bool = True, descargas: str | None = None,
              modulos: list[Modulo] | None = None, actualizaciones: Any = None,
              rutas: dict[str, Path] | None = None, hosts_extra: tuple[str, ...] = (),
              cierre: Callable[[], dict] | None = None) -> FastAPI:
    """`exigir_token=False` solo para el modo preview (lanzador --preview): sirve a otros aparatos
    de una red privada, que ya hace de puerta. El programa normal siempre lo exige.
    `hosts_extra`: solo para el modo preview. Nombres de host que se admiten en la cabecera Host
    (con cualquier puerto) además de 127.0.0.1 y localhost con el puerto del servidor; uno que
    empiece por «.» admite sus subdominios. El programa normal no admite ninguno.
    `descargas`: nombre de la carpeta donde Edge guarda las descargas, si el lanzador la ha fijado
    («Descargas»); la página lo dice al descargar. None: navegador por defecto, texto genérico.
    `modulos`: los activos (modulos.py); None: los de la edición. Los archivos de un módulo
    inactivo se rechazan con 415.
    `actualizaciones`: el actualizador del lanzador (actualizaciones.Actualizador: estado() y
    buscar_ahora()); este módulo no lo importa ni hace nada de red. None: sin actualizaciones
    (preview, pruebas).
    `cierre`: del lanzador (lanzador.Sesion.pedir_cierre). Otro arranque del programa lo llama con
    el token de esta sesión para pedirle que se cierre y aplique la actualización descargada si ya
    no tiene ventana; devuelve {"cierra": bool, …}. None: nunca se cierra así.
    `rutas`: el manual, Ejemplos y las licencias que se pueden abrir desde Ajustes (acerca.rutas_fijas);
    None: las del paquete o, en desarrollo, las del repositorio."""
    token = token or secrets.token_urlsafe(32)
    modulos = modulos_activos() if modulos is None else list(modulos)
    inactivas = {ext: m for m in TODOS_MODULOS if m not in modulos for ext in m.extensiones}
    app = FastAPI(title="Anonimizador", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.token = token
    app.state.modulos = modulos
    app.state.historial = historial
    prep = Preparacion(cargar_motor)
    app.state.preparacion = prep
    version_programa = version()  # la página la enseña en pequeño («versión X.Y.Z»)
    real = Espacio(historial, Caducable(), Caducable())
    bloqueo_resp = threading.Lock()
    bloqueo_cod = threading.Lock()
    app.state.documentos, app.state.respuestas = real.documentos, real.respuestas
    # Modo tutorial: las peticiones con la cabecera «X-Tutorial: 1» usan otro espacio, en memoria
    app.state.tutorial = None
    bloqueo_tut = threading.Lock()

    def espacio(request: Request) -> Espacio:
        if request.headers.get("x-tutorial") != "1":
            return real
        with bloqueo_tut:
            if app.state.tutorial is None:
                app.state.tutorial = espacio_tutorial()
            return app.state.tutorial

    try:
        historial.purgar()
    except Exception as e:  # noqa: BLE001
        _registrar_excepcion("purgando el historial", e)

    # --- seguridad y cabeceras
    @app.middleware("http")
    async def seguridad(request: Request, call_next):
        ruta = request.url.path
        es_api = ruta.startswith("/api/") or ruta == "/api"
        servidor = request.scope.get("server") or (None, None)
        if not host_admitido(request.headers.get("host", ""), servidor[1], hosts_extra):
            return _cabeceras(JSONResponse({"detail": MSG_ACCESO}, status_code=403), es_api)
        if es_api:
            recibido = request.headers.get("x-token", "")
            if exigir_token and not secrets.compare_digest(recibido.encode(), token.encode()):
                resp: Response = JSONResponse({"detail": MSG_ACCESO}, status_code=403)
                return _cabeceras(resp, es_api)
            largo = request.headers.get("content-length")
            tope, msg = ((MAX_SUBIDA_TABLAS, _msg_grande_tabla) if ruta.startswith("/api/tablas/")
                         else (MAX_SUBIDA, _msg_grande))
            if largo and largo.isdigit() and int(largo) > tope + 64 * 1024:
                return _cabeceras(JSONResponse({"detail": msg()}, status_code=413), es_api)
        try:
            resp = await call_next(request)
        except Exception as e:  # noqa: BLE001
            _registrar_excepcion(f"en {request.method} {request.scope.get('route').path if request.scope.get('route') else '?'}", e)
            resp = JSONResponse({"detail": MSG_INESPERADO}, status_code=500)
        return _cabeceras(resp, es_api)

    def _cabeceras(resp: Response, es_api: bool) -> Response:
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Frame-Options"] = "DENY"
        if es_api:
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.exception_handler(RequestValidationError)
    async def _validacion(request: Request, exc: RequestValidationError):
        return JSONResponse({"detail": MSG_PETICION}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        # Los mensajes propios ya están en español; los genéricos de Starlette («Not Found»…) no.
        detalle = exc.detail if isinstance(exc.detail, str) and exc.detail not in _GENERICOS else None
        if detalle is None:
            detalle = {404: "Esa página u operación no existe.", 405: "Esa operación no existe."}.get(
                exc.status_code, MSG_INESPERADO if exc.status_code >= 500 else MSG_PETICION)
        return JSONResponse({"detail": detalle}, status_code=exc.status_code, headers=exc.headers)

    # --- estado
    @app.get("/api/estado")
    def estado():
        return {"listo": prep.motor is not None, "error": prep.error, "descargas": descargas,
                "modulos": [m.a_dict() for m in modulos], "version": version_programa}

    # --- actualizaciones (Ajustes › Actualizaciones: estado, «Buscar ahora», novedades)
    def _estado_actualizaciones() -> dict:
        if actualizaciones is not None:
            e = dict(actualizaciones.estado())
        else:
            e = {"disponible": False, "red": False, "gestionado": None, "estado": "no_disponible",
                 "ultima_comprobacion": None, "version_nueva": None, "notas_nueva": "", "error": None,
                 "automatico": historial.ajustes()["buscar_actualizaciones"]}
        e["version_actual"] = version_programa
        e["novedades"] = novedades(version_programa)
        # El aviso de la primera vez, solo si de verdad va a salir a internet: instalado, con origen de
        # GitHub, sin la directiva de la organización, con la búsqueda automática puesta y sin haberlo
        # quitado ya con «Entendido». Siempre con el historial real (no el del tutorial).
        e["aviso_red"] = bool(e.get("disponible") and e.get("red") and not e.get("gestionado")
                              and e.get("automatico") and not historial.ajustes()["aviso_red_visto"])
        return e

    @app.get("/api/actualizaciones")
    def ver_actualizaciones():
        return _estado_actualizaciones()

    @app.post("/api/actualizaciones/buscar")
    def buscar_actualizaciones():
        if actualizaciones is not None:
            actualizaciones.buscar_ahora()
        return _estado_actualizaciones()

    @app.post("/api/actualizaciones/aviso-visto")
    def aviso_red_visto():
        """«Entendido» en el aviso de la primera vez: no vuelve a salir (se guarda en los ajustes)."""
        historial.guardar_ajustes({"aviso_red_visto": True})
        return _estado_actualizaciones()

    # --- otro arranque pide cerrar esta sesión para aplicar la actualización descargada (lanzador)
    @app.post(RUTA_CIERRE)
    def cerrar_para_actualizar():
        if cierre is None:
            return {"cierra": False, "motivo": "no_disponible"}
        return cierre()

    # --- Ajustes › Ayuda y Acerca de: abrir solo rutas fijas (nunca una que venga de la petición)
    fijas = dict(acerca.rutas_fijas() if rutas is None else rutas)
    compilado = acerca.fecha_compilacion()

    def _destino(que: str) -> str | None:
        """Lo que se abre para cada clave, o None si no existe."""
        if que in fijas:
            return str(fijas[que]) if fijas[que].exists() else None
        if que == "datos":
            carpeta = historial.ruta.parent
            return str(carpeta) if carpeta.is_dir() else None
        if que == "codigo":
            return acerca.REPOSITORIO
        if que == "problema":
            return acerca.url_problema(version_programa, compilado)
        return None

    @app.get("/api/acerca")
    def ver_acerca():
        return {"version": version_programa, "compilado": compilado, "licencia": acerca.LICENCIA,
                "texto_version": acerca.texto_version(version_programa, compilado),
                "carpeta_datos": str(historial.ruta.parent),
                "disponibles": {q: _destino(q) is not None for q in acerca.DESTINOS}}

    @app.post("/api/abrir/{que}")
    def abrir(que: str):
        if que not in acerca.DESTINOS:
            raise HTTPException(404, "Esa operación no existe.")
        if not exigir_token:
            raise HTTPException(409, "En el modo de prueba no se abre nada en el PC.")
        destino = _destino(que)
        if destino is None:
            raise HTTPException(404, "No se encuentra: puede que se haya borrado de la carpeta del programa.")
        try:
            acerca.abrir_en_windows(destino)
        except OSError as e:
            _registrar_excepcion(f"abriendo {que}", e)
            raise HTTPException(500, "Windows no ha podido abrirlo. Vuelve a intentarlo.") from None
        return {"ok": True}

    # --- analizar
    @app.post("/api/analizar")
    async def analizar(request: Request):
        motor = prep.exigir()
        esp = espacio(request)
        nombre, contenido, cuerpo = await _entrada(request)
        if contenido is None:
            texto = cuerpo.get("texto")
            if not isinstance(texto, str) or not texto.strip():
                raise HTTPException(400, "No hay texto que analizar.")
            if len(texto.encode("utf-8")) > MAX_SUBIDA:
                raise HTTPException(413, _msg_grande())
            nombre = str(cuerpo.get("nombre") or "Texto pegado.txt").strip()
            if not any(nombre.lower().endswith(e) for e in FORMATOS):
                nombre += ".txt"
            contenido = texto.encode("utf-8")
        return await run_in_threadpool(_analizar, esp, motor, nombre, contenido)

    def _analizar(esp: Espacio, motor: Motor, nombre: str, contenido: bytes) -> dict:
        historial = esp.historial
        formato = _formato(nombre, inactivas)
        texto, estructura = _leer_y_estructura(motor, nombre, contenido)
        siempre = historial.ajustes()["siempre_tapar"]
        hallazgos, datos = motor.detectar(texto, siempre)
        hallazgos = sorted(hallazgos, key=lambda h: (h.inicio, -h.fin))
        ocupados = historial.sustitutos_ocupados()
        # Código de informe: único frente al historial y a lo analizado sin guardar de otro texto
        huella = _huella(texto)
        with bloqueo_cod:
            usados = historial.codigos() | {c for c, h in esp.reservados.items() if h != huella}
            codigo = codigos.generar(texto, usados)
            esp.reservados[codigo] = huella
        nuevas = {
            "etiquetas": _sustituciones(motor, texto, hallazgos,
                                        motor.construir_tabla(datos, "etiquetas", set(), None, codigo_informe=codigo),
                                        codigo=codigo),
            "seudonimos": _sustituciones(motor, texto, hallazgos,
                                         motor.construir_tabla(datos, "seudonimos", ocupados, None)),
        }
        # «Usar las mismas»: se calcula ya, para que la vista previa enseñe lo que se guardará
        previo = historial.buscar_previo(nombre, texto)
        previas, inf_previo = None, historial.obtener(previo["informe_id"]) if previo else None
        codigo_previo = None
        if inf_previo is not None:
            # el código del informe previo, si sus etiquetas lo llevan (así la IA ve las mismas); si no
            # (nombres inventados, o de antes de los códigos), uno nuevo, distinto del de «empezar de nuevo»
            codigo_previo = codigos.codigo_de(f.sustituto for f in inf_previo.tabla)
            if not codigo_previo:
                with bloqueo_cod:
                    codigo_previo = codigos.generar(texto, usados | {codigo})
                    esp.reservados[codigo_previo] = huella
            mapa = {f.valor: f.sustituto for f in inf_previo.tabla}
            libres = ocupados - set(mapa.values())
            previas = {}
            for m in ("etiquetas", "seudonimos"):
                extra = {"codigo_informe": codigo_previo} if m == "etiquetas" else {}
                tabla_m = motor.construir_tabla(datos, m, libres if m == "seudonimos" else set(), mapa, **extra)
                previas[m] = _sustituciones(motor, texto, hallazgos, tabla_m, mapa,
                                            codigo_previo if m == "etiquetas" else None)
        else:
            previo = None
        doc = DocPendiente(nombre, formato, contenido, texto, list(hallazgos), list(datos), nuevas, previas,
                           previo["informe_id"] if previo else None, codigo, codigo_previo)
        doc_id = esp.documentos.poner(doc)

        def por_modo(var: dict[str, Sustituciones], f) -> dict:
            return {m: f(var[m]) for m in ("etiquetas", "seudonimos")}

        def tapado(var: dict[str, Sustituciones]) -> dict:
            return por_modo(var, lambda s: {"desde": s.otro_desde, "previos": s.otros_previos,
                                            "prefijo": f"{s.codigo}-" if s.codigo else ""})

        salida_h = []
        for i, h in enumerate(hallazgos):
            item = {"inicio": h.inicio, "fin": h.fin, "tipo": h.tipo, "dato_id": h.dato_id,
                    "sustitutos": por_modo(nuevas, lambda s: s.formas[i])}
            if previas:
                item["sustitutos_previo"] = por_modo(previas, lambda s: s.formas[i])
            salida_h.append(item)
        salida_d = []
        for d in datos:
            item = {"id": d.id, "tipo": d.tipo, "valor": d.valor, "variantes": list(d.variantes),
                    "apariciones": d.apariciones, "sustitutos": por_modo(nuevas, lambda s: s.tabla.get(d.id))}
            if previas:
                item["sustitutos_previo"] = por_modo(previas, lambda s: s.tabla.get(d.id))
            salida_d.append(item)
        return {
            "documento_id": doc_id, "nombre": nombre, "formato": formato, "texto": texto, "codigo": codigo,
            "hallazgos": salida_h, "datos": salida_d, "tapado_a_mano": tapado(nuevas), "estructura": estructura,
            "previo": ({**previo, "modo": inf_previo.modo, "codigo": codigo_previo, "tapado_a_mano": tapado(previas)}
                       if previas else None),
        }

    # --- tapar a mano con tipo (persona, dirección…): qué sustituto lleva, sin tocar los demás
    @app.post("/api/tapado")
    def tapado_con_tipo(cuerpo: dict, request: Request):
        motor = prep.exigir()
        esp = espacio(request)
        doc: DocPendiente | None = esp.documentos.coger(str(cuerpo.get("documento_id", "")))
        if doc is None:
            raise HTTPException(404, MSG_DOC_CADUCADO)
        texto, tipo = cuerpo.get("texto"), cuerpo.get("tipo")
        if not isinstance(texto, str) or not texto.strip() or tipo not in TIPOS_TAPADO or tipo == "OTRO":
            raise HTTPException(422, MSG_TAPADO)
        valor, clave = " ".join(texto.split()), clave_tapado(texto)
        ocupados = esp.historial.sustitutos_ocupados()
        otros = {k: v for k, v in doc.manuales.items() if k != clave}

        def calcular(var: dict[str, Sustituciones], cual: str) -> dict[str, str]:
            salida = {}
            for m in ("etiquetas", "seudonimos"):
                extras = [(v["valor"], v["tipo"], v[cual][m]) for v in otros.values() if v.get(cual)]
                if motor.sustituto_extra is not None:
                    salida[m] = motor.sustituto_extra(
                        doc.datos, var[m].tabla, valor, tipo, m,
                        ocupados if m == "seudonimos" else set(), var[m].codigo, extras)
                else:  # sin el núcleo real: la siguiente etiqueta de su tipo
                    n = sum(1 for x in [*var[m].tabla.values(), *(e[2] for e in extras)] if f"{tipo}_" in x) + 1
                    salida[m] = codigos.etiqueta(tipo, n, var[m].codigo)
            return salida

        reg = {"tipo": tipo, "valor": valor, "nuevas": calcular(doc.nuevas, "nuevas"),
               "previas": calcular(doc.previas, "previas") if doc.previas else None}
        doc.manuales[clave] = reg
        return {"tipo": tipo, "sustitutos": reg["nuevas"],
                **({"sustitutos_previo": reg["previas"]} if reg["previas"] else {})}

    # --- anonimizar
    @app.post("/api/anonimizar")
    def anonimizar(cuerpo: dict, request: Request):
        motor = prep.exigir()
        esp = espacio(request)
        historial = esp.historial
        doc: DocPendiente | None = esp.documentos.coger(str(cuerpo.get("documento_id", "")))
        if doc is None:
            raise HTTPException(404, MSG_DOC_CADUCADO)
        modo = cuerpo.get("modo")
        if modo not in ("etiquetas", "seudonimos"):
            raise HTTPException(422, "Elige cómo sustituir: etiquetas o nombres inventados.")
        excluidos = cuerpo.get("excluidos") or []
        if not isinstance(excluidos, list):
            raise HTTPException(422, MSG_MARCAS)
        excluidos = {str(x) for x in excluidos}
        tapar = _rangos(cuerpo.get("tapar"), len(doc.texto))
        quitar = _rangos(cuerpo.get("quitar"), len(doc.texto))
        tipos_tapar: dict[tuple[int, int], str] = {}
        for r in cuerpo.get("tapar") or []:
            if isinstance(r, dict) and r.get("tipo"):
                tipos_tapar[(int(r["inicio"]), int(r["fin"]))] = str(r["tipo"])
        usar_previo = cuerpo.get("usar_previo")
        if usar_previo:
            if str(usar_previo) != doc.previo_id or doc.previas is None:
                raise HTTPException(409, "El informe anterior ya no está disponible. Vuelve a abrir el informe "
                                         "y elige «Empezar de nuevo».")
            sust, variante, codigo_inf = doc.previas[modo], "previas", doc.codigo_previo
        else:
            sust, variante, codigo_inf = doc.nuevas[modo], "nuevas", doc.codigo

        # apariciones detectadas que se quedan, con la forma que se vio en la vista previa
        candidatos = [(h.inicio, h.fin, h.dato_id, sust.formas[i]) for i, h in enumerate(doc.hallazgos)
                      if h.dato_id not in excluidos and h.dato_id in sust.tabla
                      and not _solapa(h.inicio, h.fin, quitar) and not _solapa(h.inicio, h.fin, tapar)]
        # tapado a mano: un dato por texto distinto. Los «Otro», numerados por orden de primera
        # aparición; los de un tipo (persona…), con el sustituto que se dio al taparlos (/api/tapado)
        tapados = sorted(set(tapar))
        con_tipo: dict[str, str] = {}
        for i, f in tapados:
            tipo = tipos_tapar.get((i, f), "OTRO")
            if tipo == "OTRO":
                continue
            reg = doc.manuales.get(clave_tapado(doc.texto[i:f]))
            if tipo not in TIPOS_TAPADO or not reg or reg["tipo"] != tipo or not reg.get(variante):
                raise HTTPException(409, MSG_TAPADO)
            con_tipo[clave_tapado(doc.texto[i:f])] = tipo
        grupos = list(dict.fromkeys(c for c in (clave_tapado(doc.texto[i:f]) for i, f in tapados) if c not in con_tipo))
        etiquetas = etiquetas_tapado(grupos, sust)
        for c in con_tipo:
            etiquetas[c] = doc.manuales[c][variante][modo]
        manuales: dict[str, FilaTabla] = {}
        for i, f in tapados:
            clave = clave_tapado(doc.texto[i:f])
            if clave not in manuales:
                manuales[clave] = FilaTabla(f"manual_{len(manuales) + 1}", con_tipo.get(clave, "OTRO"),
                                            doc.texto[i:f], etiquetas[clave])
            candidatos.append((i, f, manuales[clave].dato_id, etiquetas[clave]))

        reemplazos, pos = [], 0
        for i, f, dato_id, nuevo in sorted(candidatos, key=lambda c: (c[0], -c[1])):
            if i < pos:
                continue  # solapado con uno anterior: gana el primero, como en la vista previa
            reemplazos.append({"inicio": i, "fin": f, "dato_id": dato_id, "nuevo": nuevo})
            pos = f
        partes, pos = [], 0
        for r in reemplazos:
            partes += [doc.texto[pos:r["inicio"]], r["nuevo"]]
            pos = r["fin"]
        texto_anon = "".join(partes) + doc.texto[pos:]

        usados = {r["dato_id"] for r in reemplazos}
        filas = [FilaTabla(d.id, d.tipo, d.valor, sust.tabla[d.id]) for d in doc.datos if d.id in usados]
        filas += [f for f in manuales.values() if f.dato_id in usados]
        informe = historial.guardar(nombre=doc.nombre, formato=doc.formato, modo=modo, original=doc.contenido,
                                    texto_original=doc.texto, texto_anonimizado=texto_anon, tabla=filas,
                                    reemplazos=reemplazos, codigo=codigo_inf)
        if historial.ajustes()["recordar_modo"]:
            historial.guardar_ajustes({"modo_defecto": modo})
        return {"informe_id": informe.informe_id, "texto_anonimizado": texto_anon, "codigo": codigo_inf,
                "tabla": [{"dato_id": f.dato_id, "tipo": f.tipo, "valor": f.valor, "sustituto": f.sustituto}
                          for f in filas],
                "estructura": _estructura_anonimizado(motor, doc, reemplazos, texto_anon)}

    def _estructura_anonimizado(motor: Motor, doc: DocPendiente, reemplazos: list[dict], texto_anon: str):
        """La del documento que dará la descarga (mismos bytes: aplicar sobre el original), solo si su
        texto es el anonimizado guardado (si no, sus posiciones no casarían con lo que se enseña)."""
        if motor.leer_estructura is None:
            return None
        try:
            contenido = motor.aplicar(doc.nombre, doc.contenido, _reemplazos(motor, reemplazos))
            texto, estructura = motor.leer_estructura(doc.nombre, contenido)
        except Exception as e:  # noqa: BLE001
            _registrar_excepcion("leyendo la estructura del documento anonimizado", e)
            return None
        return estructura if texto == texto_anon else None

    @app.get("/api/informes/{informe_id}/anonimizado")
    def descargar_anonimizado(informe_id: str, request: Request):
        motor = prep.exigir()
        historial = espacio(request).historial
        inf = historial.obtener(informe_id)
        original = historial.original(informe_id)
        if inf is None or original is None:
            raise HTTPException(404, MSG_NO_INFORME)
        try:
            contenido = motor.aplicar(inf.nombre, original, _reemplazos(motor, inf.reemplazos))
        except Exception as e:  # noqa: BLE001
            _registrar_excepcion("rehaciendo el documento anonimizado", e)
            if inf.formato == "docx":
                raise HTTPException(500, "No se ha podido preparar el Word anonimizado. "
                                         "Copia el texto anonimizado desde la pantalla.") from None
            contenido = inf.texto_anonimizado.encode("utf-8")
        if inf.formato == "docx":
            # el Word tiene que decir lo mismo que se guardó (lo que vio la usuaria). Si no, se leyó con
            # otra versión del programa: p. ej., uno anonimizado antes de que se taparan también el texto
            # tachado y los comentarios, que ahora se conservan. No se entrega sin tapar.
            try:
                igual = motor.leer(inf.nombre, contenido) == inf.texto_anonimizado
            except Exception as e:  # noqa: BLE001
                _registrar_excepcion("comprobando el Word anonimizado", e)
                igual = False
            if not igual:
                raise HTTPException(409, MSG_VERSION_ANTERIOR)
        nombre = _nombre_anonimizado(_tronco(inf.nombre), inf.tabla)
        return _descarga(contenido, f"{nombre} (anonimizado).{inf.formato}", inf.formato)

    # --- respuestas de la IA
    @app.post("/api/respuestas")
    async def nueva_respuesta(request: Request):
        esp = espacio(request)
        nombre, contenido, cuerpo = await _entrada(request)
        estructura = None
        if contenido is not None:
            formato = _formato(nombre or "", inactivas)
            motor = prep.exigir()
            if formato == "docx":
                texto, estructura = await run_in_threadpool(_leer_y_estructura, motor, nombre, contenido)
            else:
                texto = await run_in_threadpool(_leer, motor, nombre, contenido)
                contenido = None
        else:
            texto = cuerpo.get("texto")
            if not isinstance(texto, str):
                raise HTTPException(400, "No ha llegado ningún texto.")
            if len(texto.encode("utf-8")) > MAX_SUBIDA:
                raise HTTPException(413, _msg_grande())
        if not texto.strip():
            raise HTTPException(400, "La respuesta está vacía. Pega el texto que te ha devuelto la IA.")
        if contenido is None and prep.motor is not None:
            # pegada o .txt/.md: como markdown sencillo, que es como se rehace el Word restaurado
            estructura = _estructura_texto(prep.motor, texto, "md")
        return await run_in_threadpool(_respuesta, esp, nombre, texto, contenido, estructura)

    def _respuesta(esp: Espacio, nombre: str | None, texto: str, contenido: bytes | None = None,
                   estructura: dict | None = None) -> dict:
        refs = [coincidencia.InformeRef(i.informe_id, i.nombre, i.fecha, i.texto_anonimizado,
                                        [f.sustituto for f in i.tabla], i.modo, i.codigo)
                for i in esp.historial.informes_completos()]
        cands = coincidencia.puntuar(texto, refs, nombre)
        rid = esp.respuestas.poner(RespPendiente(nombre, texto, contenido))
        return {"respuesta_id": rid, "texto": texto, "candidatos": [c.a_dict() for c in cands],
                "estructura": estructura}

    def _respuesta_o_404(esp: Espacio, rid: str) -> RespPendiente:
        r = esp.respuestas.coger(rid)
        if r is None:
            raise HTTPException(404, MSG_RESP_CADUCADA)
        return r

    @app.post("/api/respuestas/{rid}/restaurar")
    def restaurar(rid: str, cuerpo: dict, request: Request):
        motor = prep.exigir()
        esp = espacio(request)
        historial = esp.historial
        resp = _respuesta_o_404(esp, rid)
        inf = historial.obtener(str(cuerpo.get("informe_id", "")))
        if inf is None:
            raise HTTPException(404, MSG_NO_INFORME)
        correcciones = cuerpo.get("correcciones") or {}
        if not isinstance(correcciones, dict) or not all(isinstance(k, str) and isinstance(v, str)
                                                         for k, v in correcciones.items()):
            raise HTTPException(422, "No se han podido aplicar tus correcciones. Vuelve a intentarlo.")
        # lo que la usuaria escribe a mano en un aviso: texto encontrado → texto que se pone tal cual
        textos = cuerpo.get("textos") or {}
        if not isinstance(textos, dict) or not all(isinstance(k, str) and isinstance(v, str) and k and v.strip()
                                                   for k, v in textos.items()):
            raise HTTPException(422, "No se ha podido cambiar el texto: escribe algo en «Cambiar por» "
                                     "o deja el aviso como está.")
        with bloqueo_resp:
            resp.pedidas += 1
            turno = resp.pedidas
        por_sust = {f.sustituto: f.valor for f in inf.tabla}
        ids = {f.sustituto: f.dato_id for f in inf.tabla}
        por_id = {f.dato_id: f.valor for f in inf.tabla}
        # los códigos de los demás informes: sus etiquetas se reconocen y no se confunden con las de este
        otros = historial.codigos() - {inf.codigo}
        # «textos» solo si hay: un núcleo sin ese parámetro sigue sirviendo para todo lo demás
        extra = {"textos": textos} if textos else {}
        texto, reemplazos, avisos = motor.restaurar(resp.texto, por_sust, correcciones, ids, codigos=otros, **extra)

        marcas, desfase = [], 0
        for r in sorted(reemplazos, key=lambda r: r.inicio):
            inicio = r.inicio + desfase
            if r.nuevo:
                marca = {"inicio": inicio, "fin": inicio + len(r.nuevo), "dato_id": r.dato_id}
                if getattr(r, "a_mano", False):  # escrito a mano en un aviso: no es un dato de la tabla
                    marca.update(dato_id=None, a_mano=True)
                marcas.append(marca)
            desfase += len(r.nuevo) - (r.fin - r.inicio)
        avisos_salida = [{"inicio": a.inicio, "fin": a.fin, "tipo": a.tipo, "encontrado": a.encontrado,
                          "sugerencia": ({"dato_id": a.sugerencia_dato_id, "valor": por_id.get(a.sugerencia_dato_id)}
                                         if a.sugerencia_dato_id in por_id else None)}
                         for a in avisos]

        # Word: se restaura ya (la descarga entrega este mismo) y la vista previa pinta su estructura.
        # Si el Word no puede decir exactamente el texto restaurado (una etiqueta partida entre
        # párrafos: el salto se queda), manda el Word y las posiciones se pasan a su texto.
        docx_restaurado, estructura = None, None
        if resp.contenido is not None and motor.restaurar_docx_detalle is not None:
            original = historial.original(inf.informe_id) if inf.formato == "docx" else None
            try:
                det = motor.restaurar_docx_detalle(resp.contenido, list(reemplazos), original)
            except Exception as e:  # noqa: BLE001  — la descarga lo intentará por su cuenta
                _registrar_excepcion("restaurando el Word de la respuesta", e)
            else:
                docx_restaurado, estructura = det.contenido, det.estructura
                if det.texto != texto:
                    texto = det.texto
                    for x in (*marcas, *avisos_salida):
                        x["inicio"], x["fin"] = det.posicion(x["inicio"]), det.posicion(x["fin"], fin=True)
                    marcas = [m for m in marcas if m["fin"] > m["inicio"]]
        elif resp.contenido is None:
            estructura = _estructura_texto(motor, texto, "md")

        with bloqueo_resp:  # si llegan dos seguidas, la descarga usa la última pedida (no la última en acabar)
            if turno > resp.aplicada:
                resp.restaurado, resp.informe_id, resp.aplicada = texto, inf.informe_id, turno
                resp.reemplazos = list(reemplazos)
                resp.docx_restaurado = docx_restaurado
        historial.marcar_restaurado(inf.informe_id)
        return {"texto": texto, "marcas": marcas, "avisos": avisos_salida, "estructura": estructura}

    @app.get("/api/respuestas/{rid}/restaurado")
    def descargar_restaurado(rid: str, request: Request, formato: str = "docx"):
        esp = espacio(request)
        historial = esp.historial
        resp = _respuesta_o_404(esp, rid)
        if resp.restaurado is None:
            raise HTTPException(409, "Primero hay que restaurar la respuesta.")
        if formato not in ("docx", "txt"):
            raise HTTPException(422, "Solo se puede descargar en Word (.docx) o en texto (.txt).")
        inf = historial.obtener(resp.informe_id) if resp.informe_id else None
        base = f"{_tronco(inf.nombre)} (restaurado)" if inf else "Respuesta restaurada"
        if formato == "txt":
            return _descarga(resp.restaurado.encode("utf-8"), base + ".txt", "txt")
        motor = prep.exigir()
        with bloqueo_resp:
            hecho = resp.docx_restaurado
        if hecho is not None:  # el que se calculó al restaurar (el que se ha visto en la vista previa)
            return _descarga(hecho, base + ".docx", "docx")
        if resp.contenido is not None and motor.restaurar_docx is not None:
            # el mismo Word que devolvió la IA, con los datos reales (formato, revisiones y comentarios
            # intactos); con el original, los autores «Revisor n» vuelven a ser los reales
            with bloqueo_resp:
                reemplazos = list(resp.reemplazos or [])
            original = historial.original(inf.informe_id) if inf and inf.formato == "docx" else None
            try:
                return _descarga(motor.restaurar_docx(resp.contenido, reemplazos, original), base + ".docx", "docx")
            except Exception as e:  # noqa: BLE001  — mejor un Word sin formato que ninguno
                _registrar_excepcion("restaurando el Word de la respuesta", e)
        return _descarga(motor.texto_a_docx(resp.restaurado), base + ".docx", "docx")

    # --- historial
    @app.get("/api/historial")
    def listar(request: Request, q: str = ""):
        return espacio(request).historial.listar(q)

    @app.delete("/api/historial")
    def borrar_todo(request: Request):
        """Todo el historial (informes y tablas). Los ajustes se quedan."""
        return {"ok": True, "borrados": espacio(request).historial.borrar_todo()}

    @app.get("/api/historial/{informe_id}")
    def detalle(informe_id: str, request: Request):
        inf = espacio(request).historial.obtener(informe_id)
        if inf is None:
            raise HTTPException(404, MSG_NO_INFORME)
        return {**inf.resumen(), "texto_anonimizado": inf.texto_anonimizado,
                "tabla": [{"dato_id": f.dato_id, "tipo": f.tipo, "valor": f.valor, "sustituto": f.sustituto}
                          for f in inf.tabla]}

    @app.delete("/api/historial/{informe_id}")
    def borrar(informe_id: str, request: Request):
        if not espacio(request).historial.borrar(informe_id):
            raise HTTPException(404, MSG_NO_INFORME)
        return {"ok": True}

    # --- ajustes
    @app.get("/api/ajustes")
    def ver_ajustes(request: Request):
        return espacio(request).historial.ajustes()

    @app.put("/api/ajustes")
    def cambiar_ajustes(cuerpo: dict, request: Request):
        try:
            return espacio(request).historial.guardar_ajustes(cuerpo)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None

    @app.post("/api/ajustes/restablecer")
    def restablecer_ajustes(request: Request):
        """Lo de la pantalla de Ajustes a su valor por defecto (historial.AJUSTES_RESTABLECIBLES); el
        tema y el tamaño del texto los guarda la página y los restablece ella."""
        return espacio(request).historial.restablecer_ajustes()

    # --- tutorial
    @app.post("/api/tutorial")
    def empezar_tutorial():
        """Caja de arena nueva y vacía (lo de un tutorial anterior se descarta)."""
        with bloqueo_tut:
            viejo, app.state.tutorial = app.state.tutorial, espacio_tutorial()
        if viejo is not None:
            viejo.historial.cerrar()
        return {"ok": True}

    @app.delete("/api/tutorial")
    def salir_tutorial():
        """Se descarta todo lo del tutorial: el historial y los ajustes reales no se han tocado."""
        with bloqueo_tut:
            viejo, app.state.tutorial = app.state.tutorial, None
        if viejo is not None:
            viejo.historial.cerrar()
        return {"ok": True}

    @app.post("/api/tutorial/respuesta")
    def respuesta_simulada(cuerpo: dict, request: Request):
        motor = prep.exigir()
        if request.headers.get("x-tutorial") != "1":
            raise HTTPException(404, MSG_SOLO_TUTORIAL)
        inf = espacio(request).historial.obtener(str(cuerpo.get("informe_id", "")))
        if inf is None:
            raise HTTPException(404, "Primero copia o descarga el informe anonimizado (paso 6 del tutorial).")
        texto = tutorial.simular_respuesta(inf.texto_anonimizado, inf.tabla, motor.restaurar)
        return {"texto": texto}

    # --- tablas (CSV, solo ida): servidor_tablas.py
    from . import servidor_tablas
    servidor_tablas.registrar(app, prep, any(m.id == "tablas" for m in modulos),
                              lambda: historial.ajustes()["siempre_tapar"],
                              lambda request: espacio(request).historial)

    @app.api_route("/api/{resto:path}", methods=["GET", "POST", "PUT", "DELETE"])
    def no_existe(resto: str):
        raise HTTPException(404, "Esa operación no existe.")

    # --- página
    app.mount("/", StaticFiles(directory=str(web or carpeta_web()), html=True, check_dir=False), name="web")
    return app


def nuevo_token() -> str:
    return secrets.token_urlsafe(32)


__all__ = ["crear_app", "host_admitido", "Motor", "cargar_motor_real", "carpeta_web", "nuevo_token"]
