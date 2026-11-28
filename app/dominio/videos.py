"""Un video (un reel): sus versiones, su contexto, la receta de montaje y la toma."""
import os
import re

from ..util import ErrorUsuario, ahora, confinar, firma, guardar_json, leer_json, nombre_seguro
from . import capas, habilidades, notas


def _app(reel, nombre):
    return os.path.join(reel, "trabajo", "app", nombre)


def registro_versiones(reel):
    return leer_json(_app(reel, "versiones.json"), {}) or {}


def _ruta_contexto(reel, archivo):
    return _app(reel, os.path.join("contextos", firma(archivo) + ".json"))


def fijar_contexto(motor, cliente, reel, archivo, modo):
    """Guarda qué había en pantalla en esa versión: el siguiente montaje reescribe los archivos de la skill."""
    if modo and not os.path.isfile(_ruta_contexto(reel, archivo)):
        guardar_json(_ruta_contexto(reel, archivo), motor.contexto(cliente, reel, modo))


def fijar_contextos_actuales(alm, cliente, reel):
    """Antes de montar: la versión más reciente de cada modo corresponde a los archivos que hay ahora."""
    motor = alm.motor(cliente)
    reg = registro_versiones(reel)
    vistos = set()
    for archivo in reversed(motor.finales(reel)):
        if reg.get(archivo, {}).get("descartada"):
            continue
        try:
            modo = reg.get(archivo, {}).get("modo") or motor.modo_por_duracion(
                reel, alm.medios.probe(os.path.join(reel, archivo))["dur"])
        except Exception:
            continue
        if modo and modo not in vistos:
            vistos.add(modo)
            fijar_contexto(motor, cliente, reel, archivo, modo)


def guardar_registro(reel, registro):
    guardar_json(_app(reel, "versiones.json"), registro)


def copiar_contexto(reel, origen, destino):
    """La versión con capas muestra lo mismo que su base, más las capas."""
    c = leer_json(_ruta_contexto(reel, origen))
    if c is not None:
        guardar_json(_ruta_contexto(reel, destino), c)


def registrar_version(reel, archivo, modo, trabajo, base=None, con_capas=None):
    """«base»: el video sin capas del que salió; «con_capas»: las que lleva encima."""
    r = registro_versiones(reel)
    r[archivo] = {"modo": modo, "trabajo": trabajo, "creada": ahora(), "descartada": False}
    if base:
        r[archivo]["base"] = base
    if con_capas and capas.hay(con_capas):
        r[archivo]["capas"] = con_capas
    guardar_json(_app(reel, "versiones.json"), r)


def descartar_version(reel, archivo, descartada=True):
    r = registro_versiones(reel)
    r.setdefault(archivo, {"modo": None, "trabajo": None, "creada": None})["descartada"] = descartada
    guardar_json(_app(reel, "versiones.json"), r)


def titulo_de(reel):
    p = leer_json(os.path.join(reel, "proyecto.json"), {}) or {}
    return p.get("titulo") or os.path.basename(reel), p


def nombre_nueva_version(motor, cliente, reel):
    """«FINAL - <título> vN.mp4», con N mayor que todo lo que ya hay: nunca se pisa un video."""
    titulo, _ = titulo_de(reel)
    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", titulo).strip().strip(".")[:60] or "video"
    n = len(motor.finales(reel)) + 1
    while os.path.exists(os.path.join(reel, f"FINAL - {base} v{n}.mp4")):
        n += 1
    return f"FINAL - {base} v{n}.mp4"


def resumen(alm, cliente, vid, reel):
    m = alm.motor(cliente)
    titulo, datos = titulo_de(reel)
    finales = m.finales(reel)
    reg = registro_versiones(reel)
    visibles = [f for f in finales if not reg.get(f, {}).get("descartada")]
    pend = notas.pendientes(reel)
    estado = "sin_editar" if not visibles else "con_notas" if pend else "en_revision"
    return {"id": vid, "titulo": titulo, "fecha": datos.get("fecha"), "carpeta": os.path.basename(reel),
            "versiones": len(visibles), "pendientes": pend, "estado": estado,
            "miniatura": f"v:{vid}:{visibles[-1]}" if visibles else (f"v:{vid}:{m.versiones(cliente, reel)[-1]}"
                                                                     if m.versiones(cliente, reel) else None),
            "portada": os.path.isfile(os.path.join(reel, "portada.jpg"))}


