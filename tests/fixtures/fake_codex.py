"""Imita a Codex («--version», «login status», «exec») para las pruebas. El escenario va como [[escenario:nombre]]."""
import json
import os
import re
import struct
import sys
import time
import zlib


def png(ancho=64, alto=48, color=(180, 83, 31)):
    def trozo(tipo, datos):
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos))

    fila = b"\x00" + bytes(color) * ancho
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(fila * alto)) + trozo(b"IEND", b""))


def main():
    args = sys.argv[1:]
    if args == ["--version"]:
        print("codex-cli 0.0.0 (falso)")
        return
    if args == ["login", "status"]:
        print("Logged in using ChatGPT")
        return
    if args == ["exec", "--help"]:
        print("--sandbox <MODE>  --skip-git-repo-check  --json  --image <FILE>")
        return
    sys.stdin.reconfigure(encoding="utf-8")
    pedido = sys.stdin.read()
    registro = os.environ.get("FAKE_REGISTRO_CODEX")
    if registro:
        with open(registro, "a", encoding="utf-8") as f:
            f.write(json.dumps({"args": args, "pedido": pedido, "cwd": os.getcwd(), "archivos": sorted(os.listdir(".")),
                                "env": sorted(k for k in os.environ if k.endswith("API_KEY"))}) + "\n")
    m = re.search(r"\[\[escenario:(\w+)\]\]", pedido)
    esc = m.group(1) if m else "exito"

    def decir(o):
        print(json.dumps(o), flush=True)

    decir({"type": "thread.started", "thread_id": "hilo-1"})
    if esc == "auth":
        decir({"type": "turn.failed", "error": {"message": "401 Unauthorized: not logged in"}})
        sys.exit(1)
    if esc == "limite":
        decir({"type": "error", "message": "You have hit your usage limit"})
        sys.exit(1)
    if esc == "colgado":
        time.sleep(120)
    if esc == "roto":
        with open("imagen.png", "wb") as f:
            f.write(b"esto no es una imagen")
    elif esc == "aparte":
        d = os.path.join(os.environ["CODEX_HOME"], "generated_images", "hilo-1")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "ig_1.png"), "wb") as f:
            f.write(png())
    elif esc != "sin_imagen":
        with open("imagen.png", "wb") as f:
            f.write(png())
    decir({"type": "item.completed", "item": {"type": "agent_message", "text": "Imagen creada"}})
    decir({"type": "turn.completed"})


if __name__ == "__main__":
    main()
