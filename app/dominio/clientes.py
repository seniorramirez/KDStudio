"""Escanear, importar y crear clientes; su estilo y sus archivos. Nunca mueve, renombra ni borra originales."""
import os
import shutil

from ..motores.base import EXT_AUDIO, EXT_VIDEO, listar, subcarpeta
from ..util import (ErrorUsuario, ahora, confinar, dentro, guardar_json, guardar_texto, hoy, leer_json, leer_texto, libre,
                    nombre_seguro, nuevo_id, slug)
from . import capas, notas

IGNORAR = {"_editor", "_datos", "node_modules", ".git", "trabajo", "video", "davinci", "subir-drive", "appdata",
           "$recycle.bin", "windows", "program files", "program files (x86)"}
IMAGENES = (".png", ".jpg", ".jpeg", ".webp", ".svg")


def escanear(alm, ruta, profundidad=4, limite=4000):
    """Vista previa de solo lectura de las carpetas de clientes que hay bajo «ruta»."""
    ruta = os.path.abspath(os.path.expanduser(str(ruta).strip().strip('"')))
    if not os.path.isdir(ruta):
        raise ErrorUsuario(f"No existe la carpeta: {ruta}")
    encontrados, avisos, visitadas = [], [], 0
    pila = [(ruta, 0)]
    while pila:
        carpeta, nivel = pila.pop()
        visitadas += 1
        if visitadas > limite:
            avisos.append("La carpeta es muy grande: se detuvo la búsqueda. Elige una carpeta más concreta.")
            break
        motores = [m for m in alm.motores.values() if m.detectar(carpeta)]
        if motores:
            encontrados.append(previa(alm, carpeta, motores))
        if nivel >= profundidad:
            continue
        try:
            hijos = sorted(os.scandir(carpeta), key=lambda e: e.name.lower(), reverse=True)
        except OSError:
            avisos.append(f"Sin permiso para leer: {carpeta}")
            continue
        for h in hijos:
            if not h.is_dir(follow_symlinks=False) or h.name.lower() in IGNORAR or h.name.startswith("."):
                continue
            # dentro de un cliente solo interesa una carpeta «Clientes» anidada
            if motores and h.name.lower() != "clientes":
                continue
            pila.append((h.path, nivel + 1))
    if not encontrados:
        avisos.append("No reconocí ninguna carpeta de cliente. Se espera «Mi estilo/ + Reels/» o «VIDEOS/reels/».")
    return {"ruta": ruta, "clientes": sorted(encontrados, key=lambda c: c["ruta"].lower()), "avisos": avisos}


def previa(alm, carpeta, motores):
    m = motores[0]
    mapa = m.mapa(carpeta)
    falso = {"ruta": carpeta, "mapa": mapa}
    reels = m.listar_reels(falso)
    nombre = os.path.basename(carpeta)
    avisos = []
    if len(motores) > 1:
        avisos.append("La carpeta encaja con los dos motores: revisa cuál corresponde.")
    nombres = {(leer_json(os.path.join(r, "proyecto.json"), {}) or {}).get("cliente") for r in reels} - {None, ""}
    if len(nombres) == 1:
        nombre = nombres.pop()
    reglas = m.ruta(falso, "reglas")
    if not (reglas and os.path.isfile(reglas)):
        avisos.append("No encontré la guía de estilo.")
    if not reels:
        avisos.append("Todavía no tiene videos.")
    fuera = [os.path.basename(r) for r in reels if (leer_json(os.path.join(r, "proyecto.json"), {}) or {}).get("toma")
             and not m.toma(falso, r)]
    if fuera:
        avisos.append(f"{len(fuera)} video(s) apuntan a una toma que está fuera de esta carpeta; habrá que elegirla de nuevo.")
    cid = alm.id_en(carpeta)
    return {"ruta": carpeta, "motor": m.id, "motores": [x.id for x in motores], "nombre": nombre, "mapa": mapa,
            "videos": len(reels), "tomas": len(m.tomas(falso)), "avisos": avisos, "importado": bool(cid)}


