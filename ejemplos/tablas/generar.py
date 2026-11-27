"""Genera los dos CSV de ejemplo del módulo de tablas, con datos totalmente inventados.

    uv run python ejemplos/tablas/generar.py [--salida CARPETA] [--filas-horas N] [--filas-pedidos N]

Deja en la carpeta de salida (por defecto ejemplos/tablas/salida/, que git no sube):

- «horas por operación.csv»: 200.000 filas, separador «;», Windows-1252, una fila de título suelta
  encima de la cabecera, una columna sin nombre (D), filas de subtotal «Totales», códigos como
  PR-4417 y CC40210.00, operaciones «0412-C1 - PINTURA CAJAS» y horas con punto decimal.
- «pedidos a proveedores.csv»: 12.430 filas, separador «;», UTF-8: PED-2025-000123, fechas (con
  algún número de serie de Excel), empresas inventadas con S.L./S.A. y CIF con control válido,
  personas inventadas con su correo, «1.234,56 €», «21 %», Sí/No y comentarios con nombres y
  teléfonos.

Ninguna empresa, cliente ni lugar es real: los nombres propios salen de listas inventadas aquí y
las personas combinan nombres de pila y apellidos corrientes al azar. Lo que no encaja a propósito
(PR-44A7, CC4021, «5,50», PED-25-0123, un CIF sin control…) está en unas pocas filas, como en la
maqueta.
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import date, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SALIDA = AQUI / "salida"

# Clientes y líneas de tren: nombres inventados
LUGARES = ["Lumen", "Valdoria", "Norvia", "Ostrela", "Quelmar", "Ultrevia", "Zarbena", "Isterra", "Galdora",
           "Merovia", "Tarsella", "Vorlinda", "Elbrana", "Corvenia", "Saltrena", "Pelvora", "Brisalta", "Calmora",
           "Dorvena", "Fendara", "Holvenia", "Lirsena", "Montrava", "Nevalia"]
VEHICULOS = ["Tranvía", "Metro", "Regional", "Cercanías", "Suburbano"]
AREAS = ["Acabado", "Estructura", "Montaje"]
VERBOS = {
    "Acabado": ["PINTURA", "LIJADO", "IMPRIMACION", "SELLADO", "PULIDO", "LIMPIEZA", "MASILLADO", "VINILADO"],
    "Estructura": ["SOLDADURA", "REPASO", "TALADRADO", "REMACHADO", "ENDEREZADO", "CORTE", "AJUSTE", "AMOLADO"],
    "Montaje": ["KITTING", "MONTAJE", "CABLEADO", "VERIFICACION", "CONEXIONADO", "INSPECCION", "PRUEBA", "FIJACION"],
}
OBJETOS = ["CAJAS", "TECHOS", "BASTIDOR", "BOGIES", "PUPITRE", "CORDONES", "PUERTAS", "TESTEROS", "BAJOS", "LATERALES",
           "ASIENTOS", "VENTANAS", "CABINA", "ENGANCHES", "FRENOS", "CLIMATIZACION", "PASILLOS", "SUELOS", "PANTOGRAFO",
           "CUADROS", "TUBERIAS", "ESCALONES"]
COLAS = ["KIT GRAL 1", "KIT GRAL 2", "LADO A", "LADO B", "FASE 1", "FASE 2", "COCHE M", "COCHE R"]

# Empresas inventadas: actividad + nombre hecho de sílabas
ACTIVIDADES = ["Talleres", "Suministros", "Fundiciones", "Electro", "Transportes", "Mecanizados", "Pinturas",
               "Montajes", "Componentes", "Recambios", "Aceros", "Plásticos", "Embalajes", "Logística"]
SILABAS_A = ["Al", "Ber", "Dor", "Gal", "Ir", "Lur", "Men", "Nar", "Or", "Sar", "Tel", "Ur", "Zal", "Bel", "Quir"]
SILABAS_B = ["bera", "dina", "goza", "lara", "mendi", "nova", "rieta", "solo", "tuna", "zarra", "vela", "rin", "dola"]
COMENTARIOS = [
    "Llamar a {p} antes del {d}, {t}", "Entrega parcial, falta un palé", "Factura duplicada, avisar a {p}",
    "Contacto nuevo: {t}", "Urgente: confirmar con almacén", "Pagar con la remesa del día {d}",
    "{p} pide adelantar la entrega", "Devolver {n} piezas, ver con {p}", "Precio revisado con {p}",
    "Pendiente de albarán", "Material defectuoso, devolver {n} unidades", "Confirmado por teléfono con {p} ({t})",
    "Retraso de {n} días según {p}", "Ver condiciones del pedido anterior",
]


def _cif(letra: str, rng: random.Random) -> str:
    # «00» delante: ningún código de provincia es 00, así que el CIF no puede ser de una empresa real
    siete = "00" + "".join(str(rng.randrange(10)) for _ in range(7))[2:]
    a = sum(int(siete[i]) for i in (1, 3, 5))
    b = sum(int(siete[i]) * 2 // 10 + int(siete[i]) * 2 % 10 for i in (0, 2, 4, 6))
    return letra + siete + str((10 - (a + b) % 10) % 10)


def _escribir(filas: list[list[str]], codificacion: str) -> bytes:
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerows(filas)
    return buf.getvalue().encode(codificacion)


def _personas(rng: random.Random, n: int) -> list[str]:
    sys.path.insert(0, str(AQUI.parents[1] / "src"))
    from anonimizador.nucleo.nombres import APELLIDOS, NOMBRES_F_SEUDO, NOMBRES_M_SEUDO, NOMBRES_SET, plegar
    nombres = [x for x in NOMBRES_F_SEUDO + NOMBRES_M_SEUDO if plegar(x) in NOMBRES_SET]
    apellidos = [a for a in APELLIDOS if " " not in a]
    vistos, out = set(), []
    while len(out) < n:
        p = f"{rng.choice(nombres)} {rng.choice(apellidos)}"
        if p not in vistos:
            vistos.add(p)
            out.append(p)
    return out


def horas(filas: int = 200_000, semilla: int = 1) -> bytes:
    rng = random.Random(semilla)
    codigos = rng.sample(range(1000, 10000), 64)
    descripciones = []
    for k in range(58):
        veh, lugar = VEHICULOS[k % len(VEHICULOS)], LUGARES[k % len(LUGARES)]
        a, b, c = rng.randint(2, 14), rng.randint(2, 8), rng.choice([4, 6, 8, 10])
        forma = k % 3
        txt = (f"({a}+{b}) x{c} {veh} {lugar}" if forma == 0 else f"{a}+{b} x{c} {veh} {lugar}" if forma == 1
               else f"x{c} {veh} {lugar}")
        descripciones.append(txt)
    proyectos = []
    for k, cod in enumerate(codigos):
        proyectos.append((rng.choice("AAAB"), str(rng.randint(1, 3)), f"PR-{cod}",
                          descripciones[k] if k < 58 else descripciones[rng.randrange(58)]))
    cecos = {area: [] for area in AREAS}
    usados = set()
    while sum(len(v) for v in cecos.values()) < 212:
        area = AREAS[len(usados) % 3]
        c = f"CC4{rng.randint(0, 9999):04d}.{rng.choice(['00', '00', '01', '02'])}"
        if c not in usados:
            usados.add(c)
            cecos[area].append(c)
    ops = {area: [] for area in AREAS}
    numeros = rng.sample(range(100, 10000), 1340)
    for k, num in enumerate(numeros):
        area = AREAS[k % 3]
        desc = f"{rng.choice(VERBOS[area])} {rng.choice(OBJETOS)}"
        if rng.random() < 0.25:
            desc += f" - {rng.choice(COLAS)}"
        cod = f"{num:04d}"
        if rng.random() < 0.3:
            cod += f"-C{rng.randint(1, 3)}"
            op = f"{cod} - {desc}"
        else:
            op = f"{cod}-{desc}"
        ops[area].append((op, rng.choice(cecos[area])))
    datos: list[list[str]] = []
    while len(datos) < filas:
        coche, unidad, proy, desc = rng.choice(proyectos)
        total_p = 0.0
        for area in rng.sample(AREAS, rng.randint(1, 3)):
            total_a = 0.0
            for op, ceco in rng.sample(ops[area], rng.randint(2, 6)):
                h = round(min(412.3, max(0.05, rng.lognormvariate(1.6, 1.0))), 2)
                total_a += h
                datos.append([coche, unidad, proy, desc, area, ceco, op, f"{h:.2f}"])
            datos.append([coche, unidad, proy, desc, area, "Totales", "Totales", f"{total_a:.2f}"])
            total_p += total_a
        datos.append([coche, unidad, proy, desc, "Totales", "Totales", "Totales", f"{total_p:.2f}"])
    datos = datos[:filas]
    # Lo que no encaja, a propósito y en pocas filas
    normales = [i for i, f in enumerate(datos) if f[5] != "Totales"]
    for i in rng.sample(normales, 4):
        datos[i][2] = "PR-44A7"
    for i in rng.sample(normales, 3):
        datos[i][2] = ""
    for i in rng.sample(normales, 2):
        datos[i][5] = "CC4021"
    for i in rng.sample(normales, 9):
        datos[i][6] = "REPASO GENERAL"
    for i in rng.sample(normales, 12):
        datos[i][6] = ""
    for i in rng.sample(normales, 6):
        datos[i][7] = datos[i][7].replace(".", ",")
    titulo = ["", "", "", "", "", "", "Indicadores", "Total ALL"]
    cabecera = ["Coche", "Unidad de Modelo", "Project code", "", "Área funcional de nivel 4", "CeCo",
                "Operación descriptiva", "Total ALL"]
    return _escribir([titulo, cabecera] + datos, "cp1252")


def pedidos(filas: int = 12_430, semilla: int = 2) -> bytes:
    rng = random.Random(semilla)
    nombres_emp = set()
    empresas = []
    while len(empresas) < 87:
        nom = f"{rng.choice(ACTIVIDADES)} {rng.choice(SILABAS_A)}{rng.choice(SILABAS_B)}"
        if nom in nombres_emp:
            continue
        nombres_emp.add(nom)
        sa = rng.random() < 0.35
        empresas.append((f"{nom} {'S.A.' if sa else 'S.L.'}", _cif("A" if sa else "B", rng), nom))
    personas = _personas(rng, 112)
    de_empresa = {}
    for k, p in enumerate(personas):
        de_empresa[p] = empresas[k] if k < 87 else empresas[rng.randrange(87)]
    from unicodedata import category, normalize

    def slug(s: str, sep: str) -> str:
        s = "".join(c for c in normalize("NFD", s) if category(c) != "Mn").lower()
        return sep.join(w for w in "".join(c if c.isalnum() else " " for c in s).split())

    # dominios bajo example.com (RFC 2606): no pueden ser de nadie
    correo = {p: f"{slug(p, '.')}@{slug(de_empresa[p][2], '-')}.example.com" for p in personas}
    dias = []
    d = date(2025, 1, 2)
    while len(dias) < 240:
        if d.weekday() < 5:
            dias.append(d)
        d += timedelta(days=1)
    datos = []
    for k in range(filas):
        p = rng.choice(personas)
        emp, cif, _ = de_empresa[p]
        dia = dias[min(len(dias) - 1, k * len(dias) // filas)]
        fecha = str((dia - date(1899, 12, 30)).days) if rng.random() < 0.01 else dia.strftime("%d/%m/%Y")
        imp = round(min(48900.0, max(12.0, rng.lognormvariate(6.5, 1.4))), 2)
        ent, dec = f"{imp:.2f}".split(".")
        importe = f"{int(ent):,}".replace(",", ".") + f",{dec} €"
        iva = rng.choices(["21 %", "10 %", "4 %"], [87.5, 9.7, 2.8])[0]
        pagado = "Sí" if rng.random() < 0.73 else "No"
        com = ""
        if rng.random() < 0.42:
            otro = rng.choice([q for q in personas if de_empresa[q][0] == emp] or [p])
            # 75x-79x: rango que el Plan Nacional de Numeración aún no ha atribuido (reserva para móviles)
            a = rng.randint(0, 99)
            tel = f"7{5 + a % 5}{a // 10} {rng.randint(0, 99):02d} {rng.randint(0, 99):02d} {rng.randint(0, 99):02d}"
            com = rng.choice(COMENTARIOS).format(p=otro, d=rng.randint(1, 28), t=tel, n=rng.randint(2, 12))
        datos.append([f"PED-2025-{123 + k:06d}", fecha, emp, cif, p, correo[p], importe, iva, pagado, com])
    for i in rng.sample(range(filas), min(10, filas)):
        datos[i][0] = f"PED-25-{int(datos[i][0][-6:]):04d}"
    for i in rng.sample(range(filas), min(5, filas)):
        datos[i][3] = datos[i][3][:8]
    cabecera = ["Nº pedido", "Fecha", "Proveedor", "CIF", "Responsable", "Correo", "Importe", "IVA", "Pagado",
                "Comentario"]
    return _escribir([cabecera] + datos, "utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--salida", type=Path, default=SALIDA)
    ap.add_argument("--filas-horas", type=int, default=200_000)
    ap.add_argument("--filas-pedidos", type=int, default=12_430)
    o = ap.parse_args()
    o.salida.mkdir(parents=True, exist_ok=True)
    (o.salida / "horas por operación.csv").write_bytes(horas(o.filas_horas))
    (o.salida / "pedidos a proveedores.csv").write_bytes(pedidos(o.filas_pedidos))
    print(f"Hecho: {o.salida}")


if __name__ == "__main__":
    main()
