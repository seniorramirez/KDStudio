"""Ejecuta reel.py de la skill añadiendo los efectos propios del cliente, sin tocar la skill.

  python ejecutar_reel.py <carpeta de la skill> <aprobados.json> --proyecto=<reel>

aprobados.json: [{"ruta": "...efecto.py", "sha": "..."}]. Solo se carga un archivo si su contenido es el que se aprobó.
Cada efecto usa el contrato de apoyos.py: @AP.plantilla def nombre(n, datos, inicio, fin, marca) -> (html, js, efectos)
y puede añadir estilos con AP.CSS += "...".
"""
import hashlib
import json
import os
import runpy
import sys


def main():
    skill, lista, *resto = sys.argv[1:]
    guiones = os.path.join(skill, "scripts")
    sys.path.insert(0, guiones)
    import apoyos

    with open(lista, encoding="utf-8") as f:
        aprobados = json.load(f)
    for e in aprobados:
        with open(e["ruta"], "rb") as f:
            codigo = f.read()
        if hashlib.sha256(codigo).hexdigest() != e["sha"]:
            raise SystemExit(f"El efecto cambió desde que se aprobó: {e['ruta']}")
        exec(compile(codigo, e["ruta"], "exec"), {"__name__": "efecto_cliente", "__file__": e["ruta"], "AP": apoyos})
        print("efecto propio cargado:", os.path.basename(e["ruta"]))
    script = os.path.join(guiones, "reel.py")
    sys.argv = [script, *resto]
    runpy.run_path(script, run_name="__main__")


if __name__ == "__main__":
    main()
