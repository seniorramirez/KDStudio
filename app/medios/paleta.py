"""Los colores que más se repiten en unas imágenes.  python paleta.py imagen1.jpg imagen2.jpg …

Escribe por la salida [{"color": "#RRGGBB", "peso": 0.0-1.0}], de más a menos presente. Cada imagen pesa lo mismo.
"""
import json
import sys

from PIL import Image

MAXIMO = 14
CERCA = 28          # distancia por debajo de la cual dos colores se cuentan como el mismo


def colores(ruta):
    with Image.open(ruta) as original:
        im = original.convert("RGB")
    im.thumbnail((200, 200))
    reducida = im.quantize(colors=10, method=Image.Quantize.MEDIANCUT)
    paleta, total = reducida.getpalette(), im.width * im.height
    return [(tuple(paleta[i * 3:i * 3 + 3]), n / total) for n, i in reducida.getcolors()]


def juntar(rutas):
    grupos, leidas = [], 0
    for ruta in rutas:
        try:
            propios = colores(ruta)
        except OSError:
            continue
        leidas += 1
        for color, peso in sorted(propios, key=lambda x: -x[1]):
            for g in grupos:
                if sum((a - b) ** 2 for a, b in zip(g[0], color)) ** 0.5 < CERCA:
                    g[1] += peso
                    break
            else:
                grupos.append([color, peso])
    grupos.sort(key=lambda g: -g[1])
    return [{"color": "#%02X%02X%02X" % g[0], "peso": round(g[1] / leidas, 3)} for g in grupos[:MAXIMO]]


if __name__ == "__main__":
    print(json.dumps(juntar(sys.argv[1:])))
