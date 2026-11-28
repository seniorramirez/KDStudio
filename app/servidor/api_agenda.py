"""Rutas del calendario de publicaciones y del seguimiento comercial. Nada de esto publica ni envía mensajes."""
from ..dominio import calendario, comercial, ideas
from .api import ruta


def _calendario(cli):
    """Lo de un cliente, con las ideas con fecha que aún no tienen carrusel."""
    marca = {"cliente": cli["id"], "cliente_nombre": cli["nombre"]}
    return {"publicaciones": [{**x, **marca} for x in calendario.listar(cli)],
            "ideas": [{**{k: i.get(k) for k in ("id", "titulo", "fecha", "hora")}, **marca}
                      for i in ideas.leer(cli) if i["estado"] == "nueva" and i.get("fecha")],
            "sin_fecha": [{**x, **marca} for x in calendario.sin_fecha(cli)]}


@ruta("GET", "/api/calendario")
def todos(app, p):
    out = {"publicaciones": [], "ideas": [], "sin_fecha": []}
    for cli in app.alm.clientes():
        if cli["disponible"]:
            for k, v in _calendario(cli).items():
                out[k] += v
    out["publicaciones"].sort(key=lambda x: (x["fecha"], x["hora"] or "99:99"))
    return out


@ruta("GET", "/api/clientes/{c}/calendario")
def uno(app, p, c):
    return _calendario(app.alm.cliente(c))


@ruta("GET", "/api/clientes/{c}/calendario/sugerencia")
def sugerencia(app, p, c):
    return calendario.sugerencia(app.alm.cliente(c), p.q.get("carrusel", ""))


@ruta("POST", "/api/clientes/{c}/calendario")
def anotar(app, p, c):
    cli = app.alm.cliente(c)
    calendario.anotar(cli, p.json())
    return _calendario(cli)


@ruta("PATCH", "/api/clientes/{c}/calendario/{pub}")
def cambiar(app, p, c, pub):
    cli = app.alm.cliente(c)
    calendario.cambiar(cli, pub, p.json())
    return _calendario(cli)


# ---------------------------------------------------------------- seguimiento comercial
def _comercial(cli, d=None):
    return {**(d or comercial.leer(cli)), "estados": [{"id": i, "nombre": n} for i, n in comercial.ESTADOS],
            "resumen": comercial.resumen(cli)}


@ruta("GET", "/api/clientes/{c}/comercial")
def ver_comercial(app, p, c):
    return _comercial(app.alm.cliente(c))


@ruta("PUT", "/api/clientes/{c}/comercial")
def cambiar_comercial(app, p, c):
    cli = app.alm.cliente(c)
    return _comercial(cli, comercial.cambiar(cli, p.json()))


@ruta("POST", "/api/clientes/{c}/comercial/contactado")
def contactado(app, p, c):
    cli = app.alm.cliente(c)
    return _comercial(cli, comercial.contactado(cli, p.json().get("resultado")))


@ruta("POST", "/api/clientes/{c}/comercial/notas")
def nota(app, p, c):
    cli = app.alm.cliente(c)
    return _comercial(cli, comercial.nota(cli, p.json().get("texto")))


@ruta("POST", "/api/clientes/{c}/comercial/tareas")
def tarea(app, p, c):
    cli = app.alm.cliente(c)
    d = p.json()
    return _comercial(cli, comercial.agregar_tarea(cli, d.get("texto"), d.get("fecha")))


@ruta("PATCH", "/api/clientes/{c}/comercial/tareas/{t}")
def cambiar_tarea(app, p, c, t):
    cli = app.alm.cliente(c)
    return _comercial(cli, comercial.cambiar_tarea(cli, t, p.json()))
