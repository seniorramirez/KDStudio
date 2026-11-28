"""Lanza Codex (OpenAI) para generar UNA imagen en una carpeta temporal. Es lo único que hace en la aplicación.

Recibe solo la descripción y, si se elige, una imagen de referencia del cliente. Usa la sesión de ChatGPT iniciada en
este equipo («codex login»); se quitan las claves de API para no facturar aparte.

SIN VERIFICAR con un Codex real: las órdenes siguen la documentación. Antes de usarlas se comprueba con
«codex exec --help» que las opciones existen en la versión instalada.
"""
import json
import os
import queue
import shutil
import subprocess
import threading
import time

from ..claude.puente import Resultado
from ..util import correr, matar_arbol, opciones_proceso, soltar, vigilar

QUITAR = ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL", "CODEX_ACCESS_TOKEN")
IMAGENES = (".png", ".jpg", ".jpeg", ".webp")
NECESARIAS = ("--sandbox", "--skip-git-repo-check")


def entorno(base):
    """Sin claves de API: ni las de OpenAI (se usa la suscripción) ni las de otros servicios, que no le hacen falta."""
    return {k: v for k, v in base.items() if k not in QUITAR and not k.upper().endswith("_API_KEY")}


def carpeta_codex():
    return os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")


def clasificar(texto):
    t = (texto or "").lower()
    if any(x in t for x in ("not logged in", "401", "unauthorized", "codex login", "authentication")):
        return "autenticacion", "Codex no tiene sesión iniciada. Ejecuta «codex login» con tu cuenta de ChatGPT."
    if any(x in t for x in ("usage limit", "rate limit", "429", "quota")):
        return "limite", "Llegaste al límite de uso de tu cuenta de ChatGPT. Espera a que se renueve y reintenta."
    return "otro", "Codex no pudo generar la imagen:\n" + (texto or "sin detalles")[-1200:]


