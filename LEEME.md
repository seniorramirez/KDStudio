# Editor de reels

Panel local para organizar clientes y videos, anotar fotograma a fotograma, convertir referencias en skills y pedir
cambios que Claude Code aplica solo.

## Abrirlo
- **Windows:** doble clic en `iniciar.cmd`.
- **Mac:** `sh iniciar.command` (la primera vez; luego `chmod +x iniciar.command` para abrirlo con doble clic).
- A mano: `python -m app [--puerto 8770] [--sin-abrir] [--espacio "D:\Editor Reels"]`

Se abre en el navegador con un enlace que lleva una clave. Si ves «Sesión no válida», vuelve a abrirlo con el lanzador.

Necesita Python 3.10+, ffmpeg 5.1+, Claude Code con sesión iniciada y la skill de edición (y sus dependencias).
Para las imágenes con IA, además Codex CLI con sesión iniciada (opcional).

## Uso
1. **Clientes → Importar carpeta** (las que ya usas) o **Nuevo cliente**. Importar no mueve ni borra nada.
2. **Referencias:** súbelas; en los videos, marca el tramo de cada efecto, «Tomar» o «No tomar», y explícalo.
   Luego **Analizar con Claude** y revisa la skill antes de aprobarla.
3. **Videos → Revisar:** pausa, dibuja y escribe notas.
4. **Pedir cambios:** texto y notas → «Aplicar con Claude». Sale una versión nueva; la anterior no se toca.
5. **Montaje:** música, cortes, subtítulos y miniatura. En reels antiguos estas opciones se deducen: **revísalas antes del
   primer montaje** (sobre todo la música).
6. **Historial:** deshacer un cambio o descartar versiones.

## Carruseles con Claude
Estos pedidos **gastan tu plan**. Claude solo lee copias y escribe textos; la aplicación revisa, dibuja y guarda.
- **Cliente → Perfil → Proponer respuestas con Claude:** mira sus referencias, guía y videos. Propone respuestas con su
  confianza y de dónde las sacó; pulsa **Usar** en las que sirvan y **Guardar**.
- **Cliente → Carruseles → Proponer ideas:** ideas con fecha según el ritmo del perfil. Crea el carrusel de una idea o
  descártala.
- **Crear con Claude:** desde un tema o texto, una idea, un video (usa lo que se dice y algunos fotogramas) o un
  documento o imagen de referencia. Si no cumple las reglas, se le pide una corrección; lo que quede pendiente se marca.
- Dentro de un carrusel, pestaña **Claude**: pide cambios y, si no convencen, **Deshacer el último cambio de Claude**.
- Las **afirmaciones por verificar** (cifras, plazos, efectos) se señalan y hay que confirmarlas una a una para aprobar.

Claude nunca genera imágenes, aprueba ni publica.

## Estilo desde capturas
**Cliente → Carruseles → Estilo.** Enseña al cliente un estilo a partir de lo que te gusta.
1. Sube **capturas** de páginas en tendencia (propias o ajenas) y **reels**. Escribe los **colores del cliente** si los
   tiene.
2. **Analizar con Claude** (usa tu plan). La aplicación mide los colores y Claude describe composición, ganchos, tono y
   cómo deben verse las imágenes. De lo ajeno se toma el estilo, no sus textos, fotos ni logos.
3. Corrige el borrador y **Aprobar estilo**. Si dejas marcada la casilla, los colores y letras pasan al kit de marca.
   Desde entonces se usa al proponer ideas, crear carruseles y generar imágenes. Puedes volver a una versión anterior.

## Imágenes con IA (Codex)
Las genera **Codex** (OpenAI) con tu cuenta de ChatGPT; consume su límite de uso y necesita internet.
- **Preparación (una vez):** instala Codex CLI y ejecuta `codex login`. En **Ajustes → Codex** se ve si está listo.
- **En un carrusel:** en una lámina de portada o punto, **Crear imagen con IA**.
- **En un video:** pestaña **Pedir cambios → Imagen con IA**. Luego pide a Claude que la ponga o añádela en «Editar
  capas».
- La imagen **se revisa antes de usarse**: **Usar esta imagen**, **Descartar** o corregir la descripción y generar otra.
  Se hace una cada vez. Queda anotada en `ORIGEN.md`, junto a la imagen.
