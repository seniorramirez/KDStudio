"""Rutas de resultados, propuestas e informes. Nada de esto envía ni publica."""
from ..dominio import carruseles, documentos, kit, metricas
from ..util import ErrorUsuario
from .api import ruta


# ---------------------------------------------------------------- resultados
def _metricas(cli, mes):
    def pares(lista):
        return [{"id": i, "nombre": n} for i, n in lista]

    datos = metricas.leer(cli, mes)
    return {"mes": mes, "datos": datos, "publicaciones": metricas.publicaciones(cli, mes, datos),
            "resumen": metricas.resumen(cli, mes), "con_datos": metricas.meses(cli), "actual": metricas.mes_de(),
            "campos": {"cuenta": pares(metricas.CUENTA), "publicacion": pares(metricas.PUBLICACION),
                       "tipos": pares(metricas.TIPOS)}}


@ruta("GET", "/api/clientes/{c}/metricas")
def ver_metricas(app, p, c):
    mes = p.q.get("mes") or metricas.anterior(metricas.mes_de())          # lo habitual: anotar el mes que acaba de cerrar
    return _metricas(app.alm.cliente(c), metricas.validar_mes(mes))


@ruta("PUT", "/api/clientes/{c}/metricas/{mes}")
def guardar_metricas(app, p, c, mes):
    cli = app.alm.cliente(c)
    metricas.guardar(cli, mes, p.json())
    return _metricas(cli, mes)


# ---------------------------------------------------------------- propuestas e informes
def _completo(app, cli, tipo, doc):
    modulo = documentos.TIPOS[tipo]
    campos = [{**c, "columnas": [{**x, "opciones": [{"id": i, "nombre": n} for i, n in x.get("opciones", [])]}
                                 for x in c.get("columnas", [])]} for c in modulo.CAMPOS]
    out = {"id": doc["id"], "tipo": tipo, "contenido": doc["contenido"], "rev": doc["rev"], "creado": doc["creado"],
           "actualizado": doc["actualizado"], "estado": documentos.estado(doc), "enviada": doc.get("enviada"),
           "puede_volver": bool(doc.get("anterior")), "versiones": doc["versiones"], "campos": campos,
           "cifras": documentos.cifras(cli, doc), "revision": documentos.revisar(cli, tipo, doc),
           "cliente": {"id": cli["id"], "nombre": cli["nombre"]}, "marca": kit.leer(cli)[0],
           "tipos_publicacion": dict(metricas.TIPOS)}
    if tipo == "propuesta":
        out["muestras"] = documentos.muestras(cli, doc["contenido"])
        out["carruseles"] = [{"id": k["id"], "titulo": k["titulo"]} for k in carruseles.listar(cli) if k["portada"]]
    return out


@ruta("GET", "/api/clientes/{c}/documentos/{tipo}")
def lista(app, p, c, tipo):
    cli = app.alm.cliente(c)
    return {"documentos": documentos.listar(cli, tipo)}


@ruta("POST", "/api/clientes/{c}/documentos/{tipo}")
def crear(app, p, c, tipo):
    cli = app.alm.cliente(c)
    otros = [x for x in app.alm.clientes() if x["disponible"]]
    mes = p.json().get("mes")
    if tipo == "informe":
        app.tareas._libre(f"documento:{c}:{mes}")          # Claude puede estar redactándolo
    doc = documentos.crear(cli, tipo, mes, de_parte=documentos.firma_anterior(otros))
    return {"id": doc["id"]}


@ruta("GET", "/api/clientes/{c}/documentos/{tipo}/{d}")
def ver(app, p, c, tipo, d):
    cli = app.alm.cliente(c)
    return _completo(app, cli, tipo, documentos.leer(cli, tipo, d))


@ruta("PUT", "/api/clientes/{c}/documentos/{tipo}/{d}")
def guardar(app, p, c, tipo, d):
    cli = app.alm.cliente(c)
    return _completo(app, cli, tipo, documentos.guardar(cli, tipo, d, p.json()))


@ruta("POST", "/api/clientes/{c}/documentos/{tipo}/{d}/{accion}")
def accion(app, p, c, tipo, d, accion):
    cli = app.alm.cliente(c)
    datos = p.json()
    if accion == "aprobar":
        doc = documentos.aprobar(cli, tipo, d, datos.get("revisado"), datos.get("confirmadas"), datos.get("rev"))
    elif accion == "volver":
        app.tareas._libre(f"documento:{c}:{d}")
        doc = documentos.volver(cli, tipo, d)
    elif accion == "enviada":
        doc = documentos.marcar_enviada(cli, tipo, d)
    elif accion == "archivar":
        app.tareas._libre(f"documento:{c}:{d}")
        documentos.archivar(cli, tipo, d)
        return {"ok": True}
    else:
        raise ErrorUsuario("Acción desconocida", 404)
    return _completo(app, cli, tipo, doc)
