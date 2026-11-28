"""Claude propone el perfil, da ideas y escribe carruseles (con un Claude de mentira)."""
import json
import os
import unittest
from datetime import date

from app.dominio import carruseles, ideas, perfil
from app.util import ErrorUsuario, leer_json, leer_texto

from . import apoyo


class Base(unittest.TestCase):
    def setUp(self):
        self.e = apoyo.Entorno()
        self.carpeta, self.reel = apoyo.cliente_descargandolo(os.path.join(self.e.dir, "Clientes"))
        self.cid = self.e.importar(self.carpeta)
        self.alm = self.e.app.alm
        self.cli = self.alm.cliente(self.cid)
        self.vid = self.alm.videos(self.cli)[0][0]
        self.registro = os.path.join(self.e.dir, "llamadas.jsonl")
        os.environ["FAKE_REGISTRO"] = self.registro

    def tearDown(self):
        os.environ.pop("FAKE_REGISTRO", None)
        os.environ.pop("FAKE_PISAR", None)
        self.e.cerrar()

    def llamadas(self):
        with open(self.registro, encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def pedir(self, esc="exito", **d):
        d.setdefault("cliente", self.cid)
        d["pedido"] = f"{d.get('pedido', 'algo')} [[escenario:{esc}]]"
        return self.e.trabajo(**d)

    def nuevo(self, esc="exito", origen=None, **d):
        return self.pedir(esc, tipo="carrusel", origen=origen or {"tipo": "texto"}, **d)


class Perfil(Base):
    def test_propone_sin_guardar_y_descarta_lo_que_no_vale(self):
        j = self.pedir(tipo="perfil_ia")
        self.assertEqual(j["estado"], "listo", j["error"])
        p = {(x["bloque"], x["campo"]): x["valor"] for x in j["resultado"]["propuestas"]}
        self.assertEqual(p, {("tono", "adjetivos"): ["Cercana", "Clara"], ("tono", "trato"): "tu", ("ritmo", "por_semana"): 3,
                             ("ritmo", "dias"): ["lun", "vie"]})
        self.assertFalse(os.path.exists(perfil.ruta(self.cli)))
        llamada = self.llamadas()[0]
        a = llamada["args"]
        self.assertEqual(a[a.index("--tools") + 1], "Read,Glob,Grep")             # solo puede leer
        self.assertIn("--restricted", a)
        self.assertFalse(os.path.exists(llamada["cwd"]))                          # la copia temporal se limpia


class Ideas(Base):
    def test_fechas_segun_el_ritmo(self):
        lunes = date(2026, 11, 23)
        ritmo = {"por_semana": 2, "dias": ["lun", "mie", "vie"]}
        self.assertEqual(ideas.fechas(ritmo, [], 4, lunes), ["2026-11-25", "2026-11-27", "2026-11-30", "2026-12-02"])
        self.assertEqual(ideas.fechas(ritmo, ["2026-11-25"], 2, lunes), ["2026-11-27", "2026-11-30"])
        self.assertEqual(ideas.fechas({"por_semana": 1}, [], 2, lunes), ["2026-11-25", "2026-12-02"])
        self.assertEqual(ideas.fechas({"dias": ["dom"]}, [], 1, lunes), ["2026-11-29"])
        self.assertEqual(ideas.fechas({}, [], 2, lunes), ["", ""])

    def test_guarda_ideas_con_fecha_y_crea_el_carrusel_de_una(self):
        perfil.guardar(self.cli, {"ritmo": {"por_semana": 3, "horas": ["19:00"], "laminas": 5, "palabras": 30},
                                  "tono": {"prohibidas": ["garantizado"]}})
        j = self.pedir(tipo="ideas", cuantas=8)
        self.assertEqual(j["estado"], "listo", j["error"])
        lista = ideas.leer(self.cli)
        self.assertEqual([x["titulo"] for x in lista], [f"Idea {n}" for n in range(1, 9)])
        self.assertTrue(all(x["fecha"] and x["hora"] == "19:00" for x in lista))
        self.assertEqual(len({x["fecha"] for x in lista}), 8)
        self.pedir(tipo="ideas", cuantas=8)                  # las repetidas no se vuelven a guardar
        self.assertEqual(self.e.app.historial.listar()[0]["estado"], "error")

        j = self.nuevo(origen={"tipo": "idea", "id": lista[0]["id"]})
        self.assertEqual(j["estado"], "listo", j["error"])
        idea = ideas.buscar(self.cli, lista[0]["id"])
        self.assertEqual((idea["estado"], idea["carrusel"]), ("usada", j["carrusel"]))
        pedido = self.llamadas()[-1]["pedido"]
        self.assertIn("Unas 5 láminas", pedido)
        self.assertIn("Como mucho 30 palabras", pedido)


class Carrusel(Base):
    def test_de_un_texto_a_un_carrusel_aprobado(self):
        foto = os.path.join(self.carpeta, "Mi estilo", "imagenes", "foto.png")
        os.makedirs(os.path.dirname(foto))
        apoyo.video(os.path.join(self.e.dir, "x.mp4"), segundos=1)
        from PIL import Image

        Image.new("RGB", (900, 600), (10, 90, 40)).save(foto)
        j = self.nuevo(pedido="Cómo elegir un buen pan")
        self.assertEqual(j["estado"], "listo", j["error"])
        _, f = carruseles.buscar(self.cli, j["carrusel"])
        self.assertEqual(f["titulo"], "Pan bien hecho")
        self.assertNotIn("elementos", f["laminas"][0])              # solo los campos de su plantilla
        self.assertEqual(f["etiquetas"], ["pan"])
        self.assertEqual([x["lamina"] for x in f["verificar"]], [2, 0])
        self.assertEqual(f["versiones"], [])                        # Claude no genera ni aprueba
        carruseles.generar(self.alm, self.cli, f["id"])
        with self.assertRaisesRegex(ErrorUsuario, "afirmación"):
            carruseles.aprobar(self.alm, self.cli, f["id"], 1, True, [0])
        self.assertEqual(carruseles.estado(carruseles.aprobar(self.alm, self.cli, f["id"], 1, True, [0, 1]))["estado"], "aprobado")
        pedido = self.llamadas()[0]["pedido"]
        self.assertIn("Cómo elegir un buen pan", pedido)

    def test_corrige_una_vez_y_si_no_guarda_con_pendientes(self):
        j = self.nuevo("carrusel_largo")
        self.assertEqual((j["estado"], j["resultado"]["pendientes"]), ("listo", 0), j["error"])
        self.assertEqual(len(self.llamadas()), 2)
        self.assertIn("La validación rechazó", self.llamadas()[1]["pedido"])
        self.assertIn("--resume", self.llamadas()[1]["args"])
        j = self.nuevo("carrusel_terco")
        self.assertEqual((j["estado"], j["resultado"]["pendientes"]), ("listo", 1), j["error"])
        self.assertTrue(carruseles.buscar(self.cli, j["carrusel"])[1])
        j = self.nuevo("carrusel_roto")
        self.assertEqual(j["estado"], "error")
        self.assertEqual(len(carruseles.listar(self.cli)), 2)

    def test_pregunta_y_respuesta(self):
        j = self.nuevo("pregunta")
        self.assertEqual((j["estado"], carruseles.listar(self.cli)), ("pregunta", []))
        self.e.app.tareas.responder(j["id"], "El pan de centeno")
        j = self.e.esperar(j["id"])
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertIn("El pan de centeno", self.llamadas()[-1]["pedido"])

    def test_cambios_sobre_uno_existente_y_volver(self):
        kid = self.nuevo()["carrusel"]
        antes = carruseles.contenido(carruseles.buscar(self.cli, kid)[1])
        j = self.pedir(tipo="carrusel", carrusel=kid, pedido="Cambia la portada")
        self.assertEqual(j["estado"], "listo", j["error"])
        _, f = carruseles.buscar(self.cli, kid)
        self.assertTrue(f["laminas"][0]["titulo"].startswith("Cambiado: Pan"))
        self.assertEqual(f["rev"], 1)
        with self.assertRaises(ErrorUsuario):                                  # un navegador con la copia vieja no pisa
            carruseles.guardar(self.cli, kid, {**antes, "rev": 0})
        self.assertEqual(carruseles.contenido(carruseles.volver(self.cli, kid)), antes)
        with self.assertRaises(ErrorUsuario):
            carruseles.volver(self.cli, kid)

    def test_no_pisa_lo_editado_mientras_trabajaba(self):
        kid = self.nuevo()["carrusel"]
        carpeta = carruseles.buscar(self.cli, kid)[0]
        os.environ["FAKE_PISAR"] = os.path.join(carpeta, "carrusel.json")
        j = self.pedir("carrusel_pisado", tipo="carrusel", carrusel=kid, pedido="Cambia")
        self.assertEqual(j["estado"], "error")
        self.assertIn("cambió mientras", j["error"]["mensaje"])
        self.assertFalse(leer_json(os.environ["FAKE_PISAR"])["laminas"][0]["titulo"].startswith("Cambiado"))

    def test_desde_un_video(self):
        capturado = {}
        original = self.e.app.puente.ejecutar

        def mirar(texto, cwd, *a, **k):
            capturado["video"] = leer_texto(os.path.join(cwd, "contexto", "origen", "video.md"))
            capturado["hoja"] = os.path.isfile(os.path.join(cwd, "contexto", "origen", "vista", "hoja-01.jpg"))
            return original(texto, cwd, *a, **k)

        self.e.app.puente.ejecutar = mirar
        j = self.nuevo(origen={"tipo": "video", "id": self.vid})
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertIn("Hola", capturado["video"])
        self.assertTrue(capturado["hoja"])
        self.assertNotIn("video", j)                          # no se mezcla con los trabajos del video

    def test_rechaza_pedidos_imposibles(self):
        otro, _ = apoyo.cliente_descargandolo(os.path.join(self.e.dir, "Clientes"), "Otro", con_video=False)
        ocid = self.e.importar(otro)
        for d in ({"origen": {"tipo": "texto"}, "pedido": ""}, {"origen": {"tipo": "idea", "id": "idea_0000000000"}},
                  {"origen": {"tipo": "referencia", "id": "ref_0000000000"}}, {"origen": {"tipo": "otro"}},
                  {"origen": {"tipo": "texto"}, "pedido": "x", "formato": "9x16"}, {"carrusel": "car_0000000000", "pedido": "x"},
                  {"cliente": ocid, "origen": {"tipo": "video", "id": self.vid}}):
            with self.assertRaises(ErrorUsuario, msg=str(d)):
                self.e.app.tareas.crear({"tipo": "carrusel", "cliente": self.cid, **d})
        self.assertEqual(self.e.app.historial.listar(), [])


if __name__ == "__main__":
    unittest.main()
