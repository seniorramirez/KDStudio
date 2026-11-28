"""Utilidades comunes: JSON atómico, nombres seguros, rutas confinadas y procesos."""
import atexit
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
import unicodedata
import uuid
from datetime import datetime

ES_WINDOWS = os.name == "nt"


class ErrorUsuario(Exception):
    """Error que se muestra tal cual en la interfaz."""

    def __init__(self, mensaje, codigo=400):
        super().__init__(mensaje)
        self.codigo = codigo


def ahora():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hoy():
    return datetime.now().strftime("%Y-%m-%d")


def nuevo_id(prefijo):
    return f"{prefijo}_{uuid.uuid4().hex[:10]}"


def _leer(ruta, errores="strict"):
    # En Windows, leer justo mientras otro hilo reemplaza el archivo da un permiso denegado pasajero.
    for intento in range(20):
        try:
            with open(ruta, encoding="utf-8-sig", errors=errores) as f:
                return f.read()
        except PermissionError:
            if intento == 19 or os.path.isdir(ruta):
                raise
            time.sleep(0.05)


def leer_texto(ruta, defecto=None):
    try:
        return _leer(ruta, "replace")
    except OSError:
        return defecto


def leer_json(ruta, defecto=None):
    try:
        return json.loads(_leer(ruta))
    except (OSError, ValueError):
        return defecto


def _reemplazar(tmp, ruta):
    # En Windows un antivirus o un lector puede retener el destino un instante.
    for intento in range(20):
        try:
            os.replace(tmp, ruta)
            return
        except PermissionError:
            if intento == 19:
                raise
            time.sleep(0.05)


def guardar_texto(ruta, texto):
    os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
    tmp = f"{ruta}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(texto)
    _reemplazar(tmp, ruta)


def guardar_json(ruta, obj):
    guardar_texto(ruta, json.dumps(obj, ensure_ascii=False, indent=1))


def copiar(origen, destino):
    os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
    shutil.copy2(origen, destino)


def huella(ruta):
    """SHA-256 del archivo, o None si no existe."""
    try:
        h = hashlib.sha256()
        with open(ruta, "rb") as f:
            for trozo in iter(lambda: f.read(1 << 20), b""):
                h.update(trozo)
        return h.hexdigest()
    except OSError:
        return None


def firma(*cosas):
    """Huella corta de un conjunto de valores serializables."""
    return hashlib.sha1(json.dumps(cosas, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def nfc(texto):
    return unicodedata.normalize("NFC", str(texto))


def slug(texto):
    t = unicodedata.normalize("NFD", str(texto).lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:48] or "sin-nombre"


_RESERVADOS = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def nombre_seguro(nombre, largo=120):
    """Nombre de archivo o carpeta válido en Windows y Mac, sin componentes de ruta."""
    n = nfc(nombre).replace("\\", "/").split("/")[-1]
    n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", n).strip().strip(".").strip()
    if not n:
        raise ErrorUsuario("Nombre no válido")
    base, ext = os.path.splitext(n)
    if base.lower() in _RESERVADOS:
        base = "_" + base
    return base[: max(1, largo - len(ext))].rstrip(" .") + ext[:16]


def es_ruta_nota(nombre):
    return bool(re.fullmatch(r"nota-\d{4,6}\.jpg", str(nombre or "")))


def libre(ruta):
    """Devuelve una ruta que no exista, añadiendo (2), (3)…"""
    base, ext = os.path.splitext(ruta)
    n, r = 2, ruta
    while os.path.exists(r):
        r = f"{base} ({n}){ext}"
        n += 1
    return r


def _canon(ruta):
    return os.path.normcase(nfc(os.path.realpath(ruta)))


def dentro(raiz, ruta):
    """True si «ruta» (resolviendo enlaces) queda dentro de «raiz»."""
    r, p = _canon(raiz), _canon(ruta)
    return p == r or p.startswith(r.rstrip("\\/") + os.sep)


def confinar(raiz, relativa):
    """Une una ruta relativa a una raíz y rechaza las que se salen."""
    p = os.path.abspath(os.path.join(raiz, relativa))
    if not dentro(raiz, p):
        raise ErrorUsuario(f"Ruta fuera de la carpeta permitida: {relativa}")
    return p


def memoria_libre():
    """GB de memoria disponibles, o None si no se puede saber en este sistema."""
    try:
        if ES_WINDOWS:
            import ctypes

            class Estado(ctypes.Structure):
                _fields_ = [("tam", ctypes.c_ulong), ("carga", ctypes.c_ulong)] + [
                    (n, ctypes.c_ulonglong) for n in ("total", "libre", "tpag", "lpag", "tvirt", "lvirt", "ext")]

            e = Estado()
            e.tam = ctypes.sizeof(e)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e)):
                return e.libre / 1024 ** 3
            return None
        if os.path.isfile("/proc/meminfo"):
            with open("/proc/meminfo") as f:
                for l in f:
                    if l.startswith("MemAvailable:"):
                        return int(l.split()[1]) / 1024 ** 2
        r = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5)       # macOS
        pagina = int(re.search(r"page size of (\d+)", r.stdout).group(1))
        libres = sum(int(re.search(rf"{k}:\s+(\d+)", r.stdout).group(1))
                     for k in ("Pages free", "Pages inactive", "Pages speculative"))
        return libres * pagina / 1024 ** 3
    except Exception:
        return None


