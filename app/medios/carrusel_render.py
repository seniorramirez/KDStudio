"""Dibuja las láminas de un carrusel.  python carrusel_render.py especificacion.json

La especificación la escribe la aplicación ya revisada:
{ancho, alto, reducir, calidad, carpeta, fuentes: {titulos, cuerpo}, firma, logo,
 laminas: [{plantilla, titulo, …, imagen, colores: {fondo, tinta, acento, sobre_acento}}]}
Escribe 01.jpg, 02.jpg… en «carpeta» y devuelve por la salida {"laminas": [{"archivo", "cabe"}]}.
Todo se dibuja con Pillow: nada de lo escrito entra en una orden del sistema.
"""
import json
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capas_render import cargar_fuente, rgb      # noqa: E402

MARGEN = 96
PIE = 64                    # alto de la firma
AIRE_PIE = 40               # separación entre el contenido y la firma
ESCALAS = (1.0, 0.94, 0.88, 0.82, 0.76, 0.70, 0.64, 0.58)      # se achica la letra hasta que quepa


def palabras(texto):
    """Párrafos de palabras; cada palabra es [(trozo, destacado)]. Lo escrito entre *asteriscos* va en el acento."""
    destacado = False
    out = []
    for parrafo in texto.strip().split("\n"):
        fila = []
        for palabra in parrafo.split():
            trozos = []
            for i, trozo in enumerate(palabra.split("*")):
                if i:
                    destacado = not destacado
                if trozo:
                    trozos.append((trozo, destacado))
            if trozos:
                fila.append(trozos)
        out.append(fila)
    return out


def largo(fuente, palabra):
    return sum(fuente.getlength(t) for t, _ in palabra)


def repartir(texto, fuente, ancho):
    """(líneas, cabe): reparte las palabras sin pasar de «ancho»."""
    filas, cabe, espacio = [], True, fuente.getlength(" ")
    for parrafo in palabras(texto):
        actual, usado = [], 0.0
        for p in parrafo:
            w = largo(fuente, p)
            cabe = cabe and w <= ancho
            if actual and usado + espacio + w > ancho:
                filas.append(actual)
                actual, usado = [], 0.0
            usado += w + (espacio if actual else 0)
            actual.append(p)
        filas.append(actual)
    return filas, cabe


# ---------------------------------------------------------------- piezas que se apilan
class Parrafo:
    def __init__(self, texto, ruta, tam, color, acento, interlinea=1.34):
        self.texto, self.ruta, self.tam, self.color, self.acento, self.interlinea = texto, ruta, tam, color, acento, interlinea

    def medir(self, ancho, escala):
        tam = max(12, round(self.tam * escala))
        self.fuente = cargar_fuente(self.ruta, tam)
        self.filas, cabe = repartir(self.texto, self.fuente, ancho)
        self.linea = round(tam * self.interlinea)
        return self.linea * len(self.filas), cabe

    def dibujar(self, d, x, y, ancho, centrado):
        sube, baja = self.fuente.getmetrics()
        base = y + (self.linea - sube - baja) / 2 + sube
        espacio = self.fuente.getlength(" ")
        for i, fila in enumerate(self.filas):
            total = sum(largo(self.fuente, p) for p in fila) + espacio * max(0, len(fila) - 1)
            cx = x + ((ancho - total) / 2 if centrado else 0)
            for p in fila:
                for trozo, destacado in p:
                    d.text((cx, base + i * self.linea), trozo, font=self.fuente, anchor="ls",
                           fill=rgb(self.acento if destacado else self.color))
                    cx += self.fuente.getlength(trozo)
                cx += espacio


class Hueco:
    def __init__(self, alto):
        self.alto = alto

    def medir(self, ancho, escala):
        self.real = round(self.alto * escala)
        return self.real, True

    def dibujar(self, d, x, y, ancho, centrado):
        pass


class Raya:
    def __init__(self, color):
        self.color = color

    def medir(self, ancho, escala):
        return 14, True

    def dibujar(self, d, x, y, ancho, centrado):
        x += (ancho - 120) / 2 if centrado else 0
        d.rounded_rectangle([x, y, x + 120, y + 14], radius=7, fill=rgb(self.color))


