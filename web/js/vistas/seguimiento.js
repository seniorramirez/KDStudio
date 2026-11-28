// Apartado «Seguimiento» de un cliente: estado comercial, próximo contacto, tareas e historial.
import { get, post, put, patch, e } from '../api.js';
import { h, cambiar, boton, campo, aviso, bloque, fallo } from '../ui.js';
import { dia } from './calendario.js';

const TIPOS = { estado: 'Estado', contacto: 'Contacto', tarea: 'Tarea', nota: 'Nota' };

export function panelSeguimiento(cid) {
  const url = `/api/clientes/${e(cid)}/comercial`;
  const zonas = Object.fromEntries(['estado', 'proximo', 'persona', 'tareas', 'historial'].map((k) => [k, h('div', { class: 'col' })]));
  const el = h('div', { class: 'bloques' },
    bloque('Estado', 'En qué punto está la relación.', zonas.estado),
    bloque('Próximo contacto', 'Aparece en la lista de clientes cuando toca.', zonas.proximo),
    bloque('Persona de contacto', 'Se guarda solo en este equipo.', zonas.persona),
    bloque('Tareas', 'Lo que queda por hacer.', zonas.tareas),
    bloque('Historial', 'Cambios, contactos y notas.', zonas.historial));
  let D = null, turno = 0;
  const hoy = () => new Date().toLocaleDateString('sv');

  /** Aplica la respuesta y repinta solo lo afectado, para no borrar lo que se esté escribiendo en otra parte. */
  async function hacer(peticion, ...repintar) {
    D = await peticion;
    for (const k of [...repintar, 'historial']) pintores[k]();
  }

  const pintores = {
    estado() {
      cambiar(zonas.estado, h('div', { class: 'fila', role: 'group', 'aria-label': 'Estado comercial' }, [{ id: '', nombre: 'Sin estado' }, ...D.estados].map((x) =>
        h('button', { type: 'button', class: 'mini' + (D.estado === x.id ? ' on' : ''), 'aria-pressed': String(D.estado === x.id),
          onclick: () => hacer(put(url, { estado: x.id }), 'estado').catch(fallo) }, x.nombre))));
    },
    proximo() {
      const p = D.proximo;
      const fecha = h('input', { type: 'date', value: p?.fecha || '' });
      const asunto = h('input', { type: 'text', value: p?.asunto || '', placeholder: 'Ej.: «enviar propuesta», «revisar resultados»' });
      const resultado = h('input', { type: 'text', placeholder: '¿Qué pasó? (opcional)', 'aria-label': 'Resultado del contacto' });
      cambiar(zonas.proximo,
        p ? h('div', { class: 'fila' }, h('span', { class: 'chip ' + (p.fecha < hoy() ? 'mal' : p.fecha === hoy() ? 'amar' : 'azul') }, p.fecha < hoy() ? 'vencido' : p.fecha === hoy() ? 'hoy' : 'previsto'), h('b', null, dia(p.fecha)), p.asunto) : h('div', { class: 'vacio' }, 'Sin contacto previsto.'),
        h('div', { class: 'dos' }, campo('Fecha', fecha), campo('Asunto', asunto)),
        h('div', { class: 'fila' }, boton('Guardar contacto', async () => { await hacer(put(url, { proximo: { fecha: fecha.value, asunto: asunto.value } }), 'proximo'); aviso('Guardado'); })),
        p ? h('div', { class: 'fila' }, h('div', { class: 'esp col' }, resultado), boton('Marcar como hecho', () => hacer(post(`${url}/contactado`, { resultado: resultado.value }), 'proximo'))) : null);
    },
    persona() {
      const nombre = h('input', { type: 'text', value: D.contacto.nombre });
      const medio = h('input', { type: 'text', value: D.contacto.medio, placeholder: 'WhatsApp, correo…' });
      cambiar(zonas.persona, h('div', { class: 'dos' }, campo('Nombre', nombre), campo('Cómo contactar', medio)),
        h('div', { class: 'fila' }, boton('Guardar persona', async () => { await hacer(put(url, { contacto: { nombre: nombre.value, medio: medio.value } }), 'persona'); aviso('Guardado'); })));
    },
    tareas() {
      const texto = h('input', { type: 'text', placeholder: 'Nueva tarea', 'aria-label': 'Nueva tarea' });
      const fecha = h('input', { type: 'date', 'aria-label': 'Fecha límite' });
      const anadir = boton('Añadir tarea', () => hacer(post(`${url}/tareas`, { texto: texto.value, fecha: fecha.value }), 'tareas'));
      texto.onkeydown = (ev) => { if (ev.key === 'Enter') anadir.click(); };
      const orden = D.tareas.slice().sort((a, b) => Number(a.hecha) - Number(b.hecha) || (a.fecha || '9999').localeCompare(b.fecha || '9999'));
      cambiar(zonas.tareas,
        orden.length ? h('div', { class: 'listado' }, orden.map((t) => h('div', { class: 'renglon' + (t.hecha ? ' tarea-hecha' : '') },
          h('label', { class: 'opcion principal' }, h('input', { type: 'checkbox', checked: t.hecha, onchange: (ev) => hacer(patch(`${url}/tareas/${e(t.id)}`, { hecha: ev.target.checked }), 'tareas').catch(fallo) }), h('span', null, t.texto)),
          t.fecha ? h('span', { class: 'chip ' + (!t.hecha && t.fecha < hoy() ? 'mal' : '') }, dia(t.fecha)) : null,
          boton('Quitar', () => hacer(patch(`${url}/tareas/${e(t.id)}`, { borrar: true }), 'tareas'), { class: 'mini plano' })))) : h('div', { class: 'vacio' }, 'Sin tareas.'),
        h('div', { class: 'fila' }, h('div', { class: 'esp col' }, texto), fecha, anadir));
    },
    historial() {
      // la caja de la nota se conserva entre repintados
      cambiar(zonas.historial, cajaNota, h('div', { class: 'fila' }, bNota),
        D.historial.length ? h('div', { class: 'listado' }, D.historial.slice().reverse().map((x) => h('div', { class: 'renglon' },
          h('span', { class: 'chip' }, TIPOS[x.tipo] || x.tipo), h('div', { class: 'principal anotacion' }, x.texto), h('span', { class: 'mute peq' }, x.fecha.slice(0, 16))))) : h('div', { class: 'vacio' }, 'Nada todavía.'));
    },
  };
  const cajaNota = h('textarea', { rows: 3, placeholder: 'Escribe una nota sobre este cliente', 'aria-label': 'Nueva nota' });
  const bNota = boton('Guardar nota', async () => { await hacer(post(`${url}/notas`, { texto: cajaNota.value })); cajaNota.value = ''; });

  async function cargar() {
    const mio = ++turno;
    try {
      const d = await get(url);
      if (mio !== turno) return;
      D = d;
      for (const pintar of Object.values(pintores)) pintar();
    } catch (err) { fallo(err); }
  }
  return { el, cargar };
}
