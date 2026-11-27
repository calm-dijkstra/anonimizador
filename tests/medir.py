"""Mide recall y precisión de ``detectar`` sobre los informes de tests/ejemplos.

    uv run python tests/medir.py [-v]

- Esperado: cada cadena de ``*.esperado.json`` marca todas sus apariciones (palabra completa)
  en el texto; las cadenas contenidas en otra más larga ya marcada no cuentan dos veces.
- Recall por tipo esperado: aparición cubierta entera (todos sus caracteres alfanuméricos
  quedan dentro de algún hallazgo, del tipo que sea: lo que importa es que se tape). Se da
  también el recall con el tipo correcto.
- Precisión por tipo detectado: hallazgos que se solapan con alguna aparición esperada.
- Agrupación: pares «mismas» deben compartir dato; pares «distintas» no.
"""

from __future__ import annotations

import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ.parent / "src"))

from anonimizador.nucleo import cargar_motor, detectar  # noqa: E402

EJEMPLOS = RAIZ / "ejemplos"


def apariciones_esperadas(texto: str, datos: list[list[str]]):
    ocupado = [False] * len(texto)
    out = []
    for cadena, tipo in sorted(datos, key=lambda d: -len(d[0])):
        for m in re.finditer(rf"(?<![\w]){re.escape(cadena)}(?![\w])", texto):
            if any(ocupado[m.start():m.end()]):
                continue
            for k in range(m.start(), m.end()):
                ocupado[k] = True
            out.append((m.start(), m.end(), tipo, cadena))
    return out


def medir(verboso: bool = False, patron: str = "*.txt") -> dict:
    t0 = time.perf_counter()
    cargar_motor()
    t_carga = time.perf_counter() - t0
    rec = defaultdict(lambda: [0, 0, 0])  # tipo -> [cubiertas, con tipo correcto, total]
    prec = defaultdict(lambda: [0, 0])  # tipo -> [correctos, total]
    grupos_ok = grupos_total = 0
    tiempos = []
    fallos = []
    for txt in sorted(EJEMPLOS.glob(patron)):
        texto = txt.read_text(encoding="utf-8")
        esperado = json.loads(txt.with_suffix("").with_suffix(".esperado.json").read_text(encoding="utf-8"))
        t1 = time.perf_counter()
        hallazgos, datos = detectar(texto)
        tiempos.append(time.perf_counter() - t1)
        cubierto = [None] * len(texto)
        for h in hallazgos:
            for k in range(h.inicio, h.fin):
                cubierto[k] = h.tipo
        esp = apariciones_esperadas(texto, esperado["datos"])
        for ini, fin, tipo, cadena in esp:
            alnum = [k for k in range(ini, fin) if texto[k].isalnum()]
            ok = all(cubierto[k] for k in alnum)
            ok_tipo = all(cubierto[k] == tipo for k in alnum)
            rec[tipo][0] += ok
            rec[tipo][1] += ok_tipo
            rec[tipo][2] += 1
            if not ok:
                fallos.append(f"  {txt.name}: NO TAPADO {tipo} «{cadena}»")
            elif not ok_tipo and verboso:
                tipos = {cubierto[k] for k in alnum}
                fallos.append(f"  {txt.name}: tipo {tipos} en vez de {tipo} «{cadena}»")
        for h in hallazgos:
            bien = any(h.inicio < fin and ini < h.fin for ini, fin, _, _ in esp)
            prec[h.tipo][0] += bien
            prec[h.tipo][1] += 1
            if not bien:
                fallos.append(f"  {txt.name}: FALSO POSITIVO {h.tipo} «{h.texto}»")
        # forma → datos de los hallazgos que la contienen («RUIZ PEREA» va dentro de «RUIZ PEREA, M.ª Carmen»)
        id_de = defaultdict(set)
        formas = {v for g in esperado.get("mismas", []) for v in g} | {v for g in esperado.get("distintas", []) for v in g}
        for h in hallazgos:
            id_de[h.texto].add(h.dato_id)
        for f in formas - set(id_de):
            for h in hallazgos:
                if re.search(rf"(?<![\w]){re.escape(f)}(?![\w])", h.texto):
                    id_de[f].add(h.dato_id)
        for grupo in esperado.get("mismas", []):
            ids = [id_de.get(v, set()) for v in grupo]
            ok = all(ids) and len(set.union(*ids)) == 1
            grupos_ok += ok
            grupos_total += 1
            if not ok:
                fallos.append(f"  {txt.name}: deberían ir juntos {grupo} → {ids}")
        for a, b in esperado.get("distintas", []):
            ok = not (id_de.get(a, set()) & id_de.get(b, set()))
            grupos_ok += ok
            grupos_total += 1
            if not ok:
                fallos.append(f"  {txt.name}: deberían ir separados {a} / {b}")
    print(f"Carga del modelo: {t_carga:.2f} s · análisis por informe: media {sum(tiempos) / len(tiempos):.3f} s, máx {max(tiempos):.3f} s")
    print()
    print(f"{'tipo':<11}{'recall':>9}{'(tipo ok)':>11}{'n':>5}   {'precisión':>9}{'n':>5}")
    tot_r = [0, 0, 0]
    tot_p = [0, 0]
    for tipo in sorted(set(rec) | set(prec)):
        r = rec.get(tipo, [0, 0, 0])
        p = prec.get(tipo, [0, 0])
        tot_r = [a + b for a, b in zip(tot_r, r)]
        tot_p = [a + b for a, b in zip(tot_p, p)]
        rs = f"{100 * r[0] / r[2]:.1f}%" if r[2] else "-"
        rt = f"{100 * r[1] / r[2]:.1f}%" if r[2] else "-"
        ps = f"{100 * p[0] / p[1]:.1f}%" if p[1] else "-"
        print(f"{tipo:<11}{rs:>9}{rt:>11}{r[2]:>5}   {ps:>9}{p[1]:>5}")
    print(f"{'TOTAL':<11}{100 * tot_r[0] / tot_r[2]:>8.1f}%{100 * tot_r[1] / tot_r[2]:>10.1f}%{tot_r[2]:>5}   {100 * tot_p[0] / tot_p[1]:>8.1f}%{tot_p[1]:>5}")
    print(f"Agrupación de personas: {grupos_ok}/{grupos_total} comprobaciones bien")
    if fallos:
        print("\nFallos:")
        print("\n".join(fallos))
    return {"recall": rec, "precision": prec, "grupos": (grupos_ok, grupos_total), "carga": t_carga, "tiempos": tiempos}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    medir(verboso="-v" in sys.argv, patron=args[0] if args else "*.txt")
