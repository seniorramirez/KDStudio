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

EFECTO = _obj(
    resumen=TEXTO,
    soporte={"type": "string", "enum": ["existente", "nuevo_codigo", "no_soportado"]},
    como_usarlo=TEXTO,
    preguntas=LISTA,
)
