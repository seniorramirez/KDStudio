"""Tres carriles, un trabajo a la vez en cada uno: «ia» (Claude y montaje), «medios» (preparar referencias) y «codex»
(imágenes)."""
import queue
import threading
import traceback

CARRILES = ("ia", "medios", "codex")


class Cola:
    def __init__(self, ejecutar):
        self.ejecutar = ejecutar
        self.colas = {c: queue.Queue() for c in CARRILES}
        self.cancelaciones = {}
        self.candado = threading.Lock()
        for c in CARRILES:
            threading.Thread(target=self._bucle, args=(c,), daemon=True, name=f"cola-{c}").start()

    def encolar(self, jid, carril="ia"):
        with self.candado:
            self.cancelaciones[jid] = threading.Event()
        self.colas[carril].put(jid)

    def cancelacion(self, jid):
        with self.candado:
            return self.cancelaciones.setdefault(jid, threading.Event())

    def cancelar(self, jid):
        self.cancelacion(jid).set()

    def _bucle(self, carril):
        while True:
            jid = self.colas[carril].get()
            try:
                self.ejecutar(jid)
            except Exception:
                traceback.print_exc()
            finally:
                self.colas[carril].task_done()

    def esperar(self):
        for c in self.colas.values():
            c.join()
