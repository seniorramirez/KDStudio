"""Los trabajos que se pueden pedir desde la aplicación y sus etapas.

Estados: en_cola → ejecutando → listo | pregunta | aprobacion | error | cancelado | interrumpido | deshecho
"""
import difflib
import json
import os
import re
import threading
import traceback
import uuid

from .. import prompts, util
from ..dominio import capas, editor, habilidades, notas, referencias, videos
from ..medios import ingesta
from ..motores.base import Paso
from ..util import (ErrorUsuario, ahora, confinar, copiar, correr, guardar_json, guardar_texto, hoy, huella, leer_json,
                    leer_texto, slug)
from . import pasos, preparacion, tareas_carrusel, tareas_crecimiento, tareas_estilo, tareas_imagen
from .historial import ACTIVOS

REGLAS_NOMBRE = "estilo/Reglas-de-estilo.md"
PLUGINS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugins")
DIBUJAR_CAPAS = os.path.join(os.path.dirname(PLUGINS), "medios", "capas_render.py")
FORMATO_SESION = 2          # al cambiar lo que Claude puede hacer, las conversaciones antiguas no se reanudan

TAREA_CORTES = ("Lee `contexto/frases.txt` y decide qué frases NO entran (repeticiones: quédate con la toma completa más "
                "limpia; errores; relleno que no aporta). Escribe en `editar/receta.json`: `completo.quitar`, `completo.claves` "
                "(palabras clave, una cada 3-5 s como mucho), `completo.corregir` (nombres mal transcritos, «mal=bien»), "
                "`completo.musica` y la miniatura (`completo.portada.usar` y `lineas`, separadas con «|»). Deja «modo» en "
                "«completo». Todavía NO escribas plan.json ni capas.json: sus tiempos dependen de los cortes.")
TAREA_PLAN = ("El video ya está cortado: usa `contexto/palabras-corte.json` (es el reloj de todo). Escribe `editar/plan.json` "
              "con el gancho, los planos, las tomas de apoyo donde se habla de cada idea, las tarjetas y el resto según la "
              "skill del cliente. No cambies los cortes ni los subtítulos de la receta. Si el pedido necesita textos o "
              "imágenes encima, escribe `editar/capas.json` con ese mismo reloj.")
TAREA_AJUSTE = ("La toma ya viene editada: no se corta ni se subtitula. Configura `editar/receta.json` → `ajuste` (música, "
                "`bn`, `limpiar_voz`, `efectos`) y deja «modo» en «ajuste». Textos, imágenes, zoom o cortes van en "
                "`editar/capas.json`.")

PORCENTAJE = re.compile(r"(?<![\d.])(\d{1,3})\s?%")
PEDIDO_TODA_LA_SKILL = (
    "Aplica a este video todos los efectos y reglas de la skill del cliente que se puedan (`contexto/skill-cliente.md` y, si "
    "existe, `contexto/efectos-de-la-skill.json`), usando capas y, si hace falta, dibujos a medida en `editar/codigo/`. "
    "No me preguntes: ante una duda elige la opción más parecida (fuente, duración, posición, color) y sigue. Revisa que los "
    "textos no se pisen entre sí ni tapen la cara. En el resumen di qué quedó hecho, qué quedó aproximado y qué no se pudo "
    "y por qué.")

FORMATO_EFECTO = {
    "descargandolo": """Un solo archivo `editar/efectos/<nombre_en_minusculas>.py`, con el contrato de `contexto/motor/apoyos.py`:
```python
@AP.plantilla
def nombre_del_efecto(n, datos, inicio, fin, marca):
    return html, lineas_js, efectos_de_sonido
AP.CSS += "#apoyos-root .mi-clase { ... }"
```
`AP` ya está disponible (no lo importes; puedes usar AP.ft, AP.to, AP.esc, AP.ventana, AP.ev). El nombre de la función es
el «tipo» que se usará en plan.json y no puede repetir uno existente. Escapa todo texto con AP.esc. Estado inicial oculto
en el CSS, `fromTo` con immediateRender:false, y contenido entre y = 150 y 940 del panel.""",
    "codex": """Un archivo `editar/efectos/<nombre>.html`: escena determinista (solo depende de t), fondo transparente, sin red,
con el contrato `escena({...}, (MG) => (t) => {...})`.""",
}


