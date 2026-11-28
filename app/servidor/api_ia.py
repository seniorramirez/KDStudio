"""Rutas de Codex (imágenes) y del estilo de carrusel."""
from ..dominio import estilo_carrusel, kit, referencias
from ..util import ErrorUsuario
from . import archivos
from .api import ruta


@ruta("GET", "/api/codex")
def codex(app, p):
    return app.codex.comprobar()


@ruta("GET", "/api/trabajos/{j}/imagen")
def imagen_trabajo(app, p, j):
    app.historial.leer(j)
    archivos.enviar(p.h, app.historial.ruta(j, "imagen.png"), "image/png", cache=False)


def _estilo(app, cli, d=None):
    d = d or estilo_carrusel.leer(cli)
    marca = kit.leer(cli)[0]
    borrador = d["borrador"]
    if borrador:
        # el contraste se avisa con los colores como quedarían al aplicarlos
        colores = {**marca["colores"], **{k: v for k, v in borrador["estilo"]["colores"].items() if v}}
        borrador = {**borrador, "contrastes": kit.revisar(colores)}
    return {**d, "borrador": borrador, "marca": marca, "letras": kit.fuentes_disponibles(app.alm, cli),
            "roles": [{"id": i, "nombre": n} for i, n in kit.ROLES],
            "textos": estilo_carrusel.TEXTOS, "listas": estilo_carrusel.LISTAS,
            "referencias": [{k: r.get(k) for k in ("id", "nombre", "tipo", "estado", "medio", "error")}
                            for r in referencias.listar(cli) if r["tipo"] in ("imagen", "video")]}


@ruta("GET", "/api/clientes/{c}/estilo-carrusel")
def ver(app, p, c):
    return _estilo(app, app.alm.cliente(c))


@ruta("POST", "/api/clientes/{c}/estilo-carrusel/{accion}")
def accion(app, p, c, accion):
    cli = app.alm.cliente(c)
    d = p.json()
    app.tareas._libre(f"estilo-carrusel:{c}")
    if accion == "aprobar":
        r = estilo_carrusel.aprobar(app.alm, cli, d.get("estilo"), d.get("aplicar_kit") is True)
    elif accion == "descartar":
        estilo_carrusel.descartar(cli)
        r = None
    elif accion == "usar":
        n = d.get("version")
        if not isinstance(n, int):
            raise ErrorUsuario("Versión no válida")
        r = estilo_carrusel.usar(cli, n)
    else:
        raise ErrorUsuario("Acción desconocida", 404)
    return _estilo(app, cli, r)
