"""Carpetas y videos de mentira para las pruebas."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

from app.aplicacion import Aplicacion
from app.config import Config
from app.herramientas import Herramientas

FALSO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "fake_claude.py")
FALSO_CODEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "fake_codex.py")

AJUSTAR = '''import argparse, json, os, shutil
ap = argparse.ArgumentParser()
for a in ("proyecto", "toma", "musica", "desde", "bn", "efectos", "salida"):
    ap.add_argument("--" + a, default="")
ap.add_argument("--limpiar-voz", action="store_true")
a = ap.parse_args()
if a.musica == "auto:synthwave":
    raise SystemExit("fallo simulado del montaje")
shutil.copy(a.toma, a.salida)
os.makedirs(os.path.join(a.proyecto, "trabajo", "ajuste"), exist_ok=True)
json.dump([{"file": "pop.wav", "t": 0.1, "db": -20}], open(os.path.join(a.proyecto, "trabajo", "ajuste", "efectos.json"), "w"))
print("ajustado", a.bn)
'''
APOYOS = '''TIPOS = {}
CSS = ""
def plantilla(f):
    TIPOS[f.__name__] = f
    return f
@plantilla
def lista(n, d, s, e, C):
    return "", [], []
'''


def video(ruta, fps=30, segundos=2, ancho=180, alto=320):
    """Video «contador»: el brillo de cada fotograma es 16 + 3·n."""
    h = _herramientas()
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    subprocess.run([h.ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=black:s={ancho}x{alto}:r={fps}:d={segundos}",
                    "-vf", "geq=lum='16+mod(N*3\\,220)':cb=128:cr=128,format=yuv420p", "-c:v", "libx264", "-crf", "10", ruta],
                   check=True)
    return ruta


_H = None


def _herramientas():
    global _H
    if _H is None:
        d = tempfile.mkdtemp()
        _H = Herramientas(Config(d))
    return _H


def escribir(ruta, contenido, codificacion="utf-8"):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding=codificacion) as f:
        f.write(contenido if isinstance(contenido, str) else json.dumps(contenido, ensure_ascii=False))
    return ruta


def cliente_descargandolo(base, nombre="Clínica Ñandú", con_video=True):
    c = os.path.join(base, nombre)
    escribir(os.path.join(c, "Mi estilo", "Reglas-de-estilo.md"), "# Guía\n\n## Aprendido en cada reel\n")
    escribir(os.path.join(c, "Mi estilo", "marca.json"), {"canal": nombre, "sonido": {"lufs": -14}}, "utf-8-sig")
    os.makedirs(os.path.join(c, "Música"), exist_ok=True)
    reel = os.path.join(c, "Reels", "2026-01-02 · así nace")
    toma = os.path.join(c, "Tomas", "toma única.mp4")
    if con_video:
        video(toma)
        video(os.path.join(reel, "FINAL - Así nace.mp4"))
    escribir(os.path.join(reel, "proyecto.json"), {"titulo": "Así nace", "fecha": "2026-01-02", "toma": toma})
    escribir(os.path.join(reel, "trabajo", "palabras.json"), {"duracion": 2.0, "palabras": [{"w": "Hola", "s": 0.1, "e": 0.5}], "frases": []})
    os.makedirs(os.path.join(reel, "trabajo", "ajuste"), exist_ok=True)
    escribir(os.path.join(reel, "trabajo", "pistas", "info.json"), {"duracion": 2.0, "bn": [], "cortes": []})
    return c, reel


def cliente_codex(base, nombre="Dr Ejemplo"):
    c = os.path.join(base, nombre)
    reel = os.path.join(c, "VIDEOS", "reels", "2026-02-03 · prueba")
    escribir(os.path.join(reel, "proyecto.json"), {"titulo": "prueba", "cliente": "Dr. Ejemplo Pérez", "fecha": "2026-02-03",
                                                   "tomas": ["../../tomas/t.mov"]})
    escribir(os.path.join(reel, "trabajo", "captions.json"), [{"text": "Hola", "key": True, "start": 0, "end": 1}])
    escribir(os.path.join(reel, "trabajo", "words.json"), {"duration": 2.0, "words": [{"w": "Hola", "start": 0, "end": 1}]})
    escribir(os.path.join(reel, "graficos", "recursos", "montaje.json"), {"graficos": [{"id": "g1", "tipo": "foto", "t0": 0, "t1": 1}]})
    escribir(os.path.join(reel, "trabajo", "capas", "cajas.json"), {"graficos": [{"id": "g1", "caja": [0, 0, 1, 1]}]})
    escribir(os.path.join(c, "TEXTOS", "Reglas-de-estilo.md"), "# Guía")
    os.makedirs(os.path.join(c, "VIDEOS", "marca", "logos"), exist_ok=True)
    os.makedirs(os.path.join(c, "VIDEOS", "tomas"), exist_ok=True)
    return c, reel


def arbol(carpeta):
    """{ruta relativa: huella} de todo lo que hay bajo la carpeta."""
    out = {}
    for raiz, dirs, archivos in os.walk(carpeta):
        for d in dirs:
            out[os.path.relpath(os.path.join(raiz, d), carpeta)] = "carpeta"
        for n in archivos:
            p = os.path.join(raiz, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, carpeta)] = hashlib.sha1(f.read()).hexdigest()
    return out


# Scripts de mentira del montaje completo: solo dejan los archivos que cada paso debe producir.
COMPLETO = {
    "transcribir.py": ("palabras.json", {"duracion": 2.0, "palabras": [{"w": "Hola", "s": 0.1, "e": 0.5}], "frases": []}),
    "cortar.py": ("cortes.json", {"segmentos": [[0.0, 2.0]], "duracion": 2.0, "quitar": "", "quitar_tiempos": ""}),
    "subtitulos.py": ("subtitulos.json", []),
    "reel.py": ("efectos-auto.json", []),
}
PASO = r"""import json, os, sys
p = next(a.split("=", 1)[1] for a in sys.argv if a.startswith("--proyecto="))
t = os.path.join(p, "trabajo")
os.makedirs(os.path.join(p, "video", "assets"), exist_ok=True)
json.dump(%r, open(os.path.join(t, %r), "w", encoding="utf-8"))
open(os.path.join(t, "pasos.txt"), "a").write(%r + "\n")
if %r == "cortar.py":
    json.dump({"duracion": 2.0, "palabras": []}, open(os.path.join(t, "palabras-corte.json"), "w"))
    open(os.path.join(p, "video", "assets", "base.mp4"), "wb").write(b"x")
