"""Motor de la skill «editar-reels-codex» (Mac). SIN VERIFICAR: su código no estaba disponible al escribir esto.

Lo que se sabe sale de LEEME-PROGRAMADOR.md y del reel de ejemplo. La aplicación llama a la skill instalada y no
copia su código. Las órdenes de montaje se pueden corregir en config.json → motores.codex.pasos.
"""
import os
import re

from ..dominio import capas
from ..util import ErrorUsuario, dentro, firma, guardar_json, guardar_texto, huella, leer_json, leer_texto
from .base import Archivo, Motor, Paso, listar, subcarpeta

PASOS = [
    {"titulo": "Cortar", "argv": ["{python}", "{skill}/scripts/cut.py", "--keep", "trabajo/keep.json"],
     "si_cambia": ["trabajo/keep.json"]},
    {"titulo": "Subtítulos", "argv": ["{python}", "{skill}/scripts/captions.py"],
     "si_cambia": ["trabajo/keep.json", "trabajo/frases.txt"]},
    {"titulo": "Montaje y puerta final", "argv": ["{python}", "{skill}/scripts/montar.py", "--work", "trabajo", "--final", "{salida}"]},
]

GUIA_REGLAS = "# Guía de estilo\n\n## Aprendido en cada reel\n"


class Codex(Motor):
    id = "codex"
    nombre = "Codex"
    verificado = False

    def _videos(self, carpeta):
        v = subcarpeta(carpeta, "VIDEOS", "Videos")
        return v if v and subcarpeta(os.path.join(carpeta, v), "reels") else None

    def detectar(self, carpeta):
        return bool(self._videos(carpeta))

    def _buscar(self, carpeta, nombres, es_carpeta, niveles=3):
        """Busca «marca» o la guía de estilo a poca profundidad (la posición exacta no está documentada)."""
        buscados = {n.lower() for n in nombres}
        for raiz, dirs, archivos in os.walk(carpeta):
            rel = os.path.relpath(raiz, carpeta)
            nivel = 0 if rel == "." else rel.count(os.sep) + 1
            dirs[:] = sorted(d for d in dirs if d.lower() not in ("reels", "tomas", "_editor", "node_modules")) if nivel < niveles else []
            for n in (dirs if es_carpeta else archivos):
                if n.lower() in buscados:
                    return os.path.relpath(os.path.join(raiz, n), carpeta).replace("\\", "/")
        return None

    def mapa(self, carpeta):
        v = self._videos(carpeta) or "VIDEOS"
        base = os.path.join(carpeta, v)
        reglas = self._buscar(carpeta, ["Reglas-de-estilo.md"], False) or "TEXTOS/Reglas-de-estilo.md"
        marca = self._buscar(carpeta, ["marca"], True)
        return {"reels": f"{v}/{subcarpeta(base, 'reels') or 'reels'}", "tomas": f"{v}/{subcarpeta(base, 'tomas') or 'tomas'}",
                "musica": f"{v}/musica", "marca_carpeta": marca or f"{v}/marca", "reglas": reglas, "marca": None, "estilo": None}

    def crear_cliente(self, carpeta, nombre):
        for d in ("VIDEOS/tomas", "VIDEOS/reels", "VIDEOS/musica", "VIDEOS/marca/logos", "TEXTOS"):
            os.makedirs(os.path.join(carpeta, d), exist_ok=True)
        reglas = os.path.join(carpeta, "TEXTOS", "Reglas-de-estilo.md")
        if not os.path.exists(reglas):
            guardar_texto(reglas, GUIA_REGLAS)

    def escribir_proyecto(self, cliente, reel, titulo, fecha, toma):
        tomas = [os.path.relpath(toma, reel).replace("\\", "/")] if toma else []
        guardar_json(os.path.join(reel, "proyecto.json"), {"titulo": titulo, "cliente": cliente["nombre"], "fecha": fecha, "tomas": tomas})

    def duraciones(self, reel):
        w = leer_json(os.path.join(reel, "trabajo", "words.json"))
        return {"completo": w.get("duration")} if isinstance(w, dict) else {}

    def modo_por_duracion(self, reel, dur):
        d = self.duraciones(reel).get("completo")
        return "completo" if not d or abs(d - dur) < 0.5 else None

    def contexto(self, cliente, reel, modo):
        leer = lambda rel, d: leer_json(os.path.join(reel, rel), d) or d
        vacio = {"subtitulos": [], "palabras": [], "graficos": [], "escenas": [], "cara": None, "ocultar_subs": [], "modo": modo}
        if modo != "completo":
            return vacio
        m = leer("graficos/recursos/montaje.json", {})
        cajas = {g.get("id"): g.get("caja") for g in leer("trabajo/capas/cajas.json", {}).get("graficos", [])}
        vacio["graficos"] = [{"id": g.get("id"), "tipo": g.get("tipo"), "texto": g.get("texto"), "t0": g.get("t0"),
                              "t1": g.get("t1"), "caja": cajas.get(g.get("id"))} for g in m.get("graficos", [])]
        vacio["subtitulos"] = [{"texto": c.get("text"), "clave": c.get("key"), "t0": c.get("start"), "t1": c.get("end")}
                               for c in leer("trabajo/captions.json", [])]
        w = leer("trabajo/words.json", {})
        vacio["palabras"] = [{"w": x.get("w"), "t0": x.get("start"), "t1": x.get("end")}
                             for x in (w.get("words") if isinstance(w, dict) else w) or []]
        vacio["ocultar_subs"] = m.get("ocultar_subs", [])
        vacio["cara"] = m.get("cara")
        vacio["escenas"] = self._escenas(reel)
        return vacio

    def _escenas(self, reel):
        """Momentos de las escenas propias, si el revisor anterior ya los calculó (no se ejecuta código al revisar)."""
        out = []
        for carpeta in ("trabajo/revision",):
            d = os.path.join(reel, carpeta)
            for n in listar(d, (".json",)):
                if not n.startswith("escena-"):
                    continue
                j = leer_json(os.path.join(d, n))
                items = j if isinstance(j, list) else (j or {}).get("graficos") or (j or {}).get("plan") or []
                out += [{"escena": n[7:-5], "tipo": i.get("tipo"), "texto": i.get("texto"), "t0": i.get("desde"), "t1": i.get("hasta")}
                        for i in items if isinstance(i, dict) and "desde" in i]
        return out

    def receta(self, cliente, reel):
        return leer_json(os.path.join(reel, "trabajo", "app", "receta.json")) or {"modo": "completo", "confirmada": False}

    def validar_receta(self, cliente, reel, r):
        return [] if isinstance(r, dict) and r.get("modo") == "completo" else ["receta: en Codex el modo es «completo»"]

    def preparar_reel(self, cliente, reel):
        destino = os.path.join(reel, "trabajo", "app", "estado.json")
        if not os.path.isfile(destino):
            # Sin montaje previo conocido, lo que ya está en disco se da por montado.
            guardar_json(destino, {p: huella(os.path.join(reel, p)) for p in ("trabajo/keep.json", "trabajo/frases.txt")})

    def efectos_aprobados(self, cliente):
        lista = leer_json(os.path.join(cliente["ruta"], "_editor", "efectos.json"), []) or []
        return [e for e in lista if dentro(cliente["ruta"], os.path.join(cliente["ruta"], e.get("archivo", "")))
                and huella(os.path.join(cliente["ruta"], e["archivo"])) == e.get("sha")]

    def archivos_edicion(self, cliente, reel, modo):
        t = lambda n: os.path.join(reel, "trabajo", n)
        e = [Archivo("plan.json", t("plan.json")), Archivo("keep.json", t("keep.json")), Archivo("frases.txt", t("frases.txt"))]
        escenas = os.path.join(reel, "graficos", "escenas")
        e += [Archivo(f"escenas/{n}", os.path.join(escenas, n), sensible=True, codigo=True) for n in listar(escenas, (".html",))]
        reglas = self.ruta(cliente, "reglas")
        if reglas:
            e.append(Archivo("estilo/Reglas-de-estilo.md", reglas, sensible=True))
        return e

    def valor_inicial(self, cliente, reel, archivo):
        return None

    def archivos_lectura(self, cliente, reel):
        out = {}
        for n in ("proyecto.json", "trabajo/words.json", "trabajo/captions.json", "trabajo/tomas-mapa.json",
                  "graficos/recursos/montaje.json", "graficos/recursos/cara.json", "trabajo/capas/cajas.json"):
            p = os.path.join(reel, n)
            if os.path.isfile(p):
                out[os.path.basename(n)] = p
        return out

    def guia(self, cliente):
        doc = leer_texto(os.path.join(self.skill, "SKILL.md"), "") if self.skill else ""
        return f"""# Cómo funciona este montaje (motor Codex)

## Archivos de editar/
- `keep.json`: {{"segments":[[inicio,fin]], "fixes":{{"mal":"bien"}}}} en segundos de la TOMA original.
- `frases.txt`: subtítulos, trozos separados con «|» y la palabra clave entre «*».
- `plan.json`: estilo, subtítulos, cámara, gráficos anclados a palabras, música y escenas propias. Segundos del video CORTADO.
- `escenas/*.html`: escenas animadas. Pintado determinista (solo dependen de t), fondo transparente, sin red.

{doc}"""

    def validar(self, cliente, reel, cambios, modo):
        import json
        errores = []
        for nombre, texto in cambios.items():
            if nombre.endswith(".json"):
                try:
                    d = json.loads(texto)
                except ValueError as e:
                    errores.append(f"{nombre}: JSON no válido ({e})")
                    continue
                if nombre == "keep.json" and not (isinstance(d, dict) and isinstance(d.get("segments"), list) and all(
                        isinstance(s, list) and len(s) == 2 and s[1] > s[0] for s in d["segments"])):
                    errores.append("keep.json: segments debe ser [[inicio, fin]]")
                if nombre == "plan.json":
                    if not isinstance(d, dict):
                        errores.append("plan.json: debe ser un objeto")
                    else:
                        for e in d.get("escenas") or []:
                            if not re.fullmatch(r"[\w\-./ ]+\.html", str(e.get("html", ""))) or ".." in str(e.get("html", "")):
                                errores.append("plan.json: ruta de escena no válida")
        return errores

    def pasos(self, cliente, reel, salida):
        skill = self.exigir_skill()
        estado_ruta = os.path.join(reel, "trabajo", "app", "estado.json")
        estado = leer_json(estado_ruta, {}) or {}
        plantillas = self.config.motor(self.id).get("pasos") or PASOS
        cambiados = {p: huella(os.path.join(reel, p)) for pl in plantillas for p in pl.get("si_cambia", [])}
        pendientes = {p for p, h in cambiados.items() if estado.get(p) != h}
        valores = {"{python}": self.python, "{skill}": skill, "{reel}": reel, "{salida}": salida}

        def orden(plantilla):
            def f():
                argv = []
                for a in plantilla["argv"]:
                    for k, v in valores.items():
                        a = a.replace(k, v)
                    argv.append(a)
                if len(argv) > 1 and argv[1].endswith(".py") and not os.path.isfile(argv[1]):
                    raise ErrorUsuario(f"No encuentro {argv[1]}. Corrige config.json → motores.codex.pasos.")
                return argv
            return f

        pasos = []
        for pl in plantillas:
            condicion = None
            if pl.get("si_cambia"):
                condicion = (lambda archivos: lambda: any(p in pendientes for p in archivos))(pl["si_cambia"])
            pasos.append(Paso(pl["titulo"] + " (Codex)", orden(pl), cwd=reel, si=condicion))
        pasos[-1].despues = lambda: guardar_json(estado_ruta, {**estado, **cambiados})
        return pasos

    def archivos_de_estado(self, reel):
        return [os.path.join(reel, p) for p in ("trabajo/plan.json", "trabajo/keep.json", "trabajo/frases.txt",
                                                "trabajo/words.json", "trabajo/captions.json")] + [capas.ruta(reel)]
