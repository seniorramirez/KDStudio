// Piezas de interfaz. El texto del usuario siempre se inserta como texto, nunca como HTML.
import { subir } from './api.js';
import { titulo } from './indicador.js';

export function h(etiqueta, props, ...hijos) {
  const el = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k === 'style') Object.assign(el.style, v);
    else if (k in el && k !== 'list') el[k] = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  poner(el, ...hijos);
  return el;
}

export function poner(el, ...hijos) {
  for (const x of hijos.flat(Infinity)) {
    if (x === null || x === undefined || x === false || x === '') continue;
    el.append(x instanceof Node ? x : String(x));
  }
  return el;
}

export function cambiar(el, ...hijos) { el.replaceChildren(); return poner(el, ...hijos); }

// Iconos dibujados aquí: mismo trazo en toda la aplicación y sin descargas.
const ICONOS = {
  claro: 'M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4',
  oscuro: 'M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z',
  sistema: 'M5 4h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2ZM9 20h6M12 16v4',
  ajustes: 'M4 7h10M18 7h2M4 17h2M10 17h10M16 5a2 2 0 1 0 0 4a2 2 0 1 0 0-4M8 15a2 2 0 1 0 0 4a2 2 0 1 0 0-4',
  calendario: 'M5 6h14a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1ZM4 10h16M8 3v5M16 3v5',
  mas: 'M12 5v14M5 12h14',subir: 'M12 16V4M7 9l5-5 5 5M4 20h16', derecha: 'm9 6 6 6-6 6', izquierda: 'm15 6-6 6 6 6',
  reproducir: 'M8 5.5 19 12 8 18.5Z', pausa: 'M9 5v14M15 5v14', inicio: 'M6 5v14M19 6l-8 6 8 6Z', final: 'M18 5v14M5 6l8 6-8 6Z',
  caja: 'M4 6h16v12H4Z', flecha: 'M6 18 18 6M9 6h9v9', punto: 'M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8', deshacer: 'M9 14 4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3',
};

export function icono(nombre) {
  const NS = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('class', 'i'); svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('aria-hidden', 'true');
  const trazo = document.createElementNS(NS, 'path');
  trazo.setAttribute('d', ICONOS[nombre]);
  svg.append(trazo);
  return svg;
}

/** Fila de ajustes: título y explicación a un lado, controles al otro. */
export const bloque = (titulo, ayuda, ...contenido) => h('section', { class: 'bloque-ajuste' },
  h('header', null, h('h2', null, titulo), ayuda ? h('p', null, ayuda) : null), h('div', { class: 'col' }, contenido));

export function aviso(texto, tipo = '') {
  const a = h('div', { class: 'aviso ' + tipo }, texto);
  document.getElementById('avisos').append(a);
  setTimeout(() => a.remove(), tipo === 'mal' ? 7000 : 2600);
}

export const fallo = (e) => aviso(e.message || String(e), 'mal');

/** Ejecuta una acción deshabilitando el botón y mostrando los errores. */
export function accion(boton, f) {
  return async (ev) => {
    ev?.preventDefault();
    const b = boton || ev?.currentTarget;
    if (b) b.disabled = true;
    try { await f(); } catch (e) { fallo(e); } finally { if (b) b.disabled = false; }
  };
}

export const boton = (texto, f, props = {}) => h('button', { type: 'button', ...props, onclick: accion(null, f) }, texto);

export function dialogo(titulo, cuerpo) {
  const cerrar = () => { velo.remove(); removeEventListener('keydown', tecla, true); removeEventListener('hashchange', cerrar); };
  const tecla = (ev) => { if (ev.key === 'Escape') { ev.stopPropagation(); cerrar(); } };
  const velo = h('div', { class: 'velo', onpointerdown: (ev) => { if (ev.target === velo) cerrar(); } },
    h('div', { class: 'dialogo', role: 'dialog', 'aria-modal': 'true' },
      h('div', { class: 'fila' }, h('h2', null, titulo), h('div', { class: 'esp' }), boton('Cerrar', cerrar, { class: 'mini plano' })), cuerpo));
  document.body.append(velo);
  addEventListener('keydown', tecla, true);
  addEventListener('hashchange', cerrar);
  return cerrar;
}

