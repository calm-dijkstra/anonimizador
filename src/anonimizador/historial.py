"""Historial de informes anonimizados y ajustes, en SQLite local.

Ruta por defecto: %LOCALAPPDATA%\\Anonimizador\\historial.sqlite (inyectable).

Todo lo que contiene datos reales (nombre del fichero, original, texto anonimizado,
valores reales de la tabla, lista «Siempre tapar») se guarda cifrado con DPAPI de
Windows en ámbito de usuario: otro usuario del PC o una copia del fichero en otra
máquina no lo puede leer. Fuera de Windows (pruebas) se usa un cifrador nulo con la
misma interfaz.

Lo que no se cifra: fechas, formato, modo, estado, número de datos, tipos, el código de
informe y los sustitutos (son inventados o etiquetas). Para detectar «ya anonimizaste este informe»
sin guardar nada legible se usan huellas HMAC con una clave propia guardada cifrada.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol

# ---------------------------------------------------------------- cifrado en reposo


class Cifrador(Protocol):
    def cifrar(self, datos: bytes) -> bytes: ...
    def descifrar(self, datos: bytes) -> bytes: ...


class CifradorNulo:
    """Sin cifrado. Solo para pruebas o sistemas sin DPAPI."""

    def cifrar(self, datos: bytes) -> bytes:
        return bytes(datos)

    def descifrar(self, datos: bytes) -> bytes:
        return bytes(datos)


class CifradorDPAPI:
    """CryptProtectData / CryptUnprotectData, ámbito del usuario de Windows."""

    _ENTROPIA = b"Anonimizador/historial/v1"
    _UI_FORBIDDEN = 0x1

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

        self._ct = ctypes
        self._Blob = DATA_BLOB
        crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        firma = [
            ctypes.POINTER(DATA_BLOB), wintypes.LPCWSTR, ctypes.POINTER(DATA_BLOB),
            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DATA_BLOB),
        ]
        self._proteger = crypt32.CryptProtectData
        self._proteger.argtypes = firma
        self._proteger.restype = wintypes.BOOL
        firma_d = list(firma)
        firma_d[1] = ctypes.POINTER(wintypes.LPWSTR)
        self._desproteger = crypt32.CryptUnprotectData
        self._desproteger.argtypes = firma_d
        self._desproteger.restype = wintypes.BOOL
        self._liberar = kernel32.LocalFree
        self._liberar.argtypes = [ctypes.c_void_p]
        self._liberar.restype = ctypes.c_void_p

    def _blob(self, datos: bytes):
        buf = self._ct.create_string_buffer(datos, len(datos)) if datos else self._ct.create_string_buffer(1)
        return self._Blob(len(datos), self._ct.cast(buf, self._ct.POINTER(self._ct.c_char))), buf

    def _llamar(self, funcion, datos: bytes) -> bytes:
        ct = self._ct
        entrada, _b1 = self._blob(datos)
        entropia, _b2 = self._blob(self._ENTROPIA)
        salida = self._Blob()
        ok = funcion(ct.byref(entrada), None, ct.byref(entropia), None, None,
                     self._UI_FORBIDDEN, ct.byref(salida))
        if not ok:
            raise OSError(ct.get_last_error(), "DPAPI no ha podido procesar los datos")
        try:
            return ct.string_at(salida.pbData, salida.cbData)
        finally:
            self._liberar(salida.pbData)

    def cifrar(self, datos: bytes) -> bytes:
        return self._llamar(self._proteger, datos)

    def descifrar(self, datos: bytes) -> bytes:
        return self._llamar(self._desproteger, datos)


def cifrador_por_defecto() -> Cifrador:
    if sys.platform == "win32":
        return CifradorDPAPI()
    return CifradorNulo()


# ---------------------------------------------------------------- utilidades


def carpeta_datos(nombre: str = "Anonimizador") -> Path:
    """%LOCALAPPDATA%\\<nombre> (o ~/.<nombre> fuera de Windows). El modo preview usa «Anonimizador-preview»."""
    base = os.environ.get("LOCALAPPDATA")
    carpeta = Path(base) / nombre if base else Path.home() / ("." + nombre.lower())
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para buscar."""
    descompuesto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c)).casefold()


def _ahora() -> datetime:
    return datetime.now().replace(microsecond=0)


