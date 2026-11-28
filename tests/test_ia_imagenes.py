"""Imágenes con Codex y estilo de carrusel aprendido de capturas (con Codex y Claude de mentira)."""
import json
import os
import unittest

from app.dominio import carruseles, clientes, estilo_carrusel, imagenes_ia, kit, referencias
from app.util import ErrorUsuario, leer_texto

from . import apoyo
from .fixtures.fake_codex import png


class Base(unittest.TestCase):
    def setUp(self):
        self.e = apoyo.Entorno()
        self.carpeta, self.reel = apoyo.cliente_descargandolo(os.path.join(self.e.dir, "Clientes"))
        self.cid = self.e.importar(self.carpeta)
        self.alm = self.e.app.alm
        self.cli = self.alm.cliente(self.cid)
        self.vid = self.alm.videos(self.cli)[0][0]
        self.registro = os.path.join(self.e.dir, "codex.jsonl")
        os.environ["FAKE_REGISTRO_CODEX"] = self.registro
        self.kid = carruseles.crear(self.cli, "Pan")["id"]

    def tearDown(self):
        os.environ.pop("FAKE_REGISTRO_CODEX", None)
        os.environ.pop("CODEX_HOME", None)
        self.e.cerrar()

    def llamadas(self):
        with open(self.registro, encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def imagen(self, esc="exito", **d):
        d = {"tipo": "imagen", "destino": "carrusel", "cliente": self.cid, "carrusel": self.kid, "lamina": 0, **d}
        d["pedido"] = f"{d.get('pedido', 'Una hogaza sobre una mesa')} [[escenario:{esc}]]"
        return self.e.trabajo(**d)

    def aceptar(self, j):
        self.e.app.tareas.aprobar(j["id"])
        return self.e.esperar(j["id"])


class Imagenes(Base):
    def test_se_revisa_antes_de_guardarse_y_se_anota(self):
        antes = clientes.imagenes(self.alm, self.cli)
        os.environ["OPENAI_API_KEY"] = "no-debe-llegar"
        try:
            j = self.imagen()
        finally:
            os.environ.pop("OPENAI_API_KEY")
        self.assertEqual((j["estado"], j["esperando"]), ("aprobacion", "imagen"), j["error"])
        self.assertEqual(clientes.imagenes(self.alm, self.cli), antes)            # todavía no está en el cliente
        ll = self.llamadas()[0]
        self.assertEqual(ll["args"][:4], ["exec", "--sandbox", "workspace-write", "--skip-git-repo-check"])
        self.assertEqual((ll["args"][-1], ll["env"]), ("-", []))
        for trozo in ("$imagegen Una hogaza", "horizontal 3:2", "antes y después", "No escribas texto"):
            self.assertIn(trozo, ll["pedido"])
        self.assertFalse(os.path.exists(ll["cwd"]))
        with self.assertRaisesRegex(ErrorUsuario, "Ya hay un trabajo"):          # una cada vez
            self.imagen()
        j = self.aceptar(j)
        self.assertEqual((j["estado"], j["resultado"]["puesta"]), ("listo", True), j["error"])
        archivo = j["resultado"]["archivo"]
        self.assertIn(archivo, clientes.imagenes(self.alm, self.cli))
        self.assertEqual(carruseles.buscar(self.cli, self.kid)[1]["laminas"][0]["imagen"], archivo)
        origen = leer_texto(os.path.join(os.path.dirname(os.path.join(self.carpeta, archivo)), "ORIGEN.md"))
        self.assertIn("generada con Codex", origen)
        self.assertIn(os.path.basename(archivo), origen)

        j = self.aceptar(self.imagen())                          # otra con la misma descripción no pisa la anterior
        self.assertNotEqual(j["resultado"]["archivo"], archivo)

    def test_descartar_no_deja_nada_y_lamina_cambiada(self):
        j = self.imagen()
        self.e.app.tareas.rechazar(j["id"])
        self.assertEqual(clientes.imagenes(self.alm, self.cli), [])
        j = self.imagen()
        f = carruseles.buscar(self.cli, self.kid)[1]
        d = carruseles.contenido(f)
        d["laminas"][0]["titulo"] = "Otro título"
        carruseles.guardar(self.cli, self.kid, d)
        j = self.aceptar(j)
        self.assertEqual((j["estado"], j["resultado"]["puesta"]), ("listo", False), j["error"])
        self.assertEqual(len(clientes.imagenes(self.alm, self.cli)), 1)

    def test_para_un_video(self):
        j = self.imagen("aparte", destino="video", video=self.vid)
        self.assertEqual(j["estado"], "aprobacion", j["error"])
        self.assertIn("vertical 9:16", self.llamadas()[0]["pedido"])
        j = self.aceptar(j)
        self.assertTrue(j["resultado"]["archivo"].startswith("recursos/ia/ia-"))
        self.assertTrue(os.path.isfile(os.path.join(self.reel, j["resultado"]["archivo"])))
        self.assertFalse(j.get("aplicado"))                          # no cuenta como cambio del video

    def test_fallos_de_codex(self):
        for esc, tipo, texto in (("auth", "autenticacion", "codex login"), ("limite", "limite", "límite"),
                                 ("sin_imagen", "formato", "sin crear ninguna imagen"), ("roto", "validacion", "no es una imagen")):
            j = self.imagen(esc)
            self.assertEqual((j["estado"], j["error"]["tipo"]), ("error", tipo), esc)
            self.assertIn(texto, j["error"]["mensaje"])

    def test_rechaza_pedidos_imposibles(self):
        for d in ({"pedido": ""}, {"lamina": 9}, {"lamina": 2}, {"referencia": "../x.png"}, {"carrusel": "car_0000000000"}):
            base = {"tipo": "imagen", "destino": "carrusel", "cliente": self.cid, "carrusel": self.kid, "lamina": 0, "pedido": "x"}
            with self.assertRaises(ErrorUsuario, msg=str(d)):
                self.e.app.tareas.crear({**base, **d})
        self.e.app.config.datos["codex"]["ruta"] = ""
        original = imagenes_ia.pedido("x", "video")
        self.assertIn("$imagegen x", original)
        import shutil

        busca = shutil.which
        shutil.which = lambda n: None
        try:
            with self.assertRaisesRegex(ErrorUsuario, "No encuentro Codex"):
                self.e.app.tareas.crear({"tipo": "imagen", "destino": "video", "video": self.vid, "pedido": "x"})
            self.assertFalse(self.e.app.codex.comprobar()["disponible"])
        finally:
            shutil.which = busca

    def test_estado(self):
        s = self.e.app.codex.comprobar()
        self.assertEqual((s["disponible"], s["sesion"], s["faltan"]), (True, True, []))


class Estilo(Base):
    def captura(self, color=(180, 83, 31)):
        ficha, destino = referencias.nueva(self.cli, "captura.png")
        with open(destino, "wb") as f:
            f.write(png(120, 150, color))
        ficha["estado"] = "preparando"
        referencias.guardar(self.cli, ficha)
        j = self.e.trabajo(tipo="preparar_ref", cliente=self.cid, referencia=ficha["id"])
        self.assertEqual(j["estado"], "listo", j["error"])
        return ficha["id"]

    def pedir(self, ids, esc="exito", **d):
        return self.e.trabajo(tipo="estilo_carrusel", cliente=self.cid, referencias=ids,
                              pedido=f"x [[escenario:{esc}]]", **d)

    def test_de_capturas_a_estilo_aprobado(self):
        rid = self.captura()
        j = self.pedir([rid])
        self.assertEqual(j["estado"], "listo", j["error"])
        d = estilo_carrusel.leer(self.cli)
        medido = d["borrador"]["paleta"][0]["color"]
        r, g, b = (int(medido[i:i + 2], 16) for i in (1, 3, 5))
        self.assertTrue(abs(r - 180) < 8 and abs(g - 83) < 8 and abs(b - 31) < 8, medido)
        self.assertEqual(d["borrador"]["estilo"]["colores"]["fondo"], medido)
        self.assertEqual(d["borrador"]["estilo"]["letras"], {"titulos": "", "cuerpo": ""})      # no inventa letras
        self.assertIsNone(estilo_carrusel.activo(self.cli))                                     # nada sin aprobar
        antes = kit.leer(self.cli)[0]
        estilo = {**d["borrador"]["estilo"], "colores": {"fondo": "#FFF8EE", "texto": "#2B1D12", "acento": medido,
                                                          "secundario": ""}}
        d = estilo_carrusel.aprobar(self.alm, self.cli, estilo, False)
        self.assertEqual((d["activo"], d["borrador"], kit.leer(self.cli)[0]), (1, None, antes))
        self.assertIn("Título grande arriba", estilo_carrusel.legible(self.cli))

        self.assertEqual(self.pedir([rid])["estado"], "listo")
        estilo_carrusel.aprobar(self.alm, self.cli, estilo, True)
        marca = kit.leer(self.cli)[0]["colores"]
        self.assertEqual((marca["fondo"], marca["secundario"]), ("#FFF8EE", antes["colores"]["secundario"]))
        estilo_carrusel.usar(self.cli, 0)
        self.assertEqual(estilo_carrusel.estilo_imagen(self.cli), "")
        estilo_carrusel.usar(self.cli, 1)
        j = self.imagen()                                            # el estilo aprobado llega a Codex
        self.assertIn("Ilustración plana", self.llamadas()[-1]["pedido"])

    def test_el_estilo_llega_al_carrusel(self):
        self.pedir([self.captura()])
        estilo_carrusel.aprobar(self.alm, self.cli, estilo_carrusel.leer(self.cli)["borrador"]["estilo"], False)
        capturado = {}
        original = self.e.app.puente.ejecutar

        def mirar(texto, cwd, *a, **k):
            capturado["estilo"] = leer_texto(os.path.join(cwd, "contexto", "estilo-carrusel.md"))
            return original(texto, cwd, *a, **k)

        self.e.app.puente.ejecutar = mirar
        j = self.e.trabajo(tipo="carrusel", cliente=self.cid, origen={"tipo": "texto"}, pedido="Pan")
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertIn("Pregunta directa", capturado["estilo"])

    def test_colores_propios_y_colores_inventados(self):
        rid = self.captura()
        j = self.pedir([rid], colores=["2b1d12", "#2B1D12", ""])
        self.assertEqual(estilo_carrusel.leer(self.cli)["borrador"]["estilo"]["colores"]["fondo"], "#2B1D12", j["error"])
        self.assertEqual(estilo_carrusel.leer(self.cli)["colores_propios"], ["#2B1D12"])
        self.assertEqual(self.pedir([rid], "color_inventado")["estado"], "listo")
        self.assertNotEqual(estilo_carrusel.leer(self.cli)["borrador"]["estilo"]["colores"]["fondo"], "")
        self.assertEqual(self.pedir([rid], "color_terco")["estado"], "listo")
        self.assertEqual(estilo_carrusel.leer(self.cli)["borrador"]["estilo"]["colores"]["fondo"], "")
        for d in ({"referencias": []}, {"referencias": ["ref_0000000000"]}, {"referencias": [rid], "colores": ["rojo"]}):
            with self.assertRaises(ErrorUsuario, msg=str(d)):
                self.e.app.tareas.crear({"tipo": "estilo_carrusel", "cliente": self.cid, **d})


if __name__ == "__main__":
    unittest.main()
