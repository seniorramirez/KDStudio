# Revisor de fotogramas

Una página que corre en tu Mac y sirve para revisar un reel **fotograma a fotograma**. Encima de cada fotograma puedes dibujar qué cambiar y dejar notas precisas para Claude. Funciona con cualquier reel de la skill `editar-reels-codex` y de cualquier cliente.

## Abrirlo
En la Terminal (o pídeselo a Claude: «abre el revisor del reel …»):

```bash
/opt/homebrew/bin/python3.12 ~/Desktop/editor-kev/revisor/revisor.py --reel "<carpeta del reel>"
```

Se abre solo en `http://127.0.0.1:8770`. Solo se ve desde tu equipo y no necesita internet. Para pararlo, pulsa `Ctrl+C`.
Usa el Python de Homebrew: el `python3` del sistema no tiene permiso para leer el Escritorio.

## Qué puedes hacer
- **Ver cada fotograma exacto.** A 60 fps, cada segundo tiene 60 fotogramas. El fotograma se saca del vídeo con ffmpeg, así que es justo el que saldrá publicado.
  Con `←` y `→` avanzas uno a uno, con `Shift` de 10 en 10, y con `Espacio` reproduces.
- **Ver el contexto de cada instante:** qué palabra se dice, qué subtítulo hay (y si está oculto), qué gráficos del montaje se ven, qué escenas propias están activas y qué notas afectan a ese fotograma.
  La opción **guías** dibuja la zona de la cara y la caja de cada gráfico.
- **Línea de tiempo** con miniaturas y pistas de subtítulos, gráficos, escenas y notas. Haz clic para saltar, o `Shift` + arrastrar en la regla para marcar un tramo.
- **Marcar sobre el fotograma:** caja (`B`), flecha (`F`) o punto (`P`). Las marcas salen numeradas y `Cmd+Z` deshace la última.
- **Decidir hasta dónde llega el cambio:** solo este fotograma, un tramo (`I` marca el inicio y `O` el fin) o todo el reel, como regla general.
- **Comparar dos versiones** en el mismo segundo, una al lado de la otra (por ejemplo, la v2 y la v3).
- **Llevar la lista de notas:** ir a cada una, marcarla como hecha o pendiente, y borrarla.

## Dónde quedan las notas (lo que lee Claude)
Todo se guarda en `trabajo/revision/`, dentro de la carpeta del reel. El vídeo y la edición no se tocan.
- `notas.json`: cada nota con su versión, fotograma, segundo, alcance y tramo. Lleva las marcas en fracciones del cuadro (0-1), tu texto y el contexto de ese momento.
- `NOTAS-REVISION.md`: lo mismo, en texto fácil de leer.
- `nota-0001.jpg`…: la captura del fotograma con tus marcas.
- `cache/`: los fotogramas que se van sacando. Se puede borrar sin problema.

## Si el vídeo no se reproduce
Abre `http://127.0.0.1:8770/?depurar`. La página apuntará cada evento del vídeo en `trabajo/revision/registro.log`; pásaselo a Claude.
Para reproducir se usa una copia ligera (720×1280, H.264 4.2) en `cache/`, porque Safari es exigente con los FINAL a 1080p60. Los fotogramas que revisas salen siempre del FINAL original.

Cuando termines, dile a Claude **«aplica las notas del revisor»**. Claude lee `notas.json`, mira las capturas y hace los cambios en la capa que toque (plan, escena, cortes o subtítulos). Después saca la siguiente versión (`FINAL - … vN.mp4`) y comprueba esos mismos fotogramas. Una nota de un solo fotograma o de un tramo cambia solo ese momento; una nota de «todo el reel» se apunta además como regla en la guía de estilo del cliente.
