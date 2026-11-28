// Calendario de publicaciones. La aplicación no publica: registra lo que tú programas y publicas.
import { get, post, patch, e } from '../api.js';
import { h, cambiar, boton, dialogo, campo, selector, aviso, migas, fallo, icono } from '../ui.js';

export const SITUACION = {
  por_programar: ['por programar', 'azul'], atrasada: ['atrasada', 'mal'], programada: ['programada', 'ok'], por_confirmar: ['por confirmar', 'amar'],
  publicada: ['publicada', ''], cancelada: ['cancelada', ''],
};
const ESTADOS = [['por_programar', 'Por programar'], ['programada', 'Programada'], ['publicada', 'Publicada'], ['cancelada', 'Cancelada']];
const chip = (situacion) => h('span', { class: 'chip ' + (SITUACION[situacion]?.[1] || '') }, SITUACION[situacion]?.[0] || situacion);
const aFecha = (iso) => new Date(`${iso}T12:00`);
const iso = (d) => d.toLocaleDateString('sv');
export const dia = (f) => aFecha(f).toLocaleDateString('es', { weekday: 'short', day: 'numeric', month: 'short' });

/** Descarga el .zip de lo aprobado; si no se puede, dice por qué (en vez de bajar un archivo con el error). */
export async function descargarPaquete(cid, kid) {
  const r = await fetch(`/api/clientes/${e(cid)}/carruseles/${e(kid)}/paquete`);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `Error ${r.status}`);
  const nombre = /filename="([^"]+)"/.exec(r.headers.get('Content-Disposition') || '')?.[1] || 'carrusel.zip';
  const enlace = h('a', { href: URL.createObjectURL(await r.blob()), download: nombre });
  enlace.click();
  setTimeout(() => URL.revokeObjectURL(enlace.href), 30000);
}

export async function anadirAlCalendario(cid, carrusel, alTerminar = () => {}) {
  const s = await get(`/api/clientes/${e(cid)}/calendario/sugerencia?carrusel=${e(carrusel.id)}`);
  const fecha = h('input', { type: 'date', value: s.fecha });
  const hora = h('input', { type: 'time', value: s.hora || '' });
  const nota = h('textarea', { rows: 2, placeholder: 'Nota opcional' });
  const cerrar = dialogo(`Añadir «${carrusel.titulo}» al calendario`, h('div', { class: 'col' },
    h('p', { class: 'mute peq' }, 'La aplicación no publica. Prográmalo en Meta Business Suite y márcalo aquí como programado.'),
    h('div', { class: 'dos' }, campo('Fecha', fecha, 'Propuesta según su ritmo'), campo('Hora', hora)), campo('Nota', nota),
    h('div', { class: 'fila' }, boton('Añadir', async () => {
      await post(`/api/clientes/${e(cid)}/calendario`, { carrusel: carrusel.id, fecha: fecha.value, hora: hora.value, nota: nota.value });
      cerrar(); aviso('En el calendario'); await alTerminar();
    }, { class: 'pri' }))));
}

async function abrirPublicacion(x, alCambiar, estadoInicial) {
  const base = `/api/clientes/${e(x.cliente)}`;
  const guardarCambios = async (cuerpo, mensaje = 'Guardado') => { await patch(`${base}/calendario/${e(x.id)}`, cuerpo); cerrar(); aviso(mensaje); await alCambiar(); };
  const fecha = h('input', { type: 'date', value: x.fecha });
  const hora = h('input', { type: 'time', value: x.hora || '' });
  const estado = selector(ESTADOS, estadoInicial || x.estado);
  const enlace = h('input', { type: 'text', value: x.enlace, placeholder: 'https://www.instagram.com/p/…' });
  const nota = h('textarea', { rows: 2, value: x.nota || '' });
  const descripcion = h('div', { class: 'col' });
  const cerrar = dialogo(x.titulo, h('div', { class: 'col' },
    h('div', { class: 'fila' }, chip(x.situacion), h('span', { class: 'mute peq' }, `${x.cliente_nombre} · versión ${x.version}`)),
    x.aviso ? h('div', { class: 'alerta' }, x.aviso, x.version_aprobada && x.estado !== 'publicada' ? h('div', { class: 'fila' },
      boton(`Usar la versión ${x.version_aprobada}`, () => guardarCambios({ usar_aprobada: true }, 'Versión actualizada'), { class: 'mini' }),
      x.estado === 'programada' ? h('span', { class: 'peq' }, 'Cámbiala también en Meta Business Suite.') : null) : null) : null,
    h('div', { class: 'dos' }, campo('Fecha', fecha), campo('Hora', hora), campo('Estado', estado)),
    x.estado === 'programada' ? h('p', { class: 'mute peq' }, 'Si cambias la fecha o la cancelas, hazlo también en Meta Business Suite: la aplicación no se conecta con Instagram.') : null,
    campo('Enlace de la publicación', enlace, 'Pégalo cuando esté publicada'), campo('Nota', nota),
    h('div', { class: 'fila' }, boton('Guardar', () => guardarCambios({ fecha: fecha.value, hora: hora.value, estado: estado.value, enlace: enlace.value, nota: nota.value }), { class: 'pri' }),
      x.existe ? boton('Descargar paquete', () => descargarPaquete(x.cliente, x.carrusel)) : null,
      x.existe ? h('a', { class: 'boton plano', href: `#/carrusel/${x.cliente}/${x.carrusel}` }, 'Abrir carrusel') : null,
      x.enlace ? h('a', { class: 'boton plano', href: x.enlace, target: '_blank', rel: 'noopener noreferrer' }, 'Ver en Instagram') : null),
    descripcion,
    h('details', null, h('summary', null, 'Historial'), h('ul', { class: 'peq mute sangrada' }, (x.historial || []).slice().reverse().map((a) => h('li', null, `${a.fecha.slice(0, 16)} · ${a.texto}`))))));
  if (estadoInicial === 'publicada') enlace.focus();
  if (x.existe) {
    const { carrusel } = await get(`${base}/carruseles/${e(x.carrusel)}`);
    const texto = carrusel.versiones.find((v) => v.n === x.version)?.publicacion;
    if (texto) cambiar(descripcion, h('pre', null, texto), h('div', { class: 'fila' }, boton('Copiar descripción', async () => { await navigator.clipboard.writeText(texto); aviso('Descripción copiada'); }, { class: 'mini' })));
  }
}