class Tareas(tareas_carrusel.TareasCarrusel, tareas_crecimiento.TareasCrecimiento, tareas_estilo.TareasEstilo,
             tareas_imagen.TareasImagen):
    def __init__(self, alm, puente, historial, codex):
        self.codex = codex
        self.alm = alm
        self.puente = puente
        self.historial = historial
        self.cola = None
        self.candado = threading.RLock()

    # ------------------------------------------------------------------ órdenes desde la interfaz
    def recuperar(self):
        """Al arrancar: lo que quedó a medias se marca como interrumpido."""
        for j in self.historial.listar(limite=0):
            if j["estado"] in ("en_cola", "ejecutando"):
                j["estado"] = "interrumpido"
                j["error"] = {"tipo": "interrumpido", "mensaje": "La aplicación se cerró mientras trabajaba. Puedes reintentar."}
                self._cerrar(j)

    def _libre(self, objetivo, salvo=None):
        for j in self.historial.listar(limite=0):
            if j.get("objetivo") == objetivo and j["estado"] in ACTIVOS and j["id"] != salvo:
                raise ErrorUsuario("Ya hay un trabajo en marcha o esperando respuesta aquí. Termínalo o cancélalo primero.", 409)

    def _estilo(self, cliente, d, exigir_activa=False):
        """El estilo elegido para un trabajo (o el de por defecto). Devuelve su id o None si el cliente no tiene."""
        e = habilidades.obtener(cliente, d.get("skill") or None)
        if exigir_activa and not (e and e.get("activa")):
            raise ErrorUsuario("Ese estilo no tiene una skill aprobada. Créala y apruébala en la pestaña «Estilos» del cliente.")
        return e["id"] if e else None

    def crear(self, d):
        tipo = d.get("tipo")
        pedido = str(d.get("pedido") or "").strip()[:8000]
        base = {"tipo": tipo, "pedido": pedido}
        if tipo == "muestra":
            cliente, reel = self.alm.video(d.get("video"))
            sid = self._estilo(cliente, d, exigir_activa=True)
            nombre = habilidades.obtener(cliente, sid)["nombre"]
            version = d.get("version")
            editor.base_de(self.alm, cliente, reel, version)               # valida que la versión exista
            etapas = ["muestra_claude", "muestra_montar"]
            if self.alm.motor(cliente).toma(cliente, reel) and hasattr(self.alm.motor(cliente), "pasos_transcribir"):
                etapas.insert(0, "transcribir")                             # solo hace algo si falta la transcripción
            base.update(video=d["video"], video_titulo=videos.titulo_de(reel)[0], version=version, skill=sid,
                        skill_nombre=nombre, objetivo=f"muestra:{d['video']}:{sid}", etapas=etapas,
                        titulo=f"Probar el estilo «{nombre}»", notas_ids=[])
        elif tipo in ("ajuste", "render", "primera_edicion", "capas"):
            cliente, reel = self.alm.video(d.get("video"))
            titulo = videos.titulo_de(reel)[0]
            base.update(video=d["video"], video_titulo=titulo, objetivo=f"video:{d['video']}")
            if tipo in ("ajuste", "primera_edicion"):
                base["skill"] = self._estilo(cliente, d)
            if tipo == "ajuste":
                pendientes = {n["id"] for n in notas.leer(reel) if n.get("estado") == "pendiente"}
                ids = [int(i) for i in d.get("notas") or [] if int(i) in pendientes]
                toda = bool(d.get("toda_la_skill"))
                if toda:
                    self._estilo(cliente, d, exigir_activa=True)
                    base.update(toda_la_skill=True, pedido=PEDIDO_TODA_LA_SKILL + (f"\n\nAdemás: {pedido}" if pedido else ""))
                elif not pedido and not ids:
                    raise ErrorUsuario("Escribe qué quieres cambiar o selecciona alguna nota pendiente")
                base.update(notas_ids=ids, version=d.get("version"), etapas=_etapas(["claude", "aplicar"], d.get("previa")),
                            titulo="Aplicar toda la skill" if toda else pedido[:80] or f"Aplicar {len(ids)} nota(s)")
            elif tipo == "render":
                base.update(etapas=["montar"], titulo="Volver a montar")
            elif tipo == "capas":                  # cambios hechos a mano en el editor: sin Claude
                motor = self.alm.motor(cliente)
                version = d.get("version")
                _, ruta = editor.base_de(self.alm, cliente, reel, version)
                datos = d.get("capas")
                errores = capas.validar(cliente, motor, reel, datos, self.alm.medios.probe(ruta)["dur"])
                if errores:
                    raise ErrorUsuario("\n".join(errores[:12]))
                base.update(version=version, capas_nuevas=capas.normal(datos), notas_ids=[],
                            etapas=_etapas(["capas"], d.get("previa")),
                            titulo=str(d.get("titulo") or "Cambios hechos en el editor")[:120])
            else:
                if cliente["motor"] != "descargandolo":
                    raise ErrorUsuario("La primera edición automática solo está disponible en el motor Descargándolo")
                modo = d.get("modo")
                if modo not in ("completo", "ajuste"):
                    raise ErrorUsuario("Elige el modo de edición")
                if not self.alm.motor(cliente).toma(cliente, reel):
                    raise ErrorUsuario("Este video no tiene una toma válida. Elígela en «Opciones de montaje».")
                etapas = ["transcribir", "claude", "aplicar"] + (["cortar", "claude", "aplicar"] if modo == "completo" else []) + ["montar"]
                base.update(modo=modo, etapas=etapas, titulo="Primera edición", notas_ids=[])
        elif tipo == "analizar":
            cliente = self.alm.cliente(d.get("cliente"))
            listas = {r["id"] for r in referencias.listar(cliente) if r["estado"] == "lista"}
            refs = [r for r in d.get("referencias") or [] if r in listas]
            if not refs:
                raise ErrorUsuario("Selecciona al menos una referencia ya preparada")
            if d.get("nuevo_estilo"):
                with self.candado:
                    sid = habilidades.crear(self.alm, cliente, d["nuevo_estilo"])["id"]
            else:
                e = habilidades.obtener(cliente, d.get("skill") or None, crear=True)
                sid = e["id"]
            nombre = next((x["nombre"] for x in habilidades.lista(cliente) if x["id"] == sid), "Principal")
            base.update(referencias=refs, skill=sid, objetivo=f"skill:{cliente['id']}:{sid}", etapas=["analizar"],
                        titulo=f"Estilo «{nombre}» con {len(refs)} referencia(s)")
        elif tipo == "efecto":
            cliente = self.alm.cliente(d.get("cliente"))
            e = d.get("efecto") or {}
            nombre = " ".join(str(e.get("nombre") or "").split())[:80]
            if not nombre or not str(e.get("descripcion") or "").strip():
                raise ErrorUsuario("El efecto necesita nombre y descripción")
            limpio = {"nombre": nombre, "descripcion": str(e.get("descripcion"))[:4000], "duracion_s": e.get("duracion_s"),
                      "parametros": str(e.get("parametros") or "")[:2000], "referencias": [str(r) for r in e.get("referencias") or []]}
            # cada efecto va por separado: uno que espere respuesta no frena a los demás
            base.update(efecto=limpio, skill=self._estilo(cliente, d), objetivo=f"efecto:{cliente['id']}:{slug(nombre)}",
                        etapas=["claude_efecto", "aplicar_efecto"],
                        titulo=f"Efecto: {nombre}")
        elif tipo == "preparar_ref":
            cliente = self.alm.cliente(d.get("cliente"))
            ficha = referencias.leer(cliente, d.get("referencia"))
            base.update(referencia=ficha["id"], objetivo=f"ref:{ficha['id']}", etapas=["preparar"], titulo=f"Preparar {ficha['nombre']}")
        elif tipo in tareas_carrusel.TIPOS:
            cliente = self.alm.cliente(d.get("cliente"))
            base.update(self.preparar_ia(cliente, d, pedido))
        elif tipo in tareas_crecimiento.TIPOS:
            cliente = self.alm.cliente(d.get("cliente"))
            base.update(self.preparar_crecimiento(cliente, d, pedido))
        elif tipo in tareas_estilo.TIPOS:
            cliente = self.alm.cliente(d.get("cliente"))
            base.update(self.preparar_estilo(cliente, d))
        elif tipo in tareas_imagen.TIPOS:
            cliente, datos = self.preparar_imagen(d, pedido)
            base.update(datos)
        else:
            raise ErrorUsuario("Tipo de trabajo desconocido")
        base.update(cliente=cliente["id"], cliente_nombre=cliente["nombre"])
        with self.candado:
            self._libre(base["objetivo"])
            job = self.historial.crear(base)
            if tipo == "preparar_ref":
                ficha["estado"] = "preparando"
                referencias.guardar(cliente, ficha)
            self._encolar(job)
        return job

    def _encolar(self, job):
        self.cola.encolar(job["id"], {"preparar_ref": "medios", "imagen": "codex"}.get(job["tipo"], "ia"))

    def cancelar(self, jid):
        with self.candado:
            job = self.historial.leer(jid)
            if job["estado"] == "ejecutando":
                self.cola.cancelar(jid)
            elif job["estado"] in ACTIVOS:
                self.cola.cancelar(jid)
                job["estado"] = "cancelado"
                self._cerrar(job)
                self._descartar_previa(job)
            else:
                raise ErrorUsuario("Ese trabajo ya terminó", 409)

    def aprobar(self, jid, omitir=()):
        with self.candado:
            job = self.historial.leer(jid)
            if job["estado"] != "aprobacion":
                raise ErrorUsuario("Ese trabajo no está esperando aprobación", 409)
            job["propuesta"] = [c for c in job["propuesta"] if c["nombre"] not in set(omitir or ())]
            job.pop("esperando", None)
            job["estado"] = "en_cola"
            self.historial.guardar(job)
            self._encolar(job)

    def rechazar(self, jid):
        with self.candado:
            job = self.historial.leer(jid)
            if job["estado"] != "aprobacion":
                raise ErrorUsuario("Ese trabajo no está esperando aprobación", 409)
            job["estado"], job["propuesta"] = "cancelado", []
            self._cerrar(job)
            self._descartar_previa(job)

    def _descartar_previa(self, job):
        """Si no se aceptó la vista previa, los archivos vuelven a como estaban."""
        if job.get("esperando") == "previa" and job.get("aplicado"):
            self.deshacer(job["id"])

    def responder(self, jid, texto):
        texto = str(texto or "").strip()[:6000]
        with self.candado:
            job = self.historial.leer(jid)
            if job["estado"] != "pregunta" or not texto:
                raise ErrorUsuario("No hay ninguna pregunta pendiente o la respuesta está vacía", 409)
            job["respuestas"].append(texto)
            job["estado"] = "en_cola"
            self.historial.guardar(job)
            self.historial.evento(jid, {"tipo": "usuario", "texto": texto})
            self._encolar(job)

    def reintentar(self, jid):
        with self.candado:
            job = self.historial.leer(jid)
            if job["estado"] not in ("error", "cancelado", "interrumpido") or job["etapa"] >= len(job["etapas"]):
                raise ErrorUsuario("Ese trabajo no se puede reintentar", 409)
            self._libre(job["objetivo"], salvo=jid)
            if job.get("video") and self._posteriores(job):
                raise ErrorUsuario("Hay cambios más recientes en este video; haz un pedido nuevo.", 409)
            job.update(estado="en_cola", error=None)
            self.historial.guardar(job)
            self._encolar(job)

    def _posteriores(self, job):
        return [j for j in self.historial.listar(video=job.get("video"), limite=0)
                if j.get("orden", 0) > job.get("orden", 0) and j.get("aplicado") and j["estado"] != "deshecho"]

    def deshacer(self, jid):
        with self.candado:
            job = self.historial.leer(jid)
            if not job.get("video") or job["estado"] in ACTIVOS or job["estado"] == "deshecho" or not job.get("aplicado"):
                raise ErrorUsuario("No hay nada que deshacer en ese trabajo", 409)
            self._libre(job["objetivo"], salvo=jid)
            if self._posteriores(job):
                raise ErrorUsuario("Primero deshaz los cambios más recientes de este video.", 409)
            cambiados = [r["real"] for r in job["respaldo"] if huella(r["real"]) != r.get("despues")]
            if cambiados:
                raise ErrorUsuario("No puedo deshacer: estos archivos cambiaron después del trabajo:\n"
                                   + "\n".join(os.path.basename(c) for c in cambiados), 409)
            for r in job["respaldo"]:
                if r["copia"] is not None:
                    copiar(self.historial.ruta(jid, "antes", r["copia"]), r["real"])
                elif os.path.isfile(r["real"]):
                    os.remove(r["real"])           # lo creó este trabajo
            cliente, reel = self.alm.video(job["video"])
            if job.get("salida") and os.path.isfile(os.path.join(reel, job["salida"])):
                videos.descartar_version(reel, job["salida"])
            for nid in job.get("notas_hechas") or []:
                notas.cambiar(reel, nid, {"estado": "pendiente"})
            self._olvidar_sesion(job)
            job["estado"] = "deshecho"
            self.historial.guardar(job)
            self.historial.evento(jid, {"tipo": "info", "texto": "Cambios deshechos. El video generado queda marcado como descartado."})

    @staticmethod
    def error_ia(tipo, mensaje):
        return ErrorClaude(tipo, mensaje)

    # ------------------------------------------------------------------ ejecución
    def ejecutar(self, jid):
        with self.candado:
            job = self.historial.leer(jid)
            if job["estado"] != "en_cola":
                return
            job["estado"] = "ejecutando"
            self.historial.guardar(job)
        cancelar = self.cola.cancelacion(jid)
        try:
            while job["etapa"] < len(job["etapas"]):
                if cancelar.is_set():
                    raise pasos.Cancelado()
                etapa = job["etapas"][job["etapa"]]
                if getattr(self, "etapa_" + etapa)(job, cancelar) == "pausa":
                    self.historial.guardar(job)
                    return
                job["etapa"] += 1
                self.historial.guardar(job)
            job["estado"] = "listo"
        except pasos.Cancelado:
            job["estado"] = "cancelado"
        except pasos.ErrorPaso as e:
            job.update(estado="error", error={"tipo": "montaje", "mensaje": str(e)})
        except ErrorClaude as e:
            job.update(estado="cancelado" if e.tipo == "cancelado" else "error",
                       error=None if e.tipo == "cancelado" else {"tipo": e.tipo, "mensaje": str(e)})
        except ErrorUsuario as e:
            job.update(estado="cancelado" if cancelar.is_set() else "error", error={"tipo": "validacion", "mensaje": str(e)})
        except Exception as e:
            traceback.print_exc()
            guardar_texto(self.historial.ruta(jid, "error.txt"), traceback.format_exc())
            job.update(estado="error", error={"tipo": "interno", "mensaje": f"{type(e).__name__}: {e}"})
        if util.CERRANDO.is_set() and job["estado"] != "listo":
            return                   # no es un fallo del trabajo: al volver a abrir queda como «interrumpido»
        if job.get("referencia") and job["estado"] != "listo":
            self._referencia_fallida(job)
        if job["estado"] == "error":
            self.historial.evento(jid, {"tipo": "error", "texto": job["error"]["mensaje"]})
        self._cerrar(job)

    def _cerrar(self, job):
        """Anota cómo quedó cada archivo tocado, para saber luego si es seguro deshacer."""
        for r in job.get("respaldo") or []:
            r["despues"] = huella(r["real"])
        self.historial.guardar(job)

    def _avisar(self, job):
        def f(ev):
            if ev.get("tipo") == "uso":
                job["uso"] = {"ventanas": ev.get("uso"), "reinicia": ev.get("reinicia")}
                return
            if ev.get("tipo") == "etapa":
                self._avance(job, ev.get("texto"), None)
            elif ev.get("tipo") == "salida":
                m = PORCENTAJE.search(ev.get("texto") or "")
                if m and int(m.group(1)) <= 100 and int(m.group(1)) != job.get("progreso"):
                    self._avance(job, job.get("fase"), int(m.group(1)))
            self.historial.evento(job["id"], ev)
        return f

    def _avance(self, job, fase, progreso):
        """Qué se está haciendo y cuánto falta (si el programa lo dice), para el indicador de la pantalla."""
        job.update(fase=fase, progreso=progreso)
        self.historial.guardar(job)

    def _respaldar(self, job, rutas):
        ya = {r["real"] for r in job["respaldo"]}
        for real in rutas:
            if not real or real in ya:
                continue
            copia = None
            if os.path.isfile(real):
                copia = f"{len(job['respaldo']):03d}_{os.path.basename(real)}"
                copiar(real, self.historial.ruta(job["id"], "antes", copia))
            job["respaldo"].append({"real": real, "copia": copia, "despues": huella(real)})
            ya.add(real)
        self.historial.guardar(job)

    # ---------- Claude
    def _staging(self, nombre):
        return os.path.join(self.alm.config.dir_datos, "staging", nombre)

    def _olvidar_sesion(self, job):
        # todas las conversaciones de ese video (una por estilo)
        carpeta, inicio = self._staging(""), f"{job.get('video')}."
        for n in os.listdir(carpeta) if os.path.isdir(carpeta) else []:
            if n.startswith(inicio) and n.endswith(".sesion.json"):
                os.remove(os.path.join(carpeta, n))

    def _claude(self, job, carpeta, texto, esquema, cancelar, sesion_archivo=None, solo_lectura=False):
        if sesion_archivo:
            guardada = leer_json(sesion_archivo, {}) or {}
            sesion = guardada.get("id") if guardada.get("formato") == FORMATO_SESION else None
        else:
            sesion = job.get("sesion")
        reanudar = bool(sesion)
        for _ in range(2):
            sesion = sesion or str(uuid.uuid4())
            self._avisar(job)({"tipo": "etapa", "texto": "Claude está trabajando"})
            r = self.puente.ejecutar(texto, carpeta, sesion, esquema, reanudar=reanudar, solo_lectura=solo_lectura,
                                     al_evento=self._avisar(job), cancelar=cancelar,
                                     registro=self.historial.ruta(job["id"], "claude.jsonl"))
            if r.error == "sesion" and reanudar:
                sesion, reanudar = None, False
                continue
            break
        if not r.ok:
            raise ErrorClaude(r.error, r.mensaje)
        job["sesion"] = sesion
        if sesion_archivo:
            guardar_json(sesion_archivo, {"id": sesion, "formato": FORMATO_SESION})
        return r.datos

    def _cambios(self, carpeta, manifiesto):
        """Compara editar/ con lo que se entregó. Los archivos que Claude haya borrado o creado fuera de la lista se ignoran."""
        cambios = []
        for m in manifiesto:
            nuevo = leer_texto(os.path.join(carpeta, "editar", m["nombre"]))
            if nuevo is None or _igual(m["nombre"], m["base"], nuevo):
                continue
            cambios.append((m, nuevo))
        if cambios:
            for m in manifiesto:
                if m.get("cambia_modo") and all(c[0] is not m for c in cambios):
                    cambios.append((dict(m, forzado=True), m["base"]))
        return cambios

    def _codigo_nuevo(self, cliente, carpeta, manifiesto):
        """Dibujos que Claude haya creado en editar/codigo/: se suman a la lista, siempre con aprobación."""
        conocidos = {m["nombre"] for m in manifiesto}
        d = os.path.join(carpeta, "editar", "codigo")
        for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            base, ext = os.path.splitext(n)
            if ext != ".py" or f"codigo/{n}" in conocidos or not capas.CODIGO.fullmatch(base):
                continue
            if os.path.getsize(os.path.join(d, n)) > 80_000:
                continue
            real = os.path.join(capas.carpeta_codigo(cliente), n)
            manifiesto.append({"nombre": f"codigo/{n}", "real": real, "sensible": True, "codigo": True, "base": None,
                               "existia": os.path.isfile(real), "huella": huella(real)})

    def _validar(self, cliente, reel, motor, cambios, modo, version):
        textos = {m["nombre"]: t for m, t in cambios}
        errores = motor.validar(cliente, reel, {n: t for n, t in textos.items()
                                                if n != "capas.json" and not n.startswith("codigo/")}, modo)
        nuevos = []
        for n, texto in textos.items():
            if n.startswith("codigo/"):
                try:
                    compile(texto, n, "exec")          # solo se revisa la sintaxis; no se ejecuta
                    nuevos.append(os.path.splitext(os.path.basename(n))[0])
                except (SyntaxError, ValueError) as e:
                    errores.append(f"{n}: error de sintaxis ({e})")
        if "capas.json" in textos:
            try:
                datos = json.loads(textos["capas.json"])
            except ValueError as e:
                return errores + [f"capas.json: JSON no válido ({e})"]
            errores += capas.validar(cliente, motor, reel, datos, self._duracion_base(motor, reel, version), nuevos)
        return errores

    def _duracion_base(self, motor, reel, version):
        """Duración sobre la que se miden las capas."""
        base = videos.registro_versiones(reel).get(version, {}).get("base") or version
        if base and os.path.isfile(os.path.join(reel, base)):
            return self.alm.medios.probe(os.path.join(reel, base))["dur"]
        return max([d for d in motor.duraciones(reel).values() if d] or [36000])

    def _proponer(self, job, cambios):
        job["propuesta"] = []
        for i, (m, nuevo) in enumerate(cambios):
            archivo = f"{job['etapa']:02d}_{i:02d}_{os.path.basename(m['nombre'])}"
            guardar_texto(self.historial.ruta(job["id"], "propuesta", archivo), nuevo)
            antes = leer_texto(m["real"], "") if m["existia"] else ""
            diff = "\n".join(difflib.unified_diff(antes.splitlines(), nuevo.splitlines(), "antes", "después", lineterm="", n=3))
            job["propuesta"].append({"nombre": m["nombre"], "real": m["real"], "sensible": m["sensible"], "codigo": m["codigo"],
                                     "forzado": bool(m.get("forzado")),
                                     "antes": m["huella"] if "huella" in m else huella(m["real"]), "archivo": archivo,
                                     "diff": diff[:60000]})

    def etapa_claude(self, job, cancelar):
        cliente, reel = self.alm.video(job["video"])
        motor = self.alm.motor(cliente)
        motor.preparar_reel(cliente, reel)
        primera = job["tipo"] == "primera_edicion"
        if primera:
            ruta = os.path.join(reel, "trabajo", "app", "receta.json")
            receta = motor.receta(cliente, reel)
            if receta.get("modo") != job["modo"]:
                self._respaldar(job, [ruta])
                job["aplicado"] = True
                guardar_json(ruta, dict(receta, modo=job["modo"]))
        carpeta = self._staging(job["video"])
        manifiesto, modo, version, bloques = preparacion.video(self.alm, job, cliente, reel, carpeta)
        job["version"] = version
        valores = {"titulo": job["video_titulo"], "cliente": cliente["nombre"], "modo": modo, "fecha": hoy(),
                   "pedido": job["pedido"] or "(sin texto: aplica las notas)", "notas": bloques or "(no hay notas seleccionadas)"}
        if primera:
            segunda = "claude" in job["etapas"][:job["etapa"]]
            valores.update(modo=job["modo"], tarea=TAREA_AJUSTE if job["modo"] == "ajuste" else TAREA_PLAN if segunda else TAREA_CORTES,
                           pedido=job["pedido"] or "(nada en particular: sigue la skill y la guía del cliente)")
        texto = prompts.pedido("primera" if primera else "ajuste", **valores)
        if job["respuestas"]:
            texto += "\n\n## Respuesta del usuario a tus preguntas\n\n" + job["respuestas"][-1]
        # una conversación por video y estilo: así no se mezclan las instrucciones de estilos distintos
        estilo = job.get("skill")
        sesion = self._staging(f"{job['video']}.{estilo}.sesion.json" if estilo else f"{job['video']}.sesion.json")
        datos = self._claude(job, carpeta, texto, prompts.AJUSTE, cancelar, sesion_archivo=sesion)

        for intento in (1, 2):
            self._codigo_nuevo(cliente, carpeta, manifiesto)
            cambios = self._cambios(carpeta, manifiesto)
            errores = self._validar(cliente, reel, motor, cambios, modo, version)
            if not errores:
                break
            if intento == 2:
                raise ErrorUsuario("Los cambios de Claude no pasan la validación:\n" + "\n".join(errores[:12]))
            self.historial.evento(job["id"], {"tipo": "aviso", "texto": "Los cambios tienen errores; se le pide a Claude que los corrija"})
            datos = self._claude(job, carpeta, "La validación rechazó tus cambios. Corrígelos en editar/ y responde de nuevo con el "
                                 "formato pedido (resumen completo).\n- " + "\n- ".join(errores[:20]), prompts.AJUSTE, cancelar,
                                 sesion_archivo=sesion)
        job["resultado"] = datos
        self.historial.evento(job["id"], {"tipo": "claude", "texto": datos.get("resumen", "")})
        self._proponer(job, cambios)
        if not cambios and datos.get("preguntas"):
            job["estado"] = "pregunta"
            return "pausa"
        if any(c["sensible"] for c in job["propuesta"]):
            job["estado"] = "aprobacion"
            job["etapa"] += 1
            self.historial.evento(job["id"], {"tipo": "aviso", "texto": "Hay cambios en el estilo del cliente o en código: revísalos y aprueba"})
            return "pausa"

    def etapa_aplicar(self, job, cancelar):
        if not job["propuesta"]:
            return
        cliente, reel = self.alm.video(job["video"])
        for c in job["propuesta"]:
            if huella(c["real"]) != c["antes"]:
                raise ErrorUsuario(f"«{c['nombre']}» cambió mientras Claude trabajaba. No se aplicó nada; haz el pedido de nuevo.")
            confinar(cliente["ruta"], c["real"])           # lanza un error si se sale del cliente
        motor = self.alm.motor(cliente)
        self._comprobar_dibujos(job, cliente)
        videos.fijar_contextos_actuales(self.alm, cliente, reel)
        self._respaldar(job, [c["real"] for c in job["propuesta"]] + motor.archivos_de_estado(reel))
        job["aplicado"] = True
        for c in job["propuesta"]:
            guardar_texto(c["real"], leer_texto(self.historial.ruta(job["id"], "propuesta", c["archivo"])))
            if c["nombre"].startswith("codigo/"):
                capas.aprobar_codigo(cliente, c["real"])          # solo llega aquí si el usuario lo aprobó
            if c["nombre"] == "ajuste-efectos.json":
                ruta = os.path.join(reel, "trabajo", "app", "receta.json")
                r = motor.receta(cliente, reel)
                r["ajuste"]["efectos"] = "archivo"
                guardar_json(ruta, r)
        reales = [c["nombre"] for c in job["propuesta"] if not c.get("forzado") and c["nombre"] != REGLAS_NOMBRE]
        if reales:
            job["cambio_video"] = True
        if any(n != "capas.json" and not n.startswith("codigo/") for n in reales):
            job["cambio_montaje"] = True          # hay que volver a montar: no basta con poner capas encima
        job["aplicados"] = job.get("aplicados", []) + [c["nombre"] for c in job["propuesta"]]
        self.historial.evento(job["id"], {"tipo": "info", "texto": "Cambios aplicados: " + ", ".join(c["nombre"] for c in job["propuesta"])})
        job["propuesta"] = []

    def _comprobar_dibujos(self, job, cliente):
        """Si el usuario rechazó un dibujo que las capas necesitan, no se aplica nada a medias."""
        propuesta = {c["nombre"]: c for c in job["propuesta"]}
        if "capas.json" not in propuesta:
            return
        datos = json.loads(leer_texto(self.historial.ruta(job["id"], "propuesta", propuesta["capas.json"]["archivo"])))
        disponibles = set(capas.codigos_aprobados(cliente)) | {
            os.path.splitext(os.path.basename(n))[0] for n in propuesta if n.startswith("codigo/")}
        faltan = {c.get("codigo") for c in capas.normal(datos)["capas"] if c.get("tipo") == "propia"} - disponibles
        if faltan:
            raise ErrorUsuario("Las capas necesitan un dibujo que no aprobaste: " + ", ".join(sorted(faltan)))

    def _paso_capas(self, job, cliente, reel, motor, base, salida, datos, modo):
        portada = modo == "completo" and ((motor.receta(cliente, reel).get("completo") or {}).get("portada") or {}).get("usar")
        if any(c.get("ancla") for c in capas.normal(datos)["capas"]):
            self._avisar(job)({"tipo": "etapa", "texto": "Detectando a la persona"})
        esp = editor.especificacion(self.alm, cliente, reel, datos, os.path.join(reel, base), os.path.join(reel, salida),
                                    self.historial.ruta(job["id"], "capas_tmp"), omitir_primero=bool(portada))
        ruta = self.historial.ruta(job["id"], "capas_especificacion.json")
        guardar_json(ruta, esp)
        return self._pasos_dibujo("Poner textos, imágenes y efectos encima", esp, motor, ruta, reel)

    def _pasos_dibujo(self, titulo, esp, motor, ruta, reel):
        pasos_ = []
        if esp.get("preparar"):
            orden = esp["preparar"]
            pasos_.append(Paso("Recortar a la persona", lambda: orden, cwd=reel))
        return pasos_ + [Paso(titulo, lambda: [motor.python, DIBUJAR_CAPAS, ruta], cwd=reel)]

    # ---------- editor manual y vista previa
    def etapa_capas(self, job, cancelar):
        cliente, reel = self.alm.video(job["video"])
        motor = self.alm.motor(cliente)
        motor.preparar_reel(cliente, reel)
        videos.fijar_contextos_actuales(self.alm, cliente, reel)
        self._respaldar(job, [capas.ruta(reel)] + motor.archivos_de_estado(reel))
        job.update(aplicado=True, cambio_video=True)
        guardar_json(capas.ruta(reel), job["capas_nuevas"])

    def etapa_previa(self, job, cancelar):
        """Montaje en baja calidad de las capas, para verlo antes de gastar tiempo en la versión final."""
        if not job.get("cambio_video"):
            return
        cliente, reel = self.alm.video(job["video"])
        motor = self.alm.motor(cliente)
        if job.get("cambio_montaje") or job.get("version") not in motor.versiones(cliente, reel):
            self.historial.evento(job["id"], {"tipo": "aviso", "texto": "Este cambio obliga a volver a montar el video, así que no hay "
                                              "vista previa rápida: se monta directamente"})
            return
        _, origen = editor.base_de(self.alm, cliente, reel, job["version"])
        self._avisar(job)({"tipo": "etapa", "texto": "Preparando la vista previa rápida"})
        ligero = self.alm.medios.proxy(origen)
        salida = self.ruta_previa(job["id"])
        datos = capas.leer(reel)
        if capas.hay(datos):
            esp = editor.especificacion(self.alm, cliente, reel, datos, ligero, salida,
                                        self.historial.ruta(job["id"], "previa_tmp"), persona_de=origen, rapido=True)
            ruta = self.historial.ruta(job["id"], "previa_especificacion.json")
            guardar_json(ruta, esp)
            lista = self._pasos_dibujo("Vista previa rápida", esp, motor, ruta, reel)
            pasos.correr(lista, self.alm.h, self.historial.ruta(job["id"], "montaje.log"), self._avisar(job), cancelar)
        else:
            copiar(ligero, salida)
        job.update(estado="aprobacion", esperando="previa", progreso=None)
        job["etapa"] += 1
        self.historial.evento(job["id"], {"tipo": "aviso", "texto": "Vista previa lista: revísala y decide si montar la versión final"})
        return "pausa"

    def ruta_previa(self, jid):
        return self.historial.ruta(jid, "previa.mp4")

    # ---------- montaje
    # ---------- muestras de estilo: se prueban sin tocar el video
    def etapa_muestra_claude(self, job, cancelar):
        cliente, reel = self.alm.video(job["video"])
        motor = self.alm.motor(cliente)
        carpeta = self._staging(f"muestra_{job['id']}")
        manifiesto, modo, version, _ = preparacion.video(self.alm, job, cliente, reel, carpeta, solo={"capas.json"})
        texto = prompts.pedido("muestra", estilo=job["skill_nombre"], titulo=job["video_titulo"], cliente=cliente["nombre"],
                               pedido=job["pedido"] or "(nada en particular)")
        datos = self._claude(job, carpeta, texto, prompts.AJUSTE, cancelar)
        for intento in (1, 2):
            self._codigo_nuevo(cliente, carpeta, manifiesto)
            cambios = [(m, n) for m, n in self._cambios(carpeta, manifiesto) if m["nombre"] == "capas.json" or m["codigo"]]
            errores = self._validar(cliente, reel, motor, cambios, modo, version)
            if not errores:
                break
            if intento == 2:
                raise ErrorUsuario("Las capas de la muestra no pasan la validación:\n" + "\n".join(errores[:12]))
            self.historial.evento(job["id"], {"tipo": "aviso", "texto": "La muestra tiene errores; se le pide a Claude que los corrija"})
            datos = self._claude(job, carpeta, "La validación rechazó tus cambios. Corrígelos en editar/ y responde de nuevo con "
                                 "el formato pedido.\n- " + "\n- ".join(errores[:20]), prompts.AJUSTE, cancelar)
        if not any(m["nombre"] == "capas.json" for m, _ in cambios):
            raise ErrorUsuario("Claude no preparó ninguna capa para la muestra")
        job["resultado"] = datos
        self.historial.evento(job["id"], {"tipo": "claude", "texto": datos.get("resumen", "")})
        self._proponer(job, cambios)
        if any(c["codigo"] for c in job["propuesta"]):
            job["estado"] = "aprobacion"
            job["etapa"] += 1
            self.historial.evento(job["id"], {"tipo": "aviso", "texto": "La muestra usa dibujos a medida nuevos: revísalos y aprueba"})
            return "pausa"

    def etapa_muestra_montar(self, job, cancelar):
        """Guarda los dibujos aprobados y monta la vista previa. El video y sus capas no se tocan."""
        cliente, reel = self.alm.video(job["video"])
        motor = self.alm.motor(cliente)
        datos = None
        for c in job["propuesta"]:
            contenido = leer_texto(self.historial.ruta(job["id"], "propuesta", c["archivo"]))
            if c["nombre"] == "capas.json":
                datos = json.loads(contenido)
            elif c["codigo"]:
                if huella(c["real"]) != c["antes"]:
                    raise ErrorUsuario(f"«{c['nombre']}» cambió mientras Claude trabajaba. Pide la muestra de nuevo.")
                confinar(cliente["ruta"], c["real"])
                guardar_texto(c["real"], contenido)
                capas.aprobar_codigo(cliente, c["real"])            # solo llega aquí si el usuario lo aprobó
        if datos is None:
            raise ErrorUsuario("La muestra no tiene capas")
        _, origen = editor.base_de(self.alm, cliente, reel, job["version"])
        errores = capas.validar(cliente, motor, reel, datos, self.alm.medios.probe(origen)["dur"])
        if errores:
            raise ErrorUsuario("\n".join(errores[:12]))
        guardar_json(self.historial.ruta(job["id"], "muestra_capas.json"), datos)
        self._avisar(job)({"tipo": "etapa", "texto": "Preparando la vista previa"})
        ligero = self.alm.medios.proxy(origen)
        esp = editor.especificacion(self.alm, cliente, reel, datos, ligero, self.ruta_previa(job["id"]),
                                    self.historial.ruta(job["id"], "previa_tmp"), persona_de=origen, rapido=True)
        ruta = self.historial.ruta(job["id"], "previa_especificacion.json")
        guardar_json(ruta, esp)
        pasos.correr(self._pasos_dibujo("Montar la muestra", esp, motor, ruta, reel), self.alm.h,
                     self.historial.ruta(job["id"], "montaje.log"), self._avisar(job), cancelar)
        job.update(propuesta=[], capas_muestra=len(datos.get("capas", [])))
        self.historial.evento(job["id"], {"tipo": "listo", "texto": "Muestra lista. Si te gusta, pulsa «Usar este estilo»."})

    def usar_muestra(self, jid):
        """Monta la versión final con las capas de una muestra (sin volver a llamar a Claude)."""
        job = self.historial.leer(jid)
        datos = leer_json(self.historial.ruta(jid, "muestra_capas.json"))
        if job.get("tipo") != "muestra" or job["estado"] != "listo" or datos is None:
            raise ErrorUsuario("Esa muestra no está lista", 409)
        return self.crear({"tipo": "capas", "video": job["video"], "version": job["version"], "capas": datos,
                           "titulo": f"Montar con el estilo «{job.get('skill_nombre')}»"})

    def etapa_transcribir(self, job, cancelar):
        cliente, reel = self.alm.video(job["video"])
        motor = self.alm.motor(cliente)
        motor.preparar_reel(cliente, reel)
        pasos.correr(motor.pasos_transcribir(cliente, reel), self.alm.h, self.historial.ruta(job["id"], "montaje.log"),
                     self._avisar(job), cancelar)

    def etapa_cortar(self, job, cancelar):
        cliente, reel = self.alm.video(job["video"])
        motor = self.alm.motor(cliente)
        self._respaldar(job, motor.archivos_de_estado(reel))
        job["aplicado"] = True
        lista = [p for p in motor.pasos(cliente, reel, "FINAL - pendiente.mp4") if p.clave in ("cortar", "subtitulos")]
        pasos.correr(lista, self.alm.h, self.historial.ruta(job["id"], "montaje.log"), self._avisar(job), cancelar)

    def etapa_montar(self, job, cancelar):
        if job["tipo"] == "ajuste" and not job.get("cambio_video"):
            self.historial.evento(job["id"], {"tipo": "info", "texto": "No hay cambios en el video, así que no se monta una versión nueva"})
            if job.get("aplicados"):
                self._marcar_notas(job)
            return
        cliente, reel = self.alm.video(job["video"])
        motor = self.alm.motor(cliente)
        motor.preparar_reel(cliente, reel)
        if not job.get("salida") or os.path.exists(os.path.join(reel, job["salida"])):
            job["salida"] = videos.nombre_nueva_version(motor, cliente, reel)
        videos.fijar_contextos_actuales(self.alm, cliente, reel)
        self._respaldar(job, motor.archivos_de_estado(reel))
        job["aplicado"] = True
        salida = job["salida"]
        final = os.path.join(reel, salida)
        datos = capas.leer(reel)
        # Si solo cambiaron las capas, se ponen sobre la versión revisada: no se vuelve a montar ni cambia nada más.
        solo_capas = (job["tipo"] in ("ajuste", "capas") and not job.get("cambio_montaje")
                      and job.get("version") in motor.versiones(cliente, reel))
        registro = self.historial.ruta(job["id"], "montaje.log")
        try:
            if solo_capas:
                anterior = videos.registro_versiones(reel).get(job["version"], {})
                base = anterior.get("base") or job["version"]
                if not os.path.isfile(os.path.join(reel, base)):
                    raise pasos.ErrorPaso(f"Falta el video base «{base}». Vuelve a montar desde la pestaña Montaje.")
                modo = anterior.get("modo")
                if not modo and base in motor.finales(reel):
                    modo = motor.modo_por_duracion(reel, self.alm.medios.probe(os.path.join(reel, base))["dur"])
                modo = modo or motor.receta(cliente, reel).get("modo")
                if not capas.hay(datos):
                    copiar(os.path.join(reel, base), final)          # se quitaron todas las capas
            else:
                modo = motor.receta(cliente, reel).get("modo")
                base = f"trabajo/app/bases/{salida}" if capas.hay(datos) else salida
                os.makedirs(os.path.dirname(os.path.join(reel, base)), exist_ok=True)
                pasos.correr(motor.pasos(cliente, reel, base), self.alm.h, registro, self._avisar(job), cancelar)
                if not os.path.isfile(os.path.join(reel, base)):
                    raise pasos.ErrorPaso(f"El montaje terminó sin crear «{base}»")
            if capas.hay(datos):
                lista = self._paso_capas(job, cliente, reel, motor, base, salida, datos, modo)
                pasos.correr(lista, self.alm.h, registro, self._avisar(job), cancelar)
        except (pasos.ErrorPaso, pasos.Cancelado):
            if os.path.isfile(final):             # a medio hacer: no se ofrece como versión
                videos.descartar_version(reel, salida)
            raise
        if not os.path.isfile(final):
            raise pasos.ErrorPaso(f"El montaje terminó sin crear «{salida}»")
        self.alm.medios.probe(final)
        videos.registrar_version(reel, salida, modo, job["id"], base=base if base != salida else None, con_capas=datos)
        if solo_capas:
            videos.copiar_contexto(reel, job["version"], salida)
        videos.fijar_contexto(motor, cliente, reel, salida, modo)          # no pisa el que ya se haya copiado
        self._marcar_notas(job)
        self.historial.evento(job["id"], {"tipo": "listo", "texto": f"Nueva versión: {salida}"})

    def _marcar_notas(self, job):
        _, reel = self.alm.video(job["video"])
        aplicadas = {n.get("id") for n in (job.get("resultado") or {}).get("notas", []) if n.get("estado") == "aplicada"}
        for nid in job.get("notas_ids") or []:
            if nid in aplicadas:
                notas.cambiar(reel, nid, {"estado": "hecha"})
                job["notas_hechas"].append(nid)

    # ---------- referencias y skill
    def etapa_preparar(self, job, cancelar):
        cliente = self.alm.cliente(job["cliente"])
        ficha = referencias.leer(cliente, job["referencia"])
        motor = self.alm.motor(cliente)
        info = ingesta.preparar(self.alm.medios, self.alm.h, motor.python, ficha, referencias.carpeta(cliente, ficha["id"]),
                                avisar=lambda t: self._avisar(job)({"tipo": "etapa", "texto": t}),
                                cancelado=cancelar.is_set)
        ficha = referencias.leer(cliente, ficha["id"])
        ficha.update(estado="lista", info=info, error=None)
        referencias.guardar(cliente, ficha)

    def _referencia_fallida(self, job):
        try:
            cliente = self.alm.cliente(job["cliente"])
            ficha = referencias.leer(cliente, job["referencia"])
            ficha.update(estado="error", error=(job.get("error") or {}).get("mensaje") or "Cancelado")
            referencias.guardar(cliente, ficha)
        except ErrorUsuario:
            pass

    def etapa_analizar(self, job, cancelar):
        cliente = self.alm.cliente(job["cliente"])
        carpeta = self._staging(f"analisis_{cliente['id']}")
        self.historial.evento(job["id"], {"tipo": "etapa", "texto": "Preparando el material de las referencias"})
        preparacion.analisis(self.alm, cliente, job["referencias"], carpeta, job.get("skill"))
        texto = prompts.pedido("analisis", cliente=cliente["nombre"], pedido=job["pedido"] or "(nada en particular)")
        job["sesion"] = None
        datos = self._claude(job, carpeta, texto, prompts.ANALISIS, cancelar, solo_lectura=True)
        validas = set(job["referencias"])
        datos["referencias"] = [r for r in datos.get("referencias", []) if r.get("id") in validas]
        if not str(datos.get("skill_md", "")).strip():
            raise ErrorUsuario("Claude no devolvió el texto de la skill")
        habilidades.guardar_borrador(cliente, datos, job.get("skill"), self.alm)
        job["resultado"] = {"resumen": datos.get("resumen"), "cambios_estilo": datos.get("cambios_estilo", []),
                            "efectos": len(datos.get("efectos", []))}
        self.historial.evento(job["id"], {"tipo": "listo", "texto": "Borrador de la skill listo para revisar"})

    # ---------- efectos
    def etapa_claude_efecto(self, job, cancelar):
        cliente = self.alm.cliente(job["cliente"])
        carpeta = self._staging(f"efecto_{job['id']}")
        if job["respuestas"]:
            destino = os.path.join(carpeta, "editar", "efectos")
            os.makedirs(destino, exist_ok=True)
        else:
            destino = preparacion.efecto(self.alm, cliente, job["efecto"], carpeta, job.get("skill"))
        texto = prompts.pedido("efecto", cliente=cliente["nombre"], motor=cliente["motor"], formato=FORMATO_EFECTO[cliente["motor"]],
                               pedido=job["pedido"] or "(implementa el efecto descrito)")
        if job["respuestas"]:
            texto = "## Respuesta del usuario a tus preguntas\n\n" + job["respuestas"][-1]
        datos = self._claude(job, carpeta, texto, prompts.EFECTO, cancelar)
        job["resultado"] = datos
        self.historial.evento(job["id"], {"tipo": "claude", "texto": datos.get("resumen", "")})
        extension = ".py" if cliente["motor"] == "descargandolo" else ".html"
        base = (os.path.join(self.alm.motor(cliente).ruta(cliente, "estilo"), "efectos") if cliente["motor"] == "descargandolo"
                else os.path.join(cliente["ruta"], "_editor", "efectos"))
        nuevos = []
        for n in sorted(os.listdir(destino)):
            p = os.path.join(destino, n)
            if os.path.isfile(p) and re.fullmatch(r"[a-z][a-z0-9_]{1,40}" + re.escape(extension), n) and os.path.getsize(p) < 80_000:
                real = os.path.join(base, n)
                nuevos.append(({"nombre": f"efectos/{n}", "real": real, "sensible": True, "codigo": True,
                                "existia": os.path.isfile(real)}, leer_texto(p)))
        self._proponer(job, nuevos)
        if nuevos:
            job["estado"] = "aprobacion"
            job["etapa"] += 1
            self.historial.evento(job["id"], {"tipo": "aviso", "texto": "Revisa el código antes de aprobarlo: se ejecutará en tu equipo"})
            return "pausa"
        if datos.get("preguntas"):
            job["estado"] = "pregunta"
            return "pausa"
        if datos.get("soporte") == "nuevo_codigo":
            raise ErrorUsuario("Claude dijo que hacía falta código, pero no creó un archivo con un nombre válido")

    def etapa_aplicar_efecto(self, job, cancelar):
        if not job["propuesta"]:
            return
        cliente = self.alm.cliente(job["cliente"])
        motor = self.alm.motor(cliente)
        indice = os.path.join(cliente["ruta"], "_editor", "efectos.json")
        lista = leer_json(indice, []) or []
        for c in job["propuesta"]:
            real = confinar(cliente["ruta"], c["real"])
            if huella(real) != c["antes"]:
                raise ErrorUsuario(f"«{c['nombre']}» cambió mientras esperaba tu aprobación. Vuelve a pedir el efecto.")
            anterior = leer_texto(real)
            guardar_texto(real, leer_texto(self.historial.ruta(job["id"], "propuesta", c["archivo"])))
            nombre = os.path.splitext(os.path.basename(real))[0]
            tipos = []
            if cliente["motor"] == "descargandolo":
                r = correr([motor.python, os.path.join(PLUGINS, "probar_efecto.py"), motor.exigir_skill(), real], text=True,
                           encoding="utf-8", errors="replace", env=self.alm.h.env(), timeout=120)
                if r.returncode != 0:
                    if anterior is None:
                        os.remove(real)
                    else:
                        guardar_texto(real, anterior)
                    raise ErrorUsuario("El efecto no carga, no se guardó:\n" + (r.stderr or r.stdout)[-1500:])
                tipos = json.loads(r.stdout.strip().splitlines()[-1])
            rel = os.path.relpath(real, cliente["ruta"]).replace("\\", "/")
            lista = [e for e in lista if e.get("archivo") != rel]
            lista.append({"nombre": job["efecto"]["nombre"], "archivo": rel, "sha": huella(real), "tipos": tipos or [nombre],
                          "como_usarlo": (job.get("resultado") or {}).get("como_usarlo", ""), "aprobado": ahora()})
        guardar_json(indice, lista)
        job["propuesta"] = []
        self.historial.evento(job["id"], {"tipo": "listo", "texto": "Efecto aprobado y disponible para los siguientes ajustes"})


def _etapas(primeras, con_previa):
    return [*primeras, *(["previa"] if con_previa else []), "montar"]


class ErrorClaude(Exception):
    def __init__(self, tipo, mensaje):
        super().__init__(mensaje)
        self.tipo = tipo


def _igual(nombre, a, b):
    if a is None:
        return not b.strip()
    if nombre.endswith(".json"):
        try:
            return json.loads(a) == json.loads(b)
        except ValueError:
            return a == b
    return a.replace("\r\n", "\n").rstrip() == b.replace("\r\n", "\n").rstrip()

