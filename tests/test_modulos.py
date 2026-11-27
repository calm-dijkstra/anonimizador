"""Módulos de la edición: de dónde salen los activos y cuándo un módulo cuenta como presente."""

from __future__ import annotations

import json
import sys
from types import ModuleType

import pytest

from anonimizador import modulos
from anonimizador.lanzador import argumentos
from anonimizador.modulos import Modulo, activos, elegidos


def _edicion(tmp_path, ids):
    f = tmp_path / "edicion.json"
    f.write_text(json.dumps({"edicion": "prueba", "modulos": ids}), encoding="utf-8")
    return f


@pytest.fixture
def tablas(monkeypatch):
    """Pone un `anonimizador.tablas` falso con DISPONIBLE = valor; tablas(None): no se puede importar."""
    def poner(disponible):
        if disponible is None:
            monkeypatch.setitem(sys.modules, "anonimizador.tablas", None)   # import -> ImportError
            return
        m = ModuleType("anonimizador.tablas")
        m.DISPONIBLE = disponible
        monkeypatch.setitem(sys.modules, "anonimizador.tablas", m)
    return poner


def test_orden_opcion_luego_edicion_luego_todos(tmp_path):
    edicion = _edicion(tmp_path, ["documentos"])
    assert elegidos("tablas, Documentos", edicion) == ["tablas", "documentos"]   # la opción manda
    assert elegidos(None, edicion) == ["documentos"]                            # luego el edicion.json
    assert elegidos("", edicion) == ["documentos"]
    assert elegidos(None, tmp_path / "no-existe.json") == list(modulos.IDS)       # si no, todos


def test_edicion_json_raro(tmp_path):
    assert elegidos(None, _edicion(tmp_path, ["documentos", "otro"])) == ["documentos"]
    roto = tmp_path / "roto.json"
    roto.write_text("{no es json", encoding="utf-8")
    assert elegidos(None, roto) == list(modulos.IDS)   # como sin él: lo que no va en el paquete no se importa


def test_opcion_con_un_modulo_que_no_existe(tmp_path):
    with pytest.raises(ValueError, match="hojas"):
        elegidos("documentos,hojas", tmp_path / "no-existe.json")


def test_documentos_siempre_presente():
    assert Modulo("documentos", "Documentos", (".docx",)).presente()


@pytest.mark.parametrize("disponible, presente", [(True, True), (False, False), ("si", False), (None, False)])
def test_tablas_solo_si_se_importa_y_se_declara_disponible(tablas, tmp_path, disponible, presente):
    tablas(disponible)
    ids = [m.id for m in activos(None, tmp_path / "no-existe.json")]
    assert ids == (["documentos", "tablas"] if presente else ["documentos"])


def test_sin_disponible_no_cuenta(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "anonimizador.tablas", ModuleType("anonimizador.tablas"))
    assert [m.id for m in activos(None, tmp_path / "no-existe.json")] == ["documentos"]


def test_un_modulo_pedido_pero_ausente_queda_inactivo(tablas, tmp_path):
    tablas(None)
    assert [m.id for m in activos("documentos,tablas")] == ["documentos"]
    tablas(True)
    assert [m.id for m in activos(None, _edicion(tmp_path, ["documentos"]))] == ["documentos"]
    assert [m.id for m in activos("tablas")] == ["tablas"]


def test_tablas_abre_csv():
    t = next(m for m in modulos.TODOS if m.id == "tablas")
    assert t.extensiones == (".csv",) and t.paquete == "anonimizador.tablas"
    assert t.a_dict() == {"id": "tablas", "nombre": "Tablas", "extensiones": [".csv"]}


def test_lanzador_acepta_modulos(capsys):
    o = argumentos(["--preview", "--puerto", "8471", "--modulos", "documentos,tablas"])
    assert o.preview and o.modulos == "documentos,tablas"
    assert argumentos([]).modulos is None
    with pytest.raises(SystemExit):
        argumentos(["--modulos", "documentos,hojas"])
    assert "hojas" in capsys.readouterr().err