AJUSTES_DEFECTO = {
    "modo_defecto": "etiquetas",
    "recordar_modo": False,
    "borrar_tras_dias": 30,
    "siempre_tapar": [],
    "buscar_actualizaciones": True,   # solo cuenta instalado con Setup.exe (actualizaciones.py)
    # El aviso de la primera vez («solo se conecta a internet para ver si hay una versión nueva»):
    # se quita con «Entendido» y no vuelve. No se restablece: es un aviso, no una opción.
    "aviso_red_visto": False,
}
# «Restablecer ajustes» (Ajustes › Acerca de): lo de la pantalla de Ajustes. La lista «Siempre tapar» y
# la forma recordada se quedan (son de la pantalla de anonimizar y quitarlas destaparía datos).
AJUSTES_RESTABLECIBLES = ("borrar_tras_dias", "buscar_actualizaciones")
MODOS = ("etiquetas", "seudonimos")
MAX_TIPOS_TABLA = 100          # tipos propios guardados
MAX_COLUMNAS_RECORDADAS = 500  # columnas con su tipo propio recordado (se olvidan las más viejas)


def _limpiar_tipos_tabla(datos) -> dict:
    """Forma segura de lo guardado: nombres de texto, sin repetir (sin mayúsculas ni tildes), con
    límites; las columnas recordadas solo apuntan a tipos que siguen en la lista."""
    datos = datos if isinstance(datos, dict) else {}
    tipos, vistos = [], {}
    for n in datos.get("tipos") or []:
        if isinstance(n, str) and n.strip() and len(n.strip()) <= 40 and normalizar(n.strip()) not in vistos:
            vistos[normalizar(n.strip())] = n.strip()
            tipos.append(n.strip())
    tipos = tipos[:MAX_TIPOS_TABLA]
    vistos = {normalizar(n): n for n in tipos}
    cols = datos.get("columnas") if isinstance(datos.get("columnas"), dict) else {}
    columnas = {k: vistos[normalizar(v)] for k, v in cols.items()
                if isinstance(k, str) and k and len(k) <= 400 and isinstance(v, str) and normalizar(v.strip()) in vistos}
    if len(columnas) > MAX_COLUMNAS_RECORDADAS:
        columnas = dict(list(columnas.items())[-MAX_COLUMNAS_RECORDADAS:])
    return {"tipos": tipos, "columnas": columnas}


@dataclass
class FilaTabla:
    dato_id: str
    tipo: str
    valor: str
    sustituto: str


@dataclass
class Informe:
    informe_id: str
    nombre: str
    formato: str
    fecha: str
    modo: str
    n_datos: int
    estado: str  # "anonimizado" | "restaurado"
    restaurado_en: str | None
    codigo: str | None = None  # código de informe (K7Q); None en los anteriores a los códigos
    tabla: list[FilaTabla] = field(default_factory=list)
    texto_anonimizado: str = ""
    # [{inicio, fin, nuevo, dato_id}] sobre el texto leído del original: para rehacer el documento
    reemplazos: list[dict] = field(default_factory=list)

    def resumen(self) -> dict:
        return {
            "informe_id": self.informe_id,
            "nombre": self.nombre,
            "formato": self.formato,
            "fecha": self.fecha,
            "modo": self.modo,
            "n_datos": self.n_datos,
            "estado": self.estado,
            "restaurado_en": self.restaurado_en,
            "codigo": self.codigo,
        }