def _registrar(alm, carpeta, motor, nombre, mapa):
    previo = leer_json(os.path.join(carpeta, "_editor", "cliente.json"), {}) or {}
    cid = alm.id_en(carpeta) or previo.get("id")
    if not cid or (alm._registro().get(cid) and alm.id_en(carpeta) != cid):
        cid = nuevo_id("cli")
    cliente = {**previo, "esquema": 1, "id": cid, "nombre": nombre, "slug": previo.get("slug") or slug(nombre), "motor": motor,
               "mapa": mapa, "creado": previo.get("creado") or ahora(), "skill_activa": previo.get("skill_activa"),
               "ruta": carpeta}
    otros = {c.get("slug") for c in alm.clientes() if c["id"] != cid}
    base, n = cliente["slug"], 2
    while cliente["slug"] in otros:
        cliente["slug"] = f"{base}-{n}"
        n += 1
    alm.guardar_cliente(cliente)
    alm.registrar(cid, carpeta)
    return cid


def importar(alm, elegidos):
    ids = []
    for e in elegidos or []:
        carpeta = os.path.abspath(str(e.get("ruta", "")))
        motor = alm.motores.get(e.get("motor"))
        if not os.path.isdir(carpeta) or not motor or not motor.detectar(carpeta):
            raise ErrorUsuario(f"Esa carpeta no es un cliente del motor elegido: {carpeta}")
        mapa = motor.mapa(carpeta)
        for k, v in (e.get("mapa") or {}).items():
            if k in mapa and v:
                confinar(carpeta, str(v))
                mapa[k] = str(v).replace("\\", "/")
        nombre = " ".join(str(e.get("nombre") or os.path.basename(carpeta)).split())[:80]
        cid = _registrar(alm, carpeta, motor.id, nombre, mapa)
        alm.videos(alm.cliente(cid))
        ids.append(cid)
    return ids


def crear(alm, nombre, motor_id):
    nombre = " ".join(str(nombre).split())[:80]
    motor = alm.motores.get(motor_id)
    if not nombre or not motor:
        raise ErrorUsuario("Falta el nombre o el motor")
    carpeta = os.path.join(alm.config.dir_clientes, nombre_seguro(nombre, 60))
    if os.path.exists(carpeta):
        raise ErrorUsuario(f"Ya existe la carpeta {carpeta}. Impórtala en vez de crearla.")
    motor.crear_cliente(carpeta, nombre)
    return _registrar(alm, carpeta, motor.id, nombre, motor.mapa(carpeta))


def resumen(alm, c):
    base = {k: c.get(k) for k in ("id", "nombre", "motor", "ruta", "disponible")}
    if not c["disponible"]:
        return base
    videos = alm.videos(c)
    return {**base, "motor_nombre": alm.motor(c).nombre, "verificado": alm.motor(c).verificado, "videos": len(videos),
            "pendientes": sum(notas.pendientes(r) for _, r in videos), "skill_activa": c.get("skill_activa")}


def logos(alm, c):
    m = alm.motor(c)
    carpetas = []
    if c["motor"] == "codex":
        p = m.ruta(c, "marca_carpeta")
        carpetas = [p, os.path.join(p, "logos")] if p else []
    else:
        p = m.ruta(c, "estilo")
        carpetas = [p, os.path.join(p, "logos")] if p else []
    out = []
    for d in carpetas:
        out += [os.path.relpath(os.path.join(d, n), c["ruta"]).replace("\\", "/") for n in listar(d, IMAGENES)]
    return out


def _de_carpeta(alm, c, nombre, extensiones):
    d = capas.carpeta_cliente(c, alm.motor(c), nombre)
    return [os.path.relpath(os.path.join(d, n), c["ruta"]).replace("\\", "/") for n in listar(d, extensiones)]


def imagenes(alm, c):
    return _de_carpeta(alm, c, "imagenes", IMAGENES)


def estilo(alm, c):
    m = alm.motor(c)
    marca = m.ruta(c, "marca")
    return {"reglas": m.reglas(c), "marca": leer_texto(marca, "") if marca else None, "logos": logos(alm, c),
            "musica": m.musica(c), "efectos": m.efectos_aprobados(c), "imagenes": imagenes(alm, c),
            "tipografias": _de_carpeta(alm, c, "tipografias", capas.FUENTES), "dibujos": sorted(capas.codigos_aprobados(c))}


