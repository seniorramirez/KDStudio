"""Los carruseles de un cliente: borrador, láminas generadas por versiones y aprobación.

<cliente>/Carruseles/<fecha · título>/
  carrusel.json   el borrador y la lista de versiones
  v001/01.jpg…    cada versión generada; nunca se cambia ni se sobrescribe
Aprobar señala una versión. Seguir editando no la toca: genera otra.
"""
import base64
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import uuid
import zipfile

from ..util import ErrorUsuario, ahora, correr, dentro, guardar_json, hoy, huella, leer_json, nombre_seguro, nuevo_id, slug
from . import capas, clientes, kit, perfil

RENDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "medios", "carrusel_render.py")
FORMATOS = {"4x5": {"nombre": "Vertical 4:5 (1080×1350)", "ancho": 1080, "alto": 1350},
            "1x1": {"nombre": "Cuadrado (1080×1080)", "ancho": 1080, "alto": 1080}}
FONDOS = ("fondo", "secundario", "acento")
MINIMO, MAXIMO = 2, 10          # láminas para poder generar
TOPE = 20                       # láminas que admite un borrador
DESCRIPCION, ETIQUETAS = 2200, 30        # límites de Instagram
_CANDADO = threading.RLock()


def _campo(cid, nombre, maximo, tipo="texto", obligatorio=False):
    return {"id": cid, "nombre": nombre, "tipo": tipo, "maximo": maximo, "obligatorio": obligatorio}


PLANTILLAS = [
    {"id": "portada", "nombre": "Portada", "imagen": True, "campos": [
        _campo("titulo", "Título", 90, "largo", True), _campo("subtitulo", "Subtítulo", 160, "largo")]},
    {"id": "punto", "nombre": "Punto", "imagen": True, "campos": [
        _campo("numero", "Número", 4), _campo("titulo", "Título", 80, "largo", True), _campo("texto", "Texto", 320, "largo")]},
    {"id": "lista", "nombre": "Lista", "imagen": False, "campos": [
        _campo("titulo", "Título", 80, "largo", True), _campo("elementos", "Elementos (de 2 a 6, uno por línea)", 90, "lista", True)]},
    {"id": "cierre", "nombre": "Cierre", "imagen": False, "campos": [
        _campo("titulo", "Título", 80, "largo", True), _campo("texto", "Texto", 200, "largo"),
        _campo("llamada", "Botón («Escríbenos»)", 32)]},
]
_PLANTILLA = {p["id"]: p for p in PLANTILLAS}
CONTENIDO = ("formato", "laminas", "descripcion", "etiquetas")
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")


# ---------------------------------------------------------------- borrador
def _cadena(v, nombre, tope=2000):
    if v is None:
        return ""
    if not isinstance(v, str) or len(v) > tope:
        raise ErrorUsuario(f"«{nombre}» no es un texto válido o es demasiado largo")
    return v.replace("\r\n", "\n")


