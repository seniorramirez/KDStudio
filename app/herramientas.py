"""Localiza ffmpeg, node, Claude Code… y prepara el entorno de los procesos hijos."""
import glob
import os
import re
import shutil
import subprocess

from .util import ES_WINDOWS

MINIMO_FFMPEG = (5, 1)


def _carpetas_extra():
    casa = os.path.expanduser("~")
    if ES_WINDOWS:
        local = os.environ.get("LOCALAPPDATA", os.path.join(casa, "AppData", "Local"))
        return glob.glob(os.path.join(local, "Microsoft", "WinGet", "Packages", "*FFmpeg*", "*", "bin")) + [
            os.path.join(casa, ".local", "bin"), "C:\\ffmpeg\\bin"]
    return ["/opt/homebrew/bin", "/usr/local/bin", os.path.join(casa, ".local", "bin")]


def candidatos(nombre):
    """Todas las copias de un ejecutable, no solo la primera del PATH."""
    exts = (".exe", ".cmd", ".bat") if ES_WINDOWS else ("",)
    vistos, out = set(), []
    for d in os.environ.get("PATH", "").split(os.pathsep) + _carpetas_extra():
        d = d.strip('"')
        for e in exts:
            p = os.path.join(d, nombre + e)
            if d and os.path.isfile(p) and os.path.normcase(p) not in vistos:
                vistos.add(os.path.normcase(p))
                out.append(p)
    return out


def version_de(ejecutable, args=("-version",)):
    try:
        r = subprocess.run([ejecutable, *args], capture_output=True, text=True, timeout=20, errors="replace")
    except Exception:
        return (0,)
    m = re.search(r"(?:version\s+n?|^v?)(\d+)\.(\d+)", r.stdout)
    return (int(m.group(1)), int(m.group(2))) if m else (0,)


class Herramientas:
    def __init__(self, config):
        elegido = config.datos["herramientas"].get("ffmpeg")
        lista = [elegido] if elegido else candidatos("ffmpeg")
        con_version = [(version_de(p), p) for p in lista]
        con_version = [x for x in con_version if x[0] != (0,)]
        mejor = max(con_version, key=lambda x: x[0], default=((0,), None))
        self.version_ffmpeg, self.ffmpeg = mejor
        self.ffprobe = None
        if self.ffmpeg:
            hermano = os.path.join(os.path.dirname(self.ffmpeg), "ffprobe.exe" if ES_WINDOWS else "ffprobe")
            self.ffprobe = hermano if os.path.isfile(hermano) else shutil.which("ffprobe")
        self.node = config.datos["herramientas"].get("node") or shutil.which("node")
        self.npx = shutil.which("npx")
        self.claude = config.datos["claude"].get("ruta") or next(iter(candidatos("claude")), None)

    def env(self, extra=None):
        """Entorno de los hijos: el ffmpeg elegido va primero y todo en UTF-8 (los scripts llaman a «ffmpeg» a secas)."""
        e = dict(os.environ)
        if self.ffmpeg:
            e["PATH"] = os.path.dirname(self.ffmpeg) + os.pathsep + e.get("PATH", "")
        e["PYTHONUTF8"] = "1"
        e["PYTHONIOENCODING"] = "utf-8"
        e["PYTHONUNBUFFERED"] = "1"
        e.update(extra or {})
        return e

    def diagnostico(self, config):
        avisos = []
        if not self.ffmpeg or not self.ffprobe:
            avisos.append("Falta ffmpeg/ffprobe: sin ellos no se puede ver ni montar video.")
        elif self.version_ffmpeg < MINIMO_FFMPEG:
            avisos.append(f"ffmpeg {'.'.join(map(str, self.version_ffmpeg))} es antiguo; se recomienda 5.1 o superior.")
        if not self.claude:
            avisos.append("No encuentro Claude Code: los ajustes con IA no funcionarán.")
        if not self.npx:
            avisos.append("Falta Node (npx): el montaje completo de la skill de Windows no podrá renderizar.")
        motores = {}
        for nombre, m in config.datos["motores"].items():
            motores[nombre] = {"skill": m.get("skill"), "instalada": bool(m.get("skill") and os.path.isdir(m["skill"])),
                               "python": m.get("python")}
        if not any(m["instalada"] for m in motores.values()):
            avisos.append("No hay ninguna skill de edición configurada (Ajustes → skills).")
        return {"ffmpeg": self.ffmpeg, "ffmpeg_version": ".".join(map(str, self.version_ffmpeg)), "node": self.node,
                "claude": self.claude, "motores": motores, "avisos": avisos}
