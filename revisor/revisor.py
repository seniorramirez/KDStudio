"""REVISOR DE FOTOGRAMAS · ver un reel fotograma a fotograma, marcar sobre la imagen y dejar notas precisas para Claude.

  python3 revisor.py --reel "<carpeta del reel>"            (abre http://127.0.0.1:8770 en el navegador)
  python3 revisor.py --reel "<carpeta>" --puerto 8771 --sin-abrir

Sirve para cualquier reel de la skill editar-reels-codex (carpeta con FINAL - *.mp4 y trabajo/). Lee, si existen:
  trabajo/captions.json (subtítulos) · trabajo/words.json (palabras) · graficos/recursos/montaje.json (gráficos con sus segundos)
  trabajo/capas/cajas.json (dónde está cada gráfico) · trabajo/plan.json → escenas propias (sus momentos, vía render.mjs plan)
Escribe SOLO en trabajo/revision/:
  notas.json            cada nota con versión, fotograma, segundo, alcance (fotograma | tramo | todo), formas dibujadas
                        (coordenadas 0-1), texto y el contexto de ese instante (subtítulo, palabra, gráficos, escenas)
  NOTAS-REVISION.md     las mismas notas en texto, para leerlas rápido
  nota-0001.jpg …       captura del fotograma con lo que dibujaste
  cache/                fotogramas extraídos (se puede borrar)
Solo escucha en este equipo (127.0.0.1). Para pararlo: Ctrl+C.
"""
import argparse, base64, hashlib, json, os, re, shutil, subprocess, sys, threading, webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

AQUI = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(description="Revisor de fotogramas de un reel")
ap.add_argument("--reel", default=".", help="carpeta del reel (la que tiene FINAL - *.mp4 y trabajo/)")
ap.add_argument("--puerto", type=int, default=int(os.environ.get("PORT") or 8770))
ap.add_argument("--sin-abrir", action="store_true")
a = ap.parse_args()

REEL = os.path.abspath(a.reel)
if os.path.basename(REEL) == "trabajo":
    REEL = os.path.dirname(REEL)
REV = os.path.join(REEL, "trabajo", "revision")
CACHE = os.path.join(REV, "cache")
NOTAS = os.path.join(REV, "notas.json")
LOCK = threading.Lock()
FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")
if not (FFMPEG and FFPROBE):
    sys.exit("Falta ffmpeg/ffprobe en el PATH (Mac: brew install ffmpeg).")
if not os.path.isdir(REEL):
    sys.exit(f"No existe la carpeta del reel: {REEL}")
os.makedirs(CACHE, exist_ok=True)


def leer(rel, defecto=None):
    p = os.path.join(REEL, rel)
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return defecto


def versiones():
    """Los vídeos del reel que se pueden revisar: FINAL - *.mp4 (y, si no hay, trabajo/reel-video.mp4)."""
    vs = sorted((f for f in os.listdir(REEL) if f.lower().endswith(".mp4") and f.startswith("FINAL")),
                key=lambda f: os.path.getmtime(os.path.join(REEL, f)))          # de la más antigua a la más nueva
    out = []
    for f in vs:
        out.append({"nombre": f, **probe(os.path.join(REEL, f))})
    if not out and os.path.isfile(os.path.join(REEL, "trabajo", "reel-video.mp4")):
        out.append({"nombre": "trabajo/reel-video.mp4", **probe(os.path.join(REEL, "trabajo", "reel-video.mp4"))})
    return out


_PROBE = {}


