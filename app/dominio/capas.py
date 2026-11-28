"""Capas sobre el video: textos, imágenes, videos, efectos de imagen, sonidos, cortes y dibujos a medida.

Se aplican al final, sobre un video ya montado, en cualquier modo y motor. Así se cambia lo que el usuario decida sin
volver a editar la toma. Sus tiempos son los del video «base» (sin capas ni cortes).
"""
import os
import re

from ..util import ErrorUsuario, ahora, dentro, guardar_json, huella, leer_json
from . import persona, recorte

IMAGENES = (".png", ".jpg", ".jpeg", ".webp")
VIDEOS = (".mp4", ".mov", ".m4v", ".webm", ".mkv")
AUDIOS = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac")
FUENTES = (".ttf", ".otf", ".ttc")
ENTRADAS = ("fundido", "subir", "pop", "palabras", "ninguna")
MAXIMO = 300

# campo → obligatorios y opcionales de cada tipo
CAMPOS = {
    "texto": (("texto", "t0", "t1"), ("x", "y", "tamano", "color", "fuente", "alineacion", "ancho_max", "interlineado", "contorno",
                                      "sombra", "fondo", "rotacion", "opacidad", "entrada", "salida", "tiempos", "ancla", "dx", "dy", "seguir",
                                      "color2", "detras")),
    "imagen": (("archivo", "t0", "t1"), ("x", "y", "ancho", "rotacion", "opacidad", "entrada", "salida", "ancla", "dx", "dy",
                                          "seguir", "detras")),
    "video": (("archivo", "t0", "t1"), ("x", "y", "ancho", "desde", "rotacion", "opacidad", "entrada", "salida", "ancla", "dx",
                                         "dy", "seguir", "detras")),
    "zoom": (("t0", "t1"), ("escala", "x", "y", "ancla")),
    "desenfoque": (("t0", "t1"), ("fuerza",)),
    "blanco_y_negro": (("t0", "t1"), ()),
    "brillo": (("t0", "t1"), ("valor",)),
    "color": (("t0", "t1"), ("calidez", "saturacion", "contraste", "luz", "gamma")),
    "destello": (("t0", "t1"), ("color", "opacidad")),
    "sonido": (("archivo", "t0"), ("t1", "db")),
    "propia": (("codigo", "t0", "t1"), ("datos", "detras")),
}
RANGOS = {"x": (-0.5, 1.5), "y": (-0.5, 1.5), "tamano": (8, 600), "ancho_max": (0.05, 1), "interlineado": (0.6, 3),
          "rotacion": (-360, 360), "opacidad": (0, 1), "ancho": (0.02, 4), "desde": (0, 1e6), "escala": (1, 5),
          "fuerza": (0.5, 80), "valor": (-1, 1), "db": (-60, 12), "calidez": (-1, 1), "saturacion": (0, 3),
          "contraste": (0.3, 2), "luz": (-0.5, 0.5), "gamma": (0.3, 3), "dx": (-1, 1), "dy": (-1, 1)}
CODIGO = re.compile(r"[a-z][a-z0-9_]{1,40}")


def vacio():
    return {"capas": [], "cortes": []}


def normal(d):
    d = d if isinstance(d, dict) else {}
    return {"capas": d.get("capas") or [], "cortes": d.get("cortes") or []}


def ruta(reel):
    return os.path.join(reel, "trabajo", "app", "capas.json")


def leer(reel):
    return normal(leer_json(ruta(reel)))


def hay(d):
    d = normal(d)
    return bool(d["capas"] or d["cortes"])


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) < 1e7


def _color(x):
    return isinstance(x, str) and bool(re.fullmatch(r"#[0-9a-fA-F]{6}", x))


# ---------------------------------------------------------------- archivos y fuentes
def carpeta_cliente(cliente, motor, nombre):
    """Subcarpeta «tipografias», «imagenes»… según el motor."""
    base = motor.ruta(cliente, "marca_carpeta" if cliente["motor"] == "codex" else "estilo")
    return os.path.join(base, nombre)