def ruta_version(alm, cliente, reel, nombre):
    """Solo videos de la lista del reel (nada de rutas inventadas)."""
    m = alm.motor(cliente)
    if nombre not in m.versiones(cliente, reel):
        raise ErrorUsuario("Versión desconocida", 404)
    p = os.path.normpath(os.path.join(reel, nombre))
    return confinar(cliente["ruta"], p)


def info(alm, vid):
    cliente, reel = alm.video(vid)
    m = alm.motor(cliente)
    titulo, datos = titulo_de(reel)
    reg = registro_versiones(reel)
    versiones, contextos = [], {}
    nombres = m.versiones(cliente, reel)
    finales = set(m.finales(reel))
    for nombre in nombres:
        try:
            p = ruta_version(alm, cliente, reel, nombre)
            v = alm.medios.probe(p)
        except Exception as e:
            versiones.append({"nombre": nombre, "error": str(e)})
            continue
        r = reg.get(nombre, {})
        modo = "toma" if nombre not in finales else r.get("modo") or m.modo_por_duracion(reel, v["dur"])
        con_capas = r.get("capas")
        if modo or con_capas:
            c = leer_json(_ruta_contexto(reel, nombre)) or m.contexto(cliente, reel, modo)
            contextos[nombre] = capas.contexto_final(c, con_capas) if con_capas else c
        versiones.append({"nombre": nombre, "medio": f"v:{vid}:{nombre}", "modo": modo, "trabajo": r.get("trabajo"),
                          "descartada": bool(r.get("descartada")),
                          "capas": len(capas.normal(r.get("capas"))["capas"]), **v})
    datos_toma = datos.get("toma") or (datos.get("tomas") or [""])[0]
    return {"id": vid, "titulo": titulo, "carpeta": os.path.basename(reel), "fecha": datos.get("fecha"),
            "cliente": {"id": cliente["id"], "nombre": cliente["nombre"], "motor": cliente["motor"],
                        "motor_nombre": m.nombre, "verificado": m.verificado, "skill_activa": cliente.get("skill_activa"),
                        "estilos": [e for e in habilidades.resumen(cliente) if e["activa"]]},
            "versiones": versiones, "contextos": contextos, "notas": notas.leer(reel),
            "receta": m.receta(cliente, reel), "tomas": m.tomas(cliente), "musica": m.musica(cliente),
            "toma": os.path.basename(datos_toma) if datos_toma else "", "toma_ok": bool(m.toma(cliente, reel))}


def cambiar_receta(alm, vid, receta):
    cliente, reel = alm.video(vid)
    m = alm.motor(cliente)
    m.preparar_reel(cliente, reel)
    errores = m.validar_receta(cliente, reel, receta)
    if errores:
        raise ErrorUsuario("\n".join(errores))
    receta["confirmada"] = True
    guardar_json(_app(reel, "receta.json"), receta)


def cambiar_toma(alm, vid, nombre):
    """Apunta el video a una toma que está en la carpeta del cliente."""
    cliente, reel = alm.video(vid)
    m = alm.motor(cliente)
    toma = os.path.join(m.ruta(cliente, "tomas"), nombre_seguro(nombre))
    if not os.path.isfile(toma):
        raise ErrorUsuario("No encuentro esa toma")
    ruta = os.path.join(reel, "proyecto.json")
    datos = leer_json(ruta, {}) or {}
    respaldo = _app(reel, "proyecto-original.json")
    if datos and not os.path.exists(respaldo):
        guardar_json(respaldo, datos)
    if cliente["motor"] == "codex":
        datos["tomas"] = [os.path.relpath(toma, reel).replace("\\", "/")]
    else:
        datos["toma"] = toma
    guardar_json(ruta, datos)


def crear(alm, cid, titulo, toma, fecha):
    cliente = alm.cliente(cid)
    reel = alm.motor(cliente).crear_video(cliente, titulo, toma, fecha)
    for vid, r in alm.videos(cliente):
        if os.path.normcase(r) == os.path.normcase(reel):
            return vid
    raise ErrorUsuario("El video se creó pero no aparece en la lista", 500)
