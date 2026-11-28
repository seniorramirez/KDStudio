"""Varios estilos por cliente y muestras de estilo sobre un video."""
import os

from app.dominio import capas, habilidades, referencias, videos
from app.util import ErrorUsuario, guardar_json, leer_json

from . import apoyo
from .test_trabajos import Base


class Estilos(Base):
    def referencia(self):
        cli = self.alm.cliente(self.cid)
        ficha, destino = referencias.nueva(cli, "ref.mp4")
        apoyo.video(destino, segundos=1)
        ficha["estado"] = "preparando"
        referencias.guardar(cli, ficha)
        self.assertEqual(self.e.trabajo(tipo="preparar_ref", cliente=self.cid, referencia=ficha["id"])["estado"], "listo")
        return ficha["id"]

    def test_varios_estilos_con_su_propia_skill(self):
        rid = self.referencia()
        j = self.e.trabajo(tipo="analizar", cliente=self.cid, referencias=[rid], nuevo_estilo="Sentado")
        self.assertEqual(j["estado"], "listo", j["error"])
        j = self.e.trabajo(tipo="analizar", cliente=self.cid, referencias=[rid], nuevo_estilo="Dinámico de pie")
        self.assertEqual(j["estado"], "listo", j["error"])
        cli = self.alm.cliente(self.cid)
        ids = [e["id"] for e in habilidades.lista(cli)]
        self.assertEqual(ids, ["sentado", "dinamico-de-pie"])
        self.assertTrue(os.path.isfile(os.path.join(self.carpeta, "_editor", "skills", "dinamico-de-pie", "borrador", "SKILL.md")))
        habilidades.aprobar(self.alm, cli, "# Estilo sentado", "sentado")
        habilidades.aprobar(self.alm, cli, "# Estilo de pie", "dinamico-de-pie")
        cli = self.alm.cliente(self.cid)
        self.assertEqual(habilidades.defecto(cli), "sentado")
        self.assertEqual(cli["skill_activa"], "v001")
        publicada = os.path.join(self.e.app.config.espacio, ".claude", "skills", f"cliente-{cli['slug']}-dinamico-de-pie", "SKILL.md")
        texto = open(publicada, encoding="utf-8").read()
        self.assertIn("# Estilo de pie", texto)
        self.assertIn("Dinámico de pie", texto)
        # cada pedido recibe la skill del estilo elegido; sin elegir, la del estilo por defecto
        recibido = os.path.join(self.e.app.config.dir_datos, "staging", self.vid, "contexto", "skill-cliente.md")
        self.ajuste("exito", skill="dinamico-de-pie")
        self.assertIn("Estilo de pie", open(recibido, encoding="utf-8").read())
        self.ajuste("exito")
        self.assertIn("Estilo sentado", open(recibido, encoding="utf-8").read())
        # una conversación con Claude por estilo
        staging = os.path.join(self.e.app.config.dir_datos, "staging")
        self.assertEqual(sorted(n for n in os.listdir(staging) if n.endswith(".sesion.json")),
                         [f"{self.vid}.dinamico-de-pie.sesion.json", f"{self.vid}.sentado.sesion.json"])
        habilidades.predeterminar(self.alm, self.alm.cliente(self.cid), "dinamico-de-pie")
        self.ajuste("exito")
        self.assertIn("Estilo de pie", open(recibido, encoding="utf-8").read())
        # archivar no borra: aparta los archivos
        habilidades.archivar(self.alm, self.alm.cliente(self.cid), "sentado")
        cli = self.alm.cliente(self.cid)
        self.assertEqual([e["id"] for e in habilidades.lista(cli)], ["dinamico-de-pie"])
        self.assertTrue(any(n.startswith("estilo-sentado") for n in os.listdir(os.path.join(self.carpeta, "_editor", "papelera"))))
        with self.assertRaises(ErrorUsuario):
            habilidades.crear(self.alm, cli, "dinámico de pie")
        with self.assertRaises(ErrorUsuario):
            self.e.app.tareas.crear({"tipo": "ajuste", "video": self.vid, "toda_la_skill": True, "skill": "no-existe"})

    def test_los_clientes_antiguos_conservan_su_skill(self):
        cli = self.alm.cliente(self.cid)
        os.makedirs(os.path.join(self.carpeta, "_editor", "skill", "versiones", "v001"))
        with open(os.path.join(self.carpeta, "_editor", "skill", "versiones", "v001", "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("# Antigua")
        datos = leer_json(os.path.join(self.carpeta, "_editor", "cliente.json"))
        guardar_json(os.path.join(self.carpeta, "_editor", "cliente.json"), {**datos, "skill_activa": "v001"})
        cli = self.alm.cliente(self.cid)
        self.assertEqual(habilidades.lista(cli), [{"id": "principal", "nombre": "Principal", "activa": "v001"}])
        self.assertIn("# Antigua", habilidades.activa(cli))
        nuevo = habilidades.crear(self.alm, cli, "Rojo")
        cli = self.alm.cliente(self.cid)
        self.assertEqual([e["id"] for e in habilidades.lista(cli)], ["principal", nuevo["id"]])
        self.assertEqual(habilidades.defecto(cli), "principal")
        self.assertIn("# Antigua", habilidades.activa(cli))

    def test_copiar_un_estilo_a_otro_cliente_con_sus_dibujos(self):
        cli = self.alm.cliente(self.cid)
        e = habilidades.crear(self.alm, cli, "Rojo")
        habilidades.aprobar(self.alm, self.alm.cliente(self.cid), "# Rojo", e["id"])
        codigo = os.path.join(capas.carpeta_codigo(cli), "rojo_texto.py")
        os.makedirs(os.path.dirname(codigo), exist_ok=True)
        with open(codigo, "w", encoding="utf-8") as f:
            f.write("def dibujar(imagen, t, dur, datos, ayuda):\n    pass\n")
        capas.aprobar_codigo(cli, codigo)
        otra, _ = apoyo.cliente_descargandolo(os.path.join(self.e.dir, "Otros"), "Otra marca", con_video=False)
        destino = self.alm.cliente(self.e.importar(otra))
        nuevo, avisos = habilidades.copiar(self.alm, self.alm.cliente(self.cid), e["id"], destino)
        destino = self.alm.cliente(destino["id"])
        self.assertEqual(avisos, [])
        self.assertIn("# Rojo", habilidades.activa(destino, nuevo["id"]))
        self.assertIn("rojo_texto", capas.codigos_aprobados(destino))


class Muestras(Base):
    def estilo(self, nombre="Rojo"):
        cli = self.alm.cliente(self.cid)
        e = habilidades.crear(self.alm, cli, nombre)
        habilidades.aprobar(self.alm, self.alm.cliente(self.cid), f"# {nombre}", e["id"])
        return e["id"]

    def muestra(self, sid, escenario):
        return self.e.trabajo(tipo="muestra", video=self.vid, version="FINAL - Así nace.mp4", skill=sid,
                              pedido=f"[[escenario:{escenario}]]")

    def test_la_muestra_no_toca_el_video_y_se_puede_usar(self):
        sid = self.estilo()
        # la aplicación puede crear sus fichas de control en trabajo/app; el video, sus archivos y sus capas no cambian
        sin_control = lambda: {k: v for k, v in apoyo.arbol(self.reel).items() if not k.startswith(os.path.join("trabajo", "app"))}
        antes = sin_control()
        j = self.muestra(sid, "texto")
        self.assertEqual(j["estado"], "listo", j["error"])
        self.assertEqual(sin_control(), antes)
        self.assertFalse(os.path.isfile(capas.ruta(self.reel)))
        self.assertTrue(os.path.getsize(self.e.app.tareas.ruta_previa(j["id"])) > 1000)
        recibido = os.path.join(self.e.app.config.dir_datos, "staging", f"muestra_{j['id']}", "contexto", "skill-cliente.md")
        self.assertIn("# Rojo", open(recibido, encoding="utf-8").read())
        nuevo = self.e.esperar(self.e.app.tareas.usar_muestra(j["id"])["id"])
        self.assertEqual(nuevo["estado"], "listo", nuevo["error"])
        self.assertEqual(len(self.finales()), 2)
        self.assertEqual(videos.registro_versiones(self.reel)[nuevo["salida"]]["capas"]["capas"][0]["texto"], "Texto 1")

    def test_dos_estilos_a_la_vez_y_dibujos_con_aprobacion(self):
        rojo, azul = self.estilo("Rojo"), self.estilo("Azul")
        j1 = self.e.app.tareas.crear({"tipo": "muestra", "video": self.vid, "version": "FINAL - Así nace.mp4", "skill": rojo,
                                      "pedido": "[[escenario:dibujo]]"})
        j2 = self.e.app.tareas.crear({"tipo": "muestra", "video": self.vid, "version": "FINAL - Así nace.mp4", "skill": azul,
                                      "pedido": "[[escenario:texto]]"})
        j1, j2 = self.e.esperar(j1["id"]), self.e.esperar(j2["id"])
        self.assertEqual(j2["estado"], "listo", j2["error"])
        self.assertEqual(j1["estado"], "aprobacion", j1["error"])
        self.assertNotIn("barra", capas.codigos_aprobados(self.alm.cliente(self.cid)))
        self.e.app.tareas.aprobar(j1["id"])
        j1 = self.e.esperar(j1["id"])
        self.assertEqual(j1["estado"], "listo", j1["error"])
        self.assertIn("barra", capas.codigos_aprobados(self.alm.cliente(self.cid)))
        self.assertEqual(len(self.finales()), 1)
        with self.assertRaises(ErrorUsuario):            # la misma muestra no se pide dos veces a la vez
            self.e.app.tareas._libre(f"muestra:{self.vid}:{rojo}")
            self.e.app.tareas.crear({"tipo": "muestra", "video": self.vid, "version": "FINAL - Así nace.mp4", "skill": "nada"})

    def test_sin_estilo_aprobado_no_hay_muestra(self):
        cli = self.alm.cliente(self.cid)
        e = habilidades.crear(self.alm, cli, "Vacío")
        with self.assertRaises(ErrorUsuario):
            self.e.app.tareas.crear({"tipo": "muestra", "video": self.vid, "version": "FINAL - Así nace.mp4", "skill": e["id"]})