def _carpetas_sistema():
    casa = os.path.expanduser("~")
    if os.name == "nt":
        return [os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts"),
                os.path.join(os.environ.get("LOCALAPPDATA", casa), "Microsoft", "Windows", "Fonts")]
    return ["/System/Library/Fonts", "/System/Library/Fonts/Supplemental", "/Library/Fonts",
            os.path.join(casa, "Library", "Fonts"), "/usr/share/fonts/truetype/dejavu"]


def _listar(carpeta, extensiones):
    try:
        return sorted(n for n in os.listdir(carpeta) if n.lower().endswith(extensiones))
    except OSError:
        return []


def _grupos_fuentes(cliente, motor):
    grupos = [("cliente", carpeta_cliente(cliente, motor, "tipografias"))]
    if motor.skill:
        grupos.append(("skill", os.path.join(motor.skill, "fuentes")))
    return grupos + [("sistema", d) for d in _carpetas_sistema()]


def buscar_fuente(cliente, motor, nombre):
    """Ruta de una fuente por su nombre de archivo (con o sin extensión). Nunca acepta rutas."""
    if not isinstance(nombre, str) or not nombre or any(c in nombre for c in "/\\:"):
        return None
    buscado = nombre.lower()
    for _, carpeta in _grupos_fuentes(cliente, motor):
        for n in _listar(carpeta, FUENTES):
            if n.lower() == buscado or os.path.splitext(n)[0].lower() == buscado:
                return os.path.join(carpeta, n)
    return None


def fuente_por_defecto(cliente, motor):
    for n in ("Montserrat-ExtraBold", "Montserrat-Bold", "arialbd", "Arial Bold", "DejaVuSans-Bold", "Helvetica"):
        p = buscar_fuente(cliente, motor, n)
        if p:
            return p
    return None


def buscar_archivo(cliente, reel, relativa, extensiones):
    """Un archivo del cliente, con ruta relativa a la carpeta del video o del cliente."""
    if not isinstance(relativa, str) or not relativa or not relativa.lower().endswith(extensiones):
        return None
    for base in (reel, cliente["ruta"]):
        p = os.path.abspath(os.path.join(base, relativa))
        if os.path.isfile(p) and dentro(cliente["ruta"], p):
            return p
    return None


def buscar_sonido(cliente, motor, reel, nombre):
    if isinstance(nombre, str) and motor.skill and re.fullmatch(r"[\w\-]+\.wav", nombre):
        p = os.path.join(motor.skill, "sonidos", nombre)
        if os.path.isfile(p):
            return p
    return buscar_archivo(cliente, reel, nombre, AUDIOS)


# ---------------------------------------------------------------- código a medida (con aprobación)
def carpeta_codigo(cliente):
    return os.path.join(cliente["ruta"], "_editor", "capas")


def _indice(cliente):
    return os.path.join(cliente["ruta"], "_editor", "capas_codigo.json")


def codigos_aprobados(cliente):
    """{nombre: {ruta, sha}} de los dibujos aprobados que no han cambiado desde entonces."""
    out = {}
    for e in leer_json(_indice(cliente), []) or []:
        p = os.path.join(carpeta_codigo(cliente), f"{e.get('nombre')}.py")
        if CODIGO.fullmatch(str(e.get("nombre"))) and huella(p) == e.get("sha"):
            out[e["nombre"]] = {"ruta": p, "sha": e["sha"]}
    return out


def aprobar_codigo(cliente, ruta_codigo):
    nombre = os.path.splitext(os.path.basename(ruta_codigo))[0]
    lista = [e for e in leer_json(_indice(cliente), []) or [] if e.get("nombre") != nombre]
    lista.append({"nombre": nombre, "sha": huella(ruta_codigo), "aprobado": ahora()})
    guardar_json(_indice(cliente), lista)


