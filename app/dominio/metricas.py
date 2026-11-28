"""Resultados de un cliente mes a mes, anotados a mano. La aplicación hace las cuentas; lo que falta queda «sin dato»
(nunca cero).

<cliente>/_editor/metricas/AAAA-MM.json
"""
import os
import re
import threading
from datetime import date

from ..util import ErrorUsuario, ahora, guardar_json, leer_json, nuevo_id
from . import calendario, clientes, perfil

MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
         "diciembre")
CUENTA = (("seguidores", "Seguidores al cerrar el mes"), ("alcance", "Cuentas alcanzadas"),
          ("visualizaciones", "Visualizaciones"), ("visitas_perfil", "Visitas al perfil"),
          ("clics_enlace", "Toques en el enlace"), ("mensajes", "Mensajes recibidos"), ("ventas", "Citas o ventas"))
PUBLICACION = (("alcance", "Alcance"), ("visualizaciones", "Visualizaciones"), ("me_gusta", "Me gusta"),
               ("comentarios", "Comentarios"), ("guardados", "Guardados"), ("compartidos", "Compartidos"))
INTERACCIONES = ("me_gusta", "comentarios", "guardados", "compartidos")
TIPOS = (("carrusel", "Carrusel"), ("reel", "Reel"), ("foto", "Foto"), ("historia", "Historia"))
OTRAS = 80                      # publicaciones hechas fuera del calendario, por mes
MAXIMO = 10 ** 12
_CANDADO = threading.RLock()


def validar_mes(mes):
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", str(mes or "")):
        raise ErrorUsuario("Mes no válido")
    return str(mes)


def nombre_mes(mes):
    a, m = mes.split("-")
    return f"{MESES[int(m) - 1]} de {a}"


def anterior(mes):
    a, m = (int(x) for x in mes.split("-"))
    return f"{a - 1}-12" if m == 1 else f"{a}-{m - 1:02d}"


def mes_de(fecha=None):
    return (fecha or date.today()).isoformat()[:7]


def ruta(cliente, mes):
    return os.path.join(cliente["ruta"], "_editor", "metricas", validar_mes(mes) + ".json")


def leer(cliente, mes):
    d = leer_json(ruta(cliente, mes), {})
    d = d if isinstance(d, dict) else {}
    return {"cuenta": d.get("cuenta") or {}, "publicaciones": d.get("publicaciones") or {}, "otras": d.get("otras") or [],
            "nota": d.get("nota") or "", "actualizado": d.get("actualizado")}


def meses(cliente):
    """Los meses con algo anotado, del más reciente al más antiguo."""
    try:
        nombres = os.listdir(os.path.join(cliente["ruta"], "_editor", "metricas"))
    except OSError:
        return []
    return sorted((n[:-5] for n in nombres if re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])\.json", n)), reverse=True)


def _numero(v, nombre):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, str) and re.fullmatch(r"\s*\d{1,13}\s*", v):
        v = int(v)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or not 0 <= v <= MAXIMO:
        raise ErrorUsuario(f"«{nombre}»: escribe un número entero, o deja la casilla vacía si no lo sabes")
    return int(v)


def _datos(campos, valores, donde):
    if not isinstance(valores or {}, dict):
        raise ErrorUsuario("Datos no válidos")
    out = {}
    for cid, nombre in campos:
        v = _numero((valores or {}).get(cid), f"{donde}{nombre}")
        if v is not None:
            out[cid] = v
    return out


def _del_calendario(cliente, mes):
    return [x for x in calendario.leer(cliente) if str(x.get("fecha", "")).startswith(mes)]


