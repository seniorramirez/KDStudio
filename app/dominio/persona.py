"""Colocar cosas respecto a la persona: sobre la cabeza, en el pecho, a un lado… en vez de en un punto fijo.

La detección es opcional (herramientas/instalar_deteccion.py). Todo en fracciones (0-1) del cuadro.
"""
import os
import subprocess
import threading
from statistics import median

from ..util import ErrorUsuario, correr, firma, leer_json

DETECTOR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "medios", "detectar_persona.py")
ANCLAS = ("sobre_cabeza", "tras_cabeza", "cabeza", "pecho", "cintura", "lado_izquierdo", "lado_derecho", "lado_libre")
ANCLAS_ZOOM = ("cabeza", "pecho")
NOMBRES = {"sobre_cabeza": "encima de la cabeza", "tras_cabeza": "asomando por detrás de la cabeza", "cabeza": "sobre la cara", "pecho": "en el pecho", "cintura": "en la cintura",
           "lado_izquierdo": "a la izquierda", "lado_derecho": "a la derecha", "lado_libre": "en el lado con más sitio"}
MARGEN = 0.012
BORDE = 0.02                      # el mismo margen con el borde que usa el montaje
ANCHO_MINIMO_TEXTO = 0.28         # a un lado, el texto salta de línea hasta este ancho antes de encogerse
_CANDADO = threading.Lock()          # una detección a la vez


def instalacion(config):
    d = leer_json(os.path.join(config.carpeta, "deteccion.json")) or {}
    return d if os.path.isfile(d.get("python", "")) and os.path.isfile(d.get("modelo", "")) else None


def disponible(config):
    return instalacion(config) is not None


def analizar(alm, video):
    """Posiciones de la persona en el video. Se calcula una vez por archivo y se guarda en la caché."""
    d = instalacion(alm.config)
    if not d:
        raise ErrorUsuario("La detección de personas no está instalada. Ejecuta: python herramientas/instalar_deteccion.py")
    destino = os.path.join(alm.cache, "persona", firma(os.path.abspath(video), os.stat(video).st_mtime_ns) + ".json")
    with _CANDADO:
        datos = leer_json(destino)
        if datos:
            return datos
        v = alm.medios.probe(video)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        try:
            r = correr([d["python"], DETECTOR, alm.h.ffmpeg, video, d["modelo"], destino, str(v["ancho"]), str(v["alto"])],
                       text=True, encoding="utf-8", errors="replace", env=alm.h.env(), timeout=900)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise ErrorUsuario(f"No pude detectar a la persona: {e}")
        datos = leer_json(destino)
        if r.returncode != 0 or not datos:
            raise ErrorUsuario("No pude detectar a la persona:\n" + (r.stderr or r.stdout)[-800:])
        return datos


# ---------------------------------------------------------------- geometría
def entre(datos, t0, t1):
    """Muestras con persona dentro del tramo; si no hay ninguna, la más cercana a menos de un segundo."""
    con = [m for m in datos["muestras"] if "cabeza" in m]
    dentro = [m for m in con if t0 - 0.11 <= m["t"] <= t1 + 0.11]
    if dentro or not con:
        return dentro
    cerca = min(con, key=lambda m: abs(m["t"] - (t0 + t1) / 2))
    return [cerca] if min(abs(cerca["t"] - t0), abs(cerca["t"] - t1)) <= 1.0 else []


def caja_zoom(c):
    """La misma cuenta que hace el programa de dibujo para un acercamiento."""
    e = c.get("escala", 1.3)
    x0 = min(max(c.get("x", 0.5) - 0.5 / e, 0), 1 - 1 / e)
    y0 = min(max(c.get("y", 0.4) - 0.5 / e, 0), 1 - 1 / e)
    return e, x0, y0


