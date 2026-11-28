"""Capas sobre el video: validación, dibujo real con ffmpeg y el flujo desde un pedido."""
import json
import os
import subprocess
import sys
import unittest

from app.dominio import capas, habilidades, notas, videos
from app.util import ErrorUsuario, huella, leer_json

from . import apoyo
from .test_trabajos import Base

DIBUJAR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "medios", "capas_render.py")


class Capas(Base):
    def gris(self, ruta, t, x=90, y=160):
        """Brillo de un píxel en el segundo t."""
        h = self.e.app.herr
        r = subprocess.run([h.ffmpeg, "-v", "error", "-ss", f"{t:.3f}", "-i", ruta, "-frames:v", "1", "-vf",
                            f"format=gray,crop=1:1:{x}:{y}", "-f", "rawvideo", "pipe:1"], capture_output=True, check=True)
        return r.stdout[0]

    def blancos(self, ruta, t):
        """Cuántos píxeles casi blancos hay (el video contador es gris oscuro al principio)."""
        h = self.e.app.herr
        r = subprocess.run([h.ffmpeg, "-v", "error", "-ss", f"{t:.3f}", "-i", ruta, "-frames:v", "1", "-vf", "format=gray",
                            "-f", "rawvideo", "pipe:1"], capture_output=True, check=True)
        return sum(1 for b in r.stdout if b > 235)

    def test_texto_sobre_la_version_revisada_sin_volver_a_montar(self):
        original = os.path.join(self.reel, "FINAL - Así nace.mp4")
        antes = huella(original)
        efectos = os.path.join(self.reel, "trabajo", "ajuste", "efectos.json")
        n = notas.crear(self.reel, "FINAL - Así nace.mp4", {"fotogramas": 60, "fps": 30},
                        {"alcance": "tramo", "texto": "pon un texto", "fotograma": 15, "rango": [0.5, 1.5]})
        j = self.ajuste("texto", notas=[n["id"]], version="FINAL - Así nace.mp4")
        self.assertEqual(j["estado"], "listo", j["error"])
        nuevo = os.path.join(self.reel, j["salida"])
        self.assertFalse(os.path.exists(efectos), "no debía ejecutar el montaje de la skill")
        self.assertEqual(huella(original), antes)
        self.assertGreater(self.blancos(nuevo, 1.0), 100)
        self.assertEqual(self.blancos(nuevo, 0.2), 0)
        reg = videos.registro_versiones(self.reel)[j["salida"]]
        self.assertEqual(reg["base"], "FINAL - Así nace.mp4")
        self.assertEqual(notas.leer(self.reel)[0]["estado"], "hecha")
        info = videos.info(self.alm, self.vid)
        v = info["versiones"][-1]
        self.assertEqual((v["capas"], v["modo"]), (1, "ajuste"))
        self.assertIn("capa1", [g["id"] for g in info["contextos"][j["salida"]]["graficos"]])

        # un segundo texto sobre esa versión: se suman las capas, sin dibujar dos veces sobre el video ya escrito
        j2 = self.ajuste("texto", version=j["salida"])
        self.assertEqual(j2["estado"], "listo", j2["error"])
        reg2 = videos.registro_versiones(self.reel)[j2["salida"]]
        self.assertEqual(reg2["base"], "FINAL - Así nace.mp4")
        self.assertEqual([c["texto"] for c in reg2["capas"]["capas"]], ["Texto 1", "Texto 2"])

        # pedir sobre la versión original parte de cero
        j3 = self.ajuste("texto", version="FINAL - Así nace.mp4")
        self.assertEqual(len(videos.registro_versiones(self.reel)[j3["salida"]]["capas"]["capas"]), 1)
        for job in (j3, j2, j):
            self.e.app.tareas.deshacer(job["id"])
        self.assertFalse(capas.hay(capas.leer(self.reel)))

    def test_un_montaje_conserva_las_capas(self):
        self.ajuste("texto", version="FINAL - Así nace.mp4")
        j = self.e.trabajo(tipo="render", video=self.vid)
        self.assertEqual(j["estado"], "listo", j["error"])
        reg = videos.registro_versiones(self.reel)[j["salida"]]
        self.assertEqual(reg["base"], f"trabajo/app/bases/{j['salida']}")
        self.assertGreater(self.blancos(os.path.join(self.reel, j["salida"]), 1.0), 100)
        self.assertEqual(self.blancos(os.path.join(self.reel, reg["base"]), 1.0), 0)

    def test_dibujo_a_medida_pide_aprobacion(self):
        j = self.ajuste("dibujo", version="FINAL - Así nace.mp4")
        self.assertEqual(j["estado"], "aprobacion", j["error"])
        cli = self.alm.cliente(self.cid)
        self.assertEqual(capas.codigos_aprobados(cli), {})
        self.assertEqual(sorted(c["nombre"] for c in j["propuesta"]), ["capas.json", "codigo/barra.py"])
        self.e.app.tareas.aprobar(j["id"], [])
        j = self.e.esperar(j["id"])
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertEqual(list(capas.codigos_aprobados(cli)), ["barra"])
        nuevo = os.path.join(self.reel, j["salida"])
        self.assertGreater(self.gris(nuevo, 1.0, 90, 10), 60)
        with open(capas.codigos_aprobados(cli)["barra"]["ruta"], "a") as f:
            f.write("# alterado\n")
        self.assertEqual(capas.codigos_aprobados(cli), {})

    def test_rechazar_el_dibujo_no_aplica_nada(self):
        j = self.ajuste("dibujo", version="FINAL - Así nace.mp4")
        self.e.app.tareas.aprobar(j["id"], ["codigo/barra.py"])
        j = self.e.esperar(j["id"])
        self.assertEqual(j["estado"], "error")
        self.assertFalse(capas.hay(capas.leer(self.reel)))
        self.assertEqual(len(self.finales()), 1)

    def test_capa_no_valida_se_corrige(self):
        j = self.ajuste("capa_mala", version="FINAL - Así nace.mp4")
        self.assertEqual(j["estado"], "listo", j["error"])

    def test_todas_las_capas_y_cortes(self):
        cli = self.alm.cliente(self.cid)
        motor = self.alm.motor(cli)
        imagen = os.path.join(self.carpeta, "Mi estilo", "imagenes", "cuadro.png")
        os.makedirs(os.path.dirname(imagen))
        subprocess.run([self.e.app.herr.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=white:s=50x50", "-frames:v", "1", imagen], check=True)
        audio = os.path.join(self.carpeta, "Música", "tono.wav")
        subprocess.run([self.e.app.herr.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=duration=0.3", audio], check=True)
        otro = apoyo.video(os.path.join(self.carpeta, "Tomas", "inserto.mp4"), segundos=1)
        datos = {"capas": [
            {"tipo": "zoom", "t0": 0.1, "t1": 0.6, "escala": 1.4},
            {"tipo": "blanco_y_negro", "t0": 0.2, "t1": 0.5},
            {"tipo": "desenfoque", "t0": 0.2, "t1": 0.5, "fuerza": 5},
            {"tipo": "brillo", "t0": 0.5, "t1": 0.7, "valor": -0.1},
            {"tipo": "destello", "t0": 0.7, "t1": 0.9},
            {"tipo": "texto", "texto": "Uno dos tres\nñandú: 'comillas' {x}", "t0": 0.3, "t1": 1.4, "entrada": "palabras",
             "fondo": {"color": "#000000", "opacidad": 0.5}, "contorno": {"grosor": 3}, "rotacion": -5},
            {"tipo": "texto", "texto": "pop", "t0": 0.9, "t1": 1.6, "entrada": "pop"},
            {"tipo": "texto", "texto": "sube", "t0": 0.9, "t1": 1.6, "entrada": "subir", "y": 0.8, "opacidad": 0.7},
            {"tipo": "imagen", "archivo": "Mi estilo/imagenes/cuadro.png", "t0": 1.0, "t1": 1.8, "x": 0.5, "y": 0.5, "ancho": 0.5,
             "entrada": "ninguna", "salida": "ninguna", "rotacion": 10},
            {"tipo": "video", "archivo": "Tomas/inserto.mp4", "t0": 1.6, "t1": 2.0, "ancho": 0.4, "x": 0.8, "y": 0.9},
            {"tipo": "sonido", "archivo": "Música/tono.wav", "t0": 0.2, "db": -12},
        ], "cortes": [[0.0, 0.4]]}
        self.assertTrue(os.path.isfile(otro))
        self.assertEqual(capas.validar(cli, motor, self.reel, datos, 2.0), [])
        capas_ruta = capas.ruta(self.reel)
        apoyo.escribir(capas_ruta, datos)
        j = self.e.trabajo(tipo="render", video=self.vid)
        self.assertEqual(j["estado"], "listo", json.dumps(j["error"]))
        nuevo = os.path.join(self.reel, j["salida"])
        v = self.alm.medios.probe(nuevo)
        self.assertAlmostEqual(v["dur"], 1.6, delta=0.1)
        self.assertTrue(self.alm.medios.tiene_audio(nuevo))
        # la imagen blanca va del segundo 1,0 al 1,8 del base: 0,6-1,4 tras quitar 0,4 s
        self.assertGreater(self.gris(nuevo, 1.0), 200)
        self.assertLess(self.gris(nuevo, 1.5), 230)
        self.assertEqual(leer_json(capas_ruta), datos)

    def test_temporal_y_video_en_discos_distintos(self):
        """El espacio de trabajo puede estar en D: y el cliente en C:. Se imita prohibiendo mover entre carpetas."""
        from unittest import mock

        from app.medios import capas_render

        cli = self.alm.cliente(self.cid)
        salida = os.path.join(self.reel, "FINAL - discos.mp4")
        esp = {**capas.resolver(cli, self.alm.motor(cli), self.reel, {"capas": [{"tipo": "blanco_y_negro", "t0": 0, "t1": 1}]}),
               "ffmpeg": self.e.app.herr.ffmpeg, "entrada": os.path.join(self.reel, "FINAL - Así nace.mp4"), "salida": salida,
               "ancho": 180, "alto": 320, "fps": 30, "dur": 2.0, "audio": False, "omitir_primero": False,
               "temporal": os.path.join(self.e.dir, "otro disco", "capas_tmp")}
        ruta = apoyo.escribir(os.path.join(self.e.dir, "esp.json"), esp)
        mover = os.replace

        def como_windows(a, b):
            if os.path.dirname(os.path.abspath(a)) != os.path.dirname(os.path.abspath(b)):
                raise OSError(17, "El sistema no puede mover el archivo a otra unidad de disco")
            mover(a, b)

        with mock.patch.object(capas_render.os, "replace", como_windows), mock.patch.object(capas_render.sys, "argv", ["x", ruta]):
            capas_render.main()
        self.assertTrue(os.path.isfile(salida))
        self.assertEqual([n for n in os.listdir(self.reel) if n.startswith("_parcial")], [])

    def test_capa_de_color_y_avance(self):
        gris = os.path.join(self.reel, "FINAL - gris.mp4")
        h = self.e.app.herr
        subprocess.run([h.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=gray:s=180x320:r=30:d=2", "-pix_fmt", "yuv420p", gris], check=True)
        cli = self.alm.cliente(self.cid)
        datos = {"capas": [{"tipo": "color", "t0": 0, "t1": 1, "calidez": 1, "saturacion": 1.2, "contraste": 1.05, "luz": 0}]}
        self.assertEqual(capas.validar(cli, self.alm.motor(cli), self.reel, datos, 2.0), [])
        self.assertTrue(capas.validar(cli, self.alm.motor(cli), self.reel,
                                      {"capas": [{"tipo": "color", "t0": 0, "t1": 1, "calidez": 5}]}, 2.0))
        apoyo.escribir(capas.ruta(self.reel), datos)
        j = self.e.trabajo(tipo="render", video=self.vid)
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertEqual(j["fase"], "Poner textos, imágenes y efectos encima")
        # sobre un gris, cálido significa más rojo que azul, y solo dentro de su tramo
        salida = os.path.join(self.reel, "color.mp4")
        esp = leer_json(self.e.app.historial.ruta(j["id"], "capas_especificacion.json"))
        esp.update(entrada=gris, salida=salida, temporal=os.path.join(self.e.dir, "tmp-color"), audio=False)
        ruta = apoyo.escribir(os.path.join(self.e.dir, "color.json"), esp)
        subprocess.run([sys.executable, DIBUJAR, ruta], check=True, capture_output=True)

        def rgb(t):
            r = subprocess.run([h.ffmpeg, "-v", "error", "-ss", str(t), "-i", salida, "-frames:v", "1", "-vf",
                                "format=rgb24,crop=1:1:90:160", "-f", "rawvideo", "pipe:1"], capture_output=True, check=True)
            return tuple(r.stdout[:3])

        rojo, _, azul = rgb(0.5)
        self.assertGreater(rojo - azul, 12)
        rojo, _, azul = rgb(1.5)
        self.assertLess(abs(rojo - azul), 4)

    def test_toda_la_skill_en_un_pedido(self):
        with self.assertRaisesRegex(ErrorUsuario, "skill aprobada"):
            self.e.app.tareas.crear({"tipo": "ajuste", "video": self.vid, "toda_la_skill": True})
        cli = self.alm.cliente(self.cid)
        habilidades.guardar_borrador(cli, {"skill_md": "# Estilo", "efectos": [{"nombre": "Barrido", "soporte": "nuevo_codigo"}]})
        habilidades.aprobar(self.alm, cli)
        j = self.e.trabajo(tipo="ajuste", video=self.vid, toda_la_skill=True, pedido="[[escenario:texto]]")
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertEqual(j["titulo"], "Aplicar toda la skill")
        self.assertIn("No me preguntes", j["pedido"])
        recibido = os.path.join(self.e.app.config.dir_datos, "staging", self.vid, "contexto", "efectos-de-la-skill.json")
        self.assertEqual(leer_json(recibido)[0]["nombre"], "Barrido")

    def test_un_efecto_en_espera_no_bloquea_a_otro(self):
        uno = {"nombre": "Destello", "descripcion": "x"}
        primero = self.e.trabajo(tipo="efecto", cliente=self.cid, efecto=uno)
        self.assertEqual(primero["estado"], "aprobacion")
        segundo = self.e.trabajo(tipo="efecto", cliente=self.cid, efecto={"nombre": "Calendario", "descripcion": "y"})
        self.assertEqual(segundo["estado"], "aprobacion", segundo["error"])
        with self.assertRaisesRegex(ErrorUsuario, "en marcha"):
            self.e.app.tareas.crear({"tipo": "efecto", "cliente": self.cid, "efecto": uno})

    def test_validacion(self):
        cli = self.alm.cliente(self.cid)
        motor = self.alm.motor(cli)
        fuera = apoyo.escribir(os.path.join(self.e.dir, "secreto.png"), "x")
        malas = [
            {"tipo": "imagen", "archivo": fuera, "t0": 0, "t1": 1},
            {"tipo": "imagen", "archivo": "../../secreto.png", "t0": 0, "t1": 1},
            {"tipo": "texto", "texto": "a", "t0": 0, "t1": 1, "fuente": "../../x.ttf"},
            {"tipo": "texto", "texto": "a", "t0": 1.5, "t1": 1},
            {"tipo": "texto", "texto": "a", "t0": 0, "t1": 1, "color": "red,drawtext"},
            {"tipo": "zoom", "t0": 0, "t1": 1, "escala": "1.2;movie=x"},
            {"tipo": "propia", "codigo": "noexiste", "t0": 0, "t1": 1},
            {"tipo": "filtro", "t0": 0, "t1": 1},
            {"tipo": "texto", "texto": "a", "t0": 0, "t1": 1, "inventado": 1},
        ]
        for capa in malas:
            self.assertTrue(capas.validar(cli, motor, self.reel, {"capas": [capa]}, 2.0), capa)
        self.assertTrue(capas.validar(cli, motor, self.reel, {"capas": [], "cortes": [[0, 2]]}, 2.0))

    def test_relojes(self):
        self.assertEqual(capas.reloj_final(3.0, [[1.0, 2.0]]), 2.0)
        self.assertEqual(capas.reloj_final(1.5, [[1.0, 2.0]]), 1.0)
        d = capas.reubicar({"capas": [{"tipo": "zoom", "t0": 5, "t1": 6}, {"tipo": "zoom", "t0": 1, "t1": 2}]},
                           lambda t: (t - 3 if t >= 3 else 0.0, t >= 3 or t == 0))
        self.assertEqual(d["capas"], [{"tipo": "zoom", "t0": 2, "t1": 3}])


del Base          # que unittest no ejecute aquí las pruebas importadas

if __name__ == "__main__":
    unittest.main()