# ---------------------------------------------------------------- validación
def validar(cliente, motor, reel, d, dur, codigos_nuevos=()):
    if not isinstance(d, dict) or set(d) - {"capas", "cortes"}:
        return ['capas.json: debe ser {"capas": [...], "cortes": [[inicio, fin]]}']
    capas, cortes = d.get("capas", []), d.get("cortes", [])
    if not isinstance(capas, list) or not isinstance(cortes, list) or len(capas) > MAXIMO:
        return ["capas.json: «capas» y «cortes» deben ser listas"]
    errores = []
    aprobados = set(codigos_aprobados(cliente)) | set(codigos_nuevos)
    for i, c in enumerate(capas):
        def mal(texto):
            errores.append(f"capas.json, capa {i + 1}: {texto}")

        if not isinstance(c, dict) or c.get("tipo") not in CAMPOS:
            mal(f"tipo desconocido. Tipos: {', '.join(CAMPOS)}")
            continue
        obligatorios, opcionales = CAMPOS[c["tipo"]]
        faltan = [k for k in obligatorios if k not in c]
        sobran = sorted(set(c) - set(obligatorios) - set(opcionales) - {"tipo"})
        if faltan or sobran:
            mal(("faltan " + ", ".join(faltan) + ". " if faltan else "") + ("no existen " + ", ".join(sobran) if sobran else ""))
            continue
        t0, t1 = c.get("t0"), c.get("t1")
        if not (_num(t0) and 0 <= t0 < dur):
            mal(f"t0 debe estar entre 0 y {dur:.2f} s")
        elif t1 is not None and not (_num(t1) and t0 < t1 <= dur + 0.5):
            mal(f"t1 debe ser mayor que t0 y no pasar de {dur:.2f} s")
        for k, (a, b) in RANGOS.items():
            if k in c and not (_num(c[k]) and a <= c[k] <= b):
                mal(f"«{k}» debe ser un número entre {a} y {b}")
        if any(k in c and not _color(c[k]) for k in ("color", "color2")):
            mal("el color debe ser como #FFFFFF")
        if not isinstance(c.get("detras", False), bool):
            mal("«detras» debe ser true o false")
        elif c.get("detras") and not recorte.disponible(motor.config):
            mal("el recorte de personas no está instalado: quita «detras»")
        if c.get("entrada", "fundido") not in ENTRADAS or c.get("salida", "fundido") not in ("fundido", "ninguna"):
            mal(f"entrada: {', '.join(ENTRADAS)}; salida: fundido o ninguna")
        if "ancla" in c:
            validas = persona.ANCLAS_ZOOM if c["tipo"] == "zoom" else persona.ANCLAS
            if c["ancla"] not in validas:
                mal(f"ancla debe ser una de: {', '.join(validas)}")
            elif not persona.disponible(motor.config):
                mal("la detección de personas no está instalada: usa x, y en vez de «ancla»")
        if not isinstance(c.get("seguir", False), bool):
            mal("«seguir» debe ser true o false")
        if c["tipo"] != "texto" and c.get("entrada") == "palabras":
            mal("la entrada «palabras» solo vale para textos")
        if c["tipo"] == "texto":
            if not (isinstance(c["texto"], str) and c["texto"].strip() and len(c["texto"]) <= 600):
                mal("«texto» no puede estar vacío")
            if c.get("fuente") and not buscar_fuente(cliente, motor, c["fuente"]):
                mal(f"no existe la fuente «{c['fuente']}» (mira contexto/guia-capas.md)")
            if c.get("alineacion", "centro") not in ("izquierda", "centro", "derecha"):
                mal("alineacion: izquierda, centro o derecha")
            co, fo = c.get("contorno"), c.get("fondo")
            if co is not None and not (isinstance(co, dict) and _color(co.get("color", "#000000")) and _num(co.get("grosor", 4))
                                       and 0 <= co.get("grosor", 4) <= 40):
                mal('contorno es {"color": "#000000", "grosor": 0-40}')
            if fo is not None and not (isinstance(fo, dict) and _color(fo.get("color", "#000000"))
                                       and all(_num(fo.get(k, 0)) and 0 <= fo.get(k, 0) <= 300 for k in ("margen", "radio"))
                                       and _num(fo.get("opacidad", 1)) and 0 <= fo.get("opacidad", 1) <= 1):
                mal('fondo es {"color", "opacidad", "margen", "radio"}')
            ti = c.get("tiempos")
            if ti is not None and not (isinstance(ti, list) and all(_num(x) for x in ti) and ti == sorted(ti)):
                mal("tiempos es la lista creciente de segundos en que aparece cada palabra")
        if c["tipo"] in ("imagen", "video"):
            ext = IMAGENES if c["tipo"] == "imagen" else VIDEOS
            if not buscar_archivo(cliente, reel, c["archivo"], ext):
                mal(f"no encuentro «{c['archivo']}» dentro de la carpeta del cliente")
        if c["tipo"] == "sonido" and not buscar_sonido(cliente, motor, reel, c["archivo"]):
            mal(f"no encuentro el sonido «{c['archivo']}»")
        if c["tipo"] == "propia":
            if c["codigo"] not in aprobados:
                mal(f"el dibujo «{c['codigo']}» no existe: créalo en editar/codigo/{c['codigo']}.py")
            if not isinstance(c.get("datos", {}), dict):
                mal("«datos» debe ser un objeto")
    quitado = 0.0
    for p in cortes:
        if not (isinstance(p, list) and len(p) == 2 and _num(p[0]) and _num(p[1]) and 0 <= p[0] < p[1] <= dur + 0.5):
            errores.append(f"capas.json: cada corte es [inicio, fin] entre 0 y {dur:.2f} s")
        else:
            quitado += p[1] - p[0]
    if quitado > dur - 0.5:
        errores.append("capas.json: los cortes dejarían el video vacío")
    return errores


