"""Quién es cada cliente: el cuestionario de negocio, tono, público, temas, ritmo y objetivo.

Las respuestas se guardan en <cliente>/_editor/perfil.json. Cualquiera puede quedar vacía: lo que no se sabe no se
inventa. Guardar respalda antes la versión anterior.
"""
import os
import re
import unicodedata

from ..util import ErrorUsuario, ahora, guardar_json, leer_json
from . import clientes

DIAS = (("lun", "Lunes"), ("mar", "Martes"), ("mie", "Miércoles"), ("jue", "Jueves"), ("vie", "Viernes"),
        ("sab", "Sábado"), ("dom", "Domingo"))
LARGOS = {"texto": 200, "largo": 2000}
MAXIMO_LISTA = 30


def _campo(cid, pregunta, tipo="texto", ejemplo="", **extra):
    return {"id": cid, "pregunta": pregunta, "tipo": tipo, "ejemplo": ejemplo, **extra}


def _opciones(*pares):
    return [{"valor": v, "nombre": n} for v, n in pares]


CUESTIONARIO = [
    {"id": "marca", "titulo": "Marca", "ayuda": "Qué es el negocio. Los colores, las letras y la firma van en la pestaña «Marca».",
     "campos": [
         _campo("que_hace", "¿Qué hace el negocio?", "largo", "Clínica de medicina estética en el centro de la ciudad"),
         _campo("diferencia", "¿Qué lo diferencia?", "largo", "Valoración sin afán y seguimiento después de cada cita"),
         _campo("servicios", "Servicios o productos", "lista", "Valoración\nLimpieza facial"),
     ]},
    {"id": "tono", "titulo": "Tono", "ayuda": "Cómo debe sonar cada texto.",
     "campos": [
         _campo("adjetivos", "Tres adjetivos que describan su voz", "lista", "Cercana\nClara\nSerena", maximo=5),
         _campo("trato", "¿Cómo trata a su público?", "opcion",
                opciones=_opciones(("tu", "De tú"), ("usted", "De usted"), ("vos", "De vos"), ("neutro", "Impersonal"))),
         _campo("frases", "Frases que sí diría", "lista", "Cuéntanos tu caso"),
         _campo("prohibidas", "Palabras y promesas prohibidas", "lista", "Garantizado\nSin riesgos"),
         _campo("emojis", "Uso de emojis", "opcion",
                opciones=_opciones(("ninguno", "Ninguno"), ("pocos", "Pocos"), ("frecuentes", "Frecuentes"))),
     ]},
    {"id": "publico", "titulo": "Público objetivo", "ayuda": "A quién le habla. Orienta los ganchos y las llamadas a la acción.",
     "campos": [
         _campo("quien", "¿Quién es?", "largo", "Personas que trabajan todo el día y quieren cuidar su piel"),
         _campo("edad", "Edad", "texto", "28 a 45 años"),
         _campo("lugar", "Ciudad o zona", "texto", "Medellín y alrededores"),
         _campo("problema", "¿Qué problema quiere resolver?", "largo"),
         _campo("objeciones", "Dudas y objeciones habituales", "lista", "¿Duele?\n¿Cuánto cuesta?"),
         _campo("accion", "¿Qué le haría escribir o pedir cita?", "texto"),
     ]},
    {"id": "temas", "titulo": "Temas", "ayuda": "De qué publica y de qué no.",
     "campos": [
         _campo("pilares", "Temas principales (de 3 a 5)", "lista", "Cuidado diario\nMitos\nCómo es una valoración", maximo=6),
         _campo("preguntas", "Preguntas frecuentes de sus clientes", "lista"),
         _campo("prohibidos", "Temas que no se tocan", "lista"),
         _campo("fechas", "Fechas importantes", "lista", "Marzo: aniversario"),
     ]},
    {"id": "ritmo", "titulo": "Ritmo", "ayuda": "Cada cuánto se publica y cuánto texto lleva cada carrusel.",
     "campos": [
         _campo("por_semana", "Publicaciones por semana", "numero", "3", minimo=1, maximo=14),
         _campo("dias", "Días de publicación", "varias", opciones=_opciones(*DIAS)),
         _campo("horas", "Horas preferidas (una por línea, 24 h)", "lista", "12:30\n19:00", maximo=6, formato="hora"),
         _campo("laminas", "Láminas por carrusel", "numero", "6", minimo=2, maximo=10),
         _campo("palabras", "Máximo de palabras por lámina", "numero", "35", minimo=8, maximo=90),
     ]},
    {"id": "objetivo", "titulo": "Objetivo", "ayuda": "Qué se quiere conseguir. Lo usan la propuesta y los informes.",
     "campos": [
         _campo("principal", "Objetivo principal", "opcion",
                opciones=_opciones(("alcance", "Que más gente lo conozca"), ("guardados", "Contenido que se guarde y comparta"),
                                   ("mensajes", "Mensajes y citas"), ("ventas", "Ventas"))),
         _campo("meta", "Meta a 90 días", "largo", "Recibir más mensajes preguntando por valoración"),
         _campo("medicion", "¿Cómo se va a medir?", "largo", "Mensajes recibidos por semana"),
     ]},
]


