"""Registro de clientes y videos. La verdad está en las carpetas: aquí solo se recuerda dónde están."""
import os
import threading

from ..medios.ffmpeg import Medios
from ..motores import crear_motores
from ..util import ErrorUsuario, guardar_json, leer_json, nfc, nuevo_id


class Almacen:
    def __init__(self, config, herramientas):
        self.config = config
        self.h = herramientas
        self.motores = crear_motores(config, herramientas)
        self.candado = threading.RLock()
        self.indice = os.path.join(config.carpeta, "indice.json")
        self._videos = {}

    @property
    def medios(self):
        if getattr(self, "_medios", None) is None or self._medios.cache != self.cache:
            self._medios = Medios(self.h, self.cache)
        return self._medios

    @property
    def cache(self):
        return os.path.join(self.config.dir_datos, "cache")

    # ---------- clientes
    def _registro(self):
        return (leer_json(self.indice, {}) or {}).get("clientes", {})

    def _cargar(self, cid, ruta):
        d = leer_json(os.path.join(ruta, "_editor", "cliente.json"))
        if not d:
            return {"id": cid, "ruta": ruta, "nombre": os.path.basename(ruta), "motor": None, "disponible": False}
        return {**d, "id": cid, "ruta": ruta, "disponible": d.get("motor") in self.motores}

    def clientes(self):
        out = [self._cargar(c, r) for c, r in self._registro().items()]
        return sorted(out, key=lambda c: c["nombre"].lower())

    def cliente(self, cid):
        ruta = self._registro().get(cid)
        if not ruta:
            raise ErrorUsuario("Ese cliente no existe", 404)
        c = self._cargar(cid, ruta)
        if not c["disponible"]:
            raise ErrorUsuario(f"No puedo abrir la carpeta del cliente: {ruta}", 409)
        return c

    def motor(self, cliente):
        return self.motores[cliente["motor"]]

    def registrar(self, cid, ruta):
        with self.candado:
            r = self._registro()
            r[cid] = ruta
            guardar_json(self.indice, {"clientes": r})

    def quitar(self, cid):
        """Solo lo olvida: no borra ni un archivo."""
        with self.candado:
            r = self._registro()
            if r.pop(cid, None) is None:
                raise ErrorUsuario("Ese cliente no existe", 404)
            guardar_json(self.indice, {"clientes": r})
            self._videos = {v: x for v, x in self._videos.items() if x[0] != cid}

    def id_en(self, ruta):
        objetivo = os.path.normcase(nfc(os.path.realpath(ruta)))
        for c, r in self._registro().items():
            if os.path.normcase(nfc(os.path.realpath(r))) == objetivo:
                return c
        return None

    def guardar_cliente(self, cliente):
        datos = {k: v for k, v in cliente.items() if k not in ("ruta", "disponible")}
        guardar_json(os.path.join(cliente["ruta"], "_editor", "cliente.json"), datos)

    # ---------- videos
    def videos(self, cliente):
        """[(id, carpeta del reel)]. Los videos nuevos reciben un identificador estable la primera vez que se ven."""
        with self.candado:
            out, vistos = [], set()
            for reel in self.motor(cliente).listar_reels(cliente):
                marca = os.path.join(reel, "trabajo", "app", "video.json")
                vid = (leer_json(marca, {}) or {}).get("id")
                if not vid or vid in vistos:          # carpeta nueva o copiada de otra
                    vid = nuevo_id("vid")
                    guardar_json(marca, {"id": vid})
                otro = self._videos.get(vid)
                if otro and otro[1] != reel and os.path.isdir(otro[1]):
                    vid = nuevo_id("vid")
                    guardar_json(marca, {"id": vid})
                vistos.add(vid)
                self._videos[vid] = (cliente["id"], reel)
                out.append((vid, reel))
            return out

    def video(self, vid):
        x = self._videos.get(vid)
        if not x or not os.path.isdir(x[1]):
            for c in self.clientes():
                if c["disponible"]:
                    self.videos(c)
            x = self._videos.get(vid)
        if not x or not os.path.isdir(x[1]):
            raise ErrorUsuario("Ese video no existe", 404)
        return self.cliente(x[0]), x[1]