def probe(p):
    k = (p, os.path.getmtime(p))
    if k not in _PROBE:
        r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                            "stream=width,height,r_frame_rate,nb_read_packets:format=duration", "-of", "json", p],
                           capture_output=True, text=True)
        j = json.loads(r.stdout or "{}")
        s = (j.get("streams") or [{}])[0]
        n, d = (s.get("r_frame_rate") or "30/1").split("/")
        fps = float(n) / float(d or 1)
        dur = float((j.get("format") or {}).get("duration") or 0)
        _PROBE[k] = {"fps": round(fps, 3), "dur": round(dur, 3), "ancho": s.get("width"), "alto": s.get("height"),
                     "fotogramas": int(s.get("nb_read_packets") or round(dur * fps)),
                     "modificado": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M")}
    return _PROBE[k]


def ruta_version(nombre):
    """Solo vídeos de la lista (nada de rutas inventadas)."""
    for v in versiones():
        if v["nombre"] == nombre:
            return os.path.join(REEL, nombre), v
    return None, None


def escenas_propias():
    """Momentos de las escenas propias (REEL.apunta). Se calculan una vez con render.mjs plan y se guardan en revision/."""
    plan = leer("trabajo/plan.json", {}) or {}
    out = []
    gr = os.path.join(REEL, "graficos")
    for e in plan.get("escenas") or []:
        nombre = os.path.splitext(os.path.basename(e.get("html", "")))[0]
        if not re.fullmatch(r"[\w\-. ]+", nombre or ""):
            continue
        dst = os.path.join(REV, f"escena-{nombre}.json")
        html = os.path.join(gr, "escenas", nombre + ".html")
        if os.path.isfile(html) and (not os.path.isfile(dst) or os.path.getmtime(dst) < os.path.getmtime(html)):
            node, rmjs = shutil.which("node"), os.path.join(gr, "scripts", "render.mjs")
            if node and os.path.isfile(rmjs):
                try:
                    subprocess.run([node, rmjs, "plan", nombre, dst], cwd=gr, capture_output=True, timeout=180)
                except Exception:
                    pass
        j = leer(os.path.relpath(dst, REEL), None)
        items = j if isinstance(j, list) else (j or {}).get("graficos") or (j or {}).get("plan") or []
        for it in items:
            if isinstance(it, dict) and "desde" in it:
                out.append({"escena": nombre, "tipo": it.get("tipo"), "texto": it.get("texto"), "palabra": it.get("palabra"),
                            "t0": it.get("desde"), "t1": it.get("hasta")})
    return out


def info():
    m = leer("graficos/recursos/montaje.json", {}) or {}
    cajas = {g.get("id"): g.get("caja") for g in (leer("trabajo/capas/cajas.json", {}) or {}).get("graficos", [])}
    graf = []
    for g in m.get("graficos", []):
        graf.append({"id": g.get("id"), "tipo": g.get("tipo"), "texto": g.get("texto"), "sub": g.get("sub"),
                     "palabra": g.get("palabra"), "t0": g.get("t0"), "t1": g.get("t1"), "caja": cajas.get(g.get("id"))})
    caps = [{"texto": c.get("text"), "clave": c.get("key"), "t0": c.get("start"), "t1": c.get("end")}
            for c in (leer("trabajo/captions.json", []) or [])]
    w = leer("trabajo/words.json", {}) or {}
    palabras = [{"w": x.get("w"), "t0": x.get("start"), "t1": x.get("end")} for x in (w.get("words") if isinstance(w, dict) else w) or []]
    proy = leer("proyecto.json", {}) or {}
    return {"reel": os.path.basename(REEL), "cliente": proy.get("cliente") or os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(REEL)))),
            "titulo": proy.get("titulo"), "versiones": versiones(), "subtitulos": caps, "palabras": palabras, "graficos": graf,
            "ocultar_subs": m.get("ocultar_subs", []), "cara": m.get("cara"), "escenas": escenas_propias(), "notas": notas()}


