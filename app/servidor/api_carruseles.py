"""Rutas de los carruseles. El navegador manda identificadores y números, nunca rutas del disco."""
import os

from ..dominio import carruseles, clientes, entrega, kit
from ..util import ErrorUsuario, slug
from . import archivos
from .api import _int, ruta


def _completo(app, cli, ficha):
    revision = carruseles.revisar(app.alm, cli, carruseles.contenido(ficha))
    versiones = [{"n": v["n"], "creada": v["creada"], "laminas": len(v["archivos"]), "formato": v["contenido"]["formato"],
                  "publicacion": carruseles.texto_publicacion(v["contenido"])} for v in ficha["versiones"]]
    aprobada = ficha.get("aprobada")
    return {"id": ficha["id"], "titulo": ficha["titulo"], **carruseles.contenido(ficha), "versiones": versiones,
            "aprobada": {"version": aprobada["version"], "fecha": aprobada["fecha"]} if aprobada else None,
            **carruseles.estado(ficha), "revision": revision}


@ruta("GET", "/api/clientes/{c}/carruseles")
def lista(app, p, c):
    cli = app.alm.cliente(c)
    return {"carruseles": carruseles.listar(cli),
            "formatos": [{"id": k, "nombre": v["nombre"]} for k, v in carruseles.FORMATOS.items()]}


@ruta("POST", "/api/clientes/{c}/carruseles")
def crear(app, p, c):
    d = p.json()
    return {"id": carruseles.crear(app.alm.cliente(c), d.get("titulo"), d.get("formato") or "4x5")["id"]}


@ruta("GET", "/api/clientes/{c}/carruseles/{k}")
def ver(app, p, c, k):
    cli = app.alm.cliente(c)
    _, ficha = carruseles.buscar(cli, k)
    marca, guardada = kit.leer(cli)
    return {"carrusel": _completo(app, cli, ficha), "cliente": {"id": c, "nombre": cli["nombre"]},
            "plantillas": carruseles.PLANTILLAS,
            "formatos": [{"id": i, **f} for i, f in carruseles.FORMATOS.items()],
            "colores": marca["colores"], "kit_guardado": guardada, "imagenes": clientes.imagenes(app.alm, cli),
            "limites": {"descripcion": carruseles.DESCRIPCION, "etiquetas": carruseles.ETIQUETAS,
                        "minimo": carruseles.MINIMO, "maximo": carruseles.MAXIMO}}


@ruta("PUT", "/api/clientes/{c}/carruseles/{k}")
def guardar(app, p, c, k):
    cli = app.alm.cliente(c)
    return _completo(app, cli, carruseles.guardar(cli, k, p.json()))


@ruta("GET", "/api/clientes/{c}/carruseles/{k}/imagen")
def imagen(app, p, c, k):
    cli = app.alm.cliente(c)
    n, i = _int(p.q.get("v")), _int(p.q.get("i"))
    f = carruseles.imagen(cli, k, n, i)
    extra = None
    if p.q.get("descargar"):
        titulo = slug(carruseles.buscar(cli, k)[1]["titulo"])
        extra = {"Content-Disposition": f'attachment; filename="{titulo}-v{n}-{os.path.basename(f)}"'}
    archivos.enviar(p.h, f, "image/jpeg", cache=False, extra=extra)


@ruta("POST", "/api/clientes/{c}/carruseles/{k}/{accion}")
def accion(app, p, c, k, accion):
    cli = app.alm.cliente(c)
    d = p.json()
    if accion == "vista":
        return carruseles.vista(app.alm, cli, k, d)
    if accion == "generar":
        return _completo(app, cli, carruseles.generar(app.alm, cli, k))
    if accion == "aprobar":
        return _completo(app, cli, carruseles.aprobar(app.alm, cli, k, _int(d.get("version")), d.get("revisado")))
    if accion == "retirar":
        return _completo(app, cli, carruseles.retirar(cli, k))
    if accion == "abrir":
        entrega.abrir_carpeta(carruseles.imagen(cli, k, _int(d.get("version")), 1))
        return {"ok": True}
    if accion == "archivar":
        carruseles.archivar(cli, k)
        return {"ok": True}
    raise ErrorUsuario("Acción desconocida", 404)
