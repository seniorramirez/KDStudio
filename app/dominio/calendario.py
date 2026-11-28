"""El calendario de publicaciones de un cliente. La aplicación NO publica: aquí se apunta lo que una persona programa y
publica por su cuenta (p. ej. en Meta Business Suite).

<cliente>/_editor/calendario.json. Solo entran versiones aprobadas de un carrusel.
Estados: por_programar → programada → publicada; o cancelada.
"""
import os
import re
import threading
from datetime import date, datetime, timedelta

from ..util import ErrorUsuario, ahora, guardar_json, leer_json, nuevo_id
from . import carruseles, ideas, perfil

ESTADOS = {"por_programar": "por programar", "programada": "programada", "publicada": "publicada", "cancelada": "cancelada"}
ACTIVOS = ("por_programar", "programada")
ENLACE = re.compile(r"https://(www\.)?instagram\.com/\S{1,300}")
HORA = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")
_CANDADO = threading.RLock()


def ruta(cliente):
    return os.path.join(cliente["ruta"], "_editor", "calendario.json")


def leer(cliente):
    d = leer_json(ruta(cliente), []) or []
    return [x for x in d if isinstance(x, dict) and re.fullmatch(r"pub_[0-9a-f]{10}", str(x.get("id")))]


def activa_de(cliente, kid):
    """La publicación pendiente de ese carrusel, si la tiene."""
    return next((x for x in leer(cliente) if x["carrusel"] == kid and x["estado"] in ACTIVOS), None)


def _fecha(v):
    try:
        return date.fromisoformat(str(v)).isoformat()
    except ValueError:
        raise ErrorUsuario("Elige una fecha válida")


def _hora(v):
    v = str(v or "").strip()
    if not v:
        return ""
    m = HORA.fullmatch(v)
    if not m:
        raise ErrorUsuario("Escribe la hora como 19:00")
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def situacion(x, momento=None):
    """El estado, más lo que dice el reloj: «atrasada» (no se llegó a programar) y «por_confirmar» (ya debió salir)."""
    if x["estado"] not in ACTIVOS:
        return x["estado"]
    momento = momento or datetime.now()
    # sin hora, el día entero cuenta como plazo
    limite = datetime.fromisoformat(f"{x['fecha']}T{x.get('hora') or '23:59'}")
    if momento <= limite:
        return x["estado"]
    return "atrasada" if x["estado"] == "por_programar" else "por_confirmar"


def _version_aprobada(cliente, kid):
    """(ficha, versión) del carrusel; falla si no tiene una aprobada e intacta."""
    carpeta, ficha = carruseles.buscar(cliente, kid)
    return ficha, carruseles.aprobada(carpeta, ficha)


def _apuntar(x, texto):
    x.setdefault("historial", []).append({"fecha": ahora(), "texto": texto})


def anotar(cliente, d):
    """Pone en el calendario la versión aprobada de un carrusel."""
    kid = str(d.get("carrusel") or "")
    fecha, hora = _fecha(d.get("fecha")), _hora(d.get("hora"))
    with _CANDADO:
        ficha, v = _version_aprobada(cliente, kid)
        if activa_de(cliente, kid):
            raise ErrorUsuario("Ese carrusel ya está en el calendario: cambia esa publicación en lugar de crear otra", 409)
        x = {"id": nuevo_id("pub"), "carrusel": kid, "titulo": ficha["titulo"], "version": v["n"], "huellas": v["huellas"],
             "fecha": fecha, "hora": hora, "estado": "por_programar", "enlace": "",
             "nota": str(d.get("nota") or "").strip()[:600], "creada": ahora()}
        _apuntar(x, f"Añadida para el {fecha} {hora} (versión {v['n']})".replace("  ", " "))
        guardar_json(ruta(cliente), leer(cliente) + [x])
    return x


