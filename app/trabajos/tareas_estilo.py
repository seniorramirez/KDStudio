"""Aprender el estilo de carrusel de un cliente a partir de capturas, reels y colores."""
import glob
import json
import os
import shutil
import subprocess

from .. import prompts
from ..dominio import estilo_carrusel, kit, perfil, referencias
from ..util import ErrorUsuario, correr, guardar_json, guardar_texto
from . import preparacion

TIPOS = ("estilo_carrusel",)
PALETA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "medios", "paleta.py")
MAXIMO = 20             # referencias por análisis
FOTOGRAMAS = 4          # por video, para medir colores


class TareasEstilo:
    """Se mezcla en «Tareas»."""

    def preparar_estilo(self, cliente, d):
        validas = {r["id"] for r in referencias.listar(cliente) if r["estado"] == "lista" and r["tipo"] in ("imagen", "video")}
        elegidas = [r for r in dict.fromkeys(d.get("referencias") or []) if r in validas]
        if not elegidas:
            raise ErrorUsuario("Elige al menos una captura o un reel ya preparado")
        if len(elegidas) > MAXIMO:
            raise ErrorUsuario(f"Como mucho {MAXIMO} capturas y reels por análisis")
        return {"referencias": elegidas, "colores": estilo_carrusel.colores_propios(d.get("colores")),
                "objetivo": f"estilo-carrusel:{cliente['id']}", "etapas": ["estilo_claude"],
                "titulo": f"Estilo de carrusel con {len(elegidas)} referencia(s)"}

    def _paleta(self, cliente, ids):
        imagenes = []
        for rid in ids:
            ev = os.path.join(referencias.carpeta(cliente, rid), "evidencia")
            una = os.path.join(ev, "imagen.jpg")
            fotos = sorted(glob.glob(os.path.join(glob.escape(ev), "fotogramas", "*.jpg")))
            if os.path.isfile(una):
                imagenes.append(una)
            elif fotos:
                paso = max(1, len(fotos) // FOTOGRAMAS)
                imagenes += fotos[::paso][:FOTOGRAMAS]
        if not imagenes:
            return []
        try:
            r = correr([self.alm.motor(cliente).python, PALETA, *imagenes], text=True, encoding="utf-8", errors="replace",
                       env=self.alm.h.env(), timeout=120)
            return json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else []
        except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
            return []

    def etapa_estilo_claude(self, job, cancelar):
        cliente = self.alm.cliente(job["cliente"])
        carpeta = self._staging(f"estilo_{job['id']}")
        preparacion.vaciar(carpeta)
        contexto = os.path.join(carpeta, "contexto")
        self.historial.evento(job["id"], {"tipo": "etapa", "texto": "Preparando las capturas y midiendo colores"})
        for rid in job["referencias"]:
            preparacion.material_referencia(self.alm, cliente, rid, os.path.join(contexto, "referencias", rid))
        paleta = self._paleta(cliente, job["referencias"])
        letras = [n for g in kit.fuentes_disponibles(self.alm, cliente).values() for n in g]
        guardar_json(os.path.join(contexto, "paleta.json"), paleta)
        guardar_json(os.path.join(contexto, "colores-del-cliente.json"), job["colores"])
        guardar_json(os.path.join(contexto, "letras.json"), letras)
        guardar_json(os.path.join(contexto, "kit-actual.json"), kit.leer(cliente)[0])
        guardar_texto(os.path.join(contexto, "perfil.md"), perfil.legible(perfil.leer(cliente)["respuestas"]))
        datos = self._pedir(job, "estilo", carpeta, prompts.ESTILO, cancelar, cliente=cliente["nombre"])
        permitidos = {x["color"] for x in paleta} | set(job["colores"])
        for intento in (1, 2):
            estilo = estilo_carrusel.normal(datos, letras)
            if not any(estilo[k] for k in (*estilo_carrusel.TEXTOS, *estilo_carrusel.LISTAS)) and datos.get("preguntas"):
                job["resultado"] = {"resumen": datos.get("resumen"), "preguntas": datos["preguntas"]}
                job["estado"] = "pregunta"
                return "pausa"
            inventados = [f"{k}: {v}" for k, v in estilo["colores"].items() if v not in permitidos]
            if not inventados or intento == 2:
                break
            datos = self._claude(job, carpeta, "La validación rechazó tu respuesta: estos colores no están en la paleta ni en "
                                 "los del cliente. Usa solo códigos de esas listas y responde de nuevo completa.\n- "
                                 + "\n- ".join(inventados), prompts.ESTILO, cancelar, solo_lectura=True)
        for k, v in estilo["colores"].items():          # un color que no salió de las listas no se propone
            if v not in permitidos:
                estilo["colores"][k] = ""
        estilo_carrusel.guardar_borrador(cliente, estilo, {"referencias": job["referencias"], "paleta": paleta,
                                         "colores_propios": job["colores"], "resumen": str(datos.get("resumen") or "")[:2000]})
        job["resultado"] = {"resumen": datos.get("resumen")}
        self._contar(job, datos.get("resumen"))
        self.historial.evento(job["id"], {"tipo": "listo", "texto": "Estilo propuesto: revísalo en «Carruseles»"})
        shutil.rmtree(carpeta, ignore_errors=True)