def resolver(cliente, motor, reel, d):
    """Copia de las capas con las rutas reales, lista para el programa que las dibuja."""
    aprobados = codigos_aprobados(cliente)
    por_defecto = fuente_por_defecto(cliente, motor)
    out = []
    for c in normal(d)["capas"]:
        c = dict(c)
        if c["tipo"] == "texto":
            c["_fuente"] = buscar_fuente(cliente, motor, c["fuente"]) if c.get("fuente") else por_defecto
        if c["tipo"] in ("imagen", "video"):
            c["_ruta"] = buscar_archivo(cliente, reel, c["archivo"], IMAGENES if c["tipo"] == "imagen" else VIDEOS)
        if c["tipo"] == "sonido":
            c["_ruta"] = buscar_sonido(cliente, motor, reel, c["archivo"])
        if c["tipo"] == "propia":
            if c["codigo"] not in aprobados:
                raise ErrorUsuario(f"El dibujo «{c['codigo']}» no está aprobado o cambió desde que se aprobó")
            c["_ruta"], c["_sha"] = aprobados[c["codigo"]]["ruta"], aprobados[c["codigo"]]["sha"]
        out.append(c)
    carpetas = [carpeta for _, carpeta in _grupos_fuentes(cliente, motor)]
    return {"capas": out, "cortes": normal(d)["cortes"], "fuente": por_defecto, "carpetas_fuentes": carpetas}


# ---------------------------------------------------------------- relojes
def reloj_final(t, cortes):
    """Segundo del video base → segundo del video ya recortado."""
    quitado = 0.0
    for a, b in sorted(cortes):
        if t >= b:
            quitado += b - a
        elif t > a:
            quitado += t - a
    return round(t - quitado, 3)


def contexto_final(contexto, d):
    """El contexto de la versión base, con las capas añadidas y los cortes descontados."""
    d = normal(d)
    out = {**contexto, "graficos": list(contexto.get("graficos") or [])}
    for i, c in enumerate(d["capas"]):
        item = {"id": f"capa{i + 1}", "tipo": c.get("tipo"), "texto": c.get("texto") or c.get("archivo") or c.get("codigo") or "",
                "t0": c.get("t0"), "t1": c.get("t1", c.get("t0", 0) + 0.4)}
        out["graficos"].append(item)
    if d["cortes"]:
        for clave in ("graficos", "subtitulos", "palabras", "escenas"):
            nuevos = []
            for x in out.get(clave) or []:
                if x.get("t0") is None:
                    continue
                a, b = reloj_final(x["t0"], d["cortes"]), reloj_final(x["t1"], d["cortes"])
                if b - a > 0.01:
                    nuevos.append({**x, "t0": a, "t1": b})
            out[clave] = nuevos
    return out


