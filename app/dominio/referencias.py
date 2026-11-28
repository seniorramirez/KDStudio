"""Referencias de un cliente: videos (con anotaciones por fotograma), imágenes y documentos."""
import os
import shutil
import threading

from ..util import ErrorUsuario, ahora, confinar, guardar_json, leer_json, nombre_seguro, nuevo_id
from . import notas

_CANDADO = threading.RLock()
TIPOS = {"video": (".mp4", ".mov", ".m4v", ".webm", ".mkv"), "imagen": (".png", ".jpg", ".jpeg", ".webp"),
         "pdf": (".pdf",), "docx": (".docx",), "texto": (".txt", ".md", ".json", ".csv", ".html", ".srt")}
CATEGORIAS = ("transicion", "texto", "zoom", "color", "sonido", "ritmo", "grafico", "composicion", "otro")
DECISIONES = ("tomar", "no_tomar")


def carpeta(cliente, rid=None):
    base = os.path.join(cliente["ruta"], "_editor", "referencias")
    if rid is None:
        return base
    if not (rid.startswith("ref_") and rid[4:].isalnum()):
        raise ErrorUsuario("Esa referencia no existe", 404)
    return os.path.join(base, rid)


def tipo_de(nombre):
    ext = os.path.splitext(nombre)[1].lower()
    for t, e in TIPOS.items():
        if ext in e:
            return t
    raise ErrorUsuario("Tipo de referencia no admitido. Sube video, imagen, PDF, Word o texto.")


def listar(cliente):
    out = []
    try:
        ids = os.listdir(carpeta(cliente))
    except OSError:
        return out
    for rid in ids:
        r = leer_json(os.path.join(carpeta(cliente), rid, "ref.json"))
        if r and rid.startswith("ref_"):
            anot = anotaciones(cliente, rid)
            out.append({**r, "anotaciones": len(anot), "medio": f"r:{cliente['id']}:{rid}" if r["tipo"] == "video" and r["estado"] == "lista" else None})
    return sorted(out, key=lambda r: r["creado"], reverse=True)


def leer(cliente, rid):
    r = leer_json(os.path.join(carpeta(cliente, rid), "ref.json"))
    if not r:
        raise ErrorUsuario("Esa referencia no existe", 404)
    return r


def guardar(cliente, r):
    guardar_json(os.path.join(carpeta(cliente, r["id"]), "ref.json"), r)


def original(cliente, rid):
    d = carpeta(cliente, rid)
    return os.path.join(d, leer(cliente, rid)["archivo"])


def video_de(cliente, rid):
    """El video que se ve en el reproductor: la copia a fps constante cuando ya está preparada."""
    r = leer(cliente, rid)
    if r["tipo"] != "video":
        raise ErrorUsuario("Esa referencia no es un video", 404)
    proxy = os.path.join(carpeta(cliente, rid), "proxy.mp4")
    if r.get("estado") != "lista" or not os.path.isfile(proxy):
        raise ErrorUsuario("La referencia todavía se está preparando", 409)
    return proxy


def nueva(cliente, nombre):
    """Reserva la carpeta de una referencia. Devuelve (ficha, ruta donde escribir el original)."""
    nombre = nombre_seguro(nombre)
    tipo = tipo_de(nombre)
    rid = nuevo_id("ref")
    archivo = "original" + os.path.splitext(nombre)[1].lower()
    d = carpeta(cliente, rid)
    os.makedirs(d, exist_ok=True)
    r = {"id": rid, "nombre": nombre, "tipo": tipo, "archivo": archivo, "creado": ahora(), "estado": "subiendo",
         "nota_general": "", "analisis": None}
    return r, os.path.join(d, archivo)


def copiar_previa(cliente, relativa):
    """Incorpora una referencia que ya estaba en la carpeta del cliente (se copia, el original no se toca)."""
    p = confinar(cliente["ruta"], relativa)
    if not os.path.isfile(p):
        raise ErrorUsuario("No existe ese archivo", 404)
    r, destino = nueva(cliente, os.path.basename(p))
    shutil.copy2(p, destino)
    r.update(estado="preparando", origen=relativa)
    guardar(cliente, r)
    return r


def cambiar(cliente, rid, d):
    with _CANDADO:
        r = leer(cliente, rid)
        if "nombre" in d and str(d["nombre"]).strip():
            r["nombre"] = str(d["nombre"]).strip()[:120]
        if "nota_general" in d:
            r["nota_general"] = str(d["nota_general"])[:6000]
        guardar(cliente, r)
        return r


