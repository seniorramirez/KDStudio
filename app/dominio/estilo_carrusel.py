"""El estilo de los carruseles de un cliente, aprendido de capturas, reels y sus colores.

<cliente>/_editor/estilo-carrusel.json: un borrador (lo que propone Claude) y las versiones aprobadas. Nada se usa hasta
que se aprueba. De lo ajeno se toma el estilo (colores, composición, tono), nunca sus textos, fotos o logos.
"""
import os
import re
import threading

from ..util import ErrorUsuario, ahora, guardar_json, leer_json
from . import kit

COLORES = tuple(r for r, _ in kit.ROLES)
HEX = re.compile(r"#[0-9a-fA-F]{6}")
LISTAS = {"composicion": "Cómo se componen las láminas", "ganchos": "Cómo enganchan las portadas",
          "no_copiar": "Lo que no se debe copiar"}
TEXTOS = {"tono": "Tono y forma de escribir", "estilo_imagen": "Estilo de las imágenes (se le pasa a Codex)"}
PROPIOS = 8
_CANDADO = threading.RLock()


def ruta(cliente):
    return os.path.join(cliente["ruta"], "_editor", "estilo-carrusel.json")


def leer(cliente):
    d = leer_json(ruta(cliente), {})
    d = d if isinstance(d, dict) else {}
    return {"borrador": d.get("borrador"), "versiones": d.get("versiones") or [], "activo": d.get("activo"),
            "colores_propios": d.get("colores_propios") or []}


def activo(cliente):
    """La versión aprobada en uso, o None."""
    d = leer(cliente)
    return next((v for v in d["versiones"] if v["n"] == d["activo"]), None)


def estilo_imagen(cliente):
    v = activo(cliente)
    return v["estilo"]["estilo_imagen"] if v else ""


def colores_propios(valores):
    """Los colores que da el usuario, revisados."""
    if not isinstance(valores or [], list):
        raise ErrorUsuario("Colores no válidos")
    out = []
    for v in valores or []:
        v = str(v).strip()
        if not v:
            continue
        if not v.startswith("#"):
            v = "#" + v
        if not HEX.fullmatch(v):
            raise ErrorUsuario(f"«{v}» no es un color: escríbelo como #1A2B3C")
        if v.upper() not in out:
            out.append(v.upper())
    if len(out) > PROPIOS:
        raise ErrorUsuario(f"Como mucho {PROPIOS} colores propios")
    return out


def normal(d, letras):
    """Un estilo con todos sus campos; los colores que no valgan quedan vacíos y las letras desconocidas también."""
    if not isinstance(d, dict):
        raise ErrorUsuario("Estilo no válido")
    out = {}
    for k in TEXTOS:
        out[k] = str(d.get(k) or "").strip()[:2000]
    for k in LISTAS:
        v = d.get(k) or []
        if not isinstance(v, list):
            raise ErrorUsuario("Estilo no válido")
        out[k] = [x for x in (" ".join(str(e).split())[:400] for e in v[:12]) if x]
    colores = d.get("colores") or {}
    out["colores"] = {r: (str(colores.get(r)).upper() if HEX.fullmatch(str(colores.get(r) or "")) else "") for r in COLORES}
    pedidas = d.get("letras") or {}
    out["letras"] = {k: (pedidas.get(k) if pedidas.get(k) in letras else "") for k in kit.FUENTES}
    return out


def guardar_borrador(cliente, estilo, extra):
    with _CANDADO:
        d = leer(cliente)
        d["borrador"] = {"creado": ahora(), "estilo": estilo, **extra}
        d["colores_propios"] = extra.get("colores_propios", d["colores_propios"])
        guardar_json(ruta(cliente), d)


def descartar(cliente):
    with _CANDADO:
        d = leer(cliente)
        d["borrador"] = None
        guardar_json(ruta(cliente), d)


def aprobar(alm, cliente, cambios, aplicar_kit):
    """Aprueba el borrador (con las correcciones de quien revisa) como versión nueva. Con «aplicar_kit», sus colores y
    letras pasan al kit de marca (que guarda copia del anterior)."""
    with _CANDADO:
        d = leer(cliente)
        if not d["borrador"]:
            raise ErrorUsuario("No hay ningún borrador de estilo que aprobar", 409)
        letras = [n for g in kit.fuentes_disponibles(alm, cliente).values() for n in g]
        estilo = normal(cambios, letras)
        if not any(estilo[k] for k in (*TEXTOS, *LISTAS)):
            raise ErrorUsuario("El estilo está vacío")
        if aplicar_kit:
            marca = kit.leer(cliente)[0]
            marca["colores"].update({k: v for k, v in estilo["colores"].items() if v})
            marca["fuentes"].update({k: v for k, v in estilo["letras"].items() if v})
            kit.guardar(alm, cliente, marca)
        n = max([v["n"] for v in d["versiones"]] + [0]) + 1
        d["versiones"].append({"n": n, "fecha": ahora(), "estilo": estilo, "referencias": d["borrador"].get("referencias", [])})
        d.update(activo=n, borrador=None)
        guardar_json(ruta(cliente), d)
    return d


def usar(cliente, n):
    """Cambia la versión en uso (0 = ninguna)."""
    with _CANDADO:
        d = leer(cliente)
        if n and n not in [v["n"] for v in d["versiones"]]:
            raise ErrorUsuario("Esa versión no existe", 404)
        d["activo"] = n or None
        guardar_json(ruta(cliente), d)
    return d


def legible(cliente):
    """El estilo en uso, en texto, para que Claude lo siga. Vacío si no hay."""
    v = activo(cliente)
    if not v:
        return ""
    e, out = v["estilo"], ["# Estilo aprobado para los carruseles"]
    if e["tono"]:
        out += ["", f"## {TEXTOS['tono']}", e["tono"]]
    for k, titulo in LISTAS.items():
        if e[k]:
            out += ["", f"## {titulo}", *("- " + x for x in e[k])]
    return "\n".join(out) + "\n"