"""
MEZCLA = """import shutil, sys, json, os
a = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x)
toma = json.load(open(os.path.join(a["--proyecto"], "proyecto.json"), encoding="utf-8"))["toma"]
shutil.copy(toma, a["--salida"])
"""


def montaje_completo(entorno):
    """Añade a la skill de mentira los scripts del montaje completo y un «npx» que finge renderizar."""
    guiones = os.path.join(entorno.app.config.motor("descargandolo")["skill"], "scripts")
    for nombre, (archivo, datos) in COMPLETO.items():
        escribir(os.path.join(guiones, nombre), PASO % (datos, archivo, nombre, nombre))
    escribir(os.path.join(guiones, "mezcla.py"), MEZCLA)
    if os.name == "nt":
        npx = escribir(os.path.join(entorno.dir, "npx.cmd"), "\n".join(
            ["@echo off", r'if "%~3"=="render" echo video> "..\trabajo\reel-video.mp4"', "exit /b 0", ""]))
    else:
        npx = escribir(os.path.join(entorno.dir, "npx"), "\n".join(
            ["#!/bin/sh", '[ "$3" = render ] && echo video > ../trabajo/reel-video.mp4', "exit 0", ""]))
        os.chmod(npx, 0o755)
    entorno.app.herr.npx = npx


class Entorno:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="reels-")
        skill = os.path.join(self.dir, "skill")
        escribir(os.path.join(skill, "SKILL.md"), "# skill\n## 3 · plan\ntexto\n## 6 · fin\n")
        escribir(os.path.join(skill, "scripts", "ajustar.py"), AJUSTAR)
        escribir(os.path.join(skill, "scripts", "apoyos.py"), APOYOS)
        config = Config(os.path.join(self.dir, "config"))
        config.datos["espacio"] = os.path.join(self.dir, "espacio")
        config.datos["motores"]["descargandolo"] = {"skill": skill, "python": sys.executable}
        config.datos["claude"].update(ruta=[sys.executable, FALSO], minutos_max=2)
        config.datos["codex"].update(ruta=[sys.executable, FALSO_CODEX], minutos_max=2)
        os.environ["CODEX_HOME"] = os.path.join(self.dir, "codex-home")
        self.app = Aplicacion(config)

    def importar(self, carpeta, motor="descargandolo"):
        from app.dominio import clientes
        cid = clientes.importar(self.app.alm, [{"ruta": carpeta, "motor": motor, "nombre": os.path.basename(carpeta)}])[0]
        return cid

    def esperar(self, jid, segundos=60):
        fin = time.time() + segundos
        while time.time() < fin:
            j = self.app.historial.leer(jid)
            if j["estado"] not in ("en_cola", "ejecutando"):
                return j
            time.sleep(0.1)
        raise AssertionError("el trabajo no terminó: " + json.dumps(self.app.historial.eventos(jid, 0))[:2000])

    def trabajo(self, **d):
        return self.esperar(self.app.tareas.crear(d)["id"])

    def cerrar(self):
        shutil.rmtree(self.dir, ignore_errors=True)
