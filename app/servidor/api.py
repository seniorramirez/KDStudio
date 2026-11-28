"""Rutas de la aplicación. El navegador manda identificadores y nombres, nunca rutas del disco
(salvo la carpeta que el usuario elige al escanear)."""
import os
import re
import shutil
from urllib.parse import quote

from ..dominio import (calendario, clientes, comercial, editor, entrega, habilidades, notas, persona, recorte, referencias,
                       videos)
from ..medios.ffmpeg import Medios
from ..util import ErrorUsuario, leer_texto
from . import archivos, seguridad

RUTAS = []


def ruta(metodo, patron):
    def deco(f):
        RUTAS.append((metodo, re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", patron) + "$"), f))
        return f

    return deco


def _int(v, defecto=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        if v in (None, ""):
            return defecto
        raise ErrorUsuario("Número no válido")


# ---------------------------------------------------------------- sistema
@ruta("GET", "/api/estado")
def estado(app, p):
    d = app.herr.diagnostico(app.config)
    d["deteccion"] = persona.disponible(app.config)
    d["recorte"] = recorte.disponible(app.config)
    return {"diagnostico": d, "config": app.config.publico()}


@ruta("GET", "/api/claude")
def claude(app, p):
    return app.puente.comprobar()


@ruta("PUT", "/api/config")
def configurar(app, p):
    app.config.cambiar(p.json())
    return estado(app, p)


# ---------------------------------------------------------------- clientes
@ruta("GET", "/api/clientes")
def lista_clientes(app, p):
    return [{**clientes.resumen(app.alm, c),
             **({"comercial": comercial.resumen(c), "calendario": calendario.resumen(c)} if c["disponible"] else {})}
            for c in app.alm.clientes()]


@ruta("POST", "/api/escanear")
def escanear(app, p):
    return clientes.escanear(app.alm, p.json().get("ruta", ""))


@ruta("POST", "/api/importar")
def importar(app, p):
    return {"ids": clientes.importar(app.alm, p.json().get("clientes"))}


@ruta("POST", "/api/clientes")
def crear_cliente(app, p):
    d = p.json()
    estado = d.get("estado") or ""
    if estado and estado not in comercial.NOMBRES:
        raise ErrorUsuario("Estado desconocido")
    cid = clientes.crear(app.alm, d.get("nombre", ""), d.get("motor", ""))
    if estado:
        comercial.cambiar(app.alm.cliente(cid), {"estado": estado})
    return {"id": cid}


@ruta("GET", "/api/clientes/{c}")
def ver_cliente(app, p, c):
    cli = app.alm.cliente(c)
    m = app.alm.motor(cli)
    incorporadas = {r.get("origen") for r in referencias.listar(cli)}
    return {**clientes.resumen(app.alm, cli),
            "lista_videos": [videos.resumen(app.alm, cli, v, r) for v, r in app.alm.videos(cli)],
            "tomas": m.tomas(cli), "estilo": clientes.estilo(app.alm, cli), "referencias": referencias.listar(cli),
            "referencias_previas": [x for x in clientes.referencias_previas(app.alm, cli) if x not in incorporadas],
            "estilos": habilidades.resumen(cli), "habilidad": habilidades.estado(cli)}


@ruta("DELETE", "/api/clientes/{c}")
def quitar_cliente(app, p, c):
    app.alm.quitar(c)
    return {"ok": True}


@ruta("PUT", "/api/clientes/{c}/archivos")
def subir(app, p, c):
    cli = app.alm.cliente(c)
    destino = clientes.destino_subida(app.alm, cli, p.q.get("destino", ""), p.q.get("nombre", ""))
    archivos.recibir(p.h, destino)
    return {"nombre": os.path.basename(destino)}


@ruta("GET", "/api/clientes/{c}/archivo")
def ver_archivo(app, p, c):
    f = clientes.archivo_cliente(app.alm.cliente(c), p.q.get("ruta", ""))
    archivos.enviar(p.h, f, cache=False, extra={"Content-Security-Policy": seguridad.CSP_ARCHIVO})


@ruta("PUT", "/api/clientes/{c}/estilo")
def estilo(app, p, c):
    clientes.guardar_estilo(app.alm, app.alm.cliente(c), p.json())
    return {"ok": True}


@ruta("POST", "/api/clientes/{c}/reglas")
def regla(app, p, c):
    clientes.anotar_regla(app.alm, app.alm.cliente(c), p.json().get("regla", ""))
    return {"ok": True}


@ruta("POST", "/api/clientes/{c}/videos")
def crear_video(app, p, c):
    d = p.json()
    return {"id": videos.crear(app.alm, c, d.get("titulo", ""), d.get("toma", ""), d.get("fecha", ""))}


# ---------------------------------------------------------------- videos y notas
@ruta("GET", "/api/videos/{v}")
def ver_video(app, p, v):
    return videos.info(app.alm, v)


@ruta("PUT", "/api/videos/{v}/receta")
def receta(app, p, v):
    videos.cambiar_receta(app.alm, v, p.json())
    return {"ok": True}


@ruta("POST", "/api/videos/{v}/toma")
def toma(app, p, v):
    videos.cambiar_toma(app.alm, v, p.json().get("nombre", ""))
    return {"ok": True}


@ruta("POST", "/api/videos/{v}/versiones")
def version(app, p, v):
    d = p.json()
    cli, reel = app.alm.video(v)
    if d.get("nombre") not in app.alm.motor(cli).finales(reel):
        raise ErrorUsuario("Versión desconocida", 404)
    videos.descartar_version(reel, d["nombre"], bool(d.get("descartada")))
    return {"ok": True}


@ruta("POST", "/api/videos/{v}/notas")
def nueva_nota(app, p, v):
    cli, reel = app.alm.video(v)
    d = p.json()
    info = app.alm.medios.probe(videos.ruta_version(app.alm, cli, reel, d.get("version", "")))
    return notas.crear(reel, d["version"], info, d)


@ruta("PATCH", "/api/videos/{v}/notas/{n}")
def cambiar_nota(app, p, v, n):
    return notas.cambiar(app.alm.video(v)[1], _int(n), p.json())


@ruta("GET", "/api/videos/{v}/captura")
def captura(app, p, v):
    archivos.enviar(p.h, notas.ruta_captura(app.alm.video(v)[1], p.q.get("n", "")), cache=False)


@ruta("GET", "/api/videos/{v}/portada")
def portada(app, p, v):
    archivos.enviar(p.h, os.path.join(app.alm.video(v)[1], "portada.jpg"), cache=False)


# ---------------------------------------------------------------- editor manual de capas
@ruta("GET", "/api/videos/{v}/editor")
def editor_abrir(app, p, v):
    return editor.abrir(app.alm, v, p.q.get("version", ""))


@ruta("POST", "/api/videos/{v}/vista")
def editor_vista(app, p, v):
    d = p.json()
    return {"imagen": editor.vista(app.alm, v, d.get("version", ""), d.get("capas"), d.get("t"))}


# ---------------------------------------------------------------- entrega
@ruta("GET", "/api/videos/{v}/descargar")
def descargar(app, p, v):
    cli, reel = app.alm.video(v)
    f = videos.ruta_version(app.alm, cli, reel, p.q.get("n", ""))
    nombre = os.path.basename(f)
    simple = re.sub(r"[^A-Za-z0-9._ -]", "_", nombre)
    archivos.enviar(p.h, f, cache=False, extra={
        "Content-Disposition": f"attachment; filename=\"{simple}\"; filename*=UTF-8''{quote(nombre)}"})


@ruta("POST", "/api/videos/{v}/abrir")
def abrir_carpeta(app, p, v):
    cli, reel = app.alm.video(v)
    nombre = p.json().get("nombre")
    entrega.abrir_carpeta(videos.ruta_version(app.alm, cli, reel, nombre) if nombre else os.path.join(reel, "proyecto.json"))
    return {"ok": True}


@ruta("GET", "/api/videos/{v}/limpieza")
def ver_limpieza(app, p, v):
    return {"archivos": entrega.liberables(app.alm, v)}


@ruta("POST", "/api/videos/{v}/limpieza")
def limpiar(app, p, v):
    app.tareas._libre(f"video:{v}")
    return entrega.limpiar(app.alm, v, p.json().get("nombres"))


# ---------------------------------------------------------------- medios (videos de reels y de referencias)
def _medio(app, clave):
    """«v:<video>:<versión>» o «r:<cliente>:<referencia>» → ruta del archivo."""
    partes = str(clave).split(":", 2)
    if len(partes) == 3 and partes[0] == "v":
        cli, reel = app.alm.video(partes[1])
        return videos.ruta_version(app.alm, cli, reel, partes[2])
    if len(partes) == 3 and partes[0] == "r":
        return referencias.video_de(app.alm.cliente(partes[1]), partes[2])
    raise ErrorUsuario("Medio desconocido", 404)


@ruta("GET", "/api/medios/info")
def medio_info(app, p):
    return app.alm.medios.probe(_medio(app, p.q.get("m")))


@ruta("GET", "/api/medios/fotograma")
def medio_fotograma(app, p):
    m: Medios = app.alm.medios
    archivos.enviar(p.h, m.fotograma(_medio(app, p.q.get("m")), _int(p.q.get("f")), _int(p.q.get("w"))))


@ruta("GET", "/api/medios/miniatura")
def medio_miniatura(app, p):
    ruta_ = _medio(app, p.q.get("m"))
    v = app.alm.medios.probe(ruta_)
    archivos.enviar(p.h, app.alm.medios.fotograma(ruta_, min(v["fotogramas"] - 1, int(v["fps"])), 270))


@ruta("GET", "/api/medios/preparar")
def medio_preparar(app, p):
    app.alm.medios.proxy(_medio(app, p.q.get("m")))
    return {"ok": True}


@ruta("GET", "/api/medios/video")
def medio_video(app, p):
    archivos.enviar(p.h, app.alm.medios.proxy(_medio(app, p.q.get("m"))), "video/mp4")


@ruta("GET", "/api/medios/tira")
def medio_tira(app, p):
    _, lista = app.alm.medios.tira(_medio(app, p.q.get("m")), _int(p.q.get("cada"), 15))
    return {"n": len(lista)}


@ruta("GET", "/api/medios/tira-img")
def medio_tira_img(app, p):
    d, lista = app.alm.medios.tira(_medio(app, p.q.get("m")), _int(p.q.get("cada"), 15))
    i = _int(p.q.get("i"))
    if not 0 <= i < len(lista):
        raise ErrorUsuario("No existe", 404)
    archivos.enviar(p.h, os.path.join(d, lista[i]))


# ---------------------------------------------------------------- referencias
@ruta("PUT", "/api/clientes/{c}/referencias")
def subir_referencia(app, p, c):
    cli = app.alm.cliente(c)
    ficha, destino = referencias.nueva(cli, p.q.get("nombre", ""))
    try:
        archivos.recibir(p.h, destino)
    except Exception:
        shutil.rmtree(os.path.dirname(destino), ignore_errors=True)
        raise
    ficha["estado"] = "preparando"
    referencias.guardar(cli, ficha)
    app.tareas.crear({"tipo": "preparar_ref", "cliente": c, "referencia": ficha["id"]})
    return ficha


@ruta("POST", "/api/clientes/{c}/referencias")
def incorporar_referencia(app, p, c):
    cli = app.alm.cliente(c)
    previa = p.json().get("previa", "")
    if previa not in clientes.referencias_previas(app.alm, cli):
        raise ErrorUsuario("Ese archivo no es una referencia del cliente", 404)
    ficha = referencias.copiar_previa(cli, previa)
    app.tareas.crear({"tipo": "preparar_ref", "cliente": c, "referencia": ficha["id"]})
    return ficha


@ruta("GET", "/api/clientes/{c}/referencias/{r}")
def ver_referencia(app, p, c, r):
    cli = app.alm.cliente(c)
    ficha = referencias.leer(cli, r)
    medio = f"r:{c}:{r}" if ficha["tipo"] == "video" and ficha["estado"] == "lista" else None
    info = app.alm.medios.probe(referencias.video_de(cli, r)) if medio else None
    texto = leer_texto(os.path.join(referencias.carpeta(cli, r), "evidencia", "texto.txt"))
    transcripcion = leer_texto(os.path.join(referencias.carpeta(cli, r), "evidencia", "transcripcion.txt"))
    return {**ficha, "medio": medio, "video": info, "anotaciones": referencias.anotaciones(cli, r),
            "texto": (texto or "")[:20000], "transcripcion": transcripcion, "cliente": {"id": c, "nombre": cli["nombre"]},
            "categorias": referencias.CATEGORIAS}


@ruta("GET", "/api/clientes/{c}/referencias/{r}/imagen")
def imagen_referencia(app, p, c, r):
    cli = app.alm.cliente(c)
    archivos.enviar(p.h, os.path.join(referencias.carpeta(cli, r), "evidencia", "imagen.jpg"), cache=False)


@ruta("PATCH", "/api/clientes/{c}/referencias/{r}")
def cambiar_referencia(app, p, c, r):
    return referencias.cambiar(app.alm.cliente(c), r, p.json())


@ruta("DELETE", "/api/clientes/{c}/referencias/{r}")
def borrar_referencia(app, p, c, r):
    app.tareas._libre(f"ref:{r}")
    referencias.borrar(app.alm.cliente(c), r)
    return {"ok": True}


@ruta("POST", "/api/clientes/{c}/referencias/{r}/preparar")
def preparar_referencia(app, p, c, r):
    return app.tareas.crear({"tipo": "preparar_ref", "cliente": c, "referencia": r})


@ruta("POST", "/api/clientes/{c}/referencias/{r}/recorte")
def recortar_referencia(app, p, c, r):
    app.tareas._libre(f"ref:{r}")
    referencias.recortar(app.alm.cliente(c), r, p.json().get("recorte"))
    return app.tareas.crear({"tipo": "preparar_ref", "cliente": c, "referencia": r})


@ruta("POST", "/api/clientes/{c}/referencias/{r}/anotaciones")
def anotar(app, p, c, r):
    return referencias.anotar(app.alm.cliente(c), r, p.json())


@ruta("PUT", "/api/clientes/{c}/referencias/{r}/anotaciones/{a}")
def editar_anotacion(app, p, c, r, a):
    return referencias.anotar(app.alm.cliente(c), r, p.json(), a)


@ruta("DELETE", "/api/clientes/{c}/referencias/{r}/anotaciones/{a}")
def borrar_anotacion(app, p, c, r, a):
    referencias.borrar_anotacion(app.alm.cliente(c), r, a)
    return {"ok": True}


@ruta("GET", "/api/clientes/{c}/referencias/{r}/captura")
def captura_referencia(app, p, c, r):
    archivos.enviar(p.h, referencias.ruta_captura(app.alm.cliente(c), r, p.q.get("n", "")), cache=False)


# ---------------------------------------------------------------- skill del cliente
@ruta("GET", "/api/clientes/{c}/habilidad")
def ver_habilidad(app, p, c):
    return habilidades.estado(app.alm.cliente(c), p.q.get("skill") or None)


@ruta("POST", "/api/clientes/{c}/estilos")
def crear_estilo(app, p, c):
    cli = app.alm.cliente(c)
    return habilidades.crear(app.alm, cli, p.json().get("nombre"))


@ruta("POST", "/api/clientes/{c}/estilos/{s}/{accion}")
def accion_estilo(app, p, c, s, accion):
    cli = app.alm.cliente(c)
    d = p.json()
    app.tareas._libre(f"skill:{c}:{s}")
    if accion == "renombrar":
        habilidades.renombrar(app.alm, cli, s, d.get("nombre"))
    elif accion == "predeterminar":
        habilidades.predeterminar(app.alm, cli, s)
    elif accion == "archivar":
        habilidades.archivar(app.alm, cli, s)
    elif accion == "copiar":
        destino = app.alm.cliente(d.get("destino"))
        nuevo, avisos = habilidades.copiar(app.alm, cli, s, destino, d.get("nombre"))
        return {"estilo": nuevo, "avisos": avisos}
    else:
        raise ErrorUsuario("Acción desconocida", 404)
    return {"estilos": habilidades.resumen(app.alm.cliente(c))}


@ruta("POST", "/api/clientes/{c}/habilidad/{accion}")
def accion_habilidad(app, p, c, accion):
    cli = app.alm.cliente(c)
    d = p.json()
    sid = d.get("skill") or habilidades.defecto(cli)
    app.tareas._libre(f"skill:{c}:{sid}")
    if accion == "aprobar":
        habilidades.aprobar(app.alm, cli, d.get("texto"), sid)
    elif accion == "descartar":
        habilidades.descartar(cli, sid)
    elif accion == "restaurar":
        habilidades.restaurar(app.alm, cli, d.get("version"), sid)
    else:
        raise ErrorUsuario("Acción desconocida", 404)
    return habilidades.estado(app.alm.cliente(c), sid)


# ---------------------------------------------------------------- trabajos
def _publico(j):
    j = {k: v for k, v in j.items() if k not in ("respaldo", "sesion")}
    j["propuesta"] = [{k: c.get(k) for k in ("nombre", "sensible", "codigo", "diff")} for c in j.get("propuesta") or []]
    return j


@ruta("POST", "/api/trabajos")
def crear_trabajo(app, p):
    return _publico(app.tareas.crear(p.json()))


@ruta("GET", "/api/trabajos")
def lista_trabajos(app, p):
    return [_publico(j) for j in app.historial.listar(video=p.q.get("video"), cliente=p.q.get("cliente"), limite=40)]


@ruta("GET", "/api/trabajos/{j}")
def ver_trabajo(app, p, j):
    return {"trabajo": _publico(app.historial.leer(j)), "eventos": app.historial.eventos(j, _int(p.q.get("desde")))}


@ruta("GET", "/api/trabajos/{j}/previa")
def previa(app, p, j):
    app.historial.leer(j)
    archivos.enviar(p.h, app.tareas.ruta_previa(j), "video/mp4", cache=False)


@ruta("GET", "/api/trabajos/{j}/registro")
def registro_trabajo(app, p, j):
    app.historial.leer(j)
    return {"texto": (leer_texto(app.historial.ruta(j, "montaje.log"), "") or "")[-20000:]}


@ruta("POST", "/api/trabajos/{j}/{accion}")
def accion_trabajo(app, p, j, accion):
    d = p.json()
    t = app.tareas
    if accion == "cancelar":
        t.cancelar(j)
    elif accion == "aprobar":
        t.aprobar(j, d.get("omitir"))
    elif accion == "rechazar":
        t.rechazar(j)
    elif accion == "responder":
        t.responder(j, d.get("texto"))
    elif accion == "reintentar":
        t.reintentar(j)
    elif accion == "deshacer":
        t.deshacer(j)
    elif accion == "usar":
        return _publico(t.usar_muestra(j))
    else:
        raise ErrorUsuario("Acción desconocida", 404)
    return _publico(app.historial.leer(j))
