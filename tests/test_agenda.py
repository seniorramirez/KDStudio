"""Calendario de publicaciones (la aplicación no publica), paquete de descarga y seguimiento comercial."""
import io
import os
import threading
import unittest
import zipfile
from datetime import date, datetime

from app.dominio import calendario, carruseles, comercial, ideas, perfil
from app.servidor import http as servidor
from app.util import ErrorUsuario

from . import apoyo, test_servidor

ENLACE = "https://www.instagram.com/p/abc123/"


class Base(unittest.TestCase):
    def setUp(self):
        self.e = apoyo.Entorno()
        self.carpeta, _ = apoyo.cliente_descargandolo(os.path.join(self.e.dir, "Clientes"), con_video=False)
        self.cid = self.e.importar(self.carpeta)
        self.alm = self.e.app.alm
        self.cli = self.alm.cliente(self.cid)

    def tearDown(self):
        self.e.cerrar()

    def carrusel(self, titulo="Pan", aprobar=True):
        kid = carruseles.crear(self.cli, titulo)["id"]
        carruseles.guardar(self.cli, kid, self.contenido(titulo))
        carruseles.generar(self.alm, self.cli, kid)
        if aprobar:
            carruseles.aprobar(self.alm, self.cli, kid, 1, True)
        return kid

    def contenido(self, titulo):
        return {"formato": "1x1", "descripcion": "Guárdalo.", "etiquetas": ["pan"], "laminas": [
            {"plantilla": "portada", "titulo": titulo, "alt": "Portada con el título"},
            {"plantilla": "cierre", "titulo": "Gracias"}]}


class Calendario(Base):
    def test_solo_entra_lo_aprobado_y_una_vez(self):
        kid = self.carrusel(aprobar=False)
        with self.assertRaisesRegex(ErrorUsuario, "aprueba"):
            calendario.anotar(self.cli, {"carrusel": kid, "fecha": "2030-01-07"})
        self.assertEqual(calendario.sin_fecha(self.cli), [])
        carruseles.aprobar(self.alm, self.cli, kid, 1, True)
        self.assertEqual([x["id"] for x in calendario.sin_fecha(self.cli)], [kid])
        for malo in ({"fecha": "07/01/2030"}, {"fecha": ""}, {"fecha": "2030-01-07", "hora": "25:00"}):
            with self.assertRaises(ErrorUsuario, msg=str(malo)):
                calendario.anotar(self.cli, {"carrusel": kid, **malo})
        x = calendario.anotar(self.cli, {"carrusel": kid, "fecha": "2030-01-07", "hora": "9:30"})
        self.assertEqual((x["estado"], x["version"], x["hora"]), ("por_programar", 1, "09:30"))
        with self.assertRaisesRegex(ErrorUsuario, "ya está"):
            calendario.anotar(self.cli, {"carrusel": kid, "fecha": "2030-01-09"})
        self.assertEqual(calendario.sin_fecha(self.cli), [])

    def test_situacion_segun_el_reloj(self):
        x = {"estado": "por_programar", "fecha": "2026-01-10", "hora": "12:00"}
        self.assertEqual(calendario.situacion(x, datetime(2026, 1, 10, 11, 59)), "por_programar")
        self.assertEqual(calendario.situacion(x, datetime(2026, 1, 10, 12, 1)), "atrasada")
        self.assertEqual(calendario.situacion({**x, "estado": "programada"}, datetime(2026, 1, 11)), "por_confirmar")
        self.assertEqual(calendario.situacion({**x, "estado": "publicada"}, datetime(2030, 1, 1)), "publicada")
        self.assertEqual(calendario.situacion({**x, "hora": ""}, datetime(2026, 1, 10, 23, 0)), "por_programar")

    def test_recorrido_hasta_publicada(self):
        kid = self.carrusel()
        pid = calendario.anotar(self.cli, {"carrusel": kid, "fecha": "2030-01-07", "hora": "19:00"})["id"]
        calendario.cambiar(self.cli, pid, {"estado": "programada", "nota": "en Business Suite"})
        for malo in ("http://instagram.com/p/x", "https://ejemplo.com/p/x", "https://instagram.com.malo.com/p/x", "javascript:alert(1)"):
            with self.assertRaises(ErrorUsuario, msg=malo):
                calendario.cambiar(self.cli, pid, {"enlace": malo})
        x = calendario.cambiar(self.cli, pid, {"estado": "publicada", "enlace": ENLACE})
        self.assertEqual((x["estado"], x["enlace"]), ("publicada", ENLACE))
        self.assertEqual(len(x["historial"]), 3)
        with self.assertRaises(ErrorUsuario):
            calendario.cambiar(self.cli, pid, {"estado": "cancelada"})
        with self.assertRaises(ErrorUsuario):
            calendario.cambiar(self.cli, pid, {"usar_aprobada": True})
        self.assertEqual(calendario.sin_fecha(self.cli), [])              # publicado: ya no pide fecha

    def test_avisa_si_cambia_lo_aprobado(self):
        kid = self.carrusel()
        pid = calendario.anotar(self.cli, {"carrusel": kid, "fecha": "2030-01-07"})["id"]
        self.assertIsNone(calendario.listar(self.cli)[0]["aviso"])
        carruseles.guardar(self.cli, kid, self.contenido("Pan nuevo"))
        carruseles.generar(self.alm, self.cli, kid)
        self.assertIsNone(calendario.listar(self.cli)[0]["aviso"])         # generar no cambia lo aprobado
        carruseles.aprobar(self.alm, self.cli, kid, 2, True)
        self.assertIn("versión 2", calendario.listar(self.cli)[0]["aviso"])
        self.assertEqual(calendario.cambiar(self.cli, pid, {"usar_aprobada": True})["version"], 2)
        carruseles.retirar(self.cli, kid)
        self.assertIn("aprobación", calendario.listar(self.cli)[0]["aviso"])

    def test_cancelar_y_reactivar(self):
        kid = self.carrusel()
        a = calendario.anotar(self.cli, {"carrusel": kid, "fecha": "2030-01-07"})["id"]
        calendario.cambiar(self.cli, a, {"estado": "cancelada"})
        self.assertEqual(len(calendario.sin_fecha(self.cli)), 1)
        calendario.anotar(self.cli, {"carrusel": kid, "fecha": "2030-01-09"})
        with self.assertRaisesRegex(ErrorUsuario, "otra publicación"):
            calendario.cambiar(self.cli, a, {"estado": "por_programar"})

    def test_sugiere_la_fecha_de_la_idea_o_del_ritmo(self):
        lunes = date(2026, 11, 23)
        perfil.guardar(self.cli, {"ritmo": {"por_semana": 2, "dias": ["mar", "jue"], "horas": ["19:00"]}})
        kid = self.carrusel()
        self.assertEqual(calendario.sugerencia(self.cli, kid, lunes), {"fecha": "2026-11-24", "hora": "19:00"})
        calendario.anotar(self.cli, {"carrusel": self.carrusel("Otro"), "fecha": "2026-11-24"})
        self.assertEqual(calendario.sugerencia(self.cli, kid, lunes)["fecha"], "2026-11-26")
        i = ideas.agregar(self.cli, [{"titulo": "Idea"}], {"dias": ["vie"]}, lunes)[0]
        ideas.cambiar(self.cli, i["id"], estado="usada", carrusel=kid)
        self.assertEqual(calendario.sugerencia(self.cli, kid, lunes)["fecha"], "2026-11-27")

    def test_resumen(self):
        a, b = self.carrusel("A"), self.carrusel("B")
        self.carrusel("C")
        calendario.anotar(self.cli, {"carrusel": a, "fecha": "2026-01-05"})
        pb = calendario.anotar(self.cli, {"carrusel": b, "fecha": "2026-01-06"})["id"]
        calendario.cambiar(self.cli, pb, {"estado": "programada"})
        r = calendario.resumen(self.cli, datetime(2026, 2, 1))
        self.assertEqual((r["atrasadas"], r["por_confirmar"], r["sin_fecha"]), (1, 1, 1))