def cambiar(cliente, pid, d):
    """Fecha, hora, estado, enlace, nota o «usar_aprobada» (cambiar a la versión aprobada ahora)."""
    with _CANDADO:
        lista = leer(cliente)
        x = next((i for i in lista if i["id"] == pid), None)
        if not x:
            raise ErrorUsuario("Esa publicación no existe", 404)
        hechos = []
        fecha = _fecha(d["fecha"]) if "fecha" in d else x["fecha"]
        hora = _hora(d["hora"]) if "hora" in d else x["hora"]
        if (fecha, hora) != (x["fecha"], x["hora"]):
            x.update(fecha=fecha, hora=hora)
            hechos.append(f"Fecha: {fecha} {hora}".strip())
        if "enlace" in d:
            enlace = str(d["enlace"] or "").strip()
            if enlace and not ENLACE.fullmatch(enlace):
                raise ErrorUsuario("Pega el enlace de la publicación en Instagram (https://www.instagram.com/…)")
            if enlace != x["enlace"]:
                x["enlace"] = enlace
                hechos.append("Enlace guardado" if enlace else "Enlace quitado")
        if "nota" in d:
            x["nota"] = str(d["nota"] or "").strip()[:600]
        if d.get("usar_aprobada"):
            if x["estado"] == "publicada":
                raise ErrorUsuario("Ya está publicada: su versión no se cambia", 409)
            _, v = _version_aprobada(cliente, x["carrusel"])
            x.update(version=v["n"], huellas=v["huellas"])
            hechos.append(f"Ahora usa la versión {v['n']}")
        if "estado" in d and d["estado"] != x["estado"]:
            nuevo = d["estado"]
            if nuevo not in ESTADOS:
                raise ErrorUsuario("Estado desconocido")
            if nuevo == "cancelada" and x["estado"] == "publicada":
                raise ErrorUsuario("Una publicación ya publicada no se cancela", 409)
            if nuevo in ACTIVOS and x["estado"] not in ACTIVOS:
                otra = activa_de(cliente, x["carrusel"])
                if otra and otra["id"] != pid:
                    raise ErrorUsuario("Ese carrusel ya tiene otra publicación pendiente", 409)
            x["estado"] = nuevo
            hechos.append(f"Pasa a «{ESTADOS[nuevo]}»")
        if hechos:
            _apuntar(x, " · ".join(hechos))
        guardar_json(ruta(cliente), lista)
    return x


def listar(cliente, momento=None):
    """Las publicaciones por fecha, con su situación y si algo cambió respecto a lo aprobado."""
    fichas = carruseles.fichas(cliente)
    out = []
    for x in leer(cliente):
        ficha = fichas.get(x["carrusel"])
        aviso = None
        if not ficha:
            aviso = "El carrusel ya no está en la carpeta del cliente"
        elif x["estado"] in ACTIVOS:
            aprobada = ficha.get("aprobada")
            if not aprobada:
                aviso = "Se quitó la aprobación de este carrusel"
            elif aprobada["version"] != x["version"] or aprobada["huellas"] != x["huellas"]:
                aviso = f"Ahora está aprobada la versión {aprobada['version']}, y aquí figura la {x['version']}"
        aprobada = (ficha or {}).get("aprobada") or {}
        out.append({**{k: v for k, v in x.items() if k != "huellas"}, "titulo": ficha["titulo"] if ficha else x["titulo"],
                    "situacion": situacion(x, momento), "aviso": aviso, "existe": bool(ficha),
                    "version_aprobada": aprobada.get("version")})
    return sorted(out, key=lambda x: (x["fecha"], x["hora"] or "99:99"))


def sin_fecha(cliente):
    """Carruseles aprobados que todavía no están en el calendario ni se han publicado."""
    ocupados = {x["carrusel"] for x in leer(cliente) if x["estado"] != "cancelada"}
    return [{"id": f["id"], "titulo": f["titulo"], "version": f["aprobada"]["version"]}
            for f in carruseles.fichas(cliente).values() if f.get("aprobada") and f["id"] not in ocupados]


def sugerencia(cliente, kid, hoy=None):
    """{fecha, hora} propuestas: la de la idea de la que salió el carrusel o el siguiente hueco del ritmo."""
    hoy = hoy or date.today()
    activas = [x for x in leer(cliente) if x["estado"] != "cancelada"]
    idea = next((i for i in ideas.leer(cliente) if i.get("carrusel") == kid and (i.get("fecha") or "") > hoy.isoformat()), None)
    ritmo = perfil.leer(cliente)["respuestas"].get("ritmo", {})
    hora = (ritmo.get("horas") or [""])[0]
    if idea:
        return {"fecha": idea["fecha"], "hora": idea.get("hora") or hora}
    fecha = ideas.fechas(ritmo, [x["fecha"] for x in activas], 1, hoy)[0]
    return {"fecha": fecha or (hoy + timedelta(days=1)).isoformat(), "hora": hora}


def resumen(cliente, momento=None):
    momento = momento or datetime.now()
    semana = (momento.date() + timedelta(days=7)).isoformat()
    lista = listar(cliente, momento)
    cuenta = lambda s: sum(x["situacion"] == s for x in lista)
    return {"atrasadas": cuenta("atrasada"), "por_confirmar": cuenta("por_confirmar"), "por_programar": cuenta("por_programar"),
            "semana": sum(x["situacion"] in ACTIVOS and x["fecha"] <= semana for x in lista),
            "sin_fecha": len(sin_fecha(cliente))}