class Lista:
    def __init__(self, elementos, ruta, tam, color, acento):
        self.parrafos = [Parrafo(e, ruta, tam, color, acento, 1.28) for e in elementos]
        self.acento, self.tam = acento, tam

    def medir(self, ancho, escala):
        self.sangria, self.entre = round(58 * escala), round(30 * escala)
        medidas = [p.medir(ancho - self.sangria, escala) for p in self.parrafos]
        self.altos = [a for a, _ in medidas]
        return sum(self.altos) + self.entre * max(0, len(medidas) - 1), all(c for _, c in medidas)

    def dibujar(self, d, x, y, ancho, centrado):
        for p, alto in zip(self.parrafos, self.altos):
            lado = round(p.fuente.size * 0.38)
            arriba = y + (p.linea - lado) / 2
            d.rounded_rectangle([x, arriba, x + lado, arriba + lado], radius=lado // 4, fill=rgb(self.acento))
            p.dibujar(d, x + self.sangria, y, ancho - self.sangria, False)
            y += alto + self.entre


class Boton:
    def __init__(self, texto, ruta, tam, fondo, color):
        self.texto, self.ruta, self.tam, self.fondo, self.color = " ".join(texto.replace("*", "").split()), ruta, tam, fondo, color

    def medir(self, ancho, escala):
        tam = max(12, round(self.tam * escala))
        self.fuente = cargar_fuente(self.ruta, tam)
        self.ancho = self.fuente.getlength(self.texto) + tam * 2
        self.alto = round(tam * 2.3)
        return self.alto, self.ancho <= ancho

    def dibujar(self, d, x, y, ancho, centrado):
        x += (ancho - self.ancho) / 2 if centrado else 0
        d.rounded_rectangle([x, y, x + self.ancho, y + self.alto], radius=self.alto // 2, fill=rgb(self.fondo))
        d.text((x + self.ancho / 2, y + self.alto / 2), self.texto, font=self.fuente, anchor="mm", fill=rgb(self.color))


def apilar(d, piezas, caja, centrado=False):
    """Coloca las piezas una bajo otra, centradas en vertical dentro de «caja». False si ni achicando caben."""
    x0, y0, x1, y1 = caja
    ancho = x1 - x0
    for escala in ESCALAS:
        medidas = [p.medir(ancho, escala) for p in piezas]
        total = sum(a for a, _ in medidas)
        cabe = total <= y1 - y0 and all(c for _, c in medidas)
        if cabe:
            break
    y = y0 + max(0, (y1 - y0 - total) / 2)
    for p, (alto, _) in zip(piezas, medidas):
        p.dibujar(d, x0, y, ancho, centrado)
        y += alto
    return cabe


# ---------------------------------------------------------------- láminas
def abrir(ruta, medida):
    """La imagen recortada para llenar exactamente «medida»."""
    with Image.open(ruta) as original:
        im = ImageOps.exif_transpose(original).convert("RGBA")
    return ImageOps.fit(im, medida, Image.LANCZOS)


def luz(color):
    """Claridad percibida de un color (0 negro, 1 blanco)."""
    def canal(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * canal(color[0]) + 0.7152 * canal(color[1]) + 0.0722 * canal(color[2])


def se_pierde(logo, fondo):
    """True si el logo apenas se distingue del fondo (se mira el color medio de lo que no es transparente)."""
    pequeno = logo.resize((32, 32))
    visibles = [p for p in pequeno.getdata() if p[3] > 128]
    if not visibles:
        return False
    medio = [sum(p[i] for p in visibles) / len(visibles) for i in range(3)]
    claro, oscuro = sorted((luz(medio), luz(rgb(fondo))), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05) < 1.6


def pie(lienzo, d, esp, lamina, numero, total):
    ancho, alto = lienzo.size
    c = lamina["colores"]
    centro = alto - MARGEN - PIE / 2
    x = MARGEN
    if esp.get("logo"):
        with Image.open(esp["logo"]) as original:
            logo = original.convert("RGBA")
        logo.thumbnail((200, PIE), Image.LANCZOS)
        if se_pierde(logo, c["fondo"]):                     # una chapa del color de la letra, para que se vea
            d.rounded_rectangle([x, centro - PIE / 2 - 8, x + logo.width + 16, centro + PIE / 2 + 8], radius=14, fill=rgb(c["tinta"]))
            x += 8
        lienzo.alpha_composite(logo, (x, round(centro - logo.height / 2)))
        x += logo.width + 30
    fuente = cargar_fuente(esp["fuentes"].get("cuerpo"), 32)
    if esp.get("firma"):
        d.text((x, centro), esp["firma"], font=fuente, anchor="lm", fill=rgb(c["tinta"]))
    if lamina["plantilla"] == "portada":
        d.text((ancho - MARGEN, centro), "Desliza →", font=fuente, anchor="rm", fill=rgb(c["acento"]))
    else:
        d.text((ancho - MARGEN, centro), f"{numero}/{total}", font=fuente, anchor="rm", fill=rgb(c["tinta"]))


def lamina(esp, datos, numero, total):
    ancho, alto = esp["ancho"], esp["alto"]
    c = datos["colores"]
    titulos, cuerpo = esp["fuentes"].get("titulos"), esp["fuentes"].get("cuerpo")
    lienzo = Image.new("RGBA", (ancho, alto), rgb(c["fondo"]))
    d = ImageDraw.Draw(lienzo)
    tipo = datos["plantilla"]
    texto = lambda clave: (datos.get(clave) or "").strip()
    fondo_texto = alto - MARGEN - PIE - AIRE_PIE
    caja = [MARGEN, MARGEN, ancho - MARGEN, fondo_texto]
    piezas = []

    def poner(pieza, antes=0):
        if piezas and antes:
            piezas.append(Hueco(antes))
        piezas.append(pieza)

    def parrafo(clave, fuente, tam, antes=0, interlinea=1.34, color=None):
        if texto(clave):
            poner(Parrafo(texto(clave), fuente, tam, color or c["tinta"], c["acento"], interlinea), antes)

    imagen = datos.get("imagen")
    if tipo == "portada":
        if imagen:
            corte = round(alto * 0.5)
            lienzo.alpha_composite(abrir(imagen, (ancho, corte)), (0, 0))
            caja[1] = corte + 56
        else:
            poner(Raya(c["acento"]))
        parrafo("titulo", titulos, 90 if imagen else 112, 40, 1.12)
        parrafo("subtitulo", cuerpo, 42 if imagen else 46, 32)
    elif tipo == "punto":
        parrafo("numero", titulos, 140, 0, 1.05, c["acento"])
        parrafo("titulo", titulos, 74, 20, 1.15)
        parrafo("texto", cuerpo, 44, 32)
        if imagen:                      # la foto ocupa lo que deje el texto, entre el 22 y el 34 % del alto
            escrito = sum(p.medir(ancho - 2 * MARGEN, 1.0)[0] for p in piezas)
            h = round(min(alto * 0.34, max(alto * 0.22, fondo_texto - MARGEN - escrito - 48)))
            foto = abrir(imagen, (ancho - 2 * MARGEN, h))
            mascara = Image.new("L", foto.size, 0)              # esquinas redondeadas
            ImageDraw.Draw(mascara).rounded_rectangle([0, 0, foto.width - 1, foto.height - 1], radius=28, fill=255)
            foto.putalpha(ImageChops.multiply(foto.getchannel("A"), mascara))
            caja[3] = fondo_texto - h - 48
            lienzo.alpha_composite(foto, (MARGEN, fondo_texto - h))
    elif tipo == "lista":
        parrafo("titulo", titulos, 74, 0, 1.15)
        elementos = [e.strip() for e in datos.get("elementos") or [] if e.strip()]
        if elementos:
            poner(Lista(elementos, cuerpo, 44, c["tinta"], c["acento"]), 52)
    else:                                       # cierre
        parrafo("titulo", titulos, 92, 0, 1.12)
        parrafo("texto", cuerpo, 44, 32)
        if texto("llamada"):
            poner(Boton(texto("llamada"), titulos, 40, c["acento"], c["sobre_acento"]), 60)
    cabe = apilar(d, piezas, caja, centrado=tipo == "cierre") if piezas else True
    pie(lienzo, d, esp, datos, numero, total)
    return lienzo.convert("RGB"), cabe


def main():
    with open(sys.argv[1], encoding="utf-8") as f:
        esp = json.load(f)
    os.makedirs(esp["carpeta"], exist_ok=True)
    hechas = []
    for i, datos in enumerate(esp["laminas"], 1):
        img, cabe = lamina(esp, datos, i, len(esp["laminas"]))
        if esp.get("reducir", 1) != 1:
            img = img.resize((round(img.width * esp["reducir"]), round(img.height * esp["reducir"])), Image.LANCZOS)
        nombre = f"{i:02d}.jpg"
        img.save(os.path.join(esp["carpeta"], nombre), "JPEG", quality=esp.get("calidad", 92), subsampling=0)
        hechas.append({"archivo": nombre, "cabe": cabe})
    print(json.dumps({"laminas": hechas}))


if __name__ == "__main__":
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    main()
