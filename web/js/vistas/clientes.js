// Pantalla de inicio: clientes, importar carpetas y crear uno nuevo.
import { get, post, borrar, e } from '../api.js';
import { h, cambiar, boton, dialogo, campo, selector, aviso, migas, icono, fallo } from '../ui.js';
import { dia } from './calendario.js';

const MOTORES = [['descargandolo', 'Descargándolo (Windows y Mac)'], ['codex', 'Codex (Mac · sin verificar)']];

export async function vista(el) {
  migas(['Clientes']);
  const contenido = h('div');
  const resumen = h('p', { class: 'mute' });
  const bNuevo = boton('Nuevo cliente', () => nuevo(), { class: 'pri' });
  bNuevo.prepend(icono('mas'));
  cambiar(el, h('div', { class: 'pagina estrecha' },
    h('div', { class: 'cabeza-pagina' }, h('div', { class: 'esp' }, h('h1', null, 'Clientes'), resumen),
      boton('Importar carpeta', () => importar(pintar), { class: 'plano' }), bNuevo),
    contenido));

  let filtro = '';

  /** Lo que toca atender de un cliente: contacto, tareas y publicaciones. */
  function avisos(c) {
    const s = c.comercial || {}, k = c.calendario || {};
    const marca = (texto, color) => h('span', { class: 'chip ' + color }, texto);
    return [
      s.estado ? marca(s.nombre_estado, s.estado === 'activo' ? 'ok' : s.estado === 'perdido' ? '' : 'azul') : null,
      s.vencido ? marca('contacto vencido', 'mal') : s.hoy ? marca('contactar hoy', 'amar') : s.proximo ? marca(`contacto ${dia(s.proximo.fecha)}`, '') : null,
      s.tareas_vencidas ? marca(`${s.tareas_vencidas} tarea(s) vencidas`, 'mal') : null,
      k.atrasadas ? marca(`${k.atrasadas} publicación(es) atrasadas`, 'mal') : null,
      k.por_confirmar ? marca(`${k.por_confirmar} por confirmar`, 'amar') : null,
      k.por_programar ? marca(`${k.por_programar} por programar`, 'azul') : null,
      k.sin_fecha ? marca(`${k.sin_fecha} aprobado(s) sin fecha`, '') : null,
      c.pendientes ? marca(`${c.pendientes} nota(s) pendientes`, 'amar') : null,
      c.verificado ? null : marca('sin verificar', 'amar'),
    ].filter(Boolean);
  }

  async function pintar() {
    const lista = await get('/api/clientes');
    const suma = (f) => lista.reduce((n, c) => n + (f(c) || 0), 0);
    const urgente = [
      [suma((c) => (c.comercial?.vencido || c.comercial?.hoy ? 1 : 0)), 'contacto(s) por hacer'],
      [suma((c) => c.calendario?.atrasadas), 'publicación(es) atrasadas'],
      [suma((c) => c.calendario?.por_confirmar), 'por confirmar'],
    ].filter(([n]) => n).map(([n, t]) => `${n} ${t}`);
    resumen.textContent = lista.length ? [`${lista.length} cliente(s), ${suma((c) => c.videos)} video(s)`, ...urgente].join(' · ') + '.' : '';
    if (!lista.length) {
      cambiar(contenido, h('div', { class: 'hueco' }, h('p', null, 'Todavía no hay clientes.'),
        h('p', null, 'Importa las carpetas que ya usas (no se mueve ni se borra nada) o crea un cliente nuevo.')));
      return;
    }
    const estados = [...new Map(lista.filter((c) => c.comercial?.estado).map((c) => [c.comercial.estado, c.comercial.nombre_estado]))];
    if (!estados.some(([id]) => id === filtro)) filtro = '';
    const elegir = estados.length ? selector([['', 'Todos los estados'], ...estados], filtro, { 'aria-label': 'Filtrar por estado comercial', onchange: () => { filtro = elegir.value; pintar().catch(fallo); } }) : null;
    cambiar(contenido, h('div', { class: 'col' }, elegir ? h('div', { class: 'fila derecha' }, elegir) : null,
      h('div', { class: 'listado' }, lista.filter((c) => !filtro || c.comercial?.estado === filtro).map((c) => c.disponible
        ? h('a', { class: 'renglon', href: `#/cliente/${e(c.id)}` },
          h('span', { class: 'inicial' }, c.nombre.slice(0, 1).toUpperCase()),
          h('span', { class: 'principal' }, h('b', null, c.nombre), h('span', { class: 'mute peq' }, `${c.videos} video(s) · ${c.motor_nombre} · ${c.skill_activa ? 'skill ' + c.skill_activa : 'sin skill'}`),
            h('span', { class: 'fila avisos-cliente' }, avisos(c))),
          icono('derecha'))
        : h('div', { class: 'renglon' }, h('span', { class: 'inicial' }, '!'),
          h('div', { class: 'principal' }, h('b', null, c.nombre), h('div', { class: 'mal-texto peq' }, 'No encuentro la carpeta: ' + c.ruta)),
          boton('Quitar de la lista', async () => { await borrar(`/api/clientes/${e(c.id)}`); await pintar(); }, { class: 'mini' }))))));
  }

  await pintar();
}

