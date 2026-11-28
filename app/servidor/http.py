"""Servidor HTTP local (biblioteca estándar)."""
import json
import os
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from ..util import ErrorUsuario, confinar
from . import api, api_agenda, api_carruseles, api_crecimiento, api_ia, api_perfil, archivos, seguridad  # noqa: F401  (los «api_» registran rutas)

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "web")
MAXIMO_JSON = 25 * 1024 * 1024


class Peticion:
    def __init__(self, h, q):
        self.h = h
        self.q = q
        self._json = None

    def json(self):
        if self._json is None:
            try:
                n = int(self.h.headers.get("Content-Length") or 0)
            except ValueError:
                raise ErrorUsuario("Petición no válida")
            if n > MAXIMO_JSON:
                raise ErrorUsuario("Petición demasiado grande", 413)
            try:
                cuerpo = self.h.rfile.read(n) if n > 0 else b"{}"
                self.h.cuerpo_leido = True
                self._json = json.loads(cuerpo or b"{}")
            except ValueError:
                raise ErrorUsuario("JSON no válido")
            if not isinstance(self._json, dict):
                raise ErrorUsuario("JSON no válido")
        return self._json


class Manejador(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"          # Safari solo reproduce video con rangos sobre HTTP/1.1
    app = None
    timeout = 600

    def log_message(self, *a):
        pass

    def cabecera(self, estado, cabeceras):
        self.respondido = True
        self.send_response(estado)
        base = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Content-Security-Policy": seguridad.CSP,
                "Cross-Origin-Resource-Policy": "same-origin"}
        for k, v in {**base, **cabeceras}.items():
            self.send_header(k, v)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()

    def json(self, obj, estado=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8", "replace")
        self.cabecera(estado, {"Content-Type": "application/json; charset=utf-8", "Content-Length": str(len(b)),
                               "Cache-Control": "no-store"})
        if self.command != "HEAD":
            self.wfile.write(b)

    def _atender(self):
        self.respondido = False
        self.cuerpo_leido = False
        try:
            self._ruta()
        except ErrorUsuario as e:
            self._fallo(str(e), e.codigo)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True
        except Exception as e:
            traceback.print_exc()
            self._fallo(f"Error interno: {type(e).__name__}: {e}", 500)
        finally:
            if self._cuerpo_pendiente():
                self.close_connection = True

    def _cuerpo_pendiente(self):
        """Un cuerpo sin leer contaminaría la siguiente petición de la misma conexión."""
        try:
            return int(self.headers.get("Content-Length") or 0) > 0 and not self.cuerpo_leido
        except ValueError:
            return True

    def _descartar_cuerpo(self):
        """Lee y tira cuerpos pequeños: si se cierra sin leerlos, el navegador puede no ver el mensaje de error."""
        try:
            queda = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return
        if 0 < queda <= MAXIMO_JSON:
            while queda > 0:
                trozo = self.rfile.read(min(1 << 16, queda))
                if not trozo:
                    return
                queda -= len(trozo)
            self.cuerpo_leido = True

    def _fallo(self, mensaje, codigo):
        if self.respondido:
            self.close_connection = True
            return
        if self._cuerpo_pendiente():
            self._descartar_cuerpo()
            if self._cuerpo_pendiente():
                self.close_connection = True
        self.json({"error": mensaje}, codigo)

    def _ruta(self):
        puerto = self.server.server_address[1]
        if not seguridad.host_valido(self.headers, puerto):
            raise ErrorUsuario("Dirección no permitida", 403)
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
        metodo = "GET" if self.command == "HEAD" else self.command
        secreto = self.app.config.datos["secreto"]

        if not u.path.startswith("/api/"):
            if metodo != "GET":
                raise ErrorUsuario("No encontrado", 404)
            if u.path == "/" and "t" in q:
                if not seguridad.igual(q["t"], secreto):
                    raise ErrorUsuario("Enlace no válido: abre la aplicación con su lanzador", 403)
                self.cabecera(303, {"Location": "/", "Content-Length": "0", "Set-Cookie":
                              f"{seguridad.cookie(puerto)}={secreto}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000"})
                return
            rel = unquote(u.path).lstrip("/") or "index.html"
            f = confinar(WEB, rel)
            if not os.path.isfile(f):
                raise ErrorUsuario("No encontrado", 404)
            archivos.enviar(self, f, cache=False)
            return

        if not seguridad.con_sesion(self.headers, puerto, secreto):
            raise ErrorUsuario("Sesión no válida: abre la aplicación con su lanzador", 401)
        if metodo != "GET" and not seguridad.puede_cambiar(self.headers, puerto):
            raise ErrorUsuario("Petición rechazada (origen no permitido)", 403)
        for m, patron, funcion in api.RUTAS:
            x = patron.match(u.path) if m == metodo else None
            if x:
                r = funcion(self.app, Peticion(self, q), **{k: unquote(v) for k, v in x.groupdict().items()})
                if not self.respondido:
                    self.json(r)
                return
        raise ErrorUsuario("No encontrado", 404)

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = _atender


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # En Windows, reutilizar la dirección permitiría que dos copias escuchen en el mismo puerto
    allow_reuse_address = os.name != "nt"


def crear(app, puerto):
    clase = type("ManejadorApp", (Manejador,), {"app": app})
    return Servidor(("127.0.0.1", puerto), clase)
