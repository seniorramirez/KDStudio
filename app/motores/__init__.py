from .codex import Codex
from .descargandolo import Descargandolo


def crear_motores(config, herramientas):
    return {m.id: m for m in (Descargandolo(config, herramientas), Codex(config, herramientas))}
