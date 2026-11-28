# KDStudio · Editor de reels y contenido

Aplicación **local** para producir y dar seguimiento al contenido de redes de varios clientes: editar reels con ayuda de
Claude Code, crear carruseles con la identidad de cada marca, planificar publicaciones, medir resultados y preparar
informes y propuestas.

Todo se gestiona desde el navegador, los archivos se quedan en tu equipo y **la aplicación nunca publica ni envía nada**:
una persona revisa, aprueba y sube cada pieza.

![Editor de carruseles](docs/capturas/carrusel.png)

> Las capturas usan un cliente y unas cifras inventados.

## Qué hace

### Video
- Clientes y videos organizados en carpetas normales; importar una carpeta existente no mueve ni borra nada.
- Revisión **fotograma a fotograma**, con dibujos y notas sobre la imagen.
- Pedidos en lenguaje natural que Claude Code aplica sobre una copia; cada montaje es una **versión nueva**.
- Referencias anotadas que se convierten en **estilos** (skills) por cliente, con muestras para compararlos.
- Editor manual de capas (texto, imagen, zoom, color, sonido, cortes) sin gastar plan.
- Posición respecto a la persona y texto detrás de ella (módulos opcionales).

### Carruseles
- Cuestionario de **perfil** (negocio, tono, público, temas, ritmo, objetivo) y **kit de marca** con aviso de contraste.
- Cuatro plantillas (portada, punto, lista y cierre) en 4:5 y cuadrado, dibujadas por la propia aplicación.
- **Con Claude:** proponer el perfil, dar ideas con fecha y escribir carruseles desde un tema, una idea, un documento o
  un video ya editado.
- Versiones inmutables, aprobación con confirmación de cada afirmación señalada y paquete .zip para subirlo.
- **Estilo desde capturas:** a partir de capturas, reels y colores propone paleta, letras, composición, ganchos, tono y
  estilo de imagen. No cambia nada hasta que se aprueba.
- **Imágenes con IA (opcional, requiere Codex):** para láminas y videos, con revisión antes de usarlas y registro de su
  origen.

### Calendario y seguimiento
- Calendario por cliente y general, con publicaciones atrasadas o por confirmar.
- Estado comercial (prospecto → activo), próximo contacto, tareas, notas e historial.

![Calendario](docs/capturas/calendario.png)

### Crecimiento
- **Resultados** mensuales anotados a mano; lo que falta queda «sin dato», nunca cero.
- **Informe mensual:** la aplicación calcula y compara las cifras; Claude (o tú) las interpreta.
- **Propuesta de crecimiento** de 4 a 12 semanas con carruseles de muestra. Los precios solo los escribe una persona.
- Las cifras que no salen de los datos se señalan y hay que confirmarlas antes de aprobar.
- Vista lista para **guardar como PDF**.

![Informe mensual](docs/capturas/informe.png)

## Cómo es el recorrido

```
Perfil y marca → Estilo (capturas) → Ideas y calendario → Carrusel o reel → Revisar → Aprobar
      → Descargar y publicar a mano → Anotar resultados → Informe y propuesta → Seguimiento
```

## Principios
- **Local:** el servidor solo escucha en `127.0.0.1`, con clave de sesión y comprobación de origen.
- **Claude con permisos mínimos:** trabaja sobre copias en una carpeta temporal, sin terminal, sin red y sin tu
  configuración personal. La aplicación valida su respuesta y es la única que escribe en el cliente.
- **Codex solo genera imágenes:** recibe la descripción, el estilo aprobado y, si la eliges, una imagen del cliente.
- **Nada se aplica solo:** estilos, código de efectos, carruseles, imágenes, informes y propuestas pasan por tu
  aprobación.
- **Contenido responsable:** sin datos, testimonios ni resultados inventados; en salud y estética, nada que parezca un
  paciente real o un «antes y después».
- **Nunca se sobrescribe un video** y lo archivado va a una papelera.

Aunque la aplicación corre en tu equipo, **Claude y Codex sí usan internet** y consumen los límites de tus planes.

## Requisitos