def guardar(cliente, mes, d):
    """Guarda lo anotado de un mes. De las publicaciones del calendario solo se cambian las que vengan."""
    mes = validar_mes(mes)
    with _CANDADO:
        previo = leer(cliente, mes)
        publicadas = {x["id"]: x for x in _del_calendario(cliente, mes) if x["estado"] == "publicada"}
        propias = dict(previo["publicaciones"])
        nuevas = d.get("publicaciones") or {}
        if not isinstance(nuevas, dict):
            raise ErrorUsuario("Datos no válidos")
        for pid, valores in nuevas.items():
            if pid not in publicadas:
                raise ErrorUsuario("Una de las publicaciones ya no figura como publicada en este mes: recarga la página", 409)
            limpio = _datos(PUBLICACION, valores, f"{publicadas[pid]['titulo']} · ")
            if limpio:
                propias[pid] = limpio
            else:
                propias.pop(pid, None)
        otras = d.get("otras") or []
        if not isinstance(otras, list) or len(otras) > OTRAS:
            raise ErrorUsuario(f"Como mucho {OTRAS} publicaciones fuera del calendario por mes")
        limpias, usados = [], set()
        for x in otras:
            if not isinstance(x, dict):
                raise ErrorUsuario("Datos no válidos")
            titulo = " ".join(str(x.get("titulo") or "").split())[:120]
            if not titulo:
                raise ErrorUsuario("Ponle un nombre a cada publicación añadida")
            fecha = str(x.get("fecha") or "")
            try:
                date.fromisoformat(fecha)
            except ValueError:
                raise ErrorUsuario(f"«{titulo}»: elige su fecha")
            if not fecha.startswith(mes):
                raise ErrorUsuario(f"«{titulo}»: la fecha no es de {nombre_mes(mes)}")
            tipo = x.get("tipo")
            if tipo not in dict(TIPOS):
                raise ErrorUsuario(f"«{titulo}»: elige el tipo")
            enlace = str(x.get("enlace") or "").strip()
            if enlace and not calendario.ENLACE.fullmatch(enlace):
                raise ErrorUsuario(f"«{titulo}»: el enlace debe ser de Instagram (https://www.instagram.com/…)")
            oid = str(x.get("id") or "")
            if not re.fullmatch(r"otra_[0-9a-f]{10}", oid) or oid in usados:
                oid = nuevo_id("otra")
            usados.add(oid)
            limpias.append({"id": oid, "titulo": titulo, "tipo": tipo, "fecha": fecha, "enlace": enlace,
                            "datos": _datos(PUBLICACION, x.get("datos"), f"{titulo} · ")})
        datos = {"esquema": 1, "actualizado": ahora(), "cuenta": _datos(CUENTA, d.get("cuenta"), ""),
                 "publicaciones": propias, "otras": limpias, "nota": str(d.get("nota") or "").strip()[:2000]}
        clientes.respaldar(cliente, ruta(cliente, mes))
        guardar_json(ruta(cliente, mes), datos)
    return leer(cliente, mes)


def publicaciones(cliente, mes, datos=None):
    """Lo publicado en el mes: lo marcado en el calendario y lo añadido a mano, por fecha."""
    datos = datos or leer(cliente, mes)
    out = [{"id": x["id"], "titulo": x["titulo"], "tipo": "carrusel", "fecha": x["fecha"], "enlace": x.get("enlace", ""),
            "origen": "calendario", "datos": datos["publicaciones"].get(x["id"], {})}
           for x in _del_calendario(cliente, mes) if x["estado"] == "publicada"]
    out += [{**x, "origen": "otra"} for x in datos["otras"]]
    for x in out:
        hay = [x["datos"][k] for k in INTERACCIONES if k in x["datos"]]
        x["interacciones"] = sum(hay) if hay else None
    return sorted(out, key=lambda x: (x["fecha"], x["titulo"]))


def _calcular(cliente, mes):
    """{valores: {id: (valor, con_dato, de_cuantas)}, publicaciones, datos, hay}."""
    datos = leer(cliente, mes)
    lista = publicaciones(cliente, mes, datos)
    hay = bool(datos["cuenta"]) or any(x["datos"] for x in lista)
    v = {cid: (datos["cuenta"].get(cid), 1, 1) for cid, _ in CUENTA}
    if not hay:
        return {"valores": {}, "publicaciones": lista, "datos": datos, "hay": False}
    n = len(lista)
    v["publicaciones"] = (n or None, n, n)            # ninguna apuntada no significa que no se publicara
    for cid, _ in PUBLICACION:
        con = [x["datos"][cid] for x in lista if cid in x["datos"]]
        v["suma_" + cid] = (sum(con) if con else None, len(con), n)
    completas = [x for x in lista if all(k in x["datos"] for k in INTERACCIONES)]
    con = [x["interacciones"] for x in lista if x["interacciones"] is not None]
    v["interacciones"] = (sum(con) if con else None, len(completas), n)
    tasa = [x for x in completas if x["datos"].get("alcance")]
    alcance = sum(x["datos"]["alcance"] for x in tasa)
    v["tasa"] = (round(100 * sum(x["interacciones"] for x in tasa) / alcance, 1) if alcance else None, len(tasa), n)
    return {"valores": v, "publicaciones": lista, "datos": datos, "hay": True}


INDICADORES = (
    *CUENTA[:1], ("nuevos_seguidores", "Seguidores ganados en el mes"), *CUENTA[1:],
    ("publicaciones", "Publicaciones registradas"),
    ("suma_alcance", "Alcance sumado de las publicaciones"), ("suma_visualizaciones", "Visualizaciones de las publicaciones"),
    ("interacciones", "Interacciones"), ("suma_me_gusta", "Me gusta"), ("suma_comentarios", "Comentarios"),
    ("suma_guardados", "Guardados"), ("suma_compartidos", "Compartidos"),
    ("tasa", "Interacciones por cada 100 cuentas alcanzadas"),
)
# qué indicadores responden al objetivo principal del perfil
DEL_OBJETIVO = {"alcance": ("alcance", "suma_alcance", "nuevos_seguidores"), "guardados": ("suma_guardados", "suma_compartidos"),
                "mensajes": ("mensajes",), "ventas": ("ventas",)}


def _nuevos(actual, previo):
    a, b = actual["valores"].get("seguidores"), previo["valores"].get("seguidores")
    return (a[0] - b[0], 1, 1) if a and b and a[0] is not None and b[0] is not None else (None, 0, 1)


