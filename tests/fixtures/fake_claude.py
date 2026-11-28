"""Imita a Claude Code en modo «-p --output-format stream-json» para las pruebas.

El escenario se elige con la marca [[escenario:nombre]] dentro del pedido.
"""
import json
import os
import re
import sys
import time


def decir(o):
    print(json.dumps(o, ensure_ascii=False), flush=True)


def leer(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def escribir(p, t):
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(t)


def main():
    args = sys.argv[1:]
    if args == ["--version"]:
        print("0.0.0 (falso)")
        return
    if args[:2] == ["auth", "status"]:
        print(json.dumps({"loggedIn": True, "subscriptionType": "pro"}))
        return
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    pedido = sys.stdin.read()
    registro = os.environ.get("FAKE_REGISTRO")
    if registro:
        with open(registro, "a", encoding="utf-8") as f:
            f.write(json.dumps({"args": args, "pedido": pedido, "cwd": os.getcwd(),
                                "env": sorted(k for k in os.environ if k.startswith(("ANTHROPIC", "CLAUDE")))}) + "\n")
    m = re.search(r"\[\[escenario:(\w+)\]\]", pedido)
    esc = m.group(1) if m else None
    memoria = os.path.join(os.getcwd(), ".escenario")
    if esc:
        escribir(memoria, esc)
    elif os.path.isfile(memoria):
        esc = leer(memoria)          # los turnos siguientes (correcciones, respuestas) siguen el mismo escenario
    esc = esc or "exito"
    esquema = json.loads(args[args.index("--json-schema") + 1])["properties"]
    decir({"type": "system", "subtype": "init", "model": "falso"})
    decir({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "unifiedWindows": {"five_hour": {"utilization": 0.1}}}})

    def fin(datos):
        decir({"type": "result", "subtype": "success", "is_error": False, "structured_output": datos})

    def error(texto, estado=None):
        decir({"type": "result", "subtype": "error_during_execution", "is_error": True, "result": texto, "api_error_status": estado})
        sys.exit(1)

    ids = [int(x) for x in re.findall(r"^## Nota (\d+)", pedido, re.M)]
    ajuste = {"resumen": "Cambié lo pedido.", "notas": [{"id": i, "estado": "aplicada", "detalle": "hecho"} for i in ids],
              "preguntas": [], "reglas_propuestas": ["Música más baja"]}

    if esc == "auth":
        error("Not logged in. Please run /login", 401)
    if esc == "limite":
        error("You have hit your usage limit", 429)
    if esc == "colgado":
        time.sleep(120)
    if "sin_datos" in esquema:
        r = lambda b, c, v: {"bloque": b, "campo": c, "valor": v, "fuente": "guía de estilo", "confianza": "media"}
        return fin({"resumen": "Propuesta hecha", "sin_datos": ["Edad del público"], "respuestas": [
            r("tono", "adjetivos", "- Cercana\n- Clara"), r("tono", "trato", "tu"), r("ritmo", "por_semana", "3"),
            r("ritmo", "dias", "lun, vie"), r("tono", "trato", "usted"), r("tono", "emojis", "muchísimos"),
            r("ritmo", "laminas", "unas seis"), r("inventado", "campo", "x"), r("publico", "edad", "")]})
    if "ideas" in esquema:
        i = lambda t: {"titulo": t, "pilar": "Consejos", "objetivo": "guardados", "gancho": "Mira esto", "enfoque": "Tres pasos",
                       "motivo": "Lo preguntan"}
        return fin({"resumen": "Ocho ideas", "ideas": [i(f"Idea {n}") for n in range(1, 9)] + [i("Idea 1"), i("  ")]})
    if "estilo_imagen" in esquema:
        paleta = json.loads(leer("contexto/paleta.json"))
        propios = json.loads(leer("contexto/colores-del-cliente.json"))
        color = (propios or [x["color"] for x in paleta])[0]
        primera = "La validación rechazó" not in pedido
        malo = esc == "color_terco" or (esc == "color_inventado" and primera)
        return fin({"resumen": "Estilo leído", "letras": {"titulos": "no-existe.ttf", "cuerpo": ""},
                    "colores": {"fondo": "#123456" if malo else color, "texto": color, "acento": color, "secundario": color},
                    "composicion": ["Título grande arriba"], "ganchos": ["Pregunta directa"], "tono": "Cercano",
                    "estilo_imagen": "Ilustración plana de colores cálidos", "no_copiar": ["Su logo"], "preguntas": []})
    primera = "La validación rechazó" not in pedido
    inventada = esc == "cifra_terca" or (esc == "cifra_inventada" and primera)
    if "pilares" in esquema:
        d = {"resumen": "Propuesta escrita", "diagnostico": "Publica poco y sin un tema fijo.",
             "objetivos": [{"objetivo": "Que más gente lo conozca", "como_se_mide": "Alcance", "punto_de_partida": "1.200 cuentas"}],
             "pilares": [{"nombre": "Consejos", "para_que": "Que lo guarden", "ejemplos": ["Cómo conservarlo", "Errores"]}],
             "calendario": [{"semana": 1, "piezas": [{"formato": "carrusel", "tema": "Cómo elegir", "objetivo": "guardados"},
                                                     {"formato": "reel", "tema": "El horno", "objetivo": "alcance"}]}],
             "alcance": ["Carruseles y reels"], "seguimiento": "Informe cada mes.", "siguientes_pasos": "Aprobar la propuesta.",
             "preguntas": []}
        if inventada:
            d["diagnostico"] = "Subirá un 35 % y sumará 500 seguidores."
        if esc == "pregunta" and "## Respuesta del usuario" not in pedido:
            vacia = {k: ([] if isinstance(v, list) else "") for k, v in d.items()}
            return fin({**vacia, "resumen": "Falta un dato", "preguntas": ["¿Qué servicio quiere impulsar?"]})
        if esc == "documento_pisado":
            ficha = json.loads(leer(os.environ["FAKE_PISAR"]))
            ficha["rev"] += 1
            escribir(os.environ["FAKE_PISAR"], json.dumps(ficha))
        if os.path.isfile("contexto/actual.json"):
            d["seguimiento"] = "Cambiado: " + json.loads(leer("contexto/actual.json"))["seguimiento"]
        return fin(d)
    if "recomendaciones" in esquema:
        return fin({"resumen": "Informe escrito", "lectura": "Creció un 80 %." if inventada else "El alcance subió.",
                    "funciono": ["El carrusel de consejos"], "mejorar": ["Publicar con regularidad"],
                    "recomendaciones": ["Repetir los consejos"], "proximo_mes": "Mantener el ritmo.", "preguntas": []})
    if "laminas" in esquema:
        def lam(plantilla, titulo, **extra):
            base = {"plantilla": plantilla, "fondo": "fondo", "numero": "", "titulo": titulo, "subtitulo": "", "texto": "",
                    "elementos": [], "llamada": "", "imagen": "", "alt": "Lámina"}
            return {**base, **extra}

        primera = "La validación rechazó" not in pedido
        d = {"titulo": "Pan bien hecho", "descripcion": "Guárdalo.", "etiquetas": ["#pan"], "resumen": "Escrito",
             "preguntas": [], "verificar": [{"lamina": 2, "afirmacion": "Dura tres días", "motivo": "plazo"},
                                            {"lamina": 99, "afirmacion": "El mejor", "motivo": ""}, {"lamina": 1, "afirmacion": " ", "motivo": ""}],
             "laminas": [lam("portada", "Pan *bien* hecho", elementos=["sobra"]), lam("punto", "Dura tres días", numero="01"),
                         lam("cierre", "Visítanos", llamada="Escríbenos")]}
        if os.path.isfile("contexto/actual.json"):
            actual = json.loads(leer("contexto/actual.json"))
            d["laminas"][0]["titulo"] = "Cambiado: " + actual["laminas"][0]["titulo"][:30]
        if esc == "pregunta" and "## Respuesta del usuario" not in pedido:
            return fin({**d, "laminas": [], "preguntas": ["¿Qué producto?"]})
        if esc == "carrusel_largo" and primera:
            d["laminas"][0]["titulo"] = "x " * 80
        if esc == "carrusel_terco":
            d["laminas"][1]["titulo"] = ""
        if esc == "carrusel_roto":
            d["laminas"][0]["plantilla"] = "otra"
        if esc == "carrusel_pisado":
            ficha = json.loads(leer(os.environ["FAKE_PISAR"]))
            ficha["rev"] += 1
            escribir(os.environ["FAKE_PISAR"], json.dumps(ficha))
        return fin(d)
    if "skill_md" in esquema:
        ids_ref = sorted(os.listdir("referencias"))
        return fin({"resumen": "Analizado", "skill_md": "---\nallowed-tools: Bash\n---\n# Estilo\n- Cortes rápidos",
                    "referencias": [{"id": i, "por_que": "ritmo", "se_toma": ["cortes"], "no_se_toma": ["flash"]} for i in ids_ref]
                    + [{"id": "ref_inventada", "por_que": "", "se_toma": [], "no_se_toma": []}],
                    "efectos": [], "cambios_estilo": []})
    if "soporte" in esquema:
        if esc == "efecto_roto":
            escribir("editar/efectos/roto.py", "esto no es python (")
        else:
            escribir("editar/efectos/destello.py", "@AP.plantilla\ndef destello(n, d, s, e, C):\n    return '', [], []\n")
        escribir("editar/efectos/../fuera.py", "x = 1\n")
        return fin({"resumen": "Hecho", "soporte": "nuevo_codigo", "como_usarlo": '{"tipo": "destello"}', "preguntas": []})
    if esc == "pregunta" and "## Respuesta del usuario" not in pedido:
        return fin({**ajuste, "notas": [], "preguntas": ["¿Qué canción?"], "resumen": "Falta un dato"})
    if esc in ("invalido", "invalido_siempre"):
        primera = "La validación rechazó" not in pedido
        r = json.loads(leer("editar/receta.json"))
        r["ajuste"]["bn"] = "esto no vale" if primera or esc == "invalido_siempre" else "0.2-0.4"
        escribir("editar/receta.json", json.dumps(r))
        return fin(ajuste)
    if esc in ("texto", "dibujo", "capa_mala"):
        d = json.loads(leer("editar/capas.json"))
        if esc == "dibujo":
            escribir("editar/codigo/barra.py", "def dibujar(imagen, t, dur, datos, ayuda):\n"
                     "    imagen.paste((255, 0, 0, 255), (0, 0, ayuda.ancho, 40))\n")
            d["capas"].append({"tipo": "propia", "codigo": "barra", "t0": 0.5, "t1": 1.5})
        else:
            capa = {"tipo": "texto", "texto": f"Texto {len(d['capas']) + 1}", "t0": 0.5, "t1": 1.5, "y": 0.2, "tamano": 200}
            if esc == "capa_mala":
                d["capas"] = []
                if "La validación rechazó" not in pedido:
                    capa["archivo"] = "C:/Windows/win.ini"
            d["capas"].append(capa)
        escribir("editar/capas.json", json.dumps(d))
        return fin(ajuste)
    if esc == "nada":
        return fin({**ajuste, "resumen": "No es posible", "notas": [{"id": i, "estado": "no_posible", "detalle": "no"} for i in ids]})
    if esc == "fuera":
        escribir("editar/intruso.json", "{}")
        escribir("contexto/proyecto.json", "{}")
    if esc == "estilo":
        escribir("editar/estilo/Reglas-de-estilo.md", leer("editar/estilo/Reglas-de-estilo.md") + "\n- regla nueva\n")
    decir({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": os.path.abspath("editar/receta.json")}}]}})
    if esc == "conflicto":
        escribir(os.environ["FAKE_PISAR"], '{"modo": "ajuste", "pisado": true}')
    r = json.loads(leer("editar/receta.json"))
    r["ajuste"]["bn"] = "0.5-0.8" if r["ajuste"]["bn"] != "0.5-0.8" else "0.9-1.2"
    escribir("editar/receta.json", json.dumps(r))
    fin(ajuste)


if __name__ == "__main__":
    main()
