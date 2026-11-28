// Diagnóstico y configuración.
import { get, put } from '../api.js';
import { h, cambiar, boton, campo, selector, aviso, migas, fallo, bloque } from '../ui.js';

export async function vista(el) {
  migas(['Clientes', '#/'], ['Ajustes']);
  const { diagnostico: d, config: c } = await get('/api/estado');
  const claude = h('div', { class: 'fila mute' }, h('span', { class: 'girando' }), 'Comprobando Claude Code…');
  const codex = h('div', { class: 'fila mute' }, h('span', { class: 'girando' }), 'Comprobando Codex…');
  const espacio = h('input', { type: 'text', value: c.espacio });
  const modelo = selector([['sonnet', 'Sonnet (equilibrado)'], ['opus', 'Opus (más capaz, gasta más)'], ['haiku', 'Haiku (rápido)'], ['fable', 'Fable (máxima capacidad, el que más gasta)']], c.claude.modelo);
  const esfuerzo = selector([['low', 'Bajo'], ['medium', 'Medio'], ['high', 'Alto'], ['xhigh', 'Muy alto'], ['max', 'Máximo']], c.claude.esfuerzo);
  const minutos = h('input', { type: 'number', min: '2', max: '120', value: c.claude.minutos_max });
  const skills = Object.fromEntries(Object.entries(c.motores).map(([k, m]) => [k, h('input', { type: 'text', value: m.skill || '', placeholder: 'Carpeta que contiene SKILL.md' })]));
  const temas = h('div', { class: 'temas', role: 'group', 'aria-label': 'Apariencia' }, [['light', 'Claro'], ['dark', 'Oscuro'], ['system', 'Sistema']]
    .map(([id, nombre]) => h('button', { type: 'button', 'data-tema': id }, h('i', { class: id }), nombre)));
  const herramientas = [['ffmpeg', d.ffmpeg, d.ffmpeg ? `${d.ffmpeg_version} · ${d.ffmpeg}` : 'no encontrado'], ['Node', d.node, d.node || 'no encontrado'], ['Claude Code', d.claude, d.claude || 'no encontrado'],
    ['Detección de personas', d.deteccion, d.deteccion ? 'instalada' : 'no instalada · python herramientas/instalar_deteccion.py'], ['Texto detrás de la persona', d.recorte, d.recorte ? 'instalado' : 'no instalado · python herramientas/instalar_recorte.py']];
  cambiar(el, h('div', { class: 'pagina' }, h('h1', null, 'Ajustes'),
    d.avisos.map((a) => h('div', { class: 'alerta' }, a)),
    h('div', { class: 'bloques' },
      bloque('Apariencia', '«Sistema» sigue la configuración del equipo. Se aplica al momento.', temas),
      bloque('Claude', 'Los pedidos usan tu sesión de Claude Code y consumen los límites de tu plan.', claude,
        h('div', { class: 'dos' }, campo('Modelo', modelo), campo('Esfuerzo', esfuerzo), campo('Minutos máximos por pedido', minutos)),
        h('p', { class: 'mute peq' }, 'Claude solo puede leer y editar la carpeta temporal de cada trabajo: no tiene terminal ni acceso al resto del equipo.')),
      bloque('Codex (imágenes)', 'Solo se usa cuando pides una imagen con IA. Usa tu cuenta de ChatGPT.', codex,
        h('p', { class: 'mute peq' }, 'Codex recibe la descripción, el estilo de imagen aprobado y, si la eliges, una imagen del cliente como referencia. Trabaja en una carpeta temporal.')),
      bloque('Carpetas', 'Dónde viven los clientes, las copias temporales y las skills.', campo('Espacio de trabajo (clientes nuevos, copias temporales y caché)', espacio),
        campo('Skill editar-reels-descargandolo', skills.descargandolo, d.motores.descargandolo.instalada ? 'Encontrada' : 'No configurada'),
        campo('Skill editar-reels-codex', skills.codex, d.motores.codex.instalada ? 'Encontrada (motor sin verificar)' : 'No configurada')),
      // guarda lo de «Claude» y «Carpetas», por eso va debajo de los dos
      h('div', { class: 'fila derecha guardar' }, boton('Guardar ajustes', async () => {
        await put('/api/config', { espacio: espacio.value, claude: { modelo: modelo.value, esfuerzo: esfuerzo.value, minutos_max: Number(minutos.value) },
          motores: Object.fromEntries(Object.entries(skills).map(([k, v]) => [k, { skill: v.value }])) });
        aviso('Ajustes guardados'); dispatchEvent(new Event('hashchange'));
      }, { class: 'pri' })),
      bloque('Herramientas', 'Lo que necesita la aplicación.', h('div', { class: 'listado' }, herramientas.map(([n, ok, v]) => h('div', { class: 'renglon' },
        h('div', { class: 'principal' }, h('b', null, n), h('div', { class: 'mute peq' }, v)), h('span', { class: 'estado ' + (ok ? 'ok' : 'amar') }, ok ? 'Disponible' : 'Falta'))))))));
  window.tema.pintar();
  get('/api/codex').then((x) => cambiar(codex,
    !x.disponible ? h('span', { class: 'chip mal' }, x.detalle || 'no disponible') : x.faltan.length ? h('span', { class: 'chip mal' }, `esta versión no admite ${x.faltan.join(', ')}`)
      : x.sesion ? h('span', { class: 'chip ok' }, 'sesión iniciada') : h('span', { class: 'chip mal' }, 'sin sesión: ejecuta «codex login»'),
    x.version ? h('span', null, x.version) : null, x.disponible ? h('span', { class: 'chip amar' }, 'conexión sin verificar') : null)).catch(fallo);
  get('/api/claude').then((x) => cambiar(claude,
    x.disponible && x.sesion ? h('span', { class: 'chip ok' }, 'sesión iniciada') : h('span', { class: 'chip mal' }, x.disponible ? 'sin sesión: ejecuta «claude auth login»' : x.detalle || 'no disponible'),
    x.version ? h('span', null, x.version) : null, x.plan ? h('span', { class: 'chip' }, 'plan ' + x.plan) : null)).catch(fallo);
}
