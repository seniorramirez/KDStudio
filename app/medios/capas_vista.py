"""Un solo fotograma con las capas puestas, para el editor manual. Es una vista aproximada y rápida:
no reproduce las animaciones de entrada y salida (sí las palabras que ya habrían aparecido).

Lo ejecuta capas_render.py cuando la especificación trae «imagen_base».
"""
import hashlib
import os
import subprocess

from PIL import Image, ImageEnhance, ImageFilter


def pegar(lienzo, capa, c, t, anclas):
    """Superpone «capa» donde le toque: centrada en su x, y o respecto a la persona. Puede salirse del cuadro."""
    ancho, alto = lienzo.size
    if c.get("_ancla"):
        x, y = anclas.esquina(c["_ancla"], t, capa.width, capa.height, ancho, alto)
    else:
        x, y = c.get("x", 0.5) * ancho - capa.width / 2, c.get("y", 0.5) * alto - capa.height / 2
    hoja = Image.new("RGBA", lienzo.size, (0, 0, 0, 0))
    hoja.paste(capa, (round(x), round(y)))
    lienzo.alpha_composite(hoja)


def componer(esp, tmp, dibujo):
    """«dibujo» es el módulo capas_render, para reutilizar sus funciones."""
    pintar_texto, rgb, Ayuda, anclas = dibujo.pintar_texto, dibujo.rgb, dibujo.Ayuda, dibujo.anclas
    img = Image.open(esp["imagen_base"]).convert("RGBA")
    ancho, alto = img.size
    esp = {**esp, "ancho": ancho, "alto": alto}
    t = esp["en"]
    base = img.copy()
    activas = [(i, c) for i, c in enumerate(esp["capas"]) if c["tipo"] != "sonido" and c["t0"] - 0.001 <= t < c["t1"]]
    detras = [x for x in activas if x[1].get("detras")]
    for orden, (i, c) in enumerate(detras + [x for x in activas if not x[1].get("detras")] + [(None, None)]):
        if detras and orden == len(detras) and esp.get("mate_base"):          # la persona, por encima de lo de detrás
            persona = base.copy()
            persona.putalpha(Image.open(esp["mate_base"]).convert("L").resize(base.size, Image.BILINEAR))
            img.alpha_composite(persona)
        if c is None:
            break
        tipo = c["tipo"]
        if tipo == "zoom":
            e = c.get("escala", 1.3)
            cw, ch = ancho / e, alto / e
            x = min(max(c.get("x", 0.5) * ancho - cw / 2, 0), ancho - cw)
            y = min(max(c.get("y", 0.4) * alto - ch / 2, 0), alto - ch)
            img = img.crop((round(x), round(y), round(x + cw), round(y + ch))).resize((ancho, alto), Image.LANCZOS)
        elif tipo == "blanco_y_negro":
            img = img.convert("L").convert("RGBA")
        elif tipo == "desenfoque":
            img = img.filter(ImageFilter.GaussianBlur(c.get("fuerza", 14) * ancho / 1080))
        elif tipo == "brillo":
            img = ImageEnhance.Brightness(img).enhance(max(0, 1 + c.get("valor", -0.2)))
        elif tipo == "color":
            img = ImageEnhance.Color(img).enhance(c.get("saturacion", 1))
            img = ImageEnhance.Contrast(img).enhance(c.get("contraste", 1))
            img = ImageEnhance.Brightness(img).enhance(max(0, 1 + c.get("luz", 0)))
            k = c.get("calidez", 0)
            if k:
                r, g, b, a = img.split()
                r = r.point(lambda v: max(0, min(255, round(v * (1 + 0.14 * k)))))
                b = b.point(lambda v: max(0, min(255, round(v * (1 - 0.14 * k)))))
                img = Image.merge("RGBA", (r, g, b, a))
        elif tipo == "destello":
            resto = 1 - (t - c["t0"]) / max(0.001, c["t1"] - c["t0"])
            img.alpha_composite(Image.new("RGBA", img.size, rgb(c.get("color", "#FFFFFF"), 255 * c.get("opacidad", 0.9) * resto)))
        elif tipo == "texto":
            p = os.path.join(tmp, f"v{i}.png")
            visibles = None
            if c.get("entrada") == "palabras":
                total = pintar_texto(c, ancho, p)
                tiempos = list(c.get("tiempos") or [])
                paso = min(0.35, (c["t1"] - c["t0"]) * 0.6 / total)
                visibles = sum(1 for k in range(total) if (tiempos[k] if k < len(tiempos) else c["t0"] + paso * k) <= t + 0.001)
                visibles = max(1, visibles)
            recorte = None
            if c.get("_ancla"):                       # el mismo recorte que con todas las palabras
                pintar_texto(c, ancho, p)
                recorte = dibujo.ajustar_texto(c, ancho, alto, p)
            pintar_texto(c, ancho, p, visibles=visibles)
            if recorte:
                dibujo.ajustar_texto(c, ancho, alto, p, recorte)
            pegar(img, Image.open(p).convert("RGBA"), c, t, anclas)
        elif tipo in ("imagen", "video"):
            origen = c["_ruta"]
            if tipo == "video":
                origen = os.path.join(tmp, f"v{i}.png")
                subprocess.run([esp["ffmpeg"], "-v", "error", "-y", "-ss", f"{c.get('desde', 0) + t - c['t0']:.3f}", "-i", c["_ruta"],
                                "-frames:v", "1", origen], capture_output=True)
                if not os.path.isfile(origen):
                    continue
            capa = Image.open(origen).convert("RGBA")
            w = dibujo.ancho_imagen(c, ancho, alto, 1.0 if tipo == "video" else 0.5)
            capa = capa.resize((w, max(2, round(capa.height * w / capa.width))), Image.LANCZOS)
            if c.get("rotacion"):
                capa = capa.rotate(-c["rotacion"], resample=Image.BICUBIC, expand=True)
            if c.get("opacidad", 1) < 1:
                capa.putalpha(capa.getchannel("A").point(lambda v: round(v * c["opacidad"])))
            pegar(img, capa, c, t, anclas)
        elif tipo == "propia":
            with open(c["_ruta"], "rb") as f:
                codigo = f.read()
            if hashlib.sha256(codigo).hexdigest() != c["_sha"]:
                raise SystemExit(f"El dibujo cambió desde que se aprobó: {c['codigo']}")
            espacio = {"__name__": "dibujo", "__file__": c["_ruta"]}
            exec(compile(codigo, c["_ruta"], "exec"), espacio)
            hoja = Image.new("RGBA", img.size, (0, 0, 0, 0))
            espacio["dibujar"](hoja, t - c["t0"], c["t1"] - c["t0"], c.get("datos") or {}, Ayuda(esp, c))
            img.alpha_composite(hoja)
    img.convert("RGB").save(esp["salida"], quality=86)
