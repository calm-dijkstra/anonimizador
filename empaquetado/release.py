"""Comprobaciones y subida de una versión a GitHub Releases (lo llama .github/workflows/publicar.yml).

    uv run python empaquetado/release.py comprobar --tag v0.1.5
    uv run python empaquetado/release.py notas --version 0.1.5 --salida notas.md [--firmado]
    uv run python empaquetado/release.py activos --version 0.1.5 --carpeta dist/velopack-0.1.5
    uv run python empaquetado/release.py subir --version 0.1.5 --carpeta dist/velopack-0.1.5 \
        --repo calm-dijkstra/anonimizador --notas notas.md [--ensayo]

- comprobar: la etiqueta es vX.Y.Z, coincide con la versión de pyproject.toml, CHANGELOG.md tiene su
  sección y el paquete velopack de uv.lock es el de pyproject (vpk tiene que ser de la misma versión).
  Sin --tag (ensayo a mano) solo mira la versión dada o la de pyproject. Con --repo dice además si
  ese Release ya está publicado (entonces no hay nada que hacer). En GitHub Actions deja version,
  vpk, notas y publicada en $GITHUB_OUTPUT.
- notas: el texto del Release: la sección de CHANGELOG.md, la nota de descarga del Setup.exe y el
  enlace a la «Code signing policy».
- activos: la lista exacta de ficheros que se suben, sacada de releases.win.json y assets.win.json.
  Falla si falta alguno, si sobra alguno en la carpeta o si un paquete no cuadra (tamaño, SHA-256)
  con releases.win.json. Los paquetes de versiones anteriores (los que baja `vpk download` para el
  delta) se quedan fuera: ya están en su propio Release.
- subir: crea el Release como borrador, sube los ficheros, comprueba que en GitHub están exactamente
  esos y con el mismo SHA-256, y solo entonces lo publica (los programas instalados no ven un borrador,
  así que nunca ven una versión a medias). Se puede repetir: un borrador se completa; un Release ya
  publicado no se toca, y si sus ficheros no son idénticos a los de la carpeta, falla.

Usa `gh` (con GH_TOKEN en el entorno). Solo la biblioteca estándar: no hace falta el entorno del proyecto.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PACK_ID = "AnonimizadorApp"   # los mismos que publicar.py
TITULO = "Anonimizador"
INDICES = ("releases.win.json", "assets.win.json", "RELEASES")   # lo que lee Velopack además de los paquetes
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
# SignPath Foundation pide el término «Code signing policy» en la página de cada descarga.
POLITICA_FIRMA = ("[Code signing policy](https://github.com/calm-dijkstra/anonimizador/blob/main/"
                  "CODE_SIGNING_POLICY.md)")


class Fallo(Exception):
    """Algo no cuadra: se para con el mensaje, sin traza."""


# ---------------------------------------------------------------- versión y notas

def version_pyproject() -> str:
    return tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def version_velopack() -> tuple[str, str]:
    """(la de pyproject «velopack==X», la de uv.lock): tienen que ser la misma, y vpk también."""
    proyecto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    fijada = next((d.split("==", 1)[1].strip() for d in proyecto["dependencies"]
                   if d.replace(" ", "").startswith("velopack==")), "")
    bloqueo = tomllib.loads((RAIZ / "uv.lock").read_text(encoding="utf-8"))
    en_lock = next((p["version"] for p in bloqueo.get("package", []) if p["name"] == "velopack"), "")
    return fijada, en_lock


def notas_changelog(version: str) -> str:
    sys.path.insert(0, str(RAIZ / "src"))
    from anonimizador.novedades import notas_de  # solo lee el texto: sin dependencias

    return notas_de(version, (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8"))


def nota_descarga(version: str, firmado: bool) -> str:
    setup = f"`{TITULO}-{version}-Setup.exe`"
    if firmado:
        return f"**Descarga:** {setup}. Se instala sin administrador."
    return (f"**Descarga:** {setup}. Se instala sin administrador. Al no estar firmado aún, Windows puede "
            "avisar: «Más información» → «Ejecutar de todas formas».")


def texto_release(version: str, firmado: bool) -> str:
    notas = notas_changelog(version)
    if not notas:
        raise Fallo(f"CHANGELOG.md no tiene la sección «## [{version}]»")
    return f"{notas}\n\n\n{nota_descarga(version, firmado)}\n\n{POLITICA_FIRMA}\n"


def salida_actions(**valores: str) -> None:
    fichero = os.environ.get("GITHUB_OUTPUT")
    for clave, valor in valores.items():
        print(f"{clave}={valor}")
        if fichero:
            with open(fichero, "a", encoding="utf-8") as f:
                f.write(f"{clave}={valor}\n")


def comprobar(tag: str | None, version: str | None, exigir_notas: bool, repo: str | None) -> None:
    del_proyecto = version_pyproject()
    if tag is not None:
        if not tag.startswith("v") or not SEMVER.match(tag[1:]):
            raise Fallo(f"La etiqueta tiene que ser vX.Y.Z: {tag!r}")
        if tag[1:] != del_proyecto:
            raise Fallo(f"La etiqueta {tag} no coincide con la versión de pyproject.toml ({del_proyecto})")
        version = del_proyecto
    version = version or del_proyecto
    if not SEMVER.match(version):
        raise Fallo(f"La versión tiene que ser X.Y.Z: {version!r}")
    if not notas_changelog(version):
        mensaje = f"CHANGELOG.md no tiene la sección «## [{version}]»"
        if exigir_notas:
            raise Fallo(mensaje)
        print(f"::warning::{mensaje}: el ensayo sigue con --sin-notas")
    fijada, en_lock = version_velopack()
    if not fijada or fijada != en_lock:
        raise Fallo(f"velopack: pyproject.toml fija {fijada or '(nada)'} y uv.lock tiene {en_lock or '(nada)'}; "
                    "tienen que coincidir (y vpk es de esa misma versión)")
    publicada = "no"
    if repo:
        existente = release_existente(f"v{version}", repo)
        if existente and not existente["isDraft"]:
            publicada = "si"
            print(f"::warning::El Release v{version} ya está publicado: no se vuelve a compilar ni a subir. "
                  "Para cambiarlo, saca otra versión.")
    salida_actions(version=version, vpk=en_lock, notas="si" if notas_changelog(version) else "no",
                   publicada=publicada)


# ---------------------------------------------------------------- ficheros del Release

def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def leer_json(ruta: Path):
    try:
        return json.loads(ruta.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise Fallo(f"Falta {ruta.name} en {ruta.parent}") from None


def activos(version: str, carpeta: Path) -> list[Path]:
    """Los ficheros exactos que se suben para esa versión, comprobados contra los índices de vpk."""
    releases = leer_json(carpeta / "releases.win.json")["Assets"]
    assets = leer_json(carpeta / "assets.win.json")
    propios = [a for a in releases if a["Version"] == version]
    anteriores = {a["FileName"] for a in releases if a["Version"] != version}
    tipos = sorted(a["Type"] for a in propios)
    if "Full" not in tipos:
        raise Fallo(f"releases.win.json no tiene el paquete completo de la {version}")
    if tipos not in (["Full"], ["Delta", "Full"]):
        raise Fallo(f"releases.win.json tiene para la {version} paquetes inesperados: {tipos}")

    esperados: list[str] = []
    for a in propios:
        nombre = a["FileName"]
        if nombre != f"{PACK_ID}-{version}-{a['Type'].lower()}.nupkg":
            raise Fallo(f"Nombre de paquete inesperado en releases.win.json: {nombre}")
        ruta = carpeta / nombre
        if not ruta.is_file():
            raise Fallo(f"Falta {nombre}")
        if ruta.stat().st_size != a["Size"] or sha256(ruta) != a["SHA256"].lower():
            raise Fallo(f"{nombre} no cuadra con releases.win.json (tamaño o SHA-256)")
        esperados.append(nombre)

    # assets.win.json: el instalador (publicar.py lo renombra) y los mismos paquetes
    instalador = [x for x in assets if x["Type"] == "Installer"]
    paquetes = sorted(x["RelativeFileName"] for x in assets if x["Type"] != "Installer")
    if len(instalador) != 1 or paquetes != sorted(esperados):
        raise Fallo(f"assets.win.json no cuadra con releases.win.json: {assets}")
    setup = f"{TITULO}-{version}-Setup.exe"
    if not (carpeta / setup).is_file():
        raise Fallo(f"Falta {setup}")
    esperados += [setup, *INDICES]
    for nombre in INDICES:
        if not (carpeta / nombre).is_file():
            raise Fallo(f"Falta {nombre}")

    sobran = sorted(f.name for f in carpeta.iterdir()
                    if f.name not in esperados and f.name not in anteriores)
    if sobran:
        raise Fallo(f"En {carpeta} hay ficheros que no son de esta versión ni de las anteriores: {sobran}")
    return [carpeta / n for n in sorted(esperados)]


# ---------------------------------------------------------------- GitHub (con gh)

def gh(*args: str, capturar: bool = False) -> str:
    orden = ["gh", *args]
    print("»", " ".join(orden), flush=True)
    r = subprocess.run(orden, check=False, text=True, encoding="utf-8",
                       stdout=subprocess.PIPE if capturar else None, stderr=subprocess.PIPE)
    if r.returncode != 0:
        raise Fallo(f"gh {' '.join(args[:2])} ha fallado ({r.returncode}): {r.stderr.strip()}")
    return r.stdout or ""


def release_existente(tag: str, repo: str) -> dict | None:
    r = subprocess.run(["gh", "release", "view", tag, "-R", repo, "--json", "isDraft,assets,tagName"],
                       text=True, encoding="utf-8", capture_output=True, check=False)
    if r.returncode == 0:
        return json.loads(r.stdout)
    if "release not found" in r.stderr.lower():
        return None
    raise Fallo(f"No se ha podido consultar el Release {tag}: {r.stderr.strip()}")


def digest_remotos(release: dict) -> dict[str, str]:
    return {a["name"]: (a.get("digest") or "").removeprefix("sha256:").lower() for a in release["assets"]}


def comprobar_remotos(remotos: dict[str, str], locales: dict[str, str]) -> list[str]:
    """Las diferencias entre lo que hay en GitHub y lo de la carpeta (vacía si son idénticos)."""
    dif = [f"falta en GitHub: {n}" for n in sorted(locales.keys() - remotos.keys())]
    dif += [f"sobra en GitHub: {n}" for n in sorted(remotos.keys() - locales.keys())]
    dif += [f"distinto SHA-256: {n}" for n in sorted(locales.keys() & remotos.keys())
            if remotos[n] != locales[n]]
    return dif


def subir(version: str, carpeta: Path, repo: str, notas: Path, ensayo: bool) -> None:
    tag = f"v{version}"
    ficheros = activos(version, carpeta)
    locales = {f.name: sha256(f) for f in ficheros}
    existente = release_existente(tag, repo)
    if existente and not existente["isDraft"]:
        dif = comprobar_remotos(digest_remotos(existente), locales)
        if dif:
            raise Fallo(f"El Release {tag} ya está publicado y no coincide con esta compilación "
                        f"(no se toca un Release publicado): {'; '.join(dif)}")
        print(f"El Release {tag} ya está publicado con estos mismos ficheros: nada que hacer.")
        return
    if ensayo:
        print(f"Ensayo: se crearía el Release {tag} ({'borrador ya existente' if existente else 'nuevo'}) con:")
        for f in ficheros:
            print(f"  {f.name}  {locales[f.name]}")
        return

    titulo = f"{TITULO} {version}"
    if existente is None:
        gh("release", "create", tag, "-R", repo, "--draft", "--verify-tag", "--title", titulo,
           "--notes-file", str(notas))
    else:
        gh("release", "edit", tag, "-R", repo, "--title", titulo, "--notes-file", str(notas))
        for nombre in sorted(digest_remotos(existente).keys() - locales.keys()):
            gh("release", "delete-asset", tag, nombre, "-R", repo, "--yes")
    gh("release", "upload", tag, *map(str, ficheros), "-R", repo, "--clobber")

    subido = release_existente(tag, repo)
    if subido is None:
        raise Fallo(f"El Release {tag} no aparece tras subirlo")
    dif = comprobar_remotos(digest_remotos(subido), locales)
    if dif:
        raise Fallo(f"Lo subido al borrador {tag} no coincide (queda como borrador): {'; '.join(dif)}")
    gh("release", "edit", tag, "-R", repo, "--draft=false", "--latest")
    print(f"Publicado {tag}: {', '.join(locales)}")


# ---------------------------------------------------------------- órdenes

def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="orden", required=True)
    c = sub.add_parser("comprobar")
    c.add_argument("--tag", default=None, help="vX.Y.Z (la etiqueta que lanza la publicación)")
    c.add_argument("--version", default=None, help="sin --tag: la versión del ensayo (por defecto, la de pyproject)")
    c.add_argument("--repo", default=None, help="cuenta/repo: mira además si ese Release ya está publicado")
    n = sub.add_parser("notas")
    n.add_argument("--version", required=True)
    n.add_argument("--salida", type=Path, required=True)
    n.add_argument("--firmado", action="store_true")
    a = sub.add_parser("activos")
    a.add_argument("--version", required=True)
    a.add_argument("--carpeta", type=Path, required=True)
    s = sub.add_parser("subir")
    s.add_argument("--version", required=True)
    s.add_argument("--carpeta", type=Path, required=True)
    s.add_argument("--repo", required=True, help="cuenta/repo")
    s.add_argument("--notas", type=Path, required=True)
    s.add_argument("--ensayo", action="store_true", help="solo dice lo que haría")
    args = p.parse_args(argv)

    try:
        if args.orden == "comprobar":
            comprobar(args.tag, args.version, exigir_notas=args.tag is not None, repo=args.repo)
        elif args.orden == "notas":
            args.salida.write_text(texto_release(args.version, args.firmado), encoding="utf-8", newline="\n")
            print(args.salida.read_text(encoding="utf-8"))
        elif args.orden == "activos":
            for f in activos(args.version, args.carpeta):
                print(f"{f.name}  {f.stat().st_size}  {sha256(f)}")
        elif args.orden == "subir":
            subir(args.version, args.carpeta, args.repo, args.notas, args.ensayo)
    except Fallo as e:
        print(f"::error::{e}" if os.environ.get("GITHUB_ACTIONS") else f"ERROR: {e}", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