def normal(d):
    """El contenido con la forma correcta. Admite borradores a medias: lo que falte se señala al revisar."""
    if not isinstance(d, dict) or d.get("formato") not in FORMATOS:
        raise ErrorUsuario("Formato de carrusel no válido")
    laminas = d.get("laminas")
    if not isinstance(laminas, list) or not 1 <= len(laminas) <= TOPE:
        raise ErrorUsuario(f"Un carrusel tiene de 1 a {TOPE} láminas")
    out = []
    for x in laminas:
        p = _PLANTILLA.get(x.get("plantilla")) if isinstance(x, dict) else None
        if not p:
            raise ErrorUsuario("Hay una lámina con una plantilla desconocida")
        validas = {c["id"] for c in p["campos"]} | {"plantilla", "fondo", "alt"} | ({"imagen"} if p["imagen"] else set())
        if set(x) - validas:
            raise ErrorUsuario(f"La plantilla «{p['nombre']}» no tiene: {', '.join(sorted(set(x) - validas))}")
        fondo = x.get("fondo") or "fondo"
        if fondo not in FONDOS:
            raise ErrorUsuario("Fondo desconocido")
        n = {"plantilla": p["id"], "fondo": fondo}
        for c in p["campos"]:
            if c["tipo"] == "lista":
                v = x.get(c["id"]) or []
                if not isinstance(v, list) or len(v) > 12:
                    raise ErrorUsuario(f"«{c['nombre']}» debe ser una lista corta")
                n[c["id"]] = [_cadena(e, c["nombre"], 600) for e in v]
            else:
                n[c["id"]] = _cadena(x.get(c["id"]), c["nombre"])
        if p["imagen"]:
            n["imagen"] = _cadena(x.get("imagen"), "Imagen", 400)
        n["alt"] = _cadena(x.get("alt"), "Texto alternativo", 600)
        out.append(n)
    etiquetas = d.get("etiquetas") or []
    if not isinstance(etiquetas, list) or len(etiquetas) > 60:
        raise ErrorUsuario("Demasiadas etiquetas")
    return {"formato": d["formato"], "laminas": out, "descripcion": _cadena(d.get("descripcion"), "Descripción", 5000),
            "etiquetas": [e for e in (_cadena(x, "Etiqueta", 120).strip().lstrip("#") for x in etiquetas) if e]}


def contenido(ficha):
    return {k: ficha[k] for k in CONTENIDO}


def desde_claude(datos, formato):
    """El contenido a partir de la respuesta de Claude: de cada lámina se toma solo lo que su plantilla admite."""
    laminas = []
    for x in datos.get("laminas") or []:
        p = _PLANTILLA.get(x.get("plantilla")) if isinstance(x, dict) else None
        if not p:
            raise ErrorUsuario("Hay una lámina con una plantilla desconocida")
        n = {"plantilla": p["id"], "fondo": x.get("fondo") or "fondo", "alt": x.get("alt") or ""}
        for c in p["campos"]:
            n[c["id"]] = x.get(c["id"]) or ([] if c["tipo"] == "lista" else "")
        if p["imagen"]:
            n["imagen"] = x.get("imagen") or ""
        laminas.append(n)
    return normal({"formato": formato, "laminas": laminas, "descripcion": datos.get("descripcion") or "",
                   "etiquetas": datos.get("etiquetas") or []})


def afirmaciones(lista, laminas):
    """Lo que Claude marca como «a verificar»: [{lamina (0 = la descripción), afirmacion, motivo}]."""
    out = []
    for x in lista or []:
        if not isinstance(x, dict) or not str(x.get("afirmacion") or "").strip():
            continue
        n = x.get("lamina")
        out.append({"lamina": n if isinstance(n, int) and 1 <= n <= laminas else 0,
                    "afirmacion": str(x["afirmacion"]).strip()[:400], "motivo": str(x.get("motivo") or "").strip()[:300]})
    return out[:30]


def _textos(lamina):
    """Lo que se ve escrito en una lámina."""
    p = _PLANTILLA[lamina["plantilla"]]
    out = []
    for c in p["campos"]:
        v = lamina.get(c["id"])
        out += v if c["tipo"] == "lista" else [v]
    return [t for t in out if t and t.strip()]


