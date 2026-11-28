"""Imágenes generadas con IA (Codex): el pedido, las reglas de contenido y dónde se guardan.

Cada imagen queda anotada en un «ORIGEN.md» junto a ella.
"""
import os
import threading

from ..util import ErrorUsuario, correr, guardar_texto, hoy, leer_texto, libre, slug
from . import capas

# forma de la imagen según dónde va (la portada y el punto de un carrusel usan una franja horizontal)
PROPORCIONES = {"portada": "horizontal 3:2", "punto": "horizontal 2:1", "video": "vertical 9:16"}
REGLAS = (
    "No escribas texto, letras, números ni logotipos dentro de la imagen.",
    "No representes a personas reales ni marcas, personajes u obras existentes.",
    "La imagen no puede parecer un paciente real, el resultado de un tratamiento ni un «antes y después». Si el tema es de "
    "salud o estética, usa ilustraciones, objetos o escenas que no puedan confundirse con un caso real.",
    "No muestres datos ni cifras.",
)
LARGO = 1500
_CANDADO = threading.Lock()


def pedido(descripcion, donde, estilo="", referencia=False):
    descripcion = " ".join(str(descripcion).split())
    if not descripcion:
        raise ErrorUsuario("Describe qué debe mostrar la imagen")
    if len(descripcion) > LARGO:
        raise ErrorUsuario(f"La descripción admite {LARGO} caracteres")
    partes = [f"$imagegen {descripcion}", f"Formato {PROPORCIONES[donde]}."]
    if estilo.strip():
        partes.append(f"Estilo visual de la marca: {' '.join(estilo.split())[:LARGO]}")
    if referencia:
        partes.append("Usa la imagen adjunta solo como referencia de estilo y color.")
    partes += REGLAS
    partes.append("Genera una sola imagen y guárdala como imagen.png en la carpeta actual. No hagas nada más.")
    return "\n".join(partes)


def convertir(medios, origen, destino):
    """La vuelve a escribir como PNG: así se comprueba que de verdad es una imagen."""
    if os.path.getsize(origen) > 40_000_000:
        raise ErrorUsuario("La imagen generada es demasiado grande")
    r = medios.correr(["-v", "error", "-y", "-i", origen, "-frames:v", "1", "-vf", "scale='min(2048,iw)':-2", destino],
                      timeout=90)
    if r.returncode != 0 or not os.path.isfile(destino):
        raise ErrorUsuario("Lo que devolvió Codex no es una imagen válida")


def carpeta_video(cliente, reel):
    partes = ("graficos", "recursos", "ia") if cliente["motor"] == "codex" else ("recursos", "ia")
    return os.path.join(reel, *partes)


def guardar(cliente, motor, origen, descripcion, reel=None):
    """Copia la imagen aceptada a la carpeta del cliente (o del video) sin pisar nada y la anota. Devuelve su ruta
    relativa a la carpeta del video, o del cliente si es para carruseles."""
    carpeta = carpeta_video(cliente, reel) if reel else capas.carpeta_cliente(cliente, motor, "imagenes")
    with _CANDADO:
        os.makedirs(carpeta, exist_ok=True)
        destino = libre(os.path.join(carpeta, f"ia-{slug(descripcion)[:40].strip('-')}.png"))
        with open(origen, "rb") as f, open(destino, "xb") as g:
            g.write(f.read())
        registro = os.path.join(carpeta, "ORIGEN.md")
        previo = leer_texto(registro) or "# Origen de las imágenes\n\n"
        limpio = " ".join(str(descripcion).split())
        guardar_texto(registro, previo + f"- `{os.path.basename(destino)}` · generada con Codex · {hoy()} · {limpio}\n")
    return os.path.relpath(destino, reel or cliente["ruta"]).replace("\\", "/")
