"""Diagnóstico para preparar el motor Codex en el Mac. Solo lee; escribe «diagnostico.txt» en la carpeta actual.

  python3 diagnostico.py "/Users/…/Documents/Reels con Codex/Clientes"

Recoge: versiones de las herramientas, los scripts de la skill y sus opciones, y la ESTRUCTURA de las carpetas
(nombres y número de archivos). No copia el contenido de documentos, videos ni claves. Revisa el archivo antes de
compartirlo: incluye nombres de carpetas, y por tanto de clientes.
"""
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from collections import Counter

SALIDA = []


def di(*t):
    SALIDA.append(" ".join(str(x) for x in t))


def version(*orden):
    exe = shutil.which(orden[0]) or (orden[0] if os.path.isfile(orden[0]) else None)
    if not exe:
        return "no encontrado"
    try:
        r = subprocess.run([exe, *orden[1:]], capture_output=True, text=True, timeout=30)
    except Exception as e:
        return f"error: {e}"
    return f"{(r.stdout or r.stderr).splitlines()[0] if (r.stdout or r.stderr) else '?'}  [{exe}]"


def skill(nombre):
    base = os.path.join(os.path.expanduser("~"), ".claude", "skills", nombre)
    di(f"\n## Skill {nombre}: {'en ' + base if os.path.isdir(base) else 'no instalada'}")
    if not os.path.isdir(base):
        return
    for raiz, dirs, archivos in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in ("node_modules", "__pycache__", ".git", "sonidos", "fuentes"))
        for n in sorted(archivos):
            p = os.path.join(raiz, n)
            di("-", os.path.relpath(p, base))
            if n.endswith((".py", ".mjs")):
                with open(p, encoding="utf-8", errors="replace") as f:
                    texto = f.read()
                for m in re.finditer(r"add_argument\(([^\n]*)", texto):
                    di("      arg:", m.group(1)[:160])
                if n.endswith(".mjs"):
                    for m in re.finditer(r"process\.argv[^\n]*", texto):
                        di("      argv:", m.group(0)[:160])


def arbol(raiz, nivel=0, maximo=6):
    try:
        entradas = sorted(os.scandir(raiz), key=lambda e: e.name.lower())
    except OSError as e:
        di("  " * nivel + f"(sin permiso: {e})")
        return
    carpetas = [e for e in entradas if e.is_dir(follow_symlinks=False) and e.name not in ("node_modules", ".git", "cache")]
    archivos = [e for e in entradas if not e.is_dir(follow_symlinks=False) and not e.name.startswith(".")]
    interesantes = [e.name for e in archivos if re.search(r"\.(json|md)$|referenc|^FINAL", e.name, re.I)]
    resto = Counter(os.path.splitext(e.name)[1].lower() or "(sin extensión)" for e in archivos if e.name not in interesantes)
    for n in interesantes[:25]:
        extra = ""
        if n == "proyecto.json":
            try:
                with open(os.path.join(raiz, n), encoding="utf-8-sig") as f:
                    d = json.load(f)
                extra = f"  claves={sorted(d)}"
                if isinstance(d.get("referencia"), dict):
                    extra += f" referencia.id={d['referencia'].get('id')} claves={sorted(d['referencia'])}"
            except Exception as e:
                extra = f"  (no legible: {e})"
        di("  " * nivel + "· " + n + extra)
    if len(interesantes) > 25:
        di("  " * nivel + f"· … y {len(interesantes) - 25} más")
    if resto:
        di("  " * nivel + "· otros: " + ", ".join(f"{v} {k}" for k, v in resto.most_common()))
    if nivel >= maximo:
        return
    for c in carpetas[:40]:
        di("  " * nivel + "▸ " + c.name)
        arbol(c.path, nivel + 1, maximo)
    if len(carpetas) > 40:
        di("  " * nivel + f"▸ … y {len(carpetas) - 40} carpetas más")


def main():
    if len(sys.argv) < 2 or not os.path.isdir(sys.argv[1]):
        raise SystemExit('Uso: python3 diagnostico.py "<carpeta de clientes>"')
    di("# Diagnóstico del editor de reels")
    di(platform.platform(), "· Python", platform.python_version(), sys.executable)
    casa = os.path.expanduser("~")
    for nombre, orden in (("ffmpeg", ("ffmpeg", "-version")), ("ffprobe", ("ffprobe", "-version")), ("node", ("node", "--version")),
                          ("claude", ("claude", "--version")),
                          ("python skill codex", (os.path.join(casa, ".reels-codex", "python", "bin", "python3"), "--version"))):
        di(f"{nombre}: {version(*orden)}")
    for s in ("editar-reels-codex", "editar-reels-descargandolo"):
        skill(s)
    di("\n## Estructura de", os.path.abspath(sys.argv[1]))
    arbol(sys.argv[1])
    with open("diagnostico.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(SALIDA) + "\n")
    print(f"Listo: {os.path.abspath('diagnostico.txt')} ({len(SALIDA)} líneas)")


if __name__ == "__main__":
    main()