def reubicar(d, mover):
    """Cuando cambian los cortes del montaje: mover(t) → (segundo nuevo, se_conservó)."""
    d = normal(d)
    capas = []
    for c in d["capas"]:
        n = dict(c, t0=mover(c["t0"])[0])
        if "t1" in c:
            n["t1"] = mover(c["t1"])[0]
            if n["t1"] - n["t0"] < 0.1:
                continue
        elif not mover(c["t0"])[1]:
            continue
        if "tiempos" in c:
            n["tiempos"] = [mover(t)[0] for t in c["tiempos"]]
        capas.append(n)
    cortes = [[a, b] for a, b in ((mover(a)[0], mover(b)[0]) for a, b in d["cortes"]) if b - a > 0.05]
    return {"capas": capas, "cortes": cortes}


# ---------------------------------------------------------------- lo que lee Claude
def _guia_persona(motor):
    if not persona.disponible(motor.config):
        return "- No hay detección de personas en este equipo: coloca todo con x, y mirando los fotogramas."
    lugares = ", ".join(f"`{k}` ({v})" for k, v in persona.NOMBRES.items())
    return f"""- **Respecto a la persona** (prefiérelo a x, y cuando el elemento deba acompañarla): `"ancla"` en texto, imagen o video:
  {lugares}. La aplicación calcula la posición en cada tramo y encoge lo que no quepa; si ni así hay sitio (cabeza
  pegada arriba o muy cerca), puede tocarle la cara: compruébalo en `contexto/persona.md`. El texto queda delante de la
  persona, nunca detrás. `dx`, `dy` desplazan desde ahí (fracciones del cuadro). `"seguir": true` hace que el
  elemento se mueva con ella (úsalo si camina o gesticula mucho; si no, déjalo quieto). En `zoom`, `"ancla": "cabeza"` o
  `"pecho"` centra el acercamiento. `contexto/persona.md` dice dónde está en cada segundo.
- En un dibujo a medida, `ayuda.persona(t)` devuelve en píxeles cabeza [x0,y0,x1,y1], pecho [x,y], cintura, cuerpo y
  hombros [x_izq, x_der, y], o None si no se la ve."""


def _guia_detras(motor):
    if not recorte.disponible(motor.config):
        return "- No se puede poner nada detrás de la persona en este equipo."
    return """- **Detrás de la persona**: `"detras": true` en texto, imagen, video o dibujo a medida. Se dibuja sobre el video y la persona
  recortada queda por encima. Para un título gigante que asome por detrás de la cabeza (que la cabeza tape su parte de
  abajo): `"ancla": "tras_cabeza"` con `"detras": true`, sin `dy`; la aplicación lo coloca para que la cabeza tape
  más o menos su tercio inferior. Alternativa a mano: `"ancla": "sobre_cabeza"`,
  `"dy": 0.05` a `0.10` (baja el título para que la cabeza lo tape en parte), `tamano` 220-340, `ancho_max` 1. Debe
  seguir leyéndose: que la cabeza tape como mucho un tercio, y palabras cortas. Lo de detrás se pinta antes que los
  zooms y el color, así que se acerca junto con la imagen. El recorte tarda unos segundos por cada segundo marcado."""


