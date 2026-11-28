"""Los pedidos a Claude sobre propuestas e informes.

Claude solo lee la carpeta temporal y devuelve textos; la aplicación calcula las cifras, señala las que no salgan del
material y es la única que escribe en el cliente. Claude nunca aprueba ni envía.
"""
import shutil

from .. import prompts
from ..dominio import documentos, metricas, propuestas
from ..util import ErrorUsuario
from . import preparacion_carrusel

TIPOS = ("propuesta", "informe")
SEMANAS = 8


class TareasCrecimiento:
    """Se mezcla en «Tareas», junto a «TareasCarrusel» (de donde sale «_pedir»)."""

    def preparar_crecimiento(self, cliente, d, pedido):
        tipo = d.get("tipo")
        did = str(d.get("documento") or "") or None
        extra = {}
        if tipo == "informe":
            mes = metricas.validar_mes(d.get("mes") or did)
            if not metricas.resumen(cliente, mes)["hay_datos"]:
                raise ErrorUsuario(f"Primero anota los resultados de {metricas.nombre_mes(mes)} (apartado «Resultados»)")
            did = mes if documentos.existe(cliente, "informe", mes) else None
            extra = {"mes": mes}
            titulo = f"Informe de {metricas.nombre_mes(mes)}"
            objetivo = f"documento:{cliente['id']}:{mes}"
        else:
            if did:
                if not pedido:
                    raise ErrorUsuario("Escribe qué quieres cambiar")
                titulo = "Cambios en la propuesta"
            else:
                try:
                    semanas = int(d.get("semanas") or SEMANAS)
                except (TypeError, ValueError):
                    raise ErrorUsuario("Número de semanas no válido")
                extra = {"semanas": max(propuestas.SEMANAS[0], min(propuestas.SEMANAS[1], semanas))}
                titulo = f"Propuesta de {extra['semanas']} semanas"
            objetivo = f"documento:{cliente['id']}:{did or 'propuesta-nueva'}"
        rev = documentos.leer(cliente, tipo, did)["rev"] if did else 0
        return {"documento": did, "rev": rev, "objetivo": objetivo, "etapas": [f"{tipo}_claude"], "titulo": titulo, **extra}

    def etapa_propuesta_claude(self, job, cancelar):
        cliente = self.alm.cliente(job["cliente"])
        doc = documentos.leer(cliente, "propuesta", job["documento"]) if job["documento"] else None
        carpeta = self._staging(f"propuesta_{job['id']}")
        preparacion_carrusel.para_propuesta(self.alm, cliente, carpeta, doc)
        semanas = job.get("semanas") or max([x["semana"] or 0 for x in (doc or {}).get("contenido", {}).get("calendario", [])]
                                            + [0]) or SEMANAS
        return self._redactar(job, cancelar, cliente, "propuesta", doc, carpeta, prompts.PROPUESTA, semanas=semanas,
                              tarea="Cambiar la propuesta" if doc else "Propuesta de crecimiento")

    def etapa_informe_claude(self, job, cancelar):
        cliente = self.alm.cliente(job["cliente"])
        doc = documentos.leer(cliente, "informe", job["documento"]) if job["documento"] else None
        carpeta = self._staging(f"informe_{job['id']}")
        preparacion_carrusel.para_informe(self.alm, cliente, carpeta, job["mes"], doc)
        return self._redactar(job, cancelar, cliente, "informe", doc, carpeta, prompts.INFORME,
                              mes=metricas.nombre_mes(job["mes"]), tarea="Cambiar el informe" if doc else "Informe mensual")

    def _redactar(self, job, cancelar, cliente, tipo, doc, carpeta, esquema, **valores):
        """Pide el texto, lo revisa (una corrección si hay cifras sin origen) y lo guarda como borrador."""
        modulo = documentos.TIPOS[tipo]
        did = job["documento"] or job.get("mes")
        indicaciones = "\n".join(x for x in [(doc or {}).get("indicaciones"), job["pedido"], *job["respuestas"]] if x)[-20_000:]
        previo = doc["contenido"] if doc else documentos.nuevo(
            cliente, tipo, did, documentos.firma_anterior([c for c in self.alm.clientes() if c["disponible"]]))
        datos = self._pedir(job, tipo, carpeta, esquema, cancelar, cliente=cliente["nombre"], **valores)
        for intento in (1, 2):
            escrito = any(v for k, v in datos.items() if k not in ("resumen", "preguntas"))
            if not escrito and datos.get("preguntas"):
                job["resultado"] = {"resumen": datos.get("resumen"), "preguntas": datos["preguntas"]}
                job["estado"] = "pregunta"
                return "pausa"
            try:
                contenido = documentos.normal(tipo, modulo.desde_claude(cliente, datos, previo))
                sueltas = documentos.sin_origen(tipo, contenido, modulo.material(
                    cliente, {"id": did, "indicaciones": indicaciones}))
                fallos = [f"«{x['apartado']}»: la cifra «{x['cifra']}» no aparece en el material. Quítala o usa la que figure."
                          for x in sueltas]
                if not escrito:
                    contenido, fallos = None, ["La respuesta no trae ningún apartado escrito."]
            except ErrorUsuario as e:
                contenido, sueltas, fallos = None, [], [str(e)]
            if not fallos or intento == 2:
                break
            self.historial.evento(job["id"], {"tipo": "aviso", "texto": "Hay cosas por corregir; se le pide a Claude que lo "
                                              "revise"})
            datos = self._claude(job, carpeta, "La validación rechazó tu respuesta. Corrígela y responde de nuevo completa, con el "
                                 "formato pedido.\n- " + "\n- ".join(fallos[:20]), esquema, cancelar, solo_lectura=True)
        if contenido is None:
            raise ErrorUsuario("Claude no devolvió un documento válido:\n" + "\n".join(fallos[:8]))
        if doc:
            documentos.aplicar(cliente, tipo, doc["id"], contenido, indicaciones, job["rev"])
        else:
            job["documento"] = documentos.crear(cliente, tipo, did, contenido, indicaciones, redactado=True)["id"]
        job["resultado"] = {"resumen": datos.get("resumen"), "verificar": len(sueltas)}
        self._contar(job, datos.get("resumen"))
        final = "Borrador listo para revisar"
        if sueltas:
            final += f" · {len(sueltas)} cifra(s) por verificar"
        self.historial.evento(job["id"], {"tipo": "listo", "texto": final})
        shutil.rmtree(carpeta, ignore_errors=True)
