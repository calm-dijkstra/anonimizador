"""Genera «Instrucciones del Anonimizador.pdf» a partir de manual.html.

    uv run --with pymupdf python docs/manual/generar.py              # capturas + PDF
    uv run --with pymupdf python docs/manual/generar.py --sin-capturas  # solo el PDF (con las imágenes de img/)
    uv run --with pymupdf python docs/manual/generar.py --vistas DIR    # además, cada página en PNG en DIR, para revisarlo
    uv run --with pymupdf python docs/manual/generar.py --instalar [--vistas DIR]
        # solo la guía aparte «Cómo instalar el Anonimizador.pdf» (instalar.html; sin capturas)

Las instrucciones son mínimas: el concepto, cómo ponerlo en marcha (esto sí, paso a paso), el
tutorial y unos pocos cuidados; el funcionamiento detallado se aprende con el tutorial del programa.

Pasos:
1. Prepara un informe de ejemplo inventado (un Word hecho con python-docx a partir de tests/ejemplos/).
2. Arranca el programa en modo preview en 127.0.0.1:8492, con sus datos en una carpeta temporal
   (LOCALAPPDATA apuntando allí: no toca ni el historial real ni el del preview de 8470).
3. capturas.mjs lo maneja con Edge sin ventana y deja las tres pantallas en img/ (los menús y
   ventanas de Windows se dibujan en el propio HTML).
4. Para el servidor (solo el proceso que ha lanzado), imprime manual.html a PDF con Edge sin ventana
   (--print-to-pdf --no-pdf-header-footer) y pone el número de página al pie.

Edge va siempre con un perfil FIJO y sembrado (%LOCALAPPDATA%\\anonimizador-pruebas\\perfil-edge).
Por qué: Edge/Chrome, con cada perfil nuevo, comprueba si la contraseña de Windows está en blanco
intentando entrar con una vacía; eso cuenta como inicio de sesión fallido, y 10 en 10 minutos
bloquean la cuenta del usuario (y con ella escritorio remoto y SSH). No lo hace si el `Local State`
del perfil ya trae password_manager.os_password_last_changed: se copia de la semilla de captura-web
(%LOCALAPPDATA%\\captura-web\\semilla.json) antes de cada lanzamiento. Nunca un perfil nuevo por
lanzamiento.

pymupdf no es dependencia del proyecto: entra solo para esta orden con `uv run --with pymupdf`.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
EJEMPLOS = RAIZ / "tests" / "ejemplos"
IMG = AQUI / "img"
HTML = AQUI / "manual.html"
PDF = AQUI / "Instrucciones del Anonimizador.pdf"
PUERTO = 8492
TITULO_PIE = "Instrucciones del Anonimizador"
# La guía de instalación: se manda aparte, junto con el enlace de descarga (no va dentro del zip).
HTML_INSTALAR = AQUI / "instalar.html"
PDF_INSTALAR = AQUI / "Cómo instalar el Anonimizador.pdf"
TITULO_PIE_INSTALAR = "Cómo instalar el Anonimizador"


# ---------------------------------------------------------------- ejemplos
def _word(texto: str, destino: Path, titulos: set[str]) -> None:
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    lineas = [l for l in texto.splitlines() if l.strip()]
    doc.add_heading(lineas[0], level=1)
    for l in lineas[1:]:
        if l.strip() in titulos:
            doc.add_heading(l.strip(), level=2)
        else:
            doc.add_paragraph(l)
    doc.save(destino)


def preparar_ejemplos(carpeta: Path) -> None:
    base = (EJEMPLOS / "01_familia_menores.txt").read_text(encoding="utf-8")
    titulos = {"Datos de la titular", "Unidad familiar", "Desarrollo de la visita", "Valoración"}
    _word(base, carpeta / "Visita domicilio familia Pérez.docx", titulos)


# ---------------------------------------------------------------- perfil de Edge (fijo y sembrado)
def perfil_edge() -> Path:
    """El perfil fijo de pruebas con el `Local State` sembrado (ver la cabecera: evita que Edge
    haga un intento de inicio de sesión de Windows con contraseña vacía)."""
    import json

    base = Path(os.environ["LOCALAPPDATA"])
    semilla = base / "captura-web" / "semilla.json"
    if not semilla.is_file():
        raise SystemExit(f"Falta la semilla {semilla}: créala una vez con «captura-web about:blank x.png».")
    perfil = base / "anonimizador-pruebas" / "perfil-edge"
    perfil.mkdir(parents=True, exist_ok=True)
    estado = perfil / "Local State"
    actual = {}
    if estado.is_file():
        try:
            actual = json.loads(estado.read_text(encoding="utf-8"))
        except ValueError:
            actual = {}
    actual["password_manager"] = {**actual.get("password_manager", {}),
                                  **json.loads(semilla.read_text(encoding="utf-8"))["password_manager"]}
    estado.write_text(json.dumps(actual), encoding="utf-8")
    return perfil


def esperar_perfil_libre(perfil: Path, segundos: float = 20) -> None:
    """Un perfil solo lo puede usar un Edge a la vez: se espera a que suelte el anterior."""
    limite = time.monotonic() + segundos
    while (perfil / "lockfile").exists() and time.monotonic() < limite:
        try:
            (perfil / "lockfile").unlink()
            break
        except OSError:
            time.sleep(0.5)


# ---------------------------------------------------------------- servidor de preview
def arrancar_preview(datos: Path) -> subprocess.Popen:
    entorno = dict(os.environ, LOCALAPPDATA=str(datos), PYTHONIOENCODING="utf-8")
    proceso = subprocess.Popen(
        [sys.executable, "-m", "anonimizador.lanzador", "--preview", "--puerto", str(PUERTO)],
        cwd=RAIZ, env=entorno, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
    )
    limite = time.monotonic() + 120
    while time.monotonic() < limite:
        if proceso.poll() is not None:
            raise SystemExit(f"El preview no arranca (¿puerto {PUERTO} ocupado?).")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PUERTO}/api/estado", timeout=2) as r:
                if b'"listo":true' in r.read().replace(b" ", b""):
                    return proceso
        except OSError:
            pass
        time.sleep(1)
    parar(proceso)
    raise SystemExit("El preview no termina de prepararse.")


def parar(proceso: subprocess.Popen) -> None:
    """Solo el proceso que se ha lanzado aquí (y sus hijos), nunca otros python."""
    if proceso.poll() is None:
        subprocess.run(["taskkill", "/PID", str(proceso.pid), "/T", "/F"], capture_output=True)
        proceso.wait(10)


def capturas() -> None:
    nodo = shutil.which("node")
    if not nodo:
        raise SystemExit("Hace falta Node (node) para las capturas.")
    with tempfile.TemporaryDirectory(prefix="manual-anon-") as tmp:
        tmp = Path(tmp)
        (tmp / "ejemplos").mkdir()
        (tmp / "datos").mkdir()
        preparar_ejemplos(tmp / "ejemplos")
        proceso = arrancar_preview(tmp / "datos")
        try:
            IMG.mkdir(exist_ok=True)
            perfil = perfil_edge()
            esperar_perfil_libre(perfil)
            r = subprocess.run([nodo, str(AQUI / "capturas.mjs"), f"http://127.0.0.1:{PUERTO}",
                                str(tmp / "ejemplos"), str(IMG), str(perfil)])
            if r.returncode:
                raise SystemExit("Las capturas han fallado.")
        finally:
            parar(proceso)


# ---------------------------------------------------------------- PDF
def buscar_edge() -> Path:
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base and (p := Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe").exists():
            return p
    raise SystemExit("No encuentro msedge.exe.")


def imprimir(destino: Path, html: Path = HTML) -> None:
    perfil = perfil_edge()
    esperar_perfil_libre(perfil)
    subprocess.run([str(buscar_edge()), "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
                    f"--user-data-dir={perfil}", "--no-pdf-header-footer", "--virtual-time-budget=5000",
                    f"--print-to-pdf={destino}", html.as_uri()],
                   check=True, capture_output=True, timeout=120)
    if not destino.exists():
        raise SystemExit("Edge no ha generado el PDF.")


def numerar(pdf: Path, titulo: str = TITULO_PIE) -> int:
    import pymupdf

    doc = pymupdf.open(pdf)
    for i, pagina in enumerate(doc):
        r = pagina.rect
        pagina.insert_text((r.width - 72, r.height - 28), f"{i + 1} de {len(doc)}", fontsize=9, fontname="helv",
                           color=(0.42, 0.45, 0.5))
        pagina.insert_text((56, r.height - 28), titulo, fontsize=9, fontname="helv", color=(0.42, 0.45, 0.5))
    total = len(doc)
    doc.save(pdf, incremental=True, encryption=pymupdf.PDF_ENCRYPT_KEEP)
    doc.close()
    return total


def vistas(pdf: Path, carpeta: Path) -> None:
    import pymupdf

    carpeta.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(pdf)
    for i, p in enumerate(doc):
        p.get_pixmap(dpi=70).save(carpeta / f"pagina-{i + 1:02d}.png")
    doc.close()


def main() -> None:
    a = argparse.ArgumentParser(description="Genera el manual en PDF.")
    a.add_argument("--sin-capturas", action="store_true", help="No rehace las capturas: usa las de img/.")
    a.add_argument("--vistas", type=Path, help="Carpeta donde dejar cada página en PNG para revisarla.")
    a.add_argument("--instalar", action="store_true",
                   help="Solo la guía «Cómo instalar el Anonimizador.pdf» (no toca el manual ni las capturas).")
    o = a.parse_args()
    if o.instalar:
        with tempfile.TemporaryDirectory(prefix="instalar-pdf-") as tmp:
            borrador = Path(tmp) / "borrador.pdf"
            imprimir(borrador, HTML_INSTALAR)
            total = numerar(borrador, TITULO_PIE_INSTALAR)
            shutil.copy(borrador, PDF_INSTALAR)
        print(f"{PDF_INSTALAR} ({total} páginas)")
        if o.vistas:
            vistas(PDF_INSTALAR, o.vistas)
            print(f"Páginas en PNG en {o.vistas}")
        return
    if not o.sin_capturas:
        print("Capturas…")
        capturas()
    print("PDF…")
    with tempfile.TemporaryDirectory(prefix="manual-pdf-") as tmp:
        borrador = Path(tmp) / "borrador.pdf"
        imprimir(borrador)
        total = numerar(borrador)
        shutil.copy(borrador, PDF)
    print(f"{PDF} ({total} páginas)")
    if total > 4:
        print("Ojo: pasa de 4 páginas; las instrucciones tienen que ser mínimas (solo «Ponerlo en marcha» va paso a paso).")
    if o.vistas:
        vistas(PDF, o.vistas)
        print(f"Páginas en PNG en {o.vistas}")


if __name__ == "__main__":
    main()
