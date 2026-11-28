"""Aplica las capas sobre un video.  python capas_render.py especificacion.json

Se ejecuta con el Python del motor (necesita Pillow). La especificación la escribe la aplicación ya validada:
{ffmpeg, entrada, salida, ancho, alto, fps, dur, audio, omitir_primero, temporal, capas, cortes, fuente, carpetas_fuentes}
Los textos se dibujan como imágenes: nada escrito por el usuario entra en la orden de ffmpeg.
"""
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import capas_ancla as anclas      # noqa: E402

FUNDIDO = 0.22


def rgb(h, alfa=255):
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16), int(alfa))


def cargar_fuente(ruta, tam):
    if ruta:
        return ImageFont.truetype(ruta, tam)
    return ImageFont.load_default(tam)


def lineas(texto, fuente, maximo):
    """Reparte las palabras en líneas que quepan en «maximo» píxeles, respetando los saltos escritos."""
    out = []
    for parrafo in texto.split("\n"):
        actual = []
        for p in parrafo.split():
            if actual and fuente.getlength(" ".join(actual + [p])) > maximo:
                out.append(actual)
                actual = []
            actual.append(p)
        out.append(actual)
    return [x for x in out if x] or [[""]]


def ajustar_texto(c, ancho, alto, ruta, recorte=None):
    """Para textos colocados respecto a la persona: quita el aire sobrante y encoge si no cabe. Devuelve el recorte usado,
    para aplicar el mismo a cada paso de una entrada por palabras."""
    ancla = c.get("_ancla")
    if not ancla:
        return None
    img = Image.open(ruta).convert("RGBA")
    if recorte is None:
        caja = img.getbbox() or (0, 0, *img.size)
        s = anclas.escala_para(ancla, caja[2] - caja[0], caja[3] - caja[1], ancho, alto)
        recorte = (caja, s)
        # La posición se mide sobre las letras, no sobre la sombra difuminada (que baja bastante más): si no, un texto
        # «encima de la cabeza» queda flotando y uno «detrás de la cabeza» no llega a taparse.
        solida = img.getchannel("A").point(lambda v: 255 if v > 140 else 0).getbbox() or caja
        a = dict(ancla)
        a.setdefault("ax0", a["ax"])
        a.setdefault("ay0", a["ay"])
        w, h = max(1, caja[2] - caja[0]), max(1, caja[3] - caja[1])
        a["ax"] = (solida[0] - caja[0] + a["ax0"] * (solida[2] - solida[0])) / w
        a["ay"] = (solida[1] - caja[1] + a["ay0"] * (solida[3] - solida[1])) / h
        c["_ancla"] = a
    caja, s = recorte
    img = img.crop(caja)
    if s < 0.999:
        img = img.resize((max(2, round(img.width * s)), max(2, round(img.height * s))), Image.LANCZOS)
    img.save(ruta)
    return recorte


def ancho_imagen(c, ancho, alto, defecto):
    """Ancho en píxeles de una imagen o video encima, teniendo en cuenta el sitio que hay junto a la persona."""
    w = c.get("ancho", defecto) * ancho
    if c.get("_ancla"):
        proporcion = 1.0
        if c["tipo"] == "imagen":
            with Image.open(c["_ruta"]) as im:
                proporcion = im.height / im.width
        w *= anclas.escala_para(c["_ancla"], w, w * proporcion, ancho, alto)
    return max(2, round(w))


