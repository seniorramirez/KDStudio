"""Lanzador:  python -m app [--puerto 8770] [--sin-abrir] [--espacio "D:\\Editor Reels"]"""
import argparse
import os
import signal
import sys
import threading
import webbrowser

from .aplicacion import Aplicacion
from .config import Config
from .servidor import http


def main():
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if sys.version_info < (3, 10):
        raise SystemExit("Hace falta Python 3.10 o superior.")
    ap = argparse.ArgumentParser(description="Editor de reels por cliente")
    ap.add_argument("--puerto", type=int, default=int(os.environ.get("PORT") or 0))
    ap.add_argument("--sin-abrir", action="store_true")
    ap.add_argument("--espacio", help="carpeta de trabajo (se guarda en la configuración)")
    ap.add_argument("--config", help="carpeta de configuración (por defecto ~/.editor-reels)")
    a = ap.parse_args()

    config = Config(a.config)
    if a.espacio:
        config.cambiar({"espacio": os.path.abspath(a.espacio)})
    puerto = a.puerto or config.datos["puerto"]
    os.makedirs(config.dir_datos, exist_ok=True)
    app = Aplicacion(config)
    try:
        srv = http.crear(app, puerto)
    except OSError as e:
        raise SystemExit(f"No puedo usar el puerto {puerto} ({e}). ¿Ya está abierta la aplicación? Prueba --puerto 8771.")
    url = f"http://127.0.0.1:{puerto}/?t={config.datos['secreto']}"
    print(f"Editor de reels\n  {url}\n  espacio de trabajo: {config.espacio}\n  Ctrl+C para cerrar.", flush=True)
    for aviso in app.herr.diagnostico(config)["avisos"]:
        print("  aviso:", aviso, flush=True)
    if not a.sin_abrir:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    for nombre in ("SIGTERM", "SIGHUP", "SIGBREAK"):          # cerrar la terminal también detiene los trabajos
        if hasattr(signal, nombre):
            signal.signal(getattr(signal, nombre), lambda *_: sys.exit(0))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nAplicación cerrada.")


if __name__ == "__main__":
    main()
