"""Función personalizada f(x): cuentas válidas, errores en castellano y que no se pueda colar nada."""

from __future__ import annotations

import math

import pytest

from anonimizador.tablas import probar_funcion
from anonimizador.tablas.expresion import ErrorExpresion, analizar


@pytest.mark.parametrize("src,x,k,y", [
    ("x * k + 12", 2, 1.5, 15),
    ("x × 2 − 1", 3, 0, 5),
    ("x ÷ 4", 10, 0, 2.5),
    ("-x + 1", 3, 0, -2),
    ("2 ^ 3 ^ 2", 0, 0, 512),           # la potencia va de derecha a izquierda
    ("-2 ^ 2", 0, 0, -4),
    ("(x + 1) * (x - 1)", 3, 0, 8),
    ("round(x * 1.5)", 3, 0, 5),        # 4.5 -> 5, como Math.round
    ("abs(x - 10)", 3, 0, 7),
    ("min(x, 5, 2)", 9, 0, 2),
    ("max(x, k)", 1, 7, 7),
    ("ROUND(x)", 2.4, 0, 2),
    ("12", 99, 0, 12),
])
def test_cuentas(src, x, k, y):
    assert analizar(src)(x, k) == pytest.approx(y)


@pytest.mark.parametrize("src,msg", [
    ("", "Escribe una cuenta con x."),
    ("   ", "Escribe una cuenta con x."),
    ("x * 1,5", "Los decimales van con punto: 1.5, no 1,5."),
    ("x + y", "No conozco «y». Vale x, k, round, abs, min, max."),
    ("x +", "Falta algo al final."),
    ("(x + 1", "Falta cerrar un paréntesis."),
    ("round(x, 2)", "round() lleva un valor."),
    ("max(x)", "max() lleva dos valores o más."),
    ("x $ 2", "No entiendo «x $»"),
    ("x x", "No entiendo «x x»"),
])
def test_errores(src, msg):
    with pytest.raises(ErrorExpresion) as e:
        analizar(src)
    assert str(e.value) == msg


@pytest.mark.parametrize("src", [
    "__import__('os').system('dir')", "x.__class__", "().__class__", "eval('1')", "open('a')", "x[0]",
    "lambda: 1", "x if x else 1", "x; 1", "1e309", "x ** 2", "abs.__name__", "'texto'", "x == 1",
])
def test_nada_de_python(src):
    with pytest.raises(ErrorExpresion):
        analizar(src)


def test_min_max_con_coma_entre_argumentos_si_vale():
    assert analizar("min(x,1)")(5, 0) == 1


def test_no_calculable_da_nan():
    assert math.isnan(analizar("x / 0")(1, 0))
    assert math.isnan(analizar("(0 - x) ^ 0.5")(4, 0))
    assert math.isnan(analizar("x ^ 9999")(10, 0))


def test_demasiado_larga_o_anidada():
    with pytest.raises(ErrorExpresion):
        analizar("x+" * 150 + "1")
    with pytest.raises(ErrorExpresion):
        analizar("(" * 99 + "x" + ")" * 99)


def test_avisos_y_si_se_puede_deshacer():
    assert analizar("12").aviso == "No usa x: todas las cifras saldrán iguales."
    assert analizar("x * k + 12").invertible
    assert not analizar("round(x)").invertible
    assert not analizar("x * x").invertible
    assert not analizar("x ^ 2").invertible
    assert probar_funcion("x + y") == {"ok": False, "error": "No conozco «y». Vale x, k, round, abs, min, max."}
    assert probar_funcion("x * 2")["ok"]
