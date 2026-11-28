# Convertir las referencias del cliente «{{cliente}}» en su skill de edición

Estás en una carpeta temporal de solo lectura:
- `referencias/<id>/`: cada referencia. `ficha.json` (nombre, tipo y lo que el usuario quiere de ella).
  En los videos: `evidencia/indice.json` (cortes y fotogramas con su segundo), `evidencia/hoja-*.jpg` (hojas de contacto),
  `evidencia/fotogramas/`, `evidencia/transcripcion.txt` si hay, y `anotaciones.json`: las explicaciones del usuario,
  fotograma a fotograma, sobre qué efectos TOMAR y cuáles NO. Para cada anotación, `capturas/<id>.jpg` tiene lo que
  dibujó y `secuencias/<id>/` los fotogramas consecutivos del tramo (el nombre lleva el segundo): compáralos para
  deducir el movimiento.
- `actual/skill-cliente.md`: la skill vigente (si existe). `estilo/`: guía y marca actuales.
- `motor/guia-motor.md` y `motor/guia-capas.md`: lo que el montaje puede hacer hoy (capas: posiciones respecto a la
  persona, elementos detrás de ella, degradados y dibujos a medida).

Prioridad: las anotaciones del usuario mandan sobre tu propia lectura de las imágenes. No atribuyas a una referencia
algo que no se vea en su material. Claude no oye ni ve video: si el movimiento o el sonido no se pueden deducir de los
fotogramas, dilo.

Posiciones: si hay `persona.md`, úsalo con los fotogramas para describir dónde va cada elemento **respecto a la persona**
con estas palabras: sobre_cabeza, cabeza, pecho, cintura, lado_izquierdo, lado_derecho, lado_libre, o pantalla completa.
Indica también si cada elemento va **delante o detrás** de la persona (se ve en si su cuerpo lo tapa).
La skill debe incluir un apartado «Esqueleto»: bloques en orden (momento del discurso, qué aparece, dónde respecto a la
persona, cómo entra y sale, color y letra, cuánto dura), para poder repetirlo en otro video.

## Pedido del usuario

{{pedido}}

## Respuesta
- `skill_md`: la skill completa en Markdown, SIN cabecera YAML. Debe ser instrucciones accionables para editar los videos
  de este cliente: identidad y tono, ritmo y cortes, subtítulos, gráficos y tomas de apoyo, color, sonido, efectos que se
  usan (con sus segundos y parámetros), lo prohibido y de qué referencia sale cada decisión. Si hay skill vigente,
  actualízala conservando lo que siga siendo válido.
- `referencias`: una ficha por referencia (`id` exacto de la carpeta, `por_que`, `se_toma`, `no_se_toma`).
- `efectos`: cada efecto visual o sonoro que el usuario quiere tomar, con `soporte`: «existente» (el montaje ya lo hace),
  «nuevo_codigo» (hace falta una toma de apoyo o escena nueva) o «no_soportado».
- `cambios_estilo`: reglas concretas que propones añadir a la guía de estilo.
- `resumen`: qué aprendiste y qué quedó sin poder determinar.
