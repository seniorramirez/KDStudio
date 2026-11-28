"""Envío de archivos con rangos (portado del revisor) y recepción de subidas grandes sin cargarlas en memoria."""
import mimetypes
import os
import shutil

from ..util import ErrorUsuario

MAXIMO_SUBIDA = 30 * 1024 ** 3
TIPOS = {".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".html": "text/html; charset=utf-8", ".mp4": "video/mp4", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".png": "image/png", ".webp": "image/webp", ".svg": "image/svg+xml"}


def tipo(ruta):
    return TIPOS.get(os.path.splitext(ruta)[1].lower()) or mimetypes.guess_type(ruta)[0] or "application/octet-stream"


def enviar(h, ruta, contenido=None, cache=True, extra=None):
    try:
        tam = os.path.getsize(ruta)
        f = open(ruta, "rb")
    except OSError:
        raise ErrorUsuario("No existe", 404)
    with f:
        rango = h.headers.get("Range")
        ini, fin, estado = 0, tam - 1, 200
        if rango and rango.startswith("bytes=") and "," not in rango:
            try:
                a, b = rango[6:].strip().split("-", 1)
                ini = int(a) if a else max(0, tam - int(b))
                fin = min(int(b), tam - 1) if (a and b) else tam - 1
                estado = 206
            except ValueError:
                ini, fin = 0, tam - 1
            if estado == 206 and (ini >= tam or ini > fin):
                h.cabecera(416, {"Content-Range": f"bytes */{tam}", "Content-Length": "0"})
                return
        cab = {"Content-Type": contenido or tipo(ruta), "Accept-Ranges": "bytes", "Content-Length": str(fin - ini + 1),
               "Cache-Control": "max-age=3600" if cache else "no-store", **(extra or {})}
        if estado == 206:
            cab["Content-Range"] = f"bytes {ini}-{fin}/{tam}"
        h.cabecera(estado, cab)
        if h.command == "HEAD":
            return
        f.seek(ini)
        queda = fin - ini + 1
        try:
            while queda > 0:
                trozo = f.read(min(1 << 20, queda))
                if not trozo:
                    break
                h.wfile.write(trozo)
                queda -= len(trozo)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            h.close_connection = True


def recibir(h, destino):
    """Escribe el cuerpo de la petición en «destino» (primero a .part). Si se corta, no queda nada."""
    try:
        largo = int(h.headers.get("Content-Length") or -1)
    except ValueError:
        largo = -1
    if largo <= 0:
        raise ErrorUsuario("La subida está vacía", 411)
    if largo > MAXIMO_SUBIDA:
        raise ErrorUsuario("El archivo es demasiado grande", 413)
    carpeta = os.path.dirname(destino)
    os.makedirs(carpeta, exist_ok=True)
    if shutil.disk_usage(carpeta).free < largo + 500 * 1024 ** 2:
        raise ErrorUsuario("No hay espacio suficiente en el disco", 507)
    parte = destino + ".part"
    queda = largo
    try:
        with open(parte, "wb") as f:
            while queda > 0:
                trozo = h.rfile.read(min(1 << 20, queda))
                if not trozo:
                    raise ErrorUsuario("La subida se interrumpió", 400)
                f.write(trozo)
                queda -= len(trozo)
        os.replace(parte, destino)
        h.cuerpo_leido = True
    finally:
        if os.path.isfile(parte):
            os.remove(parte)
    return largo