def opciones_proceso():
    """Opciones para poder matar después el árbol completo del proceso."""
    if ES_WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {"start_new_session": True}


def matar_arbol(proc):
    if proc.poll() is not None:
        return
    try:
        if ES_WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=20)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        pass


# ---------------------------------------------------------------- ningún proceso sobrevive a la aplicación
_HIJOS = set()
_CANDADO_HIJOS = threading.Lock()
_GRUPO = []          # Windows: [(kernel32, job)] una vez creado; [None] si no se pudo
CERRANDO = threading.Event()          # la aplicación se está cerrando: lo que falle ahora es por eso


def _crear_grupo_windows():
    """Un «job» de Windows que se cierra cuando termina la aplicación, como sea que termine, y se lleva a sus procesos."""
    import ctypes
    from ctypes import wintypes

    class Basico(ctypes.Structure):
        _fields_ = [("tiempo_proceso", ctypes.c_int64), ("tiempo_job", ctypes.c_int64), ("limites", wintypes.DWORD),
                    ("minimo", ctypes.c_size_t), ("maximo", ctypes.c_size_t), ("activos", wintypes.DWORD),
                    ("afinidad", ctypes.c_size_t), ("prioridad", wintypes.DWORD), ("reparto", wintypes.DWORD)]

    class Extendido(ctypes.Structure):
        _fields_ = [("basico", Basico), ("es", ctypes.c_uint64 * 6), ("memoria_proceso", ctypes.c_size_t),
                    ("memoria_job", ctypes.c_size_t), ("pico_proceso", ctypes.c_size_t), ("pico_job", ctypes.c_size_t)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = k.CreateJobObjectW(None, None)
    info = Extendido()
    info.basico.limites = 0x2000            # matar los procesos al cerrar el job
    if not job or not k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
        return None
    return k, job


def vigilar(proc):
    """Apunta un proceso hijo para que no quede vivo cuando la aplicación se cierre."""
    with _CANDADO_HIJOS:
        _HIJOS.difference_update([p for p in _HIJOS if p.poll() is not None])
        _HIJOS.add(proc)
        if ES_WINDOWS:
            try:
                if not _GRUPO:
                    _GRUPO.append(_crear_grupo_windows())
                if _GRUPO[0]:
                    k, job = _GRUPO[0]
                    k.AssignProcessToJobObject(job, int(proc._handle))
            except Exception:                   # sin job queda la limpieza al salir
                pass
    return proc


def soltar(proc):
    """Ya terminó: deja de apuntarlo, para no retener sus tuberías."""
    with _CANDADO_HIJOS:
        _HIJOS.discard(proc)


@atexit.register
def matar_hijos():
    """Al salir con normalidad (también en Mac): se detiene todo lo que siga en marcha."""
    CERRANDO.set()
    with _CANDADO_HIJOS:
        vivos = list(_HIJOS)
        _HIJOS.clear()
    for p in vivos:
        matar_arbol(p)


def correr(argv, timeout=None, **opciones):
    """Como «subprocess.run» capturando la salida, pero si algo falla se detiene el proceso con los que haya abierto."""
    opciones = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE, **opciones_proceso(),
                **opciones}
    p = vigilar(subprocess.Popen(argv, **opciones))
    try:
        salida, errores = p.communicate(timeout=timeout)
    except BaseException:
        matar_arbol(p)
        try:
            p.communicate(timeout=10)           # cierra las tuberías
        except (subprocess.TimeoutExpired, OSError, ValueError):
            pass
        raise
    finally:
        soltar(p)
    return subprocess.CompletedProcess(argv, p.returncode, salida, errores)
