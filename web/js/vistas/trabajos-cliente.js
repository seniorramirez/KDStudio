// Paneles de trabajo de una pantalla: se crean una vez y siguen vivos aunque la pantalla se vuelva a pintar.
import { get, e } from '../api.js';
import { h, cambiar } from '../ui.js';
import { panelTrabajo, activo } from '../trabajos.js';

export const sinTerminar = (j) => activo(j) || ['pregunta', 'aprobacion'].includes(j.estado);

const RECIENTE = 30 * 60 * 1000;
const reciente = (j) => Date.now() - Date.parse(String(j.actualizado).replace(' ', 'T')) < RECIENTE;

/** «interesa(j)» elige los trabajos; se enseñan los que siguen abiertos y el último. «alTerminar» al acabar alguno.
 *  Con «soloVigente», el último deja de enseñarse un rato después de terminar bien (para no tapar la pantalla). */
export function grupoTrabajos(cid, interesa, alTerminar, { soloVigente = false } = {}) {
  const el = h('div', { class: 'col', hidden: true });
  const paneles = new Map();
  let turno = 0;                       // sube al detener: lo que llegue tarde no vuelve a encender nada

  async function cargar() {
    const mio = turno;
    const todos = (await get(`/api/trabajos?cliente=${e(cid)}`)).filter(interesa);
    if (mio !== turno) return todos;
    const ver = todos.filter((j, i) => sinTerminar(j) || (i === 0 && (!soloVigente || j.estado !== 'listo' || reciente(j))));
    for (const [id, p] of paneles) if (!ver.some((j) => j.id === id)) { p.detener(); paneles.delete(id); }
    for (const j of ver) if (!paneles.has(j.id)) paneles.set(j.id, panelTrabajo(j.id, () => alTerminar()));
    const nodos = ver.map((j) => paneles.get(j.id).el);
    if (nodos.length !== el.childElementCount || nodos.some((n, i) => el.children[i] !== n)) cambiar(el, nodos);
    el.hidden = !nodos.length;
    return todos;
  }
  const detener = () => { turno++; paneles.forEach((p) => p.detener()); paneles.clear(); cambiar(el); el.hidden = true; };
  return { el, cargar, detener };
}
