"""Recorta a la persona del fondo, para poder poner cosas detrás de ella.

  python recortar_persona.py video <ffmpeg> <video> <modelo> <salida.mkv> <ancho> <alto> <fps> <fotogramas> <tramos.json>
  python recortar_persona.py foto  <imagen> <modelo> <salida.png>

Usa Robust Video Matting con torch, entero en este equipo. La salida es la máscara en gris: blanco = persona.
En video solo calcula los tramos pedidos (el resto queda en negro), a un ancho de 540 píxeles.
"""
import json
import os
import subprocess
import sys
import warnings

warnings.filterwarnings("ignore")

import numpy as np          # noqa: E402
import torch                # noqa: E402
from PIL import Image       # noqa: E402

LADO = 540                  # ancho al que se recorta
PROPORCION = 0.4            # reducción interna del modelo
ANTES = 0.35                # segundos previos para que el modelo se asiente


class Recorte:
    def __init__(self, modelo):
        torch.set_grad_enabled(False)
        with open(modelo, "rb") as f:                       # abre bien rutas con tildes
            self.red = torch.jit.load(f, map_location="cpu").eval()
        self.olvidar()

    def olvidar(self):
        self.memoria = [None] * 4

    def mascara(self, rgb):
        x = torch.from_numpy(rgb.copy()).permute(2, 0, 1)[None].float() / 255
        _, alfa, *self.memoria = self.red(x, *self.memoria, PROPORCION)
        # se limpia el velo casi transparente del fondo y se refuerza el interior
        return (((alfa[0, 0] - 0.04) / 0.9).clamp(0, 1) * 255).round().byte().numpy()


def foto(imagen, modelo, salida):
    im = Image.open(imagen).convert("RGB")
    w = min(LADO, im.width) // 2 * 2
    h = round(im.height * w / im.width / 2) * 2
    rgb = np.asarray(im.resize((w, h), Image.BILINEAR))
    r = Recorte(modelo)
    for _ in range(4):
        alfa = r.mascara(rgb)
    Image.fromarray(alfa).resize(im.size, Image.BILINEAR).save(salida + ".part", "PNG")
    os.replace(salida + ".part", salida)


def video(ffmpeg, origen, modelo, salida, ancho, alto, fps, total, tramos):
    ancho, alto, fps, total = int(ancho), int(alto), float(fps), int(total)
    with open(tramos, encoding="utf-8") as f:
        tramos = json.load(f)
    w = min(LADO, ancho) // 2 * 2
    h = round(alto * w / ancho / 2) * 2
    lee = subprocess.Popen([ffmpeg, "-v", "error", "-nostdin", "-i", origen, "-vf", f"fps={fps},scale={w}:{h}", "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "pipe:1"], stdout=subprocess.PIPE)
    parcial = salida + ".part.mkv"
    escribe = subprocess.Popen([ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{w}x{h}", "-r", str(fps),
                                "-i", "pipe:0", "-c:v", "ffv1", "-pix_fmt", "gray", parcial], stdin=subprocess.PIPE)
    r, vacio, n, dicho, activo = Recorte(modelo), bytes(w * h), 0, -1, False
    while True:
        crudo = lee.stdout.read(w * h * 3)
        if len(crudo) < w * h * 3:
            break
        t = n / fps
        ahora = any(a - ANTES <= t < b + 0.1 for a, b in tramos)
        if ahora:
            if not activo:
                r.olvidar()
            escribe.stdin.write(r.mascara(np.frombuffer(crudo, np.uint8).reshape(h, w, 3)).tobytes())
        else:
            escribe.stdin.write(vacio)
        activo = ahora
        n += 1
        hecho = min(99, int(n / max(total, 1) * 100))
        if hecho > dicho:
            dicho = hecho
            print(f"{hecho} % recortando a la persona", flush=True)
    lee.wait()
    escribe.stdin.close()
    escribe.wait()
    if lee.returncode != 0 or escribe.returncode != 0 or not n:
        if os.path.isfile(parcial):
            os.remove(parcial)
        raise SystemExit("No pude recortar el video")
    os.replace(parcial, salida)


if __name__ == "__main__":
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    {"foto": foto, "video": video}[sys.argv[1]](*sys.argv[2:])
