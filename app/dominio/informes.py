"""El informe mensual: la aplicación calcula las cifras y Claude (o tú) las interpreta."""
from . import metricas, perfil

TIPO = "informe"
NOMBRE = "Informe mensual"


def _c(cid, titulo, tipo, ayuda="", **extra):
    return {"id": cid, "titulo": titulo, "tipo": tipo, "ayuda": ayuda, **extra}


CAMPOS = (
    _c("titulo", "Título", "linea"),
    _c("de_parte", "De parte de", "linea", "Tu nombre o el de tu agencia", propio=True),
    _c("lectura", "Resumen del mes", "texto", "Qué pasó, en pocas líneas. Las cifras se añaden solas."),
    _c("funciono", "Lo que funcionó", "lista", "Una cosa por línea"),
    _c("mejorar", "Lo que hay que mejorar", "lista", "Una cosa por línea"),
    _c("recomendaciones", "Recomendaciones", "lista", "Alimentan las ideas del mes siguiente una vez aprobado el informe"),
    _c("proximo_mes", "Plan del próximo mes", "texto"),
)


def material(cliente, doc):
    partes = [metricas.legible(metricas.resumen(cliente, doc["id"])),
              metricas.legible(metricas.resumen(cliente, metricas.anterior(doc["id"]))),
              perfil.legible(perfil.leer(cliente)["respuestas"]), doc.get("indicaciones") or ""]
    return "\n".join(partes)


def desde_claude(cliente, datos, previo):
    d = {**previo}
    for cid in ("lectura", "proximo_mes"):
        d[cid] = datos.get(cid) or ""
    for cid in ("funciono", "mejorar", "recomendaciones"):
        d[cid] = datos.get(cid) or []
    return d
