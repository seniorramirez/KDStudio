"""Los pedidos a Claude sobre contenido: proponer el perfil, dar ideas y escribir carruseles.

Claude solo lee la carpeta temporal y devuelve datos; la aplicación los revisa y es la única que escribe en el cliente.
"""
import shutil
import uuid

from .. import prompts
from ..dominio import carruseles, ideas, perfil, referencias
from ..util import ErrorUsuario
from . import pasos, preparacion_carrusel

TIPOS = ("perfil_ia", "ideas", "carrusel")


class TareasCarrusel:
    """Se mezcla en «Tareas», que pone la cola, el historial y la llamada a Claude."""

    def preparar_ia(self, cliente, d, pedido):
        """Datos del trabajo (objetivo, etapas, título…). Aquí se rechaza lo que no se pueda pedir."""
        tipo = d.get("tipo")
        if tipo == "perfil_ia":
            return {"objetivo": f"perfil:{cliente['id']}", "etapas": ["perfil_claude"], "titulo": "Proponer el perfil"}
        if tipo == "ideas":
            try:
                cuantas = max(3, min(12, int(d.get("cuantas") or 8)))
            except (TypeError, ValueError):
                raise ErrorUsuario("Número de ideas no válido")
            return {"objetivo": f"ideas:{cliente['id']}", "etapas": ["ideas_claude"], "cuantas": cuantas,
                    "titulo": f"Proponer {cuantas} ideas de carruseles"}
        return self._preparar_carrusel(cliente, d, pedido)

    def _preparar_carrusel(self, cliente, d, pedido):
        if d.get("carrusel"):                                   # cambios sobre uno que ya existe
            _, ficha = carruseles.buscar(cliente, d["carrusel"])
            if not pedido:
                raise ErrorUsuario("Escribe qué quieres cambiar")
            return {"carrusel": ficha["id"], "rev": ficha.get("rev", 0), "formato": ficha["formato"], "origen": {},
                    "objetivo": f"carrusel:{ficha['id']}", "etapas": ["carrusel_claude"],
                    "titulo": f"Cambios en «{ficha['titulo']}»"}
        formato = d.get("formato") or "4x5"
        if formato not in carruseles.FORMATOS:
            raise ErrorUsuario("Formato desconocido")
        origen = d.get("origen") or {}
        tipo, oid = origen.get("tipo"), str(origen.get("id") or "")
        etapas, objetivo = ["carrusel_claude"], f"carrusel-nuevo:{uuid.uuid4().hex[:8]}"
        if tipo == "texto":
            if not pedido:
                raise ErrorUsuario("Escribe el tema o pega el texto del que sale el carrusel")
            titulo = pedido.split("\n")[0][:60]
        elif tipo == "idea":
            idea = ideas.buscar(cliente, oid)
            titulo, objetivo = idea["titulo"], f"idea:{oid}"
        elif tipo == "video":
            c, reel = self.alm.video(oid)
            if c["id"] != cliente["id"]:
                raise ErrorUsuario("Ese video es de otro cliente")
            motor = self.alm.motor(c)
            titulo = f"Del video «{self._titulo_video(reel)}»"
            if not preparacion_carrusel.transcripcion(motor, c, reel):
                if not (motor.toma(c, reel) and hasattr(motor, "pasos_transcribir")):
                    raise ErrorUsuario("Ese video no tiene transcripción ni una toma que transcribir")
                etapas.insert(0, "carrusel_transcribir")
        elif tipo == "referencia":
            ficha = referencias.leer(cliente, oid)
            if ficha.get("estado") != "lista":
                raise ErrorUsuario("Esa referencia todavía no está preparada")
            titulo = f"De «{ficha['nombre']}»"
        else:
            raise ErrorUsuario("Elige de dónde sale el carrusel")
        return {"carrusel": None, "formato": formato, "origen": {"tipo": tipo, "id": oid}, "objetivo": objetivo,
                "etapas": etapas, "titulo": f"Carrusel: {titulo}"[:120]}

    # ------------------------------------------------------------------ etapas
    def _pedir(self, job, nombre, carpeta, esquema, cancelar, **valores):
        """El pedido a Claude (con la respuesta del usuario si antes preguntó algo)."""
        texto = prompts.pedido(nombre, pedido=job["pedido"] or "(nada en particular)", **valores)
        if job["respuestas"]:
            texto += "\n\n## Respuesta del usuario a tus preguntas\n\n" + job["respuestas"][-1]
        return self._claude(job, carpeta, texto, esquema, cancelar, solo_lectura=True)

    def _contar(self, job, texto):
        self.historial.evento(job["id"], {"tipo": "claude", "texto": texto or ""})

    def etapa_perfil_claude(self, job, cancelar):
        cliente = self.alm.cliente(job["cliente"])
        carpeta = self._staging(f"perfil_{job['id']}")
        self.historial.evento(job["id"], {"tipo": "etapa", "texto": "Reuniendo el material del cliente"})
        preparacion_carrusel.para_perfil(self.alm, cliente, carpeta)
        datos = self._pedir(job, "perfil", carpeta, prompts.PERFIL, cancelar, cliente=cliente["nombre"])
        propuestas = perfil.interpretar(datos.get("respuestas"))
        job["resultado"] = {"resumen": datos.get("resumen"), "propuestas": propuestas,
                            "sin_datos": [str(x)[:200] for x in datos.get("sin_datos") or []][:40]}
        self._contar(job, datos.get("resumen"))
        self.historial.evento(job["id"], {"tipo": "listo", "texto": f"{len(propuestas)} respuesta(s) propuestas: revísalas en "
                                          "«Perfil». No se guarda nada sin ti."})
        shutil.rmtree(carpeta, ignore_errors=True)

    def etapa_ideas_claude(self, job, cancelar):
        cliente = self.alm.cliente(job["cliente"])
        carpeta = self._staging(f"ideas_{job['id']}")
        preparacion_carrusel.para_ideas(self.alm, cliente, carpeta)
        datos = self._pedir(job, "ideas", carpeta, prompts.IDEAS, cancelar, cliente=cliente["nombre"], cuantas=job["cuantas"])
        ritmo = perfil.leer(cliente)["respuestas"].get("ritmo", {})
        nuevas = ideas.agregar(cliente, (datos.get("ideas") or [])[:job["cuantas"]], ritmo)
        if not nuevas:
            raise ErrorUsuario("Claude no devolvió ninguna idea nueva")
        job["resultado"] = {"resumen": datos.get("resumen"), "ideas": len(nuevas)}
        self._contar(job, datos.get("resumen"))
        self.historial.evento(job["id"], {"tipo": "listo", "texto": f"{len(nuevas)} idea(s) nuevas en «Carruseles»"})
        shutil.rmtree(carpeta, ignore_errors=True)

    def etapa_carrusel_transcribir(self, job, cancelar):
        cliente, reel = self.alm.video(job["origen"]["id"])
        motor = self.alm.motor(cliente)
        motor.preparar_reel(cliente, reel)
        pasos.correr(motor.pasos_transcribir(cliente, reel), self.alm.h, self.historial.ruta(job["id"], "montaje.log"),
                     self._avisar(job), cancelar)

    def etapa_carrusel_claude(self, job, cancelar):
        cliente = self.alm.cliente(job["cliente"])
        carpeta = self._staging(f"carrusel_{job['id']}")
        self.historial.evento(job["id"], {"tipo": "etapa", "texto": "Preparando el material"})
        preparacion_carrusel.para_carrusel(self.alm, cliente, carpeta, job)
        ritmo = perfil.leer(cliente)["respuestas"].get("ritmo", {})
        laminas = (f"Unas {ritmo['laminas']} láminas." if ritmo.get("laminas")
                   else f"Entre 5 y 7 láminas (el límite es {carruseles.MAXIMO}).")
        if job.get("carrusel"):
            laminas = f"Conserva el número de láminas salvo que el pedido diga otra cosa (de {carruseles.MINIMO} a {carruseles.MAXIMO})."
        palabras = f"Como mucho {ritmo['palabras']} palabras por lámina." if ritmo.get("palabras") else ""
        datos = self._pedir(job, "carrusel", carpeta, prompts.CARRUSEL, cancelar, cliente=cliente["nombre"],
                            tarea="Cambiar un carrusel" if job.get("carrusel") else "Escribir un carrusel",
                            laminas=laminas, palabras=palabras)
        for intento in (1, 2):
            if not datos.get("laminas") and datos.get("preguntas"):
                job["resultado"] = {"resumen": datos.get("resumen"), "preguntas": datos["preguntas"]}
                job["estado"] = "pregunta"
                return "pausa"
            try:
                contenido = carruseles.desde_claude(datos, job["formato"])
                errores = carruseles.comprobar(self.alm, cliente, contenido)["errores"]
            except ErrorUsuario as e:
                contenido, errores = None, [{"lamina": None, "texto": str(e)}]
            if not errores or intento == 2:
                break
            self.historial.evento(job["id"], {"tipo": "aviso", "texto": "Hay cosas que no cumplen las reglas; se le pide a "
                                              "Claude que las corrija"})
            fallos = [(f"Lámina {e['lamina']}: " if e["lamina"] else "") + e["texto"] for e in errores[:20]]
            datos = self._claude(job, carpeta, "La validación rechazó tu respuesta. Corrígela y responde de nuevo completa, con el "
                                 "formato pedido.\n- " + "\n- ".join(fallos), prompts.CARRUSEL, cancelar, solo_lectura=True)
        if contenido is None:
            raise ErrorUsuario("Claude no devolvió un carrusel válido:\n" + "\n".join(e["texto"] for e in errores[:8]))
        verificar = carruseles.afirmaciones(datos.get("verificar"), len(contenido["laminas"]))
        if job.get("carrusel"):
            carruseles.aplicar(cliente, job["carrusel"], contenido, verificar, job["rev"])
        else:
            titulo = " ".join(str(datos.get("titulo") or "").split()) or job["titulo"].replace("Carrusel: ", "")
            job["carrusel"] = carruseles.crear(cliente, titulo, job["formato"], contenido, verificar)["id"]
            if job["origen"]["tipo"] == "idea":
                ideas.cambiar(cliente, job["origen"]["id"], estado="usada", carrusel=job["carrusel"])
        job["resultado"] = {"resumen": datos.get("resumen"), "verificar": len(verificar), "pendientes": len(errores)}
        self._contar(job, datos.get("resumen"))
        final = "Carrusel listo para revisar"
        if errores:
            final = f"Carrusel guardado con {len(errores)} cosa(s) por corregir a mano"
        if verificar:
            final += f" · {len(verificar)} afirmación(es) por verificar"
        self.historial.evento(job["id"], {"tipo": "listo", "texto": final})
        shutil.rmtree(carpeta, ignore_errors=True)

    @staticmethod
    def _titulo_video(reel):
        from ..dominio import videos

        return videos.titulo_de(reel)[0]