def ruta(cliente):
    return os.path.join(cliente["ruta"], "_editor", "perfil.json")


def leer(cliente):
    d = leer_json(ruta(cliente), {}) or {}
    return {"respuestas": d.get("respuestas") or {}, "actualizado": d.get("actualizado")}


def _vacio(v):
    return v in (None, "", [])


def _limpiar(campo, valor):
    """El valor ya revisado, o None si quedó vacío."""
    nombre, tipo = campo["pregunta"], campo["tipo"]
    if _vacio(valor):
        return None
    if tipo in LARGOS:
        if not isinstance(valor, str):
            raise ErrorUsuario(f"«{nombre}»: debe ser un texto")
        valor = valor.replace("\r\n", "\n").strip()
        if len(valor) > LARGOS[tipo]:
            raise ErrorUsuario(f"«{nombre}»: como mucho {LARGOS[tipo]} caracteres")
        return valor or None
    if tipo == "numero":
        if isinstance(valor, bool) or not isinstance(valor, (int, float)) or valor != int(valor) \
                or not campo["minimo"] <= valor <= campo["maximo"]:
            raise ErrorUsuario(f"«{nombre}»: un número entero entre {campo['minimo']} y {campo['maximo']}")
        return int(valor)
    if tipo == "opcion":
        if valor not in [o["valor"] for o in campo["opciones"]]:
            raise ErrorUsuario(f"«{nombre}»: opción desconocida")
        return valor
    if not isinstance(valor, list) or not all(isinstance(x, str) for x in valor):
        raise ErrorUsuario(f"«{nombre}»: debe ser una lista")
    if tipo == "varias":
        validas = [o["valor"] for o in campo["opciones"]]
        if set(valor) - set(validas):
            raise ErrorUsuario(f"«{nombre}»: opción desconocida")
        return [v for v in validas if v in valor] or None
    lineas = [" ".join(x.split()) for x in valor if x.strip()]
    maximo = campo.get("maximo", MAXIMO_LISTA)
    if len(lineas) > maximo:
        raise ErrorUsuario(f"«{nombre}»: como mucho {maximo} líneas")
    if any(len(x) > LARGOS["texto"] for x in lineas):
        raise ErrorUsuario(f"«{nombre}»: cada línea, como mucho {LARGOS['texto']} caracteres")
    if campo.get("formato") == "hora":
        for i, x in enumerate(lineas):
            m = re.fullmatch(r"([01]?\d|2[0-3])[:.h]([0-5]\d)", x)
            if not m:
                raise ErrorUsuario(f"«{nombre}»: escribe cada hora como 19:00")
            lineas[i] = f"{int(m.group(1)):02d}:{m.group(2)}"
        lineas = sorted(set(lineas))
    return lineas or None


