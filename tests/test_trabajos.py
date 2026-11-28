"""Flujo completo de los trabajos con un Claude falso y un script de montaje de mentira."""
import json
import os
import time
import unittest

from app.dominio import habilidades, notas, referencias, videos
from app.util import ErrorUsuario, huella, leer_json

from . import apoyo


class Base(unittest.TestCase):
    def setUp(self):
        self.e = apoyo.Entorno()
        self.carpeta, self.reel = apoyo.cliente_descargandolo(os.path.join(self.e.dir, "Clientes"))
        self.cid = self.e.importar(self.carpeta)
        self.alm = self.e.app.alm
        self.vid = self.alm.videos(self.alm.cliente(self.cid))[0][0]
        self.receta = os.path.join(self.reel, "trabajo", "app", "receta.json")
        self.reglas = os.path.join(self.carpeta, "Mi estilo", "Reglas-de-estilo.md")

    def tearDown(self):
        self.e.cerrar()

    def ajuste(self, escenario, **d):
        return self.e.trabajo(tipo="ajuste", video=self.vid, pedido=f"cambia algo [[escenario:{escenario}]]", **d)

    def finales(self):
        return sorted(n for n in os.listdir(self.reel) if n.startswith("FINAL"))


class Ajustes(Base):
    def test_exito_nueva_version_notas_y_deshacer(self):
        n = notas.crear(self.reel, "FINAL - Así nace.mp4", {"fotogramas": 60, "fps": 30},
                        {"alcance": "todo", "texto": "blanco y negro al principio", "fotograma": 3})
        original = huella(os.path.join(self.reel, "FINAL - Así nace.mp4"))
        os.environ["ANTHROPIC_API_KEY"] = "no-debe-llegar"
        os.environ["FAKE_REGISTRO"] = registro = os.path.join(self.e.dir, "llamadas.jsonl")
        try:
            j = self.ajuste("exito", notas=[n["id"]])
        finally:
            del os.environ["ANTHROPIC_API_KEY"], os.environ["FAKE_REGISTRO"]
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertEqual(self.finales(), ["FINAL - Así nace v2.mp4", "FINAL - Así nace.mp4"])
        self.assertEqual(huella(os.path.join(self.reel, "FINAL - Así nace.mp4")), original)
        self.assertEqual(leer_json(self.receta)["ajuste"]["bn"], "0.5-0.8")
        self.assertEqual(notas.leer(self.reel)[0]["estado"], "hecha")
        info = videos.info(self.alm, self.vid)
        self.assertEqual(info["versiones"][-1]["modo"], "ajuste")

        llamada = json.loads(open(registro, encoding="utf-8").readline())
        a = llamada["args"]
        for obligado in ("--restricted", "--strict-mcp-config", "--disable-slash-commands"):
            self.assertIn(obligado, a)
        self.assertEqual(a[a.index("--tools") + 1], "Read,Glob,Grep,Edit,Write")
        self.assertEqual(a[a.index("--permission-prompts") + 1], "none")
        self.assertNotIn("--bare", a)
        self.assertFalse(any("dangerously" in x for x in a))
        self.assertNotIn("ANTHROPIC_API_KEY", llamada["env"])
        self.assertNotIn(self.carpeta, llamada["cwd"])

        # segundo pedido: reanuda la misma conversación
        os.environ["FAKE_REGISTRO"] = registro
        try:
            j2 = self.ajuste("exito")
        finally:
            del os.environ["FAKE_REGISTRO"]
        self.assertIn("--resume", json.loads(open(registro, encoding="utf-8").readlines()[-1])["args"])
        with self.assertRaisesRegex(ErrorUsuario, "más recientes"):
            self.e.app.tareas.deshacer(j["id"])
        self.e.app.tareas.deshacer(j2["id"])
        self.e.app.tareas.deshacer(j["id"])
        self.assertEqual(leer_json(self.receta)["ajuste"]["bn"], "")
        self.assertEqual(notas.leer(self.reel)[0]["estado"], "pendiente")
        self.assertTrue(videos.registro_versiones(self.reel)["FINAL - Así nace v2.mp4"]["descartada"])
        self.assertEqual(len(self.finales()), 3)          # nada se borra

    def test_pregunta_y_respuesta(self):
        j = self.ajuste("pregunta")
        self.assertEqual(j["estado"], "pregunta")
        with self.assertRaisesRegex(ErrorUsuario, "en marcha"):
            self.ajuste("exito")
        self.e.app.tareas.responder(j["id"], "la de siempre")
        self.assertEqual(self.e.esperar(j["id"])["estado"], "listo")

    def test_json_invalido_se_corrige_una_vez(self):
        j = self.ajuste("invalido")
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertEqual(leer_json(self.receta)["ajuste"]["bn"], "0.2-0.4")

    def test_invalido_dos_veces_no_aplica_nada(self):
        j = self.ajuste("invalido_siempre")
        self.assertEqual((j["estado"], j["error"]["tipo"]), ("error", "validacion"))
        self.assertEqual(leer_json(self.receta)["ajuste"]["bn"], "")
        self.assertEqual(len(self.finales()), 1)

    def test_escrituras_fuera_de_la_lista_se_ignoran(self):
        proyecto = huella(os.path.join(self.reel, "proyecto.json"))
        self.assertEqual(self.ajuste("fuera")["estado"], "listo")
        self.assertEqual(huella(os.path.join(self.reel, "proyecto.json")), proyecto)
        self.assertFalse(os.path.exists(os.path.join(self.reel, "trabajo", "app", "intruso.json")))

    def test_sin_cambios_no_monta(self):
        j = self.ajuste("nada")
        self.assertEqual(j["estado"], "listo")
        self.assertEqual(len(self.finales()), 1)

    def test_estilo_pide_aprobacion(self):
        antes = huella(self.reglas)
        j = self.ajuste("estilo")
        self.assertEqual(j["estado"], "aprobacion", j["error"])
        self.assertEqual(huella(self.reglas), antes)
        self.assertEqual(len(self.finales()), 1)
        self.e.app.tareas.aprobar(j["id"], [])
        j = self.e.esperar(j["id"])
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertIn("regla nueva", open(self.reglas, encoding="utf-8").read())
        self.assertEqual(len(self.finales()), 2)

    def test_omitir_el_estilo(self):
        antes = huella(self.reglas)
        j = self.ajuste("estilo")
        self.e.app.tareas.aprobar(j["id"], ["estilo/Reglas-de-estilo.md"])
        self.assertEqual(self.e.esperar(j["id"])["estado"], "listo")
        self.assertEqual(huella(self.reglas), antes)

    def test_conflicto_si_el_original_cambia(self):
        os.environ["FAKE_PISAR"] = self.receta
        try:
            j = self.ajuste("conflicto")
        finally:
            del os.environ["FAKE_PISAR"]
        self.assertEqual(j["estado"], "error")
        self.assertIn("cambió mientras", j["error"]["mensaje"])
        self.assertTrue(leer_json(self.receta)["pisado"])

    def test_errores_de_sesion_y_limite(self):
        for escenario, tipo in (("auth", "autenticacion"), ("limite", "limite")):
            j = self.ajuste(escenario)
            self.assertEqual((j["estado"], j["error"]["tipo"]), ("error", tipo))
            os.remove(os.path.join(self.e.app.config.dir_datos, "staging", self.vid, ".escenario"))

    def test_cancelar_un_claude_colgado(self):
        j = self.e.app.tareas.crear({"tipo": "ajuste", "video": self.vid, "pedido": "[[escenario:colgado]]"})
        for _ in range(100):
            if any(x["tipo"] == "info" for x in self.e.app.historial.eventos(j["id"], 0)):
                break
            time.sleep(0.1)
        t = time.time()
        self.e.app.tareas.cancelar(j["id"])
        self.assertEqual(self.e.esperar(j["id"], 20)["estado"], "cancelado")
        self.assertLess(time.time() - t, 15)

    def test_montaje_fallido_se_puede_reintentar_y_deshacer(self):
        from app.motores.descargandolo import RECETA_BASE
        r = json.loads(json.dumps(RECETA_BASE))
        r["modo"], r["ajuste"]["musica"] = "ajuste", "auto:synthwave"
        videos.cambiar_receta(self.alm, self.vid, r)
        j = self.e.trabajo(tipo="render", video=self.vid)
        self.assertEqual((j["estado"], j["error"]["tipo"]), ("error", "montaje"))
        self.assertIn("fallo simulado", j["error"]["mensaje"])
        r["ajuste"]["musica"] = ""
        videos.cambiar_receta(self.alm, self.vid, r)
        self.e.app.tareas.reintentar(j["id"])
        self.assertEqual(self.e.esperar(j["id"])["estado"], "listo")

    def test_interrumpidos_al_reiniciar(self):
        j = self.e.app.historial.crear({"tipo": "render", "objetivo": f"video:{self.vid}", "video": self.vid, "etapas": ["montar"]})
        self.e.app.tareas.recuperar()
        self.assertEqual(self.e.app.historial.leer(j["id"])["estado"], "interrumpido")


