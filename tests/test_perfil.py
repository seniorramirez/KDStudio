"""Cuestionario y kit de marca de cada cliente."""
import os
import threading
import unittest

from app.dominio import kit, perfil
from app.servidor import http as servidor
from app.util import ErrorUsuario, huella, leer_json

from . import apoyo, test_servidor


class Base(unittest.TestCase):
    def setUp(self):
        self.e = apoyo.Entorno()
        self.carpeta, _ = apoyo.cliente_descargandolo(os.path.join(self.e.dir, "Clientes"), con_video=False)
        self.cid = self.e.importar(self.carpeta)
        self.alm = self.e.app.alm
        self.cli = self.alm.cliente(self.cid)

    def tearDown(self):
        self.e.cerrar()


class Cuestionario(Base):
    def test_empieza_vacio_y_no_escribe_nada(self):
        d = perfil.leer(self.cli)
        self.assertEqual((d["respuestas"], d["actualizado"]), ({}, None))
        self.assertEqual(perfil.avance({})["hechas"], 0)
        self.assertFalse(os.path.exists(perfil.ruta(self.cli)))

    def test_guarda_limpio_y_respalda_lo_anterior(self):
        perfil.guardar(self.cli, {"tono": {"adjetivos": ["  Cercana ", "", "Clara"], "trato": "usted", "frases": [""]},
                                  "ritmo": {"por_semana": 3, "dias": ["vie", "lun"], "horas": ["19:00", "9.30", "19:00"]},
                                  "marca": {"que_hace": "  "}})
        r = perfil.leer(self.cli)["respuestas"]
        self.assertEqual(r["tono"], {"adjetivos": ["Cercana", "Clara"], "trato": "usted"})
        self.assertEqual(r["ritmo"], {"por_semana": 3, "dias": ["lun", "vie"], "horas": ["09:30", "19:00"]})
        self.assertNotIn("marca", r)
        self.assertEqual(perfil.avance(r)["hechas"], 5)
        perfil.guardar(self.cli, {"tono": {"trato": "tu"}})
        respaldos = os.listdir(os.path.join(self.carpeta, "_editor", "respaldos"))
        self.assertEqual(len([x for x in respaldos if x.endswith("perfil.json")]), 1)

    def test_rechaza_lo_que_no_corresponde(self):
        for malo in ({"otro": {}}, {"tono": {"inventado": "x"}}, {"tono": {"trato": "señoría"}},
                     {"ritmo": {"por_semana": 40}}, {"ritmo": {"por_semana": True}}, {"ritmo": {"horas": ["25:00"]}},
                     {"ritmo": {"dias": ["lunes"]}}, {"tono": {"adjetivos": ["a"] * 6}}, {"publico": {"edad": "x" * 201}},
                     {"marca": {"que_hace": 5}}, None):
            with self.assertRaises(ErrorUsuario, msg=str(malo)):
                perfil.guardar(self.cli, malo)
        self.assertFalse(os.path.exists(perfil.ruta(self.cli)))