function importar(alTerminar) {
  const ruta = h('input', { type: 'text', placeholder: 'Ej.: D:\\Clientes  ·  /Users/yo/Documents/Reels con Codex/Clientes' });
  const salida = h('div', { class: 'col' });
  const buscar = boton('Buscar', async () => {
    cambiar(salida, h('div', { class: 'fila mute' }, h('span', { class: 'girando' }), 'Buscando…'));
    let r;
    try { r = await post('/api/escanear', { ruta: ruta.value }); } catch (err) { cambiar(salida); throw err; }
    const filas = r.clientes.map((c) => {
      const marca = h('input', { type: 'checkbox', checked: !c.importado });
      const nombre = h('input', { type: 'text', value: c.nombre });
      const motor = selector(MOTORES.filter(([id]) => c.motores.includes(id)), c.motor);
      const mapa = Object.fromEntries(['reels', 'tomas', 'reglas'].map((k) => [k, h('input', { type: 'text', value: c.mapa[k] || '' })]));
      return {
        marca, datos: () => ({ ruta: c.ruta, nombre: nombre.value, motor: motor.value, mapa: Object.fromEntries(Object.entries(mapa).map(([k, v]) => [k, v.value])) }),
        el: h('div', { class: 'item col' },
          h('label', { class: 'opcion' }, marca, h('span', null, h('b', null, c.ruta), ` — ${c.videos} video(s), ${c.tomas} toma(s) `, c.importado ? h('span', { class: 'chip ok' }, 'ya importado') : null)),
          h('div', { class: 'dos' }, campo('Nombre del cliente', nombre), campo('Motor', motor)),
          h('details', null, h('summary', { class: 'peq mute' }, 'Carpetas detectadas (corrige si hace falta)'),
            h('div', { class: 'dos' }, campo('Videos', mapa.reels), campo('Tomas', mapa.tomas), campo('Guía de estilo', mapa.reglas))),
          c.avisos.map((a) => h('div', { class: 'peq amar-texto' }, '⚠ ' + a))),
      };
    });
    cambiar(salida, r.avisos.map((a) => h('div', { class: 'alerta' }, a)), filas.map((f) => f.el),
      filas.length ? h('div', { class: 'fila' }, boton('Importar seleccionados', async () => {
        const elegidos = filas.filter((f) => f.marca.checked).map((f) => f.datos());
        if (!elegidos.length) return aviso('Marca al menos uno', 'amar');
        const x = await post('/api/importar', { clientes: elegidos });
        aviso(`${x.ids.length} cliente(s) importados`); cerrar(); await alTerminar();
      }, { class: 'pri' })) : null);
  }, { class: 'pri' });
  ruta.onkeydown = (ev) => { if (ev.key === 'Enter') buscar.click(); };
  const cerrar = dialogo('Importar carpetas de clientes', h('div', { class: 'col' },
    h('p', { class: 'mute' }, 'Escribe la carpeta que contiene a tus clientes (o la de un solo cliente). Primero solo se lee; al importar se añade una carpeta «_editor» y un identificador por video. Nada se mueve ni se borra.'),
    h('div', { class: 'fila' }, h('div', { class: 'esp col' }, ruta), buscar), salida));
  ruta.focus();
}

function nuevo() {
  const nombre = h('input', { type: 'text', placeholder: 'Nombre del cliente' });
  const motor = selector(MOTORES, 'descargandolo');
  const estado = selector([['', 'Sin estado'], ['prospecto', 'Prospecto (todavía no es cliente)'], ['activo', 'Activo']], '');
  const cerrar = dialogo('Nuevo cliente', h('div', { class: 'col' }, campo('Nombre', nombre), campo('Motor de edición', motor), campo('Estado comercial', estado),
    h('p', { class: 'mute peq' }, 'Se crean sus carpetas dentro del espacio de trabajo (ver Ajustes). Después podrás subir sus referencias.'),
    h('div', { class: 'fila' }, boton('Crear', async () => {
      const r = await post('/api/clientes', { nombre: nombre.value, motor: motor.value, estado: estado.value });
      cerrar(); location.hash = `#/cliente/${r.id}/${estado.value === 'prospecto' ? 'crecimiento' : 'referencias'}`;
    }, { class: 'pri' }))));
  nombre.focus();
}
