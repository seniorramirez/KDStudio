"""Convierte una referencia en material que Claude puede leer: fotogramas con su segundo, hojas, transcripción y texto.

Claude no ve video. Todo esto se hace sin IA.
"""
import html
import os
import re
import shutil
import subprocess
import zipfile

from ..util import ErrorUsuario, correr, guardar_json, guardar_texto, leer_texto

MAX_FOTOGRAMAS = 36
GUION_WHISPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "whisper_ref.py")


def instantes(dur, cortes, maximo=MAX_FOTOGRAMAS):
    """Segundos a capturar: el arranque, justo después de cada cambio de plano y relleno uniforme."""
    fijos = [0.0] + [min(c + 0.05, max(dur - 0.05, 0)) for c in cortes]
    if len(fijos) > maximo:
        paso = len(fijos) / maximo
        fijos = [fijos[int(i * paso)] for i in range(maximo)]
    resto = maximo - len(fijos)
    if resto > 0 and dur > 0:
        n = min(resto, max(1, int(dur * 2)))
        for i in range(n):
            t = (i + 0.5) * dur / n
            if all(abs(t - x) > 0.25 for x in fijos):
                fijos.append(t)
    return sorted({round(t, 3) for t in fijos})


def preparar(medios, herramientas, motor_python, ficha, carpeta, avisar=lambda t: None, cancelado=lambda: False):
    origen = os.path.join(carpeta, ficha["archivo"])
    ev = os.path.join(carpeta, "evidencia")
    shutil.rmtree(ev, ignore_errors=True)
    os.makedirs(ev)
    tipo = ficha["tipo"]
    if tipo == "video":
        return _video(medios, herramientas, motor_python, origen, carpeta, ev, avisar, cancelado, ficha.get("recorte"))
    if tipo == "imagen":
        destino = os.path.join(ev, "imagen.jpg")
        r = medios.correr(["-v", "error", "-y", "-i", origen, "-vf", "scale='min(1600,iw)':-2", "-frames:v", "1", "-q:v", "3", destino])
        if r.returncode != 0:
            raise ErrorUsuario("No pude leer la imagen")
    elif tipo == "pdf":
        shutil.copy2(origen, os.path.join(ev, "documento.pdf"))
    elif tipo == "docx":
        guardar_texto(os.path.join(ev, "texto.txt"), texto_docx(origen))
    else:
        guardar_texto(os.path.join(ev, "texto.txt"), (leer_texto(origen, "") or "")[:400_000])
    return {}


def texto_docx(ruta, tope=20_000_000):
    try:
        with zipfile.ZipFile(ruta) as z:
            if z.getinfo("word/document.xml").file_size > tope:
                raise ErrorUsuario("El documento es demasiado grande")
            x = z.read("word/document.xml").decode("utf-8", "replace")
    except (zipfile.BadZipFile, KeyError):
        raise ErrorUsuario("No parece un documento de Word válido")
    x = re.sub(r"</w:p>", "\n", x)
    x = re.sub(r"<w:tab/>", "\t", x)
    return html.unescape(re.sub(r"<[^>]+>", "", x)).strip()


class _Cancelar:
    """Adapta «cancelado()» a la forma de un threading.Event."""

    def __init__(self, cancelado):
        self.is_set = cancelado


def _video(medios, herramientas, motor_python, origen, carpeta, ev, avisar, cancelado, recorte=None):
    def seguir():
        if cancelado():
            raise ErrorUsuario("Cancelado")

    avisar("Creando la copia a fps constante")
    proxy = os.path.join(carpeta, "proxy.mp4")
    if os.path.isfile(proxy):
        os.remove(proxy)
    medios.proxy(origen, proxy, recorte)
    v = medios.probe(proxy)
    seguir()
    avisar("Buscando cambios de plano")
    cortes = medios.cambios_plano(proxy)
    seguir()
    avisar("Sacando fotogramas")
    fotos, numeradas = os.path.join(ev, "fotogramas"), os.path.join(ev, "_numeradas")
    os.makedirs(fotos)
    os.makedirs(numeradas)
    lista = []
    for i, t in enumerate(instantes(v["dur"], cortes), 1):
        seguir()
        f = min(v["fotogramas"] - 1, int(round(t * v["fps"])))
        nombre = f"t_{f / v['fps']:08.3f}s.jpg"
        shutil.copy2(medios.fotograma(proxy, f, 540), os.path.join(fotos, nombre))
        shutil.copy2(os.path.join(fotos, nombre), os.path.join(numeradas, f"{i:04d}.jpg"))
        lista.append({"archivo": f"fotogramas/{nombre}", "t": round(f / v["fps"], 3), "hoja": (i - 1) // 12 + 1,
                      "posicion": (i - 1) % 12 + 1, "tras_corte": any(0 <= t - c < 0.2 for c in cortes)})
    medios.hoja(numeradas, os.path.join(ev, "hoja"))
    shutil.rmtree(numeradas, ignore_errors=True)
    transcrito = False
    if medios.tiene_audio(proxy):
        avisar("Transcribiendo el audio (opcional)")
        wav = os.path.join(ev, "_audio.wav")
        medios.correr(["-v", "error", "-y", "-i", proxy, "-vn", "-ac", "1", "-ar", "16000", wav])
        from ..trabajos import pasos
        bandera = _Cancelar(cancelado)
        try:
            with pasos.turno_pesado(bandera, lambda e: avisar(e["texto"])):
                r = correr([motor_python, GUION_WHISPER, wav, os.path.join(ev, "transcripcion.txt")], env=herramientas.env(),
                           timeout=1800)
            transcrito = r.returncode == 0
        except pasos.Cancelado:
            raise ErrorUsuario("Cancelado")
        except (OSError, subprocess.TimeoutExpired, pasos.ErrorPaso):
            pass                                 # la transcripción es opcional
        if os.path.isfile(wav):
            os.remove(wav)
    info = {"dur": v["dur"], "fps": v["fps"], "ancho": v["ancho"], "alto": v["alto"], "cortes": cortes,
            "transcrito": transcrito}
    guardar_json(os.path.join(ev, "indice.json"), {**info, "hojas": "hoja-NN.jpg, 12 fotogramas por hoja, de izquierda a derecha",
                                                   "fotogramas": lista})
    return info