# ---------------------------------------------------------------- historial

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS informes (
    id TEXT PRIMARY KEY,
    creado TEXT NOT NULL,
    nombre BLOB NOT NULL,
    formato TEXT NOT NULL,
    modo TEXT NOT NULL,
    original BLOB NOT NULL,
    texto_anon BLOB NOT NULL,
    reemplazos BLOB NOT NULL,
    huella_nombre TEXT NOT NULL,
    huella_texto TEXT NOT NULL,
    n_datos INTEGER NOT NULL,
    estado TEXT NOT NULL DEFAULT 'anonimizado',
    restaurado_en TEXT
);
CREATE INDEX IF NOT EXISTS informes_creado ON informes(creado);
CREATE INDEX IF NOT EXISTS informes_huella_nombre ON informes(huella_nombre);
CREATE INDEX IF NOT EXISTS informes_huella_texto ON informes(huella_texto);
CREATE TABLE IF NOT EXISTS tabla (
    informe_id TEXT NOT NULL REFERENCES informes(id) ON DELETE CASCADE,
    orden INTEGER NOT NULL,
    dato_id TEXT NOT NULL,
    tipo TEXT NOT NULL,
    valor BLOB NOT NULL,
    sustituto TEXT NOT NULL,
    PRIMARY KEY (informe_id, orden)
);
CREATE INDEX IF NOT EXISTS tabla_sustituto ON tabla(sustituto);
"""


class Historial:
    def __init__(self, ruta: Path | str | None = None, cifrador: Cifrador | None = None,
                 reloj=_ahora) -> None:
        self.ruta = Path(ruta) if ruta else carpeta_datos() / "historial.sqlite"
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self._c = cifrador or cifrador_por_defecto()
        self._reloj = reloj
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(self.ruta), check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA secure_delete = ON")  # lo borrado se sobrescribe en disco
        self._db.executescript(_ESQUEMA)
        self._migrar()
        self._clave_huella = self._clave()

    def _migrar(self) -> None:
        """Historiales de antes del código de informe: se añade la columna (vacía en los viejos)."""
        with self._lock:
            columnas = {f[1] for f in self._db.execute("PRAGMA table_info(informes)")}
            if "codigo" not in columnas:
                self._db.execute("ALTER TABLE informes ADD COLUMN codigo TEXT")
            self._db.execute("CREATE INDEX IF NOT EXISTS informes_codigo ON informes(codigo)")

    def cerrar(self) -> None:
        with self._lock:
            self._db.close()

    # --- cifrado de campos
    def _cif(self, texto: str) -> bytes:
        return self._c.cifrar(texto.encode("utf-8"))

    def _des(self, blob: bytes) -> str:
        return self._c.descifrar(blob).decode("utf-8")

    def _clave(self) -> bytes:
        with self._lock:
            fila = self._db.execute("SELECT valor FROM meta WHERE clave='huella'").fetchone()
            if fila:
                return self._c.descifrar(fila[0])
            clave = secrets.token_bytes(32)
            self._db.execute("INSERT INTO meta VALUES ('huella', ?)", (self._c.cifrar(clave),))
            return clave

    def huella(self, texto: str) -> str:
        return hmac.new(self._clave_huella, texto.encode("utf-8"), hashlib.sha256).hexdigest()

    def _huella_nombre(self, nombre: str) -> str:
        return self.huella("nombre:" + normalizar(nombre.strip()))

    def _huella_texto(self, texto: str) -> str:
        return self.huella("texto:" + " ".join(texto.split()))

    # --- ajustes
    def ajustes(self) -> dict:
        with self._lock:
            fila = self._db.execute("SELECT valor FROM meta WHERE clave='ajustes'").fetchone()
        guardados = json.loads(self._des(fila[0])) if fila else {}
        return {**AJUSTES_DEFECTO, **{k: v for k, v in guardados.items() if k in AJUSTES_DEFECTO}}

    def guardar_ajustes(self, cambios: dict) -> dict:
        """Mezcla y valida. Lanza ValueError con mensaje para la usuaria."""
        nuevos = self.ajustes()
        for clave, valor in cambios.items():
            if clave not in AJUSTES_DEFECTO:
                continue
            nuevos[clave] = valor
        if nuevos["modo_defecto"] not in MODOS:
            raise ValueError("Elige cómo sustituir: etiquetas o nombres inventados.")
        nuevos["recordar_modo"] = bool(nuevos["recordar_modo"])
        if not isinstance(nuevos["buscar_actualizaciones"], bool):
            raise ValueError("No se ha podido guardar si se buscan actualizaciones. Vuelve a intentarlo.")
        if not isinstance(nuevos["aviso_red_visto"], bool):
            raise ValueError("No se ha podido guardar el aviso. Vuelve a intentarlo.")
        dias = nuevos["borrar_tras_dias"]
        if dias is not None and (isinstance(dias, bool) or not isinstance(dias, int) or dias < 0):
            raise ValueError("Elige en la lista cada cuánto se borra el historial.")
        lista = nuevos["siempre_tapar"]
        if not isinstance(lista, list) or not all(isinstance(x, str) for x in lista):
            raise ValueError("No se ha podido guardar la lista «Siempre tapar». Vuelve a intentarlo.")
        vistos, limpia = set(), []
        for x in (s.strip() for s in lista):
            if x and normalizar(x) not in vistos:
                vistos.add(normalizar(x))
                limpia.append(x)
        nuevos["siempre_tapar"] = limpia
        blob = self._cif(json.dumps(nuevos, ensure_ascii=False))
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO meta VALUES ('ajustes', ?)", (blob,))
        return nuevos

    def restablecer_ajustes(self) -> dict:
        """Los de AJUSTES_RESTABLECIBLES vuelven a su valor por defecto; el historial no se toca."""
        return self.guardar_ajustes({k: AJUSTES_DEFECTO[k] for k in AJUSTES_RESTABLECIBLES})

    # --- tipos propios de las tablas
    # Van cifrados como los ajustes, pero con su propia clave en `meta`: así /api/ajustes (que la
    # página manda entero) no los pisa con una copia vieja. Borrar el historial no los toca.
    def tipos_tabla(self) -> dict:
        """{"tipos": [nombres en orden de creación], "columnas": {clave de columna: nombre}}."""
        with self._lock:
            fila = self._db.execute("SELECT valor FROM meta WHERE clave='tablas'").fetchone()
        return _limpiar_tipos_tabla(json.loads(self._des(fila[0])) if fila else {})

    def cambiar_tipos_tabla(self, cambio) -> dict:
        """Lee, aplica `cambio(datos)` (que modifica el dict) y guarda, todo bajo el mismo cerrojo."""
        with self._lock:
            datos = self.tipos_tabla()
            cambio(datos)
            datos = _limpiar_tipos_tabla(datos)
            blob = self._cif(json.dumps(datos, ensure_ascii=False))
            self._db.execute("INSERT OR REPLACE INTO meta VALUES ('tablas', ?)", (blob,))
            return datos

    # --- purga
    def purgar(self) -> int:
        dias = self.ajustes().get("borrar_tras_dias")
        if not dias:
            return 0
        limite = (self._reloj() - timedelta(days=dias)).isoformat()
        with self._lock:
            cur = self._db.execute("DELETE FROM informes WHERE creado < ?", (limite,))
            return cur.rowcount

    # --- informes
    def guardar(self, *, nombre: str, formato: str, modo: str, original: bytes, texto_original: str,
                texto_anonimizado: str, tabla: list[FilaTabla], reemplazos: list[dict],
                codigo: str | None = None) -> Informe:
        informe_id = secrets.token_hex(8)
        creado = self._reloj().isoformat()
        with self._lock:
            self._db.execute("BEGIN")
            try:
                self._db.execute(
                    "INSERT INTO informes (id, creado, nombre, formato, modo, original, texto_anon, reemplazos,"
                    " huella_nombre, huella_texto, n_datos, codigo) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (informe_id, creado, self._cif(nombre), formato, modo, self._c.cifrar(original),
                     self._cif(texto_anonimizado), self._cif(json.dumps(reemplazos)),
                     self._huella_nombre(nombre), self._huella_texto(texto_original), len(tabla), codigo),
                )
                self._db.executemany(
                    "INSERT INTO tabla VALUES (?,?,?,?,?,?)",
                    [(informe_id, i, f.dato_id, f.tipo, self._cif(f.valor), f.sustituto) for i, f in enumerate(tabla)],
                )
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
        return self.obtener(informe_id)  # type: ignore[return-value]

    _COLS = "id, creado, nombre, formato, modo, n_datos, estado, restaurado_en, codigo"

    def _informe(self, fila, completo: bool = False) -> Informe:
        inf = Informe(informe_id=fila[0], fecha=fila[1], nombre=self._des(fila[2]), formato=fila[3], modo=fila[4],
                      n_datos=fila[5], estado=fila[6], restaurado_en=fila[7], codigo=fila[8])
        if completo:
            with self._lock:
                extra = self._db.execute("SELECT texto_anon, reemplazos FROM informes WHERE id=?",
                                         (inf.informe_id,)).fetchone()
            inf.texto_anonimizado = self._des(extra[0])
            inf.reemplazos = json.loads(self._des(extra[1]))
            inf.tabla = self.tabla(inf.informe_id)
        return inf

    def obtener(self, informe_id: str) -> Informe | None:
        with self._lock:
            fila = self._db.execute(f"SELECT {self._COLS} FROM informes WHERE id=?", (informe_id,)).fetchone()
        return self._informe(fila, completo=True) if fila else None

    def original(self, informe_id: str) -> bytes | None:
        with self._lock:
            fila = self._db.execute("SELECT original FROM informes WHERE id=?", (informe_id,)).fetchone()
        return self._c.descifrar(fila[0]) if fila else None

    def tabla(self, informe_id: str) -> list[FilaTabla]:
        with self._lock:
            filas = self._db.execute("SELECT dato_id, tipo, valor, sustituto FROM tabla WHERE informe_id=? ORDER BY orden",
                                     (informe_id,)).fetchall()
        return [FilaTabla(d, t, self._des(v), s) for d, t, v, s in filas]

    def borrar(self, informe_id: str) -> bool:
        with self._lock:
            return self._db.execute("DELETE FROM informes WHERE id=?", (informe_id,)).rowcount > 0

    def borrar_todo(self) -> int:
        """Todos los informes y sus tablas (con el mismo borrado seguro). Los ajustes se quedan."""
        with self._lock:
            return self._db.execute("DELETE FROM informes").rowcount

    def marcar_restaurado(self, informe_id: str) -> None:
        with self._lock:
            self._db.execute("UPDATE informes SET estado='restaurado', restaurado_en=? WHERE id=?",
                             (self._reloj().isoformat(), informe_id))

    def listar(self, q: str = "") -> list[dict]:
        """Más recientes primero. Con q, busca en el nombre, en el código de informe y en los
        valores reales (sin tildes ni mayúsculas). Si coincide por el código, lo indica con
        `coincidencia_codigo`; si por contenido, qué valor en `coincidencia_contenido`."""
        with self._lock:
            filas = self._db.execute(f"SELECT {self._COLS} FROM informes ORDER BY creado DESC, rowid DESC").fetchall()
        aguja = normalizar(q.strip())
        # «K7Q», «k7q» o una etiqueta pegada entera («[K7Q-PERSONA_1]»)
        m = re.fullmatch(r"\W*([a-z2-9]{3})(?:[\s_-].*)?", aguja)
        codigo_buscado = m.group(1).upper() if m else None
        salida = []
        for fila in filas:
            inf = self._informe(fila)
            item = inf.resumen()
            if aguja:
                if aguja in normalizar(inf.nombre):
                    pass
                elif codigo_buscado and inf.codigo == codigo_buscado:
                    item["coincidencia_codigo"] = True
                else:
                    valor = next((f.valor for f in self.tabla(inf.informe_id) if aguja in normalizar(f.valor)), None)
                    if valor is None:
                        continue
                    item["coincidencia_contenido"] = valor
            salida.append(item)
        return salida

    def codigos(self) -> set[str]:
        """Códigos de informe ya usados."""
        with self._lock:
            return {f[0] for f in self._db.execute("SELECT DISTINCT codigo FROM informes WHERE codigo IS NOT NULL")}

    def informes_completos(self) -> list[Informe]:
        """Todos con tabla y texto anonimizado (para la detección de procedencia)."""
        with self._lock:
            filas = self._db.execute(f"SELECT {self._COLS} FROM informes ORDER BY creado DESC").fetchall()
        return [self._informe(f, completo=True) for f in filas]

    def sustitutos_ocupados(self, excepto_informe: str | None = None) -> set[str]:
        """Todos los seudónimos ya usados (las etiquetas se pueden repetir; no se incluyen)."""
        with self._lock:
            filas = self._db.execute(
                "SELECT t.sustituto FROM tabla t JOIN informes i ON i.id = t.informe_id"
                " WHERE i.modo='seudonimos' AND t.informe_id IS NOT ?", (excepto_informe,)).fetchall()
        return {f[0] for f in filas}

    def buscar_previo(self, nombre: str, texto: str) -> dict | None:
        """Informe anterior con el mismo nombre o el mismo texto. El más reciente."""
        with self._lock:
            fila = self._db.execute(
                "SELECT id, creado FROM informes WHERE huella_texto=? OR huella_nombre=?"
                " ORDER BY (huella_texto=?) DESC, creado DESC LIMIT 1",
                (self._huella_texto(texto), self._huella_nombre(nombre), self._huella_texto(texto))).fetchone()
        return {"informe_id": fila[0], "fecha": fila[1]} if fila else None
