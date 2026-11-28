"""Configuración local (~/.editor-reels/config.json). Los datos de clientes nunca van aquí."""
import copy
import glob
import os
import secrets
import sys

from .util import ES_WINDOWS, ErrorUsuario, guardar_json, leer_json

PORDEFECTO = {
    "puerto": 8770,
    "secreto": "",
    "espacio": "",
    "motores": {
        "descargandolo": {"skill": "", "python": ""},
        "codex": {"skill": "", "python": "", "pasos": []},
    },
    "claude": {"ruta": "", "modelo": "sonnet", "esfuerzo": "medium", "minutos_max": 20},
    "codex": {"ruta": "", "minutos_max": 10},
    "herramientas": {"ffmpeg": "", "node": ""},
}

MODELOS = ("sonnet", "opus", "haiku", "fable")
ESFUERZOS = ("low", "medium", "high", "xhigh", "max")


def _mezclar(base, extra):
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _mezclar(base[k], v)
        else:
            base[k] = v
    return base


def _espacio_inicial():
    if ES_WINDOWS and os.path.isdir("D:\\"):
        return "D:\\Editor Reels"
    return os.path.join(os.path.expanduser("~"), "Editor Reels")


def _buscar_skill(nombre):
    casa = os.path.expanduser("~")
    candidatos = [os.path.join(casa, ".claude", "skills", nombre)]
    for base in ("Desktop", "Documents", "Downloads"):
        candidatos += sorted(glob.glob(os.path.join(casa, base, nombre + "*")), reverse=True)
    for c in candidatos:
        if os.path.isfile(os.path.join(c, "SKILL.md")):
            return c
    return ""


class Config:
    def __init__(self, carpeta=None):
        self.carpeta = os.path.abspath(carpeta or os.environ.get("EDITOR_REELS_HOME")
                                       or os.path.join(os.path.expanduser("~"), ".editor-reels"))
        self.ruta = os.path.join(self.carpeta, "config.json")
        existe = os.path.isfile(self.ruta)
        self.datos = _mezclar(copy.deepcopy(PORDEFECTO), leer_json(self.ruta, {}))
        if not self.datos["secreto"]:
            self.datos["secreto"] = secrets.token_urlsafe(32)
        if not self.datos["espacio"]:
            self.datos["espacio"] = _espacio_inicial()
        m = self.datos["motores"]
        if not existe:
            m["descargandolo"]["skill"] = _buscar_skill("editar-reels-descargandolo")
            m["codex"]["skill"] = _buscar_skill("editar-reels-codex")
            venv = os.path.join(os.path.expanduser("~"), ".reels-codex", "python", "bin", "python3")
            if os.path.isfile(venv):
                m["codex"]["python"] = venv
        for motor in m.values():
            if not motor.get("python"):
                motor["python"] = sys.executable
        self.guardar()

    def guardar(self):
        guardar_json(self.ruta, self.datos)

    @property
    def espacio(self):
        return self.datos["espacio"]

    @property
    def dir_datos(self):
        return os.path.join(self.espacio, "_datos")

    @property
    def dir_clientes(self):
        return os.path.join(self.espacio, "Clientes")

    def motor(self, nombre):
        return self.datos["motores"].get(nombre) or {}

    def publico(self):
        d = copy.deepcopy(self.datos)
        d.pop("secreto", None)
        return d

    def cambiar(self, nuevo):
        """Solo los ajustes que se editan desde la interfaz. Las órdenes a ejecutar (pasos, ruta de Claude) no."""
        d = self.datos
        if "espacio" in nuevo:
            e = str(nuevo["espacio"]).strip()
            if not os.path.isabs(e):
                raise ErrorUsuario("El espacio de trabajo debe ser una ruta absoluta")
            d["espacio"] = e
        c = nuevo.get("claude") or {}
        if "modelo" in c:
            if c["modelo"] not in MODELOS:
                raise ErrorUsuario("Modelo no admitido")
            d["claude"]["modelo"] = c["modelo"]
        if "esfuerzo" in c:
            if c["esfuerzo"] not in ESFUERZOS:
                raise ErrorUsuario("Esfuerzo no admitido")
            d["claude"]["esfuerzo"] = c["esfuerzo"]
        if "minutos_max" in c:
            d["claude"]["minutos_max"] = max(2, min(120, int(c["minutos_max"])))
        for nombre, m in (nuevo.get("motores") or {}).items():
            if nombre in d["motores"] and "skill" in m:
                s = str(m["skill"]).strip()
                if s and not os.path.isfile(os.path.join(s, "SKILL.md")):
                    raise ErrorUsuario(f"En esa carpeta no hay una skill (falta SKILL.md): {s}")
                d["motores"][nombre]["skill"] = s
        self.guardar()
