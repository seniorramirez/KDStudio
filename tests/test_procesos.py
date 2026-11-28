"""Ningún programa lanzado por la aplicación se queda vivo al cerrarla o cuando algo falla."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from app.claude.puente import Puente
from app.util import correr

from . import apoyo

PROYECTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DORMIR = "import os,sys,time; open(sys.argv[1],'w').write(str(os.getpid())); time.sleep(60)"

# Una «aplicación» mínima que deja un paso largo en marcha y termina como se le pida.
APLICACION = r'''
import os, sys, threading, time
sys.path.insert(0, sys.argv[1])
from app import util
from app.config import Config
from app.herramientas import Herramientas
from app.motores.base import Paso
from app.trabajos import pasos
util.memoria_libre = lambda: 8.0
tmp, dormir, final = sys.argv[2], sys.argv[3], sys.argv[4]
pid = os.path.join(tmp, "hijo.pid")
paso = Paso("montaje largo", lambda: [sys.executable, "-c", dormir, pid])
herramientas = Herramientas(Config(os.path.join(tmp, "config")))
threading.Thread(target=pasos.correr, daemon=True,
                 args=([paso], herramientas, os.path.join(tmp, "registro.log"), lambda e: None, threading.Event())).start()
while not (os.path.isfile(pid) and open(pid).read()):
    time.sleep(0.05)
if final == "esperar":
    time.sleep(60)
'''


def vivo(pid):
    if os.name == "nt":
        import ctypes

        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)
        if not h:
            return False
        codigo = ctypes.c_ulong()
        k.GetExitCodeProcess(h, ctypes.byref(codigo))
        k.CloseHandle(h)
        return codigo.value == 259
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def leer_pid(ruta, segundos=20):
    fin = time.time() + segundos
    while time.time() < fin:
        if os.path.isfile(ruta):
            with open(ruta) as f:
                texto = f.read()
            if texto:
                return int(texto)
        time.sleep(0.05)
    raise AssertionError("el proceso de prueba no arrancó")


class Procesos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="procesos-")
        self.pids = []

    def tearDown(self):
        for pid in self.pids:
            if vivo(pid):
                os.kill(pid, 9)
        time.sleep(0.2)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def hijo(self, archivo="hijo.pid"):
        self.pids.append(leer_pid(os.path.join(self.tmp, archivo)))
        return self.pids[-1]

    def morir(self, pid):
        fin = time.time() + 10
        while vivo(pid) and time.time() < fin:
            time.sleep(0.1)
        self.assertFalse(vivo(pid), "el proceso siguió vivo")

    def aplicacion(self, final):
        return subprocess.Popen([sys.executable, "-B", "-c", APLICACION, PROYECTO, self.tmp, DORMIR, final])

    def test_cerrar_la_aplicacion_detiene_el_montaje(self):
        app = self.aplicacion("salir")
        pid = self.hijo()
        app.wait(timeout=30)
        self.morir(pid)

    @unittest.skipUnless(os.name == "nt", "sin aviso de cierre solo Windows puede garantizarlo")
    def test_matar_la_aplicacion_detiene_el_montaje(self):
        app = self.aplicacion("esperar")
        pid = self.hijo()
        app.kill()
        app.wait(timeout=30)
        self.morir(pid)

    def test_un_fallo_al_avisar_detiene_a_claude(self):
        falso = apoyo.escribir(os.path.join(self.tmp, "claude.py"),
                               "import json, os, time\n"
                               "open(os.path.join(os.path.dirname(__file__), 'claude.pid'), 'w').write(str(os.getpid()))\n"
                               "print(json.dumps({'type': 'system', 'subtype': 'init', 'model': 'x'}), flush=True)\n"
                               "time.sleep(60)\n")

        class Config:
            datos = {"claude": {"ruta": [sys.executable, falso], "minutos_max": 2}}

        def aviso(evento):
            raise OSError("disco lleno")

        with self.assertRaises(OSError):
            Puente(Config(), None).ejecutar("x", self.tmp, "sesion", {}, al_evento=aviso)
        self.morir(self.hijo("claude.pid"))

    def test_agotar_el_tiempo_detiene_tambien_a_los_nietos(self):
        pid = os.path.join(self.tmp, "nieto.pid")
        padre = "import subprocess, sys; subprocess.run([sys.executable, '-c', sys.argv[1], sys.argv[2]])"
        with self.assertRaises(subprocess.TimeoutExpired):
            correr([sys.executable, "-c", padre, DORMIR, pid], timeout=4)
        self.morir(self.hijo("nieto.pid"))

    def test_correr_devuelve_la_salida(self):
        r = correr([sys.executable, "-c", "print('hola'); raise SystemExit(3)"], text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout.strip()), (3, "hola"))


if __name__ == "__main__":
    unittest.main()