class Paquete(Base):
    def test_lleva_solo_lo_aprobado(self):
        kid = self.carrusel(aprobar=False)
        with self.assertRaises(ErrorUsuario):
            carruseles.paquete(self.cli, kid)
        carruseles.aprobar(self.alm, self.cli, kid, 1, True)
        carruseles.guardar(self.cli, kid, self.contenido("Cambiado después"))
        carruseles.generar(self.alm, self.cli, kid)
        nombre, datos = carruseles.paquete(self.cli, kid)
        self.assertEqual(nombre, "pan-v1.zip")
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            self.assertEqual(z.namelist(), ["01.jpg", "02.jpg", "descripcion.txt", "textos-alternativos.txt"])
            with open(carruseles.imagen(self.cli, kid, 1, 1), "rb") as f:
                self.assertEqual(z.read("01.jpg"), f.read())
            self.assertEqual(z.read("descripcion.txt").decode(), "Guárdalo.\n\n#pan\n")
            self.assertIn("01.jpg: Portada con el título", z.read("textos-alternativos.txt").decode())
        with open(carruseles.imagen(self.cli, kid, 1, 2), "ab") as f:
            f.write(b"x")
        with self.assertRaisesRegex(ErrorUsuario, "cambiaron"):
            carruseles.paquete(self.cli, kid)


