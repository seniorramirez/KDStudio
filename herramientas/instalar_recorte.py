"""Instala el recorte de personas, necesario para poner textos detrás de quien habla.

  python herramientas/instalar_recorte.py

Descarga el modelo Robust Video Matting (unos 16 MB, licencia GPL-3.0: se usa tal cual, no se redistribuye) a
<espacio de trabajo>/_datos/recorte/. Usa torch: si tu Python ya lo tiene, lo reutiliza; si no, lo instala en un entorno
aparte (unos cientos de MB). El recorte se hace entero en este equipo. Anota las rutas en ~/.editor-reels/recorte.json.
Para quitarlo basta borrar esa carpeta y ese archivo. Necesita internet una vez.
"""
import hashlib
import os
import subprocess
import sys
import urllib.request
import venv

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from app.config import Config                       # noqa: E402
from app.util import ES_WINDOWS, guardar_json       # noqa: E402

MODELO = "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.torchscript"
SHA256 = "f01e0c9338b9a6a31b881ea6d4360d70c1e549701b3792e14c9ed88d6196c5a1"
NECESITA = "import torch, numpy, PIL"


def sirve(python):
    return subprocess.run([python, "-c", NECESITA], capture_output=True).returncode == 0


def main():
    config = Config()
    destino = os.path.join(config.dir_datos, "recorte")
    os.makedirs(destino, exist_ok=True)
    python = sys.executable
    if not sirve(python):
        entorno = os.path.join(destino, "venv")
        python = os.path.join(entorno, "Scripts", "python.exe") if ES_WINDOWS else os.path.join(entorno, "bin", "python")
        if not os.path.isfile(python):
            print("Creando el entorno aparte…", flush=True)
            venv.create(entorno, with_pip=True)
        print("Instalando torch, numpy y Pillow (puede tardar varios minutos)…", flush=True)
        # el pip principal verifica los certificados con el almacén del sistema; nunca se desactiva esa comprobación
        subprocess.run([sys.executable, "-m", "pip", "--python", python, "install", "--disable-pip-version-check",
                        "--only-binary=:all:", "torch", "numpy", "pillow"], check=True)
    else:
        print("Tu Python ya tiene torch: se reutiliza.", flush=True)
    modelo = os.path.join(destino, "rvm.torchscript")
    if not os.path.isfile(modelo):
        print("Descargando el modelo de recorte…", flush=True)
        urllib.request.urlretrieve(MODELO, modelo + ".part")
        os.replace(modelo + ".part", modelo)
    with open(modelo, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != SHA256:
            os.remove(modelo)
            raise SystemExit("El modelo descargado no es el esperado; se ha borrado. Vuelve a intentarlo.")
    if not sirve(python):
        raise SystemExit("torch no quedó disponible")
    guardar_json(os.path.join(config.carpeta, "recorte.json"), {"python": python, "modelo": modelo})
    print(f"Listo.\n  python: {python}\n  modelo: {modelo}\nCierra la aplicación y vuelve a abrirla.")


if __name__ == "__main__":
    main()