def guardar_estilo(alm, c, d):
    import json
    m = alm.motor(c)
    if "reglas" in d:
        p = m.ruta(c, "reglas")
        texto = str(d["reglas"])
        if len(texto) > 200_000:
            raise ErrorUsuario("La guía es demasiado grande")
        respaldar(c, p)
        guardar_texto(p, texto)
    if "marca" in d:
        p = m.ruta(c, "marca")
        if not p:
            raise ErrorUsuario("Este motor no tiene marca.json")
        try:
            obj = json.loads(d["marca"])
        except ValueError as e:
            raise ErrorUsuario(f"JSON no válido: {e}")
        errores = m._validar_marca(obj)
        if errores:
            raise ErrorUsuario("\n".join(errores))
        respaldar(c, p)
        guardar_json(p, obj)


def respaldar(c, p):
    """Copia el archivo, si existe, a _editor/respaldos antes de cambiarlo."""
    if p and os.path.isfile(p):
        destino = os.path.join(c["ruta"], "_editor", "respaldos", f"{ahora().replace(':', '').replace(' ', '_')}_{os.path.basename(p)}")
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        shutil.copy2(p, libre(destino))


def anotar_regla(alm, c, regla):
    """Añade una corrección aprendida a la guía de estilo, con fecha."""
    regla = " ".join(str(regla).split())[:600]
    if not regla:
        raise ErrorUsuario("La regla está vacía")
    m = alm.motor(c)
    p = m.ruta(c, "reglas")
    texto = leer_texto(p, "") or "# Guía de estilo\n"
    if "## Aprendido en cada reel" not in texto:
        texto = texto.rstrip() + "\n\n## Aprendido en cada reel\n"
    respaldar(c, p)
    guardar_texto(p, texto.rstrip() + f"\n- {hoy()}: {regla}\n")


DESTINOS = {"toma": ("tomas", EXT_VIDEO), "musica": ("musica", EXT_AUDIO), "logo": (None, IMAGENES),
            "lut": (None, (".cube",)), "imagen": (None, (".png", ".jpg", ".jpeg", ".webp")),
            "tipografia": (None, (".ttf", ".otf", ".ttc"))}
SUBCARPETAS = {"logo": "logos", "lut": "lut", "imagen": "imagenes", "tipografia": "tipografias"}


def destino_subida(alm, c, destino, nombre):
    """Ruta final (libre) para un archivo que se sube a la carpeta del cliente."""
    if destino not in DESTINOS:
        raise ErrorUsuario("Destino no válido")
    clave, extensiones = DESTINOS[destino]
    nombre = nombre_seguro(nombre)
    if not nombre.lower().endswith(extensiones):
        raise ErrorUsuario(f"Tipo de archivo no admitido aquí. Se admite: {', '.join(extensiones)}")
    m = alm.motor(c)
    carpeta = m.ruta(c, clave) if clave else capas.carpeta_cliente(c, m, SUBCARPETAS[destino])
    if not carpeta or not dentro(c["ruta"], carpeta):
        raise ErrorUsuario("Carpeta de destino no válida")
    os.makedirs(carpeta, exist_ok=True)
    return libre(os.path.join(carpeta, nombre))


def archivo_cliente(c, relativa):
    """Para mostrar logos: solo imágenes y audio dentro de la carpeta del cliente."""
    p = confinar(c["ruta"], relativa)
    if not (os.path.isfile(p) and p.lower().endswith(IMAGENES + EXT_AUDIO)):
        raise ErrorUsuario("No existe", 404)
    return p


def referencias_previas(alm, c):
    """Videos de referencia que ya estaban en la carpeta del cliente (p. ej. «Mi estilo/referencias»)."""
    m = alm.motor(c)
    p = m.ruta(c, "referencias_previas") if (c.get("mapa") or {}).get("referencias_previas") else None
    return [f"{c['mapa']['referencias_previas']}/{n}" for n in listar(p, EXT_VIDEO + IMAGENES + (".pdf", ".docx", ".txt", ".md"))] if p else []