def validar(respuestas):
    """{bloque: {campo: valor}} solo con lo contestado. Rechaza lo que no esté en el cuestionario."""
    if not isinstance(respuestas, dict):
        raise ErrorUsuario("Respuestas no válidas")
    conocidos = {b["id"]: {c["id"]: c for c in b["campos"]} for b in CUESTIONARIO}
    out = {}
    for bloque, valores in respuestas.items():
        if bloque not in conocidos or not isinstance(valores, dict) or set(valores) - set(conocidos[bloque]):
            raise ErrorUsuario("El cuestionario tiene un apartado desconocido: recarga la página")
        for cid, valor in valores.items():
            limpio = _limpiar(conocidos[bloque][cid], valor)
            if limpio is not None:
                out.setdefault(bloque, {})[cid] = limpio
    return out


def guardar(cliente, respuestas):
    datos = {"esquema": 1, "actualizado": ahora(), "respuestas": validar(respuestas)}
    clientes.respaldar(cliente, ruta(cliente))
    guardar_json(ruta(cliente), datos)
    return leer(cliente)


def interpretar(propuestas):
    """Las respuestas que propone Claude (texto) convertidas al tipo de cada pregunta; las que no valgan se descartan."""
    conocidos = {(b["id"], c["id"]): c for b in CUESTIONARIO for c in b["campos"]}
    out, vistas = [], set()
    for p in propuestas or []:
        if not isinstance(p, dict):
            continue
        clave = (p.get("bloque"), p.get("campo"))
        c, texto = conocidos.get(clave), str(p.get("valor") or "").strip()
        if not c or not texto or clave in vistas:
            continue
        valor = texto
        if c["tipo"] == "lista":
            valor = [x.strip(" -•\t") for x in texto.split("\n")]
        elif c["tipo"] == "varias":
            valor = [x for x in re.split(r"[\s,;]+", texto.lower()) if x]
        elif c["tipo"] == "numero":
            m = re.fullmatch(r"\d{1,3}", texto)
            valor = int(texto) if m else None
        try:
            valor = _limpiar(c, valor)
        except ErrorUsuario:
            continue
        if valor is None:
            continue
        vistas.add(clave)
        out.append({"bloque": clave[0], "campo": clave[1], "valor": valor,
                    "fuente": " ".join(str(p.get("fuente") or "").split())[:200],
                    "confianza": p.get("confianza") if p.get("confianza") in ("alta", "media", "baja") else "baja"})
    return out


def llano(texto):
    """Sin tildes, mayúsculas, asteriscos ni espacios de más, para comparar palabras."""
    t = unicodedata.normalize("NFD", texto.replace("*", "").lower())
    return " ".join("".join(c for c in t if unicodedata.category(c) != "Mn").split())


def vetadas(respuestas):
    """Una función que, dado un texto, devuelve las palabras prohibidas del perfil que usa."""
    patrones = [(p, re.compile(r"(?<!\w)" + re.escape(llano(p)) + r"(?!\w)"))
                for p in respuestas.get("tono", {}).get("prohibidas", []) if llano(p)]
    return lambda texto: [original for original, patron in patrones if patron.search(llano(texto))]


def legible(respuestas):
    """El perfil en texto, para que Claude lo lea. Lo que falta se dice, para que no lo invente."""
    out = ["# Perfil del cliente"]
    for b in CUESTIONARIO:
        out.append(f"\n## {b['titulo']}")
        for c in b["campos"]:
            v = respuestas.get(b["id"], {}).get(c["id"])
            nombres = {o["valor"]: o["nombre"] for o in c.get("opciones", [])}
            if _vacio(v):
                v = "(sin respuesta)"
            elif isinstance(v, list):
                v = "; ".join(str(nombres.get(x, x)) for x in v)
            else:
                v = nombres.get(v, v)
            out.append(f"- {c['pregunta']}: {v}")
    return "\n".join(out) + "\n"


def avance(respuestas):
    """Cuántas preguntas están contestadas, en total y por bloque."""
    bloques = {b["id"]: {"hechas": sum(not _vacio(respuestas.get(b["id"], {}).get(c["id"])) for c in b["campos"]),
                         "total": len(b["campos"])} for b in CUESTIONARIO}
    return {"hechas": sum(x["hechas"] for x in bloques.values()), "total": sum(x["total"] for x in bloques.values()),
            "bloques": bloques}
