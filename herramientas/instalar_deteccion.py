"""Instala la detección de personas en un entorno aparte, sin tocar tu Python.

  python herramientas/instalar_deteccion.py

Usa OpenCV y su detector de caras YuNet (licencia MIT). El análisis se hace entero en este equipo.
Crea <espacio de trabajo>/_datos/deteccion/ con un entorno propio y el modelo, y anota dónde quedaron en
~/.editor-reels/deteccion.json. Para quitarlo basta borrar esa carpeta y ese archivo. Necesita internet una vez.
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

PAQUETE = "opencv-python-headless==4.11.0.86"
MODELO = ("https://media.githubusercontent.com/media/opencv/opencv_zoo/f12e12798e8314f7c074a6656816c048dcc95b7a/"
          "models/face_detection_yunet/face_detection_yunet_2023mar.onnx")
SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"


def main():
    if sys.version_info[:2] < (3, 10):
        raise SystemExit("Hace falta Python 3.10 o posterior.")
    config = Config()
    destino = os.path.join(config.dir_datos, "deteccion")
    entorno = os.path.join(destino, "venv")
    python = os.path.join(entorno, "Scripts", "python.exe") if ES_WINDOWS else os.path.join(entorno, "bin", "python")
    os.makedirs(destino, exist_ok=True)
    if not os.path.isfile(python):
        print("Creando el entorno aparte…", flush=True)
        venv.create(entorno, with_pip=True)
    print(f"Instalando {PAQUETE} (puede tardar unos minutos)…", flush=True)
    # Se usa el pip principal sobre el entorno nuevo: verifica los certificados con el almacén del sistema, así que
    # funciona con antivirus que inspeccionan las descargas. La verificación nunca se desactiva.
    subprocess.run([sys.executable, "-m", "pip", "--python", python, "install", "--disable-pip-version-check",
                    "--only-binary=:all:", PAQUETE], check=True)
    modelo = os.path.join(destino, "caras.onnx")
    if not os.path.isfile(modelo):
        print("Descargando el modelo de caras…", flush=True)
        urllib.request.urlretrieve(MODELO, modelo + ".part")
        os.replace(modelo + ".part", modelo)
    with open(modelo, "rb") as f:
        huella = hashlib.sha256(f.read()).hexdigest()
    if huella != SHA256:
        os.remove(modelo)
        raise SystemExit("El modelo descargado no es el esperado; se ha borrado. Vuelve a intentarlo.")
    print("Comprobando…", flush=True)
    subprocess.run([python, "-c", "import cv2; cv2.FaceDetectorYN; print('OpenCV', cv2.__version__)"], check=True)
    guardar_json(os.path.join(config.carpeta, "deteccion.json"), {"python": python, "modelo": modelo})
    print(f"Listo.\n  entorno: {entorno}\n  modelo:  {modelo}\nCierra la aplicación y vuelve a abrirla.")


if __name__ == "__main__":
    main()
