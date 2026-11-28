"""Resultados anotados a mano, propuestas e informes (con un Claude de mentira)."""
import json
import os
import threading
import unittest

from app.dominio import calendario, carruseles, comercial, documentos, ideas, metricas, perfil
from app.servidor import http as servidor
from app.util import ErrorUsuario, leer_json, leer_texto

from . import apoyo, test_servidor

ENLACE = "https://www.instagram.com/p/abc123/"
MES = "2026-10"


class Base(unittest.TestCase):
    def setUp(self):
        self.e = apoyo.Entorno()
        self.carpeta, _ = apoyo.cliente_descargandolo(os.path.join(self.e.dir, "Clientes"), con_video=False)
        self.cid = self.e.importar(self.carpeta)
        self.alm = self.e.app.alm
        self.cli = self.alm.cliente(self.cid)
        self.registro = os.path.join(self.e.dir, "llamadas.jsonl")
        os.environ["FAKE_REGISTRO"] = self.registro

    def tearDown(self):
        os.environ.pop("FAKE_REGISTRO", None)
        os.environ.pop("FAKE_PISAR", None)
        self.e.cerrar()

    def llamadas(self):
        with open(self.registro, encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def pedir(self, tipo, esc="exito", **d):
        d["pedido"] = f"{d.get('pedido', 'algo')} [[escenario:{esc}]]"
        return self.e.trabajo(tipo=tipo, cliente=self.cid, **d)

    def publicada(self, titulo="Pan", fecha="2026-10-05"):
        kid = carruseles.crear(self.cli, titulo)["id"]
        carruseles.guardar(self.cli, kid, {"formato": "1x1", "descripcion": "x", "etiquetas": [], "laminas": [
            {"plantilla": "portada", "titulo": titulo}, {"plantilla": "cierre", "titulo": "Gracias"}]})
        carruseles.generar(self.alm, self.cli, kid)
        carruseles.aprobar(self.alm, self.cli, kid, 1, True)
        pid = calendario.anotar(self.cli, {"carrusel": kid, "fecha": fecha})["id"]
        calendario.cambiar(self.cli, pid, {"estado": "publicada", "enlace": ENLACE})
        return kid, pid

    def otra(self, titulo="Reel del horno", fecha="2026-10-08", **datos):
        return {"titulo": titulo, "tipo": "reel", "fecha": fecha, "datos": datos}


class Resultados(Base):
    def test_lo_vacio_queda_sin_dato_y_se_valida(self):
        _, pid = self.publicada()
        d = metricas.guardar(self.cli, MES, {"cuenta": {"seguidores": "1200", "alcance": "", "mensajes": 0},
                                             "publicaciones": {pid: {"alcance": 300, "me_gusta": ""}},
                                             "otras": [self.otra(me_gusta=4)]})
        self.assertEqual(d["cuenta"], {"seguidores": 1200, "mensajes": 0})
        self.assertEqual(d["publicaciones"], {pid: {"alcance": 300}})
        self.assertRegex(d["otras"][0]["id"], "^otra_")
        for malo in ({"cuenta": {"alcance": -1}}, {"cuenta": {"alcance": "1.200"}}, {"cuenta": {"alcance": 1.5}},
                     {"cuenta": {"alcance": True}}, {"publicaciones": {"pub_0000000000": {"alcance": 1}}},
                     {"otras": [self.otra(fecha="2026-11-01")]}, {"otras": [self.otra(titulo=" ")]},
                     {"otras": [{**self.otra(), "tipo": "x"}]}, {"otras": [{**self.otra(), "enlace": "https://ejemplo.com"}]}):
            with self.assertRaises(ErrorUsuario, msg=str(malo)):
                metricas.guardar(self.cli, MES, malo)
        self.assertEqual(metricas.leer(self.cli, MES)["cuenta"], {"seguidores": 1200, "mensajes": 0})
        for mes in ("2026-13", "../x", ""):
            with self.assertRaises(ErrorUsuario):
                metricas.ruta(self.cli, mes)

    def test_cuentas_y_comparacion(self):
        _, pid = self.publicada()
        metricas.guardar(self.cli, "2026-09", {"cuenta": {"seguidores": 1000, "alcance": 800}, "otras": [
            self.otra("Antiguo", "2026-09-03", alcance=100, me_gusta=5, comentarios=0, guardados=5, compartidos=0)]})
        completos = {"alcance": 300, "me_gusta": 20, "comentarios": 2, "guardados": 6, "compartidos": 2}
        metricas.guardar(self.cli, MES, {"cuenta": {"seguidores": 1100, "alcance": 1000}, "publicaciones": {pid: completos},
                                         "otras": [self.otra(alcance=200, me_gusta=10)]})
        perfil.guardar(self.cli, {"objetivo": {"principal": "guardados"}})
        r = metricas.resumen(self.cli, MES)
        x = {i["id"]: i for i in r["indicadores"]}
        self.assertEqual((x["alcance"]["cambio"], x["alcance"]["cambio_pct"]), (200, 25.0))
        self.assertEqual(x["nuevos_seguidores"]["valor"], 100)
        self.assertIsNone(x["nuevos_seguidores"]["anterior"])            # falta agosto: no se inventa
        self.assertEqual((x["publicaciones"]["valor"], x["publicaciones"]["anterior"]), (2, 1))
        self.assertEqual(x["interacciones"]["valor"], 40)
        self.assertIsNone(x["interacciones"]["cambio"])                  # una publicación incompleta: no se compara
        self.assertIn("1 de 2", x["interacciones"]["nota"])
        self.assertEqual(x["tasa"]["valor"], 10.0)                       # solo con la publicación completa: 30 de 300
        self.assertTrue(x["suma_guardados"]["objetivo"])
        self.assertNotIn("visitas_perfil", x)
        self.assertEqual(r["destacadas"][0], pid)
        texto = metricas.legible(r)
        self.assertIn("+25 %", texto)
        self.assertEqual(documentos.sin_origen("informe", {**documentos.nuevo(self.cli, "informe", MES),
                                                           "lectura": "La tasa fue del 10 %."}, texto), [])
        self.assertIn("| Cuentas alcanzadas | 1.000 | 800 | +200", texto)

    def test_mes_vacio(self):
        r = metricas.resumen(self.cli, MES)
        self.assertEqual((r["hay_datos"], r["indicadores"]), (False, []))
        self.publicada()
        self.assertFalse(metricas.resumen(self.cli, MES)["hay_datos"])
        self.assertIn("Sin datos", metricas.legible(metricas.resumen(self.cli, MES)))


class Documentos(Base):
    def contenido(self, doc, **cambios):
        return {**doc["contenido"], **cambios}

    def test_cifras_sin_origen(self):
        base = documentos.nuevo(self.cli, "propuesta")
        c = {**base, "diagnostico": "Tiene 1.200 seguidores, un 4,5 % de respuesta y 3 temas.",
             "seguimiento": "Subirá un 3 % y costará $ 5 al día; llegará a 5000.",
             "inversion": [{"concepto": "Mensual", "precio": "900 USD", "detalle": ""}]}
        sueltas = documentos.sin_origen("propuesta", c, "Ahora 1200 seguidores y 4,5 % de interacción")
        self.assertEqual([x["cifra"] for x in sueltas], ["3 %", "$ 5", "5000"])        # los precios propios no se señalan
        self.assertEqual(documentos.sin_origen("propuesta", base, ""), [])

    def test_borrador_aprobar_versiones(self):
        doc = documentos.crear(self.cli, "propuesta")
        did = doc["id"]
        with self.assertRaisesRegex(ErrorUsuario, "vacío"):
            documentos.aprobar(self.cli, "propuesta", did, True, [], None)
        doc = documentos.guardar(self.cli, "propuesta", did, {"rev": 0, "contenido": self.contenido(
            doc, diagnostico="Queremos 700 mensajes.", calendario=[{"semana": "2", "formato": "x", "tema": "Pan"}])})
        self.assertEqual(doc["contenido"]["calendario"], [{"semana": 2, "formato": "", "tema": "Pan", "objetivo": ""}])
        with self.assertRaisesRegex(ErrorUsuario, "cambió en otro sitio"):
            documentos.guardar(self.cli, "propuesta", did, {"rev": 0, "contenido": doc["contenido"]})
        with self.assertRaisesRegex(ErrorUsuario, "leíste"):
            documentos.aprobar(self.cli, "propuesta", did, False, [], None)
        with self.assertRaisesRegex(ErrorUsuario, "cifra"):
            documentos.aprobar(self.cli, "propuesta", did, True, [], None)
        claves = [x["clave"] for x in documentos.revisar(self.cli, "propuesta", doc)["verificar"]]
        self.assertEqual(claves, ["diagnostico|700"])
        with self.assertRaises(ErrorUsuario):
            documentos.marcar_enviada(self.cli, "propuesta", did)
        doc = documentos.aprobar(self.cli, "propuesta", did, True, claves, doc["rev"])
        self.assertEqual((documentos.estado(doc), doc["versiones"][0]["confirmadas"]), ("aprobado", ["700"]))
        self.assertEqual(len(documentos.aprobar(self.cli, "propuesta", did, True, claves, None)["versiones"]), 1)
        doc = documentos.guardar(self.cli, "propuesta", did, {"contenido": self.contenido(doc, diagnostico="Otro texto.")})
        self.assertEqual(documentos.estado(doc), "aprobado_con_cambios")
        doc = documentos.aprobar(self.cli, "propuesta", did, True, [], None)
        self.assertEqual([v["contenido"]["diagnostico"] for v in doc["versiones"]], ["Queremos 700 mensajes.", "Otro texto."])

        comercial.cambiar(self.cli, {"estado": "prospecto"})
        doc = documentos.marcar_enviada(self.cli, "propuesta", did)
        self.assertEqual(doc["enviada"]["version"], 2)
        self.assertEqual(comercial.leer(self.cli)["estado"], "propuesta")
        self.assertIn("versión 2", comercial.leer(self.cli)["historial"][-2]["texto"])
        with self.assertRaisesRegex(ErrorUsuario, "ya figura"):
            documentos.marcar_enviada(self.cli, "propuesta", did)
        documentos.archivar(self.cli, "propuesta", did)
        self.assertEqual(documentos.listar(self.cli, "propuesta"), [])
        self.assertTrue(os.listdir(os.path.join(self.carpeta, "_editor", "papelera")))
        for malo in ("../perfil", "prop_zz", ""):
            with self.assertRaises(ErrorUsuario):
                documentos.leer(self.cli, "propuesta", malo)
        with self.assertRaises(ErrorUsuario):
            documentos.leer(self.cli, "otro", did)

    def test_muestras_firma_y_palabras_prohibidas(self):
        kid, _ = self.publicada()
        borrador = carruseles.crear(self.cli, "Sin generar")["id"]
        perfil.guardar(self.cli, {"tono": {"prohibidas": ["garantizado"]}})
        doc = documentos.crear(self.cli, "propuesta", de_parte="")
        doc = documentos.guardar(self.cli, "propuesta", doc["id"], {"contenido": self.contenido(
            doc, diagnostico="Éxito Garantizado.", de_parte="Agencia Faro", muestras=[kid, borrador])})
        r = documentos.revisar(self.cli, "propuesta", doc)
        self.assertTrue(any("garantizado" in x for x in r["avisos"]))
        self.assertTrue(any("Sin generar" in x for x in r["errores"]))
        with self.assertRaisesRegex(ErrorUsuario, "muestra"):
            documentos.guardar(self.cli, "propuesta", doc["id"], {"contenido": self.contenido(
                doc, muestras=[kid, borrador, "car_0000000000"])})
        doc = documentos.guardar(self.cli, "propuesta", doc["id"], {"contenido": self.contenido(doc, muestras=[kid])})
        doc = documentos.aprobar(self.cli, "propuesta", doc["id"], True, [], None)
        self.assertEqual(doc["versiones"][0]["muestras"], [{"carrusel": kid, "titulo": "Pan", "version": 1, "laminas": 2}])
        ficha = carruseles.buscar(self.cli, kid)[1]
        cambiado = carruseles.contenido(ficha)
        cambiado["laminas"][0]["titulo"] = "Pan nuevo"
        carruseles.guardar(self.cli, kid, cambiado)
        carruseles.generar(self.alm, self.cli, kid)
        carruseles.aprobar(self.alm, self.cli, kid, 2, True)
        doc = documentos.aprobar(self.cli, "propuesta", doc["id"], True, [], None)     # cambió la muestra: otra versión
        self.assertEqual([v["muestras"][0]["version"] for v in doc["versiones"]], [1, 2])
        self.assertEqual(documentos.firma_anterior([self.cli]), "Agencia Faro")

    def test_informe_congela_las_cifras_y_alimenta_las_ideas(self):
        doc = documentos.crear(self.cli, "informe", MES)
        self.assertIn("octubre de 2026", doc["contenido"]["titulo"])
        with self.assertRaisesRegex(ErrorUsuario, "ya existe"):
            documentos.crear(self.cli, "informe", MES)
        doc = documentos.guardar(self.cli, "informe", MES, {"contenido": self.contenido(
            doc, lectura="Llegamos a 900 cuentas.", recomendaciones=["Más recetas"])})
        with self.assertRaisesRegex(ErrorUsuario, "Anota los resultados"):
            documentos.aprobar(self.cli, "informe", MES, True, [], None)
        self.assertEqual(documentos.recomendaciones(self.cli), (None, []))
        metricas.guardar(self.cli, MES, {"cuenta": {"alcance": 900}})
        doc = documentos.aprobar(self.cli, "informe", MES, True, [], None)         # 900 sale de las cifras
        metricas.guardar(self.cli, MES, {"cuenta": {"alcance": 950}})
        alcance = doc["versiones"][0]["cifras"]["indicadores"][0]["valor"]
        self.assertEqual(alcance, 900)
        r = documentos.revisar(self.cli, "informe", documentos.leer(self.cli, "informe", MES))
        self.assertTrue(any("Las cifras cambiaron" in x for x in r["avisos"]))
        self.assertEqual([x["cifra"] for x in r["verificar"]], ["900"])
        self.assertEqual(documentos.recomendaciones(self.cli), (MES, ["Más recetas"]))
        capturado = {}
        original = self.e.app.puente.ejecutar

        def mirar(texto, cwd, *a, **k):
            capturado["rec"] = leer_texto(os.path.join(cwd, "contexto", "recomendaciones.md"))
            return original(texto, cwd, *a, **k)

        self.e.app.puente.ejecutar = mirar
        self.assertEqual(self.pedir("ideas")["estado"], "listo")
        self.assertIn("Más recetas", capturado["rec"])
        self.assertTrue(ideas.leer(self.cli))


class ConClaude(Base):
    def test_propuesta_sin_datos_no_inventa_el_punto_de_partida(self):
        j = self.pedir("propuesta", semanas=6)
        self.assertEqual(j["estado"], "listo", j["error"])
        doc = documentos.leer(self.cli, "propuesta", j["documento"])
        self.assertEqual(doc["contenido"]["objetivos"][0]["partida"], "Sin datos")
        self.assertEqual([x["semana"] for x in doc["contenido"]["calendario"]], [1, 1])
        self.assertEqual(doc["contenido"]["inversion"], [])
        self.assertEqual((doc["versiones"], doc["enviada"]), ([], None))           # Claude no aprueba ni envía
        a = self.llamadas()[0]["args"]
        self.assertEqual(a[a.index("--tools") + 1], "Read,Glob,Grep")
        self.assertIn("semanas 1 a 6", self.llamadas()[0]["pedido"])
        self.assertFalse(os.path.exists(self.llamadas()[0]["cwd"]))

    def test_con_datos_los_usa_y_cambiar_conserva_lo_propio(self):
        metricas.guardar(self.cli, MES, {"cuenta": {"alcance": 1200}})
        did = self.pedir("propuesta")["documento"]
        doc = documentos.leer(self.cli, "propuesta", did)
        self.assertEqual(doc["contenido"]["objetivos"][0]["partida"], "1.200 cuentas")
        self.assertEqual(documentos.revisar(self.cli, "propuesta", doc)["verificar"], [])
        precio = [{"concepto": "Mensual", "precio": "900", "detalle": ""}]
        documentos.guardar(self.cli, "propuesta", did, {"contenido": {**doc["contenido"], "inversion": precio}})
        j = self.pedir("propuesta", documento=did, pedido="Cambia el seguimiento")
        self.assertEqual(j["estado"], "listo", j["error"])
        nuevo = documentos.leer(self.cli, "propuesta", did)
        self.assertEqual(nuevo["contenido"]["inversion"], precio)
        self.assertTrue(nuevo["contenido"]["seguimiento"].startswith("Cambiado: Informe"))
        self.assertIn("Cambia el seguimiento", nuevo["indicaciones"])
        self.assertEqual(documentos.volver(self.cli, "propuesta", did)["contenido"]["seguimiento"], "Informe cada mes.")
        with self.assertRaises(ErrorUsuario):
            self.e.app.tareas.crear({"tipo": "propuesta", "cliente": self.cid, "documento": did})

    def test_cifra_inventada_se_corrige_o_se_senala(self):
        j = self.pedir("propuesta", "cifra_inventada")
        self.assertEqual((j["estado"], j["resultado"]["verificar"]), ("listo", 0), j["error"])
        self.assertEqual(len(self.llamadas()), 2)
        self.assertIn("«35 %» no aparece", self.llamadas()[1]["pedido"])
        self.assertIn("--resume", self.llamadas()[1]["args"])
        j = self.pedir("propuesta", "cifra_terca")
        self.assertEqual((j["estado"], j["resultado"]["verificar"]), ("listo", 2), j["error"])
        with self.assertRaisesRegex(ErrorUsuario, "cifra"):
            documentos.aprobar(self.cli, "propuesta", j["documento"], True, [], None)

    def test_pregunta_y_no_pisa_lo_editado(self):
        j = self.pedir("propuesta", "pregunta")
        self.assertEqual((j["estado"], documentos.listar(self.cli, "propuesta")), ("pregunta", []))
        self.e.app.tareas.responder(j["id"], "El servicio de 45 minutos")
        j = self.e.esperar(j["id"])
        self.assertEqual(j["estado"], "listo", j["error"])
        did = j["documento"]
        self.assertIn("45 minutos", documentos.leer(self.cli, "propuesta", did)["indicaciones"])
        os.environ["FAKE_PISAR"] = documentos.ruta(self.cli, "propuesta", did)
        j = self.pedir("propuesta", "documento_pisado", documento=did, pedido="Cambia")
        self.assertEqual(j["estado"], "error")
        self.assertIn("cambió mientras", j["error"]["mensaje"])
        self.assertFalse(leer_json(os.environ["FAKE_PISAR"])["contenido"]["seguimiento"].startswith("Cambiado"))

    def test_informe(self):
        with self.assertRaisesRegex(ErrorUsuario, "Primero anota"):
            self.e.app.tareas.crear({"tipo": "informe", "cliente": self.cid, "mes": MES})
        metricas.guardar(self.cli, MES, {"cuenta": {"alcance": 900}})
        j = self.pedir("informe", "cifra_inventada", mes=MES)
        self.assertEqual((j["estado"], j["documento"]), ("listo", MES), j["error"])
        doc = documentos.leer(self.cli, "informe", MES)
        self.assertEqual((doc["contenido"]["lectura"], doc["versiones"]), ("El alcance subió.", []))
        self.assertIn("octubre de 2026", self.llamadas()[0]["pedido"])
        j = self.pedir("informe", mes=MES)                           # otra vez: cambia el mismo, se puede deshacer
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertTrue(documentos.leer(self.cli, "informe", MES)["anterior"])
        self.assertEqual(len(documentos.listar(self.cli, "informe")), 1)


class Rutas(Base):
    pedir_http = test_servidor.Servidor.pedir

    def setUp(self):
        super().setUp()
        self.srv = servidor.crear(self.e.app, 0)
        self.puerto = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def pedir(self, *a, **k):
        return self.pedir_http(*a, **k)

    def test_recorrido(self):
        base = f"/api/clientes/{self.cid}"
        estado, d, _ = self.pedir("GET", base + "/metricas")
        self.assertEqual(estado, 200, d)
        self.assertEqual(d["mes"], metricas.anterior(metricas.mes_de()))
        estado, d, _ = self.pedir("PUT", base + f"/metricas/{MES}", {"cuenta": {"alcance": 10}})
        self.assertEqual((estado, d["resumen"]["hay_datos"], d["con_datos"]), (200, True, [MES]))
        self.assertEqual(self.pedir("PUT", base + f"/metricas/{MES}", {}, origen=False)[0], 403)
        self.assertEqual(self.pedir("GET", base + "/metricas?mes=x")[0], 400)

        estado, d, _ = self.pedir("POST", base + "/documentos/informe", {"mes": MES})
        self.assertEqual((estado, d["id"]), (200, MES))
        url = f"{base}/documentos/informe/{MES}"
        estado, d, _ = self.pedir("GET", url)
        self.assertEqual((estado, d["estado"], d["cifras"]["nombre"]), (200, "borrador", "octubre de 2026"))
        estado, d, _ = self.pedir("PUT", url, {"rev": d["rev"], "contenido": {**d["contenido"], "lectura": "Bien."}})
        self.assertEqual(estado, 200, d)
        estado, d, _ = self.pedir("POST", url + "/aprobar", {"revisado": True, "confirmadas": [], "rev": d["rev"]})
        self.assertEqual((estado, d["estado"]), (200, "aprobado"))
        self.assertEqual(self.pedir("POST", url + "/enviada", {})[1]["enviada"]["version"], 1)
        self.assertEqual(self.pedir("POST", url + "/otra", {})[0], 404)
        self.assertEqual(self.pedir("GET", base + "/documentos/informe")[1]["documentos"][0]["estado"], "aprobado")
        estado, d, _ = self.pedir("POST", base + "/documentos/propuesta", {})
        estado, d, _ = self.pedir("GET", f"{base}/documentos/propuesta/{d['id']}")
        self.assertEqual((estado, d["carruseles"], d["campos"][6]["columnas"][1]["opciones"][0]),
                         (200, [], {"id": "carrusel", "nombre": "Carrusel"}))
        self.assertEqual(self.pedir("GET", base + "/documentos/otro")[0], 404)
        self.assertEqual(self.pedir("GET", url, sesion=False)[0], 401)
        self.assertEqual(self.pedir("POST", url + "/archivar", {})[0], 200)


if __name__ == "__main__":
    unittest.main()
