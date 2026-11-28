"""Rutas del cuestionario y del kit de marca de cada cliente."""
import os

from ..dominio import capas, clientes, kit, perfil
from ..util import ErrorUsuario
from . import archivos
from .api import ruta

TIPOS_FUENTE = {".ttf": "font/ttf", ".otf": "font/otf", ".ttc": "font/collection"}


def _perfil(app, cli):
    d = perfil.leer(cli)
    return {"cuestionario": perfil.CUESTIONARIO, **d, "avance": perfil.avance(d["respuestas"])}


def _kit(app, cli):
    datos, guardado = kit.leer(cli)
    return {"kit": datos, "guardado": guardado, "roles": [{"id": r, "nombre": n} for r, n in kit.ROLES],
            "contraste": kit.revisar(datos["colores"]), "sugeridos": kit.sugeridos(app.alm, cli),
            "fuentes": kit.fuentes_disponibles(app.alm, cli), "logos": clientes.logos(app.alm, cli)}


@ruta("GET", "/api/clientes/{c}/perfil")
def ver_perfil(app, p, c):
    return _perfil(app, app.alm.cliente(c))


@ruta("PUT", "/api/clientes/{c}/perfil")
def guardar_perfil(app, p, c):
    cli = app.alm.cliente(c)
    perfil.guardar(cli, p.json().get("respuestas"))
    return _perfil(app, cli)


@ruta("GET", "/api/clientes/{c}/kit")
def ver_kit(app, p, c):
    return _kit(app, app.alm.cliente(c))


@ruta("PUT", "/api/clientes/{c}/kit")
def guardar_kit(app, p, c):
    cli = app.alm.cliente(c)
    kit.guardar(app.alm, cli, p.json())
    return _kit(app, cli)


@ruta("GET", "/api/clientes/{c}/fuente")
def ver_fuente(app, p, c):
    """Una letra del cliente, de la skill o del sistema, por su nombre (nunca por ruta), para la vista previa."""
    cli = app.alm.cliente(c)
    f = capas.buscar_fuente(cli, app.alm.motor(cli), p.q.get("n", ""))
    if not f:
        raise ErrorUsuario("No existe", 404)
    archivos.enviar(p.h, f, TIPOS_FUENTE.get(os.path.splitext(f)[1].lower()))
