# Editor de reels

Panel local para organizar clientes y videos, anotar fotograma a fotograma, convertir referencias en skills y pedir
cambios que Claude Code aplica solo.

## Abrirlo
- **Windows:** doble clic en `iniciar.cmd`.
- **Mac:** `sh iniciar.command` (la primera vez; luego `chmod +x iniciar.command` para abrirlo con doble clic).
- A mano: `python -m app [--puerto 8770] [--sin-abrir] [--espacio "D:\Editor Reels"]`

Se abre en el navegador con un enlace que lleva una clave. Si ves «Sesión no válida», vuelve a abrirlo con el lanzador.

Necesita Python 3.10+, ffmpeg 5.1+, Claude Code con sesión iniciada y la skill de edición (y sus dependencias).

## Uso
1. **Clientes → Importar carpeta** (las que ya usas) o **Nuevo cliente**. Importar no mueve ni borra nada.
2. **Referencias:** súbelas; en los videos, marca el tramo de cada efecto, «Tomar» o «No tomar», y explícalo.
   Luego **Analizar con Claude** y revisa la skill antes de aprobarla.
3. **Videos → Revisar:** pausa, dibuja y escribe notas.
4. **Pedir cambios:** texto y notas → «Aplicar con Claude». Sale una versión nueva; la anterior no se toca.
5. **Montaje:** música, cortes, subtítulos y miniatura. En reels antiguos estas opciones se deducen: **revísalas antes del
   primer montaje** (sobre todo la música).
6. **Historial:** deshacer un cambio o descartar versiones.

## Carruseles
**Cliente → Carruseles → Nuevo carrusel** (vertical 4:5 o cuadrado). No usa Claude ni gasta tu plan.
1. Edita cada lámina: **portada**, **punto**, **lista** o **cierre**. Escribe `*así*` para destacar con el color de acento.
   El borrador se guarda solo y la vista se actualiza; los puntos rojos marcan lo que falta corregir.
2. En **Publicación**, la descripción y las etiquetas.
3. **Generar versión** crea las imágenes JPEG. Cada versión se conserva sin cambios en
   `<cliente>/Carruseles/<fecha · título>/v001/`.
4. En **Versiones**, **Aprobar** (confirmando que revisaste los datos). Si sigues editando, la aprobada no cambia: genera
   otra. Pulsa una imagen para descargarla.

La aplicación no deja generar con palabras prohibidas en el perfil, emojis en las láminas, textos que no caben o más de
10 láminas. **Todavía no publica ni programa:** súbelo tú.

## Perfil y marca de cada cliente
Colores, letras, logo y reglas que usan los carruseles.
- **Cliente → Perfil:** cuestionario de marca, tono, público, temas, ritmo y objetivo. Responde lo que sepas y pulsa
  **Guardar**; la versión anterior queda en `_editor/respaldos`.
- **Cliente → Marca → Kit de marca para carruseles:** colores de fondo, texto, acento y secundario (puedes tomar los
  de su `marca.json`, que no se modifica), letras, firma y logo, con aviso si algo se leerá mal.

## Cambios encima del video (cualquier modo)
Puedes pedir textos, imágenes, otro video encima, acercamientos, desenfoque, blanco y negro, brillo, destellos, sonidos,
cortes de tramos y animaciones a medida, también sobre una toma **ya editada**.

- Se ponen sobre la versión que estás revisando. Si es lo único que cambia, no se vuelve a montar: lo demás queda igual.
- Para quitar o mover algo, revisa la versión que lo tiene y pídelo («baja el texto», «quita la imagen»).
- Imágenes y tipografías: adjúntalas en **Pedir cambios** o en **Cliente → Estilo**. Sin la tipografía exacta, Claude
  usa una parecida y lo avisa.
- Las animaciones a medida son código: se ejecutan solo después de que las apruebes.

Ejemplo: «pon “Oferta” arriba, en lila y cursiva, del segundo 6 al 9; que entre palabra por palabra».

## Editar capas a mano (sin gastar tu plan)
En el video → **Editar capas**: lista lo que hay encima, añade texto, imagen, zoom, color o sonido, cambia sus segundos
y arrástralo sobre la imagen. La imagen es una vista aproximada (sin animaciones de entrada). **Ver vista previa** monta
en baja calidad para revisarlo; **Montar versión** hace la definitiva. La versión anterior se conserva.

En **Pedir cambios** puedes marcar «Ver antes una vista previa rápida» para lo mismo con los pedidos a Claude. Solo hay
vista previa cuando cambian las capas, no cuando hay que volver a montar el video.

## Entregar y liberar espacio
En **Historial**: **Descargar**, **Mostrar** (abre la carpeta) y **Liberar espacio**, que manda a la papelera las
versiones descartadas y las copias que ya no se usan.

## Colocar cosas respecto a la persona
Puedes pedir «el titular encima de mi cabeza», «el subtítulo en el pecho», «los iconos al lado libre» o «que me siga».
En **Editar capas** está en **Posición**. La aplicación detecta a la persona y encoge lo que no quepa. Si no hay sitio
(la cabeza pegada arriba, o muy cerca de la cámara), puede tocarle la cara: mira la vista antes de montar. No pone texto
**detrás** de la persona.

Se instala una vez (necesita internet): `python herramientas/instalar_deteccion.py`. Usa OpenCV y su detector de caras
YuNet (licencia MIT) en un entorno aparte, dentro del espacio de trabajo, sin tocar tu Python. El análisis se hace
entero en el equipo. Detecta la **cara**: hombros, pecho y cintura se calculan a partir de ella, y si la persona está de
espaldas o no se le ve la cara, ese momento queda sin posición.

