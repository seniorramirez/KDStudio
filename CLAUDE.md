# Editor de reels · instrucciones para Claude

Panel local por cliente y video que pide ajustes a Claude Code. Manual de uso: `LEEME.md`. Guía de la skill Codex:
`LEEME-PROGRAMADOR.md`. Responde en español y explica en lenguaje llano.

Pruebas: `python3 -m unittest discover -s tests -t .` (usan un Claude de mentira, no gastan el plan).

## Reglas
- Antes de instalar algo o de tocar carpetas de clientes, explica qué vas a hacer y pide permiso.
- Hasta que el motor Codex esté verificado, trabaja **solo sobre una copia** de un cliente.
- No borres ni sobrescribas videos: cada montaje es una versión nueva.
- La skill `editar-reels-codex` es de Viegas Estudio y no se redistribuye: llámala donde está instalada; no copies su
  código a este proyecto.
- Videos, fotos y datos de clientes no entran en git.
- Nunca publiques ni programes en redes.

## Primera vez en el Mac (motor Codex, sin verificar)
El motor `app/motores/codex.py` se escribió sin el código de la skill, a partir de `LEEME-PROGRAMADOR.md`. Haz esto en
orden y enseña el resultado de cada paso:

1. Comprueba, sin cambiar nada: Python 3.10+ (`/opt/homebrew/bin/python3.12`), `ffmpeg -version` (5.1+), `node`,
   `claude --version`, `codex --version`, y que existan `~/.claude/skills/editar-reels-codex/` y `~/.reels-codex/`.
2. Ejecuta las pruebas. Si alguna falla en macOS, corrígela antes de seguir.
3. `python3 herramientas/diagnostico.py "<carpeta Clientes>"`.
4. Lee los scripts reales de la skill (`cut.py`, `captions.py`, `montar.py`) y compara sus argumentos y su orden con
   `PASOS` en `app/motores/codex.py`. Comprueba también las rutas que supone: `VIDEOS/{reels,tomas,marca}`,
   `TEXTOS/Reglas-de-estilo.md`, `trabajo/{keep.json,frases.txt,plan.json,words.json,captions.json}`.
5. Corrige las diferencias:
   - Solo órdenes: con la aplicación cerrada, en `~/.editor-reels/config.json` → `motores.codex.pasos`:
     `[{"titulo": "…", "argv": ["{python}", "{skill}/scripts/….py"], "si_cambia": ["trabajo/keep.json"]}]`.
     Huecos disponibles: `{python}`, `{skill}`, `{reel}`, `{salida}`. Se ejecutan dentro de la carpeta del video.
   - Estructura o formatos: cambia `app/motores/codex.py` y añade una prueba en `tests/`.
6. Abre la app (`sh iniciar.command`), importa la copia, monta una versión y compárala con el FINAL anterior.
7. Informa: qué funciona, qué cambiaste y qué queda pendiente. Cuando todo funcione, pon `verificado = True` en el motor.

## Imágenes con Codex (OpenAI)
Claude no genera imágenes; Codex sí. Cuando pidan una imagen para un video y tengas terminal:

1. Acuerda qué debe mostrar, la proporción (vertical 9:16 si no dicen otra cosa) y dónde va en el video.
2. Genera dentro de la carpeta del video (motor Codex: `graficos/recursos/ia/`; motor Descargándolo: `recursos/ia/`):

```sh
mkdir -p "<video>/graficos/recursos/ia"
cd "<video>/graficos/recursos/ia"
codex exec --sandbox workspace-write --skip-git-repo-check '$imagegen <descripción detallada>. Formato vertical 9:16. Guarda el PNG en la carpeta actual como <nombre>.png'
```

   - Usa **comillas simples**: con comillas dobles la terminal borra `$imagegen`.
   - Con imagen de referencia, añade al final `--image "<ruta>"`.
   - Si el archivo no aparece en la carpeta, búscalo en `~/.codex/generated_images/` y cópialo.
   - La primera vez, confirma con `codex exec --help` que las opciones existen en la versión instalada.
3. Abre la imagen, revísala (texto mal escrito, manos, logos inventados) y enséñala antes de usarla.
4. Anótala en `graficos/recursos/ia/ORIGEN.md`: archivo, «generada con Codex», descripción usada y fecha.
5. Ponla en el video: lo más sencillo es pedirlo en la app (capa `imagen`, vale en cualquier motor; ver
   `app/dominio/capas.py`). También como escena HTML (Codex) o `apoyos[]` de tipo `imagen` en `plan.json` (Descargándolo).

Sobre el contenido:
- Hay clientes de salud y estética: **nunca** generes imágenes que parezcan pacientes reales, resultados o un
  «antes y después». Solo ilustraciones o escenas que no puedan confundirse con un caso real.
- No imites a personas reales ni marcas ajenas. Datos y cifras van como texto del montaje, no dentro de la imagen.
- Cada imagen consume el límite de uso de la cuenta de ChatGPT: genera una, corrige y solo entonces haz más.

## Desde la aplicación
Los trabajos que lanza la app no tienen terminal, así que **no pueden llamar a Codex**. Si ahí hace falta una imagen,
responde con una pregunta que incluya la descripción exacta a generar; si el archivo ya está en la carpeta del video,
úsalo.
