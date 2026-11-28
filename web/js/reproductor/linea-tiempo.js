// Línea de tiempo: miniaturas, una fila por tipo de elemento (lo que coincide en el tiempo se apila),
// cabezal y selección de tramo (Mayús + arrastrar en la regla).
import { get, e } from '../api.js';
import { h, cambiar, fallo } from '../ui.js';

const ALTO = 21;            // alto de cada renglón dentro de una fila
const MAX_RENGLONES = 5;
const PLEGADAS = 'filas-plegadas';

const leerPlegadas = () => { try { return new Set(JSON.parse(localStorage.getItem(PLEGADAS)) || []); } catch { return new Set(); } };
const guardarPlegadas = (s) => { try { localStorage.setItem(PLEGADAS, JSON.stringify([...s])); } catch { /* sin almacenamiento */ } };

/** Reparte los elementos en renglones para que no se pisen. Devuelve [[elemento, renglón]] y cuántos hicieron falta. */
function apilar(items) {
  const finales = [];
  const puestos = [...items].sort((a, b) => a.t0 - b.t0).map((x) => {
    let r = finales.findIndex((fin) => x.t0 >= fin - 0.001);
    if (r < 0) r = finales.length < MAX_RENGLONES ? finales.length : finales.indexOf(Math.min(...finales));
    finales[r] = Math.max(x.t1, x.t0);
    return [x, r];
  });
  return [puestos, Math.max(1, finales.length)];
}

