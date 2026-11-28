"""Máscara de la persona, para poner textos e imágenes detrás de ella.

Es opcional (herramientas/instalar_recorte.py). Cada máscara se calcula una vez y se guarda en la caché.
"""
import os
import subprocess
import threading

from ..util import ErrorUsuario, correr, firma, guardar_json, leer_json

GUION = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "medios", "recortar_persona.py")
_CANDADO = threading.Lock()


def instalacion(config):
    d = leer_json(os.path.join(config.carpeta, "recorte.json")) or {}
    return d if os.path.isfile(d.get("python", "")) and os.path.isfile(d.get("modelo", "")) else None


def disponible(config):
    return instalacion(config) is not None


def _exigir(alm):
    d = instalacion(alm.config)
    if not d:
        raise ErrorUsuario("El recorte de personas no está instalado. Ejecuta: python herramientas/instalar_recorte.py")
    carpeta = os.path.join(alm.cache, "recorte")
    os.makedirs(carpeta, exist_ok=True)
    return d, carpeta


def tramos(capas):
    """Los segundos en que hay algo detrás de la persona, juntando los que se tocan."""
    out = []
    for a, b in sorted((c["t0"], c["t1"]) for c in capas if c.get("detras")):
        if out and a <= out[-1][1] + 0.5:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [[round(a, 3), round(b, 3)] for a, b in out]


def plan_video(alm, origen, intervalos):
    """(archivo de la máscara, orden para crearla o None si ya existe)."""
    d, carpeta = _exigir(alm)
    clave = firma(os.path.abspath(origen), os.stat(origen).st_mtime_ns, intervalos)
    destino = os.path.join(carpeta, clave + ".mkv")
    if os.path.isfile(destino):
        return destino, None
    lista = os.path.join(carpeta, clave + ".json")
    guardar_json(lista, intervalos)
    v = alm.medios.probe(origen)
    return destino, [d["python"], GUION, "video", alm.h.ffmpeg, origen, d["modelo"], destino, str(v["ancho"]), str(v["alto"]),
                     str(v["fps"]), str(v["fotogramas"]), lista]


def foto(alm, imagen):
    """La máscara de un solo fotograma (para la vista del editor)."""
    d, carpeta = _exigir(alm)
    destino = os.path.join(carpeta, firma(os.path.abspath(imagen), os.stat(imagen).st_mtime_ns) + ".png")
    with _CANDADO:
        if os.path.isfile(destino):
            return destino
        try:
            r = correr([d["python"], GUION, "foto", imagen, d["modelo"], destino], text=True, encoding="utf-8",
                       errors="replace", env=alm.h.env(), timeout=180)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise ErrorUsuario(f"No pude recortar a la persona: {e}")
        if r.returncode != 0 or not os.path.isfile(destino):
            raise ErrorUsuario("No pude recortar a la persona:\n" + (r.stderr or r.stdout)[-800:])
        return destino
