"""Dibujo en varios procesos y protección de la memoria."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from app.motores.base import Paso
from app.trabajos import pasos

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIOS = os.path.join(RAIZ, "app", "medios")
DIBUJO = """import random
from PIL import ImageDraw
def dibujar(imagen, t, dur, datos, ayuda):
    r = random.Random(int(t * 1000) + datos["semilla"])
    x = r.randint(0, ayuda.ancho - 10)
    ImageDraw.Draw(imagen).rectangle([x, int(t * 20), x + 9, int(t * 20) + 9], fill=(255, 0, 0, 255))
"""
# Se ejecuta como programa aparte: en Windows los procesos nuevos vuelven a importar el programa principal.
PROGRAMA = """import json, os, sys
sys.path.insert(0, {medios!r})
import capas_render as r
if __name__ == "__main__":
    esp, carpeta, paralelo = json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2], sys.argv[3] == "1"
    try:
        r.fotogramas_propios(esp["capas"], esp, carpeta, paralelo=paralelo)
    finally:
        r.cerrar_reparto()
"""


class DibujoParalelo(unittest.TestCase):
    def test_en_paralelo_sale_lo_mismo_que_en_serie(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        codigo = os.path.join(tmp, "d.py")
        with open(codigo, "w", encoding="utf-8", newline="") as f:
            f.write(DIBUJO)
        with open(codigo, "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        capa = lambda t0, t1, s: {"tipo": "propia", "codigo": "d", "t0": t0, "t1": t1, "datos": {"semilla": s}, "_ruta": codigo,
                                  "_sha": sha}
        esp = {"ancho": 64, "alto": 64, "fps": 30, "capas": [capa(0, 1.5, 1), capa(0.5, 2.5, 2), capa(3.0, 4.0, 3)]}
        ruta_esp, programa = os.path.join(tmp, "esp.json"), os.path.join(tmp, "programa.py")
        with open(ruta_esp, "w", encoding="utf-8") as f:
            json.dump(esp, f)
        with open(programa, "w", encoding="utf-8") as f:
            f.write(PROGRAMA.format(medios=MEDIOS))
        resultados = {}
        for modo in ("0", "1"):
            carpeta = os.path.join(tmp, "s" + modo)
            r = subprocess.run([sys.executable, programa, ruta_esp, carpeta, modo], capture_output=True, text=True,
                               env={**os.environ, "EDITOR_REELS_NUCLEOS": "3", "PYTHONDONTWRITEBYTECODE": "1"}, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr)
            resultados[modo] = {}
            for n in sorted(os.listdir(carpeta)):
                with open(os.path.join(carpeta, n), "rb") as f:
                    resultados[modo][n] = hashlib.sha256(f.read()).hexdigest()
        self.assertEqual(len(resultados["1"]), 121)                     # 120 fotogramas y el vacío
        self.assertEqual(resultados["0"], resultados["1"])


class Memoria(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.avisos = []
        self.h = mock.Mock()
        self.h.env.return_value = dict(os.environ)

    def correr(self, segundos=0.1):
        paso = Paso("Prueba", lambda: [sys.executable, "-c", f"import time; time.sleep({segundos})"])
        pasos.correr([paso], self.h, os.path.join(self.tmp, "log.txt"), self.avisos.append, threading.Event())

    def test_espera_a_que_haya_memoria_y_luego_sigue(self):
        lecturas = iter([1.0, 1.0, 4.0])
        with mock.patch.object(pasos, "PAUSA", 0.01), mock.patch.object(pasos.util, "memoria_libre", lambda: next(lecturas, 4.0)):
            self.correr()
        self.assertTrue(any("Poca memoria" in a.get("texto", "") for a in self.avisos), self.avisos)

    def test_se_rinde_si_no_se_libera(self):
        with mock.patch.object(pasos, "PAUSA", 0.01), mock.patch.object(pasos, "ESPERA_MAXIMA", 0.1), \
                mock.patch.object(pasos.util, "memoria_libre", lambda: 0.9):
            with self.assertRaisesRegex(pasos.ErrorPaso, "poca memoria"):
                self.correr()
        self.assertFalse(pasos.PESADO.locked())

    def test_detiene_el_paso_si_la_memoria_se_agota_mientras_trabaja(self):
        lecturas = iter([4.0, 0.3, 0.3, 0.3])
        a = time.monotonic()
        with mock.patch.object(pasos.util, "memoria_libre", lambda: next(lecturas, 0.3)):
            with self.assertRaisesRegex(pasos.ErrorPaso, "sin memoria"):
                self.correr(segundos=30)
        self.assertLess(time.monotonic() - a, 15)
        self.assertFalse(pasos.PESADO.locked())

    def test_dos_tareas_pesadas_no_se_solapan(self):
        dentro, maximo, cancelar = [0], [0], threading.Event()

        def trabajo():
            with pasos.turno_pesado(cancelar):
                dentro[0] += 1
                maximo[0] = max(maximo[0], dentro[0])
                time.sleep(0.2)
                dentro[0] -= 1

        hilos = [threading.Thread(target=trabajo) for _ in range(3)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        self.assertEqual(maximo[0], 1)