class Kit(Base):
    BUENO = {"colores": {"fondo": "#f3f0e8", "texto": "#292A27", "acento": "#778064", "secundario": "#D9D2C4"},
             "fuentes": {"titulos": "", "cuerpo": ""}, "firma": {"usuario": "clinica.demo", "cargo": "  Estética  "}, "logo": ""}

    def test_propone_colores_de_la_skill_sin_tocar_su_marca(self):
        original = os.path.join(self.carpeta, "Mi estilo", "marca.json")
        apoyo.escribir(original, {"canal": "x", "colores": {"azul": "#1400fe", "raro": "azul"}})
        antes = huella(original)
        self.assertEqual(kit.sugeridos(self.alm, self.cli), [{"nombre": "azul", "color": "#1400FE"}])
        guardado = kit.guardar(self.alm, self.cli, self.BUENO)
        self.assertEqual(guardado["colores"]["fondo"], "#F3F0E8")
        self.assertEqual(guardado["firma"], {"usuario": "@clinica.demo", "nombre": "", "cargo": "Estética"})
        self.assertEqual(huella(original), antes)
        self.assertEqual(leer_json(os.path.join(self.carpeta, "_editor", "marca.json"))["colores"]["acento"], "#778064")

    def test_sin_guardar_hay_valores_neutros(self):
        datos, guardado = kit.leer(self.cli)
        self.assertFalse(guardado)
        self.assertEqual(datos["colores"]["fondo"], "#FFFFFF")
        self.assertTrue(all(x["ok"] for x in kit.revisar(datos["colores"])))

    def test_contraste(self):
        self.assertAlmostEqual(kit.contraste("#000000", "#FFFFFF"), 21, places=1)
        self.assertAlmostEqual(kit.contraste("#777777", "#777777"), 1)
        malos = kit.revisar({"fondo": "#FFFFFF", "texto": "#EEEEEE", "acento": "#000000", "secundario": "#FFFFFF"})
        self.assertEqual([x["ok"] for x in malos], [False, True, False])

    def test_letras_y_logo_solo_del_cliente_o_del_equipo(self):
        apoyo.escribir(os.path.join(self.carpeta, "Mi estilo", "tipografias", "Propia.ttf"), "falsa")
        apoyo.escribir(os.path.join(self.carpeta, "Mi estilo", "logos", "logo.png"), "falso")
        self.assertIn("Propia.ttf", kit.fuentes_disponibles(self.alm, self.cli)["cliente"])
        logo = "Mi estilo/logos/logo.png"
        g = kit.guardar(self.alm, self.cli, {**self.BUENO, "fuentes": {"titulos": "Propia.ttf"}, "logo": logo})
        self.assertEqual((g["fuentes"]["titulos"], g["logo"]), ("Propia.ttf", logo))
        for malo in ({"fuentes": {"titulos": "../x.ttf"}}, {"fuentes": {"cuerpo": "NoExiste.ttf"}}, {"logo": "../fuera.png"},
                     {"colores": {"fondo": "blanco"}}, {"firma": {"usuario": "con espacios"}}):
            with self.assertRaises(ErrorUsuario, msg=str(malo)):
                kit.guardar(self.alm, self.cli, {**self.BUENO, **malo})


class Rutas(Base):
    pedir = test_servidor.Servidor.pedir

    def setUp(self):
        super().setUp()
        self.srv = servidor.crear(self.e.app, 0)
        self.puerto = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def test_perfil_kit_y_letra(self):
        base = f"/api/clientes/{self.cid}"
        estado, d, _ = self.pedir("GET", base + "/perfil")
        self.assertEqual((estado, d["avance"]["hechas"]), (200, 0))
        self.assertEqual([b["id"] for b in d["cuestionario"]], ["marca", "tono", "publico", "temas", "ritmo", "objetivo"])
        estado, d, _ = self.pedir("PUT", base + "/perfil", {"respuestas": {"tono": {"trato": "tu"}}})
        self.assertEqual((estado, d["avance"]["hechas"]), (200, 1))
        self.assertEqual(self.pedir("PUT", base + "/perfil", {"respuestas": {"x": {}}})[0], 400)
        self.assertEqual(self.pedir("PUT", base + "/perfil", {"respuestas": {}}, origen=False)[0], 403)

        estado, d, _ = self.pedir("PUT", base + "/kit", Kit.BUENO)
        self.assertEqual((estado, d["guardado"]), (200, True))
        self.assertEqual(len(d["contraste"]), 3)

        apoyo.escribir(os.path.join(self.carpeta, "Mi estilo", "tipografias", "Propia.ttf"), "falsa")
        estado, datos, cab = self.pedir("GET", base + "/fuente?n=Propia.ttf")
        self.assertEqual((estado, datos, cab["Content-Type"]), (200, b"falsa", "font/ttf"))
        for malo in ("..%2F..%2Fconfig.json", "NoExiste.ttf", ""):
            self.assertEqual(self.pedir("GET", base + "/fuente?n=" + malo)[0], 404, malo)
        self.assertEqual(self.pedir("GET", base + "/fuente?n=Propia.ttf", sesion=False)[0], 401)


if __name__ == "__main__":
    unittest.main()
