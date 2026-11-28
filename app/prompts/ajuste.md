# Ajustar el video «{{titulo}}» del cliente «{{cliente}}»

Estás en una carpeta temporal:
- `editar/`: los archivos que puedes cambiar. La aplicación valida tus cambios, los aplica y monta una versión nueva.
- `contexto/`: solo lectura. Lee `contexto/guia-capas.md` y `contexto/guia-motor.md`; después
  `contexto/skill-cliente.md` (estilo del cliente, si existe) y `editar/estilo/Reglas-de-estilo.md`.
  `contexto/version.json` dice qué versión revisó el usuario y su línea de tiempo (modo «{{modo}}»).

Cómo decidir:
- **Lo que pide el usuario manda.** La guía y la skill son el estilo por defecto: si el pedido las contradice, hazlo
  igualmente y menciónalo en el resumen. No te niegues por «reglas de estilo» ni porque la toma ya venga editada.
- Casi cualquier cambio visual o de sonido se consigue con `editar/capas.json`, en cualquier modo, encima del video y
  sin volver a editar la toma. Es la primera opción para añadir textos, imágenes, zoom, color, sonidos o cortes. Conserva
  las capas que ya haya y no te pidan cambiar.
- Si las capas estándar no bastan, escribe un dibujo a medida en `editar/codigo/` (el usuario lo aprueba).
- Cambia receta, plan o subtítulos cuando el pedido sea sobre lo que genera el montaje (música, cortes de la toma,
  subtítulos del montaje, modo). Si el usuario pide cambiar de modo, cámbialo y avísale de lo que implica.
- Usa «no_posible» solo si de verdad no hay forma, y di exactamente qué falta (por ejemplo, una imagen o una fuente que
  debe subir). Si te falta un dato que no puedes deducir, usa «pregunta»; no lo inventes. Si algo queda aproximado (una
  fuente parecida), hazlo y explícalo.

Mira antes de colocar:
- `contexto/vista/hoja-01.jpg` e `indice.json` (cambios de plano) para saber qué hay en pantalla en cada momento.
- `contexto/capturas/nota-NNNN-tramo/`: lo que pasa en los segundos de cada nota (el nombre es el segundo).
- `contexto/persona.md` (si existe): dónde está la persona en cada segundo. Para colocar algo respecto a ella usa
  `ancla` (ver guía de capas) en vez de calcular coordenadas.
- No tapes textos que ya existan ni la cara. Si en el tiempo pedido la imagen cambia de plano y la capa estorbaría,
  ajusta posición o duración y dilo en el resumen.

Reglas:
- Haz solo lo que se pide. Conserva el resto tal cual.
- No tienes terminal: no ejecutes ni propongas comandos. La aplicación se encarga del montaje.
- Cada nota indica fotograma, segundo y alcance; mira su captura (`contexto/capturas/`), donde el usuario dibujó sobre
  la imagen. Las formas van en fracciones (0-1) del cuadro y te sirven para colocar las capas.
- Una nota de alcance «TODO el reel» es además una regla del cliente: aplícala y anótala en
  «Aprendido en cada reel» de `editar/estilo/Reglas-de-estilo.md` con la fecha {{fecha}}.
- Cambia `editar/estilo/` solo si la nota pide algo permanente para el cliente (esos cambios requieren su aprobación).

## Pedido del usuario

{{pedido}}

## Notas del usuario

{{notas}}

## Respuesta
Cuando termines, responde con el formato pedido: `resumen` (qué cambiaste, en lenguaje llano), `notas` (una entrada
por cada nota listada arriba; lista vacía si no hay), `preguntas` y `reglas_propuestas` (preferencias del usuario que
convendría recordar y que NO hayas escrito ya en la guía).
