"""Kit de marca de un cliente: colores con su función, letras, firma y logo. Igual para los dos motores.

Se guarda en <cliente>/_editor/marca.json. El «marca.json» de la skill Descargándolo solo se lee, para proponer sus
colores; nunca se modifica.
"""
import os
import re

from ..util import ErrorUsuario, ahora, guardar_json, leer_json
from . import capas, clientes

ROLES = (("fondo", "Fondo"), ("texto", "Texto"), ("acento", "Acento"), ("secundario", "Secundario"))
FUENTES = ("titulos", "cuerpo")
FIRMA = {"usuario": 60, "nombre": 80, "cargo": 80}
POR_DEFECTO = {"colores": {"fondo": "#FFFFFF", "texto": "#1A1A1A", "acento": "#2F5BD0", "secundario": "#EEF0F3"},
               "fuentes": {"titulos": "", "cuerpo": ""}, "firma": {k: "" for k in FIRMA}, "logo": ""}
# (primer plano, fondo, contraste mínimo): 4,5 para texto normal y 3 para texto grande
PARES = (("texto", "fondo", 4.5), ("acento", "fondo", 3.0), ("texto", "secundario", 4.5))
SISTEMA = ("arial.ttf", "arialbd.ttf", "ariblk.ttf", "georgia.ttf", "georgiab.ttf", "georgiai.ttf", "times.ttf", "impact.ttf",
           "segoeui.ttf", "segoeuib.ttf", "verdana.ttf", "calibri.ttf", "calibrib.ttf", "Arial.ttf", "Arial Bold.ttf",
           "Georgia.ttf", "Georgia Bold.ttf", "Impact.ttf", "Arial Black.ttf")


def ruta(cliente):
    return os.path.join(cliente["ruta"], "_editor", "marca.json")


def leer(cliente):
    """(kit, guardado): lo que falte se completa con valores neutros."""
    d = leer_json(ruta(cliente))
    d = d if isinstance(d, dict) else {}
    kit = {k: ({**v, **(d.get(k) or {})} if isinstance(v, dict) else d.get(k, v)) for k, v in POR_DEFECTO.items()}
    return kit, bool(d)


def _color(v, nombre):
    if not isinstance(v, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", v.strip()):
        raise ErrorUsuario(f"El color «{nombre}» debe ser como #1A2B3C")
    return v.strip().upper()


def validar(alm, cliente, d):
    if not isinstance(d, dict):
        raise ErrorUsuario("Kit de marca no válido")
    motor = alm.motor(cliente)
    colores = d.get("colores") or {}
    fuentes = d.get("fuentes") or {}
    firma = d.get("firma") or {}
    kit = {"colores": {r: _color(colores.get(r), n) for r, n in ROLES}, "fuentes": {}, "firma": {}, "logo": ""}
    for k in FUENTES:
        nombre = str(fuentes.get(k) or "")
        if nombre and not capas.buscar_fuente(cliente, motor, nombre):
            raise ErrorUsuario(f"No encuentro la letra «{nombre}». Súbela en «Tipografías» o elige otra.")
        kit["fuentes"][k] = nombre
    for k, largo in FIRMA.items():
        kit["firma"][k] = " ".join(str(firma.get(k) or "").split())[:largo]
    usuario = kit["firma"]["usuario"].lstrip("@")
    if usuario:
        if not re.fullmatch(r"[A-Za-z0-9._]{1,30}", usuario):
            raise ErrorUsuario("El usuario de Instagram solo lleva letras, números, puntos y guiones bajos")
        kit["firma"]["usuario"] = "@" + usuario
    logo = str(d.get("logo") or "")
    if logo and logo not in clientes.logos(alm, cliente):
        raise ErrorUsuario("Ese logo ya no está en la carpeta del cliente")
    kit["logo"] = logo
    return kit


def guardar(alm, cliente, d):
    kit = validar(alm, cliente, d)
    clientes.respaldar(cliente, ruta(cliente))
    guardar_json(ruta(cliente), {"esquema": 1, "actualizado": ahora(), **kit})
    return kit


def _luz(color):
    def canal(c):
        c = int(c, 16) / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (canal(color[i:i + 2]) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b):
    """Relación de contraste entre dos colores (1 = iguales, 21 = negro sobre blanco)."""
    claro, oscuro = sorted((_luz(a), _luz(b)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


def revisar(colores):
    return [{"letra": a, "fondo": b, "razon": round(contraste(colores[a], colores[b]), 2), "minimo": m,
             "ok": contraste(colores[a], colores[b]) >= m} for a, b, m in PARES]


def sugeridos(alm, cliente):
    """Colores que el cliente ya tiene en la marca de su skill, para elegirlos sin copiarlos a mano."""
    marca = alm.motor(cliente).ruta(cliente, "marca")
    datos = leer_json(marca, {}) if marca else {}
    colores = datos.get("colores") if isinstance(datos, dict) else None
    return [{"nombre": str(n), "color": v.upper()} for n, v in (colores or {}).items()
            if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v)]


def fuentes_disponibles(alm, cliente):
    motor = alm.motor(cliente)
    grupos = {"cliente": [], "skill": [], "sistema": []}
    for grupo, carpeta in capas._grupos_fuentes(cliente, motor):
        if grupo != "sistema":
            grupos[grupo] += capas._listar(carpeta, capas.FUENTES)
    vistos = set()
    for n in SISTEMA:
        p = capas.buscar_fuente(cliente, motor, n)
        if p and os.path.normcase(p) not in vistos:
            vistos.add(os.path.normcase(p))
            grupos["sistema"].append(os.path.basename(p))
    return grupos
