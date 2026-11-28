"""Video con ffmpeg: datos, fotograma exacto, copia para reproducir, tira de miniaturas y cambios de plano.

Portado de revisor/revisor.py, sin suponer 9:16 y con las cachés fuera de la carpeta del cliente.
"""
import json
import os
import re
import threading
from datetime import datetime

from .. import util
from ..util import ErrorUsuario, firma


class Medios:
    def __init__(self, herramientas, cache):
        self.h = herramientas
        self.cache = cache
        self._probe = {}
        self._candados = {}
        self._guardia = threading.Lock()

    def _candado(self, clave):
        with self._guardia:
            return self._candados.setdefault(clave, threading.Lock())

    def correr(self, args, timeout=900):
        if not self.h.ffmpeg:
            raise ErrorUsuario("Falta ffmpeg", 500)
        return util.correr([self.h.ffmpeg, "-hide_banner", "-nostdin", *args], text=True, encoding="utf-8", errors="replace",
                           timeout=timeout)

    def probe(self, ruta):
        st = os.stat(ruta)
        k = (ruta, st.st_mtime_ns, st.st_size)
        if k in self._probe:
            return self._probe[k]
        if not self.h.ffprobe:
            raise ErrorUsuario("Falta ffprobe", 500)
        r = util.correr([self.h.ffprobe, "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                         "stream=width,height,r_frame_rate,avg_frame_rate,nb_read_packets:stream_side_data=rotation:"
                         "format=duration", "-of", "json", ruta], text=True, encoding="utf-8", errors="replace", timeout=300)
        j = json.loads(r.stdout or "{}")
        s = (j.get("streams") or [{}])[0]

        def razon(t):
            n, _, d = str(t or "0/1").partition("/")
            return float(n) / float(d or 1) if float(d or 1) else 0.0

        real, media = razon(s.get("r_frame_rate")), razon(s.get("avg_frame_rate"))
        fps = media or real or 30.0
        variable = bool(real and media and abs(real - media) > 0.5)
        if not variable and real:
            fps = real
        dur = float((j.get("format") or {}).get("duration") or 0)
        ancho, alto = s.get("width"), s.get("height")
        giro = next((int(x["rotation"]) for x in s.get("side_data_list") or [] if "rotation" in x), 0)
        if abs(giro) % 180 == 90:
            ancho, alto = alto, ancho
        if not ancho:
            raise ErrorUsuario(f"No parece un video: {os.path.basename(ruta)}")
        self._probe[k] = {"fps": round(fps, 3), "dur": round(dur, 3), "ancho": ancho, "alto": alto, "variable": variable,
                          "fotogramas": int(s.get("nb_read_packets") or round(dur * fps)),
                          "modificado": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")}
        return self._probe[k]

    def _dir(self, ruta, *extra):
        d = os.path.join(self.cache, firma(os.path.abspath(ruta), os.stat(ruta).st_mtime_ns, *extra))
        os.makedirs(d, exist_ok=True)
        return d

    def _generar(self, destino, args):
        """Crea «destino» una sola vez, escribiendo antes a un temporal."""
        with self._candado(destino):
            if not os.path.isfile(destino):
                base, ext = os.path.splitext(destino)
                tmp = f"{base}.tmp{ext}"
                r = self.correr([*args, "-y", tmp])
                if r.returncode != 0 or not os.path.isfile(tmp):
                    raise ErrorUsuario("ffmpeg no pudo procesar el video: " + (r.stderr or "")[-300:], 500)
                os.replace(tmp, destino)
        return destino

    def fotograma(self, ruta, f, ancho=0):
        v = self.probe(ruta)
        f = max(0, min(int(f), v["fotogramas"] - 1))
        ancho = max(120, min(int(ancho or v["ancho"]), v["ancho"]))
        # Se busca medio fotograma antes: ffmpeg entrega el primero con tiempo >= al pedido, que es justo el f.
        t = max(0.0, (f - 0.5) / v["fps"])
        destino = os.path.join(self._dir(ruta), f"{f:06d}_{ancho}.jpg")
        return self._generar(destino, ["-v", "error", "-ss", f"{t:.6f}", "-i", ruta, "-frames:v", "1",
                                       "-vf", f"scale={ancho}:-2", "-q:v", "2"])

    def proxy(self, ruta, destino=None, recorte=None):
        """Copia ligera a fps constante, solo para reproducir en el navegador (H.264 High, faststart)."""
        v = self.probe(ruta)
        fps = v["fps"]
        destino = destino or os.path.join(self._dir(ruta, "proxy"), "reproducir.mp4")
        lado = "scale='if(gt(iw,ih),min(1280,iw),min(720,iw))':-2"
        if recorte:                       # solo la zona que interesa, ampliada si quedó muy pequeña
            x, y, w, h = recorte
            lado = (f"crop=trunc(iw*{w:.4f}/2)*2:trunc(ih*{h:.4f}/2)*2:trunc(iw*{x:.4f}):trunc(ih*{y:.4f}),"
                    "scale='max(540,min(720,iw))':-2")
        return self._generar(destino, ["-v", "error", "-i", ruta, "-vf", f"{lado},fps={fps},format=yuv420p", "-c:v", "libx264",
                                       "-profile:v", "high", "-preset", "veryfast", "-crf", "23", "-g", str(max(1, round(fps))),
                                       "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"])

    def tira(self, ruta, cada):
        v = self.probe(ruta)
        cada = max(1, int(cada))
        cada = max(cada, -(-v["fotogramas"] // 400))          # como mucho 400 miniaturas
        d = self._dir(ruta, "tira", cada)
        listo = os.path.join(d, "listo")
        with self._candado(d):
            if not os.path.isfile(listo):
                modo = ["-fps_mode", "passthrough"] if self.h.version_ffmpeg >= (5, 1) else ["-vsync", "0"]
                r = self.correr(["-v", "error", "-y", "-i", ruta, "-vf", f"select='not(mod(n\\,{cada}))',scale=-2:128",
                                 *modo, "-q:v", "4", os.path.join(d, "%05d.jpg")])
                if r.returncode != 0:
                    raise ErrorUsuario("No se pudo crear la tira: " + (r.stderr or "")[-300:], 500)
                open(listo, "w").close()
        return d, sorted(x for x in os.listdir(d) if x.endswith(".jpg"))

    def cambios_plano(self, ruta, umbral=0.3):
        r = self.correr(["-i", ruta, "-an", "-vf", f"select='gt(scene,{umbral})',showinfo", "-f", "null", "-"])
        cortes = []
        for t in map(float, re.findall(r"pts_time:([\d.]+)", r.stderr or "")):
            if t > 0.3 and (not cortes or t - cortes[-1] > 0.4):
                cortes.append(round(t, 3))
        return cortes

    def tiene_audio(self, ruta):
        r = util.correr([self.h.ffprobe, "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                         "-of", "csv=p=0", ruta], text=True, timeout=60)
        return bool(r.stdout.strip())

    def hoja(self, carpeta_fotogramas, destino, columnas=4, filas=3):
        """Une los JPG numerados (0001.jpg…) en hojas de contacto: destino-01.jpg, destino-02.jpg…"""
        r = self.correr(["-v", "error", "-y", "-framerate", "1", "-i", os.path.join(carpeta_fotogramas, "%04d.jpg"), "-vf",
                         f"scale=360:640:force_original_aspect_ratio=decrease,pad=360:640:(ow-iw)/2:(oh-ih)/2:color=black,"
                         f"tile={columnas}x{filas}:padding=6:color=white", "-q:v", "4", destino + "-%02d.jpg"])
        return r.returncode == 0
