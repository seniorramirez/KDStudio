# Muestra del estilo «{{estilo}}» en el video «{{titulo}}» del cliente «{{cliente}}»

Es una **prueba**: el usuario compara varios estilos sobre este mismo video antes de elegir uno. La aplicación monta una
vista previa con tu `editar/capas.json`, sin tocar el video. Si le gusta, montará la versión final con esas mismas capas.

Estás en una carpeta temporal:
- `editar/capas.json` (empieza vacío) y `editar/codigo/` para dibujos a medida. Es lo único que se usa: no cambies
  receta, plan ni estilo, aunque existan.
- `contexto/`: solo lectura. Lee `contexto/skill-cliente.md` (el estilo a probar), `contexto/guia-capas.md`,
  `contexto/version.json`, la transcripción con tiempos (`palabras.json` o similar), `contexto/vista/` y, si existe,
  `contexto/persona.md`.

Tarea: aplica a todo el video el estilo «{{estilo}}» tal como lo describe la skill (textos, posiciones, transiciones,
gráficos, color, sonidos), sincronizado con lo que se dice. Sin preguntas: ante una duda elige lo más parecido y sigue.
Si el estilo usa dibujos a medida que ya existen (están en la guía de capas), reutilízalos; si no, escríbelos en
`editar/codigo/` (el usuario los aprueba antes de verlos). Revisa que los textos no se pisen ni tapen la cara.

El video puede ser la toma sin editar: no se puede cortar ni subtitular desde aquí; trabaja encima tal cual.

En el resumen: qué se ve en la muestra, qué quedó aproximado y qué no se pudo y por qué. Deja «notas» vacío.

## Indicaciones del usuario

{{pedido}}