class PrimeraEdicion(Base):
    def video_nuevo(self):
        vid = videos.crear(self.alm, self.cid, "Estreno", "toma única.mp4", "2026-04-05")
        return vid, self.alm.video(vid)[1]

    def test_toma_cruda_corta_antes_de_pedir_el_plan(self):
        apoyo.montaje_completo(self.e)
        vid, reel = self.video_nuevo()
        j = self.e.trabajo(tipo="primera_edicion", video=vid, modo="completo", pedido="[[escenario:exito]]")
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertEqual(j["salida"], "FINAL - Estreno v1.mp4")
        self.assertTrue(os.path.isfile(os.path.join(reel, j["salida"])))
        with open(os.path.join(reel, "trabajo", "pasos.txt")) as f:
            self.assertEqual(f.read().split(), ["transcribir.py", "cortar.py", "subtitulos.py", "reel.py"])
        turnos = [e for e in self.e.app.historial.eventos(j["id"], 0) if e["texto"] == "Claude está trabajando"]
        self.assertEqual(len(turnos), 2)

    def test_toma_ya_editada(self):
        apoyo.montaje_completo(self.e)
        vid, reel = self.video_nuevo()
        j = self.e.trabajo(tipo="primera_edicion", video=vid, modo="ajuste", pedido="[[escenario:exito]]")
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertEqual(videos.info(self.alm, vid)["versiones"][-1]["modo"], "ajuste")


