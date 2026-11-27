"""Endpoints del módulo «tablas» (CSV). Contrato: docs/contrato-tablas.md, apartado «Servidor».

Solo ida: el archivo subido y su análisis se guardan solo en memoria (caducan, como los documentos
pendientes) y nada va al historial: ni tabla de equivalencias ni copia del archivo. La semilla del
análisis (de la que salen el factor, los días y la k ocultos) no se manda nunca a la página.

El paquete `anonimizador.tablas` se importa solo si el módulo va activo: en una edición sin tablas
no está dentro del ejecutable.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from . import servidor as srv
from .historial import MAX_TIPOS_TABLA, Historial
from .servidor import CADUCIDAD, Caducable, Preparacion, _registrar_excepcion

MAX_TABLAS = 3   # tablas a la vez en memoria (cada una guarda el archivo entero)
EXTENSION = ".csv"
# Lo que no va a la página: la semilla (secreta) y lo que vio el detector (solo lo usa el servidor)
OCULTO = ("semilla", "trozos")

MSG_TABLA_CADUCADA = "Esta tabla ya no está cargada. Vuelve a abrir el archivo."
MSG_LEER_TABLA = ("No se ha podido leer la tabla. Comprueba que es un CSV (texto con columnas separadas "
                  "por «;» o «,») y que se abre bien en Excel.")
MSG_REGLAS = ("No se han podido aplicar esos cambios. Vuelve a abrir la tabla; si se repite, cierra el "
              "programa y ábrelo de nuevo.")
MSG_SOLO_IDA = "«Ida y vuelta» todavía no está disponible para tablas. Elige «Solo ida»."
MSG_SOLO_CSV = "Aquí solo se abren tablas en CSV (.csv). Los Word y los textos se abren como informe."
MSG_FILA = "Elige la fila de la cabecera en la lista."
MSG_VACIO = "El archivo está vacío."
MSG_TIPO_VACIO = "Escribe el nombre del tipo."
MSG_TIPO_LARGO = "El nombre es demasiado largo: como mucho {n} letras."
MSG_TIPO_SIN_LETRAS = "El nombre tiene que llevar alguna letra o cifra."
MSG_TIPO_DE_LISTA = "«{nombre}» ya está en la lista de tipos: elígelo ahí."
MSG_TIPO_REPETIDO = "Ya tienes un tipo «{nombre}»."
MSG_TIPOS_MUCHOS = "Ya tienes {n} tipos propios: borra alguno antes de crear otro."
MSG_TIPO_COLUMNA = "Esa columna no está en la tabla."

# Codificación del archivo (lectura.FormatoCSV) -> nombre para la cabecera Content-Type
CHARSET = {"utf-8-sig": "utf-8", "utf-8": "utf-8", "cp1252": "windows-1252", "latin-1": "iso-8859-1"}


@dataclass
class TablaPendiente:
    nombre: str
    contenido: bytes
    analisis: dict
    bloqueo: threading.Lock = field(default_factory=threading.Lock)


def para_pagina(analisis: dict) -> dict:
    return {k: v for k, v in analisis.items() if k not in OCULTO}


def disposicion(nombre: str) -> str:
    """Content-Disposition que vale con tildes: filename ASCII de respaldo y filename* en UTF-8."""
    ascii_ = nombre.encode("ascii", "replace").decode().replace('"', "").replace("?", "_")
    return f"attachment; filename=\"{ascii_}\"; filename*=UTF-8''{quote(nombre)}"


async def _subida(request: Request) -> tuple[str, bytes, str | None]:
    """(nombre, contenido, fila_cabecera) de una subida. Vale el cuerpo tal cual (la página: así el
    archivo no pasa por un temporal en disco; nombre y fila en la URL) o multipart (`archivo`)."""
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
        nombre = archivo.filename or "tabla.csv"
        fila = form.get("fila_cabecera")
        fila = fila if isinstance(fila, str) else None
    else:
        nombre = request.query_params.get("nombre") or "tabla.csv"
        fila = request.query_params.get("fila_cabecera")
        partes, total = [], 0
        async for trozo in request.stream():
            total += len(trozo)
            if total > srv.MAX_SUBIDA_TABLAS:
                raise HTTPException(413, srv._msg_grande_tabla())
            partes.append(trozo)
        contenido = b"".join(partes)
    if len(contenido) > srv.MAX_SUBIDA_TABLAS:
        raise HTTPException(413, srv._msg_grande_tabla())
    return nombre.strip(), contenido, fila


def _fila(valor) -> int | None:
    if valor in (None, ""):
        return None
    try:
        n = int(valor)
    except (TypeError, ValueError):
        raise HTTPException(422, MSG_FILA) from None
    if n < 1:
        raise HTTPException(422, MSG_FILA)
    return n


def _viaje(cuerpo: dict) -> str:
    viaje = cuerpo.get("viaje", "ida") or "ida"
    if viaje == "vuelta":
        raise HTTPException(422, MSG_SOLO_IDA)
    if viaje != "ida":
        raise HTTPException(422, MSG_REGLAS)
    return viaje


def _reglas(cuerpo: dict) -> dict | None:
    reglas = cuerpo.get("reglas")
    if reglas is not None and not isinstance(reglas, dict):
        raise HTTPException(422, MSG_REGLAS)
    return reglas


def registrar(app: FastAPI, prep: Preparacion, activo: bool, siempre_tapar: Callable[[], list[str]],
              historial_de: Callable[[Request], Historial]) -> Caducable:
    """Monta /api/tablas/* en `app`. `activo`: si el módulo va en esta edición (si no, 415).
    `siempre_tapar`: lo que la usuaria ha pedido tapar siempre (ajustes); el detector lo busca también.
    `historial_de`: dónde se guardan los tipos propios de esa petición (el historial real o, en el
    tutorial, el de la caja de arena). Devuelve el almacén en memoria (para las pruebas)."""
    pendientes = Caducable(CADUCIDAD, MAX_TABLAS)
    app.state.tablas = pendientes

    def modulo():
        if not activo:
            raise HTTPException(415, "Esta versión del programa no abre archivos .csv (tablas).")
        from . import tablas
        return tablas

    def detector(motor):
        tablas = modulo()
        try:
            siempre = list(siempre_tapar())
        except Exception as e:  # noqa: BLE001 — sin ajustes, se busca igual
            _registrar_excepcion("leyendo los ajustes para una tabla", e)
            siempre = []
        return tablas.detector_nucleo(lambda texto: motor.detectar(texto, siempre))

    def coger(tabla_id: str) -> TablaPendiente:
        t = pendientes.coger(tabla_id)
        if t is None:
            raise HTTPException(404, MSG_TABLA_CADUCADA)
        return t

    def guardados(request: Request) -> dict:
        """Tipos propios y columnas recordadas; si no se pueden leer, como si no hubiera."""
        try:
            return historial_de(request).tipos_tabla()
        except Exception as e:  # noqa: BLE001
            _registrar_excepcion("leyendo los tipos propios", e)
            return {"tipos": [], "columnas": {}}

    def lista_propios(datos: dict) -> list[dict]:
        tablas = modulo()
        return [tablas.tipo_propio_catalogo(n) for n in datos["tipos"]]

    def analizar(nombre: str, contenido: bytes, fila: int | None, semilla: str | None, motor,
                 recordados: dict[str, str] | None = None) -> dict:
        tablas = modulo()
        try:
            return tablas.analizar(contenido, nombre, detector(motor), fila, semilla, recordados)
        except HTTPException:
            raise
        except ValueError as e:
            if str(e) == MSG_VACIO:
                raise HTTPException(422, MSG_VACIO) from None
            _registrar_excepcion("analizando una tabla", e)
            raise HTTPException(422, MSG_LEER_TABLA) from None
        except Exception as e:  # noqa: BLE001
            _registrar_excepcion("analizando una tabla", e)
            raise HTTPException(422, MSG_LEER_TABLA) from None

    def vista(analisis: dict, reglas: dict | None = None) -> dict:
        tablas = modulo()
        try:
            return tablas.previsualizar(analisis, reglas, "ida")
        except Exception as e:  # noqa: BLE001 — reglas que no casan con la tabla (la página no las manda así)
            _registrar_excepcion("previsualizando una tabla", e)
            raise HTTPException(422, MSG_REGLAS) from None

    def respuesta(tabla_id: str, t: TablaPendiente, propios: list[str]) -> dict:
        return {"tabla_id": tabla_id, "analisis": para_pagina(t.analisis), "vista": vista(t.analisis),
                "catalogo": modulo().catalogo(propios)}

    @app.post("/api/tablas/analizar")
    async def tablas_analizar(request: Request):
        modulo()
        nombre, contenido, fila = await _subida(request)
        if not nombre.lower().endswith(EXTENSION):
            raise HTTPException(415, MSG_SOLO_CSV)
        if not contenido:
            raise HTTPException(400, MSG_VACIO)
        if b"\x00" in contenido[:65536]:   # binario (un Excel renombrado…): no es texto separado por comas
            raise HTTPException(422, MSG_LEER_TABLA)
        fila_n = _fila(fila)
        motor = prep.exigir()
        g = guardados(request)

        def hacer() -> dict:
            an = analizar(nombre, contenido, fila_n, None, motor, g["columnas"])
            t = TablaPendiente(nombre, contenido, an)
            return respuesta(pendientes.poner(t), t, g["tipos"])

        return await run_in_threadpool(hacer)

    @app.post("/api/tablas/{tabla_id}/cabecera")
    def tablas_cabecera(tabla_id: str, cuerpo: dict, request: Request):
        """Otra fila de cabecera: se vuelve a analizar el mismo archivo (misma semilla)."""
        modulo()
        t = coger(tabla_id)
        fila = _fila(cuerpo.get("fila"))
        if fila is None:
            raise HTTPException(422, MSG_FILA)
        motor = prep.exigir()
        g = guardados(request)
        with t.bloqueo:
            t.analisis = analizar(t.nombre, t.contenido, fila, t.analisis["semilla"], motor, g["columnas"])
            return respuesta(tabla_id, t, g["tipos"])

    @app.post("/api/tablas/{tabla_id}/previsualizar")
    def tablas_previsualizar(tabla_id: str, cuerpo: dict):
        modulo()
        t = coger(tabla_id)
        _viaje(cuerpo)
        return vista(t.analisis, _reglas(cuerpo))

    @app.post("/api/tablas/{tabla_id}/descargar")
    def tablas_descargar(tabla_id: str, cuerpo: dict):
        tablas = modulo()
        t = coger(tabla_id)
        _viaje(cuerpo)
        reglas = _reglas(cuerpo)
        motor = prep.exigir()
        analisis = t.analisis
        try:
            # comprueba las reglas y pasa el detector antes del primer trozo: los errores salen aquí
            trozos = tablas.anonimizar(t.contenido, analisis, reglas, "ida", None, detector(motor))
        except HTTPException:
            raise
        except ValueError as e:   # mensajes del módulo, ya en español («Columna C (Horas): …»)
            raise HTTPException(422, str(e)) from None
        except Exception as e:  # noqa: BLE001
            _registrar_excepcion("anonimizando una tabla", e)
            raise HTTPException(422, MSG_REGLAS) from None
        cod = analisis["archivo"]["formato"]["codificacion"]
        tipo = f"text/csv; charset={CHARSET.get(cod, 'utf-8')}"
        return StreamingResponse(trozos, media_type=tipo, headers={
            "Content-Disposition": disposicion(analisis["archivo"]["nombre_salida"])})

    # --- tipos propios («Proyecto»): se guardan en el historial (cifrados) y valen para otros archivos
    def nombre_nuevo(tablas, valor, datos: dict) -> str:
        if not isinstance(valor, str) or not tablas.limpiar_nombre(valor):
            raise HTTPException(422, MSG_TIPO_VACIO)
        nombre = tablas.limpiar_nombre(valor)
        if len(nombre) > tablas.MAX_NOMBRE_PROPIO:
            raise HTTPException(422, MSG_TIPO_LARGO.format(n=tablas.MAX_NOMBRE_PROPIO))
        pref = tablas.prefijo_propio(nombre)
        if not pref:
            raise HTTPException(422, MSG_TIPO_SIN_LETRAS)
        for t in tablas.TIPOS.values():
            if tablas.prefijo_propio(t["nombre"]) == pref:
                raise HTTPException(422, MSG_TIPO_DE_LISTA.format(nombre=t["nombre"]))
        for n in datos["tipos"]:
            if tablas.prefijo_propio(n) == pref:
                raise HTTPException(422, MSG_TIPO_REPETIDO.format(nombre=n))
        if len(datos["tipos"]) >= MAX_TIPOS_TABLA:
            raise HTTPException(422, MSG_TIPOS_MUCHOS.format(n=MAX_TIPOS_TABLA))
        return nombre

    @app.get("/api/tablas/tipos")
    def tipos_listar(request: Request):
        modulo()
        return {"propios": lista_propios(guardados(request))}

    @app.post("/api/tablas/tipos")
    def tipos_crear(cuerpo: dict, request: Request):
        """Crea un tipo propio. Responde {"tipo": el nuevo, como en el catálogo, "propios": todos}."""
        tablas = modulo()
        hist = historial_de(request)
        creado: list[str] = []

        def cambio(datos: dict) -> None:
            creado.append(nombre_nuevo(tablas, cuerpo.get("nombre"), datos))
            datos["tipos"].append(creado[0])

        datos = hist.cambiar_tipos_tabla(cambio)
        return {"tipo": tablas.tipo_propio_catalogo(creado[0]), "propios": lista_propios(datos)}

    @app.delete("/api/tablas/tipos")
    def tipos_borrar(request: Request, nombre: str = ""):
        """Borra un tipo propio (y lo que se recordaba de él). Si ya no estaba, no pasa nada."""
        tablas = modulo()
        pref = tablas.prefijo_propio(nombre)

        def cambio(datos: dict) -> None:
            fuera = {n for n in datos["tipos"] if pref and tablas.prefijo_propio(n) == pref}
            datos["tipos"] = [n for n in datos["tipos"] if n not in fuera]
            datos["columnas"] = {k: v for k, v in datos["columnas"].items() if v not in fuera}

        datos = historial_de(request).cambiar_tipos_tabla(cambio)
        return {"propios": lista_propios(datos)}

    @app.post("/api/tablas/{tabla_id}/recordar")
    def tablas_recordar(tabla_id: str, cuerpo: dict, request: Request):
        """La usuaria ha puesto un tipo a una columna: si es propio, se recuerda para otros archivos
        con una columna así (misma cabecera); si no, se olvida lo que hubiera. {"columna", "tipo"}."""
        tablas = modulo()
        t = coger(tabla_id)
        i = cuerpo.get("columna")
        cols = t.analisis["columnas"]
        if isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(cols):
            raise HTTPException(422, MSG_TIPO_COLUMNA)
        tipo = cuerpo.get("tipo")
        nombre = tablas.nombre_propio(tipo) if tipo else None
        if tipo and not nombre and tipo not in tablas.TIPOS:
            raise HTTPException(422, MSG_REGLAS)
        clave = tablas.clave_columna([c["nombre"] for c in cols], i)
        if clave is None:
            return {"recordado": False}
        guardado: list[bool] = []

        def cambio(datos: dict) -> None:
            datos["columnas"].pop(clave, None)
            propio = next((n for n in datos["tipos"] if nombre and tablas.prefijo_propio(n) == tablas.prefijo_propio(nombre)), None)
            if propio:
                datos["columnas"][clave] = propio     # al final: lo último que se usa es lo que se olvida más tarde
                guardado.append(True)

        historial_de(request).cambiar_tipos_tabla(cambio)
        return {"recordado": bool(guardado)}

    @app.post("/api/tablas/probar-funcion")
    def tablas_probar_funcion(cuerpo: dict):
        texto = cuerpo.get("texto")
        if not isinstance(texto, str):
            raise HTTPException(422, MSG_REGLAS)
        return modulo().probar_funcion(texto)

    return pendientes
