"""Ideas de contenido de un cliente y las fechas que les tocan según su ritmo.

Se guardan en <cliente>/_editor/ideas.json. Estados: nueva · usada (ya tiene carrusel) · descartada.
"""
import os
import re
import threading
from datetime import date, timedelta

from ..util import ErrorUsuario, ahora, guardar_json, leer_json, nuevo_id

OBJETIVOS = ("alcance", "guardados", "mensajes", "ventas")
CAMPOS = {"titulo": 80, "pilar": 80, "gancho": 200, "enfoque": 600, "motivo": 400}
DIAS = ("lun", "mar", "mie", "jue", "vie", "sab", "dom")
# si el perfil dice cuántas veces por semana pero no qué días
REPARTO = {1: ("mie",), 2: ("mar", "jue"), 3: ("lun", "mie", "vie"), 4: ("lun", "mar", "jue", "vie"), 5: DIAS[:5], 6: DIAS[:6]}
_CANDADO = threading.RLock()


def ruta(cliente):
    return os.path.join(cliente["ruta"], "_editor", "ideas.json")


def leer(cliente):
    d = leer_json(ruta(cliente), []) or []
    return [x for x in d if isinstance(x, dict) and re.fullmatch(r"idea_[0-9a-f]{10}", str(x.get("id")))]


def buscar(cliente, iid):
    x = next((i for i in leer(cliente) if i["id"] == iid), None)
    if not x:
        raise ErrorUsuario("Esa idea no existe", 404)
    return x


def fechas(ritmo, ocupadas, cuantas, hoy=None):
    """Próximas fechas de publicación (AAAA-MM-DD), sin repetir las ocupadas. Sin ritmo definido, vacías."""
    por_semana, dias = ritmo.get("por_semana"), ritmo.get("dias")
    if not por_semana and not dias:
        return [""] * cuantas
    dias = dias or REPARTO.get(por_semana, DIAS)
    tope = por_semana or len(dias)
    semanas = {}
    for f in ocupadas:
        try:
            semanas.setdefault(date.fromisoformat(f).isocalendar()[:2], set()).add(f)
        except (TypeError, ValueError):
            pass
    out, dia = [], (hoy or date.today())
    for _ in range(730):
        if len(out) >= cuantas:
            break
        dia += timedelta(days=1)
        semana = semanas.setdefault(dia.isocalendar()[:2], set())
        if DIAS[dia.weekday()] in dias and len(semana) < tope and dia.isoformat() not in semana:
            semana.add(dia.isoformat())
            out.append(dia.isoformat())
    return out + [""] * (cuantas - len(out))


def agregar(cliente, propuestas, ritmo, hoy=None):
    """Guarda las ideas nuevas (con fecha según el ritmo) y devuelve las añadidas."""
    with _CANDADO:
        lista = leer(cliente)
        vistas = {x["titulo"].lower() for x in lista if x["estado"] != "descartada"}
        nuevas = []
        for p in propuestas or []:
            if not isinstance(p, dict):
                continue
            x = {k: " ".join(str(p.get(k) or "").split())[:n] for k, n in CAMPOS.items()}
            if not x["titulo"] or x["titulo"].lower() in vistas:
                continue
            vistas.add(x["titulo"].lower())
            x["objetivo"] = p.get("objetivo") if p.get("objetivo") in OBJETIVOS else ""
            nuevas.append({"id": nuevo_id("idea"), **x, "estado": "nueva", "carrusel": None, "creada": ahora()})
        ocupadas = [x.get("fecha") for x in lista if x["estado"] != "descartada" and x.get("fecha")]
        hora = (ritmo.get("horas") or [""])[0]
        for x, f in zip(nuevas, fechas(ritmo, ocupadas, len(nuevas), hoy)):
            x.update(fecha=f, hora=hora if f else "")
        if nuevas:
            guardar_json(ruta(cliente), lista + nuevas)
    return nuevas


def cambiar(cliente, iid, **cambios):
    with _CANDADO:
        lista = leer(cliente)
        x = next((i for i in lista if i["id"] == iid), None)
        if not x:
            raise ErrorUsuario("Esa idea no existe", 404)
        if "estado" in cambios:
            if cambios["estado"] not in ("nueva", "usada", "descartada"):
                raise ErrorUsuario("Estado desconocido")
            x["estado"] = cambios["estado"]
        if "carrusel" in cambios:
            x["carrusel"] = cambios["carrusel"]
        guardar_json(ruta(cliente), lista)
    return x
