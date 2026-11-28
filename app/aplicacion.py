"""Une las piezas de la aplicación."""
from .claude.puente import Puente
from .codex.puente import PuenteCodex
from .config import Config
from .dominio.almacen import Almacen
from .herramientas import Herramientas
from .trabajos.cola import Cola
from .trabajos.historial import Historial
from .trabajos.tareas import Tareas


class Aplicacion:
    def __init__(self, config=None):
        self.config = config or Config()
        self.herr = Herramientas(self.config)
        self.alm = Almacen(self.config, self.herr)
        self.historial = Historial(self.config)
        self.puente = Puente(self.config, self.herr)
        self.codex = PuenteCodex(self.config)
        self.tareas = Tareas(self.alm, self.puente, self.historial, self.codex)
        self.cola = Cola(self.tareas.ejecutar)
        self.tareas.cola = self.cola
        self.tareas.recuperar()