def notas():
    try:
        with open(NOTAS, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def guarda_notas(ns):
    tmp = NOTAS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(ns, f, ensure_ascii=False, indent=1)
    os.replace(tmp, NOTAS)
    md = [f"# Notas de revisión · {os.path.basename(REEL)}", "",
          "Cada nota dice en qué versión, fotograma y segundo; hasta dónde llega el cambio y qué hay en pantalla en ese momento.",
          "Las formas van en fracciones (0-1) del cuadro: [x, y, ancho, alto] o flecha [x1, y1, x2, y2]. Captura en la columna «captura».", ""]
    for n in ns:
        if n.get("estado") == "borrada":
            continue
        alc = {"fotograma": "solo este fotograma", "tramo": f"tramo {n['rango'][0]:.2f}–{n['rango'][1]:.2f} s", "todo": "TODO el reel (regla)"}[n["alcance"]]
        md.append(f"## Nota {n['id']} · {n['version']} · f{n['fotograma']} · {n['t']:.3f} s · {alc} · {n.get('estado', 'pendiente').upper()}")
        md.append(f"- **Pide**: {n['texto']}")
        cx = n.get("contexto") or {}
        if cx.get("subtitulo"):
            md.append(f"- Subtítulo en pantalla: «{cx['subtitulo']}» · palabra dicha: «{cx.get('palabra') or '—'}»")
        if cx.get("graficos"):
            md.append("- Gráficos activos: " + "; ".join(f"{g['id']} ({g['tipo']}: «{g.get('texto') or ''}»)" for g in cx["graficos"]))
        if cx.get("escenas"):
            md.append("- Escenas propias: " + "; ".join(f"{e['escena']} · {e.get('texto') or e.get('tipo')}" for e in cx["escenas"]))
        for fo in n.get("formas", []):
            md.append(f"- Marca {fo['tipo']}: {[round(v, 3) for v in fo['c']]}" + (f" · «{fo['etiqueta']}»" if fo.get("etiqueta") else ""))
        md.append(f"- Captura: `trabajo/revision/{n['captura']}` · creada {n['fecha']}")
        md.append("")
    with open(os.path.join(REV, "NOTAS-REVISION.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))


def fotograma(nombre, f, ancho):
    p, v = ruta_version(nombre)
    if not p:
        return None
    f = max(0, min(int(f), v["fotogramas"] - 1))
    ancho = max(120, min(int(ancho), v["ancho"] or 1080))
    clave = hashlib.sha1(f"{nombre}|{os.path.getmtime(p)}".encode()).hexdigest()[:12]
    d = os.path.join(CACHE, clave)
    os.makedirs(d, exist_ok=True)
    dst = os.path.join(d, f"{f:06d}_{ancho}.jpg")
    if not os.path.isfile(dst):
        t = f / v["fps"]
        subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{t:.6f}", "-i", p, "-frames:v", "1", "-vf", f"scale={ancho}:-2",
                        "-q:v", "2", dst], capture_output=True)
    return dst if os.path.isfile(dst) else None


def copia_reproduccion(nombre):
    """Copia ligera SOLO para reproducir en el navegador (Safari rechaza vídeos con el nivel H.264 mal declarado, p. ej. 1080p60
    marcado como 4.1). 720×1280, mismos fps y duración, H.264 High 4.2, faststart. Los fotogramas a revisar salen del FINAL original."""
    p, v = ruta_version(nombre)
    if not p:
        return None
    clave = hashlib.sha1(f"{nombre}|{os.path.getmtime(p)}|proxy2".encode()).hexdigest()[:12]
    dst = os.path.join(CACHE, f"reproducir-{clave}.mp4")
    with LOCK_PROXY:
        if not os.path.isfile(dst):
            tmp = dst + ".tmp.mp4"
            subprocess.run([FFMPEG, "-v", "error", "-y", "-i", p, "-vf", "scale=720:-2,format=yuv420p", "-c:v", "libx264",
                            "-profile:v", "high", "-level:v", "4.2", "-preset", "veryfast", "-crf", "23", "-g", str(int(round(v["fps"]))),
                            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", tmp], capture_output=True)
            if os.path.isfile(tmp):
                os.replace(tmp, dst)
    return dst if os.path.isfile(dst) else None


LOCK_PROXY = threading.Lock()


def tira(nombre, cada):
    """Miniaturas de toda la versión (una cada «cada» fotogramas), en una sola pasada de ffmpeg."""
    p, v = ruta_version(nombre)
    if not p:
        return None
    clave = hashlib.sha1(f"{nombre}|{os.path.getmtime(p)}|tira{cada}".encode()).hexdigest()[:12]
    d = os.path.join(CACHE, "tira-" + clave)
    n = (v["fotogramas"] + cada - 1) // cada
    if not os.path.isdir(d) or len(os.listdir(d)) < n:
        os.makedirs(d, exist_ok=True)
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", p, "-vf", f"select='not(mod(n\\,{cada}))',scale=108:-2",
                        "-fps_mode", "passthrough", "-q:v", "4", os.path.join(d, "%05d.jpg")], capture_output=True)
    return d, sorted(os.listdir(d))


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"          # Safari solo reproduce vídeo con rangos sobre HTTP/1.1 (con 1.0 no arranca)
    solo_cabeceras = False

    def log_message(self, *x):
        pass

    def do_HEAD(self):
        self.solo_cabeceras = True
        self.do_GET()

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not self.solo_cabeceras:
            self.wfile.write(b)

    def _archivo(self, p, tipo, cache=True):
        tam = os.path.getsize(p)
        rango = self.headers.get("Range")
        ini, fin = 0, tam - 1
        if rango and rango.startswith("bytes=") and "," not in rango:
            a_, b_ = rango[6:].strip().split("-", 1)
            ini = int(a_) if a_ else max(0, tam - int(b_))
            fin = min(int(b_), tam - 1) if (a_ and b_) else tam - 1
            if ini >= tam or ini > fin:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{tam}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {ini}-{fin}/{tam}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(fin - ini + 1))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
        self.end_headers()
        if self.solo_cabeceras:
            return
        with open(p, "rb") as f:
            f.seek(ini)
            queda = fin - ini + 1
            while queda > 0:
                trozo = f.read(min(1 << 20, queda))
                if not trozo:
                    break
                try:
                    self.wfile.write(trozo)
                except (BrokenPipeError, ConnectionResetError):
                    return
                queda -= len(trozo)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self._archivo(os.path.join(AQUI, "index.html"), "text/html; charset=utf-8", cache=False)
            if u.path == "/api/info":
                return self._json(info())
            if u.path == "/video":
                p = copia_reproduccion(q.get("v", ""))
                return self._archivo(p, "video/mp4") if p else self._json({"error": "versión desconocida"}, 404)
            if u.path == "/api/preparar":
                return self._json({"ok": bool(copia_reproduccion(q.get("v", "")))})
            if u.path == "/fotograma":
                p = fotograma(q.get("v", ""), q.get("f", 0), q.get("w", 1080))
                return self._archivo(p, "image/jpeg") if p else self._json({"error": "no se pudo sacar el fotograma"}, 404)
            if u.path == "/tira":
                r = tira(q.get("v", ""), max(1, int(q.get("cada", 15))))
                return self._json({"n": len(r[1])} if r else {"error": "versión desconocida"}, 200 if r else 404)
            if u.path == "/tira/img":
                r = tira(q.get("v", ""), max(1, int(q.get("cada", 15))))
                i = int(q.get("i", 0))
                if r and 0 <= i < len(r[1]):
                    return self._archivo(os.path.join(r[0], r[1][i]), "image/jpeg")
                return self._json({"error": "no existe"}, 404)
            if u.path == "/captura":
                nombre = q.get("n", "")
                if re.fullmatch(r"nota-\d{4}\.jpg", nombre) and os.path.isfile(os.path.join(REV, nombre)):
                    return self._archivo(os.path.join(REV, nombre), "image/jpeg", cache=False)
                return self._json({"error": "no existe"}, 404)
            return self._json({"error": "no encontrado"}, 404)
        except Exception as e:
            return self._json({"error": str(e)}, 500)

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        if n > 25 * 1024 * 1024:
            return self._json({"error": "demasiado grande"}, 413)
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._json({"error": "JSON no válido"}, 400)
        if u.path == "/api/registro":                      # diagnóstico: eventos del vídeo que manda el navegador
            linea = f"{datetime.now().strftime('%H:%M:%S')} [{(self.headers.get('User-Agent') or '')[:60]}] {str(d.get('m', ''))[:300]}"
            print(linea, flush=True)
            with open(os.path.join(REV, "registro.log"), "a", encoding="utf-8") as f:
                f.write(linea + "\n")
            return self._json({"ok": True})
        with LOCK:
            ns = notas()
            if u.path == "/api/nota":
                _, v = ruta_version(d.get("version", ""))
                if not v or d.get("alcance") not in ("fotograma", "tramo", "todo") or not str(d.get("texto", "")).strip():
                    return self._json({"error": "falta la versión, el alcance o el texto"}, 400)
                nid = max([x["id"] for x in ns] + [0]) + 1
                cap = f"nota-{nid:04d}.jpg"
                img = str(d.get("captura", ""))
                if img.startswith("data:image/jpeg;base64,"):
                    with open(os.path.join(REV, cap), "wb") as f:
                        f.write(base64.b64decode(img.split(",", 1)[1]))
                f_ = int(d.get("fotograma", 0))
                nota = {"id": nid, "version": d["version"], "fotograma": f_, "t": round(f_ / v["fps"], 3), "fps": v["fps"],
                        "alcance": d["alcance"], "rango": [round(float(x), 3) for x in (d.get("rango") or [f_ / v["fps"]] * 2)],
                        "texto": str(d["texto"]).strip(), "formas": d.get("formas") or [], "contexto": d.get("contexto") or {},
                        "captura": cap, "estado": "pendiente", "fecha": datetime.now().strftime("%Y-%m-%d %H:%M")}
                ns.append(nota)
                guarda_notas(ns)
                return self._json(nota)
            if u.path == "/api/nota/estado":
                for x in ns:
                    if x["id"] == int(d.get("id", -1)) and d.get("estado") in ("pendiente", "hecha", "borrada"):
                        x["estado"] = d["estado"]
                        guarda_notas(ns)
                        return self._json(x)
                return self._json({"error": "no existe"}, 404)
            if u.path == "/api/nota/texto":
                for x in ns:
                    if x["id"] == int(d.get("id", -1)) and str(d.get("texto", "")).strip():
                        x["texto"] = str(d["texto"]).strip()
                        guarda_notas(ns)
                        return self._json(x)
                return self._json({"error": "no existe"}, 404)
        return self._json({"error": "no encontrado"}, 404)


if __name__ == "__main__":
    if not versiones():
        sys.exit(f"No hay ningún «FINAL - *.mp4» en {REEL}")
    if not os.path.isfile(NOTAS):
        guarda_notas([])
    srv = ThreadingHTTPServer(("127.0.0.1", a.puerto), H)
    url = f"http://127.0.0.1:{a.puerto}/"
    print(f"Revisor de fotogramas · {os.path.basename(REEL)}\n  {url}\n  notas → {os.path.relpath(REV, REEL)}/notas.json y NOTAS-REVISION.md\n  Ctrl+C para pararlo.", flush=True)
    if not a.sin_abrir:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nRevisor parado.")
