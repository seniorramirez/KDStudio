"""Motor de la skill «editar-reels-descargandolo» (Windows y Mac). Sus scripts se llaman como subprocesos."""
import os
import re
import shutil
import sys

from ..dominio import capas
from ..util import (ErrorUsuario, dentro, firma, guardar_json, guardar_texto, huella, leer_json, leer_texto, nfc)
from .base import RANGOS, Archivo, Motor, Paso, es_numero, listar, subcarpeta

TIPOS_APOYO = ("ranking", "comparar", "lista", "chat", "bloqueo", "contador", "imagen", "video")
SONIDOS = ("clic", "ding", "glitch", "impacto", "pop", "riser", "whoosh")
MUSICA_AUTO = ("auto:lofi", "auto:synthwave")

MARCA_MINIMA = {"canal": "", "colores": {"azul": "#1400FE", "blanco": "#FFFFFF", "rojo": "#F00A0A", "cian": "#14E6F0",
                "fondo": "#05051F", "resalte_1": "#1979F5", "resalte_2": "#56D8BB", "amarillo": "#F2F20A", "verde": "#22C55E"},
                "sonido": {"lufs": -14, "pico": -1.5, "musica_bajo_voz": 3, "ducking": 3}}
GUIA_MINIMA = """# Mi guía de estilo de reels

> Claude lee este archivo antes de editar cada reel y añade aquí lo que aprende de tus correcciones.

## Mi canal
- Nombre:
- Tema:
- Tono:

## Aprendido en cada reel
"""

RECETA_BASE = {
    "modo": "completo", "confirmada": False,
    "ajuste": {"musica": "", "desde": 0.0, "limpiar_voz": False, "efectos": "auto", "bn": ""},
    "completo": {"quitar": "", "quitar_tiempos": "", "lut": "", "claves": "", "ocultar": "", "corregir": "", "musica": "",
                 "telefono": "", "portada": {"usar": False, "lineas": "", "etiqueta": "", "sub": "", "fotograma": 3.0,
                                             "recortar": False}},
}


def _norm(t):
    import unicodedata
    t = unicodedata.normalize("NFD", str(t).lower())
    return re.sub(r"[^\w ]", "", "".join(c for c in t if unicodedata.category(c) != "Mn")).strip()


def _app(reel, *p):
    return os.path.join(reel, "trabajo", "app", *p)


def _t(reel, *p):
    return os.path.join(reel, "trabajo", *p)


# ---------- reloj: al cambiar los cortes, los segundos del plan se recolocan solos

def reubicar(t, antes, despues):
    """Segundo del reel viejo → segundo de la toma → segundo del reel nuevo. Devuelve (t_nuevo, se_conservó)."""
    acum, fuente = 0.0, None
    for s, e in antes:
        if t <= acum + (e - s) + 1e-6:
            fuente = s + max(0.0, t - acum)
            break
        acum += e - s
    if fuente is None:
        fuente = antes[-1][1] if antes else t
    acum = 0.0
    for s, e in despues:
        if fuente < s - 1e-6:
            return round(acum, 3), False
        if fuente <= e + 1e-6:
            return round(acum + fuente - s, 3), True
        acum += e - s
    return round(acum, 3), False


def reubicar_plan(plan, antes, despues):
    m = lambda t: reubicar(float(t), antes, despues)[0]
    p = dict(plan)
    if p.get("gancho") and es_numero(p["gancho"].get("hasta")):
        p["gancho"] = dict(p["gancho"], hasta=max(1.0, m(p["gancho"]["hasta"])))
    if isinstance(p.get("planos"), list):
        p["planos"] = [dict(x, t=m(x["t"])) for x in p["planos"] if reubicar(x["t"], antes, despues)[1]]
    p["apoyos"] = [y for y in (dict(x, inicio=m(x["inicio"]), fin=m(x["fin"])) for x in p.get("apoyos", []))
                   if y["fin"] - y["inicio"] > 0.3]
    p["tarjetas"] = [dict(x, t=m(x["t"])) for x in p.get("tarjetas", []) if reubicar(x["t"], antes, despues)[1]]
    p["blanco_y_negro"] = [[a, b] for a, b in ((m(a), m(b)) for a, b in p.get("blanco_y_negro", [])) if b - a > 0.2]
    p["barridos"] = [m(t) for t in p.get("barridos", []) if reubicar(t, antes, despues)[1]]
    return p


def reubicar_rangos(texto, antes, despues):
    out = []
    for r in filter(None, texto.split(",")):
        a, b = map(float, r.split("-"))
        a, b = reubicar(a, antes, despues)[0], reubicar(b, antes, despues)[0]
        if b - a > 0.2:
            out.append(f"{a:g}-{b:g}")
    return ",".join(out)