export function crearLinea({ pistas, alIr, alRango }) {
  let dur = 1, medio = null, tiempo = 0, bloques = [];
  const plegadas = leerPlegadas();
  const regla = h('div', { class: 'regla' });
  const tira = h('div', { class: 'pista tira' });
  const filas = Object.fromEntries(pistas.map(([id]) => [id, h('div', { class: 'pista' })]));
  const items = {};
  const nombres = Object.fromEntries(pistas.map(([id, nombre]) => [id, h('button', {
    type: 'button', class: 'nombre-fila', title: 'Plegar o desplegar esta fila',
    onclick: () => { plegadas.has(id) ? plegadas.delete(id) : plegadas.add(id); guardarPlegadas(plegadas); pintar(id, items[id] || []); },
  }, h('span', { class: 'texto-fila' }, nombre), h('span', { class: 'cuenta' }))]));
  const cabezal = h('div', { class: 'cabezal' });
  const caja = h('div', { class: 'rango', hidden: true });
  const dentro = h('div', { class: 'linea-in' }, regla, tira, Object.values(filas), cabezal, caja);
  const scroll = h('div', { class: 'linea-scroll' }, dentro);
  const columna = h('div', { class: 'nombres' }, h('div', { class: 'hueco-regla' }), h('div', { class: 'hueco-tira' }), Object.values(nombres));
  const zoom = h('input', { type: 'range', min: '1', max: '24', step: '0.5', value: '1', oninput: () => ampliar(+zoom.value) });
  const ajustar = h('button', { type: 'button', class: 'mini', onclick: () => ampliar(1) }, 'Ver todo');
  const el = h('div', { class: 'linea-t' },
    h('div', { class: 'linea-cab' }, h('span', null, 'Clic para ir · Mayús + arrastrar en la regla = tramo · clic en el nombre de una fila para plegarla'), h('span', { class: 'esp' }), h('label', null, 'zoom ', zoom), ajustar),
    h('div', { class: 'linea-cuerpo' }, columna, scroll));

  function ampliar(n) {
    zoom.value = n;
    dentro.style.width = n * 100 + '%';
    marcar();
    cabeza(tiempo);
    const x = (tiempo / dur) * dentro.offsetWidth;
    scroll.scrollLeft = x - scroll.clientWidth / 2;
  }

  const tDeX = (ev) => { const r = dentro.getBoundingClientRect(); return Math.max(0, Math.min(dur, (ev.clientX - r.left) / r.width * dur)); };
  dentro.addEventListener('click', (ev) => { if (!ev.shiftKey) alIr(tDeX(ev)); });
  regla.addEventListener('pointerdown', (ev) => {
    if (!ev.shiftKey) return;
    const t0 = tDeX(ev);
    const mv = (e2) => alRango([Math.min(t0, tDeX(e2)), Math.max(t0, tDeX(e2))]);
    const fin = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', fin); };
    alRango([t0, t0]); addEventListener('pointermove', mv); addEventListener('pointerup', fin);
  });

  function cabeza(t) {
    tiempo = t;
    const x = (t / dur) * dentro.offsetWidth;
    cabezal.style.left = x + 'px';
    if (x < scroll.scrollLeft || x > scroll.scrollLeft + scroll.clientWidth - 20) scroll.scrollLeft = x - scroll.clientWidth / 2;
    for (const [nodo, a, b] of bloques) nodo.classList.toggle('sonando', t >= a && t < b);
  }

  /** Números de la regla: más seguidos cuanto más se amplía. */
  function marcar() {
    const visibles = dur / +zoom.value;
    const paso = visibles > 120 ? 10 : visibles > 40 ? 5 : visibles > 15 ? 2 : visibles > 6 ? 1 : 0.5;
    const marcas = [];
    for (let s = 0; s <= dur; s += paso) marcas.push(h('span', { style: { left: (s / dur * 100) + '%' } }, s + 's'));
    cambiar(regla, marcas);
  }

  async function cargar(nuevoMedio, info) {
    medio = nuevoMedio; dur = info.dur || 1;
    marcar();
    cambiar(tira);
    // tantas miniaturas como quepan sin deformarse (más al ampliar no hace falta: se recortan)
    const caben = Math.max(8, Math.floor((scroll.clientWidth || 1000) / Math.max(24, 64 * info.ancho / info.alto)));
    const cada = Math.max(1, Math.ceil(info.fotogramas / caben));
    try {
      const r = await get(`/api/medios/tira?m=${e(nuevoMedio)}&cada=${cada}`);
      if (medio !== nuevoMedio) return;
      cambiar(tira, Array.from({ length: r.n }, (_, i) => h('img', { loading: 'lazy', alt: '', src: `/api/medios/tira-img?m=${e(nuevoMedio)}&cada=${cada}&i=${i}`, style: { width: (100 / r.n) + '%' } })));
    } catch (err) { fallo(err); }
  }

  function pintar(id, lista) {
    items[id] = lista.filter((x) => x.t0 !== undefined && x.t0 !== null);
    const fila = filas[id], plegada = plegadas.has(id);
    const [puestos, renglones] = apilar(items[id]);
    fila.replaceChildren();
    bloques = bloques.filter(([nodo]) => nodo.dataset.fila !== id);
    for (const [x, r] of puestos) {
      const nodo = h('div', {
        class: 'bloque ' + x.clase, title: `${x.titulo || x.texto || ''}\n${(+x.t0).toFixed(2)} – ${(+x.t1).toFixed(2)} s`, 'data-fila': id,
        style: { left: (x.t0 / dur * 100) + '%', width: Math.max(0.2, (x.t1 - x.t0) / dur * 100) + '%', top: (plegada ? 2 : r * ALTO + 2) + 'px' },
        onclick: (ev) => { ev.stopPropagation(); alIr(x.t0 + 0.0001); },
      }, plegada ? '' : x.texto || '');
      fila.append(nodo);
      bloques.push([nodo, x.t0, x.t1]);
    }
    const alto = (plegada ? 12 : renglones * ALTO + 1) + 'px';
    fila.style.height = nombres[id].style.height = alto;
    fila.classList.toggle('plegada', plegada);
    nombres[id].classList.toggle('plegada', plegada);
    nombres[id].querySelector('.cuenta').textContent = items[id].length || '';
  }

  function rango(r) {
    caja.hidden = !r;
    if (r) { caja.style.left = (r[0] / dur * 100) + '%'; caja.style.width = ((r[1] - r[0]) / dur * 100) + '%'; }
  }

  return { el, cargar, pintar, cabeza, rango, mostrar: (id, si) => { filas[id].hidden = nombres[id].hidden = !si; } };
}
