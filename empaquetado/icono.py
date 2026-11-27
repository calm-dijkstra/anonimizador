"""Regenera empaquetado/Anonimizador.ico a partir de src/anonimizador/web/icono.svg (dibujado a mano).

Necesita Pillow, que no es dependencia del proyecto: se corre con un Python que lo tenga.
    python empaquetado/icono.py empaquetado/Anonimizador.ico
Solo hace falta si cambia el icono; el .ico ya está en el repo.
"""
import sys
from PIL import Image, ImageDraw
S = 32 * 32  # supermuestreo
k = S / 32
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle([0, 0, S - 1, S - 1], radius=7 * k, fill="#2f6f5e")
d.rounded_rectangle([8 * k, 14 * k, 24 * k, 26 * k], radius=2.5 * k, fill="#ffffff")
w = 2.6 * k
r = 5 * k
cx, cy = 16 * k, 11 * k
# arco superior (semicirculo) + dos patas verticales, trazo de 2.6
d.arc([cx - r - w / 2, cy - r - w / 2, cx + r + w / 2, cy + r + w / 2], 180, 360, fill="#ffffff", width=int(w))
d.rectangle([11 * k - w / 2, 11 * k, 11 * k + w / 2, 14.5 * k], fill="#ffffff")
d.rectangle([21 * k - w / 2, 11 * k, 21 * k + w / 2, 14.5 * k], fill="#ffffff")
base = img.resize((256, 256), Image.LANCZOS)
base.save(sys.argv[1], sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