def pintar_texto(c, ancho, destino, visibles=None):
    """Dibuja el texto en un PNG transparente. «visibles»: cuántas palabras se ven (para la entrada por palabras)."""
    k = ancho / 1080
    tam = max(6, round(c.get("tamano", 72) * k))
    maximo = c.get("ancho_max", 0.88) * ancho
    fuente = cargar_fuente(c.get("_fuente"), tam)
    filas = lineas(c["texto"], fuente, maximo)
    # una sola palabra más ancha que el cuadro: se reduce la letra hasta que quepa
    while tam > 8 and max(fuente.getlength(" ".join(f)) for f in filas) > ancho * 0.98:
        tam = int(tam * 0.92)
        fuente = cargar_fuente(c.get("_fuente"), tam)
        filas = lineas(c["texto"], fuente, maximo)
    contorno = c.get("contorno") or {}
    grosor = round(contorno.get("grosor", 4) * k) if contorno else 0
    fondo = c.get("fondo")
    margen = round(fondo.get("margen", 24) * k) if fondo else 0
    aire = margen + grosor + round(tam * 0.45)
    subida, bajada = fuente.getmetrics()
    alto_linea = round((subida + bajada) * c.get("interlineado", 1.05))
    anchos = [fuente.getlength(" ".join(f)) for f in filas]
    bloque_w = math.ceil(max(anchos))
    bloque_h = alto_linea * (len(filas) - 1) + subida + bajada
    lienzo = Image.new("RGBA", (bloque_w + 2 * aire, bloque_h + 2 * aire), (0, 0, 0, 0))
    alineacion = c.get("alineacion", "centro")
    colocadas, n = [], 0
    for i, fila in enumerate(filas):
        libre = bloque_w - anchos[i]
        x0 = aire + (0 if alineacion == "izquierda" else libre if alineacion == "derecha" else libre / 2)
        for j, palabra in enumerate(fila):
            x = x0 + (fuente.getlength(" ".join(fila[:j]) + " ") if j else 0)
            if visibles is None or n < visibles:
                colocadas.append((x, aire + i * alto_linea, palabra))
            n += 1
    if fondo and colocadas:
        ImageDraw.Draw(lienzo).rounded_rectangle(
            [aire - margen, aire - margen, aire + bloque_w + margen, aire + bloque_h + margen],
            radius=round(fondo.get("radio", 20) * k), fill=rgb(fondo.get("color", "#000000"), 255 * fondo.get("opacidad", 0.75)))
    if c.get("sombra", True):
        sombra = Image.new("RGBA", lienzo.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(sombra)
        for x, y, p in colocadas:
            d.text((x, y + tam * 0.07), p, font=fuente, fill=(0, 0, 0, 170), stroke_width=grosor, stroke_fill=(0, 0, 0, 170))
        lienzo.alpha_composite(sombra.filter(ImageFilter.GaussianBlur(max(1, tam * 0.09))))
    capa = Image.new("RGBA", lienzo.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    for x, y, p in colocadas:
        d.text((x, y), p, font=fuente, fill=rgb(c.get("color", "#FFFFFF")), stroke_width=grosor,
               stroke_fill=rgb(contorno.get("color", "#000000")) if grosor else None)
    lienzo.alpha_composite(capa)
    if c.get("color2"):               # degradado de izquierda a derecha, de «color» a «color2»
        mascara = Image.new("L", lienzo.size, 0)
        d = ImageDraw.Draw(mascara)
        for x, y, p in colocadas:
            d.text((x, y), p, font=fuente, fill=255)
        paso = Image.linear_gradient("L").rotate(90).resize((max(1, bloque_w), 1))
        fila_g = Image.new("L", (lienzo.width, 1), 0)
        fila_g.paste(paso, (aire, 0))
        fila_g.paste(255, (aire + bloque_w, 0, lienzo.width, 1))
        relleno = Image.composite(Image.new("RGBA", lienzo.size, rgb(c["color2"])),
                                  Image.new("RGBA", lienzo.size, rgb(c.get("color", "#FFFFFF"))), fila_g.resize(lienzo.size))
        relleno.putalpha(mascara)
        lienzo.alpha_composite(relleno)
    if c.get("rotacion"):
        lienzo = lienzo.rotate(-c["rotacion"], resample=Image.BICUBIC, expand=True)
    if c.get("opacidad", 1) < 1:
        lienzo.putalpha(lienzo.getchannel("A").point(lambda v: round(v * c["opacidad"])))
    lienzo.save(destino)
    return sum(len(f) for f in filas)


class Ayuda:
    def __init__(self, esp, capa=None):
        self.ancho, self.alto, self.fps = esp["ancho"], esp["alto"], esp["fps"]
        self._esp = esp
        self._persona = (capa or {}).get("_persona") or []
        self._t0 = (capa or {}).get("t0", 0.0)

    def persona(self, t):
        """Dónde está la persona a los «t» segundos del dibujo, en píxeles; None si no se ve o no hay detección."""
        cerca = min(self._persona, key=lambda m: abs(m["t"] - self._t0 - t), default=None)
        if not cerca or abs(cerca["t"] - self._t0 - t) > 0.6:
            return None
        px = lambda v: [round(x * (self.ancho if i % 2 == 0 else self.alto)) for i, x in enumerate(v)]
        h = cerca["hombros"]
        return {"cabeza": px(cerca["cabeza"]), "cuerpo": px(cerca["cuerpo"]), "pecho": px(cerca["pecho"]),
                "cintura": px(cerca["cintura"]),
                "hombros": [round(h[0] * self.ancho), round(h[1] * self.ancho), round(h[2] * self.alto)]}

    def fuente(self, tamano, nombre=None):
        ruta = self._esp.get("fuente")
        if nombre and not any(x in str(nombre) for x in "/\\:"):
            for carpeta in self._esp.get("carpetas_fuentes", []):
                p = os.path.join(carpeta, str(nombre))
                if os.path.isfile(p):
                    ruta = p
                    break
        return cargar_fuente(ruta, max(6, int(tamano)))


def cargar_dibujo(c):
    with open(c["_ruta"], "rb") as f:
        codigo = f.read()
    if hashlib.sha256(codigo).hexdigest() != c["_sha"]:
        raise SystemExit(f"El dibujo cambió desde que se aprobó: {c['codigo']}")
    espacio = {"__name__": "dibujo", "__file__": c["_ruta"]}
    exec(compile(codigo, c["_ruta"], "exec"), espacio)
    if not callable(espacio.get("dibujar")):
        raise SystemExit(f"El dibujo «{c['codigo']}» no define dibujar(imagen, t, dur, datos, ayuda)")
    return espacio["dibujar"]


MINIMO_PARALELO = 24        # con menos fotogramas no compensa arrancar procesos
_REPARTO = {"esp": None, "pool": None, "nucleos": None}


def nucleos():
    """Procesos para dibujar: la mitad de los núcleos lógicos, entre 1 y 6 (deja sitio a ffmpeg y al resto del equipo)."""
    if _REPARTO["nucleos"] is None:
        pedido = os.environ.get("EDITOR_REELS_NUCLEOS", "")
        _REPARTO["nucleos"] = int(pedido) if pedido.isdigit() and int(pedido) > 0 else max(1, min(6, (os.cpu_count() or 2) // 2))
    return _REPARTO["nucleos"]


def _iniciar(esp):
    _REPARTO["esp"] = esp


def _dibujar_tramo(tarea):
    """Dibuja los fotogramas [desde, hasta) de una secuencia. Cada fotograma solo depende de su segundo."""
    capas, carpeta, ini, desde, hasta = tarea
    esp = _REPARTO["esp"]
    fps, medida = esp["fps"], (esp["ancho"], esp["alto"])
    listas = [(c, cargar_dibujo(c), Ayuda(esp, c)) for c in capas]
    vacio = os.path.join(carpeta, "vacio.png")
    for n in range(desde, hasta):
        ahora = ini + n / fps
        destino = os.path.join(carpeta, f"{n:05d}.png")
        activas = [x for x in listas if x[0]["t0"] - 1 / fps < ahora < x[0]["t1"] - 1e-6]
        if not activas:
            shutil.copyfile(vacio, destino)
            continue
        lienzo = Image.new("RGBA", medida, (0, 0, 0, 0))
        for c, dibujar, ayuda in activas:
            hoja = Image.new("RGBA", medida, (0, 0, 0, 0))
            dibujar(hoja, max(0.0, ahora - c["t0"]), c["t1"] - c["t0"], c.get("datos") or {}, ayuda)
            lienzo.alpha_composite(hoja)
        lienzo.save(destino, compress_level=1)
    return hasta - desde


def _pool(esp):
    """Un solo grupo de procesos por montaje, creado la primera vez que hace falta."""
    if _REPARTO["pool"] is None:
        import multiprocessing
        _REPARTO["pool"] = multiprocessing.get_context("spawn").Pool(nucleos(), initializer=_iniciar, initargs=(esp,))
    return _REPARTO["pool"]


def cerrar_reparto():
    if _REPARTO["pool"] is not None:
        _REPARTO["pool"].close()
        _REPARTO["pool"].join()
        _REPARTO["pool"] = None


def fotogramas_propios(capas, esp, carpeta, paralelo=False):
    """Dibuja juntas, en una sola secuencia, varias capas a medida seguidas. Una secuencia por capa agota la memoria
    cuando son decenas. Con «paralelo», reparte los fotogramas entre varios procesos. Devuelve (inicio, fin)."""
    fps, medida = esp["fps"], (esp["ancho"], esp["alto"])
    ini = math.floor(min(c["t0"] for c in capas) * fps + 1e-6) / fps
    fin = max(c["t1"] for c in capas)
    for c in capas:
        cargar_dibujo(c)                         # comprueba la aprobación antes de repartir nada
    os.makedirs(carpeta)
    Image.new("RGBA", medida, (0, 0, 0, 0)).save(os.path.join(carpeta, "vacio.png"), compress_level=1)
    total = max(1, math.ceil((fin - ini) * fps - 1e-6))
    _iniciar(esp)
    if not paralelo or nucleos() == 1 or total < MINIMO_PARALELO:
        _dibujar_tramo((capas, carpeta, ini, 0, total))
        return ini, fin
    trozo = max(4, math.ceil(total / (nucleos() * 3)))
    tareas = [(capas, carpeta, ini, a, min(total, a + trozo)) for a in range(0, total, trozo)]
    for _ in _pool(esp).imap_unordered(_dibujar_tramo, tareas):
        pass
    return ini, fin


class Grafo:
    """Va encadenando filtros: «v» es siempre la etiqueta del video acumulado."""

    def __init__(self, esp):
        self.esp = esp
        self.entradas = ["-i", esp["entrada"]]
        self.n_entradas = 1
        self.filtros = []
        self.v = "0:v"
        self._etiquetas = 0

    def etiqueta(self):
        self._etiquetas += 1
        return f"e{self._etiquetas}"

    def entrada(self, *opciones):
        self.entradas += opciones
        self.n_entradas += 1
        return self.n_entradas - 1

    def filtro(self, f):
        salida = self.etiqueta()
        self.filtros.append(f"[{self.v}]{f}[{salida}]")
        self.v = salida

    def encima(self, indice, c, t0, t1, preparacion, centro=True):
        """Prepara una entrada con transparencia (tamaño, giro, entrada y salida) y la superpone entre t0 y t1."""
        d = t1 - t0
        entrada, salida_ = c.get("entrada", "fundido"), c.get("salida", "fundido")
        f = min(FUNDIDO, d / 3)
        cadena = list(preparacion) + ["format=rgba"]
        if c["tipo"] != "texto":                      # en los textos el giro y la opacidad ya van dibujados
            if c.get("rotacion"):
                a = math.radians(c["rotacion"])
                cadena.append(f"rotate={a:.5f}:ow=rotw({a:.5f}):oh=roth({a:.5f}):c=none")
            if c.get("opacidad", 1) < 1 and c["tipo"] != "destello":
                cadena.append(f"colorchannelmixer=aa={c['opacidad']:.3f}")
        if entrada in ("fundido", "subir", "pop"):
            cadena.append(f"fade=t=in:st=0:d={f:.3f}:alpha=1")
        if salida_ == "fundido":
            cadena.append(f"fade=t=out:st={max(0, d - f):.3f}:d={f:.3f}:alpha=1")
        cadena.append(f"setpts=PTS-STARTPTS+{t0:.4f}/TB")
        if entrada == "pop":          # va al final: solo la superposición admite que el tamaño cambie en cada fotograma
            s = f"min(1,0.55+0.45*(t-{t0:.4f})/0.22)"
            cadena.append(f"scale=w='max(2,iw*{s})':h='max(2,ih*{s})':eval=frame")
        capa = self.etiqueta()
        self.filtros.append(f"[{indice}:v]{','.join(cadena)}[{capa}]")
        if centro and c.get("_ancla"):
            x, y = anclas.expresiones(c["_ancla"], self.esp["ancho"], self.esp["alto"])
        elif centro:
            x = f"{c.get('x', 0.5) * self.esp['ancho']:.2f}-overlay_w/2"
            y = f"{c.get('y', 0.5) * self.esp['alto']:.2f}-overlay_h/2"
        else:
            x = y = "0"
        if entrada == "subir":
            y += f"+{self.esp['alto'] * 0.045:.1f}*pow(max(0,1-(t-{t0:.4f})/0.35),2)"
        salida = self.etiqueta()
        self.filtros.append(f"[{self.v}][{capa}]overlay=x='{x}':y='{y}':eof_action=pass:format=auto:"
                            f"enable='gte(t,{t0 - 0.001:.4f})*lt(t,{t1:.4f})'[{salida}]")
        self.v = salida

    def acercar(self, tramos):
        """Muchos acercamientos con un solo filtro: procesar cada uno aparte sobre todo el video lo atasca
        (una animación de zoom puede traer decenas de tramos). Si dos se pisan, manda el último."""
        z, x, y = "1", "0", "0"
        for t0, t1, escala, x0, y0 in tramos:
            dentro = f"gte(it,{t0 - 0.001:.4f})*lt(it,{t1:.4f})"
            z, x, y = f"if({dentro},{escala:.4f},{z})", f"if({dentro},{x0:.2f},{x})", f"if({dentro},{y0:.2f},{y})"
        fps = self.esp["fps"]
        # zoompan renumera el tiempo con su propia unidad: se vuelve a fijar fotograma a fotograma
        self.filtro(f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={self.esp['ancho']}x{self.esp['alto']}:fps={fps},"
                    f"settb=AVTB,setpts=N/({fps}*TB),setsar=1")

    def foto(self, ruta, duracion):
        return self.entrada("-loop", "1", "-framerate", str(self.esp["fps"]), "-t", f"{duracion:.4f}", "-i", ruta)


def construir(esp, tmp):
    g = Grafo(esp)
    sonidos = []
    ancho, alto, fps = esp["ancho"], esp["alto"], esp["fps"]
    minimo = 1 / fps if esp.get("omitir_primero") else 0          # el fotograma 0 es la miniatura
    zooms, dibujos = [], []

    def soltar_zooms():
        if zooms:
            g.acercar(zooms)
            zooms.clear()

    def soltar_dibujos():
        if not dibujos:
            return
        carpeta = os.path.join(tmp, f"d{g.n_entradas}")
        ini, fin = fotogramas_propios(dibujos, esp, carpeta, paralelo=esp.get("paralelo", False))
        n = g.entrada("-framerate", str(fps), "-i", os.path.join(carpeta, "%05d.png"))
        g.encima(n, {"tipo": "propia", "entrada": "ninguna", "salida": "ninguna"}, ini, fin, [], centro=False)
        dibujos.clear()

    detras = [(i, c) for i, c in enumerate(esp["capas"]) if c.get("detras")]
    resto = [(i, c) for i, c in enumerate(esp["capas"]) if not c.get("detras")]
    usados = []                                                    # tramos con algo detrás
    if detras:
        exacto = f"fps={fps},settb=AVTB,setpts=N/({fps}*TB)"        # la máscara y el video, fotograma con fotograma
        g.filtros.append(f"[0:v]{exacto},split=2[fondo][copia]")
        g.v = "fondo"

    def persona_encima():
        soltar_dibujos()
        n = g.entrada("-i", esp["mate"])
        exacto = f"settb=AVTB,setpts=N/({fps}*TB)"
        g.filtros.append(f"[{n}:v]{exacto},scale={ancho}:{alto}:flags=bicubic,format=gray[mascara]")
        g.filtros.append("[copia]format=yuv420p[quien]")
        g.filtros.append("[quien][mascara]alphamerge[recortada]")
        cuando = "+".join(f"gte(t,{a - 0.001:.4f})*lt(t,{b:.4f})" for a, b in usados) or "0"
        salida = g.etiqueta()
        g.filtros.append(f"[{g.v}][recortada]overlay=0:0:eof_action=pass:format=auto:enable='gt({cuando},0)'[{salida}]")
        g.v = salida

    for orden, (i, c) in enumerate(detras + resto):
        if detras and orden == len(detras):
            persona_encima()
        tipo = c["tipo"]
        if tipo == "sonido":
            sonidos.append(c)
            continue
        t0, t1 = max(c["t0"], minimo), min(c["t1"], esp["dur"])
        if t1 - t0 <= 0:
            continue
        if c.get("detras"):
            usados.append((t0, t1))
        if tipo == "propia":                # los seguidos se dibujan juntos
            soltar_zooms()
            dibujos.append(dict(c, t0=t0, t1=t1))
            continue
        soltar_dibujos()
        if tipo == "zoom":                  # los seguidos se juntan; el orden respecto a las demás capas se mantiene
            e = c.get("escala", 1.3)
            cw, ch = ancho / e, alto / e
            x = min(max(c.get("x", 0.5) * ancho - cw / 2, 0), ancho - cw)
            y = min(max(c.get("y", 0.4) * alto - ch / 2, 0), alto - ch)
            zooms.append((t0, t1, e, x, y))
            continue
        soltar_zooms()
        cuando = f"enable='gte(t,{t0 - 0.001:.4f})*lt(t,{t1:.4f})'"
        if tipo == "blanco_y_negro":
            g.filtro(f"hue=s=0:{cuando}")
        elif tipo == "desenfoque":
            g.filtro(f"gblur=sigma={c.get('fuerza', 14) * ancho / 1080:.2f}:{cuando}")
        elif tipo == "brillo":
            g.filtro(f"eq=brightness={c.get('valor', -0.2):.3f}:{cuando}")
        elif tipo == "color":
            g.filtro(f"eq=saturation={c.get('saturacion', 1):.3f}:contrast={c.get('contraste', 1):.3f}:"
                     f"brightness={c.get('luz', 0):.3f}:gamma={c.get('gamma', 1):.3f}:{cuando}")
            k = c.get("calidez", 0)
            if k:             # más rojo y menos azul (o al revés) en sombras, medios y luces
                g.filtro(f"colorbalance=rs={0.12 * k:.3f}:rm={0.18 * k:.3f}:rh={0.10 * k:.3f}:"
                         f"bs={-0.12 * k:.3f}:bm={-0.18 * k:.3f}:bh={-0.10 * k:.3f}:{cuando}")
        elif tipo == "destello":
            p = os.path.join(tmp, f"c{i}.png")
            Image.new("RGBA", (ancho, alto), rgb(c.get("color", "#FFFFFF"), 255 * c.get("opacidad", 0.9))).save(p)
            g.encima(g.foto(p, t1 - t0), dict(c, entrada="ninguna", salida="fundido"), t0, t1, [], centro=False)
        elif tipo == "texto":
            if c.get("entrada") == "palabras":
                total = pintar_texto(c, ancho, os.path.join(tmp, f"c{i}.png"))
                recorte = ajustar_texto(c, ancho, alto, os.path.join(tmp, f"c{i}.png"))
                paso = min(0.35, (t1 - t0) * 0.6 / total)
                tiempos = list(c.get("tiempos") or [])[:total]
                tiempos += [(tiempos[-1] if tiempos else t0) + paso * (k + (1 if tiempos else 0)) for k in range(total - len(tiempos))]
                for k in range(total):
                    a = max(t0, min(tiempos[k], t1 - 0.05))
                    b = t1 if k == total - 1 else max(a, min(tiempos[k + 1], t1))
                    if b - a < 0.5 / fps:
                        continue
                    p = os.path.join(tmp, f"c{i}_{k}.png")
                    pintar_texto(c, ancho, p, visibles=k + 1)
                    ajustar_texto(c, ancho, alto, p, recorte)
                    g.encima(g.foto(p, b - a), dict(c, entrada="ninguna", salida=c.get("salida", "fundido") if k == total - 1 else "ninguna"),
                             a, b, [])
            else:
                p = os.path.join(tmp, f"c{i}.png")
                pintar_texto(c, ancho, p)
                ajustar_texto(c, ancho, alto, p)
                g.encima(g.foto(p, t1 - t0), c, t0, t1, [])
        elif tipo == "imagen":
            w = ancho_imagen(c, ancho, alto, 0.5)
            g.encima(g.foto(c["_ruta"], t1 - t0), c, t0, t1, [f"scale={w}:-2:flags=lanczos"])
        elif tipo == "video":
            w = ancho_imagen(c, ancho, alto, 1.0)
            n = g.entrada("-ss", f"{c.get('desde', 0):.4f}", "-t", f"{t1 - t0:.4f}", "-i", c["_ruta"])
            g.encima(n, c, t0, t1, [f"fps={fps}", f"scale={w}:-2:flags=lanczos"])

    if detras and not resto:
        persona_encima()
    soltar_dibujos()
    soltar_zooms()

    # ---------- sonido
    audio = "0:a" if esp["audio"] else None
    if sonidos:
        if audio is None:
            n = g.entrada("-f", "lavfi", "-t", f"{esp['dur']:.4f}", "-i", "anullsrc=r=48000:cl=stereo")
            audio = f"{n}:a"
        mezcla = [f"[{audio}]"]
        for c in sonidos:
            recorte = ["-t", f"{c['t1'] - c['t0']:.4f}"] if c.get("t1") else []
            n = g.entrada(*recorte, "-i", c["_ruta"])
            e = g.etiqueta()
            ms = int(round(c["t0"] * 1000))
            g.filtros.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={c.get('db', -18):.1f}dB,adelay={ms}|{ms}[{e}]")
            mezcla.append(f"[{e}]")
        e = g.etiqueta()
        g.filtros.append(f"{''.join(mezcla)}amix=inputs={len(mezcla)}:duration=first:normalize=0,alimiter=limit=0.89:level=false[{e}]")
        audio = e

    # ---------- cortes (al final, para que los tiempos de las capas sigan siendo los del video base)
    cortes = esp.get("cortes") or []
    if cortes:
        fuera = "+".join(f"gte(t,{a:.4f})*lt(t,{b:.4f})" for a, b in cortes)
        g.filtro(f"fps={fps},select='not({fuera})',setpts=N/({fps}*TB)")
        if audio:
            e = g.etiqueta()
            g.filtros.append(f"[{audio}]asetnsamples=n=256,aselect='not({fuera})',asetpts=N/SR/TB[{e}]")
            audio = e
    g.filtro("format=yuv420p")
    return g, audio


def desde_archivo(ffmpeg, guion):
    """Los filtros van en un archivo (la orden sería demasiado larga). La opción cambió en ffmpeg 7."""
    r = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, errors="replace")
    m = re.search(r"version\s+n?(\d+)", r.stdout)
    return ["-filter_complex_script", guion] if m and int(m.group(1)) < 7 else ["-/filter_complex", guion]


def con_progreso(orden, total, registro):
    """Ejecuta ffmpeg diciendo el porcentaje hecho. Los errores van a un archivo para no bloquear la tubería."""
    orden = [orden[0], "-progress", "pipe:1", "-nostats", *orden[1:]]
    with open(registro, "w", encoding="utf-8") as errores:
        p = subprocess.Popen(orden, stdout=subprocess.PIPE, stderr=errores, text=True, encoding="utf-8", errors="replace")
        dicho = -1
        for linea in p.stdout:
            clave, _, valor = linea.strip().partition("=")
            if clave == "out_time_us" and valor.isdigit() and total > 0:
                hecho = min(99, int(int(valor) / 1e6 / total * 100))
                if hecho > dicho:
                    dicho = hecho
                    print(f"{hecho} % montando", flush=True)
        p.wait()
    with open(registro, encoding="utf-8", errors="replace") as f:
        return p.returncode, f.read()


def main():
    with open(sys.argv[1], encoding="utf-8") as f:
        esp = json.load(f)
    tmp = esp["temporal"]
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    if esp.get("imagen_base"):                # editor manual: un solo fotograma
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import capas_vista
        try:
            capas_vista.componer(esp, tmp, sys.modules[__name__])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return
    # El video a medio hacer va junto al destino: Windows no puede renombrar un archivo de un disco a otro.
    # Empieza por «_» para que la aplicación no lo liste como versión.
    destino = esp["salida"]
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    parcial = os.path.join(os.path.dirname(destino), "_parcial_" + os.path.basename(destino))
    for aviso in esp.get("avisos") or []:
        print("aviso:", aviso, flush=True)
    esp["paralelo"] = True                  # solo aquí: es el único sitio protegido con «if __name__ == '__main__'»
    try:
        g, audio = construir(esp, tmp)
        cerrar_reparto()
        guion = os.path.join(tmp, "filtros.txt")
        with open(guion, "w", encoding="utf-8") as f:
            f.write(";\n".join(g.filtros))
        intacto = audio == "0:a"
        orden = [esp["ffmpeg"], "-hide_banner", "-nostdin", "-v", "error", "-y", *g.entradas, *desde_archivo(esp["ffmpeg"], guion),
                 "-map", f"[{g.v}]"]
        if audio:
            orden += ["-map", audio if intacto else f"[{audio}]"]
            orden += ["-c:a", "copy"] if intacto else ["-c:a", "aac", "-b:a", "320k"]
        # «veryfast» con crf 18: menos de la mitad de tiempo que «medium» 17 y archivo algo menor, casi la misma calidad
        preset, calidad = ("ultrafast", "30") if esp.get("rapido") else ("veryfast", "18")
        orden += ["-c:v", "libx264", "-preset", preset, "-crf", calidad, "-movflags", "+faststart", parcial]
        print(f"{len(esp['capas'])} capa(s) · {len(esp.get('cortes') or [])} corte(s): montando…", flush=True)
        total = esp["dur"] - sum(b - a for a, b in esp.get("cortes") or [])
        codigo, errores = con_progreso(orden, total, os.path.join(tmp, "errores.txt"))
        if codigo != 0:
            raise SystemExit("ffmpeg no pudo aplicar las capas:\n" + errores[-2000:])
        os.replace(parcial, destino)
        print("capas aplicadas:", os.path.basename(destino))          # sin flechas: la consola de Windows no siempre las admite
    finally:
        cerrar_reparto()
        if os.path.isfile(parcial):
            os.remove(parcial)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    main()