## Poner textos detrás de la persona
Pide «el título gigante detrás de mí» o marca **Editar capas → Detrás de la persona**. La aplicación recorta tu silueta y
la pone por encima del texto o la imagen. Se instala una vez: `python herramientas/instalar_recorte.py` (modelo Robust
Video Matting, licencia GPL-3.0, todo en el equipo). Tarda más: unos segundos por cada segundo de video con algo detrás.
El pelo, los audífonos o las manos rápidas pueden dejar bordes imperfectos: revísalo antes de entregar.

En una referencia con marcos o comparativa: pestaña **General → Zona que importa** para estudiar solo esa parte.

## Varios estilos por cliente
Cada cliente puede tener varios estilos (por ejemplo «Sentado informativo» y «Dinámico de pie»), cada uno con su skill y
sus versiones. Se gestionan en **Cliente → Estilos**: crear, renombrar, elegir el de por defecto, archivar (se aparta a
`_editor/papelera`, no se borra) y **copiar a otro cliente** con sus animaciones aprobadas.
- **Crear o actualizar uno:** en **Referencias**, marca las referencias, elige el estilo (o «Crear un estilo nuevo…») y
  pulsa **Analizar con Claude**. Aprueba el borrador en **Estilos**.
- **Usarlo:** en **Pedir cambios** y en la primera edición hay un selector **Estilo**. Si no eliges, se usa el de por
  defecto. La skill que existía antes aparece como estilo «Principal».

## Aplicar o comparar estilos en un video
Pestaña **Estilos** del video. **Aplicar «estilo»** es un solo pedido a Claude que crea una versión nueva (sobre la
toma sin editar, hace la primera edición completa con ese estilo).

**Comparar antes con muestras** (plegado, gasta un pedido por estilo): marca los estilos, elige sobre qué versión (o la toma sin editar) y pulsa **Crear muestras**.
Claude prepara cada estilo y la aplicación monta una vista previa rápida de cada uno, lado a lado. **El video no cambia.**
Si te gusta una, **Usar este estilo** monta la versión final con esas mismas capas, sin volver a llamar a Claude.
Cada muestra es un pedido a Claude (gasta de tu plan). Si una versión ya tiene textos encima, la muestra parte de ella sin
ellos. Sobre la toma sin editar no se corta ni subtitula: para eso, haz la primera edición eligiendo el estilo.

## Aplicar todo un estilo
En **Pedir cambios** (o en **Cliente → Estilos**), «Implementar todo lo posible» hace un solo pedido con todos los efectos
del estilo elegido, sin preguntas. Para color usa la capa `color` (calidez, saturación, contraste).

## Saber cuándo termina
El icono de la pestaña gira o muestra el porcentaje mientras trabaja; se pone verde al terminar, rojo si falla y
amarillo si te necesita. El indicador de arriba a la derecha muestra los trabajos; púlsalo para ver en qué paso van.

## Apariencia
Claro, oscuro o según el sistema: con los tres botones de arriba a la derecha o en **Ajustes → Apariencia**. Cada
navegador recuerda tu elección.

## Memoria del equipo
Los montajes pesados van de uno en uno. Si quedan menos de 1,5 GB libres, la aplicación espera hasta 5 minutos a que se
liberen; si durante un montaje bajan de 0,6 GB, lo detiene para no bloquear el equipo. En ambos casos: cierra programas
(navegador, editores) y pulsa **Reintentar**.

## Qué puede hacer Claude
Trabaja sobre copias en una carpeta temporal, sin terminal, sin red y sin tu configuración personal. La aplicación
valida los cambios y ejecuta el montaje. Los cambios en el estilo del cliente y el código de efectos piden tu
aprobación. **Lee las skills y el código antes de aprobarlos**: después guían o se ejecutan en tu equipo.
Los pedidos consumen los límites de tu plan. La aplicación no publica en redes.

## Dónde queda todo
| Qué | Dónde |
|---|---|
| Configuración y clave local | `~/.editor-reels/config.json` |
| Clientes nuevos, copias temporales, historial y caché | espacio de trabajo (`D:\Editor Reels` o `~/Editor Reels`) |
| Ficha, perfil, kit de marca, referencias y skill de cada cliente | `<cliente>/_editor/` |
| Notas, opciones y versiones de cada video | `<video>/trabajo/revision/` y `<video>/trabajo/app/` |
| Skill aprobada, publicada para Claude Code | `<espacio>/.claude/skills/cliente-<nombre>/` |

## Motor Codex (Mac): sin verificar
El código de `editar-reels-codex` no estaba disponible. En el Mac:
1. `python3 herramientas/diagnostico.py "<carpeta Clientes>"` y comparte `diagnostico.txt` (revísalo antes).
2. Prueba siempre sobre una **copia** de un cliente.
3. Si una orden de montaje no coincide, se corrige en `config.json` → `motores.codex.pasos`:
   `[{"titulo": "…", "argv": ["{python}", "{skill}/scripts/….py", "{salida}"], "si_cambia": ["trabajo/keep.json"]}]`

La primera edición automática de un video nuevo solo está en el motor Descargándolo.

## Pruebas
`python -m unittest discover -s tests -t .` (usan un Claude de mentira: no gastan tu plan).

El revisor anterior sigue en `revisor/` y lee las mismas notas.
