"""Entregar versiones: abrir su carpeta y liberar espacio mandando a la papelera lo que ya no se usa."""
import os
import shutil
import subprocess
import sys

from ..util import ES_WINDOWS, ErrorUsuario
from . import videos


def abrir_carpeta(ruta):
    """Muestra el archivo en el explorador del equipo."""
    ruta = os.path.normpath(ruta)
    if ES_WINDOWS:
        # el explorador exige esta forma; los nombres de archivo en Windows no pueden contener comillas
        subprocess.Popen(f'explorer /select,"{ruta}"')
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", ruta])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(ruta)])


def a_la_papelera(ruta):
    """A la papelera del sistema (se puede recuperar). Nunca borra definitivamente por su cuenta."""
    ruta = os.path.abspath(ruta)
    if ES_WINDOWS:
        import ctypes
        from ctypes import wintypes

        class Operacion(ctypes.Structure):
            _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_void_p),
                        ("pTo", ctypes.c_void_p), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                        ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]

        BORRAR, PERMITIR_DESHACER, SIN_PREGUNTAR, SILENCIO, SIN_ERRORES, AVISAR_SI_DEFINITIVO = 3, 0x40, 0x10, 0x4, 0x400, 0x4000
        lista = ctypes.create_unicode_buffer(ruta + "\0")          # la lista de archivos acaba en dos ceros
        op = Operacion(None, BORRAR, ctypes.addressof(lista), None,
                       PERMITIR_DESHACER | SIN_PREGUNTAR | SILENCIO | SIN_ERRORES | AVISAR_SI_DEFINITIVO, False, None, None)
        if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) != 0 or op.fAnyOperationsAborted or os.path.exists(ruta):
            raise ErrorUsuario(f"No pude mandar a la papelera: {os.path.basename(ruta)} (¿está abierto en otro programa?)")
        return
    if sys.platform != "darwin":
        raise ErrorUsuario("En este sistema no sé usar la papelera; borra los archivos a mano.")
    papelera = os.path.join(os.path.expanduser("~"), ".Trash")
    base, ext = os.path.splitext(os.path.basename(ruta))
    destino, n = os.path.join(papelera, base + ext), 2
    while os.path.exists(destino):
        destino, n = os.path.join(papelera, f"{base} {n}{ext}"), n + 1
    shutil.move(ruta, destino)


def liberables(alm, vid):
    """Lo que se puede quitar sin perder nada en uso: versiones descartadas y copias base o a medias sin dueño."""
    cliente, reel = alm.video(vid)
    motor = alm.motor(cliente)
    reg = videos.registro_versiones(reel)
    finales = [f for f in motor.finales(reel) if f.startswith("FINAL")]
    en_uso = {reg[f].get("base") for f in finales if f in reg and not reg[f].get("descartada")} - {None}
    out = [{"nombre": f, "motivo": "versión descartada"} for f in finales
           if reg.get(f, {}).get("descartada") and f not in en_uso]
    bases = os.path.join(reel, "trabajo", "app", "bases")
    for n in sorted(os.listdir(bases)) if os.path.isdir(bases) else []:
        rel = f"trabajo/app/bases/{n}"
        if rel not in en_uso:
            out.append({"nombre": rel, "motivo": "copia base sin usar"})
    out += [{"nombre": n, "motivo": "montaje a medias"} for n in sorted(os.listdir(reel))
            if n.startswith("_parcial_") and n.endswith(".mp4")]
    for x in out:
        x["bytes"] = os.path.getsize(os.path.join(reel, x["nombre"]))
    return out


def limpiar(alm, vid, nombres):
    cliente, reel = alm.video(vid)
    disponibles = {x["nombre"]: x for x in liberables(alm, vid)}
    elegidos = [n for n in nombres or [] if n in disponibles]
    if not elegidos:
        raise ErrorUsuario("No hay nada que liberar")
    reg = videos.registro_versiones(reel)
    liberado = 0
    try:
        for n in elegidos:
            a_la_papelera(os.path.join(reel, n))
            liberado += disponibles[n]["bytes"]
            reg.pop(n, None)
    finally:
        videos.guardar_registro(reel, reg)
    return {"quitados": len(elegidos), "bytes": liberado}