class Descargandolo(Motor):
    id = "descargandolo"
    nombre = "Descargándolo"

    # ---------- carpetas
    def detectar(self, carpeta):
        return bool(subcarpeta(carpeta, "Mi estilo") and subcarpeta(carpeta, "Reels"))

    def mapa(self, carpeta):
        estilo = subcarpeta(carpeta, "Mi estilo") or "Mi estilo"
        return {"reels": subcarpeta(carpeta, "Reels") or "Reels", "tomas": subcarpeta(carpeta, "Tomas") or "Tomas",
                "musica": subcarpeta(carpeta, "Música", "Musica") or "Música", "estilo": estilo,
                "reglas": f"{estilo}/Reglas-de-estilo.md", "marca": f"{estilo}/marca.json",
                "referencias_previas": f"{estilo}/referencias"}

    def crear_cliente(self, carpeta, nombre):
        for d in ("Mi estilo/tipografias", "Mi estilo/referencias", "Tomas", "Música", "Reels"):
            os.makedirs(os.path.join(carpeta, d), exist_ok=True)
        guia = os.path.join(self.skill, "docs", "guia-de-estilo-plantilla.md") if self.skill else ""
        marca = os.path.join(self.skill, "plantillas", "marca.json") if self.skill else ""
        destino_guia = os.path.join(carpeta, "Mi estilo", "Reglas-de-estilo.md")
        destino_marca = os.path.join(carpeta, "Mi estilo", "marca.json")
        if not os.path.exists(destino_guia):
            guardar_texto(destino_guia, (leer_texto(guia) if guia else None) or GUIA_MINIMA)
        if not os.path.exists(destino_marca):
            m = (leer_json(marca) if marca else None) or MARCA_MINIMA
            guardar_json(destino_marca, dict(m, canal=nombre))

    def escribir_proyecto(self, cliente, reel, titulo, fecha, toma):
        for d in ("video/assets", "video/compositions"):
            os.makedirs(os.path.join(reel, d), exist_ok=True)
        guardar_json(os.path.join(reel, "proyecto.json"), {"titulo": titulo, "fecha": fecha, "toma": toma})

    # ---------- relojes y contexto
    def duraciones(self, reel):
        """Duración de cada línea de tiempo: la del reel cortado («completo») y la de la toma ajustada («ajuste»)."""
        out = {}
        c = leer_json(_t(reel, "palabras-corte.json"))
        if c:
            out["completo"] = c.get("duracion")
        a = leer_json(_t(reel, "pistas", "info.json"))
        w = leer_json(_t(reel, "palabras.json"))
        # El modo ajuste dura lo que la toma. «pistas/info.json» también lo reescribe un montaje completo, así que
        # solo sirve si no hay transcripción de la toma.
        if os.path.isdir(_t(reel, "ajuste")):
            out["ajuste"] = (w or {}).get("duracion") or (a or {}).get("duracion")
        return out

    def modo_por_duracion(self, reel, dur):
        iguales = [(abs(d - dur), m) for m, d in self.duraciones(reel).items() if d and abs(d - dur) < 0.2]
        if not iguales:
            return None
        iguales.sort()
        if len(iguales) > 1 and iguales[1][0] - iguales[0][0] < 0.05:
            return None
        return iguales[0][1]

    def contexto(self, cliente, reel, modo):
        vacio = {"subtitulos": [], "palabras": [], "graficos": [], "escenas": [], "cara": None, "ocultar_subs": [],
                 "modo": modo}
        if modo == "completo":
            pal = (leer_json(_t(reel, "palabras-corte.json"), {}) or {}).get("palabras", [])
            vacio["palabras"] = [{"w": p.get("w"), "t0": p.get("s"), "t1": p.get("e")} for p in pal]
            vacio["subtitulos"] = [{"texto": " ".join(p.get("w", "") for p in s.get("palabras", [])), "clave": s.get("clave"),
                                    "t0": s.get("s"), "t1": s.get("e")} for s in leer_json(_t(reel, "subtitulos.json"), []) or []]
            vacio["graficos"] = self._graficos_plan(cliente, reel)
        elif modo in ("ajuste", "toma"):
            pal = (leer_json(_t(reel, "palabras.json"), {}) or {}).get("palabras", [])
            vacio["palabras"] = [{"w": p.get("w"), "t0": p.get("s"), "t1": p.get("e")} for p in pal]
            if modo == "ajuste":
                info = leer_json(_t(reel, "pistas", "info.json"), {}) or {}
                g = [{"id": f"byn{i + 1}", "tipo": "blanco y negro", "texto": "", "t0": a, "t1": b}
                     for i, (a, b) in enumerate(info.get("bn") or [])]
                efectos = leer_json(_t(reel, "ajuste", "efectos.json"), []) or []
                g += [{"id": f"fx{i + 1}", "tipo": "efecto", "texto": os.path.splitext(os.path.basename(x.get("file", "")))[0],
                       "t0": x.get("t"), "t1": round(x.get("t", 0) + 0.35, 3)} for i, x in enumerate(efectos)]
                vacio["graficos"] = g
        return vacio

    def _graficos_plan(self, cliente, reel):
        plan = leer_json(_t(reel, "plan.json"), {}) or {}
        marca = leer_json(self.ruta(cliente, "marca"), {}) or {}
        barra = (marca.get("apoyo") or {}).get("barra_y", 538) / 1920
        top = (marca.get("tarjetas") or {}).get("top", 1250) / 1920
        g = []
        try:
            gancho = plan.get("gancho") or {}
            if gancho.get("lineas"):
                g.append({"id": "gancho", "tipo": "gancho", "texto": " ".join(gancho["lineas"]), "t0": 0,
                          "t1": gancho.get("hasta", 2.0), "caja": [0.05, 240 / 1920, 0.95, 620 / 1920]})
            for i, x in enumerate(plan.get("apoyos", [])):
                g.append({"id": f"apoyo{i + 1}", "tipo": x.get("tipo"), "texto": x.get("titulo") or x.get("pregunta") or "",
                          "t0": x.get("inicio"), "t1": x.get("fin"), "caja": [0, round(barra, 4), 1, 1]})
            for i, x in enumerate(plan.get("tarjetas", [])):
                g.append({"id": f"tarjeta{i + 1}", "tipo": "tarjeta", "texto": x.get("titulo"), "t0": x.get("t"),
                          "t1": x.get("t", 0) + x.get("dur", 2.4), "caja": [0.083, round(top, 4), 0.861, round(top + 0.13, 4)]})
            for i, (a, b) in enumerate(plan.get("blanco_y_negro", [])):
                g.append({"id": f"byn{i + 1}", "tipo": "blanco y negro", "texto": "", "t0": a, "t1": b})
            for i, t in enumerate(plan.get("barridos", [])):
                g.append({"id": f"barrido{i + 1}", "tipo": "barrido", "texto": "", "t0": t - 0.1, "t1": t + 0.16})
        except (TypeError, ValueError, AttributeError):
            pass
        return g

    # ---------- receta (las opciones de montaje que la skill no deja guardadas)
    def receta(self, cliente, reel):
        guardada = leer_json(_app(reel, "receta.json"))
        return guardada if guardada else self.receta_inferida(cliente, reel)

    def receta_inferida(self, cliente, reel):
        import copy
        r = copy.deepcopy(RECETA_BASE)
        finales = self.finales(reel)
        nuevo = nfc(finales[-1]).lower() if finales else ""
        musica = ""
        for m in self.musica(cliente):
            if os.path.splitext(os.path.basename(m))[0].lower() in nuevo:
                musica = m
        if not musica and "lofi" in nuevo:
            musica = "auto:lofi"
        if not musica and "synthwave" in nuevo:
            musica = "auto:synthwave"
        hay_ajuste = os.path.isdir(_t(reel, "ajuste"))
        hay_corte = os.path.isfile(_t(reel, "cortes.json"))
        r["modo"] = "ajuste" if hay_ajuste else "completo"
        info = leer_json(_t(reel, "pistas", "info.json"), {}) or {}
        r["ajuste"].update(musica=musica, limpiar_voz=os.path.isdir(_t(reel, "ajuste", "demucs")),
                           bn=",".join(f"{a:g}-{b:g}" for a, b in (info.get("bn") or []) if hay_ajuste))
        if hay_corte:
            c = leer_json(_t(reel, "cortes.json"), {}) or {}
            r["completo"].update(quitar=c.get("quitar", ""), quitar_tiempos=c.get("quitar_tiempos", ""), musica=musica)
            r["completo"].update(self._inferir_subtitulos(reel))
            r["completo"]["portada"]["usar"] = os.path.isfile(os.path.join(reel, "portada.jpg"))
        return r

    def _inferir_subtitulos(self, reel):
        """Reconstruye claves, correcciones y tramos ocultos comparando subtítulos con palabras."""
        pal = (leer_json(_t(reel, "palabras-corte.json"), {}) or {}).get("palabras", [])
        subs = leer_json(_t(reel, "subtitulos.json"), []) or []
        if not pal or not subs:
            return {}
        limpia = lambda w: w.strip(" ,.;:¡!¿?…\"'«»")
        por_inicio = {round(p["s"], 3): p for p in pal}
        claves, corregir, visibles = [], {}, set()
        for s in subs:
            texto = []
            for w in s.get("palabras", []):
                k = round(w["s"], 3)
                visibles.add(k)
                original = por_inicio.get(k)
                if original:
                    antes = limpia(original["w"])      # «KB,» → «KB»; la coma de puntuación no impide la corrección
                    if antes != w["w"] and "," not in antes + w["w"] and "=" not in antes:
                        corregir[antes] = w["w"]
                texto.append(w["w"])
            frase = " ".join(texto).replace(",", "")
            if s.get("clave") and _norm(frase) and frase not in claves:
                claves.append(frase)
        ocultos, tramo = [], None
        for p in pal:
            if round(p["s"], 3) not in visibles:
                tramo = [tramo[0] if tramo else p["s"], p["e"]]
            elif tramo:
                ocultos.append(tramo)
                tramo = None
        if tramo:
            ocultos.append(tramo)
        return {"claves": ",".join(claves), "corregir": ",".join(f"{a}={b}" for a, b in corregir.items()),
                "ocultar": ",".join(f"{a:g}-{b:g}" for a, b in ocultos)}

    def validar_receta(self, cliente, reel, r):
        errores = []
        if not isinstance(r, dict) or r.get("modo") not in ("ajuste", "completo"):
            return ["receta: «modo» debe ser «ajuste» o «completo»"]
        a, c = r.get("ajuste") or {}, r.get("completo") or {}

        def musica(v):
            if v in ("",) + MUSICA_AUTO:
                return
            if not (isinstance(v, str) and v in self.musica(cliente)):
                errores.append(f"receta: música desconocida «{v}». Opciones: vacío, {', '.join(MUSICA_AUTO + tuple(self.musica(cliente)))}")

        def rangos(v, campo):
            if v != "" and not (isinstance(v, str) and RANGOS.match(v.replace(" ", ""))):
                errores.append(f"receta: «{campo}» debe ser como «2.5-4.4,30-31.5»")

        def texto(v, campo):
            if not isinstance(v, str) or len(v) > 4000 or "\n" in v:
                errores.append(f"receta: «{campo}» debe ser una línea de texto")

        musica(a.get("musica", ""))
        musica(c.get("musica", ""))
        rangos(a.get("bn", ""), "ajuste.bn")
        rangos(c.get("quitar_tiempos", ""), "completo.quitar_tiempos")
        rangos(c.get("ocultar", ""), "completo.ocultar")
        rangos(c.get("telefono", ""), "completo.telefono")
        if not es_numero(a.get("desde", 0)) or a.get("desde", 0) < 0:
            errores.append("receta: «ajuste.desde» debe ser un número de segundos")
        if not isinstance(a.get("limpiar_voz", False), bool):
            errores.append("receta: «ajuste.limpiar_voz» debe ser true o false")
        if a.get("efectos", "auto") not in ("auto", "archivo", "no"):
            errores.append("receta: «ajuste.efectos» debe ser auto, archivo o no")
        q = c.get("quitar", "")
        if not (isinstance(q, str) and re.fullmatch(r"\s*(\d+(-\d+)?(\s*,\s*\d+(-\d+)?)*)?\s*", q)):
            errores.append("receta: «completo.quitar» son números de frase, como «2,5,7-9»")
        texto(c.get("claves", ""), "completo.claves")
        texto(c.get("corregir", ""), "completo.corregir")
        lut = c.get("lut", "")
        if lut:
            p = os.path.abspath(os.path.join(cliente["ruta"], str(lut)))
            if not (p.lower().endswith(".cube") and os.path.isfile(p) and dentro(cliente["ruta"], p)):
                errores.append("receta: el LUT debe ser un .cube dentro de la carpeta del cliente")
        po = c.get("portada") or {}
        for k in ("lineas", "etiqueta", "sub"):
            texto(po.get(k, ""), f"portada.{k}")
        if not es_numero(po.get("fotograma", 3.0)):
            errores.append("receta: «portada.fotograma» es un número de segundos")
        return errores

    def preparar_reel(self, cliente, reel):
        """Antes del primer trabajo: guarda la receta y da por hechos los pasos cuyos archivos ya existen."""
        if os.path.isfile(_app(reel, "receta.json")):
            return
        r = self.receta_inferida(cliente, reel)
        guardar_json(_app(reel, "receta.json"), r)
        estado = {}
        if os.path.isfile(os.path.join(reel, "video", "assets", "base.mp4")) and os.path.isfile(_t(reel, "cortes.json")):
            estado["corte"] = self._firma_corte(r)
            if os.path.isfile(_t(reel, "subtitulos.json")):
                estado["subs"] = self._firma_subs(r, estado["corte"])
            if os.path.isfile(_t(reel, "reel-video.mp4")):
                estado["montaje"] = self._firma_montaje(cliente, reel)
        if os.path.isfile(os.path.join(reel, "portada.jpg")):
            estado["portada"] = self._firma_portada(r)
        guardar_json(_app(reel, "estado.json"), estado)

    def _firma_corte(self, r):
        c = r["completo"]
        return firma(c.get("quitar", "").replace(" ", ""), c.get("quitar_tiempos", "").replace(" ", ""), c.get("lut", ""))

    def _firma_subs(self, r, corte):
        c = r["completo"]
        return firma(c.get("claves", ""), c.get("ocultar", ""), c.get("corregir", ""), corte)

    def _firma_montaje(self, cliente, reel):
        return firma(huella(_t(reel, "plan.json")), huella(_t(reel, "subtitulos.json")),
                     huella(self.ruta(cliente, "marca")), [e["sha"] for e in self.efectos_aprobados(cliente)])

    def _firma_portada(self, r):
        p = r["completo"].get("portada") or {}
        return firma(p.get("lineas", ""), p.get("etiqueta", ""), p.get("sub", ""), p.get("fotograma", 3.0), p.get("recortar"))

    # ---------- efectos propios del cliente
    def efectos_aprobados(self, cliente):
        """Efectos con código que el usuario aprobó y que no han cambiado desde entonces."""
        lista = leer_json(os.path.join(cliente["ruta"], "_editor", "efectos.json"), []) or []
        out = []
        for e in lista:
            p = os.path.join(cliente["ruta"], e.get("archivo", ""))
            if dentro(cliente["ruta"], p) and huella(p) == e.get("sha"):
                out.append(e)
        return out

    def tipos_apoyo(self, cliente):
        return TIPOS_APOYO + tuple(t for e in self.efectos_aprobados(cliente) for t in e.get("tipos", []))

    # ---------- lo que ve y puede tocar Claude
    def archivos_edicion(self, cliente, reel, modo):
        e = []
        if modo == "completo":
            e = [Archivo("plan.json", _t(reel, "plan.json")), Archivo("subtitulos.json", _t(reel, "subtitulos.json")),
                 Archivo("efectos.json", _t(reel, "efectos.json"))]
        else:
            e = [Archivo("ajuste-efectos.json", _app(reel, "efectos-ajuste.json"))]
        e += [Archivo("receta.json", _app(reel, "receta.json")),
              Archivo("estilo/marca.json", self.ruta(cliente, "marca"), sensible=True),
              Archivo("estilo/Reglas-de-estilo.md", self.ruta(cliente, "reglas"), sensible=True)]
        return e

    def valor_inicial(self, cliente, reel, archivo):
        """Contenido de partida de un archivo editable que todavía no existe."""
        if archivo.nombre == "ajuste-efectos.json":
            return leer_texto(_t(reel, "ajuste", "efectos.json"))
        return None

    def archivos_lectura(self, cliente, reel):
        out = {}
        for n in ("palabras-corte.json", "palabras.json", "frases.txt", "cortes.json", "efectos-auto.json"):
            if os.path.isfile(_t(reel, n)):
                out[n] = _t(reel, n)
        for n, p in (("proyecto.json", os.path.join(reel, "proyecto.json")),
                     ("pistas-info.json", _t(reel, "pistas", "info.json"))):
            if os.path.isfile(p):
                out[n] = p
        return out

    def guia(self, cliente):
        doc = leer_texto(os.path.join(self.skill, "SKILL.md"), "") if self.skill else ""
        trozo = doc[doc.find("## 3"):doc.find("## 6")] if "## 3" in doc else ""
        propios = "".join(f"\n- `{t}`: {e.get('como_usarlo', '')}" for e in self.efectos_aprobados(cliente) for t in e.get("tipos", []))
        return f"""# Cómo funciona este montaje (motor Descargándolo)

## Archivos de editar/
- `capas.json`: textos, imágenes, videos, zoom, color, sonidos y cortes encima del video, en cualquier modo
  (ver guia-capas.md).
- `receta.json`: opciones de montaje. «modo» es «ajuste» (toma ya editada: la receta controla sonido, efectos, música y
  blanco y negro) o «completo» (cortes, subtítulos, planos y gráficos). Música: vacío, {', '.join(MUSICA_AUTO)} o {', '.join(self.musica(cliente)) or 'ningún archivo propio'}.
  «ajuste.musica_*»: los niveles están en estilo/marca.json → sonido (musica_bajo_voz, ducking).
- `plan.json` (modo completo): gancho, planos, apoyos, tarjetas, blanco_y_negro, barridos. Segundos del reel ya cortado.
- `subtitulos.json` (modo completo): cámbialo a mano SOLO si no cambias «claves», «ocultar», «corregir» ni los cortes en la receta
  (si los cambias, los subtítulos se regeneran solos y no debes tocar este archivo).
- `efectos.json` (modo completo): efectos de sonido añadidos a mano: [{{"file": "whoosh.wav", "t": 4.6, "db": -31, "max": 0.35}}]
- `ajuste-efectos.json` (modo ajuste): la lista completa de efectos; si la cambias, se usa en lugar de la automática.
- Sonidos disponibles: {', '.join(s + '.wav' for s in SONIDOS)}.
- Si cambias los cortes, NO recalcules los tiempos del plan: la aplicación los recoloca sola.

## Tipos de efectos propios aprobados para este cliente{propios or ': ninguno'}

{trozo}"""

    def validar(self, cliente, reel, cambios, modo):
        """cambios: {nombre: texto nuevo}. Devuelve una lista de errores (vacía si todo vale)."""
        import json
        errores, datos = [], {}
        for nombre, texto in cambios.items():
            if nombre.endswith(".json"):
                try:
                    datos[nombre] = json.loads(texto)
                except ValueError as e:
                    errores.append(f"{nombre}: JSON no válido ({e})")
        if "receta.json" in datos:
            errores += self.validar_receta(cliente, reel, datos["receta.json"])
            if "subtitulos.json" in cambios and not errores:
                vieja, nueva = self.receta(cliente, reel), datos["receta.json"]
                if (self._firma_corte(vieja), self._firma_subs(vieja, "")) != (self._firma_corte(nueva), self._firma_subs(nueva, "")):
                    errores.append("No cambies a la vez subtitulos.json y los cortes/claves de la receta: los subtítulos se regeneran.")
        dur = max([d for d in self.duraciones(reel).values() if d] or [36000])
        if "plan.json" in datos:
            errores += self._validar_plan(cliente, reel, datos["plan.json"], dur)
        if "subtitulos.json" in datos:
            s = datos["subtitulos.json"]
            if not (isinstance(s, list) and all(
                    isinstance(x, dict) and es_numero(x.get("s")) and es_numero(x.get("e")) and isinstance(x.get("palabras"), list)
                    and all(isinstance(p, dict) and isinstance(p.get("w"), str) and es_numero(p.get("s")) and es_numero(p.get("e"))
                            for p in x["palabras"]) for x in s)):
                errores.append('subtitulos.json: debe ser [{"s","e","clave","palabras":[{"w","s","e"}]}]')
        for nombre in ("efectos.json", "ajuste-efectos.json"):
            if nombre in datos:
                errores += self._validar_sonidos(cliente, datos[nombre], nombre)
        if "estilo/marca.json" in datos:
            errores += self._validar_marca(datos["estilo/marca.json"])
        if len(cambios.get("estilo/Reglas-de-estilo.md", "")) > 200_000:
            errores.append("La guía de estilo es demasiado grande")
        return errores

    def _validar_sonidos(self, cliente, lista, nombre):
        if not isinstance(lista, list):
            return [f"{nombre}: debe ser una lista"]
        e = []
        for i, x in enumerate(lista):
            if not (isinstance(x, dict) and isinstance(x.get("file"), str) and es_numero(x.get("t")) and es_numero(x.get("db"))
                    and es_numero(x.get("max", 1))):
                e.append(f"{nombre}[{i}]: necesita file, t y db")
                continue
            f = x["file"]
            conocido = f in {s + ".wav" for s in SONIDOS}
            propio = os.path.isabs(f) and os.path.isfile(f) and dentro(cliente["ruta"], f)
            if not (conocido or propio):
                e.append(f"{nombre}[{i}]: sonido no disponible «{f}»")
        return e

    def _validar_marca(self, m):
        if not isinstance(m, dict):
            return ["marca.json: debe ser un objeto"]
        e = []
        for k, v in (m.get("colores") or {}).items():
            if not (isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v)):
                e.append(f"marca.json: el color «{k}» debe ser como #1400FE")
        if "fuente" in m and not (isinstance(m["fuente"], str) and re.fullmatch(r"[A-Za-z0-9 ]{1,40}", m["fuente"])):
            e.append("marca.json: nombre de fuente no válido")
        for seccion in ("subtitulos", "planos", "apoyo", "tarjetas", "sonido"):
            for k, v in (m.get(seccion) or {}).items():
                if k == "origen":
                    if not (isinstance(v, str) and re.fullmatch(r"\d{1,3}% \d{1,3}%", v)):
                        e.append("marca.json: planos.origen debe ser como «50% 30%»")
                elif not es_numero(v):
                    e.append(f"marca.json: {seccion}.{k} debe ser un número")
        return e

    def _validar_plan(self, cliente, reel, p, dur):
        if not isinstance(p, dict):
            return ["plan.json: debe ser un objeto"]
        e = []
        sobran = set(p) - {"gancho", "planos", "apoyos", "tarjetas", "blanco_y_negro", "barridos"}
        if sobran:
            e.append(f"plan.json: claves desconocidas {sorted(sobran)}")
        en_rango = lambda t: es_numero(t) and -0.01 <= t <= dur + 0.5
        g = p.get("gancho") or {}
        if g and not (isinstance(g.get("lineas", []), list) and all(isinstance(x, str) for x in g.get("lineas", []))
                      and es_numero(g.get("hasta", 2.0))):
            e.append("plan.json: gancho necesita «lineas» (textos) y «hasta» (segundos)")
        pl = p.get("planos", "auto")
        if pl != "auto" and not (isinstance(pl, list) and all(
                isinstance(x, dict) and en_rango(x.get("t")) and x.get("plano") in ("abierto", "cerrado") for x in pl)):
            e.append('plan.json: planos es "auto" o [{"t","plano":"abierto|cerrado"}]')
        anterior = -1
        tipos = self.tipos_apoyo(cliente)
        apoyos = p.get("apoyos", [])
        if not (isinstance(apoyos, list) and all(isinstance(x, dict) for x in apoyos)):
            return e + ["plan.json: apoyos debe ser una lista de objetos"]
        for x in apoyos:
            if x.get("tipo") not in tipos:
                e.append(f"plan.json: tipo de apoyo desconocido «{x.get('tipo')}». Tipos: {', '.join(tipos)}")
            if not (en_rango(x.get("inicio")) and en_rango(x.get("fin")) and x["fin"] > x["inicio"]):
                e.append("plan.json: cada apoyo necesita inicio < fin dentro del video")
                continue
            if x.get("color_sello", "rojo") not in ("rojo", "verde", "azul"):
                e.append("plan.json: color_sello es rojo, verde o azul")
            if "_fuera" in x or "src" in x:
                e.append("plan.json: «src» y «_fuera» son internos y no se pueden poner")
            if x.get("archivo"):
                a = os.path.abspath(os.path.join(reel, str(x["archivo"])))
                if not (os.path.isfile(a) and dentro(cliente["ruta"], a)):
                    e.append(f"plan.json: «{x['archivo']}» no existe dentro de la carpeta del cliente")
        for x in sorted((x for x in apoyos if es_numero(x.get("inicio")) and es_numero(x.get("fin"))), key=lambda x: x["inicio"]):
            if x["inicio"] < anterior - 0.01:
                e.append("plan.json: hay tomas de apoyo que se pisan")
            anterior = x["fin"]
        for x in p.get("tarjetas", []):
            if not (isinstance(x, dict) and en_rango(x.get("t")) and es_numero(x.get("dur", 2.4)) and isinstance(x.get("titulo"), str)
                    and x.get("color", "azul") in ("azul", "rojo")):
                e.append('plan.json: cada tarjeta es {"t","dur","titulo","texto","color":"azul|rojo"}')
        if not all(isinstance(x, list) and len(x) == 2 and en_rango(x[0]) and en_rango(x[1]) and x[1] > x[0]
                   for x in p.get("blanco_y_negro", [])):
            e.append("plan.json: blanco_y_negro es [[inicio, fin]]")
        if not all(en_rango(t) for t in p.get("barridos", [])):
            e.append("plan.json: barridos son segundos dentro del video")
        return e

    # ---------- montaje
    def pasos(self, cliente, reel, salida):
        """Órdenes para producir «salida». Solo se rehace lo que cambió desde el último montaje."""
        skill = self.exigir_skill()
        r = self.receta(cliente, reel)
        errores = self.validar_receta(cliente, reel, r)
        if errores:
            raise ErrorUsuario("\n".join(errores))
        s = lambda n: os.path.join(skill, "scripts", n)
        py = self.python
        toma = self.toma(cliente, reel)
        datos = leer_json(os.path.join(reel, "proyecto.json"), {}) or {}
        if not toma and (r["modo"] == "ajuste" or not os.path.isfile(os.path.join(reel, "video", "assets", "base.mp4"))
                         or datos.get("toma")):
            # La skill lee la toma de proyecto.json: si apunta fuera del cliente, montaría con otro archivo.
            raise ErrorUsuario(f"La toma de este video no está dentro de la carpeta del cliente: «{datos.get('toma') or '(sin toma)'}». "
                               "Elige una toma en «Opciones de montaje».")
        propio = lambda rel: os.path.join(cliente["ruta"], rel) if rel and not rel.startswith("auto:") else rel
        sal = os.path.join(reel, salida)

        if r["modo"] == "ajuste":
            a = r["ajuste"]

            def orden():
                argv = [py, s("ajustar.py"), f"--proyecto={reel}", f"--toma={toma}", f"--musica={propio(a.get('musica', ''))}",
                        f"--desde={a.get('desde', 0)}", f"--bn={a.get('bn', '').replace(' ', '')}", f"--salida={sal}"]
                efectos = a.get("efectos", "auto")
                if efectos == "archivo":
                    if not os.path.isfile(_app(reel, "efectos-ajuste.json")):
                        raise ErrorUsuario("No hay lista de efectos propia (ajuste-efectos.json)")
                    efectos = _app(reel, "efectos-ajuste.json")
                argv.append(f"--efectos={efectos}")
                if a.get("limpiar_voz"):
                    argv.append("--limpiar-voz")
                return argv

            return [Paso("Sonido, efectos y color (modo ajuste)", orden, cwd=reel)]

        c = r["completo"]
        estado = leer_json(_app(reel, "estado.json"), {}) or {}
        marcar = lambda **kw: (estado.update(kw), guardar_json(_app(reel, "estado.json"), estado))
        firma_corte = self._firma_corte(r)
        firma_subs = self._firma_subs(r, firma_corte)
        antes = {}
        montar = {}

        def antes_cortar():
            antes["seg"] = (leer_json(_t(reel, "cortes.json"), {}) or {}).get("segmentos")

        def despues_cortar():
            nuevos = (leer_json(_t(reel, "cortes.json"), {}) or {}).get("segmentos")
            viejos = antes.get("seg")
            if viejos and nuevos and viejos != nuevos:
                plan = leer_json(_t(reel, "plan.json"))
                if plan:
                    guardar_json(_t(reel, "plan.json"), reubicar_plan(plan, viejos, nuevos))
                efectos = leer_json(_t(reel, "efectos.json"))
                if efectos:
                    guardar_json(_t(reel, "efectos.json"), [dict(x, t=reubicar(x["t"], viejos, nuevos)[0]) for x in efectos
                                                           if reubicar(x["t"], viejos, nuevos)[1]])
                if os.path.isfile(capas.ruta(reel)):
                    guardar_json(capas.ruta(reel), capas.reubicar(capas.leer(reel), lambda t: reubicar(t, viejos, nuevos)))
                if c.get("telefono"):
                    c["telefono"] = reubicar_rangos(c["telefono"], viejos, nuevos)
                    guardar_json(_app(reel, "receta.json"), r)
            marcar(corte=firma_corte)

        def toca_montar():
            if "si" not in montar:
                montar["si"] = (estado.get("montaje") != self._firma_montaje(cliente, reel)
                                or not os.path.isfile(_t(reel, "reel-video.mp4")))
            return montar["si"]

        def orden_reel():
            efectos = self.efectos_aprobados(cliente)
            if not efectos:
                return [py, s("reel.py"), f"--proyecto={reel}"]
            lista = _app(reel, "efectos-aprobados.json")
            guardar_json(lista, [{"ruta": os.path.join(cliente["ruta"], e["archivo"]), "sha": e["sha"]} for e in efectos])
            cargador = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugins", "ejecutar_reel.py")
            return [py, cargador, skill, lista, f"--proyecto={reel}"]

        def npx(*args):
            def orden():
                if not self.h.npx:
                    raise ErrorUsuario("Falta Node (npx) para renderizar")
                return [self.h.npx, "--yes", "hyperframes", *args]
            return orden

        video = os.path.join(reel, "video")
        pasos = [
            *self.pasos_transcribir(cliente, reel),
            Paso("Cortar silencios y tomas", lambda: [py, s("cortar.py"), f"--proyecto={reel}", f"--quitar={c.get('quitar', '').replace(' ', '')}",
                 f"--quitar-tiempos={c.get('quitar_tiempos', '').replace(' ', '')}",
                 f"--lut={propio(c.get('lut', ''))}"], cwd=reel,
                 si=lambda: estado.get("corte") != firma_corte or not all(os.path.isfile(x) for x in (
                     os.path.join(video, "assets", "base.mp4"), _t(reel, "cortes.json"), _t(reel, "palabras-corte.json"))),
                 antes=antes_cortar, despues=despues_cortar, clave="cortar"),
            Paso("Subtítulos", lambda: [py, s("subtitulos.py"), f"--proyecto={reel}", f"--claves={c.get('claves', '')}",
                 f"--ocultar={c.get('ocultar', '').replace(' ', '')}", f"--corregir={c.get('corregir', '')}"], cwd=reel,
                 si=lambda: estado.get("subs") != firma_subs or not os.path.isfile(_t(reel, "subtitulos.json")),
                 despues=lambda: marcar(subs=firma_subs), clave="subtitulos"),
            # reel.py resuelve las rutas de «apoyos[].archivo» contra la carpeta actual: tiene que ser la del reel
            Paso("Montar la composición", orden_reel, cwd=reel, si=toca_montar),
            Paso("Comprobar la composición", npx("check"), cwd=video, si=toca_montar),
            Paso("Renderizar (tarda varios minutos)", npx("render", ".", "-o", "../trabajo/reel-video.mp4"), cwd=video,
                 si=toca_montar, despues=lambda: marcar(montaje=self._firma_montaje(cliente, reel))),
            Paso("Mezclar sonido y masterizar", lambda: [py, s("mezcla.py"), f"--proyecto={reel}",
                 f"--video={_t(reel, 'reel-video.mp4')}", f"--salida={sal}", f"--musica={propio(c.get('musica', ''))}",
                 f"--telefono={c.get('telefono', '').replace(' ', '')}"], cwd=reel),
        ]
        po = c.get("portada") or {}
        portada = os.path.join(reel, "portada.jpg")
        if po.get("lineas"):
            def guardar_anterior():
                if os.path.isfile(portada):
                    n = 1
                    while os.path.exists(os.path.join(reel, f"portada-anterior-{n}.jpg")):
                        n += 1
                    shutil.copy2(portada, os.path.join(reel, f"portada-anterior-{n}.jpg"))

            def orden_portada():
                argv = [py, s("miniatura.py"), "portada", f"--proyecto={reel}", f"--lineas={po['lineas']}",
                        f"--etiqueta={po.get('etiqueta', '')}", f"--sub={po.get('sub', '')}",
                        f"--fotograma={po.get('fotograma', 3.0)}", f"--salida={portada}"]
                return argv + (["--rostro=auto"] if po.get("recortar") else [])

            pasos.append(Paso("Miniatura", orden_portada, cwd=reel, antes=guardar_anterior,
                              si=lambda: estado.get("portada") != self._firma_portada(r) or not os.path.isfile(portada),
                              despues=lambda: marcar(portada=self._firma_portada(r))))
        if po.get("usar"):
            pasos.append(Paso("Poner la miniatura en el primer fotograma", lambda: [py, s("miniatura.py"), "primer-fotograma",
                              f"--video={sal}", f"--portada={portada}", f"--salida={sal}"], cwd=reel,
                              si=lambda: os.path.isfile(portada)))
        return pasos

    def pasos_transcribir(self, cliente, reel):
        skill = self.exigir_skill()
        return [Paso("Transcribir la toma (puede tardar)",
                     lambda: [self.python, os.path.join(skill, "scripts", "transcribir.py"), f"--proyecto={reel}"], cwd=reel,
                     si=lambda: not os.path.isfile(_t(reel, "palabras.json")), clave="transcribir")]

    # Archivos de estado que se copian antes y después de montar, para poder deshacer.
    def archivos_de_estado(self, reel):
        return [_t(reel, n) for n in ("plan.json", "subtitulos.json", "efectos.json", "cortes.json", "palabras-corte.json",
                                      "efectos-auto.json")] + [_app(reel, "receta.json"), _app(reel, "efectos-ajuste.json"),
                                                              _t(reel, "ajuste", "efectos.json"), capas.ruta(reel)]