def revisar(alm, cliente, d, con_imagenes=True):
    """{errores, avisos}; cada uno {lamina: número desde 1 o None, texto}. Con errores no se genera ni se aprueba."""
    errores, avisos = [], []
    respuestas = perfil.leer(cliente)["respuestas"]
    prohibidas = perfil.vetadas(respuestas)
    maximo_palabras = respuestas.get("ritmo", {}).get("palabras")
    marca, guardada = kit.leer(cliente)
    imagenes = set(clientes.imagenes(alm, cliente)) if con_imagenes else None

    def mal(texto, n=None):
        errores.append({"lamina": n, "texto": texto})

    def ojo(texto, n=None):
        avisos.append({"lamina": n, "texto": texto})

    def vetadas(texto, n):
        for original in prohibidas(texto):
            mal(f"Usa «{original}», que está en las palabras prohibidas del perfil", n)

    total = len(d["laminas"])
    if not MINIMO <= total <= MAXIMO:
        mal(f"El carrusel debe tener de {MINIMO} a {MAXIMO} láminas (tiene {total})")
    for n, lamina in enumerate(d["laminas"], 1):
        p = _PLANTILLA[lamina["plantilla"]]
        for c in p["campos"]:
            v = lamina.get(c["id"])
            if c["tipo"] == "lista":
                elementos = [e for e in v if e.strip()]
                if not 2 <= len(elementos) <= 6:
                    mal("La lista necesita de 2 a 6 elementos", n)
                if any(len(e.strip()) > c["maximo"] for e in elementos):
                    mal(f"Cada elemento de la lista admite {c['maximo']} caracteres", n)
            elif c["obligatorio"] and not v.strip():
                mal(f"Falta «{c['nombre']}»", n)
            elif len(v.strip()) > c["maximo"]:
                mal(f"«{c['nombre']}» tiene {len(v.strip())} caracteres; admite {c['maximo']}", n)
        visto = "\n".join(_textos(lamina))
        if EMOJI.search(visto):
            mal("Los emojis no se pueden dibujar en las láminas: déjalos para la descripción", n)
        if visto.count("*") % 2:
            ojo("Hay un asterisco sin pareja: pon la palabra destacada entre dos", n)
        vetadas(visto + "\n" + lamina["alt"], n)
        cuantas = len(re.findall(r"\w+", visto))
        if maximo_palabras and cuantas > maximo_palabras:
            ojo(f"Tiene {cuantas} palabras; el perfil pide como mucho {maximo_palabras}", n)
        if imagenes is not None and lamina.get("imagen") and lamina["imagen"] not in imagenes:
            mal("La imagen ya no está en la carpeta del cliente", n)
        c = _colores(marca["colores"], lamina["fondo"])
        if kit.contraste(c["tinta"], c["fondo"]) < 4.5:
            ojo("El texto se lee mal sobre este fondo: cambia el fondo o los colores de la marca", n)
    for e in d["etiquetas"]:
        if not re.fullmatch(r"\w{1,100}", e):
            mal(f"La etiqueta «{e}» solo puede llevar letras, números y guiones bajos")
    if len(d["etiquetas"]) > ETIQUETAS:
        mal(f"Instagram admite {ETIQUETAS} etiquetas como mucho")
    publicacion = texto_publicacion(d)
    if len(publicacion) > DESCRIPCION:
        mal(f"La descripción con sus etiquetas tiene {len(publicacion)} caracteres; Instagram admite {DESCRIPCION}")
    vetadas(publicacion, None)
    if not d["descripcion"].strip():
        ojo("Todavía no tiene descripción para publicar")
    if not guardada:
        ojo("El kit de marca está sin guardar (pestaña «Marca»): se usan colores neutros")
    return {"errores": errores, "avisos": avisos}


def texto_publicacion(d):
    etiquetas = " ".join("#" + e for e in d["etiquetas"])
    return "\n\n".join(x for x in (d["descripcion"].strip(), etiquetas) if x)


# ---------------------------------------------------------------- dibujo
def _colores(colores, rol):
    fondo = colores[rol]
    mejor = lambda sobre: max((colores["fondo"], colores["texto"]), key=lambda c: kit.contraste(c, sobre))
    if rol == "acento":                 # sobre el acento no se puede destacar con el acento: manda la tinta
        tinta = mejor(fondo)
        return {"fondo": fondo, "tinta": tinta, "acento": tinta, "sobre_acento": mejor(tinta)}
    tinta = colores["texto"]
    acento = colores["acento"] if kit.contraste(colores["acento"], fondo) >= 2 else tinta
    return {"fondo": fondo, "tinta": tinta, "acento": acento, "sobre_acento": mejor(acento)}


