"""Contrato de un motor de edición: cómo son sus carpetas, qué puede cambiar Claude y cómo se monta el video."""
import os
import re
from dataclasses import dataclass
from typing import Callable, Optional

from ..util import ErrorUsuario, confinar, dentro, leer_json, leer_texto, nombre_seguro

EXT_VIDEO = (".mp4", ".mov", ".m4v", ".webm", ".mkv")
EXT_AUDIO = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac")


@dataclass
class Archivo:
    """Un archivo que se copia a la carpeta temporal donde trabaja Claude."""
    nombre: str                      # ruta dentro de editar/ (con «/»)
    real: str                        # ruta original
    sensible: bool = False           # afecta a todo el cliente o es código: pide aprobación
    codigo: bool = False


@dataclass
class Paso:
    titulo: str
    argv: Optional[Callable] = None  # función que devuelve la orden (se evalúa al ejecutar)
    cwd: str = ""
    si: Optional[Callable] = None
    antes: Optional[Callable] = None
    despues: Optional[Callable] = None
    env: Optional[dict] = None
    clave: str = ""


RANGOS = re.compile(r"^(\d+(\.\d+)?-\d+(\.\d+)?)(,\d+(\.\d+)?-\d+(\.\d+)?)*$")


def es_numero(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) < 1e7


def listar(carpeta, extensiones):
    try:
        nombres = sorted(os.listdir(carpeta))
    except OSError:
        return []
    return [n for n in nombres if n.lower().endswith(extensiones) and os.path.isfile(os.path.join(carpeta, n))]


def subcarpeta(carpeta, *nombres):
    """Primera subcarpeta que exista con alguno de esos nombres (sin distinguir mayúsculas ni tildes compuestas)."""
    from ..util import nfc
    try:
        hijos = {nfc(h).lower(): h for h in os.listdir(carpeta) if os.path.isdir(os.path.join(carpeta, h))}
    except OSError:
        return None
    for n in nombres:
        h = hijos.get(nfc(n).lower())
        if h:
            return h
    return None


class Motor:
    id = ""
    nombre = ""
    verificado = True

    def __init__(self, config, herramientas):
        self.config = config
        self.h = herramientas

    @property
    def skill(self):
        return self.config.motor(self.id).get("skill") or ""

    @property
    def python(self):
        return self.config.motor(self.id).get("python")

    def exigir_skill(self):
        if not (self.skill and os.path.isdir(self.skill)):
            raise ErrorUsuario(f"La skill de «{self.nombre}» no está configurada en este equipo (Ajustes → skills).")
        return self.skill

    # ---------- carpetas
    def ruta(self, cliente, clave):
        rel = (cliente.get("mapa") or {}).get(clave) or self.mapa(cliente["ruta"]).get(clave)
        return confinar(cliente["ruta"], rel) if rel else None

    def detectar(self, carpeta):
        raise NotImplementedError

    def mapa(self, carpeta):
        raise NotImplementedError

    def listar_reels(self, cliente):
        base = self.ruta(cliente, "reels")
        out = []
        try:
            nombres = sorted(os.listdir(base), reverse=True)
        except (OSError, TypeError):
            return out
        for n in nombres:
            p = os.path.join(base, n)
            if os.path.isdir(p) and dentro(cliente["ruta"], p) and (
                    os.path.isfile(os.path.join(p, "proyecto.json")) or os.path.isdir(os.path.join(p, "trabajo"))
                    or self.finales(p)):
                out.append(p)
        return out

    def finales(self, reel):
        vs = [f for f in listar(reel, (".mp4",)) if f.startswith("FINAL")]
        vs.sort(key=lambda f: (os.path.getmtime(os.path.join(reel, f)), f))
        if not vs and os.path.isfile(os.path.join(reel, "trabajo", "reel-video.mp4")):
            vs = ["trabajo/reel-video.mp4"]
        return vs

    def toma(self, cliente, reel):
        """Ruta absoluta de la toma original si está dentro del cliente."""
        datos = leer_json(os.path.join(reel, "proyecto.json"), {}) or {}
        t = datos.get("toma") or (datos.get("tomas") or [None])[0]
        if not isinstance(t, str) or not t:
            return None
        p = os.path.abspath(os.path.join(reel, t))
        return p if os.path.isfile(p) and dentro(cliente["ruta"], p) else None

    def versiones(self, cliente, reel):
        """Nombres revisables, del más antiguo al más nuevo. Sin finales, se puede revisar la toma."""
        vs = self.finales(reel)
        if not vs:
            t = self.toma(cliente, reel)
            if t:
                vs = [os.path.relpath(t, reel).replace("\\", "/")]
        return vs

    def reglas(self, cliente):
        p = self.ruta(cliente, "reglas")
        return leer_texto(p, "") if p else ""

    def musica(self, cliente):
        d = self.ruta(cliente, "musica")
        rel = (cliente.get("mapa") or {}).get("musica")
        return [f"{rel}/{n}" for n in listar(d, EXT_AUDIO)] if d and rel else []

    def tomas(self, cliente):
        d = self.ruta(cliente, "tomas")
        return listar(d, EXT_VIDEO) if d else []

    def crear_video(self, cliente, titulo, toma, fecha):
        titulo = " ".join(str(titulo).split())
        if not titulo:
            raise ErrorUsuario("Falta el título del video")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha or ""):
            raise ErrorUsuario("Fecha no válida (AAAA-MM-DD)")
        ruta_toma = ""
        if toma:
            ruta_toma = os.path.join(self.ruta(cliente, "tomas"), nombre_seguro(toma))
            if not os.path.isfile(ruta_toma):
                raise ErrorUsuario("No encuentro esa toma")
        reel = os.path.join(self.ruta(cliente, "reels"), nombre_seguro(f"{fecha} · {titulo.lower()}", 90))
        if os.path.exists(reel):
            raise ErrorUsuario("Ya hay un video con esa fecha y ese título")
        os.makedirs(os.path.join(reel, "trabajo"))
        self.escribir_proyecto(cliente, reel, titulo, fecha, ruta_toma)
        return reel

    def escribir_proyecto(self, cliente, reel, titulo, fecha, toma):
        raise NotImplementedError