def ampliar(m, grupos):
    """Dónde queda la persona después de los acercamientos. Igual que al montar: los seguidos forman un grupo y dentro de
    él manda el último activo; un grupo posterior se aplica sobre el resultado del anterior."""
    for grupo in grupos:
        z = next((z for z in reversed(grupo) if z["t0"] - 0.001 <= m["t"] < z["t1"]), None)
        if z and "cabeza" in m:
            e, x0, y0 = caja_zoom(z)
            fx, fy = (lambda v: (v - x0) * e), (lambda v: (v - y0) * e)
            m = {"t": m["t"], "cabeza": [fx(m["cabeza"][0]), fy(m["cabeza"][1]), fx(m["cabeza"][2]), fy(m["cabeza"][3])],
                 "hombros": [fx(m["hombros"][0]), fx(m["hombros"][1]), fy(m["hombros"][2])],
                 "pecho": [fx(m["pecho"][0]), fy(m["pecho"][1])], "cintura": [fx(m["cintura"][0]), fy(m["cintura"][1])],
                 "cuerpo": [fx(m["cuerpo"][0]), fy(m["cuerpo"][1]), fx(m["cuerpo"][2]), fy(m["cuerpo"][3])]}
    return m


def punto(ancla, m):
    """(x, y, ax, ay, ancho libre): el punto (ax, ay) del elemento se pone en (x, y)."""
    x0, y0, x1, y1 = m["cabeza"]
    if ancla == "sobre_cabeza":
        return (x0 + x1) / 2, y0 - MARGEN, 0.5, 1.0, 1.0
    if ancla == "tras_cabeza":
        # el borde de arriba de la cabeza corta el elemento al 70 % de su alto: la cabeza tapa su tercio de abajo
        return (x0 + x1) / 2, y0 + 0.04 * (y1 - y0), 0.5, 0.7, 1.0
    if ancla == "cabeza":
        return (x0 + x1) / 2, (y0 + y1) / 2, 0.5, 0.5, 1.0
    if ancla in ("pecho", "cintura"):
        return m[ancla][0], m[ancla][1], 0.5, 0.5, 1.0
    # a los lados, a la altura de la cara: junto a los hombros casi nunca queda sitio
    if ancla == "lado_izquierdo":
        return x0 - MARGEN, (y0 + y1) / 2, 1.0, 0.5, max(0.0, x0 - MARGEN - BORDE)
    return x1 + MARGEN, (y0 + y1) / 2, 0.0, 0.5, max(0.0, 1 - BORDE - x1 - MARGEN)


def lado_con_sitio(muestras):
    """El lado donde queda más hueco, contando cabeza y hombros."""
    izquierda = median(min(m["cabeza"][0], m["hombros"][0]) for m in muestras)
    derecha = 1 - median(max(m["cabeza"][2], m["hombros"][1]) for m in muestras)
    return "lado_izquierdo" if izquierda >= derecha else "lado_derecho"


def _percentil(valores, p):
    v = sorted(valores)
    return v[min(len(v) - 1, int(p * len(v)))]


def trayectoria(puntos, maximo=40):
    """Suaviza y reduce los puntos para seguir a la persona sin temblores."""
    suave = []
    for i, (t, x, y) in enumerate(puntos):
        vecinos = puntos[max(0, i - 2): i + 3]
        suave.append([t, sum(v[1] for v in vecinos) / len(vecinos), sum(v[2] for v in vecinos) / len(vecinos)])
    out = [suave[0]]
    for p in suave[1:-1]:
        if abs(p[1] - out[-1][1]) > 0.012 or abs(p[2] - out[-1][2]) > 0.008 or p[0] - out[-1][0] >= 1.0:
            out.append(p)
    if len(suave) > 1:
        out.append(suave[-1])
    if len(out) > maximo:
        paso = (len(out) - 1) / (maximo - 1)
        out = [out[round(i * paso)] for i in range(maximo)]
    return [[round(t, 3), round(x, 4), round(y, 4)] for t, x, y in out]


