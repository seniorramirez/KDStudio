import os
import unicodedata
import unittest

from app.dominio import clientes, videos
from app.motores.descargandolo import reubicar, reubicar_plan
from app.util import ErrorUsuario

from . import apoyo


class Carpetas(unittest.TestCase):
    def setUp(self):
        self.e = apoyo.Entorno()
        self.base = os.path.join(self.e.dir, "Clientes")
        self.alm = self.e.app.alm

    def tearDown(self):
        self.e.cerrar()

    def test_escanear_no_toca_nada_y_reconoce_ambos_motores(self):
        apoyo.cliente_descargandolo(self.base, con_video=False)
        apoyo.cliente_codex(self.base)
        antes = apoyo.arbol(self.base)
        r = clientes.escanear(self.alm, self.base)
        self.assertEqual(apoyo.arbol(self.base), antes)
        por = {c["motor"]: c for c in r["clientes"]}
        self.assertEqual(sorted(por), ["codex", "descargandolo"])
        self.assertEqual(por["codex"]["nombre"], "Dr. Ejemplo Pérez")
        self.assertEqual(por["codex"]["mapa"]["marca_carpeta"], "VIDEOS/marca")
        self.assertEqual(por["codex"]["mapa"]["reglas"], "TEXTOS/Reglas-de-estilo.md")
        self.assertEqual(por["descargandolo"]["videos"], 1)

    def test_nombres_con_tildes_descompuestas(self):
        c, _ = apoyo.cliente_descargandolo(self.base, con_video=False)
        os.rename(os.path.join(c, "Música"), os.path.join(c, unicodedata.normalize("NFD", "Música")))
        mapa = self.alm.motores["descargandolo"].mapa(c)
        self.assertTrue(os.path.isdir(os.path.join(c, mapa["musica"])))

    def test_importar_solo_anade_lo_propio_y_es_repetible(self):
        c, _ = apoyo.cliente_descargandolo(self.base, con_video=False)
        antes = apoyo.arbol(c)
        cid = self.e.importar(c)
        despues = apoyo.arbol(c)
        self.assertTrue(all(despues[k] == v for k, v in antes.items()))
        nuevos = {k.replace("\\", "/") for k in set(despues) - set(antes)}
        self.assertTrue(all(k.startswith("_editor") or "/trabajo/app" in k for k in nuevos), nuevos)
        self.assertEqual(self.e.importar(c), cid)
        self.assertEqual(len(self.alm.clientes()), 1)

    def test_video_copiado_recibe_otro_id(self):
        import shutil
        c, reel = apoyo.cliente_descargandolo(self.base, con_video=False)
        cid = self.e.importar(c)
        shutil.copytree(reel, reel + " copia")
        ids = [v for v, _ in self.alm.videos(self.alm.cliente(cid))]
        self.assertEqual(len(set(ids)), 2)

    def test_crear_cliente_y_video(self):
        cid = clientes.crear(self.alm, "Nueva Marca", "descargandolo")
        c = self.alm.cliente(cid)
        self.assertTrue(os.path.isfile(os.path.join(c["ruta"], "Mi estilo", "marca.json")))
        destino = clientes.destino_subida(self.alm, c, "toma", "../../mi toma.mp4")
        self.assertEqual(os.path.dirname(destino), os.path.join(c["ruta"], "Tomas"))
        apoyo.video(destino)
        vid = videos.crear(self.alm, cid, "Primer: tema?", os.path.basename(destino), "2026-03-04")
        info = videos.info(self.alm, vid)
        self.assertEqual(info["versiones"][0]["modo"], "toma")
        self.assertTrue(info["toma_ok"])
        with self.assertRaises(ErrorUsuario):
            videos.crear(self.alm, cid, "Primer: tema?", "", "2026-03-04")
        with self.assertRaises(ErrorUsuario):
            clientes.crear(self.alm, "Nueva Marca", "descargandolo")

    def test_subidas_hostiles(self):
        c, _ = apoyo.cliente_descargandolo(self.base, con_video=False)
        cli = self.alm.cliente(self.e.importar(c))
        for destino, nombre in (("toma", "virus.exe"), ("toma", ".."), ("otro", "a.mp4"), ("logo", "a.mp4")):
            with self.assertRaises(ErrorUsuario):
                clientes.destino_subida(self.alm, cli, destino, nombre)
        self.assertTrue(clientes.destino_subida(self.alm, cli, "toma", "CON.mp4").endswith("_CON.mp4"))
        with self.assertRaises(ErrorUsuario):
            clientes.archivo_cliente(cli, "../../config/config.json")

    def test_contexto_codex(self):
        c, reel = apoyo.cliente_codex(self.base)
        cli = self.alm.cliente(self.e.importar(c, "codex"))
        x = self.alm.motor(cli).contexto(cli, reel, "completo")
        self.assertEqual(x["subtitulos"][0]["texto"], "Hola")
        self.assertEqual(x["graficos"][0]["caja"], [0, 0, 1, 1])

    def test_toma_fuera_del_cliente_bloquea_el_montaje(self):
        c, reel = apoyo.cliente_descargandolo(self.base, con_video=False)
        fuera = apoyo.video(os.path.join(self.e.dir, "fuera.mp4"))
        apoyo.escribir(os.path.join(reel, "proyecto.json"), {"titulo": "x", "toma": fuera})
        cli = self.alm.cliente(self.e.importar(c))
        m = self.alm.motor(cli)
        self.assertIsNone(m.toma(cli, reel))
        with self.assertRaisesRegex(ErrorUsuario, "toma"):
            m.pasos(cli, reel, "FINAL - x v2.mp4")

    def test_deduce_correcciones_claves_y_tramos_ocultos(self):
        c, reel = apoyo.cliente_descargandolo(self.base, con_video=False)
        palabras = [{"w": "Hola", "s": 0.0, "e": 0.3}, {"w": "nace", "s": 0.4, "e": 0.6}, {"w": "KB,", "s": 0.7, "e": 0.9}]
        apoyo.escribir(os.path.join(reel, "trabajo", "palabras-corte.json"), {"duracion": 1.0, "palabras": palabras})
        apoyo.escribir(os.path.join(reel, "trabajo", "subtitulos.json"), [
            {"s": 0.4, "e": 0.6, "clave": False, "palabras": [{"w": "nace", "s": 0.4, "e": 0.6}]},
            {"s": 0.7, "e": 0.9, "clave": True, "palabras": [{"w": "KD", "s": 0.7, "e": 0.9}]}])
        cli = self.alm.cliente(self.e.importar(c))
        x = self.alm.motor(cli)._inferir_subtitulos(reel)
        self.assertEqual(x, {"claves": "KD", "corregir": "KB=KD", "ocultar": "0-0.3"})

    def test_validacion_rechaza_rutas_y_valores_peligrosos(self):
        c, reel = apoyo.cliente_descargandolo(self.base, con_video=False)
        cli = self.alm.cliente(self.e.importar(c))
        m = self.alm.motor(cli)
        secreto = apoyo.escribir(os.path.join(self.e.dir, "secreto.png"), "x").replace("\\", "/")
        casos = {
            "plan.json": '{"apoyos":[{"tipo":"imagen","inicio":0,"fin":1,"archivo":"%s"}]}' % secreto,
            "estilo/marca.json": '{"colores":{"azul":"red;}</style><script>"}}',
            "efectos.json": '[{"file":"../../x.wav","t":0,"db":-20}]',
        }
        for nombre, texto in casos.items():
            self.assertTrue(m.validar(cli, reel, {nombre: texto}, "completo"), nombre)
        self.assertTrue(m.validar(cli, reel, {"plan.json": '{"tarjetas":[{"t":0,"titulo":"a","color":"x\\" onload=\\""}]}'}, "completo"))
        bueno = '{"gancho":{"lineas":["A"],"hasta":1},"planos":"auto","apoyos":[{"tipo":"lista","inicio":0,"fin":1}]}'
        self.assertEqual(m.validar(cli, reel, {"plan.json": bueno}, "completo"), [])


class Reloj(unittest.TestCase):
    antes = [[0.0, 5.0], [6.0, 10.0]]
    despues = [[0.0, 2.0], [6.0, 10.0]]        # se quitan los segundos 2-5 de la toma

    def test_reubicar(self):
        self.assertEqual(reubicar(1.0, self.antes, self.despues), (1.0, True))
        self.assertEqual(reubicar(6.0, self.antes, self.despues), (3.0, True))
        self.assertEqual(reubicar(3.0, self.antes, self.despues), (2.0, False))

    def test_reubicar_plan(self):
        p = reubicar_plan({"apoyos": [{"inicio": 6.0, "fin": 8.0}, {"inicio": 2.5, "fin": 4.5}],
                           "tarjetas": [{"t": 3.0}, {"t": 7.0}]}, self.antes, self.despues)
        self.assertEqual(p["apoyos"], [{"inicio": 3.0, "fin": 5.0}])
        self.assertEqual(p["tarjetas"], [{"t": 4.0}])


if __name__ == "__main__":
    unittest.main()