- A cada pedido se le añade: sin texto ni logos, sin personas reales y nada que parezca un paciente, un resultado o un
  «antes y después».
- **Sin verificar con un Codex real:** hasta probarlo en este equipo puede necesitar ajustes.

## Carruseles a mano
**Cliente → Carruseles → Nuevo carrusel** (vertical 4:5 o cuadrado). No usa Claude ni gasta tu plan.
1. Edita cada lámina: **portada**, **punto**, **lista** o **cierre**. Escribe `*así*` para destacar con el color de acento.
   El borrador se guarda solo y la vista se actualiza; los puntos rojos marcan lo que falta corregir.
2. En **Publicación**, la descripción y las etiquetas.
3. **Generar versión** crea las imágenes JPEG. Cada versión se conserva sin cambios en
   `<cliente>/Carruseles/<fecha · título>/v001/`.
4. En **Versiones**, **Aprobar** (confirmando que revisaste los datos). Si sigues editando, la aprobada no cambia: genera
   otra. Pulsa una imagen para descargarla.

La aplicación no deja generar con palabras prohibidas en el perfil, emojis en las láminas, textos que no caben o más de
10 láminas.

## Calendario y publicación
**La aplicación no publica ni se conecta con Instagram.** Programas tú en Meta Business Suite y aquí queda registrado.
1. En un carrusel aprobado (**Versiones**) o en **Cliente → Calendario**: **Añadir al calendario**. Propone la fecha
   según la idea o el ritmo del perfil.
2. **Descargar paquete:** un .zip con las imágenes numeradas, la descripción y los textos alternativos de lo aprobado.
3. Tras programarlo en Meta, **Marcar programada**; cuando salga, **Marcar publicada** y pega el enlace.

Pasada la hora, aparece como **atrasada** (no llegaste a programarla) o **por confirmar** (falta marcarla como
publicada). Si apruebas otra versión, el calendario avisa. El icono de calendario de arriba reúne todos los clientes.

## Seguimiento de clientes
**Cliente → Crecimiento → Seguimiento:** estado (prospecto, propuesta enviada, aceptada, activo, pausado, perdido), próximo contacto,
persona de contacto, tareas, notas e historial. La lista de clientes muestra lo que toca atender y se puede filtrar por
estado. Un prospecto se crea como un cliente normal. Estos datos se quedan en la carpeta del cliente, en tu equipo.

## Resultados, informes y propuestas
Todo en **Cliente → Crecimiento**. La aplicación **no envía nada**: guardas el PDF y lo envías tú.
1. **Resultados:** elige el mes y copia las cifras desde Instagram o Meta Business Suite. Salen las publicaciones del
   calendario marcadas como publicadas; añade a mano los reels u otras. Deja vacío lo que no sepas: queda «sin dato», no
   cero, y las sumas incompletas no se comparan con el mes anterior.
2. **Informes:** uno por mes. La aplicación hace las cuentas; **Redactar con Claude** (usa tu plan) o **Escribir a mano**
   la lectura, lo que funcionó y las recomendaciones. Las recomendaciones del último informe aprobado se tienen en cuenta
   al **Proponer ideas**.
3. **Propuestas:** con Claude (de 4 a 12 semanas) o en blanco. **Los precios, las condiciones y la firma los escribes
   tú.** Puedes añadir hasta 2 carruseles de muestra que ya tengan imágenes. Sin resultados anotados, los puntos de
   partida quedan «Sin datos».
4. **Aprobar** guarda una versión que ya no cambia (con sus cifras). Toda cifra de los apartados redactados que no salga
   del perfil, los resultados o tus indicaciones se señala y hay que confirmarla una a una. Esta comprobación no
   detecta cifras escritas con palabras ni sabe si una cifra existente se usó mal: **léelo entero**.
5. **Ver y guardar como PDF** → en la ventana de impresión, «Guardar como PDF». Después, **Marcar como enviada** lo
   apunta en el seguimiento (una propuesta pasa al cliente a «Propuesta enviada»).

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
| Ficha, perfil, kit de marca, ideas, calendario, seguimiento, referencias y skill | `<cliente>/_editor/` |
| Resultados, informes y propuestas | `<cliente>/_editor/metricas/`, `informes/` y `propuestas/` |
| Carruseles y sus versiones | `<cliente>/Carruseles/` |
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
