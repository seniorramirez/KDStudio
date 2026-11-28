"""Ejecuta los pasos de montaje como subprocesos, con registro, progreso y cancelación."""
import contextlib
import queue
import subprocess
import threading
import time

from .. import util
from ..util import matar_arbol, opciones_proceso

MINUTOS_POR_PASO = 120
ESPERAR_GB = 1.5        # no empieza un paso con menos memoria libre que esto…
ESPERA_MAXIMA = 300     # …y si en estos segundos no se libera, se rinde
CORTAR_GB = 0.6         # si durante un paso baja de esto, se detiene para no bloquear el equipo
PAUSA = 2.0
# Los pasos pesados no se solapan: un montaje y la preparación de una referencia van por carriles distintos de la cola.
PESADO = threading.Lock()


class ErrorPaso(Exception):
    pass


class Cancelado(Exception):
    pass


def correr(pasos, herramientas, registro, avisar, cancelar):
    for paso in pasos:
        if cancelar.is_set():
            raise Cancelado()
        if paso.si and not paso.si():
            continue
        avisar({"tipo": "etapa", "texto": paso.titulo})
        if paso.antes:
            paso.antes()
        if paso.argv:
            _proceso(paso, [str(a) for a in paso.argv()], herramientas, registro, avisar, cancelar)
        if paso.despues:
            paso.despues()


@contextlib.contextmanager
def turno_pesado(cancelar, avisar=lambda e: None):
    """Espera a que no haya otro paso pesado en marcha y a que haya memoria libre; suelta el turno al salir."""
    dicho = False
    while not PESADO.acquire(timeout=0.5):
        if cancelar.is_set():
            raise Cancelado()
        if not dicho:
            avisar({"tipo": "aviso", "texto": "Esperando a que termine otra tarea pesada"})
            dicho = True
    try:
        limite, dicho = time.monotonic() + ESPERA_MAXIMA, False
        while True:
            libre = util.memoria_libre()
            if libre is None or libre >= ESPERAR_GB:
                break
            if cancelar.is_set():
                raise Cancelado()
            if time.monotonic() > limite:
                raise ErrorPaso(f"Hay muy poca memoria libre ({libre:.1f} GB). Cierra programas (navegador, editores) y "
                                "pulsa Reintentar.")
            if not dicho:
                avisar({"tipo": "aviso", "texto": f"Poca memoria libre ({libre:.1f} GB): espero a que se libere antes de seguir"})
                dicho = True
            time.sleep(PAUSA)
        yield
    finally:
        PESADO.release()


def _proceso(paso, argv, herramientas, registro, avisar, cancelar):
    with turno_pesado(cancelar, avisar):
        _ejecutar(paso, argv, herramientas, registro, avisar, cancelar)


def _ejecutar(paso, argv, herramientas, registro, avisar, cancelar):
    with open(registro, "a", encoding="utf-8") as log:
        log.write(f"\n===== {paso.titulo}\n{subprocess.list2cmdline(argv)}\n")
        log.flush()
        try:
            p = subprocess.Popen(argv, cwd=paso.cwd or None, env=herramientas.env(paso.env), stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                 errors="replace", **opciones_proceso())
        except OSError as e:
            raise ErrorPaso(f"{paso.titulo}: no pude ejecutar {argv[0]} ({e})")
        util.vigilar(p)
        try:
            _seguir(paso, p, log, avisar, cancelar)
        finally:
            matar_arbol(p)                 # si algo falló a mitad, el programa no se queda trabajando solo
            util.soltar(p)


def _seguir(paso, p, log, avisar, cancelar):
    lineas = queue.Queue()

    def leer():
        for l in p.stdout:
            lineas.put(l)
        lineas.put(None)

    threading.Thread(target=leer, daemon=True).start()
    cola, ultimo, dicha, limite = [], 0.0, None, time.monotonic() + MINUTOS_POR_PASO * 60
    revisado, escasa = 0.0, 0
    while True:
        if cancelar.is_set():
            raise Cancelado()
        if time.monotonic() - revisado > 1.0:
            revisado = time.monotonic()
            libre = util.memoria_libre()
            escasa = escasa + 1 if libre is not None and libre < CORTAR_GB else 0
            if escasa >= 2:            # dos lecturas seguidas, para no cortar por un pico
                raise ErrorPaso(f"{paso.titulo}: se detuvo porque el equipo se quedaba sin memoria ({libre:.1f} GB "
                                "libres). Cierra programas y pulsa Reintentar.")
        if time.monotonic() > limite:
            raise ErrorPaso(f"{paso.titulo}: tardó demasiado y se detuvo")
        try:
            l = lineas.get(timeout=0.25)
        except queue.Empty:
            continue
        if l is None:
            break
        log.write(l)
        l = l.strip()
        if l:
            cola.append(l)
            del cola[:-25]
            if time.monotonic() - ultimo > 1.0:
                avisar({"tipo": "salida", "texto": l[:300]})
                ultimo, dicha = time.monotonic(), l
    p.wait()
    if p.returncode != 0:
        raise ErrorPaso(f"{paso.titulo} falló (código {p.returncode}):\n" + "\n".join(cola[-12:]))
    if cola and cola[-1] != dicha:
        avisar({"tipo": "salida", "texto": cola[-1][:300]})
