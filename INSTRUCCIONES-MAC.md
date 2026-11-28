# Cómo empezar en tu Mac

## Quién hace qué
| Programa | Cuenta | Para qué |
|---|---|---|
| **Editor de reels** (esta aplicación) | ninguna | Clientes, videos, notas, referencias y versiones |
| **Claude Code** | tu plan de Claude | Entiende lo que pides, edita los archivos y crea las skills |
| **Codex** | tu cuenta de ChatGPT | Genera imágenes |
| Skill `editar-reels-codex` | — | Monta el video (la usa la aplicación) |

Claude y Codex no se conectan solos. El puente es que Claude le pida la imagen a Codex desde la terminal, guarde el
archivo en la carpeta del video y lo use en el montaje.

## Una sola vez
1. Copia la carpeta del proyecto a tu carpeta de usuario (por ejemplo `~/proyect-reels`).
2. Instala Codex si no lo tienes e inicia sesión con ChatGPT:
   ```sh
   curl -fsSL https://chatgpt.com/codex/install.sh | sh
   codex login
   ```
3. Comprueba Claude: `claude auth status` (si no hay sesión: `claude auth login`).
4. Abre Claude en el proyecto:
   ```sh
   cd ~/proyect-reels
   claude
   ```
5. Pégale este mensaje:

> Lee CLAUDE.md y haz la sección «Primera vez en el Mac», paso a paso. Mi carpeta de clientes es: **[pega la ruta]**.
> Trabaja solo sobre una copia de un cliente y pídeme permiso antes de instalar algo.

6. Después, para probar las imágenes:

> Genera con Codex una imagen de prueba para el video **[nombre]**: **[qué quieres ver]**. Sigue la sección
> «Imágenes con Codex» y enséñamela antes de usarla.

7. Opcional, para poner textos «encima de mi cabeza», «en el pecho» o «a un lado»: pide a Claude que instale la
   detección de personas (`python3 herramientas/instalar_deteccion.py`). Todavía no está probada en Mac.

## Cada día
1. Abre la aplicación: `sh ~/proyect-reels/iniciar.command`.
2. **Cliente → Videos → Revisar:** pausa en el fotograma, dibuja y escribe la nota.
3. **Pedir cambios → Aplicar con Claude.** Sale una versión nueva; la anterior se conserva.
4. **Referencias:** sube el video, marca cada efecto con «Tomar» o «No tomar» y explícalo. Luego **Analizar con
   Claude**, lee la skill y apruébala.
5. **Textos, imágenes, zoom o cortes:** pídelos igual, en **Pedir cambios**, aunque el video ya venga editado.
6. **¿Necesitas una imagen nueva?** Pídesela a Claude en la terminal (mensaje del paso 6 de «Una sola vez»). Después, en
   **Pedir cambios**, adjunta el archivo y di cuándo y dónde: «ponla arriba cuando digo "zonas"».

## Cómo pedir bien un cambio
- Di **qué**, **cuándo** y **hasta dónde**: «En el segundo 12, sube el texto; solo ahí».
- Dibuja sobre el fotograma lo que quieres mover o cambiar.
- Para una regla permanente, usa «Todo el video» o di «siempre para este cliente».
- Un pedido con varias notas gasta menos que muchos pedidos sueltos.

## Cuidado con
- Probar primero en una **copia** de un cliente: el montaje en Mac todavía no está verificado.
- Leer las skills y el código antes de aprobarlos.
- Imágenes de salud o estética: nada que parezca un paciente real o un «antes y después».
- Fotos descargadas de internet: anota de dónde salen; sin licencia clara, no las uses.

## Si algo falla
Copia el mensaje de error (o pulsa «Registro técnico») y pégaselo a Claude en la carpeta del proyecto.
