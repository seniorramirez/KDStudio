// Pestaña «Crecimiento» de un cliente: seguimiento, resultados, propuestas e informes.
import { get, post, e } from '../api.js';
import { h, cambiar, boton, dialogo, campo, selector, aviso, pestanas, fallo, icono } from '../ui.js';
import { grupoTrabajos } from './trabajos-cliente.js';
import { panelSeguimiento } from './seguimiento.js';
import { panelResultados, mesesRecientes, mesAnterior } from './resultados.js';

export const ESTADOS_DOCUMENTO = { borrador: ['borrador', ''], aprobado: ['aprobado', 'ok'], aprobado_con_cambios: ['aprobado, con cambios después', 'azul'] };
const APARTADOS = [['seguimiento', 'Seguimiento'], ['resultados', 'Resultados'], ['informes', 'Informes'], ['propuestas', 'Propuestas']];

/** Lista de propuestas o de informes, con sus botones para crear. */
function panelDocumentos(cid, tipo) {
  const base = `/api/clientes/${e(cid)}/documentos/${tipo}`;
  const trabajos = grupoTrabajos(cid, (j) => j.tipo === tipo, () => cargar(), { soloVigente: true });
  const lista = h('div', { class: 'col' });
  const ir = (id) => { location.hash = `#/documento/${cid}/${tipo}/${id}`; };
  let turno = 0, existentes = [], mesElegido = mesAnterior();

  async function pedir(cuerpo) {
    await post('/api/trabajos', { tipo, cliente: cid, ...cuerpo });
    aviso('Pedido enviado a Claude'); await trabajos.cargar();
  }

  function controlesPropuesta() {
    const crearConClaude = () => {
      const semanas = h('input', { type: 'number', min: 4, max: 12, value: 8 });
      const nota = h('textarea', { rows: 4, maxLength: 8000, placeholder: 'Ej.: «quiere más mensajes pidiendo cita», «puede grabar un día al mes»' });
      const cerrar = dialogo('Propuesta con Claude', h('div', { class: 'col' },
        h('p', { class: 'mute peq' }, 'Claude parte del perfil y de los resultados anotados. No pone precios ni cifras que no estén ahí. Usa tu plan.'),
        campo('Semanas de calendario', semanas, 'De 4 a 12'), campo('Indicaciones (opcional)', nota),
        h('div', { class: 'fila' }, boton('Redactar', async () => { await pedir({ semanas: Number(semanas.value), pedido: nota.value }); cerrar(); }, { class: 'pri' }))));
    };
    const enBlanco = boton('Nueva en blanco', async () => ir((await post(base, {})).id));
    enBlanco.prepend(icono('mas'));
    return [h('div', { class: 'fila' }, boton('Crear con Claude', crearConClaude, { class: 'pri' }), enBlanco),
      h('p', { class: 'mute peq' }, 'Tú pones los precios, la revisas, la apruebas y la envías. Para enseñar carruseles de muestra, créalos antes en «Carruseles».')];
  }

  function controlesInforme() {
    const hay = (m) => existentes.some((d) => d.mes === m);
    const mes = selector(mesesRecientes().map(([m, t]) => [m, t + (hay(m) ? ' · ya tiene informe' : '')]), mesElegido,
      { 'aria-label': 'Mes del informe', onchange: () => { mesElegido = mes.value; } });
    return [h('div', { class: 'fila' }, mes,
      boton('Redactar con Claude', async () => pedir({ mes: mes.value }), { class: 'pri' }),
      boton('Escribir a mano', async () => ir(hay(mes.value) ? mes.value : (await post(base, { mes: mes.value })).id))),
    h('p', { class: 'mute peq' }, 'Primero anota las cifras en «Resultados». La aplicación hace las cuentas y Claude solo las interpreta.')];
  }

  const controles = h('div', { class: 'col' });
  const el = h('div', { class: 'col' }, controles, trabajos.el, lista);

  function fila(d) {
    const [texto, color] = ESTADOS_DOCUMENTO[d.estado];
    return h('a', { class: 'renglon', href: `#/documento/${cid}/${tipo}/${d.id}` },
      h('span', { class: 'principal' }, h('b', null, d.titulo), h('span', { class: 'mute peq' }, `Creado el ${d.creado.slice(0, 10)}${d.versiones ? ` · ${d.versiones} versión(es)` : ''}`)),
      h('span', { class: 'estado ' + color }, texto),
      d.enviada ? h('span', { class: 'chip ok' }, `enviado el ${d.enviada.fecha.slice(0, 10)}`) : null, icono('derecha'));
  }

  async function cargar() {
    const mio = ++turno;
    try {
      const [d] = await Promise.all([get(base), trabajos.cargar()]);
      if (mio !== turno) return;
      existentes = d.documentos;
      cambiar(controles, tipo === 'propuesta' ? controlesPropuesta() : controlesInforme());
      cambiar(lista, existentes.length ? h('div', { class: 'listado' }, existentes.map(fila))
        : h('div', { class: 'hueco' }, tipo === 'propuesta' ? 'Todavía no hay propuestas para este cliente.' : 'Todavía no hay informes para este cliente.'));
    } catch (err) { fallo(err); }
  }
  return { el, cargar, soltar: () => { turno++; trabajos.detener(); } };
}

export function panelCrecimiento(cid, inicial) {
  const paneles = { seguimiento: panelSeguimiento(cid), resultados: panelResultados(cid), informes: panelDocumentos(cid, 'informe'), propuestas: panelDocumentos(cid, 'propuesta') };
  let actual = paneles[inicial] ? inicial : 'seguimiento';
  const cuerpo = h('div', { class: 'col' });
  const soltar = () => Object.values(paneles).forEach((p) => p.soltar?.());
  function cargar() {
    soltar();
    cambiar(cuerpo, paneles[actual].el);
    paneles[actual].cargar();
  }
  const sub = pestanas(APARTADOS, actual, (id) => { actual = id; history.replaceState(null, '', `#/cliente/${cid}/crecimiento/${id}`); cargar(); });
  sub.el.classList.add('segmentada', 'apartados');
  return { el: h('div', { class: 'col crecimiento' }, sub.el, cuerpo), cargar, soltar };
}
