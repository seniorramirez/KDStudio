"""Cada trabajo vive en <datos>/trabajos/<id>/: ficha, eventos, copias antes/después y registros."""
import json
import os
import re
import threading
import time
import uuid

from ..util import ErrorUsuario, ahora, guardar_json, leer_json

ACTIVOS = ("en_cola", "ejecutando", "pregunta", "aprobacion")


class Historial:
    def __init__(self, config):
        self.config = config
        self.candado = threading.RLock()
        self._cuenta = {}

    @property
    def carpeta(self):
        return os.path.join(self.config.dir_datos, "trabajos")

    def ruta(self, jid, *p):
        if not re.fullmatch(r"job_\d{14}_[0-9a-f]{6}", str(jid)):
            raise ErrorUsuario("Ese trabajo no existe", 404)
        return os.path.join(self.carpeta, jid, *p)

    def crear(self, datos):
        jid = f"job_{time.strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}"
        job = {"id": jid, "estado": "en_cola", "etapa": 0, "creado": ahora(), "orden": time.time_ns(), "resultado": None,
               "propuesta": [], "salida": None, "error": None, "aplicado": False, "respaldo": [], "notas_hechas": [],
               "respuestas": [], "uso": None, **datos}
        self.guardar(job)
        return job

    def guardar(self, job):
        with self.candado:
            job["actualizado"] = ahora()
            guardar_json(self.ruta(job["id"], "trabajo.json"), job)

    def leer(self, jid):
        j = leer_json(self.ruta(jid, "trabajo.json"))
        if not j:
            raise ErrorUsuario("Ese trabajo no existe", 404)
        return j

    def listar(self, video=None, cliente=None, limite=60):
        try:
            ids = os.listdir(self.carpeta)
        except OSError:
            return []
        out = []
        for jid in ids:
            j = leer_json(os.path.join(self.carpeta, jid, "trabajo.json"))
            if j and (video is None or j.get("video") == video) and (cliente is None or j.get("cliente") == cliente):
                out.append(j)
        out.sort(key=lambda j: j.get("orden", 0), reverse=True)
        return out[:limite] if limite else out

    def evento(self, jid, ev):
        with self.candado:
            ruta = self.ruta(jid, "eventos.jsonl")
            if jid not in self._cuenta:
                self._cuenta[jid] = len(self.eventos(jid, 0))
            self._cuenta[jid] += 1
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta, "a", encoding="utf-8") as f:
                f.write(json.dumps({"n": self._cuenta[jid], "hora": ahora()[11:], **ev}, ensure_ascii=False) + "\n")

    def eventos(self, jid, desde):
        try:
            with open(self.ruta(jid, "eventos.jsonl"), encoding="utf-8") as f:
                lineas = f.readlines()
        except OSError:
            return []
        out = []
        for l in lineas:
            try:
                e = json.loads(l)
            except ValueError:
                continue
            if e.get("n", 0) > desde:
                out.append(e)
        return out