class PuenteCodex:
    def __init__(self, config):
        self.config = config
        self._ayuda = None

    def orden(self):
        ruta = (self.config.datos.get("codex") or {}).get("ruta") or shutil.which("codex")
        if not ruta:
            return None
        return list(ruta) if isinstance(ruta, list) else [ruta]

    def _corto(self, *args):
        return correr([*self.orden(), *args], timeout=30, text=True, encoding="utf-8", errors="replace",
                      env=entorno(os.environ))

    def ayuda(self):
        """El texto de «codex exec --help», para saber qué opciones admite esta versión."""
        clave = tuple(self.orden() or ())
        if not self._ayuda or self._ayuda[0] != clave:
            r = self._corto("exec", "--help")
            self._ayuda = (clave, (r.stdout or "") + (r.stderr or ""))
        return self._ayuda[1]

    def comprobar(self):
        """Estado, sin datos personales."""
        if not self.orden():
            return {"disponible": False, "detalle": "No encuentro Codex en este equipo"}
        try:
            v = self._corto("--version")
            sesion = self._corto("login", "status")
            faltan = [o for o in NECESARIAS if o not in self.ayuda()]
        except (OSError, subprocess.TimeoutExpired) as e:
            return {"disponible": False, "detalle": str(e)}
        return {"disponible": True, "version": (v.stdout or "").strip(), "sesion": sesion.returncode == 0, "faltan": faltan}

    def argv(self, referencia=None):
        a = [*self.orden(), "exec", "--sandbox", "workspace-write", "--skip-git-repo-check"]
        if "--json" in self.ayuda():
            a.append("--json")
        if referencia:
            a.append(f"--image={referencia}")          # con «=» no se traga el argumento siguiente
        return a + ["-"]                               # el pedido entra por la entrada estándar

    def generar(self, pedido, cwd, referencia=None, al_evento=lambda e: None, cancelar=None, registro=None):
        """Devuelve Resultado con datos={"imagen": ruta} o el motivo del fallo."""
        if not self.orden():
            return Resultado(False, error="otro", mensaje="No encuentro Codex en este equipo")
        cancelar = cancelar or threading.Event()
        inicio = time.time() - 2
        try:
            faltan = [o for o in NECESARIAS if o not in self.ayuda()]
            if faltan:
                return Resultado(False, error="otro", mensaje="Esta versión de Codex no admite " + ", ".join(faltan))
            p = subprocess.Popen(self.argv(referencia), cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                 env=entorno(os.environ), **opciones_proceso())
        except (OSError, subprocess.TimeoutExpired) as e:
            return Resultado(False, error="otro", mensaje=f"No pude abrir Codex: {e}")
        vigilar(p)
        lineas = queue.Queue()

        def leer():
            for l in p.stdout:
                lineas.put(l)
            lineas.put(None)

        def escribir():
            try:
                p.stdin.write(pedido)
                p.stdin.close()
            except OSError:
                pass

        for f in (leer, escribir):
            threading.Thread(target=f, daemon=True).start()
        limite = time.monotonic() + 60 * (self.config.datos.get("codex") or {}).get("minutos_max", 10)
        hilo, cola_texto, fallo = None, [], ""
        salida = open(registro, "a", encoding="utf-8") if registro else None
        try:
            while True:
                if cancelar.is_set():
                    return Resultado(False, error="cancelado", mensaje="Cancelado")
                if time.monotonic() > limite:
                    return Resultado(False, error="tiempo", mensaje="Codex tardó más del tiempo máximo y se detuvo")
                try:
                    l = lineas.get(timeout=0.2)
                except queue.Empty:
                    continue
                if l is None:
                    break
                if salida:
                    salida.write(l)
                try:
                    e = json.loads(l)
                    tipo = str(e.get("type"))
                except (ValueError, AttributeError):
                    cola_texto.append(l)
                    del cola_texto[:-40]
                    continue
                if tipo == "thread.started":
                    hilo = str(e.get("thread_id") or "")
                    al_evento({"tipo": "info", "texto": "Codex conectado"})
                elif tipo in ("error", "turn.failed"):
                    fallo = json.dumps(e, ensure_ascii=False)
                elif tipo == "item.completed" and (e.get("item") or {}).get("type") == "agent_message":
                    al_evento({"tipo": "claude", "texto": str(e["item"].get("text") or "")[:600]})
            p.wait(timeout=30)
        finally:
            matar_arbol(p)
            soltar(p)
            if salida:
                salida.close()
        imagen = self._encontrar(cwd, hilo, inicio, referencia)
        if imagen and p.returncode == 0:
            return Resultado(True, datos={"imagen": imagen})
        if p.returncode == 0 and not fallo:
            return Resultado(False, error="formato", mensaje="Codex terminó sin crear ninguna imagen:\n"
                             + "".join(cola_texto)[-800:])
        error, mensaje = clasificar(fallo + "\n" + "".join(cola_texto))
        return Resultado(False, error=error, mensaje=mensaje)

    @staticmethod
    def _encontrar(cwd, hilo, inicio, referencia):
        """La imagen creada: en la carpeta del trabajo o, si no, donde Codex guarda las suyas."""
        def nuevas(carpeta, recursivo):
            out = []
            for raiz, dirs, archivos in os.walk(carpeta):
                out += [os.path.join(raiz, n) for n in archivos if n.lower().endswith(IMAGENES) and n != referencia]
                if not recursivo:
                    break
            return sorted((p for p in out if os.path.getmtime(p) >= inicio), key=os.path.getmtime)

        propias = nuevas(cwd, False)
        if propias:
            return propias[-1]
        base = os.path.join(carpeta_codex(), "generated_images")
        # con el identificador de la conversación no se confunde con imágenes de otro Codex abierto a la vez
        if hilo and os.path.isdir(os.path.join(base, os.path.basename(hilo))):
            base = os.path.join(base, os.path.basename(hilo))
        encontradas = nuevas(base, True)
        return encontradas[-1] if encontradas else None
