"""Carruseles hechos a mano: borrador, revisión, imágenes por versiones, aprobación y rutas."""
import copy
import os
import threading
import unittest

from PIL import Image

from app.dominio import carruseles, kit, perfil
from app.servidor import http as servidor
from app.util import ErrorUsuario, huella

from . import apoyo, test_servidor

COLORES = {"fondo": "#F3F0E8", "texto": "#202020", "acento": "#1F5E3A", "secundario": "#D9D2C4"}


class Base(unittest.TestCase):
    def setUp(self):
        self.e = apoyo.Entorno()
        self.carpeta, _ = apoyo.cliente_descargandolo(os.path.join(self.e.dir, "Clientes"), con_video=False)
        self.cid = self.e.importar(self.carpeta)
        self.alm = self.e.app.alm
        self.cli = self.alm.cliente(self.cid)
        kit.guardar(self.alm, self.cli, {"colores": COLORES, "firma": {"usuario": "demo"}})
        self.foto = "Mi estilo/imagenes/foto.png"
        ruta = os.path.join(self.carpeta, *self.foto.split("/"))
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        Image.new("RGB", (400, 300), (200, 30, 40)).save(ruta)

    def tearDown(self):
        self.e.cerrar()

    def completo(self, formato="4x5", **extra):
        return {"formato": formato, "descripcion": "Guárdalo para después.", "etiquetas": ["#consejos", "masa_madre"],
                "laminas": [
                    {"plantilla": "portada", "titulo": "Tres ideas para *dormir* mejor", "subtitulo": "Desliza"},
                    {"plantilla": "punto", "numero": "01", "titulo": "Baja el ritmo", "texto": "Apaga las pantallas.",
                     "imagen": self.foto},
                    {"plantilla": "lista", "titulo": "En tu cuarto", "elementos": ["Oscuro", "Silencio", "Fresco"],
                     "fondo": "secundario"},
                    {"plantilla": "cierre", "titulo": "Empieza hoy", "llamada": "Guárdalo", "fondo": "acento"}], **extra}

    def nuevo(self, **extra):
        kid = carruseles.crear(self.cli, "Dormir mejor")["id"]
        carruseles.guardar(self.cli, kid, self.completo(**extra))
        return kid

    def errores(self, d):
        return [(x["lamina"], x["texto"]) for x in carruseles.revisar(self.alm, self.cli, carruseles.normal(d))["errores"]]


class Borrador(Base):
    def test_nace_en_su_carpeta_y_no_pisa_otro(self):
        a = carruseles.crear(self.cli, "  Dormir   mejor ")
        b = carruseles.crear(self.cli, "Dormir mejor")
        self.assertEqual(a["titulo"], "Dormir mejor")
        self.assertEqual(len(os.listdir(carruseles.raiz(self.cli))), 2)
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual([x["estado"] for x in carruseles.listar(self.cli)], ["borrador", "borrador"])
        with self.assertRaises(ErrorUsuario):
            carruseles.crear(self.cli, " ")
        with self.assertRaises(ErrorUsuario):
            carruseles.crear(self.cli, "x", "9x16")

    def test_admite_borradores_a_medias_pero_no_formas_rotas(self):
        kid = carruseles.crear(self.cli, "x")["id"]
        carruseles.guardar(self.cli, kid, {"formato": "1x1", "laminas": [{"plantilla": "lista", "titulo": ""}]})
        for malo in ({"formato": "4x5", "laminas": []}, {"formato": "4x5", "laminas": [{"plantilla": "otra"}]},
                     {"formato": "4x5", "laminas": [{"plantilla": "cierre", "imagen": "x"}]},
                     {"formato": "4x5", "laminas": [{"plantilla": "punto", "color": "#000000"}]},
                     {"formato": "4x5", "laminas": [{"plantilla": "punto", "fondo": "#000000"}]},
                     {"formato": "4x5", "laminas": [{"plantilla": "punto"}] * 21}):
            with self.assertRaises(ErrorUsuario, msg=str(malo)[:80]):
                carruseles.guardar(self.cli, kid, malo)

    def test_revision(self):
        self.assertEqual(self.errores(self.completo()), [])
        perfil.guardar(self.cli, {"tono": {"prohibidas": ["Garantizado", "sin riesgos"]}, "ritmo": {"palabras": 8}})          # la lámina 2, alargada abajo, pasa de 8
        d = self.completo()
        d["laminas"][0]["titulo"] = "Resultado GARANTIZADÓ"
        d["laminas"][1]["texto"] = "x" * 321
        d["laminas"][2]["elementos"] = ["Solo uno"]
        d["laminas"][3]["titulo"] = ""
        d["laminas"][1]["imagen"] = "../fuera.png"
        d["laminas"][3]["llamada"] = "Escríbenos 👇"
        d["descripcion"] = "Es SIN   RIESGOS " + "a" * 2200
        d["etiquetas"] = ["con espacios"]
        texto = " | ".join(f"{n}:{t}" for n, t in self.errores(d))
        for trozo in ("1:Usa «Garantizado»", "2:«Texto» tiene 321", "2:La imagen", "3:La lista", "4:Falta «Título»", "4:Los emojis",
                      "None:La etiqueta", "None:La descripción", "None:Usa «sin riesgos»"):
            self.assertIn(trozo, texto)
        largo = self.completo()
        largo["laminas"][1]["texto"] = "Apaga las pantallas una hora antes de acostarte."
        avisos = carruseles.revisar(self.alm, self.cli, carruseles.normal(largo))["avisos"]
        self.assertEqual([a["lamina"] for a in avisos if "palabras" in a["texto"]], [2])
        self.assertIn("de 2 a 10", self.errores({"formato": "4x5", "laminas": [{"plantilla": "portada", "titulo": "a"}]})[0][1])


