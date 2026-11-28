"""Pedir una imagen a Codex, revisarla y, si se acepta, guardarla. Una cada vez: se corrige antes de pedir más."""
import os
import shutil

from ..dominio import carruseles, clientes, estilo_carrusel, imagenes_ia, videos
from ..util import ErrorUsuario, confinar, copiar
from . import preparacion

TIPOS = ("imagen",)


class TareasImagen:
    """Se mezcla en «Tareas»."""

    def preparar_imagen(self, d, pedido):
        """(cliente, datos del trabajo). Aquí se rechaza lo que no se pueda pedir."""
        if not self.codex.orden():
            raise ErrorUsuario("No encuentro Codex en este equipo. Mira cómo ponerlo en «Ajustes».")
        extra = {}
        if d.get("destino") == "video":
            cliente, reel = self.alm.video(d.get("video"))
            donde, titulo = "video", videos.titulo_de(reel)[0]
            extra = {"video": d["video"], "video_titulo": titulo}
            objetivo = f"imagen:{d['video']}"
        else:
            cliente = self.alm.cliente(d.get("cliente"))
            _, ficha = carruseles.buscar(cliente, d.get("carrusel"))
            i = d.get("lamina")
            if not isinstance(i, int) or not 0 <= i < len(ficha["laminas"]):
                raise ErrorUsuario("Elige la lámina")
            lamina = ficha["laminas"][i]
            donde = lamina["plantilla"]
            if donde not in imagenes_ia.PROPORCIONES:
                raise ErrorUsuario("Solo la portada y las láminas de «punto» llevan imagen")
            extra = {"carrusel": ficha["id"], "lamina": i, "lamina_era": [lamina["plantilla"], lamina.get("titulo", "")]}
            titulo = f"{ficha['titulo']}, lámina {i + 1}"
            objetivo = f"imagen:{ficha['id']}"
        referencia = str(d.get("referencia") or "")
        if referencia and (referencia not in clientes.imagenes(self.alm, cliente) or referencia.lower().endswith(".svg")):
            raise ErrorUsuario("Como referencia solo sirven las imágenes del propio cliente")
        imagenes_ia.pedido(pedido, donde)          # valida la descripción antes de poner el trabajo en la cola
        return cliente, {"destino": "video" if donde == "video" else "carrusel", "donde": donde, "referencia": referencia,
                         "objetivo": objetivo, "etapas": ["imagen_codex", "imagen_guardar"],
                         "titulo": f"Imagen para «{titulo}»"[:120], **extra}

    def etapa_imagen_codex(self, job, cancelar):
        cliente = self.alm.cliente(job["cliente"])
        carpeta = self._staging(f"imagen_{job['id']}")
        preparacion.vaciar(carpeta)
        referencia = None
        if job["referencia"]:
            referencia = "referencia" + os.path.splitext(job["referencia"])[1].lower()
            copiar(confinar(cliente["ruta"], job["referencia"]), os.path.join(carpeta, referencia))
        texto = imagenes_ia.pedido(job["pedido"], job["donde"], estilo_carrusel.estilo_imagen(cliente), bool(referencia))
        self._avisar(job)({"tipo": "etapa", "texto": "Codex está generando la imagen (puede tardar unos minutos)"})
        r = self.codex.generar(texto, carpeta, referencia, al_evento=self._avisar(job), cancelar=cancelar,
                               registro=self.historial.ruta(job["id"], "codex.log"))
        if not r.ok:
            raise self.error_ia(r.error, r.mensaje)
        os.makedirs(self.historial.ruta(job["id"]), exist_ok=True)
        imagenes_ia.convertir(self.alm.medios, r.datos["imagen"], self.historial.ruta(job["id"], "imagen.png"))
        shutil.rmtree(carpeta, ignore_errors=True)
        job.update(estado="aprobacion", esperando="imagen", etapa=job["etapa"] + 1)
        self.historial.evento(job["id"], {"tipo": "aviso", "texto": "Revisa la imagen antes de usarla: manos, texto mal escrito, "
                                          "logos inventados o personas que parezcan reales"})
        return "pausa"

    def etapa_imagen_guardar(self, job, cancelar):
        cliente = self.alm.cliente(job["cliente"])
        motor = self.alm.motor(cliente)
        origen = self.historial.ruta(job["id"], "imagen.png")
        reel = self.alm.video(job["video"])[1] if job["destino"] == "video" else None
        archivo = imagenes_ia.guardar(cliente, motor, origen, job["pedido"], reel)
        job.pop("esperando", None)
        job["resultado"] = {"archivo": archivo}
        final = f"Imagen guardada: {archivo}"
        if job["destino"] == "carrusel":
            puesta = carruseles.poner_imagen(cliente, job["carrusel"], job["lamina"], job["lamina_era"], archivo)
            job["resultado"]["puesta"] = puesta
            final = "Imagen puesta en la lámina" if puesta else \
                "Imagen guardada en las del cliente: la lámina cambió, elígela a mano"
        else:
            final += ". Pídele a Claude que la ponga o añádela en «Editar capas»."
        self.historial.evento(job["id"], {"tipo": "listo", "texto": final})