def recortar(cliente, rid, recorte):
    """Analizar solo una zona del video (p. ej. un panel de una comparativa). «recorte» = [x, y, ancho, alto] sobre el
    video que se está viendo, o None para volver al completo. Las marcas dibujadas se trasladan; las capturas se descartan."""
    with _CANDADO:
        r = leer(cliente, rid)
        if r["tipo"] != "video":
            raise ErrorUsuario("Solo se pueden recortar videos")
        antes = r.get("recorte") or [0, 0, 1, 1]
        if recorte is None:
            nuevo = None
        else:
            try:
                x, y, w, h = (float(v) for v in recorte)
            except (TypeError, ValueError):
                raise ErrorUsuario("Zona no válida")
            if not (0 <= x < 1 and 0 <= y < 1 and 0.1 <= w <= 1 and 0.1 <= h <= 1):
                raise ErrorUsuario("Marca una zona más grande")
            w, h = min(w, 1 - x), min(h, 1 - y)
            # la zona se marcó sobre lo que se veía, que quizá ya estaba recortado
            nuevo = [round(antes[0] + x * antes[2], 4), round(antes[1] + y * antes[3], 4), round(w * antes[2], 4),
                     round(h * antes[3], 4)]
        destino = nuevo or [0, 0, 1, 1]
        lista = anotaciones(cliente, rid)
        for a in lista:
            formas = []
            for fo in a.get("formas") or []:
                pares = [(fo["c"][0], fo["c"][1])]
                if fo["tipo"] == "flecha":
                    pares.append((fo["c"][2], fo["c"][3]))
                movidos = [((antes[0] + px * antes[2] - destino[0]) / destino[2], (antes[1] + py * antes[3] - destino[1]) / destino[3])
                           for px, py in pares]
                if not all(-0.001 <= v <= 1.001 for p in movidos for v in p):
                    continue
                c = [v for p in movidos for v in p]
                if fo["tipo"] == "caja":
                    c += [min(1, fo["c"][2] * antes[2] / destino[2]), min(1, fo["c"][3] * antes[3] / destino[3])]
                formas.append({"tipo": fo["tipo"], "c": [round(max(0, min(1, v)), 4) for v in c]})
            a.update(formas=formas, captura=None)
        if lista:
            guardar_json(os.path.join(carpeta(cliente, rid), "anotaciones.json"), lista)
        r.update(recorte=nuevo, estado="preparando")
        guardar(cliente, r)
        return r


def borrar(cliente, rid):
    """La aparta a _editor/papelera; no se destruye."""
    d = carpeta(cliente, rid)
    leer(cliente, rid)
    destino = os.path.join(cliente["ruta"], "_editor", "papelera", rid)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    shutil.move(d, destino)


# ---------- anotaciones
def anotaciones(cliente, rid):
    return leer_json(os.path.join(carpeta(cliente, rid), "anotaciones.json"), []) or []


def anotar(cliente, rid, d, aid=None):
    texto = str(d.get("texto", "")).strip()
    if d.get("decision") not in DECISIONES or d.get("categoria") not in CATEGORIAS or not texto:
        raise ErrorUsuario("Indica si se toma o no, la categoría y una explicación")
    try:
        t0, t1 = sorted((max(0.0, float(d["t0"])), max(0.0, float(d["t1"]))))
    except (KeyError, TypeError, ValueError):
        raise ErrorUsuario("Marca el tramo del efecto")
    with _CANDADO:
        leer(cliente, rid)
        lista = anotaciones(cliente, rid)
        if aid is None:
            n = max([int(x["id"][1:]) for x in lista] + [0]) + 1
            a = {"id": f"a{n}", "captura": None}
            lista.append(a)
        else:
            a = next((x for x in lista if x["id"] == aid), None)
            if not a:
                raise ErrorUsuario("Esa anotación no existe", 404)
        a.update(t0=round(t0, 3), t1=round(t1, 3), decision=d["decision"], categoria=d["categoria"], texto=texto[:4000],
                 formas=notas.validar_formas(d.get("formas")), creado=a.get("creado") or ahora())
        cap = f"{a['id']}.jpg"
        if notas.guardar_captura(os.path.join(carpeta(cliente, rid), "capturas", cap), d.get("captura")):
            a["captura"] = cap
        lista.sort(key=lambda x: x["t0"])
        guardar_json(os.path.join(carpeta(cliente, rid), "anotaciones.json"), lista)
        return a


def borrar_anotacion(cliente, rid, aid):
    with _CANDADO:
        lista = anotaciones(cliente, rid)
        nueva_lista = [x for x in lista if x["id"] != aid]
        if len(nueva_lista) == len(lista):
            raise ErrorUsuario("Esa anotación no existe", 404)
        guardar_json(os.path.join(carpeta(cliente, rid), "anotaciones.json"), nueva_lista)


def ruta_captura(cliente, rid, nombre):
    if not (nombre.startswith("a") and nombre.endswith(".jpg") and nombre[1:-4].isdigit()):
        raise ErrorUsuario("No existe", 404)
    p = os.path.join(carpeta(cliente, rid), "capturas", nombre)
    if not os.path.isfile(p):
        raise ErrorUsuario("No existe", 404)
    return p
