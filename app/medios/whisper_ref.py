"""Transcribe un WAV de 16 kHz mono con Whisper, si está instalado.  python whisper_ref.py audio.wav salida.txt"""
import sys
import wave


def main():
    entrada, salida = sys.argv[1:3]
    try:
        import numpy as np
        import whisper
    except ImportError:
        raise SystemExit(3)
    with wave.open(entrada, "rb") as w:
        audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
    modelo = whisper.load_model("small")
    res = modelo.transcribe(audio, condition_on_previous_text=False, fp16=False)
    with open(salida, "w", encoding="utf-8") as f:
        for s in res["segments"]:
            f.write(f"{s['start']:7.2f}–{s['end']:7.2f}  {s['text'].strip()}\n")


if __name__ == "__main__":
    main()