class Imagenes(Base):
    def pixel(self, cliente_kid, n, i, xy):
        with Image.open(carruseles.imagen(self.cli, cliente_kid, n, i)) as im:
            return im.convert("RGB").getpixel(xy)

    def cerca(self, color, hexa):
        esperado = tuple(int(hexa[i:i + 2], 16) for i in (1, 3, 5))
        self.assertLess(max(abs(a - b) for a, b in zip(color, esperado)), 6, f"{color} ≠ {hexa}")

    def test_jpeg_con_las_medidas_y_colores_del_cliente(self):
        kid = self.nuevo()
        f = carruseles.generar(self.alm, self.cli, kid)
        self.assertEqual(f["versiones"][0]["archivos"], [f"v001/{i:02d}.jpg" for i in range(1, 5)])
        for i in range(1, 5):
            ruta = carruseles.imagen(self.cli, kid, 1, i)
            with Image.open(ruta) as im:
                self.assertEqual((im.format, im.size, im.mode), ("JPEG", (1080, 1350), "RGB"))
            self.assertLess(os.path.getsize(ruta), 8 * 1024 ** 2)
        self.cerca(self.pixel(kid, 1, 1, (5, 5)), COLORES["fondo"])
        self.cerca(self.pixel(kid, 1, 3, (5, 5)), COLORES["secundario"])
        self.cerca(self.pixel(kid, 1, 4, (5, 5)), COLORES["acento"])
        self.cerca(self.pixel(kid, 1, 2, (540, 1000)), "#C81E28")                 # la foto del cliente
        self.cerca(self.pixel(kid, 1, 2, (97, 1350 - 96 - 64 - 40 - 2)), COLORES["fondo"])          # esquina redondeada
        # nada se sale del margen
        with Image.open(carruseles.imagen(self.cli, kid, 1, 3)) as im:
            fondo = Image.new("RGB", im.size, im.getpixel((5, 5)))
            from PIL import ImageChops
            x0, y0, x1, y1 = ImageChops.difference(im, fondo).point(lambda v: 255 if v > 30 else 0).getbbox()
        self.assertGreaterEqual(min(x0, y0), 90)
        self.assertLessEqual(max(x1 - 1080, y1 - 1350), -80)

    def test_cuadrado_e_imagen_en_la_portada(self):
        d = self.completo("1x1")
        d["laminas"][0]["imagen"] = self.foto
        kid = carruseles.crear(self.cli, "c", "1x1")["id"]
        carruseles.guardar(self.cli, kid, d)
        carruseles.generar(self.alm, self.cli, kid)
        with Image.open(carruseles.imagen(self.cli, kid, 1, 1)) as im:
            self.assertEqual(im.size, (1080, 1080))
        self.cerca(self.pixel(kid, 1, 1, (5, 5)), "#C81E28")
        self.cerca(self.pixel(kid, 1, 1, (5, 1070)), COLORES["fondo"])

    def test_versiones_que_no_cambian_y_aprobacion(self):
        kid = self.nuevo()
        carpeta = carruseles.buscar(self.cli, kid)[0]
        carruseles.generar(self.alm, self.cli, kid)
        primera = [huella(carruseles.imagen(self.cli, kid, 1, i)) for i in range(1, 5)]
        self.assertEqual(len(carruseles.generar(self.alm, self.cli, kid)["versiones"]), 1)       # nada cambió
        with self.assertRaises(ErrorUsuario):
            carruseles.aprobar(self.alm, self.cli, kid, 1, False)
        f = carruseles.aprobar(self.alm, self.cli, kid, 1, True)
        self.assertEqual(carruseles.estado(f)["estado"], "aprobado")

        d = self.completo()
        d["laminas"][0]["titulo"] = "Otro título"
        f = carruseles.guardar(self.cli, kid, d)
        self.assertEqual(carruseles.estado(f), {"estado": "aprobado_con_cambios", "sin_generar": True})
        f = carruseles.generar(self.alm, self.cli, kid)
        self.assertEqual([v["n"] for v in f["versiones"]], [1, 2])
        self.assertEqual(f["aprobada"]["version"], 1)                                     # sigue valiendo la aprobada
        self.assertEqual([huella(carruseles.imagen(self.cli, kid, 1, i)) for i in range(1, 5)], primera)
        self.assertEqual(carruseles.listar(self.cli)[0]["portada"], 1)
        self.assertIsNone(carruseles.retirar(self.cli, kid)["aprobada"])

        with open(os.path.join(carpeta, "v002", "01.jpg"), "ab") as x:
            x.write(b"x")
        with self.assertRaises(ErrorUsuario):
            carruseles.aprobar(self.alm, self.cli, kid, 2, True)
        self.assertFalse([n for n in os.listdir(carpeta) if n.startswith("_")])

    def test_no_pisa_restos_y_cambiar_la_marca_da_otra_version(self):
        kid = self.nuevo()
        carpeta = carruseles.buscar(self.cli, kid)[0]
        resto = apoyo.escribir(os.path.join(carpeta, "v001", "mio.txt"), "no tocar")
        f = carruseles.generar(self.alm, self.cli, kid)
        self.assertEqual(f["versiones"][0]["n"], 2)
        self.assertTrue(os.path.isfile(resto))
        kit.guardar(self.alm, self.cli, {"colores": {**COLORES, "fondo": "#FFFFFF"}})
        self.assertEqual([v["n"] for v in carruseles.generar(self.alm, self.cli, kid)["versiones"]], [2, 3])

    def test_prohibida_despues_y_texto_que_no_cabe(self):
        kid = self.nuevo()
        carruseles.generar(self.alm, self.cli, kid)
        perfil.guardar(self.cli, {"tono": {"prohibidas": ["dormir"]}})
        with self.assertRaisesRegex(ErrorUsuario, "dormir"):
            carruseles.aprobar(self.alm, self.cli, kid, 1, True)
        perfil.guardar(self.cli, {})
        d = self.completo()
        d["laminas"][0]["titulo"] = "m" * 80                          # una sola palabra, imposible de partir
        carruseles.guardar(self.cli, kid, d)
        with self.assertRaisesRegex(ErrorUsuario, "Lámina 1: El texto no cabe"):
            carruseles.generar(self.alm, self.cli, kid)
        carpeta, f = carruseles.buscar(self.cli, kid)
        self.assertEqual(len(f["versiones"]), 1)
        self.assertEqual(sorted(os.listdir(carpeta)), ["carrusel.json", "v001"])

    def test_vista_previa_no_toca_el_carrusel_y_archivar_no_destruye(self):
        kid = self.nuevo()
        carpeta = carruseles.buscar(self.cli, kid)[0]
        antes = apoyo.arbol(carpeta)
        d = self.completo()
        d["laminas"][0]["titulo"] = "Sin guardar"
        r = carruseles.vista(self.alm, self.cli, kid, d)
        self.assertEqual(len(r["imagenes"]), 4)
        self.assertTrue(r["imagenes"][0].startswith("data:image/jpeg;base64,"))
        self.assertEqual(apoyo.arbol(carpeta), antes)
        self.assertEqual([n for n in os.listdir(self.alm.cache) if n.startswith("carrusel-")], [])
        carruseles.archivar(self.cli, kid)
        self.assertEqual(carruseles.listar(self.cli), [])
        self.assertTrue(os.listdir(os.path.join(self.carpeta, "_editor", "papelera")))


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

    def test_recorrido(self):
        base = f"/api/clientes/{self.cid}/carruseles"
        estado, d, _ = self.pedir("POST", base, {"titulo": "Dormir mejor"})
        self.assertEqual(estado, 200)
        url = f"{base}/{d['id']}"
        estado, d, _ = self.pedir("GET", url)
        self.assertEqual((estado, d["carrusel"]["estado"], d["imagenes"]), (200, "borrador", [self.foto]))
        self.assertEqual(self.pedir("POST", url + "/generar", {})[0], 400)          # faltan textos
        estado, d, _ = self.pedir("PUT", url, copy.deepcopy(self.completo()))
        self.assertEqual((estado, d["revision"]["errores"]), (200, []))
        self.assertEqual(self.pedir("POST", url + "/vista", self.completo())[0], 200)
        estado, d, _ = self.pedir("POST", url + "/generar", {})
        self.assertEqual((estado, d["estado"]), (200, "por_aprobar"))
        self.assertIn("#consejos", d["versiones"][0]["publicacion"])
        self.assertEqual(self.pedir("POST", url + "/aprobar", {"version": 1})[0], 400)
        self.assertEqual(self.pedir("POST", url + "/aprobar", {"version": 1, "revisado": True})[1]["estado"], "aprobado")
        estado, datos, cab = self.pedir("GET", url + "/imagen?v=1&i=1&descargar=1")
        self.assertEqual((estado, datos[:2], cab["Content-Type"]), (200, b"\xff\xd8", "image/jpeg"))
        self.assertIn("dormir-mejor-v1-01.jpg", cab["Content-Disposition"])
        for malo in ("?v=1&i=9", "?v=7&i=1", "?v=1&i=0", "?v=x&i=1"):
            self.assertIn(self.pedir("GET", url + "/imagen" + malo)[0], (400, 404), malo)
        self.assertEqual(self.pedir("GET", url, sesion=False)[0], 401)
        self.assertEqual(self.pedir("POST", url + "/archivar", {}, origen=False)[0], 403)
        self.assertEqual(self.pedir("GET", base + "/car_0000000000")[0], 404)


if __name__ == "__main__":
    unittest.main()
