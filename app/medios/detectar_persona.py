"""Dónde está la persona en cada momento.  python detectar_persona.py ffmpeg video modelo salida.json ancho alto

Se ejecuta con el entorno de detección (OpenCV y el detector de caras YuNet). Todo ocurre en este equipo. Detecta la
cara y calcula hombros, pecho y cintura a partir de sus proporciones. Las medidas van en fracciones (0-1) del cuadro.
Los fotogramas los entrega ffmpeg, así que las rutas con tildes no dan problemas.
"""
import json
import os
import subprocess
import sys

import cv2
import numpy as np

CADA = 0.2            # segundos entre muestras
LADO = 360            # ancho al que se analiza
SEGURIDAD = 0.7       # confianza mínima de una cara
CARA_MINIMA = 0.055   # ancho de cara (fracción del cuadro) por debajo del cual se ignora: no es quien habla


def medir(cara, ancho, alto):
    """De la caja de la cara (x, y, ancho, alto en píxeles) a cabeza, hombros, pecho, cintura y cuerpo."""
    x, y, w, h = cara
    cx, barbilla = x + w / 2, y + h
    cabeza = [cx - 0.72 * w, y - 0.28 * h, cx + 0.72 * w, barbilla]          # con pelo y orejas
    medio_hombro = 1.3 * w
    hombro_y = barbilla + 0.42 * h
    pecho, cintura = barbilla + 1.0 * h, barbilla + 2.0 * h
    n = lambda v, t: round(max(0.0, min(1.0, v / t)), 4)
    return {"cabeza": [n(cabeza[0], ancho), n(cabeza[1], alto), n(cabeza[2], ancho), n(cabeza[3], alto)],
            "hombros": [n(cx - medio_hombro, ancho), n(cx + medio_hombro, ancho), n(hombro_y, alto)],
            "pecho": [n(cx, ancho), n(pecho, alto)],
            "cintura": [n(cx, ancho), n(cintura, alto)],
            "cuerpo": [n(cx - 1.5 * w, ancho), n(cabeza[1], alto), n(cx + 1.5 * w, ancho), 1.0]}


def elegir(caras, anterior):
    """La cara de quien habla: la más grande, dando ventaja a la que sigue donde estaba."""
    def puntos(c):
        x, y, w, h = c[:4]
        cerca = 1.0
        if anterior is not None:
            ax, ay, aw, ah = anterior
            if abs((x + w / 2) - (ax + aw / 2)) < aw and abs((y + h / 2) - (ay + ah / 2)) < ah:
                cerca = 1.6
        return w * h * c[-1] * cerca

    return max(caras, key=puntos)


def main():
    ffmpeg, video, modelo, salida, ancho, alto = sys.argv[1:7]
    ancho, alto = int(ancho), int(alto)
    w = min(LADO, ancho) // 2 * 2
    h = round(alto * w / ancho / 2) * 2
    with open(modelo, "rb") as f:
        pesos = np.frombuffer(f.read(), np.uint8)
    detector = cv2.FaceDetectorYN.create("onnx", pesos, np.empty(0, np.uint8), (w, h), SEGURIDAD, 0.3, 50)
    p = subprocess.Popen([ffmpeg, "-v", "error", "-nostdin", "-i", video, "-vf", f"fps={1 / CADA},scale={w}:{h}", "-f", "rawvideo",
                          "-pix_fmt", "bgr24", "pipe:1"], stdout=subprocess.PIPE)
    muestras, anterior, n = [], None, w * h * 3
    while True:
        crudo = p.stdout.read(n)
        if len(crudo) < n:
            break
        _, caras = detector.detect(np.frombuffer(crudo, np.uint8).reshape(h, w, 3))
        t = round(len(muestras) * CADA, 3)
        caras = [c for c in (caras if caras is not None else []) if c[2] >= CARA_MINIMA * w]
        if caras:
            anterior = [float(v) for v in elegir(caras, anterior)[:4]]
            muestras.append({"t": t, **medir(anterior, w, h)})
        else:
            muestras.append({"t": t})
    p.wait()
    if p.returncode != 0 or not muestras:
        raise SystemExit("ffmpeg no pudo leer el video")
    with open(salida + ".part", "w", encoding="utf-8") as f:
        json.dump({"cada": CADA, "ancho": ancho, "alto": alto, "muestras": muestras}, f)
    os.replace(salida + ".part", salida)
    print(f"persona detectada en {sum('cabeza' in m for m in muestras)} de {len(muestras)} momentos")


if __name__ == "__main__":
    main()