class Comercial(Base):
    def test_estados_contactos_tareas_y_notas(self):
        self.assertEqual(comercial.leer(self.cli)["estado"], "")
        self.assertFalse(os.path.exists(comercial.ruta(self.cli)))
        comercial.cambiar(self.cli, {"estado": "prospecto", "contacto": {"nombre": "  Ana  Ruiz ", "medio": "WhatsApp"},
                                     "proximo": {"fecha": "2026-01-10", "asunto": "Enviar propuesta"}})
        r = comercial.resumen(self.cli, date(2026, 1, 11))
        self.assertEqual((r["estado"], r["vencido"], r["hoy"]), ("prospecto", True, False))
        self.assertTrue(comercial.resumen(self.cli, date(2026, 1, 10))["hoy"])
        d = comercial.contactado(self.cli, "Pidió precios")
        self.assertIsNone(d["proximo"])
        self.assertEqual(d["historial"][-1]["texto"], "Enviar propuesta · Pidió precios")
        t = comercial.agregar_tarea(self.cli, "Preparar muestra", "2026-01-05")["tareas"][0]["id"]
        self.assertEqual(comercial.resumen(self.cli, date(2026, 1, 11))["tareas_vencidas"], 1)
        d = comercial.cambiar_tarea(self.cli, t, {"hecha": True})
        self.assertEqual((d["historial"][-1]["tipo"], comercial.resumen(self.cli)["tareas"]), ("tarea", 0))
        self.assertEqual(comercial.cambiar_tarea(self.cli, t, {"borrar": True})["tareas"], [])
        comercial.nota(self.cli, "Le gustan los tonos cálidos")
        comercial.cambiar(self.cli, {"estado": "activo"})
        self.assertEqual(comercial.leer(self.cli)["historial"][-1]["texto"], "Prospecto → Activo")
        for malo in (lambda: comercial.cambiar(self.cli, {"estado": "otro"}), lambda: comercial.nota(self.cli, " "),
                     lambda: comercial.cambiar(self.cli, {"proximo": {"asunto": "sin fecha"}}),
                     lambda: comercial.agregar_tarea(self.cli, "x", "mañana"), lambda: comercial.contactado(self.cli, ""),
                     lambda: comercial.cambiar_tarea(self.cli, "../x", {})):
            with self.assertRaises(ErrorUsuario):
                malo()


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

    def test_calendario_paquete_y_seguimiento(self):
        kid = self.carrusel()
        base = f"/api/clientes/{self.cid}"
        estado, d, _ = self.pedir("GET", base + "/calendario")
        self.assertEqual((estado, len(d["sin_fecha"])), (200, 1))
        self.assertIn("fecha", self.pedir("GET", base + f"/calendario/sugerencia?carrusel={kid}")[1])
        estado, d, _ = self.pedir("POST", base + "/calendario", {"carrusel": kid, "fecha": "2030-01-07", "hora": "19:00"})
        self.assertEqual(estado, 200, d)
        pid = d["publicaciones"][0]["id"]
        self.assertNotIn("huellas", d["publicaciones"][0])
        self.assertEqual(self.pedir("POST", base + f"/carruseles/{kid}/archivar", {})[0], 409)
        estado, d, _ = self.pedir("PATCH", base + f"/calendario/{pid}", {"estado": "programada"})
        self.assertEqual((estado, d["publicaciones"][0]["estado"]), (200, "programada"))
        self.assertEqual(self.pedir("PATCH", base + f"/calendario/{pid}", {"estado": "publicada"}, origen=False)[0], 403)
        estado, d, _ = self.pedir("GET", "/api/calendario")
        self.assertEqual((estado, d["publicaciones"][0]["cliente"]), (200, self.cid))

        estado, datos, cab = self.pedir("GET", base + f"/carruseles/{kid}/paquete")
        self.assertEqual((estado, datos[:2], cab["Content-Type"]), (200, b"PK", "application/zip"))
        self.assertIn('filename="pan-v1.zip"', cab["Content-Disposition"])
        self.assertEqual(self.pedir("GET", base + f"/carruseles/{kid}/paquete", sesion=False)[0], 401)

        estado, d, _ = self.pedir("PUT", base + "/comercial", {"estado": "activo"})
        self.assertEqual((estado, d["resumen"]["nombre_estado"]), (200, "Activo"))
        estado, d, _ = self.pedir("POST", base + "/comercial/tareas", {"texto": "Llamar"})
        self.assertEqual(estado, 200)
        self.assertEqual(self.pedir("PATCH", base + f"/comercial/tareas/{d['tareas'][0]['id']}", {"hecha": True})[0], 200)
        lista = self.pedir("GET", "/api/clientes")[1]
        self.assertEqual((lista[0]["comercial"]["estado"], lista[0]["calendario"]["por_programar"]), ("activo", 0))

    def test_cliente_nuevo_como_prospecto(self):
        self.assertEqual(self.pedir("POST", "/api/clientes", {"nombre": "Nuevo", "motor": "descargandolo", "estado": "x"})[0], 400)
        estado, d, _ = self.pedir("POST", "/api/clientes", {"nombre": "Nuevo", "motor": "descargandolo", "estado": "prospecto"})
        self.assertEqual(estado, 200, d)
        self.assertEqual(comercial.leer(self.alm.cliente(d["id"]))["estado"], "prospecto")


if __name__ == "__main__":
    unittest.main()
