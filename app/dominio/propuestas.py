"""La propuesta de crecimiento: qué apartados tiene y de qué material sale. Los precios solo los escribe una persona."""
from . import metricas, perfil

TIPO = "propuesta"
NOMBRE = "Propuesta de crecimiento"
FORMATOS_PIEZA = (("carrusel", "Carrusel"), ("reel", "Reel"), ("historia", "Historia"))
OBJETIVOS = (("alcance", "Alcance"), ("guardados", "Guardados"), ("mensajes", "Mensajes"), ("ventas", "Ventas"))
SEMANAS = (4, 12)
MUESTRAS = 2
SIN_DATOS = "Sin datos"


def _c(cid, titulo, tipo, ayuda="", **extra):
    return {"id": cid, "titulo": titulo, "tipo": tipo, "ayuda": ayuda, **extra}


def _col(cid, nombre, tipo="linea", **extra):
    return {"id": cid, "nombre": nombre, "tipo": tipo, **extra}


# «propio»: lo escribe la persona; Claude no lo toca y sus cifras no se señalan
CAMPOS = (
    _c("titulo", "Título", "linea"),
    _c("de_parte", "De parte de", "linea", "Tu nombre o el de tu agencia, y cómo contactarte", propio=True),
    _c("fecha", "Fecha", "fecha", propio=True),
    _c("diagnostico", "Diagnóstico", "texto", "Cómo está hoy y qué se puede mejorar"),
    _c("objetivos", "Objetivos", "tabla", columnas=[
        _col("objetivo", "Objetivo"), _col("medicion", "Cómo se mide"), _col("partida", "Punto de partida")]),
    _c("pilares", "Temas de contenido", "tabla", columnas=[
        _col("nombre", "Tema"), _col("para_que", "Para qué sirve"), _col("ejemplos", "Ejemplos")]),
    _c("calendario", "Calendario propuesto", "tabla", columnas=[
        _col("semana", "Semana", "numero"), _col("formato", "Formato", "opcion", opciones=FORMATOS_PIEZA),
        _col("tema", "Tema"), _col("objetivo", "Busca", "opcion", opciones=OBJETIVOS)]),
    _c("alcance", "Qué incluye el servicio", "lista", "Una cosa por línea"),
    _c("seguimiento", "Cómo haremos el seguimiento", "texto"),
    _c("inversion", "Inversión", "tabla", "Solo lo escribes tú: Claude nunca pone precios", propio=True, columnas=[
        _col("concepto", "Concepto"), _col("precio", "Precio"), _col("detalle", "Detalle")]),
    _c("condiciones", "Condiciones", "texto", "Vigencia, forma de pago…", propio=True),
    _c("siguientes_pasos", "Siguientes pasos", "texto"),
)


def resultados(cliente):
    """Las cifras de los últimos tres meses que tengan datos."""
    return [r for r in (metricas.resumen(cliente, m) for m in metricas.meses(cliente)[:6]) if r["hay_datos"]][:3]


def material(cliente, doc):
    """Todo de donde pueden salir las cifras de una propuesta."""
    partes = [perfil.legible(perfil.leer(cliente)["respuestas"])]
    partes += [metricas.legible(r) for r in resultados(cliente)]
    partes.append(doc.get("indicaciones") or "")
    return "\n".join(partes)


def desde_claude(cliente, datos, previo):
    """El contenido a partir de la respuesta de Claude, conservando lo que es de la persona."""
    d = {**previo}
    for cid in ("diagnostico", "seguimiento", "siguientes_pasos"):
        d[cid] = datos.get(cid) or ""
    d["alcance"] = datos.get("alcance") or []
    d["objetivos"] = [{"objetivo": x.get("objetivo"), "medicion": x.get("como_se_mide"), "partida": x.get("punto_de_partida")}
                      for x in datos.get("objetivos") or [] if isinstance(x, dict)]
    if not resultados(cliente):                 # sin resultados anotados no hay punto de partida, diga lo que diga
        for x in d["objetivos"]:
            x["partida"] = SIN_DATOS
    d["pilares"] = [{"nombre": x.get("nombre"), "para_que": x.get("para_que"),
                     "ejemplos": " · ".join(str(e) for e in x.get("ejemplos") or [])}
                    for x in datos.get("pilares") or [] if isinstance(x, dict)]
    d["calendario"] = [{"semana": s.get("semana"), "formato": p.get("formato"), "tema": p.get("tema"),
                        "objetivo": p.get("objetivo")}
                       for s in datos.get("calendario") or [] if isinstance(s, dict)
                       for p in s.get("piezas") or [] if isinstance(p, dict)]
    return d
