"""Pedidos que se envían a Claude y el formato en que debe responder."""
import os

AQUI = os.path.dirname(os.path.abspath(__file__))


def pedido(nombre, **valores):
    with open(os.path.join(AQUI, nombre + ".md"), encoding="utf-8") as f:
        texto = f.read()
    # Primero se localizan los huecos de la plantilla: un valor que contenga «{{x}}» no se vuelve a expandir.
    trozos = texto.split("{{")
    out = trozos[0]
    for t in trozos[1:]:
        clave, _, resto = t.partition("}}")
        out += str(valores.get(clave, "")) + resto
    return out


def _obj(**props):
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


TEXTO = {"type": "string"}
LISTA = {"type": "array", "items": TEXTO}

AJUSTE = _obj(
    resumen=TEXTO,
    notas={"type": "array", "items": _obj(id={"type": "integer"}, estado={"type": "string", "enum": ["aplicada", "no_posible", "pregunta"]},
                                          detalle=TEXTO)},
    preguntas=LISTA,
    reglas_propuestas=LISTA,
)

ANALISIS = _obj(
    resumen=TEXTO,
    skill_md=TEXTO,
    referencias={"type": "array", "items": _obj(id=TEXTO, por_que=TEXTO, se_toma=LISTA, no_se_toma=LISTA)},
    efectos={"type": "array", "items": _obj(
        nombre=TEXTO, descripcion=TEXTO, duracion_s={"type": "number"}, parametros=TEXTO,
        soporte={"type": "string", "enum": ["existente", "nuevo_codigo", "no_soportado"]}, referencias=LISTA)},
    cambios_estilo=LISTA,
)

def _lista(**props):
    return {"type": "array", "items": _obj(**props)}


def _una_de(*valores):
    return {"type": "string", "enum": list(valores)}


PERFIL = _obj(
    resumen=TEXTO,
    respuestas=_lista(bloque=TEXTO, campo=TEXTO, valor=TEXTO, fuente=TEXTO, confianza=_una_de("alta", "media", "baja")),
    sin_datos=LISTA,
)

IDEAS = _obj(
    resumen=TEXTO,
    ideas=_lista(titulo=TEXTO, pilar=TEXTO, objetivo=_una_de("alcance", "guardados", "mensajes", "ventas"), gancho=TEXTO,
                 enfoque=TEXTO, motivo=TEXTO),
)

CARRUSEL = _obj(
    titulo=TEXTO,
    laminas=_lista(plantilla=_una_de("portada", "punto", "lista", "cierre"), fondo=_una_de("fondo", "secundario", "acento"),
                   numero=TEXTO, titulo=TEXTO, subtitulo=TEXTO, texto=TEXTO, elementos=LISTA, llamada=TEXTO, imagen=TEXTO,
                   alt=TEXTO),
    descripcion=TEXTO,
    etiquetas=LISTA,
    verificar=_lista(lamina={"type": "integer"}, afirmacion=TEXTO, motivo=TEXTO),
    resumen=TEXTO,
    preguntas=LISTA,
)

PROPUESTA = _obj(
    resumen=TEXTO,
    diagnostico=TEXTO,
    objetivos=_lista(objetivo=TEXTO, como_se_mide=TEXTO, punto_de_partida=TEXTO),
    pilares=_lista(nombre=TEXTO, para_que=TEXTO, ejemplos=LISTA),
    calendario=_lista(semana={"type": "integer"},
                      piezas=_lista(formato=_una_de("carrusel", "reel", "historia"), tema=TEXTO,
                                    objetivo=_una_de("alcance", "guardados", "mensajes", "ventas"))),
    alcance=LISTA,
    seguimiento=TEXTO,
    siguientes_pasos=TEXTO,
    preguntas=LISTA,
)

INFORME = _obj(
    resumen=TEXTO,
    lectura=TEXTO,
    funciono=LISTA,
    mejorar=LISTA,
    recomendaciones=LISTA,
    proximo_mes=TEXTO,
    preguntas=LISTA,
)

ESTILO = _obj(
    resumen=TEXTO,
    colores=_obj(fondo=TEXTO, texto=TEXTO, acento=TEXTO, secundario=TEXTO),
    letras=_obj(titulos=TEXTO, cuerpo=TEXTO),
    composicion=LISTA,
    ganchos=LISTA,
    tono=TEXTO,
    estilo_imagen=TEXTO,
    no_copiar=LISTA,
    preguntas=LISTA,
)

EFECTO = _obj(
    resumen=TEXTO,
    soporte={"type": "string", "enum": ["existente", "nuevo_codigo", "no_soportado"]},
    como_usarlo=TEXTO,
    preguntas=LISTA,
)
