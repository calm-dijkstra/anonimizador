from pathlib import Path

_VERSION_EMPAQUETADA = Path(__file__).resolve().parent / "version.txt"  # la escribe empaquetar.spec


def version() -> str:
    """La versión del programa: la del paquete (version.txt) o, en desarrollo, la de pyproject.toml."""
    try:
        return _VERSION_EMPAQUETADA.read_text(encoding="utf-8").strip()
    except OSError:
        pass
    try:
        from importlib.metadata import version as version_instalada

        return version_instalada("anonimizador")
    except Exception:  # noqa: BLE001
        return ""


def main() -> None:
    from .lanzador import main as lanzar

    lanzar()
