"""Seguimiento comercial de un cliente: en qué estado está, cuándo toca contactarlo, tareas y notas.

<cliente>/_editor/comercial.json. Son datos personales: se quedan en el equipo.
"""
import os
import re
import threading
from datetime import date

from ..util import ErrorUsuario, ahora, guardar_json, leer_json, nuevo_id

ESTADOS = (("prospecto", "Prospecto"), ("propuesta", "Propuesta enviada"), ("aceptada", "Aceptada"), ("activo", "Activo"),
           ("pausado", "Pausado"), ("perdido", "Perdido"))
NOMBRES = dict(ESTADOS)
_CANDADO = threading.RLock()


def ruta(cliente):
    return os.path.join(cliente["ruta"], "_editor", "comercial.json")


def leer(cliente):
    d = leer_json(ruta(cliente), {})
    d = d if isinstance(d, dict) else {}
    return {"estado": d.get("estado") if d.get("estado") in NOMBRES else "",
            "contacto": {"nombre": "", "medio": "", **(d.get("contacto") or {})},
            "proximo": d.get("proximo") or None, "tareas": d.get("tareas") or [], "historial": d.get("historial") or []}


def _texto(v, largo):
    return " ".join(str(v or "").split())[:largo]


def _fecha(v):
    if not v:
        return ""
    try:
        return date.fromisoformat(str(v)).isoformat()
    except ValueError:
        raise ErrorUsuario("Fecha no válida")


def _editar(cliente, f):
    with _CANDADO:
        d = leer(cliente)
        f(d)
        guardar_json(ruta(cliente), d)
    return d


def _apuntar(d, tipo, texto):
    d["historial"].append({"fecha": ahora(), "tipo": tipo, "texto": texto})


def cambiar(cliente, nuevo):
    """Estado, contacto y próximo contacto (solo lo que venga)."""
    def f(d):
        if "estado" in nuevo and nuevo["estado"] != d["estado"]:
            if nuevo["estado"] not in NOMBRES and nuevo["estado"] != "":
                raise ErrorUsuario("Estado desconocido")
            antes, d["estado"] = d["estado"], nuevo["estado"]
            _apuntar(d, "estado", f"{NOMBRES.get(antes, 'Sin estado')} → {NOMBRES.get(d['estado'], 'Sin estado')}")
        if "contacto" in nuevo:
            c = nuevo["contacto"] or {}
            d["contacto"] = {"nombre": _texto(c.get("nombre"), 120), "medio": _texto(c.get("medio"), 200)}
        if "proximo" in nuevo:
            p = nuevo["proximo"] or {}
            fecha, asunto = _fecha(p.get("fecha")), _texto(p.get("asunto"), 200)
            if asunto and not fecha:
                raise ErrorUsuario("Pon la fecha del próximo contacto")
            d["proximo"] = {"fecha": fecha, "asunto": asunto} if fecha else None

    return _editar(cliente, f)


def contactado(cliente, resultado):
    """Se hizo el contacto previsto: pasa al historial y queda sin fecha hasta poner la siguiente."""
    def f(d):
        if not d["proximo"]:
            raise ErrorUsuario("No hay ningún contacto previsto", 409)
        partes = [d["proximo"]["asunto"] or "Contacto", _texto(resultado, 600)]
        _apuntar(d, "contacto", " · ".join(x for x in partes if x))
        d["proximo"] = None

    return _editar(cliente, f)


def nota(cliente, texto):
    texto = str(texto or "").strip()[:2000]
    if not texto:
        raise ErrorUsuario("La nota está vacía")
    return _editar(cliente, lambda d: _apuntar(d, "nota", texto))


def agregar_tarea(cliente, texto, fecha=""):
    texto = _texto(texto, 300)
    if not texto:
        raise ErrorUsuario("Escribe la tarea")
    fecha = _fecha(fecha)
    return _editar(cliente, lambda d: d["tareas"].append({"id": nuevo_id("tar"), "texto": texto, "fecha": fecha, "hecha": False}))


def cambiar_tarea(cliente, tid, nuevo):
    if not re.fullmatch(r"tar_[0-9a-f]{10}", str(tid)):
        raise ErrorUsuario("Esa tarea no existe", 404)

    def f(d):
        t = next((x for x in d["tareas"] if x["id"] == tid), None)
        if not t:
            raise ErrorUsuario("Esa tarea no existe", 404)
        if nuevo.get("borrar"):
            d["tareas"].remove(t)
        elif "hecha" in nuevo and bool(nuevo["hecha"]) != t["hecha"]:
            t["hecha"] = bool(nuevo["hecha"])
            if t["hecha"]:
                _apuntar(d, "tarea", f"Hecho: {t['texto']}")

    return _editar(cliente, f)


def resumen(cliente, hoy=None):
    hoy = (hoy or date.today()).isoformat()
    d = leer(cliente)
    pendientes = [t for t in d["tareas"] if not t["hecha"]]
    p = d["proximo"]
    return {"estado": d["estado"], "nombre_estado": NOMBRES.get(d["estado"], ""), "proximo": p,
            "vencido": bool(p and p["fecha"] < hoy), "hoy": bool(p and p["fecha"] == hoy), "tareas": len(pendientes),
            "tareas_vencidas": sum(bool(t["fecha"] and t["fecha"] < hoy) for t in pendientes)}