def guia(cliente, motor):
    propias = {g: _listar(c, FUENTES) for g, c in _grupos_fuentes(cliente, motor) if g != "sistema"}
    sistema = [n for n in ("georgiai.ttf", "georgiaz.ttf", "timesi.ttf", "timesbi.ttf", "segoesc.ttf", "Gabriola.ttf", "arialbi.ttf",
                           "ariblk.ttf", "arialbd.ttf", "impact.ttf", "Georgia Italic.ttf", "Georgia Bold Italic.ttf",
                           "Times New Roman Italic.ttf", "Arial Black.ttf", "Impact.ttf", "SnellRoundhand.ttc")
               if buscar_fuente(cliente, motor, n)]
    sonidos = _listar(os.path.join(motor.skill, "sonidos"), AUDIOS) if motor.skill else []
    dibujos = ", ".join(codigos_aprobados(cliente)) or "ninguno"
    return f"""# Capas: `editar/capas.json`

Se aplican **encima del video ya montado**, en cualquier modo, sin volver a editar la toma. Sirven para casi todo lo
visual y de sonido: añadir, mover, quitar, tapar o recortar.

```json
{{"capas": [
  {{"tipo": "texto", "texto": "Hola", "t0": 6.25, "t1": 9.25, "x": 0.5, "y": 0.14, "tamano": 84, "color": "#B48CE0",
    "fuente": "georgiai.ttf", "contorno": {{"color": "#000000", "grosor": 3}}, "sombra": true, "entrada": "fundido"}}
], "cortes": []}}
```

- `x`, `y`: centro del elemento en fracciones del cuadro (0.5, 0.5 es el centro). `tamano`: píxeles sobre 1080 de ancho.
{_guia_persona(motor)}
{_guia_detras(motor)}
- Texto con degradado: `color` y `color2` (de izquierda a derecha).
- Zona segura en vertical: nada importante en el 11 % de arriba ni en el 20 % de abajo. No tapes la cara salvo que lo pidan.
- Las capas se pintan en el orden de la lista (la última queda encima).

| tipo | obligatorio | opcional |
|---|---|---|
| `texto` | texto (usa \\n para saltos), t0, t1 | x, y, tamano, color, fuente, alineacion, ancho_max, interlineado, contorno{{color,grosor}}, sombra, fondo{{color,opacidad,margen,radio}}, rotacion, opacidad, entrada (fundido, subir, pop, palabras, ninguna), salida (fundido, ninguna), tiempos (segundo de cada palabra) |
| `imagen` | archivo, t0, t1 | x, y, ancho (fracción del cuadro), rotacion, opacidad, entrada, salida |
| `video` | archivo, t0, t1 | x, y, ancho (1 = todo el ancho), desde (segundo del archivo), rotacion, opacidad, entrada, salida (sin sonido) |
| `zoom` | t0, t1 | escala (1.3), x, y (punto al que acerca) |
| `desenfoque` | t0, t1 | fuerza |
| `blanco_y_negro` | t0, t1 | |
| `brillo` | t0, t1 | valor (-1 oscuro … 1 claro) |
| `color` | t0, t1 | calidez (-1 frío … 1 cálido), saturacion (1 = igual), contraste (1 = igual), luz (0 = igual), gamma. Para todo el video usa t0 0 y t1 la duración; ponla la primera de la lista para no teñir los textos |
| `destello` | t0, t1 | color, opacidad |
| `sonido` | archivo, t0 | t1, db (volumen, -20 es suave) |
| `propia` | codigo, t0, t1 | datos |

`cortes`: `[[inicio, fin]]` quita esos tramos del video final (imagen y sonido).

**Relojes.** Todos los tiempos son del video **base** (sin cortes de capas). Si `contexto/version.json` indica `cortes` en
la versión revisada, sus notas están en el reloj recortado: súmales lo quitado antes de ese punto.

## Recursos
- Fuentes del cliente: {', '.join(propias.get('cliente', [])) or 'ninguna (puede subirlas en Estilo → Tipografías)'}
- Fuentes de la skill: {', '.join(propias.get('skill', [])) or 'ninguna'}
- Fuentes del sistema útiles: {', '.join(sistema) or '—'}
- Sonidos: {', '.join(sonidos) or '—'}
- Dibujos a medida aprobados: {dibujos}

## Dibujo a medida: `editar/codigo/<nombre>.py`
Solo si las capas anteriores no bastan (animaciones, formas, gráficos). El usuario aprueba el código antes de ejecutarlo.
```python
def dibujar(imagen, t, dur, datos, ayuda):
    # imagen: RGBA transparente (Pillow) del tamaño del video; t: segundos desde t0; dur: t1 - t0
    from PIL import ImageDraw
    d = ImageDraw.Draw(imagen)
    d.rectangle([0, 0, int(ayuda.ancho * min(1, t / dur)), 12], fill=(255, 255, 255, 255))
```
`ayuda.ancho`, `ayuda.alto`, `ayuda.fps`, `ayuda.fuente(tamano, nombre=None)`. Corto, sin red, sin leer ni escribir
archivos y sin ejecutar procesos. Cada fotograma debe depender solo de `t` (no guardes nada entre llamadas): se dibujan
en paralelo y sin orden. Para algo «aleatorio», usa `random.Random(semilla)` con una semilla fija. Se usa con `{{"tipo": "propia", "codigo": "<nombre>", "t0": 1, "t1": 3, "datos": {{}}}}`.
"""