def _letras(alm, cliente, marca):
    motor = alm.motor(cliente)

    def primera(*nombres):
        return next(filter(None, (capas.buscar_fuente(cliente, motor, n) for n in nombres if n)), None)

    return {"titulos": primera(marca["fuentes"]["titulos"]) or capas.fuente_por_defecto(cliente, motor),
            "cuerpo": primera(marca["fuentes"]["cuerpo"], "Montserrat-Regular", "segoeui", "arial", "Arial", "DejaVuSans")
            or capas.fuente_por_defecto(cliente, motor)}


def _dibujar(alm, cliente, d, carpeta, marca, reducir=1, calidad=92):
    """Genera los JPEG en «carpeta». Devuelve [{archivo, cabe}]."""
    imagenes = set(clientes.imagenes(alm, cliente))
    logo = marca["logo"]
    logo = os.path.join(cliente["ruta"], logo) if logo in clientes.logos(alm, cliente) and not logo.lower().endswith(".svg") else None
    laminas = []
    for x in d["laminas"]:
        imagen = x.get("imagen")
        laminas.append({**x, "colores": _colores(marca["colores"], x["fondo"]),
                        "imagen": os.path.join(cliente["ruta"], imagen) if imagen in imagenes and not imagen.lower().endswith(".svg")
                        else None})
    f = FORMATOS[d["formato"]]
    esp = {"ancho": f["ancho"], "alto": f["alto"], "reducir": reducir, "calidad": calidad, "carpeta": carpeta, "logo": logo,
           "fuentes": _letras(alm, cliente, marca), "firma": marca["firma"]["usuario"] or marca["firma"]["nombre"],
           "laminas": laminas}
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, "_especificacion.json")
    guardar_json(ruta, esp)
    try:
        r = correr([alm.motor(cliente).python, RENDER, ruta], text=True, encoding="utf-8", errors="replace", env=alm.h.env(),
                   timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ErrorUsuario(f"No pude dibujar las láminas: {e}")
    finally:
        if os.path.isfile(ruta):
            os.remove(ruta)
    try:
        if r.returncode != 0:
            raise ValueError
        return json.loads(r.stdout.strip().splitlines()[-1])["laminas"]
    except (ValueError, KeyError, IndexError):
        raise ErrorUsuario("No pude dibujar las láminas:\n" + (r.stderr or r.stdout)[-800:])


def _no_caben(hechas):
    return [{"lamina": i, "texto": "El texto no cabe: acórtalo"} for i, x in enumerate(hechas, 1) if not x["cabe"]]


# ---------------------------------------------------------------- archivos
def raiz(cliente):
    return os.path.join(cliente["ruta"], "Carruseles")


def _todos(cliente):
    try:
        nombres = os.listdir(raiz(cliente))
    except OSError:
        return
    for n in nombres:
        carpeta = os.path.join(raiz(cliente), n)
        ficha = leer_json(os.path.join(carpeta, "carrusel.json"))
        if isinstance(ficha, dict) and re.fullmatch(r"car_[0-9a-f]{10}", str(ficha.get("id"))) and dentro(cliente["ruta"], carpeta):
            yield carpeta, ficha


def buscar(cliente, kid):
    """(carpeta, ficha)."""
    for carpeta, ficha in _todos(cliente):
        if ficha["id"] == kid:
            return carpeta, ficha
    raise ErrorUsuario("Ese carrusel no existe", 404)


def _guardar(carpeta, ficha):
    ficha["actualizado"] = ahora()
    guardar_json(os.path.join(carpeta, "carrusel.json"), ficha)


def fichas(cliente):
    """{id: ficha} de todos los carruseles del cliente."""
    return {f["id"]: f for _, f in _todos(cliente)}


def aprobada(carpeta, ficha):
    """La versión aprobada, comprobando que sus imágenes sean las que se aprobaron."""
    marca = ficha.get("aprobada")
    if not marca:
        raise ErrorUsuario("Primero aprueba una versión del carrusel (pestaña «Versiones»)", 409)
    v = _version(ficha, marca["version"])
    if v["huellas"] != marca["huellas"] or not _intacta(carpeta, v):
        raise ErrorUsuario("Las imágenes aprobadas cambiaron o faltan: genera una versión nueva y apruébala", 409)
    return v


def paquete(cliente, kid):
    """(nombre, bytes) de un .zip con lo aprobado, para subirlo a mano: imágenes numeradas y textos."""
    carpeta, ficha = buscar(cliente, kid)
    v = aprobada(carpeta, ficha)
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as z:
        for i, archivo in enumerate(v["archivos"], 1):
            z.write(os.path.join(carpeta, archivo), f"{i:02d}.jpg")
        z.writestr("descripcion.txt", texto_publicacion(v["contenido"]) + "\n")
        alternativos = [f"{i:02d}.jpg: {x['alt'].strip()}" for i, x in enumerate(v["contenido"]["laminas"], 1) if x["alt"].strip()]
        if alternativos:
            z.writestr("textos-alternativos.txt", "\n".join(alternativos) + "\n")
    return f"{slug(ficha['titulo'])}-v{v['n']}.zip", memoria.getvalue()


def estado(ficha):
    """borrador (sin generar) · por_aprobar · aprobado · aprobado_con_cambios; «sin_generar» si el borrador va por delante."""
    versiones = ficha["versiones"]
    if not versiones:
        return {"estado": "borrador", "sin_generar": True}
    sin_generar = contenido(ficha) != versiones[-1]["contenido"]
    aprobada = ficha.get("aprobada")
    if not aprobada:
        return {"estado": "por_aprobar", "sin_generar": sin_generar}
    al_dia = aprobada["version"] == versiones[-1]["n"] and not sin_generar
    return {"estado": "aprobado" if al_dia else "aprobado_con_cambios", "sin_generar": sin_generar}


def listar(cliente):
    out = []
    for _, f in _todos(cliente):
        mostrar = (f.get("aprobada") or {}).get("version") or (f["versiones"][-1]["n"] if f["versiones"] else None)
        out.append({"id": f["id"], "titulo": f["titulo"], "formato": f["formato"], "laminas": len(f["laminas"]),
                    "creado": f["creado"], "actualizado": f["actualizado"], "portada": mostrar, **estado(f)})
    return sorted(out, key=lambda x: x["actualizado"], reverse=True)


def crear(cliente, titulo, formato="4x5", d=None, verificar=()):
    """Un carrusel nuevo: con el esqueleto de tres láminas o con el contenido «d» ya preparado."""
    titulo = " ".join(str(titulo or "").split())[:80]
    if not titulo:
        raise ErrorUsuario("Ponle un título al carrusel")
    if formato not in FORMATOS:
        raise ErrorUsuario("Formato desconocido")
    base = normal(d or {"formato": formato, "laminas": [
        {"plantilla": "portada", "titulo": titulo}, {"plantilla": "punto", "numero": "01"}, {"plantilla": "cierre"}]})
    with _CANDADO:
        nombre = nombre_seguro(f"{hoy()} · {titulo.lower()}", 90)
        carpeta, n = os.path.join(raiz(cliente), nombre), 2
        while os.path.exists(carpeta):
            carpeta, n = os.path.join(raiz(cliente), f"{nombre} ({n})"), n + 1
        ficha = {"esquema": 1, "id": nuevo_id("car"), "titulo": titulo, "creado": ahora(), **base, "versiones": [],
                 "aprobada": None, "rev": 0, "verificar": list(verificar), "anterior": None}
        os.makedirs(carpeta)
        _guardar(carpeta, ficha)
    return ficha


def _al_dia(ficha, rev):
    if rev is not None and rev != ficha.get("rev", 0):
        raise ErrorUsuario("El carrusel cambió en otro sitio: recarga la página antes de seguir editando", 409)


def guardar(cliente, kid, d):
    """Guarda el borrador (y el título, si viene). Las versiones generadas no se tocan. «rev» (opcional) es la que se
    estaba editando: si ya no es la última, no se pisa."""
    nuevo = normal(d)
    with _CANDADO:
        carpeta, ficha = buscar(cliente, kid)
        _al_dia(ficha, d.get("rev"))
        titulo = " ".join(str(d.get("titulo") or "").split())[:80]
        ficha.update(nuevo, titulo=titulo or ficha["titulo"], rev=ficha.get("rev", 0) + 1)
        _guardar(carpeta, ficha)
    return ficha


def aplicar(cliente, kid, d, verificar, rev):
    """Un cambio hecho por Claude sobre el borrador «rev». Se guarda lo anterior para poder volver."""
    nuevo = normal(d)
    with _CANDADO:
        carpeta, ficha = buscar(cliente, kid)
        if rev != ficha.get("rev", 0):
            raise ErrorUsuario("El carrusel cambió mientras Claude trabajaba. No se aplicó nada; haz el pedido de nuevo.", 409)
        ficha["anterior"] = {"contenido": contenido(ficha), "verificar": ficha.get("verificar", [])}
        ficha.update(nuevo, verificar=list(verificar), rev=ficha.get("rev", 0) + 1)
        _guardar(carpeta, ficha)
    return ficha


def volver(cliente, kid):
    """Recupera el borrador de antes del último cambio de Claude."""
    with _CANDADO:
        carpeta, ficha = buscar(cliente, kid)
        previo = ficha.get("anterior")
        if not previo:
            raise ErrorUsuario("No hay ningún cambio de Claude que deshacer", 409)
        ficha.update(previo["contenido"], verificar=previo["verificar"], anterior=None, rev=ficha.get("rev", 0) + 1)
        _guardar(carpeta, ficha)
    return ficha


def poner_imagen(cliente, kid, i, era, archivo):
    """Pone «archivo» en la lámina «i» si sigue siendo la que se pidió ([plantilla, título]). Devuelve si se puso."""
    with _CANDADO:
        try:
            carpeta, ficha = buscar(cliente, kid)
        except ErrorUsuario:
            return False
        if i >= len(ficha["laminas"]) or [ficha["laminas"][i]["plantilla"], ficha["laminas"][i].get("titulo", "")] != era:
            return False
        ficha["laminas"][i]["imagen"] = archivo
        ficha["rev"] = ficha.get("rev", 0) + 1
        _guardar(carpeta, ficha)
    return True


def vista(alm, cliente, kid, d):
    """El borrador dibujado a media resolución, como «data:image/jpeg», con lo que haya que corregir."""
    buscar(cliente, kid)
    d = normal(d)
    revision, imagenes = _probar(alm, cliente, d)
    return {"imagenes": imagenes, "revision": revision}


def comprobar(alm, cliente, d):
    """La revisión completa de un contenido, incluido si algún texto no cabe al dibujarlo."""
    return _probar(alm, cliente, d)[0]


def _probar(alm, cliente, d):
    revision = revisar(alm, cliente, d)
    os.makedirs(alm.cache, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="carrusel-", dir=alm.cache)
    try:
        hechas = _dibujar(alm, cliente, d, tmp, kit.leer(cliente)[0], reducir=0.5, calidad=82)
        imagenes = []
        for x in hechas:
            with open(os.path.join(tmp, x["archivo"]), "rb") as f:
                imagenes.append("data:image/jpeg;base64," + base64.b64encode(f.read()).decode())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    revision["errores"] += _no_caben(hechas)
    return revision, imagenes


def _intacta(carpeta, version):
    return all(huella(os.path.join(carpeta, a)) == h for a, h in zip(version["archivos"], version["huellas"]))


def generar(alm, cliente, kid):
    """Una versión nueva con las imágenes finales. Si nada cambió desde la última, devuelve esa."""
    with _CANDADO:
        carpeta, ficha = buscar(cliente, kid)
        d = contenido(ficha)
        errores = revisar(alm, cliente, d)["errores"]
        if errores:
            raise ErrorUsuario(_resumen(errores))
        marca = kit.leer(cliente)[0]
        verificar = ficha.get("verificar", [])
        ultima = ficha["versiones"][-1] if ficha["versiones"] else None
        if ultima and ultima["contenido"] == d and ultima["kit"] == marca and ultima.get("verificar", []) == verificar \
                and _intacta(carpeta, ultima):
            return ficha
        n = (ultima["n"] if ultima else 0) + 1
        while os.path.exists(os.path.join(carpeta, f"v{n:03d}")):
            n += 1                                  # restos de otra vez: no se pisan
        tmp = os.path.join(carpeta, f"_generando-{uuid.uuid4().hex[:8]}")
        try:
            hechas = _dibujar(alm, cliente, d, tmp, marca)
            if _no_caben(hechas):
                raise ErrorUsuario(_resumen(_no_caben(hechas)))
            os.rename(tmp, os.path.join(carpeta, f"v{n:03d}"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        archivos = [f"v{n:03d}/{x['archivo']}" for x in hechas]
        ficha["versiones"].append({"n": n, "creada": ahora(), "archivos": archivos, "contenido": d, "kit": marca,
                                   "verificar": verificar, "huellas": [huella(os.path.join(carpeta, a)) for a in archivos]})
        _guardar(carpeta, ficha)
    return ficha


def _resumen(errores):
    return "\n".join((f"Lámina {e['lamina']}: " if e["lamina"] else "") + e["texto"] for e in errores[:10])


def _version(ficha, n):
    v = next((x for x in ficha["versiones"] if x["n"] == n), None)
    if not v:
        raise ErrorUsuario("Esa versión no existe", 404)
    return v


def aprobar(alm, cliente, kid, n, revisado, confirmadas=()):
    """«revisado»: quien aprueba confirma que leyó los textos y que no hay datos ni resultados inventados.
    «confirmadas»: los números (desde 0) de las afirmaciones «a verificar» que comprobó; tienen que estar todas."""
    if revisado is not True:
        raise ErrorUsuario("Para aprobar, confirma que revisaste las láminas y la descripción")
    with _CANDADO:
        carpeta, ficha = buscar(cliente, kid)
        v = _version(ficha, n)
        marcadas = {x for x in confirmadas or [] if isinstance(x, int)}
        if set(range(len(v.get("verificar", [])))) - marcadas:
            raise ErrorUsuario("Para aprobar, comprueba y marca cada afirmación señalada")
        if not _intacta(carpeta, v):
            raise ErrorUsuario("Las imágenes de esa versión cambiaron o faltan: genera una versión nueva", 409)
        errores = revisar(alm, cliente, v["contenido"], con_imagenes=False)["errores"]
        if errores:                                    # p. ej. una palabra que se prohibió después de generarla
            raise ErrorUsuario(_resumen(errores))
        ficha["aprobada"] = {"version": n, "fecha": ahora(), "huellas": v["huellas"]}
        _guardar(carpeta, ficha)
    return ficha


def retirar(cliente, kid):
    with _CANDADO:
        carpeta, ficha = buscar(cliente, kid)
        ficha["aprobada"] = None
        _guardar(carpeta, ficha)
    return ficha


def imagen(cliente, kid, n, i):
    """Ruta de la lámina «i» (desde 1) de la versión «n»."""
    carpeta, ficha = buscar(cliente, kid)
    archivos = _version(ficha, n)["archivos"]
    if not 1 <= i <= len(archivos):
        raise ErrorUsuario("Esa lámina no existe", 404)
    p = os.path.join(carpeta, archivos[i - 1])
    if not (os.path.isfile(p) and dentro(carpeta, p)):
        raise ErrorUsuario("Falta la imagen", 404)
    return p


def archivar(cliente, kid):
    """Lo aparta a _editor/papelera; no se destruye."""
    with _CANDADO:
        carpeta, _ = buscar(cliente, kid)
        destino = os.path.join(cliente["ruta"], "_editor", "papelera", f"{kid}-{uuid.uuid4().hex[:4]}")
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        shutil.move(carpeta, destino)