def colocar(capas_resueltas, datos):
    """Convierte las capas con «ancla» en posiciones concretas. Devuelve avisos de las que no pudo colocar."""
    avisos, grupos, abierto = [], [], []
    for i, c in enumerate(capas_resueltas):
        ancla = c.get("ancla")
        if c["tipo"] == "sonido":
            continue
        if c["tipo"] == "zoom":
            if ancla:
                ms = [ampliar(m, grupos) for m in entre(datos, c["t0"], c["t1"])]
                if ms:
                    pts = [punto(ancla, m) for m in ms]
                    c["x"] = round(max(0.0, min(1.0, median(p[0] for p in pts))), 4)
                    c["y"] = round(max(0.0, min(1.0, median(p[1] for p in pts))), 4)
                else:
                    avisos.append(f"capa {i + 1}: no vi a la persona entre {c['t0']} y {c['t1']} s; el zoom queda centrado")
            abierto.append(c)
            continue
        detras = bool(c.get("detras"))     # lo de detrás se dibuja sobre el video sin acercar y no separa los zooms
        if abierto and not detras:
            grupos.append(abierto)
            abierto = []
        previos = [] if detras else grupos
        if c["tipo"] == "propia":          # lo que el dibujo puede preguntar con ayuda.persona(t)
            c["_persona"] = [ampliar(m, previos) for m in entre(datos, c["t0"], c["t1"])]
        if not ancla:
            continue
        ms = entre(datos, c["t0"], c.get("t1", c["t0"]))
        if not ms:
            avisos.append(f"capa {i + 1}: no vi a la persona entre {c['t0']} y {c.get('t1')} s; queda en su posición fija")
            continue
        ms = [ampliar(m, previos) for m in ms]
        real = lado_con_sitio(ms) if ancla == "lado_libre" else ancla
        pts = [punto(real, m) for m in ms]
        ax, ay = pts[0][2], pts[0][3]
        libre = _percentil([p[4] for p in pts], 0.25)
        if c.get("seguir") and len(ms) > 1:
            lista = trayectoria([[m["t"], p[0], p[1]] for m, p in zip(ms, pts)])
        else:
            # encima de la cabeza se usa la posición más alta del tramo, para no taparla en ningún momento
            y = _percentil([p[1] for p in pts], 0.1) if real in ("sobre_cabeza", "tras_cabeza") else median(p[1] for p in pts)
            lista = [[c["t0"], round(median(p[0] for p in pts), 4), round(y, 4)]]
        c["_ancla"] = {"ax": ax, "ay": ay, "puntos": lista, "libre": round(libre, 4),
                       "dx": c.get("dx", 0), "dy": c.get("dy", 0), "lugar": real, "detras": detras}
        if c["tipo"] == "texto" and ax in (0.0, 1.0):
            c["ancho_max"] = round(min(c.get("ancho_max", 0.88), max(ANCHO_MINIMO_TEXTO, libre)), 4)
    return avisos


def tabla(datos, paso=1.0):
    """Resumen legible para Claude."""
    filas = ["| segundo | cabeza (x de–a, y de–a) | pecho y | cintura y | lado con más sitio |", "|---|---|---|---|---|"]
    t, dur = 0.0, datos["muestras"][-1]["t"]
    while t <= dur:
        ms = [m for m in datos["muestras"] if "cabeza" in m and t <= m["t"] < t + paso]
        if ms:
            c = [median(m["cabeza"][i] for m in ms) for i in range(4)]
            lado = "izquierda" if lado_con_sitio(ms) == "lado_izquierdo" else "derecha"
            filas.append(f"| {t:g} | x {c[0]:.2f}–{c[2]:.2f}, y {c[1]:.2f}–{c[3]:.2f} | {median(m['pecho'][1] for m in ms):.2f} | "
                         f"{median(m['cintura'][1] for m in ms):.2f} | {lado} |")
        else:
            filas.append(f"| {t:g} | no se ve a la persona | | | |")
        t += paso
    return "\n".join(filas)
