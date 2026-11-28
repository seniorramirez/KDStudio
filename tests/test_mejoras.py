"""Editor manual, vista previa rápida, fotogramas para Claude y entrega de versiones."""
import base64
import os
import subprocess
import unittest
from unittest import mock

from app.dominio import capas, editor, entrega, videos
from app.util import ErrorUsuario, leer_json

from .test_trabajos import Base

ORIGINAL = "FINAL - Así nace.mp4"
BLANCO = {"capas": [{"tipo": "texto", "texto": "HOLA", "t0": 0.5, "t1": 1.5, "y": 0.2, "tamano": 300}], "cortes": []}


class Mejoras(Base):
    def claros(self, jpg):
        r = subprocess.run([self.e.app.herr.ffmpeg, "-v", "error", "-i", "pipe:0", "-vf", "format=gray", "-f", "rawvideo", "pipe:1"],
                           input=jpg, capture_output=True, check=True)
        return sum(1 for b in r.stdout if b > 235)

    def manual(self, datos=BLANCO, version=ORIGINAL, **d):
        return self.e.trabajo(tipo="capas", video=self.vid, version=version, capas=datos, **d)

    # ---------- editor manual
    def test_el_editor_ofrece_recursos_y_dibuja_un_fotograma(self):
        d = editor.abrir(self.alm, self.vid, ORIGINAL)
        self.assertEqual((d["base"], d["capas"]), (ORIGINAL, capas.vacio()))
        imagen = editor.vista(self.alm, self.vid, ORIGINAL, BLANCO, 1.0)
        self.assertTrue(imagen.startswith("data:image/jpeg;base64,"))
        self.assertGreater(self.claros(base64.b64decode(imagen.split(",", 1)[1])), 80)
        fuera = editor.vista(self.alm, self.vid, ORIGINAL, BLANCO, 0.1)
        self.assertEqual(self.claros(base64.b64decode(fuera.split(",", 1)[1])), 0)
        with self.assertRaises(ErrorUsuario):
            editor.vista(self.alm, self.vid, ORIGINAL, {"capas": [{"tipo": "texto", "texto": "", "t0": 0, "t1": 1}]}, 0)
        with self.assertRaises(ErrorUsuario):
            editor.vista(self.alm, self.vid, "../proyecto.json", BLANCO, 0)

    def test_todos_los_tipos_se_pueden_previsualizar(self):
        imagen = os.path.join(self.carpeta, "Mi estilo", "imagenes", "c.png")
        os.makedirs(os.path.dirname(imagen))
        subprocess.run([self.e.app.herr.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=red:s=40x40", "-frames:v", "1", imagen], check=True)
        datos = {"capas": [{"tipo": t, "t0": 0, "t1": 2} for t in ("zoom", "color", "blanco_y_negro", "desenfoque", "brillo", "destello")]
                 + [{"tipo": "texto", "texto": "uno dos", "t0": 0, "t1": 2, "entrada": "palabras"},
                    {"tipo": "imagen", "archivo": "Mi estilo/imagenes/c.png", "t0": 0, "t1": 2, "x": 1.2, "rotacion": 20, "opacidad": 0.5},
                    {"tipo": "video", "archivo": "Tomas/toma única.mp4", "t0": 0, "t1": 2, "ancho": 0.3}], "cortes": []}
        self.assertTrue(editor.vista(self.alm, self.vid, ORIGINAL, datos, 0.8))

    def test_montar_a_mano_sin_claude_y_deshacer(self):
        with mock.patch.object(self.e.app.puente, "ejecutar", side_effect=AssertionError("no debía llamar a Claude")):
            j = self.manual()
        self.assertEqual(j["estado"], "listo", j["error"])
        reg = videos.registro_versiones(self.reel)[j["salida"]]
        self.assertEqual((reg["base"], len(reg["capas"]["capas"])), (ORIGINAL, 1))
        # editar sobre la versión nueva parte de sus capas y sigue usando la misma base
        d = editor.abrir(self.alm, self.vid, j["salida"])
        self.assertEqual((d["base"], len(d["capas"]["capas"])), (ORIGINAL, 1))
        j2 = self.manual(capas.vacio(), j["salida"])
        self.assertEqual(j2["estado"], "listo", j2["error"])
        self.assertNotIn("capas", videos.registro_versiones(self.reel)[j2["salida"]])
        self.e.app.tareas.deshacer(j2["id"])
        self.e.app.tareas.deshacer(j["id"])
        self.assertFalse(capas.hay(capas.leer(self.reel)))

    def test_el_editor_no_admite_capas_no_validas(self):
        with self.assertRaises(ErrorUsuario):
            self.e.app.tareas.crear({"tipo": "capas", "video": self.vid, "version": ORIGINAL,
                                     "capas": {"capas": [{"tipo": "propia", "codigo": "sin_aprobar", "t0": 0, "t1": 1}]}})
        self.assertEqual(self.e.app.historial.listar(), [])

    # ---------- vista previa
    def test_vista_previa_aprobada(self):
        j = self.manual(previa=True)
        self.assertEqual((j["estado"], j["esperando"]), ("aprobacion", "previa"), j["error"])
        self.assertTrue(os.path.isfile(self.e.app.tareas.ruta_previa(j["id"])))
        self.assertEqual(len(self.finales()), 1)
        self.e.app.tareas.aprobar(j["id"], [])
        j = self.e.esperar(j["id"])
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertNotIn("esperando", j)
        self.assertEqual(len(self.finales()), 2)

    def test_vista_previa_descartada_lo_deja_todo_como_estaba(self):
        for orden in ("rechazar", "cancelar"):
            j = self.manual(previa=True)
            self.assertEqual(j["estado"], "aprobacion", j["error"])
            getattr(self.e.app.tareas, orden)(j["id"])
            self.assertEqual(self.e.app.historial.leer(j["id"])["estado"], "deshecho", orden)
            self.assertFalse(capas.hay(capas.leer(self.reel)))
            self.assertEqual(len(self.finales()), 1)

    def test_vista_previa_en_un_pedido_a_claude(self):
        j = self.ajuste("texto", version=ORIGINAL, previa=True)
        self.assertEqual((j["estado"], j.get("esperando")), ("aprobacion", "previa"), j["error"])
        self.e.app.tareas.aprobar(j["id"], [])
        self.assertEqual(self.e.esperar(j["id"])["estado"], "listo")

    def test_sin_vista_previa_si_hay_que_volver_a_montar(self):
        j = self.ajuste("exito", version=ORIGINAL, previa=True)
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertIn("se monta directamente", " ".join(e["texto"] for e in self.e.app.historial.eventos(j["id"], 0)))

    # ---------- fotogramas para Claude
    def test_claude_recibe_el_video_y_el_tramo_de_cada_nota(self):
        from app.dominio import notas
        n = notas.crear(self.reel, ORIGINAL, {"fotogramas": 60, "fps": 30}, {"alcance": "fotograma", "texto": "x", "fotograma": 15})
        j = self.ajuste("texto", version=ORIGINAL, notas=[n["id"]])
        self.assertEqual(j["estado"], "listo", j["error"])
        c = os.path.join(self.e.app.config.dir_datos, "staging", self.vid, "contexto")
        self.assertTrue(os.path.isfile(os.path.join(c, "vista", "hoja-01.jpg")))
        self.assertIn("cambios_de_plano", leer_json(os.path.join(c, "vista", "indice.json")))
        self.assertGreaterEqual(len(os.listdir(os.path.join(c, "capturas", f"nota-{n['id']:04d}-tramo"))), 3)

    # ---------- entrega y limpieza
    def test_liberar_espacio_solo_quita_lo_que_no_se_usa(self):
        uno = self.manual()
        dos = self.e.trabajo(tipo="render", video=self.vid)          # deja una copia base propia
        base_dos = videos.registro_versiones(self.reel)[dos["salida"]]["base"]
        videos.descartar_version(self.reel, ORIGINAL)                # es la base de «uno»: debe conservarse
        videos.descartar_version(self.reel, dos["salida"])
        nombres = [x["nombre"] for x in entrega.liberables(self.alm, self.vid)]
        self.assertEqual(sorted(nombres), sorted([dos["salida"], base_dos]))
        movidos = []

        def papelera(ruta):
            movidos.append(ruta)
            os.remove(ruta)

        with mock.patch.object(entrega, "a_la_papelera", papelera):
            with self.assertRaises(ErrorUsuario):
                entrega.limpiar(self.alm, self.vid, [uno["salida"], "../proyecto.json", ORIGINAL])
            r = entrega.limpiar(self.alm, self.vid, nombres + [uno["salida"]])
        self.assertEqual((r["quitados"], len(movidos)), (2, 2))
        self.assertTrue(os.path.isfile(os.path.join(self.reel, uno["salida"])))
        self.assertTrue(os.path.isfile(os.path.join(self.reel, ORIGINAL)))
        self.assertNotIn(dos["salida"], videos.registro_versiones(self.reel))


del Base

if __name__ == "__main__":
    unittest.main()
