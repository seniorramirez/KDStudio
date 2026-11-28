"""Editor manual de capas: qué se puede elegir y cómo se vería un fotograma, sin llamar a Claude."""
import base64
import os
import shutil
import subprocess
import tempfile

from ..util import ErrorUsuario, confinar, correr, guardar_json
from . import capas, clientes, persona, recorte, videos

DIBUJAR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "medios", "capas_render.py")


def base_de(alm, cliente, reel, version):
    """(nombre, ruta) del video sin capas sobre el que se pintan las de esa versión."""
    ruta = videos.ruta_version(alm, cliente, reel, version)          # valida que la versión exista
    nombre = videos.registro_versiones(reel).get(version, {}).get("base")
    if nombre:
        ruta = confinar(cliente["ruta"], os.path.join(reel, nombre))
        if not os.path.isfile(ruta):
            raise ErrorUsuario(f"Falta el video base «{nombre}». Vuelve a montar desde la pestaña Montaje.", 409)
    return nombre or version, ruta


def abrir(alm, vid, version):
    cliente, reel = alm.video(vid)
    motor = alm.motor(cliente)
    nombre, ruta = base_de(alm, cliente, reel, version)
    fuentes = []
    for grupo, carpeta in capas._grupos_fuentes(cliente, motor):
        if grupo != "sistema":
            fuentes += capas._listar(carpeta, capas.FUENTES)
    fuentes += [n for n in ("georgiai.ttf", "georgiaz.ttf", "timesi.ttf", "segoeuil.ttf", "segoesc.ttf", "arialbd.ttf", "ariblk.ttf",
                            "impact.ttf", "Georgia Italic.ttf", "Arial Black.ttf", "Impact.ttf") if capas.buscar_fuente(cliente, motor, n)]
    sonidos = capas._listar(os.path.join(motor.skill, "sonidos"), capas.AUDIOS) if motor.skill else []
    imagenes = clientes.imagenes(alm, cliente) + [x for x in clientes.logos(alm, cliente) if x.lower().endswith(capas.IMAGENES)]
    carpeta_tomas = (cliente.get("mapa") or {}).get("tomas")
    insertos = [f"{carpeta_tomas}/{n}" for n in motor.tomas(cliente)] if carpeta_tomas else []
    registrada = videos.registro_versiones(reel).get(version, {})
    return {"version": version, "base": nombre, "video": alm.medios.probe(ruta),
            "capas": capas.normal(registrada.get("capas")), "fuentes": sorted(set(fuentes)),
            "imagenes": sorted(set(imagenes)), "videos": insertos, "sonidos": sonidos + motor.musica(cliente),
            "dibujos": sorted(capas.codigos_aprobados(cliente)), "deteccion": persona.disponible(alm.config),
            "anclas": persona.NOMBRES, "recorte": recorte.disponible(alm.config)}


def especificacion(alm, cliente, reel, datos, origen, salida, temporal, persona_de=None, **extra):
    """Lo que necesita el programa que dibuja las capas. «persona_de»: video donde buscar a la persona (por defecto, el
    de origen)."""
    motor = alm.motor(cliente)
    v = alm.medios.probe(origen)
    esp = {**capas.resolver(cliente, motor, reel, datos), "ffmpeg": alm.h.ffmpeg, "entrada": origen, "salida": salida,
           "ancho": v["ancho"], "alto": v["alto"], "fps": v["fps"], "dur": v["dur"], "audio": alm.medios.tiene_audio(origen),
           "omitir_primero": False, "temporal": temporal, **extra}
    anclada = any(c.get("ancla") for c in esp["capas"])
    propia = any(c["tipo"] == "propia" for c in esp["capas"])
    if anclada or (propia and persona.disponible(alm.config)):
        try:
            posiciones = persona.analizar(alm, persona_de or origen)
        except ErrorUsuario:
            if anclada:                    # un dibujo a medida puede seguir sin saber dónde está
                raise
        else:
            esp["avisos"] = persona.colocar(esp["capas"], posiciones)
    intervalos = recorte.tramos(esp["capas"])
    if intervalos and not esp.get("imagen_base"):
        # «preparar» es la orden que crea la máscara; quien monta la ejecuta antes (None si ya está hecha)
        esp["mate"], esp["preparar"] = recorte.plan_video(alm, persona_de or origen, intervalos)
    return esp


def vista(alm, vid, version, datos, t):
    """Un fotograma del video base con las capas que se están editando, como «data:image/jpeg»."""
    cliente, reel = alm.video(vid)
    motor = alm.motor(cliente)
    _, ruta = base_de(alm, cliente, reel, version)
    v = alm.medios.probe(ruta)
    errores = capas.validar(cliente, motor, reel, datos, v["dur"])
    if errores:
        raise ErrorUsuario("\n".join(errores[:8]))
    try:
        t = max(0.0, min(float(t), v["dur"] - 1 / v["fps"]))
    except (TypeError, ValueError):
        raise ErrorUsuario("Segundo no válido")
    fondo = alm.medios.fotograma(ruta, int(round(t * v["fps"])), 540)
    os.makedirs(alm.cache, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="vista-", dir=alm.cache)
    try:
        salida = os.path.join(tmp, "vista.jpg")
        esp = especificacion(alm, cliente, reel, datos, ruta, salida, os.path.join(tmp, "t"), imagen_base=fondo, en=t)
        if any(c.get("detras") and c["t0"] - 0.001 <= t < c["t1"] for c in esp["capas"]):
            esp["mate_base"] = recorte.foto(alm, fondo)
        guardar_json(os.path.join(tmp, "esp.json"), esp)
        try:
            r = correr([motor.python, DIBUJAR, os.path.join(tmp, "esp.json")], text=True, encoding="utf-8",
                       errors="replace", env=alm.h.env(), timeout=90)
        except subprocess.TimeoutExpired:
            raise ErrorUsuario("La vista previa tardó demasiado")
        if r.returncode != 0 or not os.path.isfile(salida):
            raise ErrorUsuario("No pude dibujar la vista previa:\n" + (r.stderr or r.stdout)[-800:])
        with open(salida, "rb") as f:
            return "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
