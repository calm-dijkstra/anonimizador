"""«Función personalizada» de las columnas de cifras: f(x) = x * k + 12.

Un analizador propio y cerrado, sin eval ni nada de Python: solo números, x (la cifra), k (un
número secreto de la columna), + − × ÷ ^ (también * / -), paréntesis y round(), abs(), min(),
max(). Cualquier otra cosa es un error con su explicación en castellano (los mismos mensajes que
la maqueta).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Callable

FUNCIONES = ("round", "abs", "min", "max")
LARGO_MAX = 200
PROFUNDIDAD_MAX = 20
_RE_TOKEN = re.compile(r"\s*(?:(\d+(?:\.\d+)?)|([a-zA-Záéíóú_]+)|([-+*/^×÷−(),]))")
_OPS = {"×": "*", "÷": "/", "−": "-"}


class ErrorExpresion(ValueError):
    pass


@dataclass
class Expresion:
    texto: str
    arbol: tuple
    usa_x: bool        # si no, todas las cifras saldrían iguales
    invertible: bool   # x sale una vez y solo pasa por + − × ÷ con números: se puede deshacer

    def __call__(self, x: float, k: float) -> float:
        """El resultado, o nan si no se puede calcular (división por cero, desbordamiento…)."""
        try:
            y = _evaluar(self.arbol, x, k)
        except (ZeroDivisionError, OverflowError, ValueError):
            return math.nan
        return y if math.isfinite(y) else math.nan

    @property
    def aviso(self) -> str | None:
        return None if self.usa_x else "No usa x: todas las cifras saldrán iguales."


def analizar(src: str) -> Expresion:
    """Lee la cuenta. ErrorExpresion con el motivo si no se entiende."""
    if src is None or not str(src).strip():
        raise ErrorExpresion("Escribe una cuenta con x.")
    src = str(src)
    if len(src) > LARGO_MAX:
        raise ErrorExpresion(f"La cuenta es demasiado larga (más de {LARGO_MAX} caracteres).")
    if re.search(r"\d,\d", src) and not re.search(r"(?i)(min|max)\s*\(", src):
        raise ErrorExpresion("Los decimales van con punto: 1.5, no 1,5.")
    toks: list[tuple[str, object, int, int]] = []   # (clase, valor, inicio, fin)
    pos = 0
    while pos < len(src):
        if not src[pos:].strip():
            break
        m = _RE_TOKEN.match(src, pos)
        if not m:
            ini = pos + (len(src[pos:]) - len(src[pos:].lstrip()))
            raise ErrorExpresion(f"No entiendo «{src[max(0, ini - 3):ini + 1].strip()}»")
        fin = m.end()
        texto = m.group(1) or m.group(2) or m.group(3)
        ini = fin - len(texto)
        if m.group(1):
            toks.append(("num", float(m.group(1)), ini, fin))
        elif m.group(2):
            w = m.group(2).lower()
            if w not in ("x", "k") + FUNCIONES:
                raise ErrorExpresion(f"No conozco «{m.group(2)}». Vale x, k, round, abs, min, max.")
            toks.append((w if w in ("x", "k") else "fn", w, ini, fin))
        else:
            toks.append(("op", _OPS.get(m.group(3), m.group(3)), ini, fin))
        pos = fin
    if not toks:
        raise ErrorExpresion("Escribe una cuenta con x.")
    nivel = 0
    for tk in toks:
        nivel += (tk[1] == "(") - (tk[1] == ")") if tk[0] == "op" else 0
        if nivel > PROFUNDIDAD_MAX:
            raise ErrorExpresion("La cuenta tiene demasiados paréntesis.")
    p = _Parser(src, toks)
    try:
        arbol = p.expr()
        if p.i < len(toks):
            p.mal(toks[p.i])
    except RecursionError:
        raise ErrorExpresion("La cuenta tiene demasiados paréntesis.") from None
    nx = _cuenta_x(arbol)
    return Expresion(src, arbol, nx > 0, nx == 1 and _camino(arbol))


class _Parser:
    def __init__(self, src: str, toks: list):
        self.src, self.toks, self.i = src, toks, 0

    def mal(self, tk) -> None:
        if tk is None:
            raise ErrorExpresion("Falta algo al final.")
        desde = self.toks[max(0, self.i - 2)] if self.toks else tk
        raise ErrorExpresion(f"No entiendo «{self.src[desde[2]:tk[3]].strip()}»")

    def es(self, v: str) -> bool:
        return self.i < len(self.toks) and self.toks[self.i][0] == "op" and self.toks[self.i][1] == v

    def cerrar(self) -> None:
        if not self.es(")"):
            if self.i >= len(self.toks):
                raise ErrorExpresion("Falta cerrar un paréntesis.")
            self.mal(self.toks[self.i])
        self.i += 1

    def expr(self) -> tuple:
        a = self.term()
        while self.es("+") or self.es("-"):
            o = self.toks[self.i][1]
            self.i += 1
            a = ("op", o, a, self.term())
        return a

    def term(self) -> tuple:
        a = self.unario()
        while self.es("*") or self.es("/"):
            o = self.toks[self.i][1]
            self.i += 1
            a = ("op", o, a, self.unario())
        return a

    def unario(self) -> tuple:
        if self.es("-"):
            self.i += 1
            return ("neg", self.unario())
        if self.es("+"):
            self.i += 1
            return self.unario()
        return self.potencia()

    def potencia(self) -> tuple:
        a = self.prim()
        if self.es("^"):
            self.i += 1
            return ("op", "^", a, self.unario())
        return a

    def prim(self) -> tuple:
        if self.i >= len(self.toks):
            self.mal(None)
        tk = self.toks[self.i]
        if tk[0] == "num":
            self.i += 1
            return ("num", tk[1])
        if tk[0] in ("x", "k"):
            self.i += 1
            return (tk[0],)
        if tk[0] == "fn":
            self.i += 1
            if not self.es("("):
                self.mal(self.toks[self.i] if self.i < len(self.toks) else tk)
            self.i += 1
            args = [self.expr()]
            while self.es(","):
                self.i += 1
                args.append(self.expr())
            self.cerrar()
            uno = tk[1] in ("round", "abs")
            if (len(args) != 1) if uno else (len(args) < 2):
                raise ErrorExpresion(f"{tk[1]}() lleva {'un valor' if uno else 'dos valores o más'}.")
            return ("fn", tk[1], tuple(args))
        if self.es("("):
            self.i += 1
            a = self.expr()
            self.cerrar()
            return a
        self.mal(tk)
        raise AssertionError  # mal() siempre lanza


_FN: dict[str, Callable] = {
    "round": lambda a: float(math.floor(a[0] + 0.5)),   # como Math.round de la maqueta
    "abs": lambda a: abs(a[0]),
    "min": lambda a: min(a),
    "max": lambda a: max(a),
}


def _evaluar(n: tuple, x: float, k: float) -> float:
    t = n[0]
    if t == "num":
        return n[1]
    if t == "x":
        return float(x)
    if t == "k":
        return float(k)
    if t == "neg":
        return -_evaluar(n[1], x, k)
    if t == "fn":
        return _FN[n[1]]([_evaluar(a, x, k) for a in n[2]])
    a, b = _evaluar(n[2], x, k), _evaluar(n[3], x, k)
    o = n[1]
    if o == "+":
        return a + b
    if o == "-":
        return a - b
    if o == "*":
        return a * b
    if o == "/":
        return a / b
    return math.pow(a, b)


def _cuenta_x(n: tuple) -> int:
    t = n[0]
    if t == "x":
        return 1
    if t == "neg":
        return _cuenta_x(n[1])
    if t == "op":
        return _cuenta_x(n[2]) + _cuenta_x(n[3])
    if t == "fn":
        return sum(_cuenta_x(a) for a in n[2])
    return 0


def _camino(n: tuple) -> bool:
    t = n[0]
    if t == "x":
        return True
    if t == "neg":
        return _camino(n[1])
    if t == "op" and n[1] != "^":
        return _camino(n[2] if _cuenta_x(n[2]) else n[3])
    return False