| Programa | Para qué | ¿Obligatorio? |
|---|---|---|
| Python 3.10 o superior | La aplicación (solo biblioteca estándar) | Sí |
| ffmpeg y ffprobe 5.1 o superior | Video e imágenes | Sí |
| Pillow | Dibujar los carruseles y medir colores | Para carruseles y pruebas |
| [Claude Code](https://claude.com/claude-code) con sesión iniciada | Todo lo que dice «con Claude» | Para las funciones con IA |
| Skill de edición y Node | Montar videos | Para editar reels |
| Codex CLI con cuenta de ChatGPT | Imágenes con IA | No |

Sin Claude ni Codex funcionan los carruseles a mano, el calendario, el seguimiento, los resultados y los informes o
propuestas escritos a mano.

Las skills de edición **no están incluidas** en este repositorio: se instalan aparte y se indica su carpeta en
**Ajustes**.

## Arranque

```sh
git clone https://github.com/seniorramirez/KDStudio.git
cd KDStudio
pip install pillow
```

- **Windows:** doble clic en `iniciar.cmd`.
- **Mac:** `sh iniciar.command` (ver `INSTRUCCIONES-MAC.md`).
- **A mano:** `python -m app [--puerto 8770] [--sin-abrir] [--espacio "ruta"]`

Se abre en el navegador con un enlace que lleva una clave. Si ves «Sesión no válida», vuelve a abrirlo con el lanzador.

Opcional:

```sh
python herramientas/instalar_deteccion.py   # colocar cosas respecto a la persona
python herramientas/instalar_recorte.py     # textos detrás de la persona
```

El manual de uso completo está en [`LEEME.md`](LEEME.md).

## Pruebas

```sh
python -m unittest discover -s tests -t .
```

Usan un Claude, un Codex y una skill **simulados**: no gastan ningún plan. Las 150 pruebas pasan en Windows 11
(27 de noviembre de 2026).

## Estructura

```
app/
  servidor/    API HTTP local y seguridad
  dominio/     reglas: clientes, videos, carruseles, calendario, métricas, documentos, estilo
  trabajos/    cola, historial y etapas de cada pedido
  claude/      puente con Claude Code
  codex/       puente con Codex (imágenes)
  motores/     motores de edición de video
  medios/      ffmpeg, dibujo de láminas, capas y detección
  prompts/     instrucciones y formato de respuesta de cada pedido a Claude
web/           interfaz en HTML, CSS y JavaScript, sin dependencias ni compilación
tests/         pruebas con herramientas simuladas
herramientas/  diagnóstico e instaladores opcionales
revisor/       revisor de fotogramas anterior (lee las mismas notas)
```

## Dónde se guardan los datos

| Qué | Dónde |
|---|---|
| Configuración y clave local | `~/.editor-reels/config.json` |
| Copias temporales, historial y caché | espacio de trabajo elegido en **Ajustes** |
| Perfil, marca, estilo, ideas, calendario, métricas, informes, propuestas y seguimiento | `<cliente>/_editor/` |
| Carruseles y sus versiones | `<cliente>/Carruseles/` |
| Notas y versiones de cada video | `<video>/trabajo/` |

Los videos, las fotos y los datos de clientes **no entran en git**.

## Estado del proyecto

| Parte | Estado |
|---|---|
| Aplicación, carruseles a mano, calendario, seguimiento, resultados y documentos | Hecho, probado con datos inventados |
| Perfil, ideas, carruseles, estilo, informes y propuestas **con Claude** | Hecho; probado solo con un Claude simulado |
| Imágenes **con Codex** | Hecho; **sin verificar** con un Codex real |
| Motor de video `editar-reels-codex` (Mac) | **Sin verificar** |
| Publicación automática en redes | Descartada: se publica a mano |

### Pendiente
- Verificar las funciones con IA usando Claude y Codex reales.
- Convertir el calendario en recordatorio: avisos y exportación a los calendarios del móvil (hoy los textos aún
  mencionan Meta Business Suite).
- Más plantillas de carrusel para acercarse mejor a cada estilo.
- Importar métricas desde un archivo.

## Limitaciones conocidas
- El estilo aprendido de capturas cambia colores, letras, tono e imágenes, pero **no copia la maquetación**.
- El aviso de cifras inventadas no detecta números escritos con letras ni una cifra real mal usada: hay que leer cada
  documento entero.
- Los pedidos de montaje se detienen si queda muy poca memoria libre.

## Créditos y licencias
- La skill `editar-reels-codex` es de **Viegas Estudio** y no se redistribuye.
- La skill `editar-reels-descargandolo` se instala aparte.
- La detección de caras opcional usa OpenCV y YuNet (MIT); el recorte opcional, Robust Video Matting (GPL-3.0).
- Este repositorio todavía no declara una licencia propia.