def resumen(cliente, mes):
    """Las cifras de un mes comparadas con el anterior. No compara sumas a las que les faltan datos."""
    mes = validar_mes(mes)
    antes = anterior(mes)
    actual, previo, trasprevio = (_calcular(cliente, m) for m in (mes, antes, anterior(antes)))
    actual["valores"]["nuevos_seguidores"] = _nuevos(actual, previo)
    previo["valores"]["nuevos_seguidores"] = _nuevos(previo, trasprevio)
    objetivo = perfil.leer(cliente)["respuestas"].get("objetivo", {}).get("principal", "")
    indicadores = []
    for cid, nombre in INDICADORES:
        v, con, de = actual["valores"].get(cid) or (None, 0, 0)
        a, acon, ade = previo["valores"].get(cid) or (None, 0, 0)
        if v is None and a is None:
            continue
        notas, cambio, pct = [], None, None
        if v is not None and con < de:
            notas.append(f"con datos completos {con} de {de} publicaciones")
        if v is not None and a is not None:
            if con == de and acon == ade:
                cambio = round(v - a, 1) if cid == "tasa" else v - a
                if a > 0 and cid not in ("tasa", "nuevos_seguidores"):
                    pct = round(100 * (v - a) / a, 1)
            else:
                notas.append("faltan datos: no se compara")
        indicadores.append({"id": cid, "nombre": nombre, "valor": v, "anterior": a, "cambio": cambio, "cambio_pct": pct,
                            "nota": " · ".join(notas), "objetivo": cid in DEL_OBJETIVO.get(objetivo, ())})
    lista = actual["publicaciones"]
    destacadas = sorted((x for x in lista if x["interacciones"]), key=lambda x: x["interacciones"], reverse=True)[:3]
    sin_confirmar = sum(x["estado"] in calendario.ACTIVOS for x in _del_calendario(cliente, mes))
    return {"mes": mes, "nombre": nombre_mes(mes), "mes_anterior": antes, "nombre_anterior": nombre_mes(antes),
            "hay_datos": actual["hay"], "hay_anterior": previo["hay"], "indicadores": indicadores, "publicaciones": lista,
            "destacadas": [x["id"] for x in destacadas], "nota": actual["datos"]["nota"], "sin_confirmar": sin_confirmar}


def numero(v):
    """Como se escribe en español: 12.500 y 4,5."""
    if v is None:
        return "sin dato"
    if isinstance(v, float) and v != int(v):
        entero, decimal = f"{abs(v):.1f}".split(".")
        return ("-" if v < 0 else "") + f"{int(entero):,}".replace(",", ".") + "," + decimal
    return f"{int(v):,}".replace(",", ".")


def legible(r):
    """Las cifras de un mes en texto, para que Claude las lea."""
    out = [f"# Resultados de {r['nombre']}"]
    if not r["hay_datos"]:
        return "\n".join(out + ["", "Sin datos anotados."]) + "\n"
    out += ["", f"| Indicador | {r['nombre']} | {r['nombre_anterior']} | Cambio | Observación |", "|---|---|---|---|---|"]
    for x in r["indicadores"]:
        cambio = ""
        if x["cambio"] is not None:
            cambio = ("+" if x["cambio"] > 0 else "") + numero(x["cambio"])
            if x["cambio_pct"] is not None:
                cambio += f" ({'+' if x['cambio_pct'] > 0 else ''}{numero(x['cambio_pct'])} %)"
        nombre = x["nombre"] + (" (objetivo principal)" if x["objetivo"] else "")
        out.append(f"| {nombre} | {numero(x['valor'])} | {numero(x['anterior'])} | {cambio} | {x['nota']} |")
    tasa = next((x for x in r["indicadores"] if x["id"] == "tasa"), None)
    if tasa:
        partes = [f"{numero(v)} % en {mes}" for v, mes in ((tasa["valor"], r["nombre"]), (tasa["anterior"], r["nombre_anterior"]))
                  if v is not None]
        out += ["", "Tasa de interacción (interacciones sobre cuentas alcanzadas): " + " y ".join(partes) + "."]
    if r["publicaciones"]:
        out += ["", "## Publicaciones del mes"]
        for p in r["publicaciones"]:
            datos = ", ".join(f"{n.lower()}: {numero(p['datos'][k])}" for k, n in PUBLICACION if k in p["datos"])
            destacada = " [destacada]" if p["id"] in r["destacadas"] else ""
            out.append(f"- {p['fecha']} · {dict(TIPOS)[p['tipo']]} · {p['titulo']}{destacada}: {datos or 'sin datos'}")
    if r["sin_confirmar"]:
        out += ["", f"Hay {r['sin_confirmar']} publicación(es) del calendario sin marcar como publicadas."]
    if r["nota"]:
        out += ["", "## Nota de quien lleva la cuenta", r["nota"]]
    return "\n".join(out) + "\n"
