"""El servidor real en un puerto libre: seguridad, rutas, subidas, fotograma exacto y notas."""
import base64
import http.client
import json
import os
import subprocess
import threading
import unittest
from unittest import mock
from urllib.parse import quote

from app.servidor import http as servidor

from . import apoyo


class Servidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = apoyo.Entorno()
        cls.carpeta, cls.reel = apoyo.cliente_descargandolo(os.path.join(cls.e.dir, "Clientes"))
        cls.cid = cls.e.importar(cls.carpeta)
        cls.vid = cls.e.app.alm.videos(cls.e.app.alm.cliente(cls.cid))[0][0]
        cls.srv = servidor.crear(cls.e.app, 0)
        cls.puerto = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.e.cerrar()

    def pedir(self, metodo, url, cuerpo=None, sesion=True, origen=True, host=None, extra=None):
        c = http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=60)
        cab = {"Host": host or f"127.0.0.1:{self.puerto}"}
        if sesion:
            cab["Cookie"] = f"er_{self.puerto}={self.e.app.config.datos['secreto']}"
        if metodo != "GET" and origen:
            cab["Origin"] = origen if isinstance(origen, str) else f"http://127.0.0.1:{self.puerto}"
            cab["X-Editor"] = "1"
        if isinstance(cuerpo, dict):
            cuerpo = json.dumps(cuerpo).encode()
        cab.update(extra or {})
        c.request(metodo, url, body=cuerpo, headers=cab)
        r = c.getresponse()
        datos = r.read()
        c.close()
        if r.headers.get("Content-Type", "").startswith("application/json"):
            datos = json.loads(datos)
        return r.status, datos, r.headers

    def test_seguridad(self):
        self.assertEqual(self.pedir("GET", "/api/clientes", sesion=False)[0], 401)
        self.assertEqual(self.pedir("GET", "/api/clientes", host=f"malo.example:{self.puerto}")[0], 403)
        self.assertEqual(self.pedir("GET", "/", host="malo.example")[0], 403)
        for origen in (False, "http://malo.example", "http://127.0.0.1:1", f"http://localhost:{self.puerto}"):
            self.assertEqual(self.pedir("POST", "/api/trabajos", {"tipo": "render", "video": self.vid}, origen=origen)[0], 403, origen)
        self.assertEqual(self.e.app.historial.listar(), [])
        self.assertEqual(self.pedir("GET", "/?t=incorrecto", sesion=False)[0], 403)
        estado, _, cab = self.pedir("GET", "/?t=" + self.e.app.config.datos["secreto"], sesion=False)
        self.assertEqual(estado, 303)
        self.assertIn("HttpOnly", cab["Set-Cookie"])
        self.assertIn("SameSite=Strict", cab["Set-Cookie"])
        for url in ("/../app/config.py", "/%2e%2e/app/config.py", "/..%5capp%5cconfig.py", "/js/../../app/config.py"):
            self.assertIn(self.pedir("GET", url)[0], (400, 404), url)
        estado, datos, _ = self.pedir("GET", "/api/estado")
        self.assertEqual(estado, 200)
        self.assertNotIn("secreto", datos["config"])

    def test_pagina_y_navegacion(self):
        estado, html, cab = self.pedir("GET", "/", sesion=False)
        self.assertEqual(estado, 200)
        self.assertIn(b"js/main.js", html)
        self.assertIn("default-src 'self'", cab["Content-Security-Policy"])
        self.assertEqual(self.pedir("GET", "/js/main.js")[2]["Content-Type"], "text/javascript; charset=utf-8")
        _, lista, _ = self.pedir("GET", "/api/clientes")
        self.assertEqual(lista[0]["videos"], 1)
        estado, c, _ = self.pedir("GET", f"/api/clientes/{self.cid}")
        self.assertEqual(estado, 200, c)
        estado, v, _ = self.pedir("GET", f"/api/videos/{self.vid}")
        self.assertEqual(v["versiones"][0]["modo"], "ajuste")
        self.assertEqual(v["contextos"]["FINAL - Así nace.mp4"]["palabras"][0]["w"], "Hola")

    def _gris(self, jpg):
        h = self.e.app.herr
        r = subprocess.run([h.ffmpeg, "-v", "error", "-i", "pipe:0", "-vf", "format=gray,crop=1:1:90:160", "-f", "rawvideo", "pipe:1"],
                           input=jpg, capture_output=True, check=True)
        return r.stdout[0]

    def test_fotograma_exacto_y_rangos(self):
        medio = quote(f"v:{self.vid}:FINAL - Así nace.mp4")
        _, info, _ = self.pedir("GET", f"/api/medios/info?m={medio}")
        self.assertEqual((info["fps"], info["fotogramas"]), (30.0, 60))
        base = self._gris(self.pedir("GET", f"/api/medios/fotograma?m={medio}&f=0")[1])
        for f in (1, 2, 17, 29, 30, 58, 59):
            gris = self._gris(self.pedir("GET", f"/api/medios/fotograma?m={medio}&f={f}")[1])
            # el brillo sube 3 niveles de vídeo (≈3,5 en gris completo) por fotograma
            self.assertAlmostEqual((gris - base) / (3 * 255 / 219), f, delta=0.45, msg=f"fotograma {f}")
        estado, datos, cab = self.pedir("GET", f"/api/medios/video?m={medio}", extra={"Range": "bytes=0-99"})
        self.assertEqual((estado, len(datos)), (206, 100))
        self.assertEqual(self.pedir("GET", f"/api/medios/video?m={medio}", extra={"Range": "bytes=999999999-"})[0], 416)
        _, tira, _ = self.pedir("GET", f"/api/medios/tira?m={medio}&cada=15")
        self.assertEqual(tira["n"], 4)
        self.assertEqual(self.pedir("GET", f"/api/medios/info?m={quote(f'v:{self.vid}:../proyecto.json')}")[0], 404)

    def test_editor_descarga_y_carpeta(self):
        v = quote("FINAL - Así nace.mp4")
        estado, d, _ = self.pedir("GET", f"/api/videos/{self.vid}/editor?version={v}")
        self.assertEqual((estado, d["base"]), (200, "FINAL - Así nace.mp4"), d)
        estado, r, _ = self.pedir("POST", f"/api/videos/{self.vid}/vista",
                                  {"version": "FINAL - Así nace.mp4", "t": 0.5, "capas": {"capas": [], "cortes": []}})
        self.assertEqual(estado, 200, r)
        self.assertEqual(self.pedir("POST", f"/api/videos/{self.vid}/vista", {"version": "x"}, origen=False)[0], 403)
        estado, datos, cab = self.pedir("GET", f"/api/videos/{self.vid}/descargar?n={v}")
        self.assertEqual(estado, 200)
        self.assertIn("filename*=UTF-8''FINAL%20-%20As%C3%AD%20nace.mp4", cab["Content-Disposition"])
        self.assertEqual(self.pedir("GET", f"/api/videos/{self.vid}/descargar?n=..%2Fproyecto.json")[0], 404)
        with mock.patch("app.dominio.entrega.subprocess.Popen") as abrir:
            self.assertEqual(self.pedir("POST", f"/api/videos/{self.vid}/abrir", {"nombre": "FINAL - Así nace.mp4"})[0], 200)
            self.assertEqual(self.pedir("POST", f"/api/videos/{self.vid}/abrir", {"nombre": "C:/Windows"})[0], 404)
        self.assertEqual(abrir.call_count, 1)
        self.assertEqual(self.pedir("GET", f"/api/videos/{self.vid}/limpieza")[1], {"archivos": []})

    def test_notas_mismo_formato_que_el_revisor(self):
        jpg = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0prueba").decode()
        estado, n, _ = self.pedir("POST", f"/api/videos/{self.vid}/notas", {
            "version": "FINAL - Así nace.mp4", "fotograma": 15, "alcance": "fotograma", "texto": "sube el texto",
            "formas": [{"tipo": "caja", "c": [0.1, 0.1, 0.2, 0.2]}], "captura": jpg})
        self.assertEqual(estado, 200, n)
        self.assertEqual(set(n), {"id", "version", "fotograma", "t", "fps", "alcance", "rango", "texto", "formas", "contexto",
                                  "captura", "estado", "fecha"})
        self.assertEqual(n["t"], 0.5)
        self.assertEqual(self.pedir("GET", f"/api/videos/{self.vid}/captura?n={n['captura']}")[0], 200)
        self.assertEqual(self.pedir("GET", f"/api/videos/{self.vid}/captura?n=..%2Fx.jpg")[0], 404)
        _, n2, _ = self.pedir("PATCH", f"/api/videos/{self.vid}/notas/{n['id']}", {"estado": "borrada"})
        self.assertEqual(n2["estado"], "borrada")
        md = open(os.path.join(self.reel, "trabajo", "revision", "NOTAS-REVISION.md"), encoding="utf-8").read()
        self.assertIn("# Notas de revisión", md)

    def test_subida_y_corte(self):
        url = f"/api/clientes/{self.cid}/archivos?destino=musica&nombre={quote('canción.mp3')}"
        estado, r, _ = self.pedir("PUT", url, b"ID3" + b"0" * 5000)
        self.assertEqual((estado, r["nombre"]), (200, "canción.mp3"))
        self.assertEqual(self.pedir("PUT", url, b"otra")[1]["nombre"], "canción (2).mp3")
        # subida cortada a la mitad: no debe quedar ningún archivo
        c = http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=30)
        c.putrequest("PUT", f"/api/clientes/{self.cid}/archivos?destino=musica&nombre=rota.mp3", skip_host=True)
        for k, v in {"Host": f"127.0.0.1:{self.puerto}", "Cookie": f"er_{self.puerto}={self.e.app.config.datos['secreto']}",
                     "Origin": f"http://127.0.0.1:{self.puerto}", "X-Editor": "1", "Content-Length": "100000"}.items():
            c.putheader(k, v)
        c.endheaders()
        c.send(b"x" * 1000)
        c.sock.shutdown(1)
        c.getresponse().read()
        c.close()
        self.assertEqual([n for n in os.listdir(os.path.join(self.carpeta, "Música")) if n.startswith("rota")], [])


if __name__ == "__main__":
    unittest.main()