class ReferenciasYSkill(Base):
    def nueva_referencia(self):
        cli = self.alm.cliente(self.cid)
        ficha, destino = referencias.nueva(cli, "gancho viral.mp4")
        apoyo.video(destino, fps=25, segundos=2, ancho=320, alto=180)       # horizontal
        ficha["estado"] = "preparando"
        referencias.guardar(cli, ficha)
        j = self.e.trabajo(tipo="preparar_ref", cliente=self.cid, referencia=ficha["id"])
        self.assertEqual(j["estado"], "listo", j["error"])
        return cli, ficha["id"]

    def test_preparar_anotar_analizar_aprobar_restaurar(self):
        cli, rid = self.nueva_referencia()
        d = referencias.carpeta(cli, rid)
        indice = leer_json(os.path.join(d, "evidencia", "indice.json"))
        self.assertEqual((indice["ancho"], indice["alto"], indice["fps"]), (320, 180, 25.0))
        self.assertTrue(os.path.isfile(os.path.join(d, "evidencia", "hoja-01.jpg")))
        a = referencias.anotar(cli, rid, {"t0": 0.4, "t1": 1.2, "decision": "tomar", "categoria": "zoom", "texto": "zoom lento"})
        self.assertEqual(a["id"], "a1")
        j = self.e.trabajo(tipo="analizar", cliente=self.cid, referencias=[rid], pedido="")
        self.assertEqual(j["estado"], "listo", j["error"])
        staging = os.path.join(self.e.app.config.dir_datos, "staging", f"analisis_{self.cid}", "referencias", rid)
        self.assertEqual(len(os.listdir(os.path.join(staging, "secuencias", "a1"))), 10)
        estado = habilidades.estado(cli)
        self.assertNotIn("allowed-tools", estado["borrador"])
        self.assertTrue(estado["borrador"].startswith("---\nname: cliente-"))
        self.assertEqual([r["id"] for r in estado["analisis"]["referencias"]], [rid])
        self.assertIsNone(estado["activa"])
        v1 = habilidades.aprobar(self.alm, cli)
        publicada = os.path.join(self.e.app.config.espacio, ".claude", "skills", f"cliente-{cli['slug']}", "SKILL.md")
        self.assertTrue(os.path.isfile(publicada))
        self.assertEqual(referencias.leer(cli, rid)["analisis"]["se_toma"], ["cortes"])
        cli = self.alm.cliente(self.cid)
        v2 = habilidades.aprobar(self.alm, cli, "# Otra versión")
        self.assertEqual((v1, v2), ("v001", "v002"))
        habilidades.restaurar(self.alm, cli, v1)
        self.assertIn("Cortes rápidos", open(publicada, encoding="utf-8").read())
        # los siguientes ajustes reciben la skill activa
        self.ajuste("exito")
        recibido = os.path.join(self.e.app.config.dir_datos, "staging", self.vid, "contexto", "skill-cliente.md")
        self.assertIn("Cortes rápidos", open(recibido, encoding="utf-8").read())

    def test_documento_word(self):
        import zipfile
        cli = self.alm.cliente(self.cid)
        ficha, destino = referencias.nueva(cli, "manual.docx")
        with zipfile.ZipFile(destino, "w") as z:
            z.writestr("word/document.xml", "<w:document><w:p><w:t>Tono cercano &amp; directo</w:t></w:p></w:document>")
        referencias.guardar(cli, ficha)
        self.e.trabajo(tipo="preparar_ref", cliente=self.cid, referencia=ficha["id"])
        texto = open(os.path.join(referencias.carpeta(cli, ficha["id"]), "evidencia", "texto.txt"), encoding="utf-8").read()
        self.assertEqual(texto, "Tono cercano & directo")

    def test_efecto_necesita_aprobacion_y_solo_carga_lo_aprobado(self):
        efecto = {"nombre": "Destello", "descripcion": "flash al cortar"}
        j = self.e.trabajo(tipo="efecto", cliente=self.cid, efecto=efecto)
        self.assertEqual(j["estado"], "aprobacion", j["error"])
        destino = os.path.join(self.carpeta, "Mi estilo", "efectos", "destello.py")
        self.assertFalse(os.path.exists(destino))
        self.assertEqual([c["nombre"] for c in j["propuesta"]], ["efectos/destello.py"])
        self.e.app.tareas.aprobar(j["id"], [])
        j = self.e.esperar(j["id"])
        self.assertEqual(j["estado"], "listo", j["error"])
        cli = self.alm.cliente(self.cid)
        m = self.alm.motor(cli)
        self.assertIn("destello", m.tipos_apoyo(cli))
        with open(destino, "a") as f:
            f.write("# alterado\n")
        self.assertNotIn("destello", m.tipos_apoyo(cli))          # cambiar el archivo anula la aprobación

    def test_efecto_que_no_carga_no_se_guarda(self):
        j = self.e.trabajo(tipo="efecto", cliente=self.cid, efecto={"nombre": "Roto", "descripcion": "x"}, pedido="[[escenario:efecto_roto]]")
        self.e.app.tareas.aprobar(j["id"], [])
        j = self.e.esperar(j["id"])
        self.assertEqual(j["estado"], "error")
        self.assertFalse(os.path.exists(os.path.join(self.carpeta, "Mi estilo", "efectos", "roto.py")))


if __name__ == "__main__":
    unittest.main()
