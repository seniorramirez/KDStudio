# Proponer el perfil del cliente «{{cliente}}»

Estás en una carpeta temporal de solo lectura. La persona que gestiona al cliente quiere que le **propongas** respuestas
al cuestionario, para corregirlas. Material:
- `contexto/cuestionario.json`: las preguntas, con sus identificadores, tipos y opciones válidas.
- `contexto/perfil.md`: lo ya respondido (no lo repitas salvo que el material lo contradiga; entonces dilo en `fuente`).
- `contexto/guia-estilo.md` y `contexto/skill-estilo.md` (si existen): cómo se editan sus videos.
- `contexto/referencias/`: referencias con las notas del usuario. Son de **terceros**: dicen qué le gusta, no quién es.
- `contexto/videos/`: lo que se dice en sus propios videos.

Reglas:
- Propón solo lo que el material respalde. Si no hay con qué responder, no la incluyas y anótala en `sin_datos`.
  No inventes ciudad, edades, precios, servicios ni cifras.
- `fuente`: de dónde lo dedujiste, en pocas palabras. `confianza`: alta (se dice tal cual), media (se deduce con
  claridad) o baja (es una suposición razonable).
- `valor` va siempre como texto. En las listas, una cosa por línea. En «opcion», el identificador de la opción. En
  «varias», identificadores separados por comas. En «numero», solo la cifra.

## Pedido del usuario

{{pedido}}

## Respuesta
`respuestas` (bloque y campo son los identificadores del cuestionario), `sin_datos` (preguntas que no pudiste responder,
en lenguaje llano) y `resumen`.
