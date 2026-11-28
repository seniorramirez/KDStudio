"""Carga un efecto ya aprobado y dice qué tipos de toma de apoyo añade.  python probar_efecto.py <skill> <efecto.py>"""
import json
import os
import sys


def main():
    skill, ruta = sys.argv[1:3]
    sys.path.insert(0, os.path.join(skill, "scripts"))
    import apoyos

    antes = set(apoyos.TIPOS)
    with open(ruta, "rb") as f:
        exec(compile(f.read(), ruta, "exec"), {"__name__": "efecto_cliente", "__file__": ruta, "AP": apoyos})
    nuevos = sorted(set(apoyos.TIPOS) - antes)
    if not nuevos:
        raise SystemExit("El archivo no registra ningún tipo nuevo (falta @AP.plantilla o el nombre ya existe).")
    print(json.dumps(nuevos))


if __name__ == "__main__":
    main()
