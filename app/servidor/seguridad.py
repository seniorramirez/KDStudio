"""La aplicación puede lanzar Claude: solo debe atender a su propia página en este equipo.

- Host exacto (frena el «DNS rebinding»).
- Cookie con el secreto del lanzador, HttpOnly y SameSite=Strict, para todo /api.
- Los cambios exigen además el Origin exacto y una cabecera propia (otra web, u otro puerto local, no pueden).
"""
import hmac
from http.cookies import CookieError, SimpleCookie

CSP = ("default-src 'self'; img-src 'self' data: blob:; media-src 'self'; script-src 'self'; style-src 'self'; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
CSP_ARCHIVO = "default-src 'none'; style-src 'unsafe-inline'; sandbox"


def hosts(puerto):
    return {f"127.0.0.1:{puerto}", f"localhost:{puerto}"}


def host_valido(cabeceras, puerto):
    return (cabeceras.get("Host") or "").lower() in hosts(puerto)


def cookie(puerto):
    return f"er_{puerto}"


def igual(a, b):
    return hmac.compare_digest(str(a).encode(), str(b).encode())


def con_sesion(cabeceras, puerto, secreto):
    try:
        c = SimpleCookie(cabeceras.get("Cookie") or "")
    except CookieError:
        return False
    m = c.get(cookie(puerto))
    return bool(m) and igual(m.value, secreto)


def puede_cambiar(cabeceras, puerto):
    origen = (cabeceras.get("Origin") or "").lower()
    return origen in {f"http://{h}" for h in hosts(puerto)} and origen == f"http://{(cabeceras.get('Host') or '').lower()}" \
        and cabeceras.get("X-Editor") == "1"
