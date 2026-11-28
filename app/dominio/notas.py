"""Notas por fotograma. Mismo formato que el revisor original: trabajo/revision/notas.json y NOTAS-REVISION.md."""
import base64
import os
import threading
from datetime import datetime

from ..util import ErrorUsuario, es_ruta_nota, guardar_json, guardar_texto, leer_json

_CANDADO = threading.RLock()
ESTADOS = ("pendiente", "hecha", "borrada")
ALCANCES = ("fotograma", "tramo", "todo")


def carpeta(reel):
    return os.path.join(reel, "trabajo", "revision")


def leer(reel):
    return leer_json(os.path.join(carpeta(reel), "notas.json"), []) or []


def pendientes(reel):
    return sum(1 for n in leer(reel) if n.get("estado") == "pendiente")


def _guardar(reel, ns):
    guardar_json(os.path.join(carpeta(reel), "notas.json"), ns)
    md = [f"# Notas de revisión · {os.path.basename(reel)}", "",
          "Cada nota dice en qué versión, fotograma y segundo; hasta dónde llega el cambio y qué hay en pantalla en ese momento.",
          "Las formas van en fracciones (0-1) del cuadro: [x, y, ancho, alto] o flecha [x1, y1, x2, y2]. Captura en la columna «captura».", ""]
    for n in ns:
        if n.get("estado") != "borrada":
            md += texto_nota(n) + [""]
    guardar_texto(os.path.join(carpeta(reel), "NOTAS-REVISION.md"), "\n".join(md))


def texto_nota(n, captura="trabajo/revision/"):
    r = n.get("rango") or [n.get("t", 0)] * 2
    alc = {"fotograma": "solo este fotograma", "tramo": f"tramo {r[0]:.2f}–{r[1]:.2f} s", "todo": "TODO el reel (regla)"}[n["alcance"]]
    md = [f"## Nota {n['id']} · {n['version']} · f{n['fotograma']} · {n['t']:.3f} s · {alc} · {n.get('estado', 'pendiente').upper()}",
          f"- **Pide**: {n['texto']}"]
    cx = n.get("contexto") or {}
    if cx.get("subtitulo"):
        md.append(f"- Subtítulo en pantalla: «{cx['subtitulo']}» · palabra dicha: «{cx.get('palabra') or '—'}»")
    elif cx.get("palabra"):
        md.append(f"- Palabra dicha: «{cx['palabra']}»")
    if cx.get("graficos"):
        md.append("- Gráficos activos: " + "; ".join(f"{g.get('id')} ({g.get('tipo')}: «{g.get('texto') or ''}»)" for g in cx["graficos"]))
    if cx.get("escenas"):
        md.append("- Escenas propias: " + "; ".join(f"{e.get('escena')} · {e.get('texto') or e.get('tipo')}" for e in cx["escenas"]))
    for fo in n.get("formas", []):
        md.append(f"- Marca {fo['tipo']}: {[round(v, 3) for v in fo['c']]}")
    if n.get("captura"):
        md.append(f"- Captura: `{captura}{n['captura']}` · creada {n.get('fecha', '')}")
    return md


def validar_formas(formas):
    out = []
    for f in (formas or [])[:50]:
        if not (isinstance(f, dict) and f.get("tipo") in ("caja", "flecha", "punto") and isinstance(f.get("c"), list)):
            raise ErrorUsuario("Marca dibujada no válida")
        n = 2 if f["tipo"] == "punto" else 4
        try:
            c = [round(max(0.0, min(1.0, float(v))), 4) for v in f["c"][:n]]
        except (TypeError, ValueError):
            raise ErrorUsuario("Marca dibujada no válida")
        if len(c) != n:
            raise ErrorUsuario("Marca dibujada no válida")
        out.append({"tipo": f["tipo"], "c": c})
    return out


def guardar_captura(destino, datos_url):
    """Guarda la captura JPEG que manda el navegador. Devuelve False si no es un JPEG."""
    pref = "data:image/jpeg;base64,"
    if not str(datos_url).startswith(pref):
        return False
    try:
        b = base64.b64decode(str(datos_url)[len(pref):], validate=True)
    except ValueError:
        return False
    if not b.startswith(b"\xff\xd8"):
        return False
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, "wb") as f:
        f.write(b)
    return True


def crear(reel, version, info, d):
    texto = str(d.get("texto", "")).strip()
    if d.get("alcance") not in ALCANCES or not texto:
        raise ErrorUsuario("Falta el alcance o el texto de la nota")
    try:
        f = max(0, min(int(d.get("fotograma", 0)), info["fotogramas"] - 1))
        rango = [round(float(x), 3) for x in (d.get("rango") or [f / info["fps"]] * 2)][:2]
        assert len(rango) == 2
    except (TypeError, ValueError, AssertionError):
        raise ErrorUsuario("Fotograma o tramo no válido")
    formas = validar_formas(d.get("formas"))
    with _CANDADO:
        ns = leer(reel)
        nid = max([x["id"] for x in ns] + [0]) + 1
        cap = f"nota-{nid:04d}.jpg"
        if not guardar_captura(os.path.join(carpeta(reel), cap), d.get("captura")):
            cap = None
        nota = {"id": nid, "version": version, "fotograma": f, "t": round(f / info["fps"], 3), "fps": info["fps"],
                "alcance": d["alcance"], "rango": sorted(rango), "texto": texto[:4000], "formas": formas,
                "contexto": d.get("contexto") if isinstance(d.get("contexto"), dict) else {}, "captura": cap,
                "estado": "pendiente", "fecha": datetime.now().strftime("%Y-%m-%d %H:%M")}
        ns.append(nota)
        _guardar(reel, ns)
    return nota


def cambiar(reel, nid, d):
    with _CANDADO:
        ns = leer(reel)
        for x in ns:
            if x["id"] == nid:
                if "estado" in d:
                    if d["estado"] not in ESTADOS:
                        raise ErrorUsuario("Estado no válido")
                    x["estado"] = d["estado"]
                if "texto" in d:
                    if not str(d["texto"]).strip():
                        raise ErrorUsuario("La nota no puede quedar vacía")
                    x["texto"] = str(d["texto"]).strip()[:4000]
                _guardar(reel, ns)
                return x
    raise ErrorUsuario("Esa nota no existe", 404)


def ruta_captura(reel, nombre):
    if not es_ruta_nota(nombre):
        raise ErrorUsuario("No existe", 404)
    p = os.path.join(carpeta(reel), nombre)
    if not os.path.isfile(p):
        raise ErrorUsuario("No existe", 404)
    return p