/** El calendario de un cliente («cid») o de todos (sin «cid»). */
export function panelCalendario(cid) {
  const url = cid ? `/api/clientes/${e(cid)}/calendario` : '/api/calendario';
  const atender = h('div', { class: 'col' }), mes = h('section', { class: 'col' }), otras = h('div');
  const el = h('div', { class: 'col calendario' },
    h('p', { class: 'mute peq' }, 'La aplicación no publica ni se conecta con Instagram: programa en Meta Business Suite y regístralo aquí.'), atender, mes, otras);
  let D = null, parado = false;
  let visto = new Date(new Date().getFullYear(), new Date().getMonth(), 1);

  const quien = (x) => (cid ? null : h('span', { class: 'chip' }, x.cliente_nombre));
  const abrir = (x, estado) => abrirPublicacion(x, cargar, estado).catch(fallo);

  function fila(x) {
    const pendiente = ['por_programar', 'atrasada'].includes(x.situacion);
    return h('div', { class: 'renglon' }, h('div', { class: 'fecha-idea' }, h('b', null, dia(x.fecha)), h('span', { class: 'mute peq' }, x.hora)),
      h('div', { class: 'principal' }, h('b', null, x.titulo), h('div', { class: 'fila' }, chip(x.situacion), quien(x), x.aviso ? h('span', { class: 'peq amar-texto' }, x.aviso) : null)),
      pendiente ? boton('Descargar paquete', () => descargarPaquete(x.cliente, x.carrusel), { class: 'mini plano' }) : null,
      boton(pendiente ? 'Marcar programada' : 'Marcar publicada', () => abrir(x, pendiente ? 'programada' : 'publicada'), { class: 'mini' }),
      boton('Abrir', () => abrir(x), { class: 'mini plano' }));
  }

  function pintaAtender() {
    const orden = ['atrasada', 'por_confirmar', 'por_programar', 'programada'];
    const lista = D.publicaciones.filter((x) => orden.includes(x.situacion)).sort((a, b) => orden.indexOf(a.situacion) - orden.indexOf(b.situacion) || a.fecha.localeCompare(b.fecha));
    cambiar(atender,
      lista.length ? [h('h2', null, `Pendientes (${lista.length})`), h('div', { class: 'listado' }, lista.map(fila))] : null,
      D.sin_fecha.length ? [h('h2', null, `Aprobados sin fecha (${D.sin_fecha.length})`), h('div', { class: 'listado' }, D.sin_fecha.map((x) => h('div', { class: 'renglon' },
        h('div', { class: 'principal' }, h('b', null, x.titulo), h('div', { class: 'fila' }, h('span', { class: 'mute peq' }, `versión ${x.version}`), quien(x))),
        boton('Descargar paquete', () => descargarPaquete(x.cliente, x.id), { class: 'mini plano' }),
        boton('Añadir al calendario', () => anadirAlCalendario(x.cliente, x, cargar), { class: 'mini pri' }))))] : null,
      !lista.length && !D.sin_fecha.length ? h('div', { class: 'hueco' }, 'Nada pendiente. Aprueba un carrusel y añádelo al calendario.') : null);
  }

  const marca = (x) => h('button', { type: 'button', class: `cita-cal ${x.situacion}`, title: `${x.titulo} · ${SITUACION[x.situacion][0]}`, onclick: () => abrir(x) },
    x.hora ? h('b', null, x.hora + ' ') : null, cid ? x.titulo : `${x.cliente_nombre}: ${x.titulo}`);
  const idea = (x) => h('a', { class: 'cita-cal idea-cal', title: `Idea sin carrusel: ${x.titulo}`, href: `#/cliente/${x.cliente}/carruseles` }, 'Idea: ', cid ? x.titulo : `${x.cliente_nombre}: ${x.titulo}`);

  function pintaMes() {
    const hoy = iso(new Date());
    const del = (f) => [...D.publicaciones.filter((x) => x.fecha === f && x.estado !== 'cancelada').map(marca), ...D.ideas.filter((x) => x.fecha === f).map(idea)];
    const primero = new Date(visto), inicio = new Date(visto);
    inicio.setDate(1 - ((primero.getDay() + 6) % 7));          // la semana empieza en lunes
    const celdas = [], agenda = [];
    for (const d = new Date(inicio); celdas.length < 42; d.setDate(d.getDate() + 1)) {
      if (celdas.length % 7 === 0 && celdas.length >= 28 && d.getMonth() !== primero.getMonth()) break;
      const f = iso(d), propio = d.getMonth() === primero.getMonth();
      celdas.push(h('div', { class: ['celda', propio ? '' : 'fuera', f === hoy ? 'hoy' : ''].join(' ') }, h('span', { class: 'numero' }, String(d.getDate())), del(f)));
      const cosas = propio ? del(f) : [];
      if (cosas.length) agenda.push(h('div', { class: 'renglon' }, h('div', { class: 'fecha-idea' }, h('b', null, dia(f))), h('div', { class: 'principal col' }, cosas)));
    }
    const mover = (n) => { visto = n === 0 ? new Date(new Date().getFullYear(), new Date().getMonth(), 1) : new Date(visto.getFullYear(), visto.getMonth() + n, 1); pintaMes(); };
    const titulo = visto.toLocaleDateString('es', { month: 'long', year: 'numeric' });
    cambiar(mes,
      h('div', { class: 'fila' }, h('h2', { class: 'titulo-mes' }, titulo), h('span', { class: 'esp' }),
        h('button', { type: 'button', class: 'icono', title: 'Mes anterior', 'aria-label': 'Mes anterior', onclick: () => mover(-1) }, icono('izquierda')),
        h('button', { type: 'button', class: 'mini', onclick: () => mover(0) }, 'Hoy'),
        h('button', { type: 'button', class: 'icono', title: 'Mes siguiente', 'aria-label': 'Mes siguiente', onclick: () => mover(1) }, icono('derecha'))),
      h('div', { class: 'mes' }, ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'].map((n) => h('div', { class: 'cabeza-dia' }, n)), celdas),
      h('div', { class: 'agenda' }, agenda.length ? h('div', { class: 'listado' }, agenda) : h('div', { class: 'vacio' }, 'Nada este mes.')));
  }

  function pintaOtras() {
    const hechas = D.publicaciones.filter((x) => ['publicada', 'cancelada'].includes(x.estado)).reverse();
    cambiar(otras, hechas.length ? h('details', null, h('summary', null, `Publicadas y canceladas (${hechas.length})`), h('div', { class: 'listado' }, hechas.map((x) => h('div', { class: 'renglon' },
      h('div', { class: 'fecha-idea' }, h('b', null, dia(x.fecha))), h('div', { class: 'principal' }, h('b', null, x.titulo), h('div', { class: 'fila' }, chip(x.situacion), quien(x))),
      x.enlace ? h('a', { class: 'boton mini plano', href: x.enlace, target: '_blank', rel: 'noopener noreferrer' }, 'Ver en Instagram') : null,
      boton('Abrir', () => abrir(x), { class: 'mini plano' }))))) : null);
  }

  async function cargar() {
    try {
      const d = await get(url);
      if (parado) return;
      D = d; pintaAtender(); pintaMes(); pintaOtras();
    } catch (err) { fallo(err); }
  }
  return { el, cargar, detener: () => { parado = true; } };
}

/** Pantalla «#/calendario»: todos los clientes. */
export async function vista(el) {
  migas(['Clientes', '#/'], ['Calendario']);
  const panel = panelCalendario(null);
  cambiar(el, h('div', { class: 'pagina' }, h('h1', null, 'Calendario'), panel.el));
  await panel.cargar();
  return () => panel.detener();
}