export function confirmar(titulo, texto, textoBoton = 'Confirmar') {
  return new Promise((resolver) => {
    let hecho = false;
    const fin = (v) => { if (!hecho) { hecho = true; resolver(v); cerrar(); } };
    const cerrar = dialogo(titulo, h('div', { class: 'col' }, h('p', null, texto),
      h('div', { class: 'fila' }, boton(textoBoton, () => fin(true), { class: 'pri' }), boton('Cancelar', () => fin(false)))));
    const vigia = new MutationObserver(() => { if (!document.querySelector('.velo')) { vigia.disconnect(); if (!hecho) { hecho = true; resolver(false); } } });
    vigia.observe(document.body, { childList: true });
  });
}

export function campo(nombre, control, ayuda) {
  return h('label', { class: 'campo' }, h('span', null, nombre), control, ayuda ? h('span', { class: 'peq' }, ayuda) : null);
}

export function selector(opciones, valor, props = {}) {
  const s = h('select', props, opciones.map((o) => {
    const [v, t] = Array.isArray(o) ? o : [o, o];
    return h('option', { value: v }, t);
  }));
  if (valor !== undefined && valor !== null) s.value = valor;
  return s;
}

export function pestanas(definicion, inicial, alCambiar) {
  const botones = definicion.map(([id, texto]) => h('button', { type: 'button', 'data-id': id, onclick: () => elegir(id) }, texto));
  const el = h('div', { class: 'pestanas' }, botones);
  function elegir(id, avisar = true) {
    botones.forEach((b) => b.classList.toggle('on', b.dataset.id === id));
    if (avisar) alCambiar(id);
  }
  elegir(inicial || definicion[0][0], false);
  return { el, elegir, texto: (id, t) => { botones.find((b) => b.dataset.id === id).textContent = t; } };
}

export function diffEn(texto) {
  return h('pre', { class: 'diff' }, (texto || '(sin diferencias)').split('\n').map((l) =>
    h('div', { class: l.startsWith('+') ? 'mas' : l.startsWith('-') ? 'menos' : l.startsWith('@@') ? 'zona' : '' }, l || ' ')));
}

/** Zona para elegir o soltar archivos; los sube uno a uno con barra de progreso. */
export function zonaSubida(texto, aceptar, urlDe, alTerminar) {
  const estado = h('div', { class: 'col' });
  const entrada = h('input', { type: 'file', accept: aceptar, multiple: true, hidden: true });
  const zona = h('div', { class: 'soltar', tabIndex: 0, role: 'button' }, icono('subir'), h('span', null, texto));
  const enviar = async (archivos) => {
    for (const f of [...archivos]) {
      const barra = h('progress', { max: 1, value: 0 });
      const linea = h('div', { class: 'peq' }, `Subiendo ${f.name}…`, barra);
      estado.append(linea);
      try { const r = await subir(urlDe(f), f, (p) => (barra.value = p)); linea.remove(); aviso(`Subido: ${f.name}`); await alTerminar(r, f); }
      catch (e) { linea.remove(); fallo(e); }
    }
    entrada.value = '';
  };
  zona.onclick = () => entrada.click();
  zona.onkeydown = (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); entrada.click(); } };
  zona.ondragover = (ev) => { ev.preventDefault(); zona.classList.add('encima'); };
  zona.ondragleave = () => zona.classList.remove('encima');
  zona.ondrop = (ev) => { ev.preventDefault(); zona.classList.remove('encima'); enviar(ev.dataTransfer.files); };
  entrada.onchange = () => enviar(entrada.files);
  return h('div', { class: 'col' }, zona, entrada, estado);
}

export function migas(...partes) {
  const nav = document.getElementById('migas');
  cambiar(nav, partes.map(([texto, destino], i) => [i ? '›' : null, destino ? h('a', { href: destino }, texto) : h('span', null, texto)]));
  titulo((partes.length ? partes[partes.length - 1][0] + ' · ' : '') + 'Editor de reels');
}
